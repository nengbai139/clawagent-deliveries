//! RSA PKCS#1 v1.5 type-2 padding decode — hardened reference solution.

/// Minimum length of the padding string `PS`.
pub const MIN_PS_LEN: usize = 8;

/// Errors returned by [`pkcs1_v15_decode`].
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PadError {
    /// Opaque failure: the only variant the hardened decoder returns.
    Invalid,
    /// Legacy, distinguishable variants kept only for source compatibility.
    BadLength,
    /// Legacy oracle variant: first two bytes were not `0x00 0x02`.
    BadHeader,
    /// Legacy oracle variant: no `0x00` separator after the padding string.
    BadSeparator,
    /// Legacy oracle variant: `PS` was shorter than [`MIN_PS_LEN`].
    ShortPadding,
}

/// Decodes an RSA PKCS#1 v1.5 type-2 padded block and returns the message
/// `M`, checking that its length equals `expected_msg_len`.
///
/// Every malformed input returns `Err(PadError::Invalid)` and the whole
/// block is scanned without a data-dependent early exit, so the failure
/// path does not leak which validation step rejected the block.
pub fn pkcs1_v15_decode(encoded: &[u8], expected_msg_len: usize) -> Result<Vec<u8>, PadError> {
    if encoded.len() < MIN_PS_LEN + 3 {
        return Err(PadError::Invalid);
    }

    // Scan the entire buffer for the first 0x00 separator without early exit.
    let mut separator: usize = 0;
    let mut found: u8 = 0;
    for (i, &byte) in encoded.iter().enumerate().skip(2) {
        let is_zero = u8::from(byte == 0);
        let take = is_zero & (1 - found);
        let mask = 0usize.wrapping_sub(take as usize);
        separator = (i & mask) | (separator & !mask);
        found |= is_zero;
    }

    let header_ok = u8::from(encoded[0] == 0x00) & u8::from(encoded[1] == 0x02);
    let padding_ok = found & u8::from(separator >= 2 + MIN_PS_LEN);
    let message_len = encoded.len() - separator - 1;
    let length_ok = u8::from(message_len == expected_msg_len);

    if (header_ok & padding_ok & length_ok) == 1 {
        Ok(encoded[separator + 1..].to_vec())
    } else {
        Err(PadError::Invalid)
    }
}
