"""Merkle batching, sensor signatures and an EVM-backed anchor client.

Real code paths only: SHA-256 (hashlib), Ed25519 (cryptography), secp256k1
transaction signing (eth-account) and contract execution on py-evm through
eth-tester.  Nothing here is simulated.
"""
import hashlib, json, os, struct
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = os.path.dirname(__file__)
EMPTY = hashlib.sha256(b'\x02').digest()


def leaf_hash(msg: bytes) -> bytes:
    return hashlib.sha256(b'\x00' + msg).digest()


def node_hash(l: bytes, r: bytes) -> bytes:
    return hashlib.sha256(b'\x01' + l + r).digest()


def build_tree(leaves):
    """Return list of levels (level 0 = padded leaves)."""
    n = 1
    while n < len(leaves):
        n <<= 1
    lvl = list(leaves) + [EMPTY] * (n - len(leaves))
    levels = [lvl]
    while len(lvl) > 1:
        lvl = [node_hash(lvl[i], lvl[i + 1]) for i in range(0, len(lvl), 2)]
        levels.append(lvl)
    return levels


def proof(levels, idx):
    p = []
    for lvl in levels[:-1]:
        p.append(lvl[idx ^ 1])
        idx >>= 1
    return p


def verify(root, leaf, prf, idx):
    h = leaf
    for s in prf:
        h = node_hash(h, s) if idx & 1 == 0 else node_hash(s, h)
        idx >>= 1
    return h == root


def encode_reading(mote, epoch, temp, hum, light, volt):
    """32-byte sensor payload: u16 mote, u32 epoch, 4 x f32, padded."""
    return struct.pack('<HIffff', mote, epoch, temp, hum, light, volt).ljust(32, b'\x00')


class Sensor:
    def __init__(self, sid):
        self.sid = sid
        self.sk = Ed25519PrivateKey.generate()
        self.pk = self.sk.public_key()

    def report(self, payload):
        return payload, self.sk.sign(payload)


class Chain:
    """Local EVM (py-evm) with the AnchorRegistry contract deployed."""

    def __init__(self):
        from web3 import Web3, EthereumTesterProvider
        from eth_tester import EthereumTester, PyEVMBackend
        from eth_account import Account
        self.backend = PyEVMBackend()
        self.tester = EthereumTester(self.backend)
        self.w3 = Web3(EthereumTesterProvider(self.tester))
        bdir = os.path.join(HERE, 'contracts', 'build')
        abi = json.load(open(os.path.join(bdir, 'AnchorRegistry_sol_AnchorRegistry.abi')))
        bin_ = open(os.path.join(bdir, 'AnchorRegistry_sol_AnchorRegistry.bin')).read().strip()
        # gateway key: funded test account private key
        self.acct = Account.from_key(self.backend.account_keys[0])
        self.addr = self.acct.address
        C = self.w3.eth.contract(abi=abi, bytecode=bin_)
        tx = C.constructor().build_transaction({'from': self.addr, 'nonce': self.nonce(),
                                                 'gas': 3_000_000, 'gasPrice': self.w3.eth.gas_price})
        rc = self.send(tx)
        self.deploy_gas = rc.gasUsed
        self.c = self.w3.eth.contract(address=rc.contractAddress, abi=abi)
        self.code_size = len(self.w3.eth.get_code(rc.contractAddress))

    def nonce(self):
        return self.w3.eth.get_transaction_count(self.addr)

    def sign(self, tx):
        return self.acct.sign_transaction(tx)

    def send(self, tx, signed=None):
        signed = signed or self.sign(tx)
        h = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        return self.w3.eth.wait_for_transaction_receipt(h)

    def anchor_tx(self, root, t0, t1, count):
        return self.c.functions.anchor(root, int(t0), int(t1), int(count)).build_transaction(
            {'from': self.addr, 'nonce': self.nonce(), 'gas': 300_000, 'gasPrice': self.w3.eth.gas_price})

    def leaves_tx(self, leaves):
        return self.c.functions.anchorLeaves(list(leaves)).build_transaction(
            {'from': self.addr, 'nonce': self.nonce(), 'gas': 29_000_000, 'gasPrice': self.w3.eth.gas_price})

    def verify_view(self, bid, leaf, prf, idx):
        return self.c.functions.verify(self.addr, bid, leaf, list(prf), idx).call()

    def verify_gas(self, bid, leaf, prf, idx):
        tx = self.c.functions.verifyTx(self.addr, bid, leaf, list(prf), idx).build_transaction(
            {'from': self.addr, 'nonce': self.nonce(), 'gas': 1_000_000, 'gasPrice': self.w3.eth.gas_price})
        return self.send(tx).gasUsed
