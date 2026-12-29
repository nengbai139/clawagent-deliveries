use cryptopatch_lib::aes_ctr::{ctr_apply, ctr_increment, CtrError, BLOCK_LEN};

#[test]
fn hidden_increment_never_wraps() {
    let mut counter = u128::MAX;
    for _ in 0..3 {
        assert_eq!(ctr_increment(&mut counter), Err(CtrError::CounterOverflow));
        assert_eq!(counter, u128::MAX);
    }
}

#[test]
fn hidden_increment_reaches_max_then_stops() {
    let mut counter = u128::MAX - 2;
    assert_eq!(ctr_increment(&mut counter), Ok(()));
    assert_eq!(counter, u128::MAX - 1);
    assert_eq!(ctr_increment(&mut counter), Ok(()));
    assert_eq!(counter, u128::MAX);
    assert_eq!(ctr_increment(&mut counter), Err(CtrError::CounterOverflow));
    assert_eq!(counter, u128::MAX);
}

#[test]
fn hidden_ctr_apply_errors_instead_of_reusing_keystream() {
    let key = [0x24u8; BLOCK_LEN];
    // Blocks would need counters MAX-1, MAX, 0: the third counter would wrap.
    let result = ctr_apply(&key, u128::MAX - 1, &[0u8; 3 * BLOCK_LEN]);
    assert_eq!(result, Err(CtrError::CounterOverflow));
}

#[test]
fn hidden_ctr_apply_roundtrip_and_counter_sensitivity() {
    let key = [0x11u8; BLOCK_LEN];
    let plaintext: Vec<u8> = (0..70u8).collect();
    let ciphertext = ctr_apply(&key, 0, &plaintext).unwrap();
    assert_eq!(ciphertext.len(), plaintext.len());
    assert_eq!(ctr_apply(&key, 0, &ciphertext).unwrap(), plaintext);
    let shifted = ctr_apply(&key, 1, &plaintext).unwrap();
    assert_ne!(ciphertext, shifted);
}
