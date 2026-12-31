"""Temporary failure: an advisor trained on MEDELLIN sees MEDELLIN, another trace, and MEDELLIN again; credit renewed never or after every 500, 2000 or 8000 commits of the balance rule."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import numpy as np, pandas as pd, exp_all as X; from guards import sim, train, prefix, INF
t = X.load('MEDELLIN'); y0 = t[:len(t) // 2] - t[0]; y1 = t[len(t) // 2:] - t[len(t) // 2]; h = len(y1) // 2; R = []; nt = np.array([INF, INF, INF])
for b in (60., 600.):
    A = train(y0, b)
    for tr in ('INTEL', 'MILAN', 'KYOTO'):
        z = X.load(tr); z = z[len(z) // 2:] - z[len(z) // 2]; y = np.r_[y1[:h], y1[h - 1] + 10 * b + z]; e = y[-1] + 10 * b - y1[h]; y = np.r_[y, y1[h:] + e]; F = prefix(y, b)[0]; i, j = h - 1, h + len(z) - 1
        for nm, a in A.items():
            for g, r in (('none', 0), ('shadow', 0), ('shadow', 500), ('shadow', 2000), ('shadow', 8000)):
                o = sim(y, b, F, 1 if g == 'shadow' else 0, nt, *a[0], *a[1:5], 20., r)[4]; d = lambda p, q: (o[q, 0] - (o[p, 0] if p >= 0 else 0)) / (o[q, 1] - (o[p, 1] if p >= 0 else 0)); R.append(dict(beta=b, advisor=nm, then=tr, guard=g, renew=r, first=d(-1, i), other=d(i, j), back=d(j, len(y) - 1), total=d(-1, len(y) - 1)))
D = pd.DataFrame(R); D.to_csv(X.OUT + 'renewal.csv', index=False); print(D.groupby(['guard', 'renew'])[['first', 'other', 'back', 'total']].agg(['mean', 'max']).round(4).to_string()); print(D[D.then == 'INTEL'].round(3).to_string())
