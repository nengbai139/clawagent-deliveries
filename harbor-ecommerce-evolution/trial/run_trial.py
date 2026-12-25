"""Run one clean-room model trial (empty submission -> solve -> grading tests).

Creates a temporary copy of the task statement, migrations, seed, tools and the
behavioural grading tests **without `solution/`**, prompts a model CLI, then runs
the grading tests against the produced `solution/` directory.

The emitted `trial/record.json` captures prompt/output, timestamps, wait
duration, token usage, files created and the exact pytest summary.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TASK_ROOT = pathlib.Path(__file__).resolve().parents[1]
TRIAL_DIR = TASK_ROOT / "trial"
FUNCTIONAL_TESTS = [
    "tests/test_migration.py",
    "tests/test_inventory.py",
    "tests/test_ledger.py",
    "tests/test_txn.py",
    "tests/test_config.py",
]
STARTER_FILES = [
    "README.md",
    "migrations/001_init.sql",
    "migrations/002_add_ledger.sql",
    "seed.py",
    "pytest.ini",
    "requirements.txt",
    "Dockerfile",
    "docker-compose.yml",
]
STARTER_DIRS = ["tools"]


def _sanitize_text(text: str, workspace: pathlib.Path | None = None) -> str:
    """Normalise build-machine absolute paths to repo-relative placeholders."""
    replacements = [
        (str(TASK_ROOT.resolve()), "harbor-ecommerce-evolution"),
        (str(Path(sys.executable).resolve().parent.parent), "<venv>"),
    ]
    if workspace is not None:
        replacements.append((str(workspace), "<trial-workspace>"))
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(root: pathlib.Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".pytest_cache" not in path.parts and "__pycache__" not in path.parts:
            result[path.relative_to(root).as_posix()] = _sha256(path)
    return result


def _prepare_workspace(workspace: pathlib.Path) -> None:
    for rel in STARTER_FILES:
        source = TASK_ROOT / rel
        target = workspace / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for rel in STARTER_DIRS:
        shutil.copytree(TASK_ROOT / rel, workspace / rel, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    tests_dir = workspace / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(TASK_ROOT / "tests" / "conftest.py", tests_dir / "conftest.py")
    for name in FUNCTIONAL_TESTS:
        shutil.copy2(TASK_ROOT / name, workspace / name)
    (workspace / "tests" / "__init__.py").write_text("", encoding="utf-8")


def run_trial(
    claude_bin: str = "claude",
    model: str | None = None,
    timeout: int = 900,
    output_path: pathlib.Path | None = None,
) -> dict:
    prompt_text = (TRIAL_DIR / "prompt.md").read_text(encoding="utf-8")
    record: dict = {
        "backend": f"{claude_bin} -p --output-format json",
        "model": model or os.environ.get("ANTHROPIC_MODEL", "deepseek-flash"),
        "prompt_file": "trial/prompt.md",
        "prompt_sha256": hashlib.sha256(prompt_text.encode("utf-8")).hexdigest(),
    }
    with tempfile.TemporaryDirectory(prefix="harbor_trial_") as tmp:
        workspace = pathlib.Path(tmp)
        _prepare_workspace(workspace)
        before = _snapshot(workspace)

        command = [claude_bin, "-p", "--output-format", "json", "--permission-mode", "bypassPermissions"]
        if model:
            command += ["--model", model]
        model_env = os.environ.copy()
        python_bin_dir = str(Path(sys.executable).resolve().parent)
        model_env["PATH"] = python_bin_dir + os.pathsep + model_env.get("PATH", "")
        model_env["VIRTUAL_ENV"] = str(Path(sys.executable).resolve().parent.parent)
        model_env.setdefault(
            "ECOM_DATABASE_URL",
            "postgresql://harbor:harbor@127.0.0.1:55432/harbor_test",
        )
        started_at = dt.datetime.now(dt.timezone.utc)
        started = time.perf_counter()
        proc = subprocess.run(
            command,
            input=prompt_text,
            cwd=str(workspace),
            env=model_env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        wait_seconds = time.perf_counter() - started
        finished_at = dt.datetime.now(dt.timezone.utc)

        stdout = proc.stdout.strip()
        parsed: dict = {}
        try:
            # `--output-format json` may emit one JSON object (or a JSON array).
            parsed = json.loads(stdout)
            if isinstance(parsed, list):
                parsed = parsed[-1] if parsed else {}
        except json.JSONDecodeError:
            parsed = {"raw_stdout": stdout[-4000:]}

        result_text = parsed.get("result", "") if isinstance(parsed, dict) else ""
        usage = parsed.get("usage", {}) if isinstance(parsed, dict) else {}
        if isinstance(usage, dict):
            usage_record = {
                "input_tokens": int(usage.get("input_tokens", 0) or 0),
                "output_tokens": int(usage.get("output_tokens", 0) or 0),
                "cache_read_input_tokens": int(usage.get("cache_read_input_tokens", 0) or 0),
                "cache_creation_input_tokens": int(usage.get("cache_creation_input_tokens", 0) or 0),
            }
            usage_record["total_tokens"] = (
                usage_record["input_tokens"]
                + usage_record["output_tokens"]
                + usage_record["cache_read_input_tokens"]
                + usage_record["cache_creation_input_tokens"]
            )
        else:
            usage_record = {}

        after = _snapshot(workspace)
        created = sorted(path for path in after if path not in before)
        changed = sorted(path for path in after if path in before and after[path] != before[path])
        deleted = sorted(path for path in before if path not in after)

        env = os.environ.copy()
        env.setdefault(
            "ECOM_DATABASE_URL",
            "postgresql://harbor:harbor@127.0.0.1:55432/harbor_test",
        )
        test_cmd = [sys.executable, "-m", "pytest", "-v", "--no-header", "-p", "no:cacheprovider", *FUNCTIONAL_TESTS]
        test_started = dt.datetime.now(dt.timezone.utc)
        test_proc = subprocess.run(
            test_cmd,
            cwd=str(workspace),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        test_finished = dt.datetime.now(dt.timezone.utc)
        test_output = (test_proc.stdout + test_proc.stderr).strip()
        summary = next((line.strip() for line in reversed(test_output.splitlines()) if line.strip()), "")

        record.update(
            {
                "started_at": started_at.isoformat(),
                "finished_at": finished_at.isoformat(),
                "wait_seconds": round(wait_seconds, 3),
                "duration_api_ms": parsed.get("duration_ms") if isinstance(parsed, dict) else None,
                "returncode": proc.returncode,
                "is_error": parsed.get("is_error") if isinstance(parsed, dict) else None,
                "usage": usage_record,
                "result_output": _sanitize_text(result_text, workspace),
                "stderr_tail": _sanitize_text(proc.stderr.strip()[-1000:], workspace),
                "files_created": created,
                "files_changed": changed,
                "files_deleted": deleted,
                "modified_outside_solution": [
                    path for path in created + changed + deleted if not path.startswith("solution/")
                ],
                "test_command": "python -m pytest -v tests/test_migration.py tests/test_inventory.py "
                "tests/test_ledger.py tests/test_txn.py tests/test_config.py",
                "test_started_at": test_started.isoformat(),
                "test_finished_at": test_finished.isoformat(),
                "test_returncode": test_proc.returncode,
                "test_summary": summary,
                "test_output": _sanitize_text(test_output, workspace),
                "passed": test_proc.returncode == 0,
            }
        )
    target = output_path or (TRIAL_DIR / "record.json")
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one clean-room model trial")
    parser.add_argument("--claude-bin", default="claude")
    parser.add_argument("--model", default=None)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--output", default=None)
    args = parser.parse_args(argv)
    record = run_trial(
        claude_bin=args.claude_bin,
        model=args.model,
        timeout=args.timeout,
        output_path=pathlib.Path(args.output) if args.output else None,
    )
    print(json.dumps({k: v for k, v in record.items() if k != "test_output"}, ensure_ascii=False, indent=2))
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
