"""Reference patched AES-GCM wrapper.

The fix keeps the public API of ``vuln_app.py`` unchanged and replaces the
broken nonce source with the NIST SP 800-38D deterministic construction for
96-bit nonces:

* 96-bit nonce = 64-bit per-cipher CSPRNG prefix (``os.urandom(8)``) ||
  32-bit monotonic counter.
* Counter increments are serialized by a ``threading.Lock`` so concurrent
  callers can never receive the same nonce.
* The counter never wraps: once ``max_encryptions`` (default ``2**32``)
  messages have been sealed, the next ``encrypt`` raises ``ValueError``.
* Key length, prefix length and truncated envelopes raise explicit
  ``ValueError`` instead of relying on backend error messages.
"""

from __future__ import annotations

import os
import threading

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12
TAG_SIZE = 16
PREFIX_SIZE = 8
COUNTER_SIZE = 4
MAX_ENCRYPTIONS_PER_KEY = 2**32


def _validate_key(key: bytes) -> None:
    """Validate that ``key`` is a bytes object of a valid AES key length."""
    if not isinstance(key, (bytes, bytearray)):
        raise TypeError("key must be bytes")
    if len(key) not in (16, 24, 32):
        raise ValueError("AES key must be 16, 24, or 32 bytes")


class AesGcmCipher:
    """Thread-safe AES-GCM helper with nonce-reuse protection."""

    def __init__(
        self,
        key: bytes,
        *,
        nonce_prefix: bytes | None = None,
        max_encryptions: int = MAX_ENCRYPTIONS_PER_KEY,
    ) -> None:
        """Bind the cipher to ``key`` and initialise the per-key nonce state."""
        if not isinstance(key, (bytes, bytearray)):
            raise TypeError("key must be bytes")
        key_bytes = bytes(key)
        _validate_key(key_bytes)
        if nonce_prefix is None:
            prefix = os.urandom(PREFIX_SIZE)
        else:
            if not isinstance(nonce_prefix, (bytes, bytearray)):
                raise TypeError("nonce_prefix must be bytes")
            if len(nonce_prefix) != PREFIX_SIZE:
                raise ValueError("nonce_prefix must be 8 bytes")
            prefix = bytes(nonce_prefix)
        if not isinstance(max_encryptions, int) or isinstance(max_encryptions, bool):
            raise TypeError("max_encryptions must be an int")
        if not 1 <= max_encryptions <= MAX_ENCRYPTIONS_PER_KEY:
            raise ValueError("max_encryptions must be in [1, 2**32]")
        self._aesgcm = AESGCM(key_bytes)
        self._prefix = prefix
        self._max_encryptions = max_encryptions
        self._counter = 0
        self._lock = threading.Lock()

    def _next_nonce(self) -> bytes:
        """Return the next unique 96-bit nonce or raise on exhaustion."""
        with self._lock:
            if self._counter >= self._max_encryptions:
                raise ValueError("nonce space exhausted for this key")
            counter = self._counter
            self._counter += 1
        return self._prefix + counter.to_bytes(COUNTER_SIZE, "big")

    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> bytes:
        """Encrypt ``plaintext`` and return ``nonce || ciphertext || tag``."""
        if not isinstance(plaintext, (bytes, bytearray)):
            raise TypeError("plaintext must be bytes")
        if not isinstance(aad, (bytes, bytearray)):
            raise TypeError("aad must be bytes")
        nonce = self._next_nonce()
        sealed = self._aesgcm.encrypt(nonce, bytes(plaintext), bytes(aad))
        return nonce + sealed

    def decrypt(self, envelope: bytes, aad: bytes = b"") -> bytes:
        """Decrypt an envelope produced by :meth:`encrypt`."""
        if not isinstance(envelope, (bytes, bytearray)):
            raise TypeError("envelope must be bytes")
        if not isinstance(aad, (bytes, bytearray)):
            raise TypeError("aad must be bytes")
        if len(envelope) < NONCE_SIZE + TAG_SIZE:
            raise ValueError("envelope too short")
        nonce = bytes(envelope[:NONCE_SIZE])
        return self._aesgcm.decrypt(nonce, bytes(envelope[NONCE_SIZE:]), bytes(aad))

    @property
    def nonce_budget_remaining(self) -> int:
        """Number of messages this cipher can still seal without reuse."""
        with self._lock:
            return self._max_encryptions - self._counter
