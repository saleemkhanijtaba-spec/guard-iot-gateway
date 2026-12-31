"""trace.h for the firmware: signed readings with recorded INTEL arrival times (optionally with forged or flooding readings)."""
import sys, os, struct, hashlib, json, argparse; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + '/../code'); import numpy as np
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey; from cryptography.hazmat.primitives import serialization as Z
a = argparse.ArgumentParser(); a.add_argument('out'); a.add_argument('--start', type=float, default=43200); a.add_argument('--minutes', type=float, default=20); a.add_argument('--beta', type=float, default=600); a.add_argument('--flood', type=float, default=0); a.add_argument('--forge', type=float, default=0); a.add_argument('--badid', type=float, default=0); a.add_argument('--burst', type=int, default=1); a.add_argument('--key', default=''); a.add_argument('--registry', default='00' * 20); a.add_argument('--nonce', type=int, default=0); a.add_argument('--sync', type=int, default=0); a.add_argument('--period', type=float, default=31.); a.add_argument('--qver', type=int, default=64); g = a.parse_args()
d = np.load(HERE + '/../data/proc/INTEL.npz'); m = (d['t'] >= g.start) & (d['t'] < g.start + g.minutes * 60); t = np.floor((d['t'][m] - g.start) * 1000).astype(int) + 1000; src = d['src'][m]; rng = np.random.default_rng(5)

if g.sync: k = int(g.minutes * 60 // g.period); t = np.repeat(1000 + (np.arange(k) * g.period * 1000).astype(int), g.sync); src = np.tile(np.arange(g.sync), k)   # all sensors report at the same instant
kind = np.zeros(len(t), int); n = len(t)
if g.flood: k = int(g.flood * n); z = np.sort(np.repeat(rng.uniform(1000, t[-1], k // g.burst), g.burst)).astype(int); t = np.r_[t, z]; src = np.r_[src, np.full(len(z), 60)]; kind = np.r_[kind, np.ones(len(z), int)]
if g.forge: k = int(g.forge * n); z = rng.uniform(1000, t.max(), k).astype(int); t = np.r_[t, z]; src = np.r_[src, rng.integers(1, 54, k)]; kind = np.r_[kind, np.full(k, 2)]
if g.badid: k = int(g.badid * n); z = rng.uniform(1000, t.max(), k).astype(int); t = np.r_[t, z]; src = np.r_[src, rng.choice([72, 136, 1000, 65535], k)]; kind = np.r_[kind, np.full(k, 3)]      # identifiers without a key, signed with a valid key
o = np.argsort(t, kind='stable'); t, src, kind = t[o], src[o], kind[o]
K = {i: Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b'sensor%d' % i).digest()) for i in range(max(64, g.sync))}; ep = {i: 0 for i in range(max(64, g.sync))}; M, S = [], []
for ti, s, k in zip(t, src, kind):
    s = int(s)
    if k == 3: p = struct.pack('<HIffff', s, 10 ** 6, *rng.normal(20, 5, 4)).ljust(32, b'\0'); M.append(p); S.append(K[8].sign(p)); continue
    ep[s] += k != 2; e = ep[s] + (k == 2); p = struct.pack('<HIffff', s, e, *rng.normal(20, 5, 4)).ljust(32, b'\0'); sg = K[s].sign(p); M.append(p); S.append(sg if k != 2 else bytes(rng.integers(0, 256, 32, np.uint8)) + sg[32:])
f = lambda b: '{' + ','.join(map(str, b)) + '}'
key = bytes.fromhex(g.key) if g.key else hashlib.sha256(b'gateway').digest(); pk = [K[i].public_key().public_bytes(Z.Encoding.Raw, Z.PublicFormat.Raw) for i in range(max(64, g.sync))]
open(g.out, 'w').write(f'#define TR_N {len(t)}u\n#define TR_END {t[-1]}u\n#define BETA {int(g.beta * 1000)}u\n#define NONCE0 {g.nonce}u\n#ifndef QVER\n#define QVER {g.qver}u\n#endif\nstatic const uint32_t tr_t[] = {f(t)};\nstatic const uint8_t tr_msg[][32] = {{{",".join(map(f, M))}}};\nstatic const uint8_t tr_sig[][64] = {{{",".join(map(f, S))}}};\nstatic const uint8_t tr_pk[][32] = {{{",".join(map(f, pk))}}};\n#ifndef KEY_SECTION\n#define KEY_SECTION\n#endif\nstatic const uint8_t gw_key[32] KEY_SECTION = {f(key)};\nstatic const uint8_t registry[20] = {f(bytes.fromhex(g.registry))};\n')
json.dump(dict(t=t.tolist(), kind=kind.tolist(), msg=[x.hex() for x in M], beta=g.beta, key=key.hex()), open(g.out + '.json', 'w'))
print(len(t), 'readings', np.bincount(kind))
