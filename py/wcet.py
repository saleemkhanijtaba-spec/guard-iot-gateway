"""Static worst-case execution time (implicit path enumeration) on the compiled Cortex-M3 code.
Control-flow graphs come from the machine code, instruction costs are the upper values of emulib.cost, a taken
branch costs 3 more, and every loop needs a bound.  The longest path is an integer linear programme per function."""
import re, sys, os, json, numpy as np
from collections import defaultdict
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import lil_matrix
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from elftools.elf.elffile import ELFFile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from emulib import cost
COND = 'eq ne cs hs cc lo mi pl vs vc hi ls ge lt gt le'.split()

class Wcet:
    def __init__(s, elf, bounds, extern=None, wait=0):
        f = ELFFile(open(elf, 'rb')); s.w = wait; s.f = {}; s.bounds = bounds; s.memo = dict(extern or {}); s.info = {}; s.names = {}
        for x in f.iter_sections():
            if x.name == '.symtab':
                for y in x.iter_symbols():
                    if y['st_info']['type'] == 'STT_FUNC': a = y['st_value'] & ~1; s.names.setdefault(a, y.name); s.f.setdefault(y.name, (a, y['st_size']))
        al = sorted({(y['st_value'] & ~1) for x in f.iter_sections() if x.name == '.symtab' for y in x.iter_symbols() if y['st_info']['type'] in ('STT_FUNC', 'STT_NOTYPE') and y.name and not y.name.startswith('$d')})
        for x in f.iter_sections():                                        # hand-written library routines carry no size
            if x.name == '.symtab':
                for y in x.iter_symbols():
                    a = y['st_value'] & ~1
                    if y.name and not y.name.startswith('$') and a in al and (y.name not in s.f or s.f[y.name][1] == 0):
                        z = [q for q in al if q > a]; s.f[y.name] = (a, (z[0] if z else a + 64) - a); s.names.setdefault(a, y.name)
        s.t = next(x for x in f.iter_sections() if x.name == '.text'); s.base = s.t['sh_addr']; s.d = s.t.data(); s.md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    def ins(s, fn):
        a, n = s.f[fn]; return list(s.md.disasm(s.d[a - s.base:a - s.base + n], a))
    def cfg(s, fn):
        I = s.ins(fn); a0, n = s.f[fn]; A = {i.address: i for i in I}; lead = {a0}; term = {}
        for i in I:
            m = i.mnemonic.split('.')[0]; o = i.op_str; nx = i.address + i.size; tgt = None; kind = None
            if m == 'bl': continue
            if re.match(r'cbn?z', m): tgt, kind = int(o.split('#')[1], 16), 'c'
            elif m == 'b': tgt, kind = int(o.strip('#'), 16), 'j'
            elif m[0] == 'b' and m[1:] in COND: tgt, kind = int(o.strip('#'), 16), 'c'
            elif re.match(r'bx', m): kind = 'rc' if m[2:] in COND else 'r'
            elif re.match(r'(pop|ldm)', m) and 'pc' in o: kind = 'rc' if any(m.endswith(c) for c in COND) else 'r'
            elif re.match(r'ldr', m) and o.split(',')[0].strip() == 'pc': kind = 'r'
            elif re.match(r'tb[bh]', m): raise ValueError('table branch in ' + fn)
            if kind:
                if tgt is not None and not a0 <= tgt < a0 + n: kind = 'tail' if kind == 'j' else 'ctail'
                term[i.address] = (kind, tgt, nx); lead.add(nx)
                if tgt is not None and kind in 'cj': lead.add(tgt)
        # reachable blocks only (skips literal pools)
        B = {}; E = []; todo = [a0]
        while todo:
            b = todo.pop()
            if b in B: continue
            c, calls, a = s.w, [], b                                   # wait states: one word per block for alignment
            while True:
                i = A[a]; c += cost(i.mnemonic, i.op_str)[1] + s.w * i.size / 4; m = i.mnemonic.split('.')[0]
                if re.match(r'(ldr|ldm|pop)', m): c += s.w * (2 if m.startswith('ldrd') else 1)      # any load may read flash
                if m == 'bl': calls.append(s.names[int(i.op_str.strip('#'), 16)]); c += 3 + 2 * s.w
                if a in term:
                    k, t, nx = term[a]
                    if k in ('j', 'c'): E.append((b, t, 3 + s.w)); todo.append(t)
                    if k in ('c', 'rc', 'ctail'): E.append((b, nx, 0)); todo.append(nx)
                    if k in ('r', 'rc'): E.append((b, 'X', 3 + s.w))
                    if k in ('tail', 'ctail'): E.append((b, 'X', 3 + s.w + s.wcet(s.names[t])))
                    break
                a += i.size
                if a in lead: E.append((b, a, 0)); todo.append(a); break
            B[b] = (c, calls)
        return a0, B, E
    def loops(s, a0, B, E):
        succ = defaultdict(list); [succ[u].append(v) for u, v, _ in E]; dom = {b: set(B) for b in B}; dom[a0] = {a0}; pred = defaultdict(list); [pred[v].append(u) for u, v, _ in E if v != 'X']; ch = True
        while ch:
            ch = False
            for b in B:
                if b == a0: continue
                d = set.intersection(*[dom[p] for p in pred[b]]) | {b} if pred[b] else {b}
                if d != dom[b]: dom[b] = d; ch = True
        H = defaultdict(list); [H[v].append(k) for k, (u, v, _) in enumerate(E) if v != 'X' and v in dom[u]]
        out = {}
        for h, bk in H.items():
            body = {h}; st = [E[k][0] for k in bk]
            while st:
                x = st.pop()
                if x not in body: body.add(x); st += pred[x]
            out[h] = (bk, body)
        return out
    def wcet(s, fn):
        if fn in s.memo: return s.memo[fn]
        a0, B, E = s.cfg(fn); LP = s.loops(a0, B, E); bd = s.bounds.get(fn, []); hs = sorted(LP)
        assert len(bd) == len(hs), f'{fn}: {len(hs)} loops at {[hex(h) for h in hs]}, bodies {[len(LP[h][1]) for h in hs]}, {len(bd)} bounds'
        bi = {b: k for k, b in enumerate(B)}; nE = len(E); c = np.zeros(nE + 1)
        bc = {b: v[0] + sum(s.wcet(x) for x in v[1]) for b, v in B.items()}
        for k, (u, v, p) in enumerate(E): c[k] = -(bc[u] + p)
        M = lil_matrix((len(B) + 1 + len(hs), nE + 1)); lo = np.zeros(M.shape[0]); hi = np.zeros(M.shape[0])
        for k, (u, v, _) in enumerate(E):
            M[bi[u], k] += 1
            if v == 'X': M[len(B), k] += 1
            else: M[bi[v], k] -= 1
        M[bi[a0], nE] = -1; lo[len(B)] = hi[len(B)] = 1
        for r, h in enumerate(hs):
            q = len(B) + 1 + r; lo[q] = -np.inf; bk, body = LP[h]
            for k in bk: M[q, k] += 1
            for k, (u, v, _) in enumerate(E):
                if v == h and u not in body: M[q, k] -= bd[r]
            if h == a0: M[q, nE] -= bd[r]
        r = milp(c, constraints=LinearConstraint(M.tocsr(), lo, hi), integrality=np.ones(nE + 1), bounds=Bounds(np.r_[np.zeros(nE), 1], np.r_[np.full(nE, 1e6), 1])); assert r.success, (fn, r.message)
        s.memo[fn] = int(np.ceil(-r.fun - 1e-6)); s.info[fn] = dict(blocks=len(B), loops=len(hs), wcet=s.memo[fn]); return s.memo[fn]
if __name__ == '__main__':
    w = Wcet(sys.argv[1], json.loads(sys.argv[3]) if len(sys.argv) > 3 else {})
    print(w.wcet(sys.argv[2]), w.info)
