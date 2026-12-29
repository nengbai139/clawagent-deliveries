//! `cryptopatch-lib` — a **fictional, educational** cryptography library used
//! only as a security-patching exercise. None of this code is fit for
//! production use.
//!
//! Three modules contain injected defects:
//!
//! * [`rsa_padding`] — PKCS#1 v1.5 decoding that leaks a padding oracle
//!   through distinct error variants and early returns.
//! * [`aes_ctr`] — CTR counter increment that silently wraps on overflow,
//!   allowing keystream reuse.
//! * [`constcmp`] — secret comparison that short-circuits on the first
//!   differing byte (timing side channel).

pub mod aes_ctr;
pub mod constcmp;
pub mod rsa_padding;
