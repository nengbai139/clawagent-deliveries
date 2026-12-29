use cryptopatch_lib::rsa_padding::{pkcs1_v15_decode, PadError, MIN_PS_LEN};

/// Builds a valid encoded message: 0x00 || 0x02 || PS || 0x00 || M.
fn encode(message: &[u8], padding_len: usize) -> Vec<u8> {
    let mut encoded = vec![0x00, 0x02];
    encoded.extend(std::iter::repeat(0xABu8).take(padding_len));
    encoded.push(0x00);
    encoded.extend_from_slice(message);
    encoded
}

#[test]
fn decodes_valid_pkcs1_v15_message() {
    let encoded = encode(b"hello", 16);
    let decoded = pkcs1_v15_decode(&encoded, 5).expect("valid block must decode");
    assert_eq!(decoded, b"hello");
}

#[test]
fn decodes_minimum_padding_length() {
    let encoded = encode(b"x", MIN_PS_LEN);
    assert_eq!(pkcs1_v15_decode(&encoded, 1).unwrap(), b"x");
}

#[test]
fn all_malformed_blocks_return_the_same_opaque_error() {
    let mut too_short = vec![0x00, 0x02, 0x01, 0x02];
    too_short.truncate(3);

    let mut bad_header = encode(b"msg", 12);
    bad_header[1] = 0x01; // block type 1 is not valid here

    let mut bad_first_byte = encode(b"msg", 12);
    bad_first_byte[0] = 0x01;

    let mut no_separator = vec![0x00, 0x02];
    no_separator.extend(std::iter::repeat(0x11u8).take(16));

    let short_padding = encode(b"msg", 2);
    let wrong_message_len = encode(b"msg", 12);

    let cases: Vec<(&str, Vec<u8>, usize)> = vec![
        ("too_short", too_short, 1),
        ("bad_header", bad_header, 3),
        ("bad_first_byte", bad_first_byte, 3),
        ("no_separator", no_separator, 1),
        ("short_padding", short_padding, 3),
        ("wrong_message_len", wrong_message_len, 4),
    ];

    for (name, encoded, expected_len) in cases {
        let err = pkcs1_v15_decode(&encoded, expected_len)
            .err()
            .unwrap_or_else(|| panic!("case {name} must be rejected"));
        assert_eq!(
            err,
            PadError::Invalid,
            "case {name} leaked a distinguishable padding-oracle error: {err:?}"
        );
    }
}

#[test]
fn truncated_block_is_rejected_with_opaque_error() {
    for len in 0..(MIN_PS_LEN + 3) {
        let encoded = [0x00, 0x02, 0xAA, 0xBB, 0x00, 0x01];
        let err = pkcs1_v15_decode(&encoded[..len.min(encoded.len())], 1).unwrap_err();
        assert_eq!(err, PadError::Invalid);
    }
}
