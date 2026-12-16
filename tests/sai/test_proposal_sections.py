"""招商方案书九章结构配置校验测试（订单 2630 / S5-SAI-038）。

覆盖验收标准 1（9 章、字段齐全、校验脚本通过）与验收标准 2
（第 7 章 filler 改为 ai 时校验脚本报错退出）。
"""

from __future__ import annotations

import copy
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import validate_proposal_sections as vps  # noqa: E402

CONFIG_PATH = ROOT / "proposal_sections.yaml"
VALIDATOR = ROOT / "validate_proposal_sections.py"


def _load_raw() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VALIDATOR), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )


def test_config_has_nine_chapters_with_all_required_fields():
    """验收标准 1：9 章齐全，每章 filler/word_limit/required/allowed_sources 完整合法。"""
    config = vps.load_yaml(CONFIG_PATH)
    assert config["sections"] is not None
    sections = config["sections"]
    assert len(sections) == 9
    assert [s["chapter"] for s in sections] == list(range(1, 10))
    assert [s["section_key"] for s in sections] == [
        "cover",
        "needs_understanding",
        "space_plan",
        "member_benefits",
        "industry_resource_plan",
        "onboarding_timeline",
        "commercial_quote",
        "faq",
        "next_steps_contact",
    ]
    for section in sections:
        for field in ("section_key", "filler", "word_limit", "required", "allowed_sources"):
            assert field in section, f"第 {section.get('chapter')} 章缺少字段 {field}"
        assert section["filler"] in ("ai", "program", "fixed", "human")
        assert isinstance(section["word_limit"], int) and section["word_limit"] > 0
        assert isinstance(section["required"], bool)
        assert isinstance(section["allowed_sources"], list) and section["allowed_sources"]
    assert vps.validate_config(config) == []


def test_validator_cli_passes_and_prints_nine_ok():
    """验收标准 1：运行校验脚本退出码 0，并输出 9 行 ok。"""
    result = _run_cli()
    assert result.returncode == 0, result.stderr
    ok_lines = [line for line in result.stdout.splitlines() if line.startswith("ok ")]
    assert len(ok_lines) == 9
    assert "ok 7 commercial_quote filler=program" in result.stdout
    assert result.stderr == ""


def test_chapter7_filler_changed_to_ai_fails_validation(tmp_path):
    """验收标准 2：把第 7 章 filler 改为 ai ⇒ 校验脚本退出码 1 且报错串明确。"""
    data = copy.deepcopy(_load_raw())
    chapter7 = next(s for s in data["sections"] if s["chapter"] == 7)
    assert chapter7["section_key"] == "commercial_quote"
    chapter7["filler"] = "ai"

    tampered = tmp_path / "proposal_sections_ch7_ai.yaml"
    tampered.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    result = _run_cli(str(tampered))
    assert result.returncode == 1
    assert "chapter7 filler must be program" in result.stderr
    # 同一份配置经函数调用也必须报错
    errors = vps.validate_filler(chapter7)
    assert any("chapter7 filler must be program" in e for e in errors)
    assert vps.validate_config(data) != []


def test_chapter7_valid_config_passes_function_level():
    """对照：未篡改的第 7 章 filler=program 通过 validate_filler。"""
    config = _load_raw()
    chapter7 = next(s for s in config["sections"] if s["chapter"] == 7)
    assert chapter7["filler"] == "program"
    assert vps.validate_filler(chapter7) == []


def test_validator_rejects_wrong_chapter_count(tmp_path):
    data = copy.deepcopy(_load_raw())
    data["sections"].pop()
    errors = vps.validate_chapters(data)
    assert any("必须正好 9 章" in e for e in errors)
    path = tmp_path / "eight.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    result = _run_cli(str(path))
    assert result.returncode == 1
    assert "必须正好 9 章" in result.stderr


def test_validator_rejects_missing_required_field():
    section = copy.deepcopy(_load_raw()["sections"][1])
    section.pop("word_limit")
    errors = vps.validate_fields(section, _load_raw()["data_sources"].keys())
    assert any("缺少字段 word_limit" in e for e in errors)


@pytest.mark.parametrize("bad_limit", [0, -1, "1500", True, 12.5, None])
def test_validator_rejects_invalid_word_limit(bad_limit):
    section = copy.deepcopy(_load_raw()["sections"][1])
    section["word_limit"] = bad_limit
    errors = vps.validate_fields(section, _load_raw()["data_sources"].keys())
    assert any("word_limit 必须是正整数" in e for e in errors)


def test_validator_rejects_empty_or_unknown_allowed_sources():
    config = _load_raw()
    known = config["data_sources"].keys()

    section = copy.deepcopy(config["sections"][1])
    section["allowed_sources"] = []
    errors = vps.validate_fields(section, known)
    assert any("allowed_sources 必须是非空列表" in e for e in errors)

    section = copy.deepcopy(config["sections"][1])
    section["allowed_sources"] = ["not_registered_source"]
    errors = vps.validate_fields(section, known)
    assert any("引用了未登记的数据源" in e for e in errors)


def test_validator_rejects_invalid_filler_enum_value():
    section = copy.deepcopy(_load_raw()["sections"][1])
    section["filler"] = "robot"
    errors = vps.validate_filler(section)
    assert any("filler 必须是" in e for e in errors)


def test_validator_enforces_chapter7_and_chapter5_source_limits():
    config = _load_raw()
    known = config["data_sources"].keys()

    ch7 = copy.deepcopy(config["sections"][6])
    ch7["allowed_sources"] = ["approved_quote_calculation", "lead_profile"]
    assert any(
        "allowed_sources 只能是" in e for e in vps.validate_fields(ch7, known)
    )

    ch5 = copy.deepcopy(config["sections"][4])
    ch5["allowed_sources"] = ["lead_profile"]
    assert any(
        "allowed_sources 只能是" in e for e in vps.validate_fields(ch5, known)
    )


def test_validator_requires_required_to_be_bool():
    section = copy.deepcopy(_load_raw()["sections"][0])
    section["required"] = "yes"
    errors = vps.validate_fields(section, _load_raw()["data_sources"].keys())
    assert any("required 必须是布尔值" in e for e in errors)


def test_validator_rejects_missing_file(tmp_path):
    result = _run_cli(str(tmp_path / "missing.yaml"))
    assert result.returncode == 1
    assert "配置文件不存在" in result.stderr


def test_config_is_not_hardcoded_ast_audit_passes():
    """配置驱动：AST 扫描证明章节数据/品牌令牌不在代码里写死，且无连接串字面量。"""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_proposal_config.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "result: PASS" in result.stdout
    assert "connection-string/secret literals = 0" in result.stdout
    assert "YAML section_key literals in validator = 0" in result.stdout
    assert "YAML word_limit literals in validator = 0" in result.stdout
    assert "brand color/font literals in builder = 0" in result.stdout
    assert "config loader present in validator = True" in result.stdout

