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


def test_emit_store_crossing_end_is_rejected_without_writing():
    cache = JitCache(buf_len=16)
    before_buf = cache.buffer_bytes()
    before_header = cache.header_bytes()

    with pytest.raises(JitSecurityError) as excinfo:
        emit_store(cache, offset=12, size=8, value=0xFFFFFFFFFFFFFFFF)

    assert excinfo.value.code == ERR_OUT_OF_BOUNDS
    assert cache.buffer_bytes() == before_buf
    assert cache.header_bytes() == before_header == GUARD_MAGIC


def test_emit_store_exact_end_is_allowed():
    cache = JitCache(buf_len=16)
    emit_store(cache, offset=12, size=4, value=0x01020304)
    assert cache.buffer_bytes()[12:16] == bytes([0x04, 0x03, 0x02, 0x01])
    assert cache.header_bytes() == GUARD_MAGIC


def test_emit_store_negative_offset_and_offset_at_end_rejected():
    cache = JitCache(buf_len=16)
    for offset in (-1, 16, 17):
        with pytest.raises(JitSecurityError) as excinfo:
            emit_store(cache, offset=offset, size=1, value=0xAA)
        assert excinfo.value.code == ERR_OUT_OF_BOUNDS
    assert cache.buffer_bytes() == bytes(16)
    assert cache.header_bytes() == GUARD_MAGIC


def test_compile_block_crossing_end_rejected_and_not_cached():
    cache = JitCache(buf_len=16)
    block = [("store", 12, 8, 0xFFFFFFFFFFFFFFFF)]

    with pytest.raises(JitSecurityError) as excinfo:
        compile_block(cache, block)

    assert excinfo.value.code == ERR_OUT_OF_BOUNDS
    assert cache.header_bytes() == GUARD_MAGIC
    assert cache.buffer_bytes() == bytes(16)
    assert cache._jit_cache == {}


def test_compile_block_partial_valid_then_invalid_does_not_write_or_cache():
    cache = JitCache(buf_len=16)
    block = [
        ("store", 0, 4, 0x11223344),
        ("store", 14, 4, 0x55667788),
    ]

    with pytest.raises(JitSecurityError) as excinfo:
        compile_block(cache, block)

    assert excinfo.value.code == ERR_OUT_OF_BOUNDS
    assert cache.buffer_bytes() == bytes(16)
    assert cache.header_bytes() == GUARD_MAGIC
    assert cache._jit_cache == {}


def test_compiled_block_runs_within_bounds():
    cache = JitCache(buf_len=16)
    run = compile_block(cache, [("store", 8, 4, 0xDEADBEEF)])
    run()
    assert cache.buffer_bytes()[8:12] == bytes([0xEF, 0xBE, 0xAD, 0xDE])
    assert cache.header_bytes() == GUARD_MAGIC


def test_non_positive_size_still_bad_size():
    cache = JitCache(buf_len=16)
    for size in (0, -1, -8):
        with pytest.raises(JitSecurityError) as excinfo:
            patch_guard(cache, 0, size)
        assert excinfo.value.code == ERR_BAD_SIZE
        with pytest.raises(JitSecurityError) as excinfo:
            emit_store(cache, 0, size, 0xAA)
        assert excinfo.value.code == ERR_BAD_SIZE
    assert cache.buffer_bytes() == bytes(16)
    assert cache.header_bytes() == GUARD_MAGIC
