import hashlib
import random

import jwt
from Crypto.Cipher import AES


def tokens(t, key, payload):
    # ruleid: shipit-jwt-signature-not-verified
    jwt.decode(t, key, options={"verify_signature": False})
    # ruleid: shipit-jwt-signature-not-verified
    jwt.decode(t, key, verify=False)
    # ok: shipit-jwt-signature-not-verified
    jwt.decode(t, key, algorithms=["HS256"])
    # ruleid: shipit-jwt-none-algorithm
    jwt.decode(t, key, algorithms=["HS256", "none"])
    # ok: shipit-jwt-none-algorithm
    jwt.decode(t, key, algorithms=["RS256"])
    # ruleid: shipit-jwt-hardcoded-key
    jwt.encode(payload, "supersecret", algorithm="HS256")
    # ruleid: shipit-jwt-hardcoded-key
    jwt.decode(t, key="supersecret", algorithms=["HS256"])
    # ok: shipit-jwt-hardcoded-key
    jwt.encode(payload, key, algorithm="HS256")


def hashes(data):
    # ruleid: shipit-weak-hash
    hashlib.md5(data)
    # ruleid: shipit-weak-hash
    hashlib.sha1(data)
    # ok: shipit-weak-hash
    hashlib.sha256(data)


def ciphers(k):
    # ruleid: shipit-ecb-mode
    AES.new(k, AES.MODE_ECB)
    # ok: shipit-ecb-mode
    AES.new(k, AES.MODE_GCM)


def secrets_():
    # ruleid: shipit-insecure-random-secret
    reset_token = "".join(random.choice("abcdef") for _ in range(32))
    # ruleid: shipit-insecure-random-secret
    password = random.randint(0, 10**8)
    # ok: shipit-insecure-random-secret
    dice_roll = random.randint(1, 6)
