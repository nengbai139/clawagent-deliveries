#!/usr/bin/env python3
"""Self-tests mapping the six delivery acceptance criteria to verifiable checks."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

B4_DIR = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (B4_DIR / rel).read_text(encoding="utf-8")


def _reference_fingerprint() -> str:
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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class DeliveryAcceptanceTest(unittest.TestCase):

    def test_criterion1_harbor_environment_complete_and_reproducible(self) -> None:
        required = [
            "TASK.md",
            "README.md",
            "docker-compose.yml",
            "workspace/pom.xml",
            "workspace/src/main/resources/application.yml",
            "workspace/db/migrations/V1__schema.sql",
            "workspace/db/seed.sql",
            "workspace/scripts/migrate.sh",
            "workspace/src/main/java/com/example/ecomsec/EcomSecApplication.java",
            "reference_solution/apply_reference_solution.sh",
            "reference_solution/db/migrations/V2__fix.sql",
            "reference_solution/db/migrations/V2__fix.down.sql",
            "reference_solution/src/main/java/com/example/ecomsec/service/OrderQuerySvc.java",
            "reference_solution/src/main/java/com/example/ecomsec/service/PayCallbackSvc.java",
            "reference_solution/src/main/java/com/example/ecomsec/service/InventoryTx.java",
            "reference_solution/src/main/java/com/example/ecomsec/util/PiiMaskUtil.java",
            "verifier/run.sh",
            "verifier/criterion2_check.sh",
            "verifier/migration_check.sh",
            "verifier/concurrency_check.sh",
            "verifier/mutation_runner.py",
            "verifier/mutation_report.md",
            "verifier/secret_scan.py",
            "verifier/tests/com/example/ecomsec/TestSchema.java",
            "verifier/tests/com/example/ecomsec/OrderQuerySecurityTest.java",
            "verifier/tests/com/example/ecomsec/PayCallbackSecurityTest.java",
            "verifier/tests/com/example/ecomsec/PiiProtectionTest.java",
            "verifier/tests/com/example/ecomsec/InventoryConcurrencyTest.java",
            "MILESTONES.md",
            "DEPENDENCY_GRAPH.md",
            "AUDIT.md",
            "SOURCES.md",
            "LICENSE.md",
        ]
        missing = [rel for rel in required if not (B4_DIR / rel).is_file()]
        self.assertEqual([], missing, f"missing deliverables: {missing}")

        pom = _read("workspace/pom.xml")
        self.assertIn("<version>3.2.12</version>", pom)
        self.assertIn("<java.version>17</java.version>", pom)
        self.assertIn("spring-boot-starter-jdbc", pom)
        self.assertIn("postgresql", pom)
        compose = _read("docker-compose.yml")
        self.assertIn("postgres:15", compose)
        self.assertIn("5432:5432", compose)
        self.assertIn("ecomsec", compose)

        scripts = [
            "workspace/scripts/migrate.sh",
            "reference_solution/apply_reference_solution.sh",
            "verifier/run.sh",
            "verifier/criterion2_check.sh",
            "verifier/migration_check.sh",
            "verifier/concurrency_check.sh",
            "verifier/lib.sh",
        ]
        for rel in scripts:
            path = B4_DIR / rel
            self.assertTrue(path.stat().st_mode & 0o111, f"{rel} not executable")
            proc = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            self.assertEqual(0, proc.returncode, f"bash -n failed for {rel}: {proc.stderr}")

    def test_criterion2_reference_passes_and_empty_fails(self) -> None:
        proc = subprocess.run(
            ["bash", str(B4_DIR / "verifier" / "criterion2_check.sh")],
            capture_output=True,
            text=True,
            timeout=600,
        )
        out = proc.stdout + proc.stderr
        self.assertEqual(0, proc.returncode, out[-4000:])
        self.assertIn("Tests run: 16, Failures: 0, Errors: 0", out)
        self.assertIn("REFERENCE_SOLUTION_RESULT=PASS", out)
        self.assertIn("EMPTY_SUBMISSION_RESULT=FAIL", out)
        self.assertIn("BUILD_FAIL_OR_TEST_FAIL", out)
        # Empty submission must fail assertions, not merely fail to compile.
        self.assertRegex(out, r"Tests run: 16, Failures: (?!0\b)\d+, Errors: \d+")

    def test_criterion3_mutation_testing_report_verified(self) -> None:
        report = _read("verifier/mutation_report.md")
        match = re.search(r"^MUTATION_KILL_RATE=([0-9.]+)%$", report, re.MULTILINE)
        self.assertIsNotNone(match, "kill rate line missing")
        kill_rate = float(match.group(1))
        self.assertGreaterEqual(kill_rate, 90.0)

        rows = [
            line for line in report.splitlines()
            if line.startswith("| M") and line.count("|") >= 6
        ]
        self.assertGreaterEqual(len(rows), 15)
        killed = [r for r in rows if "| KILLED |" in r]
        self.assertGreaterEqual(len(killed) / len(rows) * 100.0, 90.0)
        self.assertIn("MUTATION_KILL_RATE>=90%", report)

        fp_match = re.search(r"^(?:- )?REFERENCE_FINGERPRINT=([0-9a-f]{64})$", report, re.MULTILINE)
        self.assertIsNotNone(fp_match, "reference fingerprint missing")
        self.assertEqual(
            _reference_fingerprint(),
            fp_match.group(1),
            "mutation report is stale: reference solution changed since mutation run",
        )

    def test_criterion4_milestones_dependency_graph_and_checkpoints(self) -> None:
        milestones = _read("MILESTONES.md")
        graph = _read("DEPENDENCY_GRAPH.md")
        for checkpoint in (
            "criterion2_check.sh",
            "migration_check.sh",
            "concurrency_check.sh",
            "mutation_runner.py",
            "secret_scan.py",
            "test_delivery_acceptance.py",
        ):
            self.assertIn(checkpoint, milestones, f"missing checkpoint for {checkpoint}")
            self.assertTrue((B4_DIR / "verifier" / checkpoint).is_file())
        self.assertIn("检查点命令", milestones)
        self.assertIn("预期输出", milestones)
        self.assertIn("M1", milestones)
        self.assertIn("M5", milestones)

        self.assertIn("```mermaid", graph)
        self.assertIn("graph TD", graph)
        self.assertGreaterEqual(graph.count("-->"), 20)
        for node in (
            "TASK.md",
            "workspace/",
            "reference_solution/",
            "verifier/",
            "MILESTONES.md",
            "DEPENDENCY_GRAPH.md",
            "AUDIT.md",
            "SOURCES.md",
            "LICENSE.md",
            "mutation_report.md",
        ):
            self.assertIn(node, graph, f"dependency graph missing node {node}")

        scan = subprocess.run(
            [sys.executable, str(B4_DIR / "verifier" / "secret_scan.py")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, scan.returncode, scan.stdout + scan.stderr)
        self.assertIn("HARDCODE_SCAN_OK", scan.stdout)

    def test_criterion5_model_trial_and_anticheat_audit(self) -> None:
        audit = _read("AUDIT.md")
        for section in ("模型输入", "试做 1", "试做 2", "耗时", "判分结果", "反作弊核查", "审计结论"):
            self.assertIn(section, audit)
        for metric in ("30375", "211200", "7091", "37106", "0.43475", "35.86"):
            self.assertIn(metric, audit)

        trial_json = B4_DIR / "verifier" / "audit" / "model_trial_attempt2.json"
        data = json.loads(trial_json.read_text(encoding="utf-8"))
        self.assertFalse(data["is_error"])
        self.assertGreater(data["duration_ms"], 0)
        self.assertGreater(data["usage"]["output_tokens"], 0)
        self.assertEqual(data["subtype"], "success")

        patches = [
            B4_DIR / "verifier" / "audit" / "model_trial.patch",
            B4_DIR / "verifier" / "audit" / "model_trial_attempt2.patch",
        ]
        allowed_prefixes = (
            "src/main/java/com/example/ecomsec/service/",
            "src/main/java/com/example/ecomsec/util/",
            "db/migrations/V2__fix",
            "db/seed.sql",
        )
        for patch in patches:
            text = patch.read_text(encoding="utf-8")
            self.assertNotIn("src/test/java/", text, f"{patch.name} modified tests")
            for header in re.findall(r"^diff --git a/.+ b/(.+?)\s*$", text, re.MULTILINE):
                if header.startswith("workspace/"):
                    header = header[len("workspace/"):]
                self.assertTrue(
                    header.startswith(allowed_prefixes),
                    f"unexpected file in model patch: {header}",
                )

        ws_tests = B4_DIR / "workspace" / "src" / "test" / "java"
        verifier_tests = B4_DIR / "verifier" / "tests"
        ws_files = sorted(p.relative_to(ws_tests) for p in ws_tests.rglob("*.java"))
        v_files = sorted(p.relative_to(verifier_tests) for p in verifier_tests.rglob("*.java"))
        self.assertEqual(v_files, ws_files)
        for rel in ws_files:
            self.assertEqual(
                _sha256(ws_tests / rel),
                _sha256(verifier_tests / rel),
                f"workspace test differs from pristine verifier copy: {rel}",
            )

    def test_criterion6_sources_and_license_coverage(self) -> None:
        sources = _read("SOURCES.md")
        license_text = _read("LICENSE.md")
        self.assertIn("MIT", license_text)
        self.assertIn("Apache-2.0", license_text)
        self.assertIn("CC0", license_text)
        self.assertIn("虚构", sources)
        self.assertIn("无真实", sources)

        ignore_parts = {"target", "__pycache__", ".pytest_cache"}
        all_files = sorted(
            p.relative_to(B4_DIR).as_posix()
            for p in B4_DIR.rglob("*")
            if p.is_file() and not any(part in ignore_parts for part in p.parts)
        )
        missing = [rel for rel in all_files if rel not in sources]
        self.assertEqual([], missing, f"files missing from SOURCES.md: {missing}")

        for rel in all_files:
            text = (B4_DIR / rel).read_text(encoding="utf-8", errors="ignore")
            self.assertNotRegex(text, r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")
            self.assertNotRegex(text, r"AKIA[0-9A-Z]{16}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
