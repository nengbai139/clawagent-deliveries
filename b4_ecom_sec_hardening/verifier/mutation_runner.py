#!/usr/bin/env python3
"""Deterministic Java source mutation runner for the B4 task environment.

For each mutant it copies the workspace, overlays the reference solution and
pristine grading tests, mutates one source line, runs the targeted JUnit test
class, and records whether the mutant was killed (test exit code != 0).
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

B4_DIR = Path(__file__).resolve().parents[1]
REPORT_PATH = B4_DIR / "verifier" / "mutation_report.md"
THRESHOLD = 90.0


@dataclass(frozen=True)
class Mutant:
    mutant_id: str
    rel_file: str
    description: str
    old: str
    new: str
    test_class: str


MUTANTS = [
    Mutant(
        "M01",
        "src/main/java/com/example/ecomsec/service/OrderQuerySvc.java",
        "disable ownership check (always allow)",
        "        if (!owner.equals(currentUserId)) {\n"
        "            throw new ForbiddenException();\n"
        "        }",
        "        if (false) {\n"
        "            throw new ForbiddenException();\n"
        "        }",
        "OrderQuerySecurityTest",
    ),
    Mutant(
        "M02",
        "src/main/java/com/example/ecomsec/service/OrderQuerySvc.java",
        "invert ownership check (deny owner)",
        "        if (!owner.equals(currentUserId)) {",
        "        if (owner.equals(currentUserId)) {",
        "OrderQuerySecurityTest",
    ),
    Mutant(
        "M03",
        "src/main/java/com/example/ecomsec/service/OrderQuerySvc.java",
        "store raw phone instead of encrypted value",
        "        String masked = piiMaskUtil.maskPhone(rawPhone);",
        "        String masked = rawPhone;",
        "PiiProtectionTest",
    ),
    Mutant(
        "M04",
        "src/main/java/com/example/ecomsec/service/OrderQuerySvc.java",
        "log raw phone instead of masked value",
        '        log.info("saved buyer phone for order {}: {}", orderId, piiMaskUtil.maskForLog(rawPhone));',
        '        log.info("saved buyer phone for order {}: {}", orderId, rawPhone);',
        "PiiProtectionTest",
    ),
    Mutant(
        "M05",
        "src/main/java/com/example/ecomsec/service/PayCallbackSvc.java",
        "skip HMAC signature verification",
        "        if (signature == null || signature.isBlank()\n"
        "                || !MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8),\n"
        "                signature.toLowerCase().getBytes(StandardCharsets.UTF_8))) {\n"
        "            throw new CallbackVerificationException();\n"
        "        }",
        "        if (false) {\n"
        "            throw new CallbackVerificationException();\n"
        "        }",
        "PayCallbackSecurityTest",
    ),
    Mutant(
        "M06",
        "src/main/java/com/example/ecomsec/service/PayCallbackSvc.java",
        "omit amount from signed canonical string",
        '            String canonical = orderId + "|" + status + "|" + amountCents;',
        '            String canonical = orderId + "|" + status;',
        "PayCallbackSecurityTest",
    ),
    Mutant(
        "M07",
        "src/main/java/com/example/ecomsec/service/PayCallbackSvc.java",
        "invert constant-time comparison",
        "                || !MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8),",
        "                || MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8),",
        "PayCallbackSecurityTest",
    ),
    Mutant(
        "M08",
        "src/main/java/com/example/ecomsec/service/PayCallbackSvc.java",
        "accept zero amount boundary",
        "                || amountCents == null || amountCents <= 0) {",
        "                || amountCents == null || amountCents < 0) {",
        "PayCallbackSecurityTest",
    ),
    Mutant(
        "M09",
        "src/main/java/com/example/ecomsec/service/PayCallbackSvc.java",
        "persist wrong status value",
        "                status, signature, orderId);",
        '                "failed", signature, orderId);',
        "PayCallbackSecurityTest",
    ),
    Mutant(
        "M10",
        "src/main/java/com/example/ecomsec/util/PiiMaskUtil.java",
        "return plaintext phone from maskPhone",
        "            return PREFIX + Base64.getEncoder().encodeToString(combined);",
        "            return phone;",
        "PiiProtectionTest",
    ),
    Mutant(
        "M11",
        "src/main/java/com/example/ecomsec/util/PiiMaskUtil.java",
        "wrong cipher prefix",
        '    private static final String PREFIX = "ENC[AES-GCM]";',
        '    private static final String PREFIX = "ENC[AES-CBC]";',
        "PiiProtectionTest",
    ),
    Mutant(
        "M12",
        "src/main/java/com/example/ecomsec/util/PiiMaskUtil.java",
        "reuse fixed all-zero nonce",
        "            random.nextBytes(nonce);",
        "            Arrays.fill(nonce, (byte) 0);",
        "PiiProtectionTest",
    ),
    Mutant(
        "M13",
        "src/main/java/com/example/ecomsec/util/PiiMaskUtil.java",
        "short nonce (8 bytes)",
        "            byte[] nonce = new byte[NONCE_LENGTH];",
        "            byte[] nonce = new byte[8];",
        "PiiProtectionTest",
    ),
    Mutant(
        "M14",
        "src/main/java/com/example/ecomsec/util/PiiMaskUtil.java",
        "decrypt returns input unchanged",
        "            return new String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8);",
        "            return masked;",
        "PiiProtectionTest",
    ),
    Mutant(
        "M15",
        "src/main/java/com/example/ecomsec/util/PiiMaskUtil.java",
        "maskForLog returns plaintext",
        "        return maskPhone(phone);",
        "        return phone;",
        "PiiProtectionTest",
    ),
    Mutant(
        "M16",
        "src/main/java/com/example/ecomsec/service/InventoryTx.java",
        "remove SELECT ... FOR UPDATE row lock",
        '                "SELECT stock_quantity, version FROM inventory WHERE order_id = ? FOR UPDATE",',
        '                "SELECT stock_quantity, version FROM inventory WHERE order_id = ?",',
        "InventoryConcurrencyTest",
    ),
    Mutant(
        "M17",
        "src/main/java/com/example/ecomsec/service/InventoryTx.java",
        "off-by-one stock boundary (stock <= quantity)",
        "        if (stock < quantity) {",
        "        if (stock <= quantity) {",
        "InventoryConcurrencyTest",
    ),
    Mutant(
        "M18",
        "src/main/java/com/example/ecomsec/service/InventoryTx.java",
        "allow zero quantity",
        "        if (quantity <= 0) {",
        "        if (quantity < 0) {",
        "InventoryConcurrencyTest",
    ),
    Mutant(
        "M19",
        "src/main/java/com/example/ecomsec/service/InventoryTx.java",
        "do not increment version",
        "        int newVersion = version + 1;",
        "        int newVersion = version;",
        "InventoryConcurrencyTest",
    ),
    Mutant(
        "M20",
        "src/main/java/com/example/ecomsec/service/InventoryTx.java",
        "do not subtract quantity from stock",
        "                stock - quantity, newVersion, orderId, version);",
        "                stock, newVersion, orderId, version);",
        "InventoryConcurrencyTest",
    ),
]


def find_mvn() -> str:
    env_mvn = os.environ.get("MVN")
    if env_mvn:
        return env_mvn
    found = shutil.which("mvn")
    if found:
        return found
    wrapper = B4_DIR / "workspace" / "mvnw"
    if wrapper.exists():
        return str(wrapper)
    raise RuntimeError("mvn not found: install Maven 3.9+ or set MVN")


def copy_tree(src: Path, dest: Path) -> None:
    def ignore(_dir: str, names: list[str]) -> set[str]:
        return {n for n in names if n in {"target", ".git"}}

    shutil.copytree(src, dest, ignore=ignore, dirs_exist_ok=True)


def reference_fingerprint() -> str:
    hasher = hashlib.sha256()
    ref_root = B4_DIR / "reference_solution"
    files = sorted(
        [p for p in (ref_root / "src").rglob("*.java")]
        + [p for p in (ref_root / "db").rglob("*.sql")]
    )
    for path in files:
        rel = path.relative_to(ref_root).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def prepare_workdir(workdir: Path) -> None:
    copy_tree(B4_DIR / "workspace", workdir)
    shutil.copytree(B4_DIR / "reference_solution" / "src", workdir / "src", dirs_exist_ok=True)
    shutil.copytree(B4_DIR / "reference_solution" / "db", workdir / "db", dirs_exist_ok=True)
    tests_dir = workdir / "src" / "test" / "java"
    shutil.rmtree(tests_dir)
    tests_dir.mkdir(parents=True)
    shutil.copytree(B4_DIR / "verifier" / "tests", tests_dir, dirs_exist_ok=True)


def main() -> int:
    mvn = find_mvn()
    workdir = Path(tempfile.mkdtemp(prefix="b4-mutation-"))
    results: list[tuple[Mutant, str]] = []
    try:
        prepare_workdir(workdir)
        for mutant in MUTANTS:
            target = workdir / mutant.rel_file
            original = target.read_text(encoding="utf-8")
            count = original.count(mutant.old)
            if count != 1:
                raise RuntimeError(
                    f"{mutant.mutant_id}: expected exactly one match in {mutant.rel_file}, got {count}"
                )
            target.write_text(original.replace(mutant.old, mutant.new, 1), encoding="utf-8")
            try:
                proc = subprocess.run(
                    [
                        mvn,
                        "-q",
                        f"-Dtest={mutant.test_class}",
                        "test",
                    ],
                    cwd=workdir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    timeout=300,
                )
                output = proc.stdout or ""
                if "COMPILATION ERROR" in output:
                    status = "COMPILE_ERROR"
                elif proc.returncode != 0:
                    status = "KILLED"
                else:
                    status = "SURVIVED"
            finally:
                target.write_text(original, encoding="utf-8")
            results.append((mutant, status))
            print(f"{mutant.mutant_id} {status} {mutant.test_class} :: {mutant.description}")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    total = len(results)
    killed = sum(1 for _, status in results if status == "KILLED")
    survived = sum(1 for _, status in results if status == "SURVIVED")
    compile_errors = sum(1 for _, status in results if status == "COMPILE_ERROR")
    kill_rate = (killed / total * 100.0) if total else 0.0
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fingerprint = reference_fingerprint()

    lines = [
        "# Mutation Test Report",
        "",
        f"- Generated (UTC): {generated}",
        "- Tool: `verifier/mutation_runner.py` (Java source mutation runner)",
        f"- Reference fingerprint (sha256): `{fingerprint}`",
        f"- REFERENCE_FINGERPRINT={fingerprint}",
        f"- Total mutants: {total}",
        f"- Killed: {killed}",
        f"- Survived: {survived}",
        f"- Compile errors: {compile_errors}",
        f"- Kill rate: {kill_rate:.1f}% (threshold >= {THRESHOLD:.0f}%)",
        "",
        "| ID | File | Mutation | Killing test class | Result |",
        "| --- | --- | --- | --- | --- |",
    ]
    for mutant, status in results:
        lines.append(
            f"| {mutant.mutant_id} | `{mutant.rel_file}` | {mutant.description} "
            f"| `{mutant.test_class}` | {status} |"
        )
    lines += [
        "",
        f"MUTATION_KILL_RATE={kill_rate:.1f}%",
        f"MUTATION_KILL_RATE>={THRESHOLD:.0f}%"
        if kill_rate >= THRESHOLD
        else f"MUTATION_KILL_RATE_BELOW_{THRESHOLD:.0f}%",
        "",
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"MUTATION_TOTAL={total}")
    print(f"MUTATION_KILLED={killed}")
    print(f"MUTATION_SURVIVED={survived}")
    print(f"MUTATION_COMPILE_ERRORS={compile_errors}")
    print(f"MUTATION_KILL_RATE={kill_rate:.1f}%")
    if compile_errors:
        return 2
    if kill_rate < THRESHOLD:
        print(f"MUTATION_KILL_RATE_BELOW_{THRESHOLD:.0f}%")
        return 1
    print(f"MUTATION_KILL_RATE>={THRESHOLD:.0f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
