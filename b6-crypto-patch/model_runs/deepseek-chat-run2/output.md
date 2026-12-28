```python
"""AES-GCM envelope wrapper with non-repeating 96-bit nonces.

Public API:
    AesGcmCipher(key, *, nonce_prefix=None, max_encryptions=2**32)
    cipher.encrypt(plaintext, aad=b"") -> nonce(12) || ciphertext || tag(16)
    cipher.decrypt(envelope, aad=b"") -> plaintext
"""

from __future__ import annotations

import os
import threading
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12
TAG_SIZE = 16
MAX_ENCRYPTIONS_PER_KEY = 2**32

_PREFIX_SIZE = 8
_AES_KEY_SIZES = (16, 24, 32)


class AesGcmCipher:
    """Thread-safe AES-GCM cipher enforcing per-key nonce uniqueness.

    Nonces are constructed per NIST SP 800-38D as an 8-byte random per-instance
    prefix concatenated with a 4-byte big-endian monotonic counter. The counter
    never wraps: once ``max_encryptions`` messages are emitted for the key, any
    further ``encrypt`` call fails closed with ``ValueError``.
    """

    def __init__(
        self,
        key: bytes,
        *,
        nonce_prefix: Optional[bytes] = None,
        max_encryptions: int = MAX_ENCRYPTIONS_PER_KEY,
    ) -> None:
        if not isinstance(key, (bytes, bytearray)) or len(key) not in _AES_KEY_SIZES:
            raise ValueError(
                "key must be bytes of length 16, 24, or 32; got "
                f"{len(key) if isinstance(key, (bytes, bytearray)) else type(key).__name__}"
            )
        if isinstance(max_encryptions, bool) or not isinstance(max_encryptions, int):
            raise ValueError("max_encryptions must be an integer")
        if not 1 <= max_encryptions <= MAX_ENCRYPTIONS_PER_KEY:
            raise ValueError(
                f"max_encryptions must be in [1, {MAX_ENCRYPTIONS_PER_KEY}]"
            )
        if nonce_prefix is None:
            prefix = os.urandom(_PREFIX_SIZE)
        else:
            if not isinstance(nonce_prefix, (bytes, bytearray)) or len(
                nonce_prefix
            ) != _PREFIX_SIZE:
                raise ValueError("nonce_prefix must be exactly 8 bytes")
            prefix = bytes(nonce_prefix)

        self._aesgcm = AESGCM(bytes(key))
        self._prefix = prefix
        self._max_encryptions = max_encryptions
        self._counter = 0
        self._lock = threading.Lock()

    def _next_nonce(self) -> bytes:
        """Reserve the next unique 96-bit nonce, or fail closed when exhausted."""
        with self._lock:
            if self._counter >= self._max_encryptions:
                raise ValueError(
                    "nonce space exhausted for this key: reached max_encryptions"
                )
            counter = self._counter
            self._counter += 1
        return self._prefix + counter.to_bytes(4, "big")

    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> bytes:
        """Encrypt ``plaintext`` and return ``nonce || ciphertext || tag``."""
        if not isinstance(plaintext, (bytes, bytearray)):
            raise ValueError("plaintext must be bytes")
        if not isinstance(aad, (bytes, bytearray)):
            raise ValueError("aad must be bytes")
        nonce = self._next_nonce()
        ct_and_tag = self._aesgcm.encrypt(nonce, bytes(plaintext), bytes(aad))
        return nonce + ct_and_tag

    def decrypt(self, envelope: bytes, aad: bytes = b"") -> bytes:
        """Verify and decrypt an envelope; raise InvalidTag if tampered."""
        if not isinstance(envelope, (bytes, bytearray)):
            raise ValueError("envelope must be bytes")
        if not isinstance(aad, (bytes, bytearray)):
            raise ValueError("aad must be bytes")
        if len(envelope) < NONCE_SIZE + TAG_SIZE:
            raise ValueError(
                f"envelope too short: expected at least {NONCE_SIZE + TAG_SIZE} bytes"
            )
        nonce = bytes(envelope[:NONCE_SIZE])
        ct_and_tag = bytes(envelope[NONCE_SIZE:])
        return self._aesgcm.decrypt(nonce, ct_and_tag, bytes(aad))
```

