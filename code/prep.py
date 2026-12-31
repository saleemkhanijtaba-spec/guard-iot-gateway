"""Convert the raw public traces into arrival-time arrays (seconds, sorted).

Each output trace is an .npz with:
  t : float64 arrival times at the edge gateway (s, relative to trace start)
  w : float64 per-reading exposure weight (1.0 = unweighted; weighted variant
      uses a robust deviation score so that unusual readings count more)
  src: int32 source/sensor id
No values are synthesised: timestamps are the recorded ones.
"""
import os, sys, json
import numpy as np
import pandas as pd

RAW = os.path.join(os.path.dirname(__file__), '..', 'data', 'raw')
OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'proc')
os.makedirs(OUT, exist_ok=True)


def robust_weight(x):
    """w = 1 + |x - median| / MAD, clipped to [1, 10]; NaN -> 1."""
    x = np.asarray(x, float)
    med = np.nanmedian(x)
    mad = np.nanmedian(np.abs(x - med)) + 1e-12
    w = 1.0 + np.abs(x - med) / (1.4826 * mad)
    w = np.where(np.isfinite(w), w, 1.0)
    return np.clip(w, 1.0, 10.0)


def save(name, t, w, src, meta):
    o = np.argsort(t, kind='stable')
    t = np.asarray(t, float)[o]; w = np.asarray(w, float)[o]; src = np.asarray(src)[o]
    t = t - t[0]
    np.savez(os.path.join(OUT, name + '.npz'), t=t, w=w, src=src.astype(np.int32))
    gaps = np.diff(t)
    meta.update(dict(n=int(len(t)), span_h=float(t[-1] / 3600),
                     rate_per_s=float(len(t) / max(t[-1], 1e-9)),
                     cv_interarrival=float(gaps.std() / gaps.mean()),
                     n_sources=int(len(np.unique(src)))))
    return meta


def intel():
    d = pd.read_csv(os.path.join(RAW, 'intel_lab_subset.csv'))
    d['ts'] = pd.to_datetime(d.date + ' ' + d.time, format='mixed', errors='coerce')
    d = d.dropna(subset=['ts', 'moteid'])
    d = d[d.ts.dt.date == pd.Timestamp('2004-02-28').date()]   # contiguous day
    t = (d.ts - d.ts.min()).dt.total_seconds().values
    w = robust_weight(d.temperature.values)
    return save('INTEL', t, w, d.moteid.values.astype(int),
                dict(name='Intel Berkeley Lab WSN (54 motes)', kind='periodic, lossy'))


def ampds(fname, name, kind, nonzero_only):
    d = pd.read_csv(os.path.join(RAW, fname))
    col = 'avg_rate' if 'avg_rate' in d.columns else 'S'
    if nonzero_only:   # report only minutes in which the meter counter advanced
        d = d[d['counter'].diff() > 0]
    t = d.unix_ts.values.astype(float)
    w = robust_weight(d[col].values)
    return save(name, t, w, np.zeros(len(t), int), dict(name=fname, kind=kind))


if __name__ == '__main__':
    meta = {}
    meta['INTEL'] = intel()
    meta['AMPDS-E'] = ampds('ampds_elec_b1e_1.csv', 'AMPDS-E', 'periodic 60 s', False)
    meta['AMPDS-W'] = ampds('ampds_water_whw_1.csv', 'AMPDS-W', 'event-driven (counter advance)', True)
    json.dump(meta, open(os.path.join(OUT, 'traces_meta.json'), 'w'), indent=1)
    for k, v in meta.items():
        print(k, v)
