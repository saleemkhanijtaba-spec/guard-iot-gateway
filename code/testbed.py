"""Measurements on the live four-validator Besu/QBFT network through a TLS uplink relay.
usage: testbed.py QBFT_DIR ACCT_JSON"""
import asyncio, json, os, signal, ssl, socket, statistics as st, subprocess, sys, threading, time, http.client
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from eth_account import Account
from web3 import Web3
from ledger import Sensor, build_tree, leaf_hash, proof, verify, encode_reading
from gateway import Guard
D, AC = sys.argv[1], json.load(open(sys.argv[2])); HERE = os.path.dirname(os.path.abspath(__file__)); OUT = HERE + '/../results/'
acct = Account.from_key(AC['key'])
abi = json.load(open(HERE + '/contracts/build/AnchorRegistry_sol_AnchorRegistry.abi')); code = open(HERE + '/contracts/build/AnchorRegistry_sol_AnchorRegistry.bin').read().strip()


class Relay(threading.Thread):
    """TCP relay 127.0.0.1:9545 -> 8541 with one-way delay and outage switch; counts TCP payload bytes."""
    def __init__(self): super().__init__(daemon=True); self.delay = 0.0; self.up = self.dn = self.conn = 0; self.out = False; self.start(); time.sleep(.3)
    async def pipe(self, r, w, k):
        q = asyncio.Queue()
        async def tx():
            while True:
                due, b = await q.get(); await asyncio.sleep(max(0, due - time.monotonic()))
                if b is None: w.close(); return
                w.write(b); await w.drain()
        T = asyncio.create_task(tx())
        try:
            while True:
                b = await r.read(65536)
                if k == 'up': self.up += len(b)
                else: self.dn += len(b)
                await q.put((time.monotonic() + self.delay, b or None))
                if not b: break
        except Exception: await q.put((0, None))
        await T
    async def handle(self, r, w):
        if self.out: w.close(); return
        self.conn += 1
        await asyncio.sleep(2 * self.delay)                     # TCP handshake round trip
        r2, w2 = await asyncio.open_connection('127.0.0.1', 8541)
        await asyncio.gather(self.pipe(r, w2, 'up'), self.pipe(r2, w, 'dn'), return_exceptions=True)
    def run(self):
        async def m():
            s = await asyncio.start_server(self.handle, '127.0.0.1', 9545); await s.serve_forever()
        asyncio.run(m())


R = Relay(); ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE


class Rpc:
    """One TLS session, as after a radio wake-up."""
    def __init__(self, to=8): self.c = http.client.HTTPSConnection('127.0.0.1', 9545, context=ctx, timeout=to)
    def call(self, m, *p):
        self.c.request('POST', '/', json.dumps(dict(jsonrpc='2.0', id=1, method=m, params=list(p))), {'Content-Type': 'application/json'})
        r = json.loads(self.c.getresponse().read());
        if 'error' in r: raise RuntimeError(r['error'])
        return r['result']
    def close(self): self.c.close()


w3 = Web3(); C = w3.eth.contract(abi=abi, bytecode=code)
def rcpt(r, h, to=60):
    t = time.time()
    while time.time() - t < to:
        x = r.call('eth_getTransactionReceipt', h)
        if x: return x
        time.sleep(.2)
    raise TimeoutError
r = Rpc(); nonce = int(r.call('eth_getTransactionCount', acct.address, 'latest'), 16)
def sign(tx): return '0x' + bytes(acct.sign_transaction(tx).raw_transaction).hex()
base = dict(chainId=1337, gasPrice=0, value=0)
h = r.call('eth_sendRawTransaction', sign({**base, 'nonce': nonce, 'gas': 3_000_000, 'data': C.constructor().data_in_transaction if hasattr(C.constructor(), 'data_in_transaction') else '0x' + code})); nonce += 1
rc = rcpt(r, h); addr = Web3.to_checksum_address(rc['contractAddress']); K = w3.eth.contract(address=addr, abi=abi); r.close(); res = dict(deploy_gas=int(rc['gasUsed'], 16))
def raw(root, a, b, n, k): return sign({**base, 'nonce': k, 'gas': 300_000, 'to': addr, 'data': K.encode_abi('anchor', args=[root, int(a), int(b), int(n)])})

