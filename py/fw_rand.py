"""random memory writes by the advisor: ten random streams, with and without memory protection"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from fw_run import *; import pandas as pd
T = ('--minutes', 3, '--beta', 120, '--start', 43200); K = [(p, s) for s in range(1, 11) for p in (1, 0)]
r = many([((f'w{p}_{s}', T, ('-DFAULT=5', f'-DPROTECT={p}', f'-DRSEED={s}u')), dict(tmo=300 if p else 60)) for p, s in K], 2)
D = pd.DataFrame([dict(protected=p, seed=s, **x) for (p, s), x in zip(K, r)]); D.to_csv(J + '/results/fw_rand.csv', index=False); print(D.groupby('protected').service_ok.sum())
