"""Random test of the bound in the simulator: final cost, cost over every interval and slack, against an independent balance rule."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import numpy as np; from shadow import *
def bal(t,w,b):   # independent
    C=0.;i=0;n=len(t)
    while i<n:
        A=0.;V=0.;j=i;done=False
        while True:
            V+=w[j]; nx=t[j+1] if j+1<n else None
            if nx is None: C+=1+A; i=n; done=True; break      # trace ends: committed at the last reading
            if A+V*(nx-t[j])/b>=1-1e-12 and t[j]+(1-A)*b/V < nx: C+=2; i=j+1; break
            A+=V*(nx-t[j])/b; j+=1
    return C
rng=np.random.default_rng(1); m=-1e9; m2=-1e9
for q in range(300000):
    n=rng.integers(1,30); b=10.; t=np.cumsum(rng.exponential(rng.choice([.05,.5,2,8,30]),n)*(rng.random(n)<.8)); w=rng.choice([1.,1.,2.,5.],n) if q%2 else np.ones(n)
    k=rng.integers(1,6); E=np.c_[rng.choice([1.,2.,3.,9.,INF],k),rng.choice([0.,1.,5.,40.,INF],k),rng.choice([0.,.2,.7,1.,3.,INF],k)]; c=float(rng.choice([1.,1.,2.5,6.]))
    a,an,st,u=shadow(t,w,b,E,c,rng.choice([.5,5.]),True,rng.choice([0.,1.]),rng.choice([0.,3.]),int(q)); C=len(an)+np.sum(w*(a-t))/b
    assert (a>=t-1e-9).all(); g=C-bal(t,w,b)-c
    if g>m: m=g; print(q,round(m,6),flush=True)
    assert st[4]>=-1-1e-9 and st[3]<=c+1e-6,(st,c); m2=max(m2,st[3]-c)
    assert g<1e-6,(t,w,E,c,C)
print('largest C - C_BAL - credit',m,m2)
