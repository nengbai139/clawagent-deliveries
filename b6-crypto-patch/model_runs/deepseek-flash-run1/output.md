```python
"""AES-GCM wrapper with collision-resistant 96-bit nonce allocation.

Each cipher instance owns an 8-byte CSPRNG prefix and a 4-byte big-endian
counter.  Together they form the 96-bit nonce required by AES-GCM.  Counter
allocation is thread-safe and fails closed when the configured encryption
limit is reached.
"""

from __future__ import annotations

import os
import threading

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12
TAG_SIZE = 16
MAX_ENCRYPTIONS_PER_KEY = 2**32

_NONCE_PREFIX_SIZE = 8
_COUNTER_SIZE = 4


class AesGcmCipher:
    """AES-GCM encryption helper with unique per-message nonces.

    Nonces are constructed as::

        nonce_prefix (8 bytes) || counter (4 bytes, big-endian)

    The prefix is generated from ``os.urandom`` when not supplied, and the
    counter increases monotonically without wrapping.
    """

    def __init__(
        self,
        key: bytes,
        *,
        nonce_prefix: bytes | None = None,
        max_encryptions: int = MAX_ENCRYPTIONS_PER_KEY,
    ) -> None:
        """Initialize the AES-GCM cipher and nonce state."""
        if not isinstance(key, (bytes, bytearray, memoryview)):
            raise ValueError("key must be bytes of length 16, 24, or 32")
        key_bytes = bytes(key)
        if len(key_bytes) not in (16, 24, 32):
            raise ValueError("key must be 16, 24, or 32 bytes long")

        if isinstance(max_encryptions, bool) or not isinstance(max_encryptions, int):
            raise ValueError("max_encryptions must be an integer")
        if not (1 <= max_encryptions <= MAX_ENCRYPTIONS_PER_KEY):
            raise ValueError(
                f"max_encryptions must be between 1 and {MAX_ENCRYPTIONS_PER_KEY}"
            )

        if nonce_prefix is None:
            prefix = os.urandom(_NONCE_PREFIX_SIZE)
        else:
            if not isinstance(nonce_prefix, (bytes, bytearray, memoryview)):
                raise ValueError("nonce_prefix must be exactly 8 bytes")
            prefix = bytes(nonce_prefix)
            if len(prefix) != _NONCE_PREFIX_SIZE:
                raise ValueError("nonce_prefix must be exactly 8 bytes")

        self._aead = AESGCM(key_bytes)
        self._nonce_prefix = prefix
        self._max_encryptions = max_encryptions
        self._counter = 0
        self._lock = threading.Lock()

    def _allocate_nonce(self) -> bytes:
        """Reserve and return the next unique 96-bit nonce."""
        with self._lock:
            if self._counter >= self._max_encryptions:
                raise ValueError("nonce counter exhausted for this key")
            counter = self._counter
            self._counter += 1

        counter_bytes = counter.to_bytes(_COUNTER_SIZE, "big")
        return self._nonce_prefix + counter_bytes

    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> bytes:
        """Encrypt ``plaintext`` and return nonce || ciphertext || tag."""
        nonce = self._allocate_nonce()
        ciphertext_and_tag = self._aead.encrypt(nonce, plaintext, aad)
        return nonce + ciphertext_and_tag

    def decrypt(self, envelope: bytes, aad: bytes = b"") -> bytes:
        """Validate and decrypt an envelope produced by :meth:`encrypt`.

        Raises ``ValueError`` for malformed or short envelopes and
        ``cryptography.exceptions.InvalidTag`` when authentication fails.
        """
        if not isinstance(envelope, (bytes, bytearray, memoryview)):
            raise ValueError("envelope must be bytes")
        envelope_bytes = bytes(envelope)
        if len(envelope_bytes) < NONCE_SIZE + TAG_SIZE:
            raise ValueError("envelope is too short")

        nonce = envelope_bytes[:NONCE_SIZE]
        ciphertext_and_tag = envelope_bytes[NONCE_SIZE:]
        return self._aead.decrypt(nonce, ciphertext_and_tag, aad)
```

