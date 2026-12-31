"""Online anchoring policies and the offline optimum.

Cost model (normalised by the per-anchor energy E_a):
    J = K + (1/beta) * sum_i w_i (a_i - t_i),     beta = E_a / lambda  [reading*s]
where K is the number of anchors and a_i >= t_i is the anchor time of reading i.
Every policy returns `a` (anchor time per reading) and the array of anchor times.
All policies flush pending readings at the last arrival time t_N.
"""
import numpy as np
from numba import njit


# ----------------------------------------------------------------------------
# Proposed: balance rule (anchor when accumulated weighted exposure = c * beta)
# ----------------------------------------------------------------------------
@njit(cache=True)
def balance(t, w, beta, c=1.0, dmax=np.inf):
    n = t.shape[0]
    a = np.empty(n)
    anchors = []
    thr = c * beta
    start = 0          # index of first pending reading
    area = 0.0         # accumulated weighted exposure of pending readings
    W = 0.0            # total weight pending
    first_t = 0.0
    for k in range(n):
        tk = t[k]
        # before admitting reading k, check whether threshold is crossed in (t_{k-1}, t_k]
        if W > 0.0:
            dt = tk - t[k - 1]
            need = (thr - area) / W
            tau_dead = first_t + dmax
            tau = t[k - 1] + need
            if tau_dead < tau:
                tau = tau_dead
            if tau < tk:                      # a reading that arrives at the commit instant joins the batch
                for i in range(start, k):
                    a[i] = tau
                anchors.append(tau)
                start = k; area = 0.0; W = 0.0
            else:
                area += W * dt
        if W == 0.0:
            first_t = tk
        W += w[k]
    if start < n:
        for i in range(start, n):
            a[i] = t[n - 1]
        anchors.append(t[n - 1])
    return a, np.array(anchors)


@njit(cache=True)
def balance_random(t, w, beta, seed):
    """Randomised-threshold ablation: each phase draws z with density e^z/(e-1) on [0,1]."""
    np.random.seed(seed)
    n = t.shape[0]
    a = np.empty(n)
    anchors = []
    e = np.e
    u = np.random.random()
    thr = np.log(1.0 + u * (e - 1.0)) * beta
    start = 0; area = 0.0; W = 0.0
    for k in range(n):
        tk = t[k]
        if W > 0.0:
            dt = tk - t[k - 1]
            tau = t[k - 1] + (thr - area) / W
            if tau < tk:                      # a reading that arrives at the commit instant joins the batch
                for i in range(start, k):
                    a[i] = tau
                anchors.append(tau)
                start = k; area = 0.0; W = 0.0
                u = np.random.random()
                thr = np.log(1.0 + u * (e - 1.0)) * beta
            else:
                area += W * dt
        W += w[k]
    if start < n:
        for i in range(start, n):
            a[i] = t[n - 1]
        anchors.append(t[n - 1])
    return a, np.array(anchors)


# ----------------------------------------------------------------------------
# Baselines
# ----------------------------------------------------------------------------
@njit(cache=True)
def per_reading(t):
    return t.copy(), t.copy()


@njit(cache=True)
def fixed_period(t, T):
    """Anchor at multiples of T (empty epochs skipped; final flush at t_N)."""
    n = t.shape[0]
    a = np.empty(n)
    anchors = []
    k = 0
    while k < n:
        b = np.ceil(t[k] / T) * T
        j = k
        while j < n and t[j] <= b:
            j += 1
        tau = b if j < n else t[n - 1]
        for i in range(k, j):
            a[i] = tau
        anchors.append(tau)
        k = j
    return a, np.array(anchors)


@njit(cache=True)
def fixed_count(t, N):
    n = t.shape[0]
    a = np.empty(n)
    anchors = []
    k = 0
    while k < n:
        j = min(k + N, n)
        tau = t[j - 1]
        for i in range(k, j):
            a[i] = tau
        anchors.append(tau)
        k = j
    return a, np.array(anchors)


@njit(cache=True)
def value_threshold(t, w, theta):
    """Cumulative-value trigger (anchor once accumulated reading value >= theta)."""
    n = t.shape[0]
    a = np.empty(n)
    anchors = []
    k = 0
    while k < n:
        s = 0.0
        j = k
        while j < n:
            s += w[j]
            j += 1
            if s >= theta:
                break
        tau = t[j - 1]
        for i in range(k, j):
            a[i] = tau
        anchors.append(tau)
        k = j
    return a, np.array(anchors)


