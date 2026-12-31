"""Machine-checked steps of the correctness argument of guard.c over the mathematical integers (Z3), for every exchange rate, weight, time and credit.
The formulas are transcribed from the C code by hand; the model checker and the tests in exhaust.c work on the code itself."""
from z3 import *
import json, time, os
B, T, W, V, s, e, x, q, w, s1, s2, dS, dO, c = Ints('B T W V s e x q w s1 s2 dS dO c'); R = []
def prove(name, hyp, claim, to=120000):
    S = Solver(); S.set('timeout', to); S.add(hyp); S.add(Not(claim)); a = time.time(); r = S.check()
    R.append(dict(name=name, result={'unsat': 'proved', 'sat': 'REFUTED', 'unknown': 'unknown'}[str(r)], seconds=round(time.time() - a, 2))); print(R[-1], flush=True)
cap = lambda z: If(z > T, T, z); INV = lambda s, W, V: And(s >= -B, s <= T, Implies(s < 0, W <= V))        # T = (credit - 1) B
st = [B >= 1, T >= 0, W >= 0, V >= 0, e >= 0, INV(s, W, V)]; ceil = [q >= 0, V >= 1, Or(And(e >= B, q == 0), And(e < B, V * q >= B - e, V * (q - 1) < B - e))]   # q: ticks until the shadow commits
fl = lambda q, n, d: [q >= 0, d >= 1, d * q <= n, n < d * (q + 1)]
prove('start: the initial state satisfies the invariant', [B >= 1, T >= 0], INV(T, IntVal(0), IntVal(0)))
prove('waiting in budget, own batch heavier: slack stays >= 0 until the computed tick', st + [s >= 0, W > V] + fl(q, s, W - V) + [x >= 0, x <= q], cap(s + (V - W) * x) >= 0)
prove('waiting in budget, own batch heavier: one tick later the slack would be negative', st + [s >= 0, W > V] + fl(q, s, W - V), s + (V - W) * (q + 1) < 0)
prove('waiting in budget, own batch not heavier: slack stays >= 0', st + [s >= 0, W <= V, x >= 0], cap(s + (V - W) * x) >= 0)
prove('waiting out of budget: slack does not fall', st + [s < 0, x >= 0], And(cap(s + (V - W) * x) >= s, W <= V))
prove('shadow commit: afterwards the state is in budget', st + ceil + [s1 == cap(s + (V - W) * q), Or(s < 0, W <= V, (W - V) * q <= s)], cap(s1 + B) >= 0)
prove('after the shadow commit: slack stays >= 0 until the computed tick', [B >= 1, T >= 0, W >= 1, s >= 0, s <= T] + fl(q, s, W) + [x >= 0, x <= q], s - W * x >= 0)
prove('own commit in budget keeps the invariant', st + [s >= 0], INV(s - B, IntVal(0), V))
prove('own commit together with the shadow keeps the invariant', [B >= 1, T >= 0, s1 >= -B, s1 <= T], INV(cap(s1 + B) - B, IntVal(0), IntVal(0)))
prove('a new reading keeps the invariant', st + [w >= 1], INV(s, W + w, V + w))
prove('shadow batches are balance batches: exposure at the commit is at least B', st + ceil, e + V * q >= B)
prove('shadow batches overshoot by less than one tick of their weight', st + ceil + [e < B], e + V * q < B + V)
prove('any interval: own cost rises by at most credit x B more than the shadow cost', [B >= 1, c >= 1, T == (c - 1) * B, s1 <= T, s2 >= -B, s2 <= s1 + dS - dO], dO - dS <= c * B)
prove('the cap never raises the slack', [T >= 0], cap(s) <= s)
json.dump(R, open(os.path.dirname(os.path.abspath(__file__)) + '/../results/prove.json', 'w'), indent=1); assert all(r['result'] == 'proved' for r in R), 'NOT ALL PROVED'; print(len(R), 'obligations proved')
