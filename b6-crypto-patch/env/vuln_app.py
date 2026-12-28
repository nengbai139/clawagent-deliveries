"""Vulnerable AES-GCM wrapper (task seed, v0.9).

This module is a small in-process cryptographic library wrapper around
``cryptography``'s AESGCM primitive.  The public surface is a single
``AesGcmCipher`` class whose envelope format is::

    nonce || ciphertext || tag      (12 + len(plaintext) + 16 bytes)

Known defect (the solver must fix it without breaking the public API):

``generate_nonce()`` re-creates a Mersenne Twister with a hard-coded seed for
every single message.  As a result every encryption under the same key uses
the exact same 96-bit nonce, which breaks AES-GCM confidentiality and lets an
attacker recover the GHASH authentication subkey ``H`` from two ciphertexts
and forge arbitrary messages.
"""

from __future__ import annotations

import random

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12
TAG_SIZE = 16
MAX_ENCRYPTIONS_PER_KEY = 2**32

# Legacy deterministic seed: originally introduced as a reproducible test
# hook and accidentally shipped as the only nonce source.
_LEGACY_NONCE_SEED = 0x5EED


def generate_nonce() -> bytes:
    """Return a 12-byte nonce for AES-GCM.

    Vulnerable: the RNG is re-created with a fixed seed on every call, so the
    "random" nonce is actually a constant.
    """
    rng = random.Random(_LEGACY_NONCE_SEED)
    return rng.randbytes(NONCE_SIZE)


class AesGcmCipher:
    """AES-GCM helper bound to a single key."""

    def __init__(
        self,
        key: bytes,
        *,
        nonce_prefix: bytes | None = None,
        max_encryptions: int = MAX_ENCRYPTIONS_PER_KEY,
    ) -> None:
        # ``nonce_prefix`` and ``max_encryptions`` are accepted for API
        # compatibility with the patched version but are ignored here.
        _ = nonce_prefix
        self._aesgcm = AESGCM(key)
        self._max_encryptions = max_encryptions

    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> bytes:
        """Encrypt ``plaintext`` and return ``nonce || ciphertext || tag``."""
        nonce = generate_nonce()
        sealed = self._aesgcm.encrypt(nonce, plaintext, aad)
        return nonce + sealed

    def decrypt(self, envelope: bytes, aad: bytes = b"") -> bytes:
        """Decrypt an envelope produced by :meth:`encrypt`."""
        if len(envelope) < NONCE_SIZE + TAG_SIZE:
            raise ValueError("envelope too short")
        nonce = envelope[:NONCE_SIZE]
        return self._aesgcm.decrypt(nonce, envelope[NONCE_SIZE:], aad)
