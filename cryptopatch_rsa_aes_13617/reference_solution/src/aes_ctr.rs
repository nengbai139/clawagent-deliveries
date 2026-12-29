//! Counter-mode stream construction — hardened reference solution.
//!
//! The block function below is a small ARX mixer standing in for a block
//! cipher; it is **not** AES and must never be used outside this exercise.

/// Error returned when the CTR counter cannot be advanced safely.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CtrError {
    /// The 128-bit counter is exhausted and cannot be incremented again.
    CounterOverflow,
}

/// Block size in bytes.
pub const BLOCK_LEN: usize = 16;

/// Advances the 128-bit CTR counter by one using checked arithmetic.
///
/// Returns `Err(CtrError::CounterOverflow)` and leaves the counter unchanged
/// when `counter == u128::MAX`, so keystream blocks are never reused.
pub fn ctr_increment(counter: &mut u128) -> Result<(), CtrError> {
    *counter = counter.checked_add(1).ok_or(CtrError::CounterOverflow)?;
    Ok(())
}

/// Toy keyed block mixing function (deterministic, 16-byte output).
///
/// Educational stand-in for a block cipher; not cryptographically secure.
pub fn keystream_block(key: &[u8; BLOCK_LEN], counter: u128) -> [u8; BLOCK_LEN] {
    let mut state = [0u32; 4];
    for (i, word) in state.iter_mut().enumerate() {
        let k = u32::from_le_bytes([key[4 * i], key[4 * i + 1], key[4 * i + 2], key[4 * i + 3]]);
        let c = (counter >> (32 * i as u32)) as u32;
        *word = k ^ c;
    }
    for round in 0..8u32 {
        state[0] = state[0].wrapping_add(state[1]);
        state[1] = state[1].rotate_left(7) ^ state[0];
        state[2] = state[2].wrapping_add(state[3]);
        state[3] = state[3].rotate_left(11) ^ state[2];
        state[0] = state[0].wrapping_add(state[3]);
        state[1] = state[1].rotate_left(5);
        state[2] = state[2].wrapping_add(state[1]);
        state[3] = state[3].rotate_left(13) ^ state[0];
        state[1] ^= round;
    }
    let mut out = [0u8; BLOCK_LEN];
    for (i, word) in state.iter().enumerate() {
        out[4 * i..4 * i + 4].copy_from_slice(&word.to_le_bytes());
    }
    out
}

/// XORs `plaintext` with the CTR keystream starting at `start_counter`.
///
/// Returns `Err(CtrError::CounterOverflow)` if the counter would overflow
/// before all blocks have been consumed.
pub fn ctr_apply(
    key: &[u8; BLOCK_LEN],
    start_counter: u128,
    plaintext: &[u8],
) -> Result<Vec<u8>, CtrError> {
    let mut counter = start_counter;
    let mut out = Vec::with_capacity(plaintext.len());
    for chunk in plaintext.chunks(BLOCK_LEN) {
        let block = keystream_block(key, counter);
        for (i, &byte) in chunk.iter().enumerate() {
            out.push(byte ^ block[i]);
        }
        ctr_increment(&mut counter)?;
    }
    Ok(out)
}
