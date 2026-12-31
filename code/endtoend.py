"""Cost from arrival when every reading first passes a serial signature check of s seconds (54-sensor gateway): policies act on verified readings.
reference: the best schedule that commits a reading only after its check (same processor)."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import numpy as np, pandas as pd; from numba import njit; import exp_all as X; from shadow import run_shadow
@njit(cache=False)
def serve(t, s):
    a = np.empty(len(t)); z = -1e18
    for i in range(len(t)): z = max(z, t[i]) + s; a[i] = z
    return a
if __name__ == '__main__':
    out = []
    for tr in X.TR:
        t = X.load(tr); h = len(t) // 2; y0, y = t[:h], t[h:] - t[h]
        for b in X.BETAS:
            for nm, s in (('25 MHz', .163), ('168 MHz, 2 wait states', .055)):
                v = serve(y, s); W = np.sum(v - y) / b; F = X.opt(v, b)[0] + W; Fi = X.opt(y, b)[0]
                for p in ('GUARD', 'BAL', 'FAB'):
                    a, an = run_shadow(v, b) if p == 'GUARD' else X.run(p, v, b, *( [X.tune(p, y0, b)] if p == 'FAB' else []))
                    c = X.J(v, a, an, b) + W; out.append(dict(trace=tr, beta=b, cpu=nm, policy=p, ratio=c / F, ratio_ideal=c / Fi, wait_share=W / F))
        print(tr, flush=True)
    D = pd.DataFrame(out); D.to_csv(os.path.dirname(os.path.abspath(__file__)) + '/../results/endtoend.csv', index=False)
    print(D.pivot_table(index=['cpu', 'beta'], columns='policy', values='ratio').round(3)); print(D.pivot_table(index=['cpu', 'beta'], values=['ratio_ideal', 'wait_share'], columns='policy').round(3)); print(D.groupby(['cpu', 'policy']).ratio.mean())
