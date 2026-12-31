import ctypes as C, numpy as np, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'code'))
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'host')
def lib(n='run.so'):
    L = C.CDLL(os.path.join(H, n)); P = C.POINTER
    L.run.argtypes = [P(C.c_uint64), P(C.c_uint32), C.c_int, C.c_uint32, C.c_int, C.c_uint32, P(C.c_uint64), P(C.c_uint8), P(C.c_double)]; return L
def run(L, t, beta, mode=0, w=None, seed=1):
    t = np.ascontiguousarray(t, np.uint64); w = np.ones(len(t), np.uint32) if w is None else np.ascontiguousarray(w, np.uint32)
    an = np.zeros(len(t) + 1, np.uint64); o = np.zeros(6); p = lambda a, ty: a.ctypes.data_as(C.POINTER(ty))
    K = L.run(p(t, C.c_uint64), p(w, C.c_uint32), len(t), int(beta), mode, seed, p(an, C.c_uint64), None, p(o, C.c_double))
    return dict(C=o[0], B=o[1], zerr=int(o[2]), forced=int(o[4]), worst=o[5], K=K, an=an[:K])