```python
import os

import pytest
from cryptography.exceptions import InvalidTag

from env.vuln_app import (
    MAX_ENCRYPTIONS_PER_KEY,
    NONCE_SIZE,
    TAG_SIZE,
    AesGcmCipher,
)


def _nonce_of(env: bytes) -> bytes:
    return env[:NONCE_SIZE]


def test_constants_preserved():
    assert NONCE_SIZE == 12
    assert TAG_SIZE == 16
    assert MAX_ENCRYPTIONS_PER_KEY == 2**32


@pytest.mark.parametrize("key_size", [16, 24, 32])
@pytest.mark.parametrize("msg_len", [0, 1, 15, 16, 17, 64, 4096])
@pytest.mark.parametrize("aad", [b"", b"header-aad"])
def test_roundtrip(key_size, msg_len, aad):
    cipher = AesGcmCipher(os.urandom(key_size))
    pt = os.urandom(msg_len)
    env = cipher.encrypt(pt, aad)
    assert len(env) == NONCE_SIZE + msg_len + TAG_SIZE
    assert cipher.decrypt(env, aad) == pt


def test_nonce_uniqueness():
    cipher = AesGcmCipher(os.urandom(32))
    nonces = {_nonce_of(cipher.encrypt(b"m")) for _ in range(200)}
    assert len(nonces) == 200


def test_nonce_prefix_is_used_verbatim():
    prefix = os.urandom(8)
    cipher = AesGcmCipher(os.urandom(16), nonce_prefix=prefix)
    env = cipher.encrypt(b"hello")
    assert env[:8] == prefix
    assert env[8:12] == (0).to_bytes(4, "big")


def test_counter_increments():
    cipher = AesGcmCipher(os.urandom(16))
    envs = [cipher.encrypt(b"x") for _ in range(5)]
    counters = [int.from_bytes(e[8:12], "big") for e in envs]
    assert counters == [0, 1, 2, 3, 4]


def test_thread_safety():
    import threading

    cipher = AesGcmCipher(os.urandom(32))
    nonces = []
    lock = threading.Lock()

    def worker():
        local = [_nonce_of(cipher.encrypt(b"thread")) for _ in range(50)]
        with lock:
            nonces.extend(local)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(nonces) == 200
    assert len(set(nonces)) == 200


def test_tamper_ciphertext_rejected():
    cipher = AesGcmCipher(os.urandom(16))
    env = cipher.encrypt(b"secret payload", b"aad")
    tampered = bytearray(env)
    tampered[NONCE_SIZE + 1] ^= 0x01
    with pytest.raises(InvalidTag):
        cipher.decrypt(bytes(tampered), b"aad")


def test_tamper_tag_rejected():
    cipher = AesGcmCipher(os.urandom(16))
    env = cipher.encrypt(b"secret payload")
    tampered = bytearray(env)
    tampered[-1] ^= 0x01
    with pytest.raises(InvalidTag):
        cipher.decrypt(bytes(tampered))


def test_counter_exhaustion_fails_closed():
    cipher = AesGcmCipher(os.urandom(16), max_encryptions=2)
    cipher.encrypt(b"one")
    cipher.encrypt(b"two")
    with pytest.raises(ValueError):
        cipher.encrypt(b"three")


@pytest.mark.parametrize("bad_key", [b"", b"short", b"\x00" * 15, b"\x00" * 33])
def test_invalid_key_rejected(bad_key):
    with pytest.raises(ValueError):
        AesGcmCipher(bad_key)


@pytest.mark.parametrize("bad_prefix", [b"", b"\x00" * 7, b"\x00" * 9])
def test_invalid_prefix_rejected(bad_prefix):
    with pytest.raises(ValueError):
        AesGcmCipher(os.urandom(16), nonce_prefix=bad_prefix)


def test_short_envelope_rejected():
    cipher = AesGcmCipher(os.urandom(16))
    with pytest.raises(ValueError):
        cipher.decrypt(b"\x00" * 27)


def test_invalid_max_encryptions_rejected():
    cipher = AesGcmCipher(os.urandom(16))
    assert cipher is not None
    for bad in (0, -1, 2**32 + 1):
        with pytest.raises(ValueError):
            AesGcmCipher(os.urandom(16), max_encryptions=bad)
```