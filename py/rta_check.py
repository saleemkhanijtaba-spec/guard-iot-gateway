"""Predicted response times against the emulated board, all sensors reporting at the same instant."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from fw_run import *; import pandas as pd; from config_tool import plan, header
K = [(n, l, b, 31.) for n in (8, 16, 32, 54, 64) for l in (0, 1) for b in (30, 600)] + [(54, 0, 5, 31.), (64, 0, 2, 31.), (64, 0, 9, 31.)] + [(64, 0, b, 31.) for b in (3, 4, 6, 7, 11, 13)] + [(96, 0, 600, 62.), (128, 0, 600, 62.)]
r = many([((f'rta{n}_{l}_{b}', ('--sync', n, '--minutes', 5, '--beta', b, '--period', T), (f'-DFAULT={2 * l}',)), dict(tmo=900, cfg=header(plan(n, T, b), n, b))) for n, l, b, T in K], 2); rows = []
for (n, l, b, T), x in zip(K, r):
    p = plan(sensors=n, beta=b, period=T, finality=5.0, board=True)
    rows.append(dict(sensors=n, loop=l, beta=b, period=T, service_ok=x['service_ok'], stored=x['stored'], readings=x['readings'], refused=x['refused'], wait_s=x['acc_max'] / 1e3, verified_s=x['wait_max'] / 1e3, wait_pred=p['burst'], job_ms=x['job_max'], job_pred=1e3 * p['core_job'], late_ms=x['closed_max'], stamp_ms=x['late_max'], late_pred=1e3 * p['lateness'], up_ms=x['up_max'], up_pred=1e3 * p['uplink'], ratio=x['ratio'], ratio_rcv=x['ratio_rcv'], ratio_own=x['ratio_own'], bound=x['bound'] / x['opt'], feasible=p['ok'], adv_used=x['adv_used'], batches=x['batches'], qhw=x['qhw'], stk_core=x['stk_core'], stk_verify=x['stk_verify'], stk_uplink=x['stk_uplink']))
D = pd.DataFrame(rows); D.to_csv(J + '/results/rta.csv', index=False); print(D.round(2).to_string())
