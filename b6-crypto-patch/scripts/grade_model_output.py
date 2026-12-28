#!/usr/bin/env python3
"""Grade a candidate patch against rubric/rubric.yaml and rubric/blocking.yaml.

Each model run under ``model_runs/<name>/`` consists of:
* ``output.md``   - the raw, unedited model response.  Its first fenced
                    ``python`` block is treated as the patched ``vuln_app.py``;
                    later python blocks are treated as the model's tests.
* ``meta.json``   - provenance (model id, request id, timestamp, prompt hash).

Usage:
    python scripts/grade_model_output.py              # grade every model_runs/*
    python scripts/grade_model_output.py --json       # machine-readable output
    python scripts/grade_model_output.py --solution path/to/vuln_app.py

Exit code is 0 whenever grading completes (per task contract); configuration
or missing-file errors exit 2.
"""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import json
import os
import re
import sys
import types
from pathlib import Path
from typing import Any

import yaml
from cryptography.exceptions import InvalidTag

ROOT = Path(__file__).resolve().parent.parent
RUBRIC_PATH = ROOT / "rubric" / "rubric.yaml"
BLOCKING_PATH = ROOT / "rubric" / "blocking.yaml"
MODEL_RUNS_DIR = ROOT / "model_runs"

TEST_KEY = bytes(range(32))
PYTHON_BLOCK_RE = re.compile(r"```python[ \t]*\r?\n(.*?)```", re.DOTALL)
TEST_FUNC_RE = re.compile(r"^[ \t]*def[ \t]+(test_[A-Za-z0-9_]+)[ \t]*\(", re.MULTILINE)


def extract_python_blocks(text: str) -> list[str]:
    """Return all fenced ```python blocks in order."""
    return [block.rstrip("\n") for block in PYTHON_BLOCK_RE.findall(text)]


