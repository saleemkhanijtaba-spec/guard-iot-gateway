"""CPU time of the streaming Python controller alone (no crypto)."""
import json, os, time, numpy as np
from gateway import Guard
H = os.path.dirname(os.path.abspath(__file__)); r = {}
for tr in ('INTEL', 'MILAN'):
    t = np.load(H + f'/../data/proc/{tr}.npz')['t'].astype(float)[:20000]; q = []
    for _ in range(5):
        G = Guard(3600.); s = time.process_time()
        for x in t:
            d = G.deadline()
            if d is not None and d < x: G.committed(d)
            if G.arrive(x): G.committed(x)
        q.append(1e6 * (time.process_time() - s) / len(t))
    r[tr] = float(np.median(q))
r['us_per_reading'] = max(r.values()); json.dump(r, open(H + '/../results/py_cpu.json', 'w')); print(r)
