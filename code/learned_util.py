"""Offline optimum of every prefix, and the features of the trained advisors."""
import numpy as np; from numba import njit
@njit(cache=True)
def prefix(t, beta):
    n = len(t); f = np.zeros(n + 1); arg = np.zeros(n + 1, np.int64); M = np.empty(n + 1); B = np.empty(n + 1); I = np.zeros(n + 1, np.int64); h = 0; e = 1; M[0] = 0; B[0] = 0; S = 0.
    for j in range(1, n + 1):
        x = t[j - 1]; S += x
        while e - h >= 2 and M[h + 1] * x + B[h + 1] <= M[h] * x + B[h]: h += 1
        f[j] = 1 + (x * j - S) / beta + M[h] * x + B[h]; arg[j] = I[h]; m = -j / beta; b = f[j] + S / beta
        while e - h >= 2 and (b - B[e - 2]) * (M[e - 2] - M[e - 1]) <= (B[e - 1] - B[e - 2]) * (M[e - 2] - m): e -= 1
        M[e] = m; B[e] = b; I[e] = j; e += 1
    return f, arg
@njit(cache=True)
def feat(o, n, A, gap, s1, s2, age, beta): o[0] = np.log2(n); o[1] = min(A, 8.); o[2] = np.log2(gap / beta + 1e-9); o[3] = np.log2(s1 / beta + 1e-9); o[4] = np.log2(s2 / beta + 1e-9); o[5] = np.log2(age / beta + 1e-9); o[6] = np.log2(n * s1 / beta + 1e-9)
@njit(cache=True)
def rows(t, beta, last):
    """features along the optimal schedule; last[j]: reading j ends a group"""
    n = len(t); O = np.empty((n, 7)); k = 0; A = 0.; s1 = s2 = beta; t0 = t[0]
    for j in range(n):
        g = t[j] - t[j - 1] if j else beta
        if j: s1 += .3 * (g - s1); s2 += .03 * (g - s2)
        if k: A += k * g / beta
        else: t0 = t[j]; A = 0.
        k += 1; feat(O[j], k, A, g, s1, s2, t[j] - t0, beta)
        if last[j]: k = 0
    return O
