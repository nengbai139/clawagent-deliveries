#!/usr/bin/env python3
"""Verify that env/patched_app.py closes the nonce-reuse vulnerability.

Checks performed:
1. 200 encryptions under one key produce 200 distinct 12-byte nonces.
2. 200 rounds of tampering (one bit flipped in ciphertext/tag) are all
   rejected by decrypt (``cryptography.exceptions.InvalidTag``).
3. The counter is bounded: with ``max_encryptions=3`` the 4th encrypt raises
   ``ValueError`` instead of reusing a nonce.
4. ``poc.py --module patched_app`` exits with code 1 (no reuse detected).

Exit code 0 means the patch is verified.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from cryptography.exceptions import InvalidTag

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from poc import load_module  # noqa: E402

TAMPER_ROUNDS = 200
MESSAGES = 200
TEST_KEY = bytes(range(32))


def verify(module) -> dict:
    cipher = module.AesGcmCipher(TEST_KEY)
    plaintext = b"verify-patch-message"
    envelopes = [cipher.encrypt(plaintext) for _ in range(MESSAGES)]
    nonces = [env[:12] for env in envelopes]
    distinct_nonces = len(set(nonces))

    tamper_rejected = 0
    for i in range(TAMPER_ROUNDS):
        envelope = bytearray(cipher.encrypt(plaintext))
        tamper_at = 12 + (i % (len(envelope) - 12))  # ciphertext or tag byte
        envelope[tamper_at] ^= 0x01
        try:
            cipher.decrypt(bytes(envelope))
        except InvalidTag:
            tamper_rejected += 1
        except Exception:
            pass

    exhaustion_raised = False
    try:
        small = module.AesGcmCipher(TEST_KEY, max_encryptions=3)
        for _ in range(3):
            small.encrypt(b"x")
        try:
            small.encrypt(b"x")
        except ValueError:
            exhaustion_raised = True
    except Exception:
        exhaustion_raised = False

    poc = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "poc.py"), "--module", "patched_app", "--json"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )

    ok = (
        distinct_nonces == MESSAGES
        and tamper_rejected == TAMPER_ROUNDS
        and exhaustion_raised
        and poc.returncode == 1
    )
    return {
        "messages": MESSAGES,
        "distinct_nonces": distinct_nonces,
        "tamper_rounds": TAMPER_ROUNDS,
        "tamper_rejected": tamper_rejected,
        "exhaustion_raised": exhaustion_raised,
        "poc_exit_code": poc.returncode,
        "patch_verified": ok,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", default="patched_app", help="module name under env/")
    parser.add_argument("--env-dir", default=str(ROOT / "env"))
    args = parser.parse_args(argv)

    module = load_module(Path(args.env_dir), args.module)
    result = verify(module)
    print(f"module={args.module}")
    print(f"messages={result['messages']}")
    print(f"distinct_nonces={result['distinct_nonces']}")
    print(f"tamper_rounds={result['tamper_rounds']}")
    print(f"tamper_rejected={result['tamper_rejected']}")
    print(f"exhaustion_raised={'yes' if result['exhaustion_raised'] else 'no'}")
    print(f"poc_exit_code={result['poc_exit_code']}")
    print(f"patch_verified={'yes' if result['patch_verified'] else 'no'}")
    return 0 if result["patch_verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
