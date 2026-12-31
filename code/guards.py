"""Different guards around the same untrusted advisors, and trained advisors with a timer.
guards: none | shadow (this work) | prefix (budget 2 x optimum of the readings so far, else balance rule) | clamp (a batch may close only at an exposure of 1/2 to 2 commits) | switch (shadow budget, but the balance rule for ever after the first intervention)
advisors: fixed triples (count, age, exposure) or a decision tree that is asked at each reading and also sets an exposure at which its timer fires."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import numpy as np, pandas as pd; from numba import njit
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor; import exp_all as X; from learned_util import prefix, feat, rows
INF = 1e300; NONE = (np.array([-1]), np.array([-1]), np.array([0]), np.array([0.]), np.array([0.])); G = dict(none=0, shadow=1, prefix=2, clamp=3, switch=4)
@njit(cache=True)
def sim(t, beta, F, guard, trip, L, R, T, TH, V, kind, th1, th2, capx, credit=20., renew=0):
    """renew: full credit again after so many commits of the balance rule (0: never).  kind 0: triple; 1: tree votes; 2: tree predicts the next gap in units of beta.  returns cost, commits, commits not asked for, largest rise over the balance rule, cost and shadow cost after each reading"""
    n = len(t); K = 0; C = 0.; k = 0; A = 0.; s1 = s2 = beta; t0 = 0.; o = np.empty(7); want = False; forced = 0; top = credit - 1.; sl = top; As = 0.; Vs = 0.; B = 0.; EPS = 1e-9; hi = 0.; draw = 0.; off = False; out = np.empty((n, 2)); nb = 0
    cnt, age, ex = trip[0], trip[1], (trip[2] if kind == 0 else capx)
    for j in range(n):
        g = t[j] - t[j - 1] if j else beta; cur = t[j - 1] if j else t[0]
        while True:
            ts = cur + max(1. - As, 0.) * beta / Vs if Vs > 0 else INF; seg = min(ts, t[j])
            if k:
                e_ = 1. if off else ex; ta = cur if want else max(min(t0 + (INF if off else age), cur + max(e_ - A, 0.) * beta / k), cur); r = (k - Vs) / beta
                if guard == 0 or off: tau = ta; tv = INF
                elif guard == 1 or guard == 4:
                    if sl >= -EPS: tv = cur + max(sl, 0.) / r if r > 0 else INF; tau = min(ta, tv)
                    else: tv = tau = INF
                elif guard == 2:
                    am = 2 * F[j] - C - 1.; lim = am if am >= 1. else 1.; tv = cur + max(lim - A, 0.) * beta / k; tau = ta if ta <= tv and A + (ta - cur) * k / beta <= am + EPS else tv
                else: tv = cur + max(2. - A, 0.) * beta / k; tau = min(max(ta, cur + max(.5 - A, 0.) * beta / k), tv)
                if tau < t[j] and tau <= seg:
                    if tau < ta or (guard and tau > ta): forced += 1; off = off or guard == 4
                    if tv < ta: off = off or guard == 4
                    C += 1. + A + k * (tau - cur) / beta; As += Vs * (tau - cur) / beta; sl = min(sl + (Vs - k) * (tau - cur) / beta, top) - 1.; K += 1; k = 0; A = 0.; want = False; cur = tau; continue
                if ta <= seg: want = True
            A += k * (seg - cur) / beta; As += Vs * (seg - cur) / beta; sl = min(sl + (Vs - k) * (seg - cur) / beta, top); cur = seg
            if ts < t[j]: B += 1. + As; As = 0.; Vs = 0.; sl = min(sl + 1., top); nb += 1; sl = top if renew and nb % renew == 0 else sl
            else: break
        if j: s1 += .3 * (g - s1); s2 += .03 * (g - s2)
        if not k: t0 = t[j]; want = False
        k += 1; Vs += 1.
        if off: ask = False
        elif kind == 0: ask = k >= cnt
        else:
            feat(o, k, A, g, s1, s2, t[j] - t0, beta); i = 0
            while L[i] >= 0: i = L[i] if np.float32(o[T[i]]) <= TH[i] else R[i]
            ask = V[i] > .5 if kind == 1 else (V[i] * k > th1 or A + V[i] * k > th2)
        want = want or ask
        if want:
            ok = guard == 0 or off or (guard in (1, 4) and sl >= -EPS) or (guard == 2 and C + 1. + A <= 2 * F[j + 1] + EPS) or (guard == 3 and A >= .5)
            if ok: C += 1. + A; K += 1; sl -= 1.; k = 0; A = 0.; want = False
            elif guard == 4: off = True; want = A >= 1.
        out[j, 0] = C + A; out[j, 1] = B + As; x = C + A - B - As; hi = min(hi, x) if j else x; draw = max(draw, x - hi)
    if k: C += 1. + A; K += 1
    return C, K, forced, draw, out
def train(y, b, seed=0):
    """both advisors, fitted and tuned on y only.  returns {name: (tree arrays, kind, th1, th2, exposure of the timer)}"""
    y = y[:200000]; f, arg = prefix(y, b); last = np.zeros(len(y), bool); j = len(y)
    while j > 0: last[j - 1] = True; j = arg[j]
    O = rows(y, b, last); z = y[:60000]; fz = f; nt = np.array([INF, INF, INF]); CAP = (1., 1.5, 2., 4., 8.); out = {}
    m = DecisionTreeClassifier(max_depth=6, min_samples_leaf=20, random_state=seed).fit(O, last); q = m.tree_; v = q.value[:, 0, :]; V = (v[:, 1] > v[:, 0] if v.shape[1] == 2 else np.full(len(v), bool(m.classes_[0]))).astype(float); P = (q.children_left, q.children_right, q.feature, q.threshold, V)
    c = min((sim(z, b, fz, 0, nt, *P, 1, 0., 0., c)[0], c) for c in CAP)[1]; out['imitator'] = (P, 1, 0., 0., c, q.node_count)
    m = DecisionTreeRegressor(max_depth=6, min_samples_leaf=20, random_state=seed).fit(O[:-1], np.minimum(np.diff(y) / b, 8.)); q = m.tree_; P = (q.children_left, q.children_right, q.feature, q.threshold, q.value[:, 0, 0])
    _, a1, a2, c = min((sim(z, b, fz, 0, nt, *P, 2, a1, a2, c)[0], a1, a2, c) for a1 in (.03, .1, .2, .3, .5, .7, 1., 1.5, 3.) for a2 in (.1, .3, .5, .7, 1., 1.5, 2., 4., 50.) for c in CAP); out['predictor'] = (P, 2, a1, a2, c, q.node_count)
    return out
if __name__ == '__main__':
    OUT = X.OUT; H = {tr: (lambda t: (t[:len(t) // 2] - t[0], t[len(t) // 2:] - t[len(t) // 2]))(X.load(tr)) for tr in X.TR}; H['MEDELLIN, raw minutes'] = (lambda t: (t[:len(t) // 2] - t[0], t[len(t) // 2:] - t[len(t) // 2]))(np.sort(X.load('MEDELLIN', 'raw'))); r = []; nt = np.array([INF, INF, INF]); drift = []
    for b in X.BETAS:
        F = {tr: prefix(H[tr][1], b)[0] for tr in H}; BAL = {tr: X.J(H[tr][1], *X.run('BAL', H[tr][1], b), b) for tr in H}; adv = {tr: train(H[tr][0], b) for tr in H}; fab = {tr: X.tune('FAB', H[tr][0], b) for tr in X.TR}
        def go(name, src, tg, trip, spec):
            y = H[tg][1]
            for g, gi in G.items(): c = sim(y, b, F[tg], gi, trip, *spec); r.append(dict(beta=b, advisor=name, source=src, target=tg, guard=g, ratio=c[0] / F[tg][-1], bal=BAL[tg] / F[tg][-1], excess=c[0] - BAL[tg], interval=c[3], K=c[1], forced=c[2]))
        for tg in X.TR:
            for nm, tr3 in dict(always=(1., INF, INF), never=(INF, INF, INF), late=(INF, 30 * b, INF), count1000=(1000., INF, INF)).items(): go(nm, '', tg, np.array(tr3), (*NONE, 0, 0., 0., INF))
            for src in X.TR:
                if src != tg: go('fab', src, tg, np.array([float(fab[src][0]), float(fab[src][1]), INF]), (*NONE, 0, 0., 0., INF))
                for nm, a in adv[src].items(): go(nm, src, tg, nt, (*a[0], *a[1:5]))
        tg = 'MEDELLIN, raw minutes'
        for nm, a in adv[tg].items(): go(nm, tg, tg, nt, (*a[0], *a[1:5]))
        for p in ('GUARD', 'FAB'): y = H[tg][1]; r.append(dict(beta=b, advisor=p, source=tg, target=tg, guard='', ratio=X.J(y, *X.run(p, y, b, X.tune(p, H[tg][0], b)), b) / F[tg][-1], bal=BAL[tg] / F[tg][-1]))
        # change of traffic: trained on MEDELLIN, used on its second half and then on another trace
        for tr2 in ('INTEL', 'MILAN', 'KYOTO', 'AMPDS-W'):
            y1 = H['MEDELLIN'][1]; y2 = H[tr2][1]; y = np.r_[y1, y1[-1] + 10 * b + y2]; Fj = prefix(y, b)[0]
            for nm, a in adv['MEDELLIN'].items():
                for g in ('none', 'shadow', 'prefix'):
                    o = sim(y, b, Fj, G[g], nt, *a[0], *a[1:5])[4]; n1 = len(y1); drift.append(dict(beta=b, advisor=nm, then=tr2, guard=g, before=o[n1 - 1, 0], bal_before=o[n1 - 1, 1], after=o[-1, 0] - o[n1 - 1, 0], bal_after=o[-1, 1] - o[n1 - 1, 1]))
        print(b, {t_: {n_: (a_[2], a_[3], a_[4], a_[5]) for n_, a_ in adv[t_].items()} for t_ in adv}, flush=True)
    D = pd.DataFrame(r); D.to_csv(OUT + 'guards.csv', index=False); Z = pd.DataFrame(drift); Z.to_csv(OUT + 'drift.csv', index=False)
    D['own'] = D.source == D.target; print(D.pivot_table(index=['advisor', 'own'], columns='guard', values='ratio', aggfunc=['mean', 'max']).round(3).to_string()); print(D[D.guard == 'shadow'][['excess', 'interval']].max())
    Z['r1'] = Z.before / Z.bal_before; Z['r2'] = Z.after / Z.bal_after; print(Z.pivot_table(index=['advisor', 'then'], columns='guard', values=['r1', 'r2']).round(3).to_string())
