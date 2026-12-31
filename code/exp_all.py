"""All trace experiments.  Usage: python exp_all.py [names]"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import energy as en
from guard import guard, bank, break_even, INF          # guard: earlier budget against the prefix optimum, kept as a comparison
from shadow import shadow, run_shadow
from policies import balance, opt_offline, fixed_period, fixed_count, count_or_timeout, rate_adaptive, per_reading
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = HERE + '/../results/'
TR = ['INTEL', 'AMPDS-E', 'AMPDS-W', 'MEDELLIN', 'MILAN', 'CAIRO', 'KYOTO']
BETAS = [60., 600., 3600., 21600.]
LOGT = np.logspace(0, 6, 73); LOGN = sorted(set(int(x) for x in np.logspace(0, 4, 49)))   # 12 values per decade for all
GRID = {'FP': list(LOGT), 'FC': sorted(set(int(x) for x in np.logspace(0, 4, 49))), 'AGE': list(LOGT),
        'FAB': [(n, d) for n in LOGN for d in LOGT], 'RAP': list(np.logspace(-3, -.05, 36))}
POL = ['PER', 'FP', 'FC', 'AGE', 'FAB', 'RAP', 'BE', 'BAL', 'GUARD']


def load(tr, key='t'):
    return np.load(f'{HERE}/../data/proc/{tr}.npz')[key].astype(float)


def J(t, a, an, b): return len(an) + float(np.sum(a - t)) / b


def run(p, t, b, q=None):
    if p == 'PER': return per_reading(t)
    if p == 'FP': return fixed_period(t, q)
    if p == 'FC': return fixed_count(t, int(q))
    if p == 'AGE': return count_or_timeout(t, 10**12, q)
    if p == 'FAB': return count_or_timeout(t, int(q[0]), q[1])
    if p == 'RAP': return rate_adaptive(t, b, q)
    if p == 'BE': return break_even(t, b, en.T_TAIL)
    if p == 'BAL': return balance(t, np.ones_like(t), b)
    if p == 'GUARD': return run_shadow(t, b)


def tune(p, t, b):
    if p not in GRID: return None
    c = [J(t, *run(p, t, b, q), b) for q in GRID[p]]
    return GRID[p][int(np.argmin(c))]


def opt(t, b): return opt_offline(t, np.ones_like(t), b)


def boot(x, rng, B=4000):
    m = x[rng.integers(0, len(x), (B, len(x)))].mean(1); return np.percentile(m, [2.5, 97.5])


def seg_anchors(a, ed):
    """anchors per segment; an anchor belongs to the segment of the last reading it commits"""
    last = np.r_[np.flatnonzero(np.diff(a) > 0), len(a) - 1]
    return np.histogram(last, bins=np.r_[ed[:-1], ed[-1]])[0]


def randomised():
    from policies import balance_random
    rows = []
    for tr in TR:
        t = load(tr); y = t[len(t) // 2:] - t[len(t) // 2]
        for b in BETAS:
            fo = opt(y, b)[0]
            rows.append(dict(trace=tr, beta=b, policy='RND', ratio=np.mean([J(y, *balance_random(y, np.ones_like(y), b, s), b) for s in range(10)]) / fo))
    pd.DataFrame(rows).to_csv(OUT + 'random.csv', index=False)


def hedge():
    """Randomised experts (multiplicative weights, eta = sqrt(8 ln m / H)) inside a budget of 2.1 F."""
    rows = []
    for tr in TR:
        t = load(tr); y = t[len(t) // 2:] - t[len(t) // 2]
        for b in BETAS:
            fo = opt(y, b)[0]; E = bank(b)
            r = [J(y, *guard(y, np.ones_like(y), b, E, 2.1, 50., True, 1., 64, np.sqrt(8 * np.log(len(E)) / 50), s)[:2], b) / fo for s in range(5)]
            rows.append(dict(trace=tr, beta=b, policy='HEDGE', ratio=np.mean(r)))
    pd.DataFrame(rows).to_csv(OUT + 'hedge.csv', index=False)


def half():
    rows, seg = [], []; rng = np.random.default_rng(1)
    for tr in TR:
        t = load(tr); h = len(t) // 2; x, y = t[:h], t[h:] - t[h]
        for b in BETAS:
            fo, ao, ko = opt(y, b)
            rows.append(dict(trace=tr, beta=b, policy='OPT', ratio=1., K=ko, expo=np.mean(ao - y), n=len(y), span=y[-1], param=''))
            S = {}
            for p in POL:
                q = tune(p, x, b); a, an = run(p, y, b, q); ex = a - y
                rows.append(dict(trace=tr, beta=b, policy=p, ratio=J(y, a, an, b) / fo, K=len(an), expo=ex.mean(), p99=np.percentile(ex, 99),
                                 xmax=ex.max(), n=len(y), span=y[-1], param=str(q), minGap=np.min(np.diff(an)) if len(an) > 1 else np.nan,
                                 below_tail=np.mean(np.diff(an) < en.T_TAIL) if len(an) > 1 else 0.))
                # cost increment on 20 contiguous segments of ONE continuous run
                ed = np.linspace(0, len(y), 21).astype(int)
                ca = np.array([np.sum(ex[ed[i]:ed[i + 1]]) / b + seg_anchors(a, ed)[i] for i in range(20)])
                S[p] = ca
            co = np.array([np.sum((ao - y)[ed[i]:ed[i + 1]]) / b + seg_anchors(ao, ed)[i] for i in range(20)])
            for p in POL[:-1]:
                idx = rng.integers(0, 20, (4000, 20))
                d = (S[p][idx].sum(1) - S['GUARD'][idx].sum(1)) / co[idx].sum(1)
                seg.append(dict(trace=tr, beta=b, policy=p, diff=(S[p].sum() - S['GUARD'].sum()) / co.sum(), lo=np.percentile(d, 2.5), hi=np.percentile(d, 97.5)))
            print(tr, b, {r['policy']: round(r['ratio'], 3) for r in rows[-9:]}, flush=True)
    pd.DataFrame(rows).to_csv(OUT + 'half.csv', index=False); pd.DataFrame(seg).to_csv(OUT + 'half_ci.csv', index=False)


def rolling():
    rows = []
    for tr in TR:
        t = load(tr); e = np.linspace(0, len(t), 7).astype(int)
        for k in range(1, 6):
            x = t[e[k - 1]:e[k]] - t[e[k - 1]]; y = t[e[k]:e[k + 1]] - t[e[k]]
            for b in BETAS:
                fo = opt(y, b)[0]
                for p in POL: rows.append(dict(trace=tr, fold=k, beta=b, policy=p, ratio=J(y, *run(p, y, b, tune(p, x, b)), b) / fo))
        print('rolling', tr, flush=True)
    pd.DataFrame(rows).to_csv(OUT + 'rolling2.csv', index=False)


def transfer():
    rows = []
    for b in BETAS:
        Y = {tr: load(tr) for tr in TR}
        F = {tr: opt(Y[tr][len(Y[tr]) // 2:] - Y[tr][len(Y[tr]) // 2], b)[0] for tr in TR}
        for A in TR:
            x = Y[A][:len(Y[A]) // 2]; q = {p: tune(p, x, b) for p in POL}
            for B in TR:
                if A == B: continue
                y = Y[B]; y = y[len(y) // 2:] - y[len(y) // 2]
                for p in POL: rows.append(dict(source=A, target=B, beta=b, policy=p, ratio=J(y, *run(p, y, b, q[p]), b) / F[B]))
                n, d = q['FAB']
                a, an = run_shadow(y, b, experts=[[float(n), d, INF]])
                rows.append(dict(source=A, target=B, beta=b, policy='GUARD(FAB)', ratio=J(y, a, an, b) / F[B]))
    pd.DataFrame(rows).to_csv(OUT + 'transfer2.csv', index=False)


def advice():
    """Guard with bad black-box advice, and the default advisor; own cost minus cost of the balance rule, over the run and over the worst interval."""
    rows = []
    for tr in TR:
        t = load(tr); y = t[len(t) // 2:] - t[len(t) // 2]
        for b in BETAS:
            fo = opt(y, b)[0]; bal = J(y, *run('BAL', y, b), b); A = {'always': [[1., INF, INF]], 'never': [[INF, INF, INF]], 'late': [[INF, 30 * b, INF]], 'huge count': [[1000., INF, INF]], 'learned': bank(b)}
            for nm, E in A.items():
                for tag in (True, False):
                    a, an, st, u = run_shadow(y, b, experts=E, guarded=tag, full=True); c = J(y, a, an, b); rows.append(dict(trace=tr, beta=b, advice=nm, guard=tag, ratio=c / fo, bal=bal / fo, excess=c - bal, interval=st[3], K=len(an), forced=st[0], vetoed=st[1]))
    pd.DataFrame(rows).to_csv(OUT + 'advice.csv', index=False)


def flood():
    rows = []; b = 3600.
    for tr in TR:
        t = load(tr); x, y = t[:len(t) // 2], t[len(t) // 2:] - t[len(t) // 2]
        if len(y) > 60000: y = y[:60000]
        T = y[-1]; n = len(y); q = {p: tune(p, x, b) for p in POL}
        for mode in ('poisson', 'timed'):
            for rho in (0, 1, 2, 4, 8, 16, 32):
                for s in range(5 if mode == 'poisson' else 1):
                    m = int(rho * n)
                    if mode == 'poisson': z = np.random.default_rng(s).uniform(0, T, m)
                    else:
                        # bursts spaced so that a burst of c readings reaches the balance point just before the next one
                        K = max(int(np.sqrt(m * T / b)), 1); z = np.repeat(np.arange(K) * T / K, int(np.ceil(m / K)))[:m] if m else np.empty(0)
                    o_ = np.argsort(np.r_[y, z], kind='stable'); v = np.r_[y, z][o_]; hon = o_ < n; fo = opt(v, b)[0]
                    for p in POL:
                        a, an = run(p, v, b, q[p])
                        rows.append(dict(trace=tr, mode=mode, rho=rho, seed=s, policy=p, K=len(an), n=len(v), T=T, ratio=J(v, a, an, b) / fo,
                                         honest_expo=float(np.mean((a - v)[hon])), bound_bal=1 + np.sqrt(len(v) * T / b), bound_guard=2 * np.sqrt(len(v) * T / b) + 22))
        print('flood', tr, flush=True)
    pd.DataFrame(rows).to_csv(OUT + 'flood2.csv', index=False)


def ablation():
    rows = []
    for tr in TR:
        t = load(tr); y = t[len(t) // 2:] - t[len(t) // 2]
        for b in BETAS:
            fo = opt(y, b)[0]; E = bank(b)
            V = {'full': dict(), 'no guard': dict(guarded=False), 'balance only': dict(experts=E[[0]]), 'thresholds only': dict(experts=E[:5]),
                 'counts only': dict(experts=E[np.r_[0, 5:16]]), 'ages only': dict(experts=E[np.r_[0, 16:29]]),
                 'H=10': dict(H=10.), 'H=200': dict(H=200.)} | {f'credit={k}': dict(credit=float(k)) for k in (1, 2, 5, 10, 50, 100, 1000)}
            for nm, kw in V.items(): rows.append(dict(trace=tr, beta=b, variant=nm, ratio=J(y, *run_shadow(y, b, **kw), b) / fo))
            c = [J(y, *run_shadow(y, b, experts=E[[i]], guarded=False), b) / fo for i in range(len(E))]
            rows.append(dict(trace=tr, beta=b, variant='best fixed rule (hindsight)', ratio=min(c)))
    r = load('MEDELLIN', 'raw'); r = np.sort(r); y = r[len(r) // 2:] - r[len(r) // 2]
    for b in BETAS:
        fo = opt(y, b)[0]
        for p in ('BAL', 'GUARD'): rows.append(dict(trace='MEDELLIN-raw-minute', beta=b, variant=p, ratio=J(y, *run(p, y, b), b) / fo))
    pd.DataFrame(rows).to_csv(OUT + 'ablation2.csv', index=False)


def cost():
    y = load('MEDELLIN'); rows = []; o = np.ones_like(y)
    for b in BETAS:
        for nm, f in (('BAL', lambda: balance(y, o, b)), ('FAB', lambda: count_or_timeout(y, 100, 600.)), ('GUARD', lambda: run_shadow(y, b)), ('GUARD, 1 rule', lambda: run_shadow(y, b, experts=bank(b)[[0]])), ('OPT', lambda: opt(y, b))):
            f(); q = []
            for _ in range(5): s = time.perf_counter(); f(); q.append(time.perf_counter() - s)
            rows.append(dict(beta=b, policy=nm, ns=1e9 * np.median(q) / len(y)))
    pd.DataFrame(rows).to_csv(OUT + 'cost2.csv', index=False)


if __name__ == '__main__':
    for f in (sys.argv[1:] or ['half', 'randomised', 'hedge', 'rolling', 'transfer', 'advice', 'flood', 'ablation', 'cost']):
        s = time.time(); globals()[f](); print(f, 'done %.0fs' % (time.time() - s), flush=True)
