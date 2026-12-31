"""Gateway energy calibration (run on the user's Raspberry Pi / gateway).

Measures the energy of the per-anchor and per-reading operations with an INA219
high-side current sensor on the 5 V supply (I2C address 0x40), as in
Lambert et al. (Electronics 2021).  Requires:  pip install pi-ina219
Usage:  python3 calibrate_pi.py --seconds 20
Outputs calibration.json with mean active power above idle and energy per op.
The value E_a then replaces the model value in energy.py (E_A).
"""
import argparse, json, os, threading, time, statistics as st


def sampler(ina, stop, buf):
    while not stop.is_set():
        buf.append((time.perf_counter(), ina.power() / 1000.0))   # W


def measure(fn, ina, seconds):
    buf, stop = [], threading.Event()
    th = threading.Thread(target=sampler, args=(ina, stop, buf)); th.start()
    t0 = time.perf_counter(); n = 0
    while time.perf_counter() - t0 < seconds:
        fn(); n += 1
    stop.set(); th.join()
    p = st.mean(x[1] for x in buf)
    return p, n, time.perf_counter() - t0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--seconds', type=float, default=20)
    a = ap.parse_args()
    from ina219 import INA219
    ina = INA219(0.1, address=0x40); ina.configure()
    from ledger import Sensor, leaf_hash, encode_reading, build_tree
    from eth_account import Account
    acct = Account.create()
    tx = dict(to='0x' + '11' * 20, value=0, gas=100000, gasPrice=10**9, nonce=0, chainId=1, data=b'\x00' * 132)
    s = Sensor(1); pay, sig = s.report(encode_reading(1, 2, 20.0, 40.0, 50.0, 2.7))
    idle, _, _ = measure(lambda: time.sleep(0.01), ina, a.seconds)
    res = {'idle_W': idle}
    for name, fn in {'ed25519_verify': lambda: s.pk.verify(sig, pay),
                     'leaf_sha256': lambda: leaf_hash(pay),
                     'tx_sign_secp256k1': lambda: acct.sign_transaction(tx),
                     'merkle_1024': lambda: build_tree([leaf_hash(os.urandom(32)) for _ in range(1024)])}.items():
        p, n, dt = measure(fn, ina, a.seconds)
        res[name] = dict(active_W=p, delta_W=p - idle, ops=n, energy_per_op_J=(p - idle) * dt / n)
    print(json.dumps(res, indent=1))
    json.dump(res, open('calibration.json', 'w'), indent=1)
    print('Radio energy: measure one anchor upload with the modem on the same INA219 rail, '
          'or keep the LTE parameters of energy.py.')


if __name__ == '__main__':
    main()
