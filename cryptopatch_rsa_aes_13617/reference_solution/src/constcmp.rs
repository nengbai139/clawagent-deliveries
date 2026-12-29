//! Constant-time helpers — hardened reference solution.

use std::sync::atomic::{AtomicUsize, Ordering};

/// Number of comparison units (bytes inspected) executed by the most recent
/// call to [`ct_eq`].
pub static LAST_COMPARE_UNITS: AtomicUsize = AtomicUsize::new(0);

/// Returns `true` iff `a` and `b` have the same length and identical bytes.
///
/// Length is public metadata; contents are compared in constant time by
/// XOR-accumulating every byte before a single final zero check.
pub fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        LAST_COMPARE_UNITS.store(a.len(), Ordering::SeqCst);
        return false;
    }
    let mut difference = 0u8;
    for (&x, &y) in a.iter().zip(b.iter()) {
        difference |= x ^ y;
    }
    LAST_COMPARE_UNITS.store(a.len(), Ordering::SeqCst);
    let difference = std::hint::black_box(difference);
    difference == 0
}

/// Compares two 32-byte tags using [`ct_eq`].
pub fn ct_eq_32(a: &[u8; 32], b: &[u8; 32]) -> bool {
    ct_eq(a, b)
}
