"""Mis-set exchange rate, energy-exposure frontier and advisor use."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, exp_all as X
from shadow import run_shadow
TR = ['INTEL', 'AMPDS-E', 'AMPDS-W', 'MEDELLIN', 'MILAN', 'CAIRO', 'KYOTO']; R = []; F = []; U = []
for tr in TR:
    t = X.load(tr); x, y = t[:len(t) // 2], t[len(t) // 2:] - t[len(t) // 2]
    for b in X.BETAS:
        fo = X.opt(y, b)[0]
        for k in (.25, .5, 1, 2, 4):
            for p in ('BAL', 'GUARD'): R.append(dict(trace=tr, beta=b, k=k, policy=p, ratio=X.J(y, *X.run(p, y, b * k), b) / fo))
        u = run_shadow(y, b, full=True)[3]; U.append(dict(trace=tr, beta=b, rules_used=int((u > 0).sum()), share_balance=u[0] / u.sum()))
    if True:
        for b in (np.logspace(1.5, 5, 12) if tr == 'MILAN' else X.BETAS):
            for p in ('FP', 'FAB', 'BAL', 'GUARD'):
                a, an = X.run(p, y, b, X.tune(p, x, b)); F.append(dict(trace=tr, beta=b, policy=p, exp=np.mean(a - y), aph=len(an) / y[-1] * 3600))
            fo, a, k = X.opt(y, b); F.append(dict(trace=tr, beta=b, policy='OPT', exp=np.mean(a - y), aph=k / y[-1] * 3600))
pd.DataFrame(R).to_csv(X.OUT + 'misset.csv', index=False); pd.DataFrame(F).to_csv(X.OUT + 'frontier.csv', index=False); pd.DataFrame(U).to_csv(X.OUT + 'advisor_use.csv', index=False)
