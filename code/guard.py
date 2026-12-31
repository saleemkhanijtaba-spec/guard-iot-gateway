"""GUARD: budget-guarded anchoring for a blockchain gateway.

Cost is measured in anchors: C = K + (1/beta) * sum_i w_i (a_i - t_i).
An *advisor* proposes when to commit.  The guard lets a proposal through only
while C <= gamma * F, where F is the optimum of the readings seen so far
(maintained online with a monotone convex hull, amortised O(1) per reading).
If the hull reaches cap_q lines it is restarted from F - 1, which keeps F a lower
bound on the optimum, so memory and time per arrival are bounded in the worst case.
Otherwise the batch is committed by the balance rule (exposure = 1 anchor).
"""
import numpy as np
from numba import njit

INF = 1e300


def bank(beta, kn=11, kd=13):
    """Expert bank in units of beta: balance thresholds, counts, ages, count+age."""
    E = [(INF, INF, 1.0)]                                  # expert 0 = balance rule
    E += [(INF, INF, c) for c in (0.125, 0.25, 0.5, 2.0)]
    E += [(float(2 ** k), INF, 4.0) for k in range(0, kn)]
    E += [(INF, beta * 2.0 ** (-k), 4.0) for k in range(0, kd)]
    return np.array(E)


@njit(cache=True)
def _fire(first, last, A, W, e_D, e_c, beta):
    """Earliest age/exposure trigger time of a rule with pending weight W."""
    ta = first + e_D
    tx = last + max(e_c - A, 0.0) * beta / W
    return ta if ta < tx else tx


@njit(cache=True)
def guard(t, w, beta, experts, gamma=2.0, H=50.0, guarded=True, stick=1.0, cap_q=64, eta=0.0, seed=0):
    if eta > 0: np.random.seed(seed)
    n = t.shape[0]
    m = experts.shape[0]
    a = np.empty(n)
    anchors = np.empty(n + 1)
    K = 0
    forced = 0; vetoed = 0; maxhull = 1
    use = np.zeros(m)
    # online optimum
    M = np.empty(n + 2); B = np.empty(n + 2)
    head = 0; tail = 1; M[0] = 0.0; B[0] = 0.0
    Wp = 0.0; Sp = 0.0; F = 0.0; base = 0.0; restarts = 0
    # expert simulators
    eC = np.zeros(m); eA = np.zeros(m); eW = np.zeros(m); en = np.zeros(m); ef = np.zeros(m)
    # own batch
    A = 0.0; W = 0.0; cnt = 0.0; first = 0.0; X = 0.0; start = 0; e = 0; want = False
    last = 0.0
    for k in range(n):
        tk = t[k]
        # ---- own timer between arrivals -------------------------------------------------
        if W > 0.0:
            Amax = gamma * F - (K + X + 1.0) if guarded else INF
            cap = max(1.0, Amax)
            tf = last + (cap - A) * beta / W if cap < INF else INF
            ta = last if want else _fire(first, last, A, W, experts[e, 1], experts[e, 2], beta)
            if ta < last: ta = last
            tau = INF
            if ta <= tf:
                Ata = A + W * (ta - last) / beta
                if Ata <= Amax + 1e-12:
                    tau = ta
                else:
                    if ta <= tk and not want: vetoed += 1
                    tau = tf
            else:
                tau = tf
            if tau < tk:
                if tau == tf: forced += 1
                X += A + W * (tau - last) / beta
                for i in range(start, k): a[i] = tau
                anchors[K] = tau; K += 1
                W = 0.0; A = 0.0; cnt = 0.0; start = k; want = False
            else:
                if ta <= tk: want = True
                A += W * (tk - last) / beta
        # ---- expert simulators ----------------------------------------------------------
        for j in range(m):
            if eW[j] > 0.0:
                tj = _fire(ef[j], last, eA[j], eW[j], experts[j, 1], experts[j, 2], beta)
                if tj < tk:
                    eC[j] += eW[j] * max(tj - last, 0.0) / beta
                    eW[j] = 0.0; eA[j] = 0.0; en[j] = 0.0
                else:
                    d = eW[j] * (tk - last) / beta
                    eC[j] += d; eA[j] += d
        # ---- online optimum of the first k+1 readings -----------------------------------
        Wp += w[k]; Sp += w[k] * tk
        while tail - head >= 2 and M[head + 1] * tk + B[head + 1] <= M[head] * tk + B[head]:
            head += 1
        Fn = 1.0 + (tk * Wp - Sp) / beta + M[head] * tk + B[head]
        mm = -Wp / beta; bb = Fn + Sp / beta
        while tail - head >= 2:
            if (bb - B[tail - 2]) * (M[tail - 2] - M[tail - 1]) <= (B[tail - 1] - B[tail - 2]) * (M[tail - 2] - mm):
                tail -= 1
            else:
                break
        M[tail] = mm; B[tail] = bb; tail += 1
        if tail - head > maxhull: maxhull = tail - head
        Fn = max(base + Fn, F)
        if tail - head >= cap_q:
            base = Fn - 1.0; head = 0; tail = 1; M[0] = 0.0; B[0] = 0.0; Wp = 0.0; Sp = 0.0; restarts += 1
        dec = np.exp(-max(Fn - F, 0.0) / H)
        F = Fn
        for j in range(m):
            eC[j] *= dec
            if eW[j] == 0.0:
                eC[j] += 1.0; ef[j] = tk
            eW[j] += w[k]; en[j] += 1.0
            if en[j] >= experts[j, 0]:
                eW[j] = 0.0; eA[j] = 0.0; en[j] = 0.0
        # ---- admit reading into own batch -----------------------------------------------
        if W == 0.0:
            first = tk
            b = e
            for j in range(m):
                if eC[j] < eC[b]: b = j
            if eta > 0:                                   # multiplicative weights over the same rules
                z = 0.0
                for j in range(m): z += np.exp(-eta * (eC[j] - eC[b]))
                u = np.random.random() * z
                for j in range(m):
                    u -= np.exp(-eta * (eC[j] - eC[b]))
                    if u <= 0.0: e = j; break
            elif eC[b] + stick < eC[e]: e = b
            use[e] += 1.0
            want = False
        W += w[k]; cnt += 1.0
        last = tk
        if cnt >= experts[e, 0]: want = True
        if want:
            if (not guarded) or (K + X + 1.0 + A <= gamma * F + 1e-12):
                X += A
                for i in range(start, k + 1): a[i] = tk
                anchors[K] = tk; K += 1
                W = 0.0; A = 0.0; cnt = 0.0; start = k + 1; want = False
            else:
                vetoed += 1
    if W > 0.0:
        for i in range(start, n): a[i] = t[n - 1]
        anchors[K] = t[n - 1]; K += 1
    return a, anchors[:K].copy(), np.array([forced, vetoed, maxhull, restarts], dtype=np.float64), use


