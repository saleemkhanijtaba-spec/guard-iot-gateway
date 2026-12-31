"""Energy model of the gateway uplink and CPU.

LTE radio parameters: Huang et al., MobiSys 2012 (measured on a commercial LTE
network): promotion 260.1 ms at 1210.7 mW, tail 11.576 s at 1060.0 mW,
uplink power P = alpha_u * tput + beta_0, alpha_u = 438.39 mW/Mbps,
beta_0 = 1288.04 mW.
CPU power: conservative upper bound of 12 W, the high-phase envelope reported
for a Raspberry Pi 4 by Lambert et al., Electronics 2021.
CPU times: measured on this host (results/micro_summary.json).
"""
import json, os
import numpy as np

HERE = os.path.dirname(__file__)
P_PRO, T_PRO = 1.2107, 0.2601
P_TAIL, T_TAIL = 1.0600, 11.576
ALPHA_U, BETA0 = 0.43839, 1.28804
UPLINK_MBPS = 1.0          # conservative assumption; transfer energy is < 0.1 % of E_a
P_CPU = 12.0

_micro = json.load(open(os.path.join(HERE, '..', 'results', 'micro_summary.json')))
TX_BYTES = _micro['gas']['anchor_tx_bytes']
T_SIGN = _micro['cpu']['tx_sign_secp256k1']['median_us'] * 1e-6
T_VERIFY = _micro['cpu']['ed25519_verify']['median_us'] * 1e-6
T_LEAF = _micro['cpu']['leaf_sha256']['median_us'] * 1e-6
GAS_ANCHOR = _micro['gas']['anchor_gas_steady']

E_TRANSFER = (TX_BYTES * 8 / (UPLINK_MBPS * 1e6)) * (ALPHA_U * UPLINK_MBPS + BETA0)
E_CPU_ANCHOR = T_SIGN * P_CPU
E_RADIO_FIXED = T_PRO * P_PRO + T_TAIL * P_TAIL
E_A = E_RADIO_FIXED + E_TRANSFER + E_CPU_ANCHOR           # J per anchor (fixed-cost model)
E_READING_CPU = (T_VERIFY + 2 * T_LEAF) * P_CPU             # verify + leaf + ~1 inner node


def rrc_energy(anchor_times):
    """LTE RRC state-machine energy for a sequence of uplink transfers.
    A transfer arriving within the tail of the previous one reuses the
    connected state (no promotion); the tail restarts after each transfer."""
    x = np.sort(np.asarray(anchor_times, float))
    if len(x) == 0:
        return 0.0
    g = np.diff(x)
    e = len(x) * (E_TRANSFER + E_CPU_ANCHOR)
    e += T_PRO * P_PRO                       # first promotion
    short = g < T_TAIL
    e += np.sum(g[short]) * P_TAIL           # stay connected through short gaps
    e += np.sum(~short) * (T_TAIL * P_TAIL + T_PRO * P_PRO)
    e += T_TAIL * P_TAIL                     # final tail
    return float(e)


def summary():
    return dict(E_A=E_A, E_radio_fixed=E_RADIO_FIXED, E_transfer=E_TRANSFER, E_cpu_anchor=E_CPU_ANCHOR,
                E_reading_cpu=E_READING_CPU, tx_bytes=TX_BYTES, gas_anchor=GAS_ANCHOR)


if __name__ == '__main__':
    print(json.dumps(summary(), indent=1))


# ---------------------------------------------------------------------------
# Three radio technologies, all from Table 3/4 of Huang et al. (MobiSys 2012).
# Tail stages are (duration s, power W); a transfer that starts inside any tail
# stage reuses the connected state, otherwise a promotion is paid.
RADIOS = {
    'LTE': dict(pro=(0.2601, 1.2107), tail=[(11.576, 1.0600)], alpha_u=0.43839, beta0=1.28804),
    '3G': dict(pro=(0.5821, 0.6594), tail=[(8.0882, 0.8039), (0.8242, 0.6013)], alpha_u=0.86898, beta0=0.81788),
    'WiFi': dict(pro=(0.0791, 0.1244), tail=[(0.2381, 0.1193)], alpha_u=0.28317, beta0=0.13286),
}


def radio_constants(name):
    r = RADIOS[name]
    e_tr = (TX_BYTES * 8 / (UPLINK_MBPS * 1e6)) * (r['alpha_u'] * UPLINK_MBPS + r['beta0'])
    e_fix = r['pro'][0] * r['pro'][1] + sum(d * p for d, p in r['tail'])
    return dict(E_A=e_fix + e_tr + E_CPU_ANCHOR, E_radio=e_fix, E_x=e_tr + E_CPU_ANCHOR,
                T_tail=sum(d for d, _ in r['tail']))


def rrc_energy_radio(anchor_times, name):
    """State-machine energy of a schedule for radio `name` (multi-stage tail)."""
    r = RADIOS[name]
    c = radio_constants(name)
    x = np.sort(np.asarray(anchor_times, float))
    if len(x) == 0:
        return 0.0
    g = np.diff(x)
    e = len(x) * c['E_x'] + r['pro'][0] * r['pro'][1]
    full_tail = sum(d * p for d, p in r['tail'])
    tot = np.zeros_like(g)
    start = 0.0
    for d, p in r['tail']:                       # energy spent in each stage up to the next transfer
        tot += np.clip(g - start, 0, d) * p
        start += d
    promo = g >= c['T_tail']
    e += float(tot.sum()) + promo.sum() * r['pro'][0] * r['pro'][1] + full_tail
    return float(e)


assert abs(radio_constants('LTE')['E_A'] - E_A) < 1e-12
