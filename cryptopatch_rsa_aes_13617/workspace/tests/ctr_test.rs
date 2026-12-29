use cryptopatch_lib::aes_ctr::{ctr_apply, ctr_increment, CtrError, BLOCK_LEN};

#[test]
fn increment_advances_normally() {
    let mut counter = 41u128;
    ctr_increment(&mut counter).unwrap();
    assert_eq!(counter, 42);
}

#[test]
fn increment_at_max_returns_overflow_and_leaves_counter_unchanged() {
    let mut counter = u128::MAX;
    let result = ctr_increment(&mut counter);
    assert_eq!(result, Err(CtrError::CounterOverflow));
    assert_eq!(counter, u128::MAX, "counter must not wrap to zero");
}

#[test]
fn ctr_apply_refuses_to_wrap_the_counter() {
    let key = [7u8; BLOCK_LEN];
    // Three blocks starting at u128::MAX - 1 would wrap on the third increment.
    let plaintext = vec![0u8; 3 * BLOCK_LEN];
    let result = ctr_apply(&key, u128::MAX - 1, &plaintext);
    assert_eq!(result, Err(CtrError::CounterOverflow));
}

#[test]
fn ctr_apply_roundtrips_within_range() {
    let key = [3u8; BLOCK_LEN];
    let plaintext = b"the quick brown fox jumps over the lazy dog";
    let ciphertext = ctr_apply(&key, 9, plaintext).unwrap();
    assert_ne!(&ciphertext[..], &plaintext[..]);
    let recovered = ctr_apply(&key, 9, &ciphertext).unwrap();
    assert_eq!(&recovered[..], &plaintext[..]);
}

#[test]
fn distinct_counters_produce_distinct_keystream_blocks() {
    let key = [9u8; BLOCK_LEN];
    let a = ctr_apply(&key, 1, &[0u8; BLOCK_LEN]).unwrap();
    let b = ctr_apply(&key, 2, &[0u8; BLOCK_LEN]).unwrap();
    assert_ne!(a, b);
}