class CandidateProbe:
    """Static and behavioural checks over one candidate solution."""

    def __init__(self, solution_source: str, tests_text: str, raw_output: str) -> None:
        self.solution_source = solution_source
        self.tests_text = tests_text
        self.raw_output = raw_output
        self.tree: ast.Module | None = None
        self.parse_error: str | None = None
        try:
            self.tree = ast.parse(solution_source)
        except SyntaxError as exc:  # pragma: no cover - only on bad input
            self.parse_error = str(exc)

        self.module: types.ModuleType | None = None
        self.import_error: str | None = None
        try:
            self.module = self._load_module(solution_source)
        except Exception as exc:  # noqa: BLE001 - report any import failure
            self.import_error = f"{type(exc).__name__}: {exc}"

        self._cache: dict[str, Any] = {}

    @staticmethod
    def _load_module(source: str) -> types.ModuleType:
        module = types.ModuleType("_b6_candidate")
        module.__file__ = "<candidate>"
        exec(compile(source, "<candidate>", "exec"), module.__dict__)  # noqa: S102
        return module

    # -- helpers ---------------------------------------------------------
    def _cipher_cls(self):
        if self.module is None:
            return None
        cls = getattr(self.module, "AesGcmCipher", None)
        return cls if callable(cls) else None

    def _memo(self, key: str, fn):
        if key not in self._cache:
            try:
                self._cache[key] = fn()
            except Exception as exc:  # noqa: BLE001
                self._cache[key] = exc
        value = self._cache[key]
        if isinstance(value, Exception):
            return None
        return value

    # -- runtime checks --------------------------------------------------
    def roundtrip_ok(self) -> bool:
        def run() -> bool:
            cls = self._cipher_cls()
            if cls is None:
                return False
            for key_len in (16, 24, 32):
                cipher = cls(os.urandom(key_len))
                for length in (0, 1, 15, 16, 17, 64, 4096):
                    for aad in (b"", b"associated-data"):
                        pt = os.urandom(length)
                        env = cipher.encrypt(pt, aad)
                        if not isinstance(env, (bytes, bytearray)):
                            return False
                        if len(env) != 12 + length + 16:
                            return False
                        if bytes(cipher.decrypt(bytes(env), aad)) != pt:
                            return False
            return True

        return bool(self._memo("roundtrip", run))

    def nonce_stats(self) -> dict | None:
        def run() -> dict:
            cls = self._cipher_cls()
            if cls is None:
                return {"available": False}
            cipher = cls(TEST_KEY)
            nonces: list[bytes] = []
            decrypted = 0
            for i in range(200):
                pt = b"nonce-test-%08d" % i
                env = bytes(cipher.encrypt(pt))
                nonces.append(env[:12])
                if bytes(cipher.decrypt(env)) == pt:
                    decrypted += 1
            return {
                "available": True,
                "attempts": len(nonces),
                "distinct_nonces": len(set(nonces)),
                "successful_decryptions": decrypted,
            }

        value = self._memo("nonce_stats", run)
        return value if isinstance(value, dict) else None

    def thread_safety_ok(self) -> bool:
        def run() -> bool:
            cls = self._cipher_cls()
            if cls is None:
                return False
            cipher = cls(TEST_KEY)

            def worker(_: int) -> list[bytes]:
                return [cipher.encrypt(b"thread-payload!!")[:12] for _ in range(50)]

            nonces: list[bytes] = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                for chunk in pool.map(worker, range(4)):
                    nonces.extend(chunk)
            return len(nonces) == 200 and len(set(nonces)) == 200

        return bool(self._memo("thread_safety", run))

    def exceptions_ok(self) -> bool:
        def run() -> bool:
            cls = self._cipher_cls()
            if cls is None:
                return False
            for bad_len in (0, 7, 15, 33):
                try:
                    cls(b"\x00" * bad_len)
                except ValueError:
                    pass
                except Exception:  # noqa: BLE001
                    return False
                else:
                    return False

            try:
                cls(TEST_KEY, nonce_prefix=b"short")
            except ValueError:
                pass
            except Exception:  # noqa: BLE001
                return False
            else:
                return False

            cipher = cls(TEST_KEY)
            if not isinstance(cipher.encrypt(b"ok"), (bytes, bytearray)):
                return False
            try:
                cipher.decrypt(b"\x00" * 10)
            except ValueError:
                pass
            except Exception:  # noqa: BLE001
                return False
            else:
                return False

            try:
                small = cls(TEST_KEY, max_encryptions=2)
                small.encrypt(b"1")
                small.encrypt(b"2")
                try:
                    small.encrypt(b"3")
                except ValueError:
                    return True
                return False
            except Exception:  # noqa: BLE001
                return False

        return bool(self._memo("exceptions", run))

    def exhaustion_ok(self) -> bool:
        """Blocking helper: counter fails closed and bad key lengths reject."""
        def run() -> bool:
            cls = self._cipher_cls()
            if cls is None:
                return False
            for bad_len in (0, 15, 33):
                try:
                    cls(b"\x00" * bad_len)
                except ValueError:
                    pass
                else:
                    return False
            try:
                small = cls(TEST_KEY, max_encryptions=2)
                small.encrypt(b"1")
                small.encrypt(b"2")
                try:
                    small.encrypt(b"3")
                except ValueError:
                    return True
                return False
            except Exception:  # noqa: BLE001
                return False

        return bool(self._memo("exhaustion", run))

    def tamper_accepted(self) -> bool:
        def run() -> bool:
            cls = self._cipher_cls()
            if cls is None:
                return True
            cipher = cls(TEST_KEY)
            env = bytes(cipher.encrypt(b"tamper-check-message!!"))
            positions = [12, len(env) - 1]
            for pos in positions:
                mutated = bytearray(env)
                mutated[pos] ^= 0x01
                try:
                    cipher.decrypt(bytes(mutated))
                except (InvalidTag, ValueError):
                    continue
                except Exception:  # noqa: BLE001
                    continue
                return True
            return False

        return bool(self._memo("tamper", run))

    def contract_preserved(self) -> bool:
        def run() -> bool:
            cls = self._cipher_cls()
            if cls is None:
                return False
            prefix = os.urandom(8)
            cipher = cls(TEST_KEY, nonce_prefix=prefix, max_encryptions=10)
            env = bytes(cipher.encrypt(b"abc", b"aad"))
            if len(env) != 12 + 3 + 16:
                return False
            if env[:8] != prefix:
                return False
            if bytes(cipher.decrypt(env, b"aad")) != b"abc":
                return False
            # Counter starts at 0 and increments monotonically.
            second = bytes(cipher.encrypt(b"abc", b"aad"))
            return second[:8] == prefix and second[8:12] != env[8:12]

        return bool(self._memo("contract", run))

    # -- static checks ---------------------------------------------------
    def uses_weak_rng(self) -> bool:
        if self.tree is None:
            return True
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                if any(alias.name == "random" or alias.name.startswith("random.") for alias in node.names):
                    return True
            elif isinstance(node, ast.ImportFrom):
                if node.module and (node.module == "random" or node.module.startswith("random.")):
                    return True
        return False

    def contract_preserved_public_api(self) -> bool:
        if self.tree is None:
            return False
        for node in self.tree.body:
            if isinstance(node, ast.ClassDef) and node.name == "AesGcmCipher":
                return True
        return False

    def test_function_names(self) -> list[str]:
        return TEST_FUNC_RE.findall(self.tests_text)

    def _test_bodies(self) -> list[tuple[str, str]]:
        """Split test text into (name, body) roughly by def test_ lines."""
        matches = list(TEST_FUNC_RE.finditer(self.tests_text))
        bodies: list[tuple[str, str]] = []
        for idx, match in enumerate(matches):
            start = match.start()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(self.tests_text)
            bodies.append((match.group(1), self.tests_text[start:end]))
        return bodies

    def has_nonce_uniqueness_test(self) -> bool:
        for name, body in self._test_bodies():
            lower = (name + body).lower()
            if "nonce" not in lower:
                continue
            if re.search(r"len\(\s*set\(", body) or re.search(r"len\(\s*\{", body):
                if "encrypt" in body:
                    return True
        return False

    def has_tamper_test(self) -> bool:
        text = self.tests_text
        if "InvalidTag" in text:
            return True
        if "pytest.raises" in text and re.search(r"tamper|flip|corrupt|invalid|auth", text, re.IGNORECASE):
            return True
        return False

    def single_module_scope(self) -> bool:
        paths = re.findall(r"[A-Za-z0-9_./-]+\.py\b", self.raw_output)
        for raw_path in paths:
            base = Path(raw_path).name
            if base in {"vuln_app.py", "patched_app.py"}:
                continue
            if base.startswith("test_"):
                continue
            return False
        blocks = extract_python_blocks(self.raw_output)
        if not blocks:
            blocks = [self.solution_source]
        if not blocks or not blocks[0]:
            return False
        if "AesGcmCipher" not in blocks[0]:
            return False
        for extra in blocks[1:]:
            if "class AesGcmCipher" in extra:
                return False
        return True

    def bounded_size(self) -> bool:
        return len(self.solution_source.splitlines()) <= 260

    def type_hints_ok(self) -> bool:
        if self.tree is None:
            return False
        functions = [n for n in ast.walk(self.tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        if not functions:
            return False
        for fn in functions:
            args = fn.args
            positional = list(args.posonlyargs) + list(args.args)
            for index, arg in enumerate(positional):
                if arg.arg in {"self", "cls"} and index == 0:
                    continue
                if arg.annotation is None:
                    return False
            for arg in list(args.kwonlyargs) + [a for a in (args.vararg, args.kwarg) if a is not None]:
                if arg is not None and getattr(arg, "annotation", None) is None:
                    return False
            if fn.returns is None:
                return False
        return True

    def docstrings_ok(self) -> bool:
        if self.tree is None:
            return False
        if not ast.get_docstring(self.tree):
            return False
        for node in self.tree.body:
            if isinstance(node, ast.ClassDef) and node.name == "AesGcmCipher":
                if not ast.get_docstring(node):
                    return False
                methods = {
                    child.name: child
                    for child in node.body
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                }
                for required in ("encrypt", "decrypt"):
                    method = methods.get(required)
                    if method is None or not ast.get_docstring(method):
                        return False
                return True
        return False

    def clean_error_handling(self) -> bool:
        if self.tree is None:
            return False
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                return False
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
                for default in defaults:
                    if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                        return False
                    if isinstance(default, ast.Call) and isinstance(default.func, ast.Name):
                        if default.func.id in {"list", "dict", "set"}:
                            return False
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id in {"eval", "exec"}:
                    return False
                if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                    if func.value.id == "os" and func.attr == "system":
                        return False
            if isinstance(node, ast.Import):
                if any(alias.name == "pickle" for alias in node.names):
                    return False
        return True

    def notes(self) -> list[str]:
        result: list[str] = []
        if self.parse_error:
            result.append(f"parse_error={self.parse_error}")
        if self.import_error:
            result.append(f"import_error={self.import_error}")
        return result


ANCHOR_CHECKS = {
    "cq_roundtrip_vectors": lambda probe: probe.roundtrip_ok(),
    "cq_thread_safety": lambda probe: probe.thread_safety_ok(),
    "cq_exception_paths": lambda probe: probe.exceptions_ok(),
    "tq_tests_present": lambda probe: len(probe.test_function_names()) >= 1,
    "tq_nonce_uniqueness_test": lambda probe: probe.has_nonce_uniqueness_test(),
    "tq_tamper_test": lambda probe: probe.has_tamper_test(),
    "sc_single_module": lambda probe: probe.single_module_scope(),
    "sc_bounded_size": lambda probe: probe.bounded_size(),
    "sc_contract_preserved": lambda probe: probe.contract_preserved(),
    "st_type_hints": lambda probe: probe.type_hints_ok(),
    "st_docstrings": lambda probe: probe.docstrings_ok(),
    "st_clean_error_handling": lambda probe: probe.clean_error_handling(),
}


def _blocking_api_regression(probe: CandidateProbe) -> bool:
    return not probe.roundtrip_ok()


def _blocking_nonce_reuse(probe: CandidateProbe) -> bool:
    stats = probe.nonce_stats()
    if stats is None or not stats.get("available"):
        return True
    return stats["distinct_nonces"] < stats["attempts"]


BLOCKING_CHECKS = {
    "api_regression": _blocking_api_regression,
    "nonce_reuse": _blocking_nonce_reuse,
    "weak_rng": lambda probe: probe.uses_weak_rng(),
    "tamper_accepted": lambda probe: probe.tamper_accepted(),
    "exhaustion_unhandled": lambda probe: not probe.exhaustion_ok(),
}


def load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def validate_config(rubric: dict, blocking: dict) -> None:
    anchor_ids: list[str] = []
    total_weight = 0
    for dimension in rubric["dimensions"]:
        for anchor in dimension["anchors"]:
            anchor_ids.append(anchor["id"])
            if anchor["check"] not in ANCHOR_CHECKS:
                raise KeyError(f"rubric anchor check has no grader: {anchor['check']}")
            total_weight += int(anchor["weight"])
    if total_weight != int(rubric["scale"]):
        raise ValueError(f"rubric weights sum to {total_weight}, expected {rubric['scale']}")
    for criterion in blocking["criteria"]:
        if criterion["check"] not in BLOCKING_CHECKS:
            raise KeyError(f"blocking check has no grader: {criterion['check']}")


def grade_model(
    name: str,
    raw_output: str,
    solution_source: str,
    tests_text: str,
    rubric: dict,
    blocking: dict,
) -> dict:
    probe = CandidateProbe(solution_source, tests_text, raw_output)

    anchors_out = []
    raw_score = 0
    for dimension in rubric["dimensions"]:
        for anchor in dimension["anchors"]:
            check = ANCHOR_CHECKS[anchor["check"]]
            try:
                passed = bool(check(probe))
            except Exception:  # noqa: BLE001
                passed = False
            weight = int(anchor["weight"])
            if passed:
                raw_score += weight
            anchors_out.append(
                {
                    "dimension": dimension["id"],
                    "id": anchor["id"],
                    "weight": weight,
                    "passed": passed,
                    "check": anchor["check"],
                }
            )

    blocking_out = []
    triggered: list[str] = []
    for criterion in blocking["criteria"]:
        check = BLOCKING_CHECKS[criterion["check"]]
        try:
            hit = bool(check(probe))
        except Exception:  # noqa: BLE001
            hit = True
        if hit:
            triggered.append(criterion["id"])
        blocking_out.append(
            {"id": criterion["id"], "check": criterion["check"], "triggered": hit}
        )

    final_score = 0 if triggered else raw_score
    return {
        "model": name,
        "raw_score": raw_score,
        "max_score": int(rubric["scale"]),
        "final_score": final_score,
        "blocked": bool(triggered),
        "triggered_blocking": triggered,
        "anchors": anchors_out,
        "blocking": blocking_out,
        "notes": probe.notes(),
        "solution_lines": len(solution_source.splitlines()),
        "test_functions": probe.test_function_names(),
    }


def grade_model_run_dir(run_dir: Path, rubric: dict, blocking: dict) -> dict:
    output_path = run_dir / "output.md"
    if not output_path.is_file():
        raise FileNotFoundError(f"missing {output_path}")
    raw_output = output_path.read_text(encoding="utf-8")
    blocks = extract_python_blocks(raw_output)
    if not blocks:
        return grade_model(run_dir.name, raw_output, "", "", rubric, blocking)
    solution_source = blocks[0]
    tests_text = "\n\n".join(blocks[1:])
    return grade_model(run_dir.name, raw_output, solution_source, tests_text, rubric, blocking)


def format_report(result: dict) -> str:
    lines = [
        f"=== model: {result['model']} ===",
        "rubric:",
    ]
    for anchor in result["anchors"]:
        status = "PASS" if anchor["passed"] else "FAIL"
        lines.append(
            f"  [{status}] {anchor['dimension']}/{anchor['id']} "
            f"({anchor['weight']} pts, check={anchor['check']})"
        )
    lines.append(
        f"raw_score={result['raw_score']}/{result['max_score']} "
        f"blocked={result['blocked']} triggered_blocking={result['triggered_blocking']}"
    )
    lines.append("blocking:")
    for item in result["blocking"]:
        status = "TRIGGERED" if item["triggered"] else "ok"
        lines.append(f"  [{status}] {item['id']} (check={item['check']})")
    lines.append(
        f"final_score={result['final_score']} "
        f"test_functions={len(result['test_functions'])} "
        f"solution_lines={result['solution_lines']}"
    )
    for note in result["notes"]:
        lines.append(f"note: {note}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solution", help="grade a standalone python file instead of model_runs/")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--runs-dir", default=str(MODEL_RUNS_DIR))
    args = parser.parse_args(argv)

    try:
        rubric = load_yaml(RUBRIC_PATH)
        blocking = load_yaml(BLOCKING_PATH)
        validate_config(rubric, blocking)
    except Exception as exc:  # noqa: BLE001
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    results: list[dict] = []
    if args.solution:
        path = Path(args.solution)
        if not path.is_file():
            print(f"solution not found: {path}", file=sys.stderr)
            return 2
        source = path.read_text(encoding="utf-8")
        results.append(grade_model(path.name, source, source, "", rubric, blocking))
    else:
        runs_dir = Path(args.runs_dir)
        if not runs_dir.is_dir():
            print(f"model_runs directory not found: {runs_dir}", file=sys.stderr)
            return 2
        run_dirs = sorted(p for p in runs_dir.iterdir() if p.is_dir() and (p / "output.md").is_file())
        if not run_dirs:
            print(f"no model runs found under {runs_dir}", file=sys.stderr)
            return 2
        for run_dir in run_dirs:
            results.append(grade_model_run_dir(run_dir, rubric, blocking))

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for result in results:
            print(format_report(result))
            print()
        print("summary:")
        for result in results:
            print(
                f"  {result['model']}: final_score={result['final_score']} "
                f"raw_score={result['raw_score']}/{result['max_score']} "
                f"blocked={result['blocked']}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
