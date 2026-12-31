"""First design (advisor at the verifier's priority) against the final one, correct and looping advisor."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from fw_run import *; import pandas as pd
T = ('--minutes', 3, '--beta', 120, '--start', 43200); K = [(p, l) for p in (2, 1) for l in (0, 2)]
r = many([((f'pr{p}_{l}', T, (f'-DADVPRIO={p}', f'-DFAULT={l}', '-DADVBUDGET=0')), dict(tmo=500)) for p, l in K], 2)
D = pd.DataFrame([dict(prio=p, loop=l > 0, wait_max=x['wait_max'], ratio=x['ratio'], ratio_rcv=x['ratio_rcv'], ok=x['service_ok']) for (p, l), x in zip(K, r)]); D.to_csv(J + '/results/adv_prio.csv', index=False); print(D)
