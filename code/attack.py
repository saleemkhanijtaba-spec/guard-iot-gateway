"""White-box attack search.  The attacker knows the scheduler, its rules and memory and all honest
arrivals, and spends a fixed junk volume.  A schedule alternates two burst patterns in cycles; its six
parameters are searched (random, then local) separately against GUARD and against the balance rule."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, exp_all as X
b = 3600.; NR, NL = 200, 150; LO = np.array([0., 0., 0., 0., 0., 0.])


def junk(p, m, T):
    """p in [0,1]^6: bursts of pattern 1 and 2 (log), cycles (log), time share, volume share, phase"""
    cyc = int(round(10 ** (2.5 * p[2]))); s = .05 + .9 * p[3]; v = p[4]; L = T / cyc; z = []
    for sh, off, vol, q in ((s, 0., v, p[0]), (1 - s, s, 1 - v, p[1])):
        k = max(int(round(max(m, 1) ** q / cyc)), 1); u = int(round(m * vol / cyc))
        if u: st = np.arange(k) * sh * L / k + off * L; z.append((np.arange(cyc)[:, None] * L + st[np.minimum(np.arange(u) * k // u, k - 1)][None]).ravel())
    z = np.concatenate(z)[:m]; return (z + p[5] * b) % T


def score(p, y, m, pol, goal):
    T = y[-1]; v = np.sort(np.r_[y, junk(p, m, T)]); a, an = X.run(pol, v, b)
    r = X.J(v, a, an, b) / X.opt(v, b)[0]
    return (len(an) if goal == 'anchors' else r), len(an), r, len(v), T


if __name__ == '__main__':
    R = []; t0 = time.time()
    for tr in X.TR:
        t = X.load(tr); y = t[len(t) // 2:] - t[len(t) // 2]; y = y[:10000]; k0 = {p: len(X.run(p, y, b)[1]) for p in ('GUARD', 'BAL')}
        for rho in (8, 32):
            for pol in ('GUARD', 'BAL'):
                for goal in ('anchors', 'ratio'):
                    rng = np.random.default_rng(7); best = None
                    for i in range(NR + NL):
                        p = rng.random(6) if i < NR else np.clip(best[0] + rng.normal(0, .08, 6), 0, 1)
                        s = score(p, y, rho * len(y), pol, goal)
                        if best is None or s[0] > best[1][0]: best = (p, s)
                    _, K, r, n, T = best[1]; Q = np.sqrt(n * T / b)
                    R.append(dict(trace=tr, rho=rho, policy=pol, goal=goal, K=K, K0=k0[pol], mult=K / k0[pol], ratio=r, bound=(2 * Q + 22) if pol == 'GUARD' else 1 + Q, Q=Q, params=' '.join('%.3f' % z for z in best[0])))
        print(tr, round(time.time() - t0), flush=True); pd.DataFrame(R).to_csv(X.OUT + 'attack.csv', index=False)
