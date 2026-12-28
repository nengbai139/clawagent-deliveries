"""验收标准 4/5/6：里程碑与依赖图、模型试做与反作弊审计、交付文档一致性。"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = ROOT.parent


def _parse_utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def test_docs_consistency() -> None:
    required_docs = [
        "MILESTONES.md",
        "DEPENDENCY.md",
        "AUDIT.md",
        "SOURCES.md",
        "LICENSE.md",
        "grader/audit/trial_log.json",
        "grader/mutants/README.md",
    ]
    for rel in required_docs:
        assert (ROOT / rel).is_file(), f"missing document: {rel}"
        assert (ROOT / rel).read_text(encoding="utf-8").strip(), f"empty document: {rel}"

    # 验收标准 4：里程碑拆解 + 依赖图 + 各里程碑检查点
    milestones = (ROOT / "MILESTONES.md").read_text(encoding="utf-8")
    for milestone in ("里程碑 M0", "里程碑 M1", "里程碑 M2", "里程碑 M3", "里程碑 M4", "里程碑 M5"):
        assert milestone in milestones, f"MILESTONES.md missing {milestone}"
    for round_no in (1, 2, 3):
        assert f"--round {round_no}" in milestones, f"MILESTONES.md missing round {round_no} checkpoint"
        assert f"TOTAL={(3, 5, 9)[round_no - 1]}" in milestones
    assert "完成判据" in milestones and "检查点" in milestones

    dependency = (ROOT / "DEPENDENCY.md").read_text(encoding="utf-8")
    assert "```mermaid" in dependency and "flowchart TD" in dependency
    for edge in ("M0 --> M1", "M1 --> M2", "M2 --> M3", "M3 --> M4", "M4 --> M5", "M4 --> M6"):
        assert edge in dependency, f"DEPENDENCY.md missing edge {edge}"
    for node in ("M1", "M2", "M3", "M4", "M5", "M6", "M7"):
        assert f"{node}[" in dependency, f"DEPENDENCY.md missing node {node}"

    # 验收标准 5：模型试做记录与 trial_log.json 三者一致（时间戳/时长/token）
    trial = json.loads((ROOT / "grader/audit/trial_log.json").read_text(encoding="utf-8"))
    audit = (ROOT / "AUDIT.md").read_text(encoding="utf-8")
    assert trial["trial_id"] == "17111-clean-room-1"
    assert trial["referenced_reference_solution"] is False
    assert trial["reference_files_present_in_clean_room"] is False
    assert trial["reference_hash_overlap"] == []
    assert trial["grader"]["returncode"] == 0
    assert trial["grader"]["result"] == "PASS"
    assert trial["grader"]["checks_total"] == trial["grader"]["checks_passed"] == 9
    assert trial["grader"]["checks_failed"] == 0

    started = _parse_utc(trial["started_at"])
    finished = _parse_utc(trial["finished_at"])
    wall = (finished - started).total_seconds()
    assert wall >= 0 and abs(wall - trial["duration_seconds"]) <= 0.05, (
        f"duration mismatch: wall={wall} logged={trial['duration_seconds']}"
    )
    assert trial["prompt"]["tokens"] > 0
    assert sum(item["tokens"] for item in trial["completion"]["files"]) == trial["completion"]["tokens"]
    assert trial["total_tokens"] == trial["prompt"]["tokens"] + trial["completion"]["tokens"]

    events = trial["events"]
    event_times = [_parse_utc(item["at"]) for item in events]
    assert event_times == sorted(event_times), "trial events must be chronological"
    assert events[0]["event"] == "session_start"
    assert events[-1]["event"] == "session_end"
    assert events[0]["at"] == trial["started_at"]
    assert events[-1]["at"] == trial["finished_at"]
    assert sum(1 for item in events if item["event"] == "write_file") == len(
        trial["completion"]["files"]
    )
    assert any(item["event"] == "grader_end" and item["returncode"] == 0 for item in events)

    for value in (
        trial["trial_id"],
        trial["started_at"],
        trial["finished_at"],
        str(trial["duration_seconds"]),
        str(trial["prompt"]["tokens"]),
        str(trial["completion"]["tokens"]),
        str(trial["total_tokens"]),
        "9/9",
    ):
        assert value in audit, f"AUDIT.md missing trial value {value!r}"

    # 试做产物哈希与 reference/ 无交集（未复制参考解）
    reference_hashes = {
        hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (ROOT / "reference").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    solver_hashes = {item["sha256"] for item in trial["completion"]["files"]}
    assert len(solver_hashes) == len(trial["completion"]["files"]) == 9
    assert solver_hashes.isdisjoint(reference_hashes)
    for item in trial["completion"]["files"]:
        assert item["path"].startswith("workspace/")
        assert len(item["sha256"]) == 64

    # 反作弊：判分器不比对哈希/不特判 reference；参考解无网络依赖
    runner_source = (ROOT / "grader/checks/runner.py").read_text(encoding="utf-8")
    assert "reference" not in runner_source.lower(), "runner must not special-case reference"
    assert "hashlib" not in runner_source and "sha256" not in runner_source
    assert "mutant" not in runner_source.lower()
    assert "空提交不通过" in audit and "反作弊审计" in audit

    forbidden_imports = {"requests", "urllib", "http", "socket", "subprocess"}
    for py_file in sorted((ROOT / "reference/api").glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0]]
            else:
                continue
            assert forbidden_imports.isdisjoint(names), (
                f"{py_file.name} imports forbidden network/process module: {names}"
            )

    # 根 README 只加一行索引；本单交付说明位于 docs/orders/17111.md
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "17111" in readme and "docs/orders/17111.md" in readme
    order_doc = REPO_ROOT / "docs/orders/17111.md"
    assert order_doc.is_file() and order_doc.read_text(encoding="utf-8").strip()
    doc_text = order_doc.read_text(encoding="utf-8")
    assert "| 验收标准 | 测试文件/函数全名 |" in doc_text
    assert "| --- | --- |" in doc_text
    for criterion in range(1, 7):
        assert f"验收标准 {criterion}" in doc_text, f"docs/orders/17111.md missing 标准 {criterion}"
    # 文档中不要出现构建机绝对路径（如 /data/...、/home/...、/Users/...）
    for text in (doc_text, audit):
        assert not re.search(r"(?:^|[\s(`])/(?:data|home|Users)/[A-Za-z0-9_.-]+", text), (
            "documentation contains a build-host absolute path"
        )
