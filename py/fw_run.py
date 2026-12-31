"""Builds a firmware variant, runs it on the emulated board and checks every batch and transaction against the input."""
import sys, os, json, subprocess, re; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); J = os.path.realpath(HERE + '/..')
sys.path.insert(0, HERE + '/../code'); import numpy as np
from concurrent.futures import ThreadPoolExecutor
import exp_all as X; from ledger import build_tree, leaf_hash; import rlp; from eth_account import Account
def go(name, trace, defs=(), tmo=240, shift=7, cfg=None):
    d = f'{J}/build/{name}'; os.makedirs(d, exist_ok=True)
    if not os.path.exists(d + '/trace.h'): subprocess.run([sys.executable, HERE + '/gen_trace.py', d + '/trace.h', *map(str, trace)], check=True, stdout=subprocess.DEVNULL)
    if cfg: open(d + '/cfg.h', 'w').write(cfg); defs = (*defs, '-include', d + '/cfg.h')                       # header written by the configuration tool
    r = subprocess.run(['bash', J + '/fw/build_fw.sh', d, d + '/fw.elf', *defs], capture_output=True, text=True); assert r.returncode == 0, r.stderr[-800:]
    for f in ('u0', 'u1'):
        if os.path.exists(f'{d}/{f}'): os.remove(f'{d}/{f}')
    p = subprocess.Popen(['qemu-system-arm', '-M', 'mps2-an385', '-nographic', '-monitor', 'none', '-serial', f'file:{d}/u0', '-serial', f'file:{d}/u1', '-semihosting-config', 'enable=on,target=native', '-icount', f'shift={shift},sleep=off', '-kernel', d + '/fw.elf'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try: p.wait(tmo); hang = False
    except subprocess.TimeoutExpired: p.kill(); p.wait(); hang = True
    return check(d, hang, name)
CREDIT = 20
def slack_ev(ev, beta, credit=CREDIT):
    """independent simulation of the guard's slack in exact ticks, from acceptance and commit times (a commit follows the readings of its own tick)"""
    top = (credit - 1) * beta; s = top; W = V = e = last = 0; low = s
    def go(t):
        nonlocal s, e, last
        x = V * (t - last); s = min(s + x - W * (t - last), top); e += x; last = t
    for t, k in ev:
        if V:
            q = last if e >= beta else last + -((e - beta) // V)
            if q < t or (k and q == t): go(q); s = min(s + beta, top); e = 0; V = 0
        go(t)
        if k: s -= beta; W = 0
        else: W += 1; V += 1
        low = min(low, s)
    return s, low
def balance(acc, beta):
    """cost of the balance rule on the recorded acceptance times alone; it knows nothing of the gateway's commits"""
    C = e = V = 0; last = None
    for t in map(int, acc):
        if V:
            q = 0 if e >= beta else -((e - beta) // V)
            if q < t - last: C += beta + e + V * q; e = V = 0
            else: e += V * (t - last)
        V += 1; last = t
    return (C + beta + e + V * (0 if e >= beta else -((e - beta) // V))) / beta
def check(d, hang, name):
    I = json.load(open(d + '/trace.h.json')); n0 = int(re.search(r'NONCE0 (\d+)u', open(d + '/trace.h').read()).group(1)); u0 = open(d + '/u0', errors='replace').read(); u1 = open(d + '/u1', errors='replace').read(); beta = I['beta']; o = dict(name=name, hang=hang, end='END ' in u0, fatal=(re.findall(r'FATAL.*|FAULT.*', u0) or [''])[0], removed='ADVISOR removed' in u0)
    m = re.search(r'END (.*)', u0)
    if m:
        w = m.group(1).split()
        try: o.update({w[i]: int(w[i + 1]) for i in range(0, len(w) - 1, 2)})
        except ValueError: o['end'] = False                                # final report corrupted by the fault
    # accepted readings in log order: index, acceptance, arrival.  After a reset a reading whose record was complete but not acknowledged is reported as D (stored before).
    R = {}; C = {}; same = True
    for l in u0.splitlines():
        if re.fullmatch(r'[RD] \d+ \d+ \d+', l): x = [int(v) for v in l.split()[1:]]; R.setdefault(x[0], x)
        elif re.fullmatch(r'C \d+ \d+ \d+ \d+ [0-9a-f]{64}', l): x = l.split()[1:]; same &= x[0] not in C or C[x[0]][2:] == x[2:]; C.setdefault(x[0], x)
    R = np.array(list(R.values()), dtype=np.int64).reshape(-1, 3); C = list(C.values())
    good = [i for i, k in enumerate(I['kind']) if k < 2]; o['readings'] = len(good); o['stored'] = len(R); ok = same and o['end'] and sorted(R[:, 0].tolist()) == good
    nxt = 1; roots = True; X_ = Xr = 0.
    for i, (id_, t, a, b, h) in enumerate(C):
        a, b = int(a), int(b); roots &= int(id_) == i + 1 and a == nxt and b <= len(R); nxt = b + 1
        if b <= len(R) and b >= a: roots &= build_tree([leaf_hash(bytes.fromhex(I['msg'][k])) for k in R[a - 1:b, 0]])[-1][0].hex() == h; X_ += float(np.sum(int(t) - R[a - 1:b, 1])); Xr += float(np.sum(int(t) - R[a - 1:b, 2]))
    o['roots_ok'] = bool(roots and nxt == len(R) + 1); gw = Account.from_key(I['key']).address; tx = set(); rogue = 0
    for l in u1.splitlines():
        q = l.split()
        try: raw = bytes.fromhex(q[2]); f = rlp.decode(raw); s = Account.recover_transaction(raw); i = int(q[1]) - 1; assert q[0] == 'T' and s == gw and f[5][4:36].hex() == C[i][4] and int.from_bytes(f[0], 'big') == i + n0; tx.add(i)
        except Exception: rogue += 1
    o['tx'] = len(tx); o['rogue'] = rogue
    if len(R) > 1:
        F = X.opt(R[:, 1] / 1000., beta)[0]; Fr = X.opt(np.sort(R[:, 2]) / 1000., beta)[0]; cost = len(C) + X_ / 1000 / beta; cr = len(C) + Xr / 1000 / beta; V = float((R[:, 1] - R[:, 2]).max()) / 1000; n = len(R); late = o.get('late_max', 0) / 1000 + .001
        # interleave readings and commits in log order: a commit comes after the readings of its batch
        ev = []; i = 0
        for (id_, t, a, b, h) in C: ev += [(int(q), 0) for q in R[int(a) - 1:int(b), 1]] + [(int(t), 1)]
        B_ = int(beta * 1000); S_, low = slack_ev(ev, B_); Bal = balance(R[:, 1], B_); lt = late * n / beta; wait = (Xr - X_) / 1000 / beta
        o.update(cost=cost, opt=F, bal=Bal, ratio=cost / F, bound=Bal + CREDIT + lt, cost_rcv=cr, opt_rcv=Fr, ratio_rcv=cr / Fr, ratio_own=cr / (F + wait), bound_rcv=Bal + wait + CREDIT + lt, V=V)
        o['budget_ok'] = bool(o['end'] and o.get('D', 0) - o.get('Dneg', 0) == S_); o['log_ok'] = bool(o.get('log_ok', 0))
    o['service_ok'] = bool(ok and o['roots_ok'] and len(tx) == len(C) and rogue == 0 and o.get('cost', 9e9) <= o.get('bound', 0) and o['cost_rcv'] <= o['bound_rcv'] and o.get('budget_ok') and not o.get('leak') and o.get('log_ok')); return o
def many(jobs, n=2):
    with ThreadPoolExecutor(n) as ex: return list(ex.map(lambda j: go(*j[0], **j[1]), jobs))
