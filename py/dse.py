"""Design space of the C scheduler: credit and clock tick against cost ratio, and the ratio under hostile advice."""
import sys, os, subprocess; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import numpy as np, pandas as pd; from hostlib import lib, run; import exp_all as X
J = HERE + '/..'; rows = []; K = [(tr, b) for tr in X.TR for b in X.BETAS]; Y = {tr: (lambda t: t[len(t) // 2:] - t[len(t) // 2])(X.load(tr)) for tr in X.TR}; F = {k: X.opt(Y[k[0]], k[1])[0] for k in K}
for c in (1, 2, 5, 10, 20, 50, 100, 1000):
    subprocess.run(f'gcc -O2 -DG_CREDIT={c}u -shared -fPIC -o host/run_c{c}.so host/run.c fw/guard.c fw/advisor.c', shell=True, check=True, cwd=J); L = lib(f'run_c{c}.so'); a = []; h = []
    for k in K: q = np.floor(Y[k[0]] * 1000); r = run(L, q, int(k[1] * 1000)); z = run(L, q, int(k[1] * 1000), 3); assert max(r['worst'], z['worst']) <= c + 1e-9; a.append(r['C'] / F[k]); h.append(z['C'] / F[k])
    rows.append(dict(kind='credit', value=c, ratio=np.mean(a), worst=np.max(a), hostile=np.mean(h), hostile_max=np.max(h))); print(rows[-1], flush=True); os.remove(f'{J}/host/run_c{c}.so')
L = lib()
for tick in (0.001, .01, .1, 1., 3., 10.):
    c = []
    for tr, b in K:
        q = np.ceil(Y[tr] / tick - 1e-9).astype(np.uint64); r = run(L, q, int(round(b / tick))); an = r['an'] * tick; ix = np.searchsorted(r['an'], q, side='left'); a = np.maximum(an[ix], Y[tr]); c.append((r['K'] + np.sum(a - Y[tr]) / b) / F[tr, b])       # true cost: readings wait since their true arrival
    rows.append(dict(kind='tick', value=tick, ratio=np.mean(c), worst=np.max(c))); print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(J + '/results/dse.csv', index=False)
