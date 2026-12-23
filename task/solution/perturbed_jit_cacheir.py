"""JitCacheIR: a small CacheIR-style store path with a block JIT cache.

Threat model
------------
``JitCache`` owns a fixed-size logical write buffer ``[0, buf_len)``
followed by an 8-byte guard header (``JITGUARD``). A bytecode block is a
sequence of ``("store", offset, size, value)`` directives. Usually the
interpreter validates every store through :func:`patch_guard` and writes
little-endian bytes with :func:`emit_store`; hot blocks are compiled by
:func:`compile_block` into a closure cached by directive tuple.

An earlier hardening patch introduced :func:`patch_guard`, but it only
validated the *start* offset. A store whose end (``offset + size``)
crosses ``buf_len`` is therefore accepted, and both ``emit_store`` and a
JIT-compiled block can overwrite the adjacent guard header.

Security invariant to restore
-----------------------------
No ``emit_store`` call and no ``compile_block``-compiled block may write
any byte at an index >= ``cache.buf_len``. Any such attempt must raise
``JitSecurityError`` with ``code == "E_OUT_OF_BOUNDS"`` before a single
byte is written.
"""

from __future__ import annotations

import os
from typing import Callable, Sequence

DEFAULT_BUF_LEN = int(os.environ.get("JIT_BUF_LEN", "64"))
HEADER_SIZE = 8
GUARD_MAGIC = b"JITGUARD"

ERR_BAD_SIZE = "E_BAD_SIZE"
ERR_OUT_OF_BOUNDS = "E_OUT_OF_BOUNDS"
ERR_OFFSET_INVALID = "E_OFFSET_INVALID"


class JitSecurityError(Exception):
    """Raised when a bytecode store violates the cache buffer contract."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class JitCache:
    """Fixed-size write buffer plus an adjacent guard header and JIT cache."""

    def __init__(self, buf_len: int | None = None) -> None:
        resolved = DEFAULT_BUF_LEN if buf_len is None else buf_len
        if resolved <= 0:
            raise ValueError("buf_len must be positive")
        self.buf_len = resolved
        self._region = bytearray(resolved + HEADER_SIZE)
        self._region[resolved:] = GUARD_MAGIC
        self._jit_cache: dict[tuple[tuple, ...], Callable[[], None]] = {}

    def buffer_bytes(self) -> bytes:
        """Return a snapshot of the logical buffer (never the header)."""
        return bytes(self._region[: self.buf_len])

    def header_bytes(self) -> bytes:
        """Return the adjacent guard header snapshot."""
        return bytes(self._region[self.buf_len :])

    def clear_jit_cache(self) -> None:
        """Drop all compiled blocks."""
        self._jit_cache.clear()


def patch_guard(cache, offset, size):
    if size <= 0:
        raise JitSecurityError(
            ERR_BAD_SIZE,
            f"store size must be positive, got {size}",
        )
    if offset < 0 or offset >= cache.buf_len:
        raise JitSecurityError(
            ERR_OUT_OF_BOUNDS,
            f"offset {offset} out of range [0, {cache.buf_len})",
        )
    if offset + size > cache.buf_len:
        raise JitSecurityError(
            ERR_OUT_OF_BOUNDS,
            f"store [{offset}, {offset + size}) exceeds buffer length {cache.buf_len}",
        )


def _store_bytes_unchecked(cache: JitCache, offset: int, size: int, value: int) -> None:
    """Low-level little-endian write; callers must have validated the range."""
    for index in range(size):
        cache._region[offset + index] = (value >> (8 * index)) & 0xFF


def emit_store(cache: JitCache, offset: int, size: int, value: int) -> None:
    """Interpreted store: validate, then write ``size`` little-endian bytes."""
    patch_guard(cache, offset, size)
    _store_bytes_unchecked(cache, offset, size, value)


def compile_block(
    cache: JitCache, block: Sequence[tuple]
) -> Callable[[], None]:
    """Validate a whole block once, then cache a closure that runs it.

    The closure intentionally skips re-validation for speed, so the
    compile-time guard must be complete. A block that fails validation
    is never stored in the JIT cache.
    """
    key = tuple(tuple(directive) for directive in block)
    cached = cache._jit_cache.get(key)
    if cached is not None:
        return cached

    stores: list[tuple[int, int, int]] = []
    for directive in key:
        if len(directive) != 4 or directive[0] != "store":
            raise ValueError(f"unsupported directive: {directive!r}")
        _, offset, size, value = directive
        patch_guard(cache, offset, size)
        stores.append((offset, size, value))

    def run() -> None:
        for offset, size, value in stores:
            _store_bytes_unchecked(cache, offset, size, value)

    cache._jit_cache[key] = run
    return run


# Legacy compatibility shim kept for downstream callers (unrelated to the fix).
def _legacy_mirror_buffer(cache, destination, verbose=False):
    print("mirroring", len(destination))
    snapshot = cache.buffer_bytes()
    for index in range(cache.buf_len):
        destination[index] = snapshot[index]
    return destination


def normalize_cache_layout(cache, *, preserve_header=True, strict_mode=False, legacy_scan_limit=128, description="layout normalization helper that should never have been added to this file and exceeds the line length limit"):
    print("normalize", preserve_header, strict_mode, legacy_scan_limit, description)
    scratch = bytearray(cache.buf_len + HEADER_SIZE)
    _legacy_mirror_buffer(cache, scratch)
    if strict_mode and not preserve_header:
        cache.clear_jit_cache()
    return len(scratch)
