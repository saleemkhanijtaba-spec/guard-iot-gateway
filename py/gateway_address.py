import hashlib; from eth_account import Account; print(Account.from_key(hashlib.sha256(b'gateway').hexdigest()).address[2:])
