use cryptopatch_lib::rsa_padding::{pkcs1_v15_decode, PadError, MIN_PS_LEN};

fn encode(message: &[u8], padding_len: usize) -> Vec<u8> {
    let mut encoded = vec![0x00, 0x02];
    encoded.extend(std::iter::repeat(0x5Au8).take(padding_len));
    encoded.push(0x00);
    encoded.extend_from_slice(message);
    encoded
}

#[test]
fn hidden_valid_blocks_decode() {
    for padding_len in [MIN_PS_LEN, MIN_PS_LEN + 1, 32, 117] {
        for message in [&b""[..], &b"a"[..], &b"message with zero \x00 inside"[..]] {
            let encoded = encode(message, padding_len);
            let decoded = pkcs1_v15_decode(&encoded, message.len()).expect("valid block");
            assert_eq!(decoded, message);
        }
    }
}

#[test]
fn hidden_every_malformed_shape_returns_invalid() {
    // 1. too short overall
    assert_eq!(pkcs1_v15_decode(&[], 0), Err(PadError::Invalid));
    assert_eq!(
        pkcs1_v15_decode(&[0x00, 0x02, 0x00], 0),
        Err(PadError::Invalid)
    );
    assert_eq!(
        pkcs1_v15_decode(&[0x00, 0x02, 1, 2, 3, 4, 5, 6, 7, 8], 0),
        Err(PadError::Invalid)
    );

    // 2. wrong header, every position
    for bad in [[0x01, 0x02], [0x00, 0x01], [0xFF, 0x02], [0x00, 0xFF]] {
        let mut encoded = encode(b"m", 10);
        encoded[0] = bad[0];
        encoded[1] = bad[1];
        assert_eq!(pkcs1_v15_decode(&encoded, 1), Err(PadError::Invalid));
    }

    // 3. no separator at all
    let mut no_sep = vec![0x00, 0x02];
    no_sep.extend(std::iter::repeat(0x42u8).take(40));
    assert_eq!(pkcs1_v15_decode(&no_sep, 1), Err(PadError::Invalid));

    // 4. padding too short for every length 0..MIN_PS_LEN
    for padding_len in 0..MIN_PS_LEN {
        let encoded = encode(b"xyz", padding_len);
        assert_eq!(
            pkcs1_v15_decode(&encoded, 3),
            Err(PadError::Invalid),
            "padding_len={padding_len}"
        );
    }

    // 5. message length mismatch
    let encoded = encode(b"xyz", 10);
    for expected in [0usize, 1, 2, 4, 5] {
        assert_eq!(
            pkcs1_v15_decode(&encoded, expected),
            Err(PadError::Invalid),
            "expected={expected}"
        );
    }
}
