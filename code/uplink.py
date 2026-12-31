"""Trace-driven uplink: retries, outages, radio profiles.  The commit policy decides batches; the
transport layer sends all queued roots in one radio session."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from exp_all import load, run, tune, opt, J, OUT
# session energy (J), tail (s), tail power (W)
PROF = {'LTE handset (2012)': (12.609, 11.576, 1.06), 'NB-IoT default timers': (2.39, 0, 0), 'LTE-M (profiler)': (0.3443, 0, 0), 'NB-IoT early release': (0.12, 0, 0)}
LAM = 12.609 / 3600


def sessions(c, p, out, rng, tmo=10.0, setup=1.5, conf=3.0):
    """c: commit times. returns session start times, confirmation time per commit"""
    S = []; cf = np.empty(len(c)); i = 0; now = 0.0
    while i < len(c):
        now = max(now, c[i]); back = 10.0
        while True:
            S.append(now); k = np.searchsorted(out[:, 0], now, 'right') - 1
            down = k >= 0 and now < out[k, 1]
            if down or rng.random() < p: now += tmo + back; back = min(back * 2, 320.0); continue
            j = np.searchsorted(c, now, 'right'); j = max(j, i + 1); now += setup; cf[i:j] = now + conf; i = j; break
    return np.array(S), cf


if __name__ == '__main__':
    rows = []
    for tr in ('INTEL', 'MILAN', 'MEDELLIN'):
        t = load(tr); x, y = t[:len(t) // 2], t[len(t) // 2:] - t[len(t) // 2]; y = y[:40000]; T = y[-1]
        for beta in (60., 3600.):
            fo = opt(y, beta)[0]
            for pol in ('PER', 'FP', 'FAB', 'BAL', 'GUARD'):
                a, an = run(pol, y, beta, tune(pol, x, beta)); ix = np.searchsorted(an, a)
                for p, o in ((0, 0), (.1, 0), (.3, 0), (0, 1), (.1, 1)):
                    E = []; X = []; N = []
                    for s in range(5):
                        rng = np.random.default_rng(s); g = np.cumsum(rng.exponential(6 * 3600, int(T / 3600) + 20)); d = rng.exponential(600, len(g)); O = np.c_[g, g + d]; O = O[np.r_[True, O[1:, 0] > np.maximum.accumulate(O[:, 1])[:-1]]] if o else np.empty((0, 2))
                        S, cf = sessions(np.unique(an), p, O, rng); u = np.searchsorted(np.unique(an), a); X.append(np.mean(cf[u] - y)); N.append(len(S))
                    rows.append(dict(trace=tr, beta=beta, policy=pol, loss=p, outage=o, sessions_per_commit=np.mean(N) / len(an), sessions=np.mean(N), expo_conf=np.mean(X), expo_commit=np.mean(a - y), cost=(np.mean(N) + np.mean(X) * len(y) / beta) / fo))
    pd.DataFrame(rows).to_csv(OUT + 'uplink.csv', index=False)
    # radio profiles: same exposure price for all radios
    rows = []
    for nm, (E, tail, pw) in PROF.items():
        b = E / LAM
        for tr in ('INTEL', 'AMPDS-E', 'AMPDS-W', 'MEDELLIN', 'MILAN', 'CAIRO', 'KYOTO'):
            t = load(tr); x, y = t[:len(t) // 2], t[len(t) // 2:] - t[len(t) // 2]
            if len(x) > 200000: x = x[-200000:]; x = x - x[0]
            fo = opt(y, b)[0]
            for pol in ('PER', 'FAB', 'BAL', 'GUARD'):
                a, an = run(pol, y, b, tune(pol, x, b)); g = np.diff(an); K = len(an)
                en = K * E if tail == 0 else E + float(np.sum(np.where(g < tail, g * pw, E)))
                rows.append(dict(radio=nm, E_a=E, beta=b, trace=tr, policy=pol, ratio=J(y, a, an, b) / fo, mean_power_mW=1e3 * en / y[-1], mJ_per_reading=1e3 * en / len(y), expo=np.mean(a - y)))
    pd.DataFrame(rows).to_csv(OUT + 'radios2.csv', index=False)
    print('uplink done')
