"""Choice of the advisor memory H and of the credit on the first halves of the development traces only."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import pandas as pd, exp_all as X; from shadow import run_shadow
R = []
for tr in ('INTEL', 'AMPDS-E', 'AMPDS-W'):
    t = X.load(tr); t = t[:len(t) // 2]
    for b in X.BETAS:
        f = X.opt(t, b)[0]; g = lambda **k: X.J(t, *run_shadow(t, b, **k), b) / f
        for H in (5, 10, 20, 50, 100, 200, 1000): R.append(dict(trace=tr, beta=b, kind='H', value=H, ratio=g(H=float(H), credit=20.)))
        for c in (1, 2, 5, 10, 20, 50, 100, 1000): R.append(dict(trace=tr, beta=b, kind='credit', value=c, ratio=g(credit=float(c))))
        R.append(dict(trace=tr, beta=b, kind='BAL', value=0, ratio=X.J(t, *X.run('BAL', t, b), b) / f))
D = pd.DataFrame(R); D.to_csv(X.OUT + 'dev_sweep.csv', index=False); print(D.groupby(['kind', 'value']).ratio.mean().round(4))
