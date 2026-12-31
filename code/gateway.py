"""Streaming GUARD controller as it runs on a gateway (pure Python, no future data)."""
import math
from collections import deque
from guard import bank


class OnlineOptimum:
    """Cost of the best schedule for the readings seen so far (a lower bound after a restart)."""
    def __init__(self, beta, cap=64):
        self.b = beta; self.cap = cap; self.base = 0.0; self.h = deque([(0.0, 0.0)]); self.W = self.S = self.F = 0.0

    def add(self, t, w=1.0):
        h = self.h; self.W += w; self.S += w * t
        while len(h) >= 2 and h[1][0] * t + h[1][1] <= h[0][0] * t + h[0][1]: h.popleft()
        G = 1 + (t * self.W - self.S) / self.b + h[0][0] * t + h[0][1]
        m, c = -self.W / self.b, G + self.S / self.b
        while len(h) >= 2 and (c - h[-2][1]) * (h[-2][0] - h[-1][0]) <= (h[-1][1] - h[-2][1]) * (h[-2][0] - m): h.pop()
        h.append((m, c)); self.F = max(self.base + G, self.F)
        if len(h) >= self.cap: self.base = self.F - 1; self.W = self.S = 0.0; h.clear(); h.append((0.0, 0.0))
        return self.F


class Guard:
    def __init__(self, beta, gamma=2.0, H=50.0, stick=1.0, experts=None):
        self.b, self.g, self.H, self.stick = beta, gamma, H, stick
        self.opt = OnlineOptimum(beta); self.E = [tuple(x) for x in (bank(beta) if experts is None else experts)]
        m = len(self.E); self.C = [0.0] * m; self.eA = [0.0] * m; self.eW = [0.0] * m; self.en = [0] * m; self.ef = [0.0] * m
        self.K = 0; self.X = 0.0; self.A = self.W = 0.0; self.n = 0; self.first = self.last = 0.0; self.e = 0; self.want = False

    def _fire(self, first, last, A, W, e):
        return min(first + self.E[e][1], last + max(self.E[e][2] - A, 0.0) * self.b / W)

    def deadline(self):
        """Absolute time of the next commit if nothing else arrives (None: no pending reading)."""
        if self.W == 0: return None
        Amax = self.g * self.opt.F - (self.K + self.X + 1); cap = max(1.0, Amax)
        tf = self.last + (cap - self.A) * self.b / self.W
        ta = self.last if self.want else max(self.last, self._fire(self.first, self.last, self.A, self.W, self.e))
        if ta <= tf and self.A + self.W * (ta - self.last) / self.b <= Amax + 1e-12: return ta
        return tf

    def committed(self, tau):
        self.X += self.A + self.W * (tau - self.last) / self.b; self.K += 1
        self.A = self.W = 0.0; self.n = 0; self.want = False

    def arrive(self, t, w=1.0):
        """Admit a reading (all commits due before t must have been done); True = commit now."""
        if self.W > 0:
            if max(self.last, self._fire(self.first, self.last, self.A, self.W, self.e)) <= t: self.want = True
            self.A += self.W * (t - self.last) / self.b
        for j in range(len(self.E)):
            if self.eW[j] > 0:
                tj = self._fire(self.ef[j], self.last, self.eA[j], self.eW[j], j)
                if tj < t:
                    self.C[j] += self.eW[j] * max(tj - self.last, 0) / self.b; self.eA[j] = self.eW[j] = 0.0; self.en[j] = 0
                else:
                    d = self.eW[j] * (t - self.last) / self.b; self.C[j] += d; self.eA[j] += d
        F0 = self.opt.F; F = self.opt.add(t, w); dec = math.exp(-max(F - F0, 0) / self.H)
        for j in range(len(self.E)):
            self.C[j] *= dec
            if self.eW[j] == 0: self.C[j] += 1; self.ef[j] = t
            self.eW[j] += w; self.en[j] += 1
            if self.en[j] >= self.E[j][0]: self.eA[j] = self.eW[j] = 0.0; self.en[j] = 0
        if self.W == 0:
            self.first = t; b = self.e
            for j in range(len(self.E)):
                if self.C[j] < self.C[b]: b = j
            if self.C[b] + self.stick < self.C[self.e]: self.e = b
            self.want = False
        self.W += w; self.n += 1; self.last = t
        if self.n >= self.E[self.e][0]: self.want = True
        return self.want and self.K + self.X + 1 + self.A <= self.g * F + 1e-12


if __name__ == '__main__':
    import numpy as np, os
    from guard import run_guard
    d = os.path.dirname(os.path.abspath(__file__)) + '/../data/proc/'
    for tr in ('INTEL', 'AMPDS-W', 'CAIRO', 'MILAN'):
        t = np.load(d + tr + '.npz')['t'].astype(float)[:20000]
        for beta in (60., 3600.):
            G = Guard(beta); an = []
            for x in t:
                dl = G.deadline()
                if dl is not None and dl < x: G.committed(dl); an.append(dl)
                if G.arrive(x): G.committed(x); an.append(x)
            if G.W: an.append(t[-1])
            b = run_guard(t, beta)[1]
            assert len(b) == len(an) and np.allclose(b, an, atol=1e-6), (tr, beta, len(b), len(an))
    print('streaming controller == simulator on', 8, 'runs')
