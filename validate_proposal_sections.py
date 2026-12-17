#!/usr/bin/env python3
"""招商方案书九章结构配置校验脚本（订单 2630 / S5-SAI-038）。

用法：
    python validate_proposal_sections.py [proposal_sections.yaml]

约定：
    - 配置来自 YAML（默认同目录的 proposal_sections.yaml），章节的 filler、
      字数上限、是否必填、允许引用的数据源全部写在 YAML 里，脚本不写死章节数据；
    - 校验失败：错误信息写到 stderr，退出码 1；
    - 校验通过：逐章打印 9 行 `ok ...`，退出码 0。

验收标准 2：把第 7 章 filler 改为 ai 时，stderr 输出
`chapter7 filler must be program` 并以 1 退出。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = ROOT / "proposal_sections.yaml"

EXPECTED_CHAPTER_COUNT = 9
REQUIRED_SECTION_FIELDS = (
    "section_key",
    "filler",
    "word_limit",
    "required",
    "allowed_sources",
)
VALID_FILLERS = ("ai", "program", "fixed", "human")

# 九章固定的 filler（任务书：9 章结构固定）。第 7 章商务报价只能 program，
# AI 不参与 —— 校验失败时的报错串是验收标准 2 的判据。
EXPECTED_FILLERS: dict[int, str] = {
    1: "program",
    2: "ai",
    3: "ai",
    4: "ai",
    5: "ai",
    6: "fixed",
    7: "program",
    8: "program",
    9: "human",
}

CHAPTER7_ALLOWED_SOURCES = ("approved_quote_calculation",)
CHAPTER5_ALLOWED_SOURCES = ("resource_categories",)


class ProposalConfigError(Exception):
    """配置文件本身无法读取/解析。"""


def load_yaml(path: str | Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """读取 YAML 配置并返回 dict；文件缺失或不是映射时抛 ProposalConfigError。"""
    config_path = Path(path)
    if not config_path.is_file():
        raise ProposalConfigError(f"配置文件不存在: {config_path}")
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ProposalConfigError(f"YAML 解析失败: {exc}") from exc
    if not isinstance(data, dict):
        raise ProposalConfigError("配置顶层必须是映射（mapping）")
    return data


def _is_positive_int(value: Any) -> bool:
    # bool 是 int 的子类，必须排除 True/False
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def validate_chapters(config: Mapping[str, Any]) -> list[str]:
    """校验顶层 sections：必须正好 9 章，章节号 1..9 顺序排列且 section_key 唯一。"""
    errors: list[str] = []
    sections = config.get("sections")
    if not isinstance(sections, list):
        return ["sections 必须是列表"]
    if len(sections) != EXPECTED_CHAPTER_COUNT:
        errors.append(
            f"sections 必须正好 {EXPECTED_CHAPTER_COUNT} 章，实际 {len(sections)} 章"
        )

    seen_keys: set[str] = set()
    for index, section in enumerate(sections, start=1):
        if not isinstance(section, dict):
            errors.append(f"第 {index} 个 section 必须是映射")
            continue
        chapter = section.get("chapter", index)
        if chapter != index:
            errors.append(f"第 {index} 个 section 的 chapter 应为 {index}，实际 {chapter!r}")
        key = section.get("section_key")
        if isinstance(key, str) and key.strip():
            if key in seen_keys:
                errors.append(f"section_key 重复: {key}")
            seen_keys.add(key)
        else:
            errors.append(f"第 {index} 章缺少合法的 section_key")
        title = section.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append(f"第 {index} 章缺少标题 title")
    return errors


def validate_fields(
    section: Mapping[str, Any],
    data_sources: Iterable[str] | None = None,
) -> list[str]:
    """校验单章字段齐全且取值合法：word_limit、required、allowed_sources 等。"""
    errors: list[str] = []
    chapter = section.get("chapter", "?")
    prefix = f"chapter{chapter}"

    if not isinstance(section, Mapping):
        return [f"{prefix}: section 必须是映射"]

    for field in REQUIRED_SECTION_FIELDS:
        if field not in section:
            errors.append(f"{prefix} 缺少字段 {field}")

    section_key = section.get("section_key")
    if "section_key" in section and (
        not isinstance(section_key, str) or not section_key.strip()
    ):
        errors.append(f"{prefix} section_key 必须是非空字符串")

    if "word_limit" in section and not _is_positive_int(section.get("word_limit")):
        errors.append(
            f"{prefix} word_limit 必须是正整数，实际 {section.get('word_limit')!r}"
        )

    if "required" in section and not isinstance(section.get("required"), bool):
        errors.append(f"{prefix} required 必须是布尔值")

    if "allowed_sources" in section:
        sources = section.get("allowed_sources")
        if not isinstance(sources, list) or not sources:
            errors.append(f"{prefix} allowed_sources 必须是非空列表")
        else:
            bad_types = [s for s in sources if not isinstance(s, str) or not s.strip()]
            if bad_types:
                errors.append(f"{prefix} allowed_sources 必须全部是非空字符串")
            known = set(data_sources) if data_sources is not None else None
            if known is not None:
                unknown = [s for s in sources if isinstance(s, str) and s not in known]
                if unknown:
                    errors.append(
                        f"{prefix} allowed_sources 引用了未登记的数据源: {unknown}"
                    )
            if section.get("chapter") == 7 and tuple(sources) != CHAPTER7_ALLOWED_SOURCES:
                errors.append(
                    f"{prefix} allowed_sources 只能是 {list(CHAPTER7_ALLOWED_SOURCES)}"
                )
            if section.get("chapter") == 5 and tuple(sources) != CHAPTER5_ALLOWED_SOURCES:
                errors.append(
                    f"{prefix} allowed_sources 只能是 {list(CHAPTER5_ALLOWED_SOURCES)}"
                )

    return errors


def validate_filler(section: Mapping[str, Any]) -> list[str]:
    """校验 filler：四值枚举 + 九章固定 filler（第 7 章必须 program）。"""
    errors: list[str] = []
    if not isinstance(section, Mapping):
        return ["section 必须是映射"]

    chapter = section.get("chapter")
    filler = section.get("filler")
    if filler not in VALID_FILLERS:
        errors.append(
            f"chapter{chapter} filler 必须是 {list(VALID_FILLERS)} 之一，实际 {filler!r}"
        )
        return errors

    expected = EXPECTED_FILLERS.get(chapter) if isinstance(chapter, int) else None
    if expected is not None and filler != expected:
        if chapter == 7:
            errors.append(
                f"chapter7 filler must be program (got {filler!r})"
            )
        else:
            errors.append(
                f"chapter{chapter} filler must be {expected} (got {filler!r})"
            )
    return errors


def validate_config(config: Mapping[str, Any]) -> list[str]:
    """汇总全部校验（结构 + 字段 + filler）。"""
    errors: list[str] = []
    if not isinstance(config, Mapping):
        return ["配置顶层必须是映射"]

    data_sources = config.get("data_sources")
    if not isinstance(data_sources, Mapping) or not data_sources:
        errors.append("data_sources 必须是非空映射（数据源登记表）")
        known_sources: set[str] | None = None
    else:
        known_sources = set(data_sources.keys())

    errors.extend(validate_chapters(config))
    sections = config.get("sections")
    if isinstance(sections, list):
        for index, section in enumerate(sections, start=1):
            if not isinstance(section, Mapping):
                continue
            # 若 section 未显式写 chapter，按位置补齐供校验函数报错定位
            if "chapter" not in section:
                section = {**section, "chapter": index}
            errors.extend(validate_fields(section, known_sources))
            errors.extend(validate_filler(section))
    return errors


def _format_ok(section: Mapping[str, Any]) -> str:
    sources = ",".join(str(s) for s in section.get("allowed_sources", []))
    return (
        f"ok {section.get('chapter')} {section.get('section_key')} "
        f"filler={section.get('filler')} "
        f"word_limit={section.get('word_limit')} "
        f"required={section.get('required')} sources={sources}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验招商方案书九章结构配置")
    parser.add_argument(
        "config",
        nargs="?",
        default=str(DEFAULT_CONFIG_PATH),
        help="proposal_sections.yaml 路径（默认同目录）",
    )
    args = parser.parse_args(argv)

    try:
        config = load_yaml(args.config)
    except ProposalConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    errors = validate_config(config)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    sections = config["sections"]
    for section in sections:
        print(_format_ok(section))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
