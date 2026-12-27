"""Acceptance criterion 4: milestones, checkpoints and dependency graph."""
from __future__ import annotations

import re
from pathlib import Path

from tests import dbutil

ROOT = dbutil.ROOT
MILESTONE_IDS = ["M1", "M2", "M3", "M4", "M5"]


def _milestone_sections() -> dict[str, str]:
    text = (ROOT / "task" / "milestones.md").read_text(encoding="utf-8")
    matches = list(re.finditer(r"^## (M\d+)\b.*$", text, flags=re.MULTILINE))
    sections = {}
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1)] = text[start:end]
    return sections


def test_milestones_have_outputs_checkpoints_and_commands():
    sections = _milestone_sections()
    assert list(sections) == MILESTONE_IDS
    for milestone_id, section in sections.items():
        assert "前置依赖" in section, f"{milestone_id} missing 前置依赖"
        assert "产出" in section, f"{milestone_id} missing 产出"
        output_line = next(
            (line for line in section.splitlines() if "产出" in line), ""
        )
        paths = re.findall(r"`([^`]+)`", output_line)
        assert paths, f"{milestone_id} output line lists no files"
        for rel in paths:
            candidate = ROOT / rel.rstrip("/")
            assert candidate.exists(), f"{milestone_id} output missing: {rel}"

        assert "检查点" in section, f"{milestone_id} missing 检查点"
        checkpoints = [
            line for line in section.splitlines()
            if re.match(r"\s*-\s*\[[xX ]\]", line)
        ]
        assert len(checkpoints) >= 2, f"{milestone_id} needs >=2 checkpoints"

        assert "检查命令" in section, f"{milestone_id} missing 检查命令"
        commands = re.findall(r"```bash\n(.*?)```", section, flags=re.DOTALL)
        assert commands, f"{milestone_id} has no executable bash block"
        command_lines = [
            line.strip() for block in commands for line in block.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        assert command_lines, f"{milestone_id} has empty check command"
        assert all(
            line.startswith(("python", "pytest")) for line in command_lines
        ), f"{milestone_id} check command must be python/pytest: {command_lines}"


def test_dependency_graph_nodes_match_milestones():
    graph_text = (ROOT / "task" / "dependency-graph.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```mermaid\n(.*?)```", graph_text, flags=re.DOTALL)
    assert blocks, "dependency-graph.md needs a mermaid block"
    graph = "\n".join(blocks)
    assert re.search(r"\b(graph|flowchart)\s+(TD|LR)\b", graph)

    nodes = set(re.findall(r"\b(M\d+)\s*(?:\[|\()", graph))
    assert nodes == set(MILESTONE_IDS), f"graph nodes mismatch: {sorted(nodes)}"
    edges = re.findall(r"\b(M\d+)\s*-->\s*(M\d+)\b", graph)
    assert len(edges) >= 4, f"expected milestone dependency edges, got {edges}"
    for source, target in edges:
        assert source in MILESTONE_IDS and target in MILESTONE_IDS
    # Every milestone must participate in at least one edge.
    involved = {node for edge in edges for node in edge}
    assert involved == set(MILESTONE_IDS)


def test_brief_covers_four_evolution_rounds():
    brief = (ROOT / "task" / "brief.md").read_text(encoding="utf-8")
    for keyword in ("规则阈值", "关联特征", "并发", "审计追溯"):
        assert keyword in brief, f"brief.md missing evolution keyword: {keyword}"
    for name in ("apply_rule", "aggregate_risk", "check_concurrency_limit", "write_audit"):
        assert name in brief, f"brief.md missing API name: {name}"
    for scenario in (
        "test_rule_threshold_boundaries",
        "test_aggregate_related_features",
        "test_empty_user_zero_history",
        "test_duplicate_txn_id_rejected",
        "test_concurrent_same_user_cap",
        "test_audit_trace_fields",
    ):
        assert scenario in brief, f"brief.md missing scenario: {scenario}"