@njit(cache=True)
def count_or_timeout(t, N, D):
    """Block cutting as in Hyperledger Fabric ordering: N messages or timeout D
    measured from the first pending message.  N = huge gives pure max-age."""
    n = t.shape[0]
    a = np.empty(n)
    anchors = []
    k = 0
    while k < n:
        dead = t[k] + D
        j = k
        while j < n and j - k < N and t[j] <= dead:
            j += 1
        if j - k >= N:
            tau = t[j - 1]
        elif j == n:
            tau = t[n - 1]
        else:
            tau = dead
        for i in range(k, j):
            a[i] = tau
        anchors.append(tau)
        k = j
    return a, np.array(anchors)


@njit(cache=True)
def rate_adaptive(t, beta, alpha):
    """Rate-adaptive period: EWMA estimate r of the arrival rate, batch deadline
    sqrt(2 beta / r) from the first pending reading (steady-state optimum)."""
    n = t.shape[0]
    a = np.empty(n)
    anchors = []
    gap = 1.0
    if n > 1:
        gap = max((t[min(n - 1, 10)] - t[0]) / min(n - 1, 10), 1e-6)
    k = 0
    while k < n:
        r = 1.0 / max(gap, 1e-9)
        D = np.sqrt(2.0 * beta / r)
        dead = t[k] + D
        j = k
        while j < n and t[j] <= dead:
            if j > 0:
                g = t[j] - t[j - 1]
                gap = (1 - alpha) * gap + alpha * max(g, 1e-9)
            j += 1
        tau = dead if j < n else t[n - 1]
        if j == k:      # cannot happen, safety
            j = k + 1
        for i in range(k, j):
            a[i] = tau
        anchors.append(tau)
        k = j
    return a, np.array(anchors)


# ----------------------------------------------------------------------------
# Offline optimum: dynamic programme with monotone convex-hull trick, O(N)
# ----------------------------------------------------------------------------
@njit(cache=True)
def opt_offline(t, w, beta):
    n = t.shape[0]
    Wp = np.zeros(n + 1); Sp = np.zeros(n + 1)
    for i in range(n):
        Wp[i + 1] = Wp[i] + w[i]
        Sp[i + 1] = Sp[i] + w[i] * t[i]
    f = np.zeros(n + 1)
    arg = np.zeros(n + 1, np.int64)
    # lines: y = m*x + b with m = -Wp[i]/beta, b = f[i] + Sp[i]/beta  (i = group start - 1)
    M = np.empty(n + 1); B = np.empty(n + 1); I = np.empty(n + 1, np.int64)
    head = 0; tail = 0
    M[0] = 0.0; B[0] = 0.0; I[0] = 0; tail = 1
    for j in range(1, n + 1):
        x = t[j - 1]
        while tail - head >= 2 and M[head + 1] * x + B[head + 1] <= M[head] * x + B[head]:
            head += 1
        best = M[head] * x + B[head]
        f[j] = 1.0 + (x * Wp[j] - Sp[j]) / beta + best
        arg[j] = I[head]
        m = -Wp[j] / beta; b = f[j] + Sp[j] / beta
        while tail - head >= 2:
            m1 = M[tail - 2]; b1 = B[tail - 2]; m2 = M[tail - 1]; b2 = B[tail - 1]
            # remove middle line if it is never optimal
            if (b - b1) * (m1 - m2) <= (b2 - b1) * (m1 - m):
                tail -= 1
            else:
                break
        M[tail] = m; B[tail] = b; I[tail] = j; tail += 1
    # reconstruct
    a = np.empty(n)
    j = n
    nanch = 0
    while j > 0:
        i = arg[j]
        for k in range(i, j):
            a[k] = t[j - 1]
        j = i
        nanch += 1
    return f[n], a, nanch


def opt_bruteforce(t, w, beta):
    n = len(t)
    f = np.full(n + 1, np.inf); f[0] = 0
    for j in range(1, n + 1):
        for i in range(1, j + 1):
            c = 1 + np.sum(w[i - 1:j] * (t[j - 1] - t[i - 1:j])) / beta
            f[j] = min(f[j], f[i - 1] + c)
    return f[n]


# ----------------------------------------------------------------------------
def cost(t, w, a, anchors, beta):
    expo = float(np.sum(w * (a - t)))
    return len(anchors) + expo / beta, len(anchors), expo


@njit(cache=True)
def opt_quadratic(t, w, beta):
    """Textbook O(N^2) dynamic programme (prefix sums), used for runtime comparison."""
    n = t.shape[0]
    Wp = np.zeros(n + 1); Sp = np.zeros(n + 1)
    for i in range(n):
        Wp[i + 1] = Wp[i] + w[i]; Sp[i + 1] = Sp[i] + w[i] * t[i]
    f = np.full(n + 1, np.inf); f[0] = 0.0
    for j in range(1, n + 1):
        x = t[j - 1]
        for i in range(1, j + 1):
            c = f[i - 1] + 1.0 + (x * (Wp[j] - Wp[i - 1]) - (Sp[j] - Sp[i - 1])) / beta
            if c < f[j]:
                f[j] = c
    return f[n]
