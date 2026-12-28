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
