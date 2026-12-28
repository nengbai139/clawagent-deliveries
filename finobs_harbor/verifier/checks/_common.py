"""verifier 检查脚本共用工具（仅标准库 + psycopg/pytest 运行时依赖）。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

CHECKS_DIR = Path(__file__).resolve().parent
VERIFIER_DIR = CHECKS_DIR.parent
ROOT = VERIFIER_DIR.parent
REFERENCE = ROOT / "reference"
ENV_DIR = ROOT / "env"

DEFAULT_DATABASE_URL = "postgresql://finobs:finobs@127.0.0.1:55432/finobs"


def database_url() -> str:
    return os.environ.get("FINOBS_DATABASE_URL", DEFAULT_DATABASE_URL)


def build_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("FINOBS_DATABASE_URL", DEFAULT_DATABASE_URL)
    env["FINOBS_HARBOR_ROOT"] = str(ROOT)
    pythonpath = str(REFERENCE)
    if env.get("PYTHONPATH"):
        pythonpath = pythonpath + os.pathsep + env["PYTHONPATH"]
    env["PYTHONPATH"] = pythonpath
    if extra:
        env.update(extra)
    return env


def run_pytest(
    targets: list[str],
    *,
    cwd: Path | None = None,
    extra_env: dict[str, str] | None = None,
    capture: bool = False,
) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *targets]
    return subprocess.run(
        cmd,
        cwd=str(cwd or REFERENCE),
        env=build_env(extra_env),
        capture_output=capture,
        text=True,
    )


def ensure_database() -> None:
    import psycopg

    with psycopg.connect(database_url(), connect_timeout=5):
        return None


def fail(message: str) -> int:
    print(f"FAIL: {message}", flush=True)
    return 1


def pass_(message: str) -> int:
    print(f"PASS: {message}", flush=True)
    return 0
