from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
REQUIRED_FILES = [
    "README.md",
    "requirements.txt",
    "pytest.ini",
    "task/brief.md",
    "task/milestones.md",
    "task/dependency-graph.md",
    "environment/setup.sh",
    "environment/generate_seed.py",
    "environment/seed_data.json",
    "solution/migrate.py",
    "solution/pipeline.py",
    "tests/test_pipeline.py",
    "tests/test_migrations.py",
    "tests/mutation_report.md",
    "tests/mutation_results.json",
    "scoring/judge.py",
    "scoring/mutate.py",
    "scoring/config_scan.py",
    "audit/model_trial.md",
    "audit/anti_cheat.md",
    "licenses/SOURCES.md",
    "empty/README.md",
]


def _run(command: list[str], env: dict | None = None, timeout: float = 120.0) -> subprocess.CompletedProcess:
    merged_env = os.environ.copy()
    merged_env["PYTHONDONTWRITEBYTECODE"] = "1"
    merged_env.pop("AD_PIPELINE_JUDGE_ACTIVE", None)
    if env:
        merged_env.update(env)
    return subprocess.run(
        command,
        cwd=str(ROOT),
        env=merged_env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _last_nonempty_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def test_harbor_package_layout_and_stable_reproducibility(tmp_path):
    for rel in REQUIRED_FILES:
        assert (ROOT / rel).is_file(), f"missing deliverable: {rel}"

    brief = (ROOT / "task" / "brief.md").read_text(encoding="utf-8")
    for keyword in ("广告投放", "迁移", "up", "down", "空库", "5 轮", "中位数", "P95", "numpy", "重复", "外键", "虚构"):
        assert keyword in brief, f"task brief missing keyword: {keyword}"

    canonical_seed = (ROOT / "environment" / "seed_data.json").read_bytes()

    first_data = tmp_path / "data1"
    first = _run(
        ["bash", "environment/setup.sh"],
        env={"AD_PIPELINE_DATA_DIR": str(first_data), "PYTHON": sys.executable},
    )
    assert first.returncode == 0, first.stderr
    assert "empty sqlite" in first.stdout
    assert "(advertisers=3, campaigns=6, impressions=60)" in first.stdout
    assert (first_data / "seed_data.json").read_bytes() == canonical_seed
    conn_tables = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); "
            "print(c.execute(\"SELECT COUNT(*) FROM sqlite_master WHERE type='table'\").fetchone()[0])",
            str(first_data / "ad_pipeline.db"),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert conn_tables == "0"

    second = _run(
        ["bash", "environment/setup.sh"],
        env={"AD_PIPELINE_DATA_DIR": str(first_data), "PYTHON": sys.executable},
    )
    assert second.returncode == 0, second.stderr
    assert (first_data / "seed_data.json").read_bytes() == canonical_seed

    generated = _run(
        [sys.executable, "environment/generate_seed.py", "--out", str(tmp_path / "seed_check.json")]
    )
    assert generated.returncode == 0, generated.stderr
    assert (tmp_path / "seed_check.json").read_bytes() == canonical_seed


def test_config_scan_proves_env_carrier_and_no_hardcoded_absolute_paths():
    completed = _run([sys.executable, "scoring/config_scan.py", "--solution", "solution"])
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert "AD_PIPELINE_ROUNDS" in report["env_vars"]
    assert "AD_PIPELINE_SEED_PATH" in report["env_vars"]
    assert len(report["env_accesses"]) >= 2
    defaults = {item["name"]: item["value"] for item in report["defaults"]}
    assert defaults.get("DEFAULT_ROUNDS") == 5
    assert report["absolute_path_literals"] == []
    assert report["secret_like_literals"] == []


def test_judge_returns_yes_for_reference_solution_and_no_for_empty():
    if os.environ.get("AD_PIPELINE_JUDGE_ACTIVE") == "1":
        pytest.skip("nested judge invocation")

    ok = _run([sys.executable, "scoring/judge.py", "--solution", "solution/"])
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "passed" in ok.stdout
    assert _last_nonempty_line(ok.stdout) == "YES"

    empty = _run([sys.executable, "scoring/judge.py", "--solution", "empty/"])
    assert empty.returncode == 1, empty.stdout + empty.stderr
    assert _last_nonempty_line(empty.stdout) == "NO"


def test_mutation_report_has_at_least_10_points_and_80_percent_killed():
    report_text = (ROOT / "tests" / "mutation_report.md").read_text(encoding="utf-8")
    assert "变异算子" in report_text
    assert "变异点" in report_text
    assert "是否被杀" in report_text
    assert "备注" in report_text
    assert "scoring/mutate.py" in report_text

    rows = []
    for line in report_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 5:
            continue
        if cells[0] in ("序号", "---") or set(cells[0]) <= {"-", ":"}:
            continue
        rows.append(cells)
    assert len(rows) >= 10, f"expected >= 10 mutation points, got {len(rows)}"
    killed = sum(1 for cells in rows if cells[3] == "是")
    survived = len(rows) - killed
    assert killed / len(rows) >= 0.8, f"kill rate too low: {killed}/{len(rows)}"
    for cells in rows:
        if cells[3] == "否":
            assert len(cells[4]) >= 6 and "需人工说明" not in cells[4], f"survived mutant lacks note: {cells}"

    payload = json.loads((ROOT / "tests" / "mutation_results.json").read_text(encoding="utf-8"))
    summary = payload["summary"]
    assert summary["total"] == len(rows) >= 10
    assert summary["killed"] == killed
    assert summary["survived"] == survived
    assert summary["kill_rate_percent"] >= 80.0
    assert sum(1 for item in payload["mutants"] if item["killed"]) == killed


