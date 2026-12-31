"""Micro-benchmarks: real gas on py-evm and measured gateway CPU time."""
import os, sys, time, json, platform, statistics as st
import numpy as np, pandas as pd
from ledger import *

OUT = os.path.join(HERE, '..', 'results')
os.makedirs(OUT, exist_ok=True)
REP = 30
rng = np.random.default_rng(1)


def timeit(fn, rep=REP, inner=1):
    xs = []
    for _ in range(rep):
        t0 = time.perf_counter_ns()
        for _ in range(inner):
            fn()
        xs.append((time.perf_counter_ns() - t0) / inner / 1e3)  # microseconds
    xs = np.array(xs)
    lo, hi = np.percentile(xs, [2.5, 97.5])
    return float(np.median(xs)), float(xs.mean()), float(lo), float(hi)


def env():
    import importlib.metadata as md
    pk = {p: md.version(p) for p in ['numpy', 'scipy', 'pandas', 'numba', 'cryptography', 'eth-account',
                                    'eth-tester', 'py-evm', 'web3']}
    cpu = [l for l in open('/proc/cpuinfo') if 'model name' in l][0].split(':')[1].strip()
    return dict(python=platform.python_version(), packages=pk, cpu=cpu, cores=os.cpu_count(),
                os=platform.platform(), solc='0.8.24 (solc-js, optimizer runs=200)')


def gas():
    ch = Chain()
    rows = []
    # anchor() gas over 200 sequential anchors (first one pays cold slot init)
    g = []
    for i in range(200):
        lv = [leaf_hash(os.urandom(32))]
        rc = ch.send(ch.anchor_tx(build_tree(lv)[-1][0], i, i + 1, 1 + i))
        g.append(rc.gasUsed)
    raw_len = len(ch.sign(ch.anchor_tx(os.urandom(32), 1, 2, 3)).raw_transaction)
    summary = dict(deploy_gas=ch.deploy_gas, code_bytes=ch.code_size, anchor_gas_first=g[0],
                   anchor_gas_steady=int(np.median(g[1:])), anchor_gas_min=int(min(g[1:])),
                   anchor_gas_max=int(max(g[1:])), anchor_tx_bytes=raw_len)
    # all-leaves design and verification gas vs batch size
    gl = []
    for k in range(0, 11):
        n = 2 ** k
        lv = [leaf_hash(os.urandom(32)) for _ in range(n)]
        rc = ch.send(ch.leaves_tx(lv))
        tx_len = len(ch.sign(ch.leaves_tx(lv)).raw_transaction)
        gl.append((n, rc.gasUsed, tx_len))
    bid = 200
    for k in range(0, 17):
        n = 2 ** k
        lv = [leaf_hash(os.urandom(32)) for _ in range(n)]
        L = build_tree(lv)
        ch.send(ch.anchor_tx(L[-1][0], 0, 1, n))
        idx = int(rng.integers(0, n))
        p = proof(L, idx)
        assert ch.verify_view(bid, lv[idx], p, idx)
        vg = ch.verify_gas(bid, lv[idx], p, idx)
        bad = ch.verify_view(bid, leaf_hash(b'tampered'), p, idx)
        rows.append(dict(n=n, proof_len=len(p), proof_bytes=32 * len(p), verify_gas=vg, tamper_accepted=int(bad),
                         root_gas_per_reading=summary['anchor_gas_steady'] / n,
                         leaves_gas_per_reading=(dict((a, b) for a, b, _ in gl).get(n, np.nan)) / n,
                         per_reading_gas=summary['anchor_gas_steady']))
        bid += 1
    pd.DataFrame(rows).to_csv(os.path.join(OUT, 'micro_gas.csv'), index=False)
    pd.DataFrame(gl, columns=['n', 'leaves_gas', 'tx_bytes']).to_csv(os.path.join(OUT, 'micro_gas_leaves.csv'), index=False)
    return summary, ch


def cpu(ch):
    sensor = Sensor(1)
    pay, sig = sensor.report(encode_reading(1, 2, 19.98, 37.09, 45.08, 2.69))
    res = {}
    res['ed25519_sign'] = timeit(lambda: sensor.sk.sign(pay), inner=50)
    res['ed25519_verify'] = timeit(lambda: sensor.pk.verify(sig, pay), inner=50)
    res['leaf_sha256'] = timeit(lambda: leaf_hash(pay), inner=500)
    tx = ch.anchor_tx(os.urandom(32), 1, 2, 3)
    res['tx_sign_secp256k1'] = timeit(lambda: ch.sign(tx), inner=5)
    rows = []
    for k in range(0, 15):
        n = 2 ** k
        lv = [leaf_hash(os.urandom(32)) for _ in range(n)]
        inner = max(1, 2048 // n)
        mb = timeit(lambda: build_tree(lv), rep=15, inner=inner)
        L = build_tree(lv)
        pg = timeit(lambda: proof(L, n // 2), rep=15, inner=200)
        p = proof(L, n // 2)
        pv = timeit(lambda: verify(L[-1][0], lv[n // 2], p, n // 2), rep=15, inner=200)
        # EVM execution + block production for one anchor (local node work, not gateway work)
        ex = []
        for _ in range(5):
            t0 = time.perf_counter_ns(); ch.send(ch.anchor_tx(L[-1][0], 0, 1, n)); ex.append((time.perf_counter_ns() - t0) / 1e3)
        rows.append(dict(n=n, merkle_build_us=mb[0], merkle_build_lo=mb[2], merkle_build_hi=mb[3],
                         proof_gen_us=pg[0], proof_verify_us=pv[0], tx_sign_us=res['tx_sign_secp256k1'][0],
                         evm_exec_us=float(np.median(ex))))
    pd.DataFrame(rows).to_csv(os.path.join(OUT, 'micro_cpu.csv'), index=False)
    return {k: dict(median_us=v[0], mean_us=v[1], ci_lo=v[2], ci_hi=v[3]) for k, v in res.items()}


if __name__ == '__main__':
    e = env()
    s, ch = gas()
    c = cpu(ch)
    json.dump(dict(env=e, gas=s, cpu=c), open(os.path.join(OUT, 'micro_summary.json'), 'w'), indent=1)
    print(json.dumps(dict(gas=s, cpu=c), indent=1))
