"""MEDELLIN: LoRaWAN gateway trace (Gonzalez-Palacio et al., Data 2023, CC-BY 4.0).
Recorded timestamps have one-minute resolution; the k readings of a minute are
placed evenly inside it (file order).  A copy with the raw minute stamps is kept
for a sensitivity check."""
import sys, numpy as np, pandas as pd
d = pd.read_csv(sys.argv[1], usecols=['timestamp', 'device_id'])
ts = pd.to_datetime(d.timestamp, format='%d/%m/%Y %H:%M')
d['m'] = (ts - ts.min()).dt.total_seconds()
d = d.sort_values('m', kind='stable')
k = d.groupby('m').cumcount().values; c = d.groupby('m').m.transform('size').values
t = d.m.values + 60.0 * (k + .5) / c
src = d.device_id.astype('category').cat.codes.values
np.savez('../data/proc/MEDELLIN.npz', t=np.sort(t) - t.min(), w=np.ones(len(t)), src=src.astype(np.int32), raw=d.m.values)
g = np.diff(np.sort(t)); print(len(t), 'span h', (t.max() - t.min()) / 3600, 'CV', g.std() / g.mean(), 'max gap h', g.max() / 3600, d.device_id.value_counts().to_dict(), ts.min(), ts.max())
