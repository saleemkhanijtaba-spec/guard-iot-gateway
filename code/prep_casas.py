"""CASAS smart-home event streams (Cook et al., IEEE Computer 2013), all events kept."""
import sys, numpy as np, pandas as pd
for f, n in (('milan', 'MILAN'), ('cairo', 'CAIRO'), ('kyoto11', 'KYOTO')):
    T, S, bad = [], [], 0
    for ln in open(f'{sys.argv[1]}/dataset/{f}', errors='ignore'):
        p = ln.split()
        if len(p) < 4: bad += 1; continue
        T.append(p[0] + ' ' + p[1]); S.append(p[2])
    ts = pd.to_datetime(pd.Series(T), format='mixed', errors='coerce'); ok = ts.notna().values
    t = (ts[ok] - ts[ok].min()).dt.total_seconds().values; s = pd.Series(S)[ok].astype('category').cat.codes.values
    disorder = float(np.mean(np.diff(t) < 0)); o = np.argsort(t, kind='stable'); t = t[o]; g = np.diff(t)
    np.savez(f'../data/proc/{n}.npz', t=t, w=np.ones(len(t)), src=s[o].astype(np.int32))
    print(n, len(t), 'bad', bad, (~ok).sum(), 'disorder', round(disorder, 6), 'span h', round(t[-1] / 3600, 1), 'CV', round(g.std() / g.mean(), 2), 'maxgap h', round(g.max() / 3600, 1), 'sensors', len(set(s)), ts[ok].min(), ts[ok].max())