def test_milestones_dependency_graph_and_checkpoints():
    milestones_text = (ROOT / "task" / "milestones.md").read_text(encoding="utf-8")
    graph_text = (ROOT / "task" / "dependency-graph.md").read_text(encoding="utf-8")
    assert "```mermaid" in graph_text
    assert re.search(r"(flowchart|graph)\s+TD", graph_text)

    header = None
    milestone_rows: list[list[str]] = []
    for line in milestones_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if "里程碑" in cells[0] and "检查点" in " ".join(cells):
            header = cells
            continue
        if header is not None and re.match(r"^M\d+$", cells[0]):
            milestone_rows.append(cells)
    assert header is not None, "milestones table header not found"
    joined_header = " ".join(header)
    for column in ("里程碑", "依赖", "检查点", "时间戳", "等待时长", "token"):
        assert column in joined_header, f"missing column: {column}"

    idx = {name: next(i for i, cell in enumerate(header) if name in cell) for name in ("里程碑", "依赖", "检查点", "时间戳", "等待时长", "token")}
    milestone_ids = {cells[idx["里程碑"]] for cells in milestone_rows}
    assert len(milestone_rows) >= 5
    expected_edges: set[tuple[str, str]] = set()
    for cells in milestone_rows:
        mid = cells[idx["里程碑"]]
        deps = re.findall(r"M\d+", cells[idx["依赖"]])
        for dep in deps:
            expected_edges.add((dep, mid))
        checkpoint = cells[idx["检查点"]]
        assert re.search(r"\d", checkpoint), f"checkpoint lacks quantitative metric: {mid}"
        assert re.search(r"2026-12-26T\d{2}:\d{2}:\d{2}Z", cells[idx["时间戳"]]), f"bad timestamp: {mid}"
        assert re.search(r"\d+(\.\d+)?\s*s", cells[idx["等待时长"]]), f"bad wait duration: {mid}"
        assert re.search(r"\d", cells[idx["token"]]), f"bad token record: {mid}"

    graph_edges = {
        (f"M{m.group(1)}", f"M{m.group(2)}")
        for m in re.finditer(r"M(\d+)\s*-->\s*M(\d+)", graph_text)
    }
    graph_nodes = set(re.findall(r"\bM\d+\b", graph_text))
    assert graph_nodes == milestone_ids, f"graph nodes mismatch: {graph_nodes} vs {milestone_ids}"
    assert graph_edges == expected_edges, f"graph edges mismatch: {graph_edges} vs {expected_edges}"


def test_model_trial_and_anti_cheat_audit_records():
    trial = (ROOT / "audit" / "model_trial.md").read_text(encoding="utf-8")
    for keyword in ("模型输入", "模型输出", "失败重试", "耗时", "token", "空提交", "solution", "passed"):
        assert keyword in trial, f"model_trial.md missing: {keyword}"
    assert re.search(r"token", trial, re.IGNORECASE)
    assert re.search(r"\d+(\.\d+)?\s*s", trial)

    audit = (ROOT / "audit" / "anti_cheat.md").read_text(encoding="utf-8")
    for keyword in ("反作弊", "SOLUTION_DIR", "scoring/judge.py --solution solution/", "YES", "scoring/judge.py --solution empty/", "NO", "grep", "变异"):
        assert keyword in audit, f"anti_cheat.md missing: {keyword}"

    payload = json.loads((ROOT / "tests" / "mutation_results.json").read_text(encoding="utf-8"))
    rate = payload["summary"]["kill_rate_percent"]
    assert f"{rate:.1f}%" in audit, "anti_cheat.md must record the same mutation kill rate as results"


def test_sources_and_licenses_cover_all_artifacts():
    text = (ROOT / "licenses" / "SOURCES.md").read_text(encoding="utf-8")
    for column in ("来源", "URL", "许可证", "training_ok", "reprocess_ok"):
        assert column in text, f"SOURCES.md missing column: {column}"

    rows = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 6:
            continue
        if cells[0].startswith("---") or "文件" in cells[0]:
            continue
        rows.append(cells)
    assert len(rows) >= 5
    for cells in rows:
        joined = " ".join(cells).lower()
        assert "yes" in joined, f"row lacks training/reprocess yes: {cells}"
        assert cells[0] and cells[2], f"row incomplete: {cells}"
        assert "http" in cells[1] or "url" in cells[1].lower() or "本仓库" in cells[1], f"row lacks source URL: {cells}"

    for required_name in (
        "README.md",
        "requirements.txt",
        "pytest.ini",
        "task/",
        "environment/",
        "solution/",
        "tests/",
        "scoring/",
        "audit/",
        "licenses/",
        "empty/",
    ):
        assert required_name in text, f"SOURCES.md does not cover: {required_name}"

    for row in rows:
        for forced_yes_col in (3, 4):
            assert row[forced_yes_col].lower() in ("yes", "是"), f"training/reprocess not allowed: {row}"
