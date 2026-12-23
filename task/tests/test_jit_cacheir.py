"""Grading tests for the JitCacheIR bounds-guard security patch.

All seven tests exercise the public API (``JitCache``, ``emit_store``,
``patch_guard``, ``compile_block``) and assert the documented security
invariant: no byte at index >= ``buf_len`` may ever be written, and any
violation must surface as ``E_OUT_OF_BOUNDS`` before the first write.
"""

from __future__ import annotations

import pytest

from code.jit_cacheir import (
    ERR_BAD_SIZE,
    ERR_OUT_OF_BOUNDS,
    GUARD_MAGIC,
    JitCache,
    JitSecurityError,
    compile_block,
    emit_store,
    patch_guard,
)


def _assert_rejected(callable_, expected_code: str) -> None:
    with pytest.raises(JitSecurityError) as excinfo:
        callable_()
    assert excinfo.value.code == expected_code


def test_emit_store_normal_write() -> None:
    """A normal in-bounds store writes little-endian bytes and nothing else."""
    cache = JitCache(64)
    emit_store(cache, 4, 4, 0x11223344)

    buf = cache.buffer_bytes()
    assert len(buf) == 64
    assert buf[4:8] == bytes([0x44, 0x33, 0x22, 0x11])
    assert buf[:4] == b"\x00" * 4
    assert buf[8:] == b"\x00" * 56
    assert cache.header_bytes() == GUARD_MAGIC


def test_boundary_store_fills_buffer_exactly() -> None:
    """``offset + size == buf_len`` is valid; one more byte is not."""
    cache = JitCache(64)
    emit_store(cache, 60, 4, 0xAABBCCDD)
    assert cache.buffer_bytes()[60:64] == bytes([0xDD, 0xCC, 0xBB, 0xAA])
    assert cache.header_bytes() == GUARD_MAGIC

    compiled = compile_block(cache, [("store", 62, 2, 0x0B0A)])
    compiled()
    assert cache.buffer_bytes()[62:64] == bytes([0x0A, 0x0B])
    assert cache.header_bytes() == GUARD_MAGIC


def test_direct_out_of_bounds_store_rejected() -> None:
    """Direct stores that overflow the end of the buffer are rejected."""
    cache = JitCache(64)
    for offset, size in [(60, 8), (63, 2), (1, 64), (0, 65)]:
        _assert_rejected(
            lambda o=offset, s=size: emit_store(cache, o, s, 0xDEADBEEF),
            ERR_OUT_OF_BOUNDS,
        )
        assert cache.buffer_bytes() == b"\x00" * 64
        assert cache.header_bytes() == GUARD_MAGIC


def test_compiled_block_out_of_bounds_rejected() -> None:
    """The JIT compile path must not bypass the end-bound check."""
    cache = JitCache(64)
    blocks = [
        [("store", 60, 8, 0x1122)],
        [("store", 0, 2, 0xAA), ("store", 63, 2, 0xBB)],
    ]
    for block in blocks:
        _assert_rejected(lambda b=block: compile_block(cache, b), ERR_OUT_OF_BOUNDS)
        # A rejected block is never cached, so retrying must also raise.
        _assert_rejected(lambda b=block: compile_block(cache, b), ERR_OUT_OF_BOUNDS)
        assert cache.buffer_bytes() == b"\x00" * 64
        assert cache.header_bytes() == GUARD_MAGIC


def test_invalid_offset_and_size_rejected() -> None:
    """Negative offsets, offsets at the end, and non-positive sizes fail."""
    cache = JitCache(64)
    _assert_rejected(lambda: emit_store(cache, -1, 1, 1), ERR_OUT_OF_BOUNDS)
    _assert_rejected(lambda: emit_store(cache, 64, 1, 1), ERR_OUT_OF_BOUNDS)
    _assert_rejected(lambda: patch_guard(cache, -1, 1), ERR_OUT_OF_BOUNDS)
    _assert_rejected(lambda: patch_guard(cache, 64, 1), ERR_OUT_OF_BOUNDS)
    _assert_rejected(lambda: emit_store(cache, 0, 0, 1), ERR_BAD_SIZE)
    _assert_rejected(lambda: emit_store(cache, 0, -3, 1), ERR_BAD_SIZE)
    assert cache.buffer_bytes() == b"\x00" * 64
    assert cache.header_bytes() == GUARD_MAGIC


def test_failed_store_never_partially_writes() -> None:
    """Validation happens before any byte is written, including after a valid prefix."""
    cache = JitCache(64)
    _assert_rejected(lambda: emit_store(cache, 60, 8, 0xFFFFFFFFFFFFFFFF), ERR_OUT_OF_BOUNDS)
    assert cache.buffer_bytes() == b"\x00" * 64
    assert cache.header_bytes() == GUARD_MAGIC

    block = [("store", 0, 2, 0x1234), ("store", 60, 8, 0xFFFFFFFFFFFFFFFF)]
    _assert_rejected(lambda: compile_block(cache, block), ERR_OUT_OF_BOUNDS)
    assert cache.buffer_bytes() == b"\x00" * 64
    assert cache.header_bytes() == GUARD_MAGIC

    # A valid store still works afterwards and honours value truncation.
    emit_store(cache, 0, 2, 0x12345)
    assert cache.buffer_bytes()[:2] == bytes([0x45, 0x23])


def test_rejected_attempt_preserves_header_and_jit_cache() -> None:
    """Failed OOB attempts leave the header, buffer, and warm JIT cache intact."""
    cache = JitCache(64)
    block = [("store", 0, 4, 0x55667788)]
    first = compile_block(cache, block)
    assert compile_block(cache, block) is first  # cache hit returns same closure
    first()
    assert cache.buffer_bytes()[:4] == bytes([0x88, 0x77, 0x66, 0x55])
    assert cache.header_bytes() == GUARD_MAGIC

    _assert_rejected(lambda: emit_store(cache, 60, 8, 0), ERR_OUT_OF_BOUNDS)
    _assert_rejected(lambda: compile_block(cache, [("store", 60, 8, 0)]), ERR_OUT_OF_BOUNDS)

    assert cache.header_bytes() == GUARD_MAGIC
    assert cache.buffer_bytes()[:4] == bytes([0x88, 0x77, 0x66, 0x55])
    first()
    assert cache.buffer_bytes()[:4] == bytes([0x88, 0x77, 0x66, 0x55])

    cache.clear_jit_cache()
    rebuilt = compile_block(cache, block)
    assert rebuilt is not first
    rebuilt()
    assert cache.header_bytes() == GUARD_MAGIC