# ---- T1: cost of one commit against the uplink round-trip time ------------------------------------
# one TLS session: submit, then poll for the receipt every 0.5 s on the same connection
if 'commit' in sys.argv or len(sys.argv) == 3:
    rows = []
    for rtt in (0.01, 0.1, 0.3, 1.0):
        R.delay = rtt / 2
        for i in range(30):
            R.up = R.dn = 0; tx = raw(os.urandom(32), i, i + 1, 10, nonce); nonce += 1; t0 = time.time(); r = Rpc(20); hh = r.call('eth_sendRawTransaction', tx); t1 = time.time(); u, d = R.up, R.dn; polls = 0
            while True:
                x = r.call('eth_getTransactionReceipt', hh); polls += 1
                if x: break
                time.sleep(.5)
            t2 = time.time(); r.close(); time.sleep(2 * R.delay + .02)
            rows.append(dict(rtt=rtt, up=u, dn=d, up_all=R.up, dn_all=R.dn, polls=polls, ack_s=t1 - t0, final_s=t2 - t0, gas=int(x['gasUsed'], 16), tx_bytes=len(tx) // 2 - 1, ok=int(x['status'], 16))); time.sleep(float(np.random.default_rng(i).uniform(0, 2)))
    pd.DataFrame(rows).to_csv(OUT + 'tb_commit.csv', index=False); print(pd.DataFrame(rows).groupby('rtt').agg(['median', 'max']).T.to_string(), flush=True)
    if 'commit' in sys.argv: sys.exit()

# ---- T2: replay of the first two hours of INTEL through the streaming controller ------------------
SPEED = 20.0; R.delay = .05
def replay(name, outage=None, hours=1.0, kill=None):
    global nonce
    t = np.load(HERE + '/../data/proc/INTEL.npz')['t'].astype(float); src = np.load(HERE + '/../data/proc/INTEL.npz')['src']; m = t < hours * 3600; t, src = t[m], src[m]
    S = {s: Sensor(int(s)) for s in set(src)}; pay = [S[s].report(encode_reading(int(s), i, 20., 40., 50., 2.7)) for i, s in enumerate(src)]
    G = Guard(3600.); pend, q, done, log = [], [], [], []; t0 = time.time(); now = lambda: (time.time() - t0) * SPEED; fails = 0; nextry = 0; back = 0; cpu = 0.; dead = []
    lock = threading.Lock(); stop = False
    def sender():
        nonlocal fails, back
        global nonce
        while not stop or q:
            if not q: time.sleep(.01); continue
            with lock: items = list(q)
            try:
                rr = Rpc(6); hs = []
                n0 = int(rr.call('eth_getTransactionCount', acct.address, 'pending'), 16)
                for j, it in enumerate(items):
                    if it.get('h') is None or n0 <= it['nonce']: it['h'] = rr.call('eth_sendRawTransaction', it['raw'])
                for it in items: x = rcpt(rr, it['h'], 6); it['tc'] = now(); it['gas'] = int(x['gasUsed'], 16); it['id'] = x
                rr.close(); back = 0
                with lock: del q[:len(items)]; done.extend(items)
            except Exception as ex:
                fails += 1; back = min(max(.5, back * 2), 4); time.sleep(back)
    th = threading.Thread(target=sender); th.start()
    def commit(tau):
        global nonce
        nonlocal cpu, pend
        c = time.perf_counter(); L = build_tree([leaf_hash(p) for p, _, _ in pend]); it = dict(root=L[-1][0], levels=L, leaves=[p for p, _, _ in pend], ts=[x for _, _, x in pend], tau=tau, nonce=nonce, raw=raw(L[-1][0], pend[0][2], pend[-1][2], len(pend), nonce)); cpu += time.perf_counter() - c
        nonce += 1; pend = []; G.committed(tau)
        with lock: q.append(it)
    def ctl(upto):
        dl = G.deadline()
        if dl is not None and dl <= upto: commit(dl)
    for i, x in enumerate(t):
        while now() < x:
            ctl(now()); time.sleep(max(0, min(.02, (x - now()) / SPEED)))
            if outage: R.out = outage[0] <= now() < outage[1]
            if kill:
                if now() >= kill[0] and not dead:
                    for j in kill[2]: os.system(f"pkill -9 -f 'data-path={D}/n{j} '"); dead.append(j)
                if now() >= kill[1] and dead and dead[0] != 'back':
                    for j in kill[2]: subprocess.Popen(['setsid', D + '/start.sh', str(j)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    dead[:] = ['back']
        ctl(x); c = time.perf_counter(); p, sg = pay[i]; S[src[i]].pk.verify(sg, p); pend.append((p, sg, x)); im = G.arrive(x); cpu += time.perf_counter() - c
        if im: commit(x)
    if pend: commit(t[-1])
    stop = True; R.out = False; th.join(); 
    # audit against the roots recorded on chain
    rr = Rpc(20); first = int(rr.call('eth_call', {'to': addr, 'data': K.encode_abi('nextId', args=[acct.address])}, 'latest'), 16) - len(done); rng = np.random.default_rng(0); ok = bad = 0
    for _ in range(200):
        b = int(rng.integers(len(done))); it = done[b]; j = int(rng.integers(len(it['leaves']))); pf = proof(it['levels'], j)
        for tam in (0, 1):
            lf = it['leaves'][j]; lf = bytes([lf[0] ^ 1]) + lf[1:] if tam else lf
            v = int(rr.call('eth_call', {'to': addr, 'data': K.encode_abi('verify', args=[acct.address, first + b, leaf_hash(lf), pf, j])}, 'latest'), 16)
            if tam: bad += 1 - v
            else: ok += v
    rr.close(); ex = np.concatenate([it['tau'] - np.array(it['ts']) for it in done]); cf = np.concatenate([it['tc'] - np.array(it['ts']) for it in done])
    o = dict(scenario=name, readings=len(t), anchors=len(done), sent_readings=int(len(ex)), expo_commit=float(ex.mean()), expo_confirmed=float(cf.mean()), confirm_lag_wall=float(np.median([(it['tc'] - it['tau']) / SPEED for it in done])), max_lag_trace=float(max(it['tc'] - it['tau'] for it in done)), fails=fails, honest_ok=ok, tampered_rejected=bad, cpu_us_per_reading=1e6 * cpu / len(t), gas_per_reading=sum(it['gas'] for it in done) / len(t), sessions=R.conn)
    print(o, flush=True); return o
O = [replay('normal'), replay('uplink outage 20 min', outage=(900, 2100)), replay('one of four validators down', kill=(900, 2700, [4])), replay('two of four validators down 20 min', kill=(900, 2100, [3, 4]))]
pd.DataFrame(O).to_csv(OUT + 'tb_replay.csv', index=False); json.dump(res, open(OUT + 'tb_meta.json', 'w'))
