use cryptopatch_lib::constcmp::{ct_eq, ct_eq_32, LAST_COMPARE_UNITS};
use std::sync::atomic::Ordering;

fn units() -> usize {
    LAST_COMPARE_UNITS.load(Ordering::SeqCst)
}

#[test]
fn equal_slices_compare_equal() {
    assert!(ct_eq(b"same-secret", b"same-secret"));
    assert_eq!(units(), 11);
}

#[test]
fn differing_slices_compare_unequal() {
    assert!(!ct_eq(b"same-secret", b"same-secreT"));
    assert_eq!(units(), 11);
}

#[test]
fn different_lengths_are_unequal() {
    assert!(!ct_eq(b"short", b"longer"));
}

#[test]
fn first_byte_mismatch_still_inspects_every_byte() {
    let a = [0x5Au8; 64];
    let mut b = a;
    b[0] ^= 0x01;
    assert!(!ct_eq(&a, &b));
    assert_eq!(
        units(),
        64,
        "comparison short-circuited after {} byte(s)",
        units()
    );
}

#[test]
fn last_byte_mismatch_inspects_every_byte() {
    let a = [0x5Au8; 64];
    let mut b = a;
    b[63] ^= 0x80;
    assert!(!ct_eq(&a, &b));
    assert_eq!(units(), 64);
}

#[test]
fn ct_eq_32_matches_slice_behaviour() {
    let a = [1u8; 32];
    let mut b = a;
    b[0] = 2;
    assert!(ct_eq_32(&a, &a));
    assert!(!ct_eq_32(&a, &b));
    assert_eq!(units(), 32);
}
