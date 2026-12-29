use cryptopatch_lib::constcmp::{ct_eq, ct_eq_32, LAST_COMPARE_UNITS};
use std::sync::atomic::Ordering;

fn units() -> usize {
    LAST_COMPARE_UNITS.load(Ordering::SeqCst)
}

#[test]
fn hidden_mismatch_position_does_not_change_units() {
    for len in [1usize, 7, 16, 32, 64, 100] {
        let a = vec![0x33u8; len];
        for pos in [0usize, len / 2, len - 1] {
            let mut b = a.clone();
            b[pos] ^= 0x01;
            assert!(!ct_eq(&a, &b));
            assert_eq!(units(), len, "len={len} pos={pos}");
        }
        assert!(ct_eq(&a, &a));
        assert_eq!(units(), len);
    }
}

#[test]
fn hidden_equal_and_length_mismatch() {
    assert!(ct_eq(b"", b""));
    assert!(ct_eq(b"tag", b"tag"));
    assert!(!ct_eq(b"tag", b"tags"));
    assert_eq!(units(), 3);
}

#[test]
fn hidden_ct_eq_32_full_scan() {
    let a = [0x77u8; 32];
    for pos in [0usize, 15, 31] {
        let mut b = a;
        b[pos] ^= 0x80;
        assert!(!ct_eq_32(&a, &b));
        assert_eq!(units(), 32);
    }
    assert!(ct_eq_32(&a, &a));
    assert_eq!(units(), 32);
}
