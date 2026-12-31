"""Firmware crypto against independent libraries."""
import sys, os, ctypes as C, hashlib, random; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + '/../code')
from ledger import build_tree, leaf_hash, Sensor
from eth_account import Account; from eth_utils import keccak
from cryptography.hazmat.primitives import serialization as Z
L = C.CDLL(HERE + '/../host/crypto.so'); L.tx_anchor.restype = C.c_size_t; L.tx_init.restype = C.c_bool; L.reading_ok.restype = C.c_bool
L.tx_anchor.argtypes = [C.c_char_p, C.c_uint64, C.c_char_p, C.c_uint64, C.c_char_p, C.c_uint64, C.c_uint64, C.c_uint32]
R = random.Random(1); o = C.create_string_buffer(400)
for n in list(range(0, 300, 7)) + [135, 136, 137]:
    m = R.randbytes(n); L.keccak256(m, C.c_size_t(n), o); assert o.raw[:32] == keccak(m)
for n in list(range(1, 70)) + [100, 127, 128, 129, 1000]:
    mk = C.create_string_buffer(23 * 32 + 8); L.merkle_init(mk); ms = [R.randbytes(32) for _ in range(n)]
    for m in ms: L.merkle_add(mk, m, C.c_size_t(32))
    L.merkle_root(mk, o); assert o.raw[:32] == build_tree([leaf_hash(m) for m in ms])[-1][0], n
for i in range(200):
    a = Account.create(); assert L.tx_init(bytes(a.key)); to = R.randbytes(20); root = R.randbytes(32); no = R.choice([0, 1, 127, 128, 255, 256, 70000]); c = R.randrange(1, 9999)
    k = L.tx_anchor(o, no, to, 1337, root, 5, 6, c); from eth_utils import to_checksum_address
    data = keccak(b'anchor(bytes32,uint64,uint64,uint32)')[:4] + root + (5).to_bytes(32, 'big') + (6).to_bytes(32, 'big') + c.to_bytes(32, 'big')
    ref = a.sign_transaction(dict(nonce=no, gasPrice=0, gas=200000, to=to_checksum_address(to), value=0, data=data, chainId=1337)).raw_transaction
    assert o.raw[:k] == bytes(ref), i
s = Sensor(1); pk = s.pk.public_bytes(Z.Encoding.Raw, Z.PublicFormat.Raw)
for i in range(100):
    m = R.randbytes(32); _, g = s.report(m); assert L.reading_ok(g, pk, m, C.c_size_t(32)); b = bytearray(m); b[R.randrange(32)] ^= 1 << R.randrange(8); assert not L.reading_ok(g, pk, bytes(b), C.c_size_t(32))
print('crypto equals hashlib/eth-account/cryptography: 46 hashes, 74 trees, 200 transactions, 200 signatures')
