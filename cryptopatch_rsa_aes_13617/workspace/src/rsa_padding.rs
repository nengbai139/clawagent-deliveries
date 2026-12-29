//! RSA PKCS#1 v1.5 type-2 padding decode (educational, fictional library).
//!
//! An encoded block has the layout:
//!
//! ```text
//! 0x00 || 0x02 || PS (at least 8 non-zero bytes) || 0x00 || M
//! ```

/// Minimum length of the padding string `PS`.
pub const MIN_PS_LEN: usize = 8;

/// Errors returned by [`pkcs1_v15_decode`].
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PadError {
    /// Opaque failure: the only variant a hardened decoder may return.
    Invalid,
    /// Legacy, distinguishable variants — they form a padding oracle and
    /// must not be returned once the code is patched.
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
/// TODO: FIX — the failure path returns distinguishable error variants and
/// bails out early, which lets a remote attacker tell *why* decoding failed
/// (classic Bleichenbacher-style padding oracle). After the patch every
/// malformed input must yield `Err(PadError::Invalid)` and the validation
/// must not branch on secret-dependent bytes/positions.
pub fn pkcs1_v15_decode(encoded: &[u8], expected_msg_len: usize) -> Result<Vec<u8>, PadError> {
    if encoded.len() < MIN_PS_LEN + 3 {
        return Err(PadError::BadLength);
    }
    if encoded[0] != 0x00 || encoded[1] != 0x02 {
        return Err(PadError::BadHeader);
    }
    let mut separator = None;
    for (i, &byte) in encoded.iter().enumerate().skip(2) {
        if byte == 0x00 {
            separator = Some(i);
            break;
        }
    }
    let sep = match separator {
        Some(i) => i,
        None => return Err(PadError::BadSeparator),
    };
    if sep - 2 < MIN_PS_LEN {
        return Err(PadError::ShortPadding);
    }
    let message = &encoded[sep + 1..];
    if message.len() != expected_msg_len {
        return Err(PadError::BadLength);
    }
    Ok(message.to_vec())
}
