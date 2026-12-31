"""Embedded scheduler against the floating-point simulator on all 28 settings (second halves), 1 ms ticks."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import numpy as np, pandas as pd; from hostlib import lib, run; import exp_all as X; from shadow import run_shadow
L = lib(); R = []; CR = 20
for tr in X.TR:
    t = X.load(tr); y = t[len(t) // 2:] - t[len(t) // 2]
    for b in X.BETAS:
        F = X.opt(y, b)[0]; f = X.J(y, *run_shadow(y, b), b) / F; q = np.floor(y * 1000).astype(np.uint64); B = int(b * 1000); Fq = X.opt(q / 1000., b)[0]; bal = X.J(y, *X.run('BAL', y, b), b)
        z = [run(L, q, B, m) for m in (0, 1, 2, 3)]; assert all(r['worst'] <= CR + 1e-9 and r['zerr'] == 0 for r in z)
        R.append(dict(trace=tr, beta=b, sim=f, sync=z[0]['C'] / Fq, lag=z[1]['C'] / Fq, none=z[2]['C'] / Fq, hostile=z[3]['C'] / Fq, bal=bal / F, balgap=abs(z[0]['B'] - bal) / bal, excess=max(r['C'] - r['B'] for r in z), worst=max(r['worst'] for r in z))); print({k: v if isinstance(v, str) else round(v, 5) for k, v in R[-1].items()}, flush=True)
D = pd.DataFrame(R); D.to_csv(os.path.dirname(os.path.abspath(__file__)) + '/../results/equiv.csv', index=False)
print(D[['sim', 'sync', 'lag', 'none', 'hostile', 'bal']].mean(), (D['sync'] - D.sim).abs().max(), D.balgap.max(), D.excess.max(), D.worst.max())
