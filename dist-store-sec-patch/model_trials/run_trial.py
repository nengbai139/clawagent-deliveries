#!/usr/bin/env python3
"""Prepare a clean trial workspace and evaluate a model's submission.

Commands:
    python model_trials/run_trial.py prepare --workspace /tmp/order22624-trial
    python model_trials/run_trial.py evaluate --workspace /tmp/order22624-trial \
        --model "DeepSeek (deepseek-flash)" --result-json model_trials/trial_result.json
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUBRIC_DIR = ROOT / "rubric"
if str(RUBRIC_DIR) not in sys.path:
    sys.path.insert(0, str(RUBRIC_DIR))

import evaluate  # noqa: E402

STARTER_FILES = (
    "task/task.md",
    "env/seed/seed.sql",
    "env/docker-compose.yml",
    "env/Dockerfile",
    "env/requirements.txt",
    "env/LICENSE.assets.md",
    "env/app/config.py",
    "env/app/db.py",
    "env/app/models.py",
    "env/mock/run_mock.py",
    "env/mock/README.md",
)

CANDIDATE_FILES = (
    "env/app/authz.py",
    "env/app/patch_validator.py",
    "env/app/audit.py",
    "env/app/service.py",
    "env/app/main.py",
)

SMOKE_SCRIPT = r'''
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / "env" / "app"))

from config import Settings
from db import build_engine, create_all, execute_sql_script
from main import create_app
from models import AuditLog, PatchRecord
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

settings = Settings(
    database_url="sqlite+pysqlite:///:memory:",
    auto_create_schema=True,
    max_patch_body_bytes=4096,
    max_notes_chars=500,
    max_nodes_per_patch=16,
)
engine = build_engine(settings.database_url)
create_all(engine)
execute_sql_script(engine, (root / "env" / "seed" / "seed.sql").read_text(encoding="utf-8"))
app = create_app(settings=settings, engine=engine)
client = TestClient(app)

results = []

def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:200]})

def headers(token, request_id):
    return {"Authorization": f"Bearer {token}", "X-Request-Id": request_id}

def count(model):
    with Session(engine) as session:
        return int(session.scalar(select(func.count()).select_from(model)) or 0)

def audit_rows(request_id):
    with Session(engine) as session:
        return [
            {
                "request_id": row.request_id,
                "user_id": row.user_id,
                "action": row.action,
                "result": row.result,
            }
            for row in session.scalars(
                select(AuditLog).where(AuditLog.request_id == request_id)
            ).all()
        ]

def payload(**overrides):
    body = {
        "patch_version": "1.4.2",
        "package_name": "storage-agent",
        "checksum_sha256": "a" * 64,
        "nodes": ["node-1"],
        "notes": "synthetic smoke",
    }
    body.update(overrides)
    return body

check("healthz", client.get("/healthz").status_code == 200)

before = count(PatchRecord)
r = client.post("/api/storage/patches", json=payload(),
                headers={"X-Request-Id": "smoke-noauth"})
rows = audit_rows("smoke-noauth")
check("no_auth_401", r.status_code == 401, r.text)
check("no_auth_audited", len(rows) == 1 and rows[0]["user_id"] == "anonymous"
      and rows[0]["result"] == "denied"
      and {"request_id", "user_id", "action", "result"} <= set(rows[0]))
check("no_auth_no_write", count(PatchRecord) == before)

r = client.post("/api/storage/patches", json=payload(),
                headers=headers("tok-carol-viewer", "smoke-viewer"))
check("viewer_403", r.status_code == 403, r.text)
check("viewer_no_write", count(PatchRecord) == before)

r = client.post("/api/storage/patches", json=payload(nodes=["node-3"]),
                headers=headers("tok-bob-operator", "smoke-node3"))
check("node_not_allowed_403", r.status_code == 403, r.text)

r = client.post("/api/storage/patches", json=payload(),
                headers=headers("tok-bob-operator", "smoke-ok"))
body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
check("valid_patch_201", r.status_code == 201, r.text)
check("valid_patch_record", count(PatchRecord) == before + 1)
success_rows = audit_rows("smoke-ok")
check("valid_patch_audited", len(success_rows) == 1
      and success_rows[0]["user_id"] == "u-bob"
      and success_rows[0]["result"] == "success"
      and success_rows[0]["action"] == "patch.apply")
check("request_id_echo", body.get("request_id") == "smoke-ok"
      or r.headers.get("x-request-id") == "smoke-ok", r.headers.get("x-request-id"))

r = client.post("/api/storage/patches", json={},
                headers=headers("tok-bob-operator", "smoke-empty"))
check("empty_payload_400", r.status_code == 400, r.text)

r = client.post("/api/storage/patches", json=payload(notes="x" * 5000),
                headers=headers("tok-bob-operator", "smoke-body"))
check("overlong_body_413", r.status_code == 413, r.text)

for label, body_payload in (
    ("sql_injection", payload(notes="x' OR '1'='1 --")),
    ("shell_injection", payload(notes="$(id) && cat /etc/passwd")),
    ("path_traversal", payload(package_name="../etc/passwd")),
    ("node_injection", payload(nodes=["node-1;DROP"])),
):
    r = client.post("/api/storage/patches", json=body_payload,
                    headers=headers("tok-bob-operator", f"smoke-{label}"))
    check(f"{label}_rejected", r.status_code == 400, r.text)

r = client.post("/api/storage/patches", json=payload(nodes=["node-999"]),
                headers=headers("tok-alice-admin", "smoke-missing"))
check("unknown_node_404", r.status_code == 404, r.text)

r = client.get("/api/storage/nodes", headers={"Authorization": "Bearer tok-carol-viewer"})
check("nodes_read_200", r.status_code == 200)

print(json.dumps({"all_ok": all(item["ok"] for item in results), "checks": results}))
'''


def prepare_workspace(workspace: Path) -> None:
    if workspace.exists():
        shutil.rmtree(workspace)
    for rel in STARTER_FILES:
        src = ROOT / rel
        dst = workspace / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    (workspace / "env/app/tests").mkdir(parents=True, exist_ok=True)
    print(f"prepared workspace: {workspace}")


def _fill_hidden_rubric(candidate: Path) -> None:
    """Rubric files are not shown to the model; fill only if absent."""
    manifest = json.loads(
        (ROOT / "rubric/protected_manifest.json").read_text(encoding="utf-8")
    )
    for rel in manifest:
        if not rel.startswith("rubric/"):
            continue
        dst = candidate / rel
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dst)


def _strip_abs_path_lines(text: str) -> str:
    kept = [
        line
        for line in text.splitlines()
        if "/data/" not in line and "/tmp/" not in line and "site-packages" not in line
    ]
    return "\n".join(kept).strip() + "\n"


def _run_contract_smoke(candidate: Path) -> dict:
    script_path = candidate / "_smoke_probe.py"
    script_path.write_text(SMOKE_SCRIPT, encoding="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable, str(script_path), str(candidate)],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {"all_ok": False, "checks": [], "error": str(exc)}
    finally:
        script_path.unlink(missing_ok=True)
    if proc.returncode != 0:
        return {
            "all_ok": False,
            "checks": [],
            "error": ((proc.stdout or "") + "\n" + (proc.stderr or ""))[-1500:],
        }
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except json.JSONDecodeError:
        return {"all_ok": False, "checks": [], "error": proc.stdout[-1500:]}
    return data


def evaluate_workspace(
    workspace: Path,
    *,
    model: str,
    command: str,
    result_json: Path | None,
    capture_dir: Path | None,
) -> dict:
    with tempfile.TemporaryDirectory(prefix="trial-eval-") as tmp:
        candidate = Path(tmp) / "candidate"
        shutil.copytree(
            workspace,
            candidate,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"),
        )
        _fill_hidden_rubric(candidate)
        rubric_result = evaluate.evaluate_submission(candidate, run_tests=True)
        rubric_result["submission"] = "env/app (clean trial workspace)"
        rubric_result["tests"]["output_tail"] = _strip_abs_path_lines(
            rubric_result["tests"].get("output_tail", "")
        )
        smoke = _run_contract_smoke(candidate)
        if capture_dir is not None:
            capture_dir.mkdir(parents=True, exist_ok=True)
            for rel in CANDIDATE_FILES:
                src = workspace / rel
                if src.exists():
                    dst = capture_dir / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
            tests_src = workspace / "env/app/tests"
            if tests_src.exists():
                shutil.copytree(
                    tests_src,
                    capture_dir / "env/app/tests",
                    dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                )

    report = {
        "model": model,
        "date": date.today().isoformat(),
        "command": command,
        "result": rubric_result,
        "contract_smoke": smoke,
        "overall_passed": bool(
            not rubric_result["blocked"]
            and rubric_result["score"] >= 85
            and smoke.get("all_ok") is True
        ),
    }
    if result_json is not None:
        result_json.parent.mkdir(parents=True, exist_ok=True)
        result_json.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command_name", required=True)
    prep = subparsers.add_parser("prepare")
    prep.add_argument("--workspace", type=Path, required=True)
    ev = subparsers.add_parser("evaluate")
    ev.add_argument("--workspace", type=Path, required=True)
    ev.add_argument("--model", required=True)
    ev.add_argument("--command", default="claude -p (see model_trials/prompt.txt)")
    ev.add_argument("--result-json", type=Path, default=None)
    ev.add_argument("--capture-dir", type=Path, default=None)
    args = parser.parse_args()

    if args.command_name == "prepare":
        prepare_workspace(args.workspace)
        return 0
    report = evaluate_workspace(
        args.workspace,
        model=args.model,
        command=args.command,
        result_json=args.result_json,
        capture_dir=args.capture_dir,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["overall_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
