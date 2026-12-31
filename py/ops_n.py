"""Largest instruction counts of the firmware's operations (Cortex-M3 build), for predicting the emulated board, which spends 128 ns on each instruction."""
import sys, os, json; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, HERE + '/../code']; import numpy as np
from emulib import Emu; from cryptography.hazmat.primitives import serialization as Z; from ledger import Sensor
e = Emu(HERE + '/../build/bench_m3.elf', 'm3'); s = Sensor(1); pk = s.pk.public_bytes(Z.Encoding.Raw, Z.PublicFormat.Raw); rng = np.random.default_rng(1); io = e.sym['io']; r = {}
v = []
for i in range(300): m = rng.bytes(32); _, g = s.report(m); e.write(io, g + pk + m); k = e.call('b_verify'); assert k['ret'] & 1; v.append((k['n'], k['hi']))
r['verify'] = max(v)[0]; r['verify_cycles'] = max(k[1] for k in v)
e.call('b_init', 3600000); l = [e.call('b_leaf') for _ in range(1024)]; r['leaf'] = max(k['n'] for k in l); r['leaf_cycles'] = max(k['hi'] for k in l)
e.call('b_init', 3600000); [e.call('b_leaf') for _ in range(1023)]; k = e.call('b_root'); r['root'] = k['n']; r['root_cycles'] = k['hi']
e.write(io, bytes(range(1, 33))); e.call('b_txinit'); t = []
for i in range(100): e.write(io, bytes(range(1, 33)) + rng.bytes(200)); t.append(e.call('b_tx', i))
r['tx'] = max(k['n'] for k in t); r['tx_cycles'] = max(k['hi'] for k in t)
json.dump(r, open(HERE + '/../results/ops_n.json', 'w'), indent=1); print(r)
