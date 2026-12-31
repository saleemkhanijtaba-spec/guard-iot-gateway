"""Credit renewal in the C scheduler (compile option G_RENEW): a commit count tuned on MEDELLIN sees MEDELLIN, a foreign trace and MEDELLIN again."""
import sys, os, subprocess; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import numpy as np, pandas as pd; from hostlib import lib, run; import exp_all as X
J = HERE + '/..'; R = []; L = {}
for M in (0, 2000):
    subprocess.run(f'gcc -O2 -DG_RENEW={M}u -shared -fPIC -o host/run_r{M}.so host/run.c fw/guard.c fw/advisor.c', shell=True, check=True, cwd=J); L[M] = lib(f'run_r{M}.so')
t = X.load('MEDELLIN'); y0 = t[:len(t) // 2] - t[0]; y1 = t[len(t) // 2:] - t[len(t) // 2]; h = len(y1) // 2
def bal(y, b):
    """balance rule: commit instants, independent of the C code (ms)"""
    c = []; e = 0; W = 0; p = y[0]
    for v in y:
        if W:
            q = 0 if e >= b else -(-(b - e) // W)
            if q < v - p: c.append(p + q); e = 0; W = 0
            else: e += W * (v - p)
        W += 1; p = v
    return np.array(c, np.int64)
def cost(y, an, b, lo, hi):
    """cost of the commits and waits of the readings lo..hi-1"""
    k = np.searchsorted(an, y[lo:hi], side='left'); k = np.minimum(k, len(an) - 1); return len(np.unique(k)) + np.maximum(an[k] - y[lo:hi], 0).sum() / b
for b in (60, 600):
    B = b * 1000; q0 = np.floor(y0 * 1000).astype(np.int64); best = min((cost(q0, np.append(q0[n - 1::n], q0[-1]), B, 0, len(q0)), n) for n in sorted({int(round(10 ** (k / 12))) for k in range(0, 43)}))[1]
    for tr in ('INTEL', 'MILAN', 'KYOTO'):
        z = X.load(tr); z = z[len(z) // 2:] - z[len(z) // 2]; y = np.r_[y1[:h], y1[h - 1] + 10 * b + z]; e = y[-1] + 10 * b - y1[h]; q = np.floor(np.r_[y, y1[h:] + e] * 1000).astype(np.int64); i, j, n = h, h + len(z), len(q); ba = np.append(bal(q, B), q[-1] + B)
        for M in (0, 2000):
            r = run(L[M], q, B, 4, seed=best); an = r['an'].astype(np.int64); f = lambda a, c: cost(q, an, B, a, c) / cost(q, ba, B, a, c); m = len(ba)
            assert r['C'] <= r['B'] + 20 * (1 + (m // M if M else 0)) + 1e-6
            R.append(dict(beta=b, count=best, then=tr, renew=M, first=f(0, i), other=f(i, j), back=f(j, n), total=f(0, n), shadow_commits=m)); print({k: round(v, 4) if isinstance(v, float) else v for k, v in R[-1].items()}, flush=True)
D = pd.DataFrame(R); D.to_csv(J + '/results/renew_c.csv', index=False); print(D.groupby('renew')[['first', 'other', 'back', 'total']].mean().round(4).to_string())
for M in (0, 2000): os.remove(f'{J}/host/run_r{M}.so')
