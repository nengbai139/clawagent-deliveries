//! Constant-time helpers (educational, fictional library).

use std::sync::atomic::{AtomicUsize, Ordering};

/// Number of comparison units (bytes inspected) executed by the most recent
/// call to [`ct_eq`]. This instrumentation makes the short-circuit defect
/// observable in deterministic tests; a hardened implementation must always
/// inspect every byte of equal-length inputs.
pub static LAST_COMPARE_UNITS: AtomicUsize = AtomicUsize::new(0);

/// Returns `true` iff `a` and `b` have the same length and identical bytes.
///
/// Length is treated as public metadata (mismatched lengths always return
/// `false` without inspecting contents), but the contents comparison must
/// run in time independent of where (or whether) the inputs differ.
///
/// TODO: FIX — the loop returns on the first differing byte, leaking the
/// prefix-match position through timing. After the patch the function must
/// inspect every byte of equal-length inputs (constant-time accumulation,
/// no data-dependent early exit) and record `a.len()` units.
pub fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        LAST_COMPARE_UNITS.store(a.len(), Ordering::SeqCst);
        return false;
    }
    let mut units = 0usize;
    for i in 0..a.len() {
        units += 1;
        if a[i] != b[i] {
            LAST_COMPARE_UNITS.store(units, Ordering::SeqCst);
            return false;
        }
    }
    LAST_COMPARE_UNITS.store(units, Ordering::SeqCst);
    true
}

/// Compares two 32-byte tags using [`ct_eq`].
pub fn ct_eq_32(a: &[u8; 32], b: &[u8; 32]) -> bool {
    ct_eq(a, b)
}