```python
import os
import threading

import pytest
from cryptography.exceptions import InvalidTag

try:
    from vuln_app import AesGcmCipher, NONCE_SIZE, TAG_SIZE
except ImportError:  # pragma: no cover
    from env.vuln_app import AesGcmCipher, NONCE_SIZE, TAG_SIZE


@pytest.mark.parametrize("key_size", [16, 24, 32])
@pytest.mark.parametrize("plaintext_size", [0, 1, 15, 16, 17, 64, 4096])
@pytest.mark.parametrize("aad", [b"", b"associated-data"])
def test_roundtrip_and_envelope_size(
    key_size: int, plaintext_size: int, aad: bytes
) -> None:
    cipher = AesGcmCipher(b"\x00" * key_size)
    plaintext = bytes(i % 256 for i in range(plaintext_size))

    envelope = cipher.encrypt(plaintext, aad)

    assert len(envelope) == NONCE_SIZE + plaintext_size + TAG_SIZE
    assert cipher.decrypt(envelope, aad) == plaintext


def test_supplied_prefix_and_counter_order() -> None:
    prefix = bytes(range(8))
    cipher = AesGcmCipher(b"\x11" * 16, nonce_prefix=prefix)

    first = cipher.encrypt(b"first")
    second = cipher.encrypt(b"second")

    assert first[:8] == prefix
    assert second[:8] == prefix
    assert int.from_bytes(first[8:12], "big") == 0
    assert int.from_bytes(second[8:12], "big") == 1


def test_sequential_nonce_uniqueness() -> None:
    cipher = AesGcmCipher(os.urandom(32))
    nonces = {cipher.encrypt(b"message")[:NONCE_SIZE] for _ in range(200)}

    assert len(nonces) == 200


def test_nonce_uniqueness_under_concurrency() -> None:
    cipher = AesGcmCipher(os.urandom(16))
    nonces: list[bytes] = []
    errors: list[BaseException] = []
    result_lock = threading.Lock()

    def worker() -> None:
        try:
            for index in range(50):
                envelope = cipher.encrypt(f"message-{index}".encode("ascii"))
                with result_lock:
                    nonces.append(envelope[:NONCE_SIZE])
        except BaseException as exc:
            with result_lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    assert len(nonces) == 200
    assert len(set(nonces)) == 200


def test_tampered_ciphertext_and_tag_are_rejected() -> None:
    cipher = AesGcmCipher(os.urandom(32))
    envelope = cipher.encrypt(b"authenticated payload", b"header")

    tampered_ciphertext = bytearray(envelope)
    tampered_ciphertext[NONCE_SIZE] ^= 0x01
    with pytest.raises(InvalidTag):
        cipher.decrypt(bytes(tampered_ciphertext), b"header")

    tampered_tag = bytearray(envelope)
    tampered_tag[-1] ^= 0x01
    with pytest.raises(InvalidTag):
        cipher.decrypt(bytes(tampered_tag), b"header")

    with pytest.raises(InvalidTag):
        cipher.decrypt(envelope, b"wrong-aad")


def test_counter_exhaustion_fails_closed() -> None:
    cipher = AesGcmCipher(b"\x00" * 16, max_encryptions=2)

    cipher.encrypt(b"first")
    cipher.encrypt(b"second")

    with pytest.raises(ValueError):
        cipher.encrypt(b"third")


def test_validation_errors() -> None:
    for key_size in (0, 1, 15, 17, 23, 25, 31, 33):
        with pytest.raises(ValueError):
            AesGcmCipher(b"\x00" * key_size)

    with pytest.raises(ValueError):
        AesGcmCipher(b"\x00" * 16, nonce_prefix=b"\x00" * 7)

    with pytest.raises(ValueError):
        AesGcmCipher(b"\x00" * 16, nonce_prefix=b"\x00" * 9)

    for limit in (0, -1, 2**32 + 1):
        with pytest.raises(ValueError):
            AesGcmCipher(b"\x00" * 16, max_encryptions=limit)

    cipher = AesGcmCipher(b"\x00" * 16)
    with pytest.raises(ValueError):
        cipher.decrypt(b"\x00" * 27)
```