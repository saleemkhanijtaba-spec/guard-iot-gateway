"""Embedded cost experiments: per-reading instructions and cycle bounds, worst cases, memory, design space."""
import sys, os, json, subprocess; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from emulib import Emu; from wcet import Wcet; from hostlib import lib, run
import exp_all as X
from cryptography.hazmat.primitives import serialization as Z; from ledger import Sensor
R = HERE + '/../results/'; BD = HERE + '/../build/'; q16 = lambda y: np.floor(y * 1000).astype(np.uint64)
LB = {'advisor_arrive': [16, 29], 'advisor_propose': [29]}
E = {(c, v): Emu(f'{BD}bench_{c}{v}.elf', c) for c, v in (('m3', ''), ('m4', ''), ('m0plus', ''))}
# 1 --- real traffic
rows = []; N = 8000
for tr in X.TR:
    t = X.load(tr); y = t[len(t) // 2:][:N]; q = q16(y - y[0])
    for b in X.BETAS:
        B = int(b * 1000)
        for (c, v), e in E.items():
            e.call('b_init', B); r = e.stream(q)
            rows.append(dict(trace=tr, beta=b, core=c, variant='int-' + (v or 'bin'), part='guard', n=r['ig'].mean(), lo=r['gl'].mean(), hi=r['gh'].mean(), p99=np.percentile(r['gh'], 99), mx=int(r['gh'].max()), nmax=int(r['ig'].max())))
            if v == '': rows.append(dict(trace=tr, beta=b, core=c, variant='int', part='advisor', n=r['ia'].mean(), lo=r['al'].mean(), hi=r['ah'].mean(), p99=np.percentile(r['ah'], 99), mx=int(r['ah'].max()), nmax=int(r['ia'].max())))
        for c in ('m3', 'm4'):
            e = E[c, '']; e.call('b_init', B); q32 = q[:2000]; z = [e.call('b_direct', int(x)) for x in q32]; a = [e.call('b_direct_adv', int(x), B) for x in q32[:500]]
            for part, w in (('guard', z), ('advisor', a)):
                n, l, h = (np.array([k[i] for k in w]) for i in ('n', 'lo', 'hi')); rows.append(dict(trace=tr, beta=b, core=c, variant='double', part=part, n=n.mean(), lo=l.mean(), hi=h.mean(), p99=np.percentile(h, 99), mx=int(h.max()), nmax=int(n.max())))
        e = E['m3', '']
        for nm, f in (('BAL', lambda x: e.call('b_bal', int(x), B)), ('FAB', lambda x: e.call('b_fab', int(x), 100, B))):
            w = [f(x) for x in q[:1000]]; h = np.array([k['hi'] for k in w]); rows.append(dict(trace=tr, beta=b, core='m3', variant=nm, part='guard', n=np.mean([k['n'] for k in w]), lo=np.mean([k['lo'] for k in w]), hi=h.mean(), p99=np.percentile(h, 99), mx=int(h.max()), nmax=max(k['n'] for k in w)))
    print(tr, flush=True)
T = pd.DataFrame(rows); T.to_csv(R + 'emb_timing.csv', index=False)
print(T.groupby(['core', 'variant', 'part'])[['n', 'lo', 'hi', 'mx']].agg({'n': 'mean', 'lo': 'mean', 'hi': 'mean', 'mx': 'max'}).round(0))
# 2 --- hostile arrivals and advice: search for the most expensive step
from hostile import search
W = {'bin': (lambda w: {f: w.wcet(f) for f in ('b_guard', 'b_timer', 'b_advisor')})(Wcet(f'{BD}bench_m3.elf', LB))}; rows = [dict(variant='int', worst_seen=search(E['m3', ''], 'b_guard'), static=W['bin']['b_guard']), dict(variant='double', worst_seen=search(E['m3', ''], 'b_direct'))]
pd.DataFrame(rows).to_csv(R + 'emb_worst.csv', index=False); json.dump(W, open(R + 'wcet.json', 'w'), indent=1); print(rows, W)
# 3 --- cryptography
rows = []; s = Sensor(1); pk = s.pk.public_bytes(Z.Encoding.Raw, Z.PublicFormat.Raw); rng = np.random.default_rng(0)
for c in ('m0plus', 'm3', 'm4'):
    e = E[c, '']; e.call('b_init', 3600000); io = e.sym['io']; r = {k: [] for k in ('verify', 'leaf', 'root', 'tx')}
    for i in range(12): m = rng.bytes(32); _, g = s.report(m); e.write(io, g + pk + m); k = e.call('b_verify', stack=1); assert k['ret'] & 1; r['verify'].append(k)
    for i in range(1024): r['leaf'].append(e.call('b_leaf', stack=int(i % 128 == 127)))
    for n in (1, 3, 600, 1000):
        e.call('b_init', 3600000); [e.call('b_leaf') for _ in range(n)]; r['root'].append(e.call('b_root', stack=1))
    e.write(io, bytes(range(1, 33))); k = e.call('b_txinit', stack=1); assert k['ret'] & 1; r['txinit'] = [k]
    for i in range(12): e.write(io, bytes(range(1, 33)) + rng.bytes(200)); r['tx'].append(e.call('b_tx', i, stack=1))
    for op, z in r.items(): rows.append(dict(core=c, op=op, n=np.mean([k['n'] for k in z]), lo=np.mean([k['lo'] for k in z]), hi=np.mean([k['hi'] for k in z]), mx=max(k['hi'] for k in z), stack=max(k['stack'] for k in z)))
    e.call('b_init', 3600000); q = q16(X.load('CAIRO')[:300]); st = [0, 0]
    for x in q: st[0] = max(st[0], e.call('b_guard', int(x), 0, stack=1)['stack']); st[1] = max(st[1], e.call('b_advisor', int(x), 0, stack=1)['stack'])
    rows += [dict(core=c, op='guard', stack=st[0]), dict(core=c, op='advisor', stack=st[1])]
C = pd.DataFrame(rows); C.to_csv(R + 'emb_crypto.csv', index=False); print(C.round(0).to_string())
# 4 --- memory: symbol sizes
from elftools.elf.elffile import ELFFile
rows = []; G = {'guard': ('guard_', 'advance', 'drift', 'asked', 'shadow_due', 'top', 'cap'), 'advisor': ('advisor_', 'DEC'), 'direct': ('gd_', 'ad_')}
for c in ('m0plus', 'm3', 'm4'):
    f = ELFFile(open(f'{BD}bench_{c}.elf', 'rb')); S = [(y.name, y['st_size'], y['st_value']) for x in f.iter_sections() if x.name == '.symtab' for y in x.iter_symbols()]
    for k, p in G.items(): rows.append(dict(core=c, part=k, code=sum(z for n, z, a in S if n.startswith(p) and a < (1 << 20))))
    for n_, k in (('g', 'guard'), ('a', 'advisor'), ('mk', 'merkle')): rows.append(dict(core=c, part=k, ram=next(z for n, z, a in S if n == n_)))
M = pd.DataFrame(rows).groupby(['core', 'part']).sum().reset_index(); M.to_csv(R + 'emb_memory.csv', index=False); print(M)
