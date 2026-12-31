"""GUARD: a commit scheduler that follows untrusted advice inside a budget set by a simulated balance rule.

The guard simulates the balance rule ("shadow") on the same readings.  slack = (shadow cost so far) - (own cost so far) + credit - 1, in anchors, where
cost so far is commits plus all exposure up to now, and slack is capped at credit - 1.  A commit is in budget while slack >= 0.  Advice is followed in budget;
a batch about to leave the budget is committed.  Out of budget the guard commits together with the shadow.  Then slack >= -1 always, and over EVERY interval
the own cost grows by at most credit more than the cost of the balance rule, for every input and every advisor.  Constant state, constant time per event."""
import numpy as np
from numba import njit
INF = 1e300


def bank(beta, kn=11, kd=13):
    """29 rules (count, age, exposure); rule 0 is the balance rule"""
    return np.array([(INF, INF, 1.)] + [(INF, INF, c) for c in (.125, .25, .5, 2.)] + [(float(2 ** k), INF, 4.) for k in range(kn)] + [(INF, beta * 2. ** -k, 4.) for k in range(kd)])


@njit(cache=True)
def _fire(first, last, A, W, e_D, e_c, beta):
    ta = first + e_D; tx = last + max(e_c - A, 0.) * beta / W
    return ta if ta < tx else tx


@njit(cache=True)
def shadow(t, w, beta, experts, credit=20., H=50., guarded=True, stick=1., eta=0., seed=0):
    if eta > 0: np.random.seed(seed)
    n = t.shape[0]; m = experts.shape[0]; a = np.empty(n); an = np.empty(n + 1); K = 0; EPS = 1e-9
    eC = np.zeros(m); eA = np.zeros(m); eW = np.zeros(m); en = np.zeros(m); ef = np.zeros(m); use = np.zeros(m)
    C = 0.; A = 0.; V = 0.; cnt = 0.; first = 0.; start = 0; e = 0; want = False      # own cost of closed batches, pending exposure and weight
    B = 0.; As = 0.; Vs = 0.; Bold = 0.; last = 0.; forced = 0; vetoed = 0; top = credit - 1.; sl = top; low = INF; hi = 0.; draw = 0.
    for k in range(n + 1):
        end = k == n; tk = t[k] if not end else t[n - 1]; cur = last
        while True:                                                                    # events in (last, tk)
            ts = cur + max(1. - As, 0.) * beta / Vs if Vs > 0 else INF; seg = ts if ts < tk else tk
            if V > 0:
                ta = cur if want else max(_fire(first, cur, A, V, experts[e, 1], experts[e, 2], beta), cur)
                if guarded:
                    r = (V - Vs) / beta
                    if sl >= -EPS:
                        tv = cur + max(sl, 0.) / r if r > 0 else INF; tau = min(ta, tv)
                    else: tv = tau = INF                                                  # out of budget: wait for the shadow's commit or the next reading
                else: tv = INF; tau = ta
                if tau < seg or (tau <= seg and tau < tk and ts > tau):
                    if tv < ta: forced += 1
                    C += 1. + A + V * (tau - cur) / beta; As += Vs * (tau - cur) / beta; sl = min(sl + (Vs - V) * (tau - cur) / beta, top) - 1.; an[K] = tau; K += 1; low = min(low, sl)
                    for i in range(start, k): a[i] = tau
                    A = 0.; V = 0.; cnt = 0.; start = k; want = False; cur = tau; continue
                if ta <= seg: 
                    if not want: vetoed += 1
                    want = True
            A += V * (seg - cur) / beta; As += Vs * (seg - cur) / beta; sl = min(sl + (Vs - V) * (seg - cur) / beta, top); cur = seg
            if ts < tk: B += 1. + As; As = 0.; Vs = 0.; sl = min(sl + 1., top)
            else: break
        if end: break
        for j in range(m):                                                             # rule simulators
            if eW[j] > 0:
                tj = _fire(ef[j], last, eA[j], eW[j], experts[j, 1], experts[j, 2], beta)
                if tj < tk: eC[j] += eW[j] * max(tj - last, 0.) / beta; eW[j] = 0.; eA[j] = 0.; en[j] = 0.
                else: d = eW[j] * (tk - last) / beta; eC[j] += d; eA[j] += d
        Vs += w[k]; dec = np.exp(-(B + As - Bold) / H); Bold = B + As
        for j in range(m):
            eC[j] *= dec
            if eW[j] == 0: eC[j] += 1.; ef[j] = tk
            eW[j] += w[k]; en[j] += 1.
            if en[j] >= experts[j, 0]: eW[j] = 0.; eA[j] = 0.; en[j] = 0.
        if V == 0:
            first = tk; b = e; want = False
            for j in range(m):
                if eC[j] < eC[b]: b = j
            if eta > 0:
                z = 0.
                for j in range(m): z += np.exp(-eta * (eC[j] - eC[b]))
                u = np.random.random() * z
                for j in range(m):
                    u -= np.exp(-eta * (eC[j] - eC[b]))
                    if u <= 0: e = j; break
            elif eC[b] + stick < eC[e]: e = b
            use[e] += 1.
        V += w[k]; cnt += 1.; last = tk
        if cnt >= experts[e, 0]: want = True
        if want:
            if not guarded or sl >= -EPS:
                C += 1. + A; sl -= 1.; low = min(low, sl); an[K] = tk; K += 1
                for i in range(start, k + 1): a[i] = tk
                A = 0.; V = 0.; cnt = 0.; start = k + 1; want = False
            else: vetoed += 1
        x = C + A - B - As; hi = min(hi, x) if k else x; draw = max(draw, x - hi)            # largest rise of own minus shadow cost over any interval between readings
    if V > 0:
        for i in range(start, n): a[i] = t[n - 1]
        an[K] = t[n - 1]; K += 1; C += 1. + A
    return a, an[:K].copy(), np.array([forced, vetoed, C - (B + As + (Vs > 0)), draw, low]), use


def run_shadow(t, beta, w=None, credit=20., H=50., guarded=True, experts=None, full=False):
    r = shadow(t, np.ones_like(t) if w is None else w, beta, bank(beta) if experts is None else np.array(experts, float), credit, H, guarded); return r if full else r[:2]