def run_guard(t, beta, w=None, gamma=2.0, H=50.0, guarded=True, experts=None, full=False):
    w = np.ones_like(t) if w is None else w
    r = guard(t, w, beta, bank(beta) if experts is None else np.array(experts, float), gamma, H, guarded)
    return r if full else r[:2]


@njit(cache=True)
def break_even(t, beta, Ttail):
    """Break-Even rule of Sehati and Ghaderi (INFOCOM 2017): commit when priced
    delay equals the radio energy since the last commit, min(tau, Ttail)/Ttail."""
    n = t.shape[0]; a = np.empty(n); an = np.empty(n + 1); K = 0
    g = -1e18; A = 0.0; W = 0.0; start = 0; last = 0.0
    for k in range(n):
        tk = t[k]
        if W > 0:
            # solve A + W (x-last)/beta = min(x-g, T)/T on [last, tk]
            s = W / beta; tau = 1e300
            x1 = last + (1.0 - A) / s
            if x1 >= g + Ttail and x1 >= last: tau = x1
            den = s - 1.0 / Ttail
            if den > 0:
                x0 = (s * last - A - g / Ttail) / den
                if x0 >= last and x0 <= g + Ttail and x0 < tau: tau = x0
            if tau < tk:
                for i in range(start, k): a[i] = tau
                an[K] = tau; K += 1; g = tau; A = 0.0; W = 0.0; start = k
            else:
                A += s * (tk - last)
        W += 1.0; last = tk
    if W > 0:
        for i in range(start, n): a[i] = t[n - 1]
        an[K] = t[n - 1]; K += 1
    return a, an[:K].copy()
