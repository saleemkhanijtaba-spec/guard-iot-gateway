"""The emulated gateway in real time against four live Besu validators: a relay forwards each signed transaction and answers when the receipt is there.
usage: live.py SCENARIO (plain | cut | restart)"""
import sys, os, json, time, socket, subprocess, threading, urllib.request; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); from fw_run import *
from web3 import Web3; import hashlib
SC = sys.argv[1]; key = hashlib.sha256(b'gateway').hexdigest(); acct = Account.from_key(key); B = HERE + '/../code/contracts/build/AnchorRegistry_sol_AnchorRegistry'; abi = json.load(open(B + '.abi')); code = open(B + '.bin').read().strip()
def rpc(m, *p, port=8542):
    q = urllib.request.Request(f'http://127.0.0.1:{port}', json.dumps(dict(jsonrpc='2.0', id=1, method=m, params=list(p))).encode(), {'Content-Type': 'application/json'}); r = json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=5))
    if 'error' in r: raise RuntimeError(r['error']['message'])
    return r['result']
def wait(h, to=60):
    t = time.time()
    while time.time() - t < to:
        r = rpc('eth_getTransactionReceipt', h)
        if r: return r
        time.sleep(.2)
    raise TimeoutError(h)
n0 = int(rpc('eth_getTransactionCount', acct.address, 'latest'), 16); w3 = Web3(); h = rpc('eth_sendRawTransaction', '0x' + bytes(acct.sign_transaction(dict(chainId=1337, gasPrice=0, value=0, nonce=n0, gas=3_000_000, data='0x' + code)).raw_transaction).hex()); addr = Web3.to_checksum_address(wait(h)['contractAddress']); K = w3.eth.contract(address=addr, abi=abi)
d = f'{J}/build/live_{SC}'; os.makedirs(d, exist_ok=True); nonce = n0 + 1; MIN = 8
subprocess.run([sys.executable, HERE + '/gen_trace.py', d + '/trace.h', '--minutes', str(MIN), '--beta', '30', '--registry', addr[2:], '--nonce', str(nonce)], check=True, stdout=subprocess.DEVNULL)
subprocess.run(['bash', J + '/fw/build_fw.sh', d, d + '/fw.elf', '-DLIVE=1'], check=True)
S = socket.socket(); S.bind(('127.0.0.1', 0)); S.listen(1); port = S.getsockname()[1]
if os.path.exists(d + '/u0'): os.remove(d + '/u0')
Q = subprocess.Popen(['qemu-system-arm', '-M', 'mps2-an385', '-nographic', '-monitor', 'none', '-serial', f'file:{d}/u0', '-serial', f'tcp:127.0.0.1:{port}', '-semihosting-config', 'enable=on,target=native', '-icount', 'shift=7,sleep=on', '-kernel', d + '/fw.elf'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
c, _ = S.accept(); t0 = time.time(); f = c.makefile('r'); L = open(d + '/u1', 'w'); seen = {}; sent = 0; lat = []; cut = (120, 180) if SC == 'cut' else (0, 0)
def serve(line):
    global sent
    q = line.split(); 
    if len(q) != 3 or q[0] != 'T': return
    sent += 1; a = time.time() - t0
    if cut[0] <= a < cut[1]: return                                       # uplink down: the message is lost, the gateway sends it again
    i, raw = int(q[1]), '0x' + q[2]
    if i not in seen: seen[i] = a; L.write(line); L.flush()
    try:
        try: h = rpc('eth_sendRawTransaction', raw)
        except RuntimeError as e: h = '0x' + Web3.keccak(hexstr=raw).hex().removeprefix('0x')      # already known or already mined
        wait(h, 20); lat.append(time.time() - t0 - a); c.sendall(b'D')
    except Exception as e: print('relay', e, flush=True)
if SC == 'validator':
    pid = int(open(sys.argv[2] + '/pid4').read()); threading.Timer(120, lambda: os.killpg(pid, 9)).start()
for line in f: serve(line)
Q.wait(60); L.close(); x = check(d, False, 'live_' + SC)
on = [K.decode_function_input] and [rpc('eth_call', dict(to=addr, data=K.encode_abi('batches', args=[acct.address, i])), 'latest') for i in range(x['batches'])]
roots = [l.split()[5] for l in open(d + '/u0', errors='replace') if l.startswith('C ')]; x.update(on_chain=sum(o[2:66] == r for o, r in zip(on, roots)), next_id=int(rpc('eth_call', dict(to=addr, data=K.encode_abi('nextId', args=[acct.address])), 'latest'), 16), sent=sent, final_s=float(np.median(lat)), final_max=float(max(lat)), wall=time.time() - t0, scenario=SC)
json.dump(x, open(J + f'/results/live_{SC}.json', 'w'), indent=1); print(x)
