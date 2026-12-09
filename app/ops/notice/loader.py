"""订阅消息与站内通知模板配置的加载与校验（feature_code=ops.copy.notice）。

配置来源：config/ops/notice_templates.yaml（模板定义与字段级字数约束）。
提示词来源：prompts/ops/copy_notice/v1.md（模型撰写规则）。

验收标准 1：模板通过加载器校验 —— `load_and_validate()` 会逐条校验：
feature_code、提示词文件存在、提示词与配置的字数约束一致、5 种通知类型齐全、
字段类型合法、max_len 不超过微信订阅消息各类型上限、事实字段来源标记合法等。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

# 仓库根目录（app/ops/notice/loader.py -> 上溯 3 级）
ROOT = Path(__file__).resolve().parents[3]

FEATURE_CODE = "ops.copy.notice"

# 微信订阅消息各字段类型的**平台固定**字数上限（加载器据此校验 yaml 里 max_len 不越界）
FIELD_TYPE_LIMITS = {
    "thing": 20,
    "time": 24,
    "phrase": 5,
    "character_string": 32,
}

# 站内通知各字段的**平台固定**字数上限（加载器据此校验 yaml 里的 in_site 约束不越界）
IN_SITE_LIMITS = {
    "title": 30,
    "body": 200,
    "action_text": 6,
}

# 5 种通知类型（通知类型值；label 见 yaml）
REQUIRED_NOTIFICATION_TYPES = {
    "register_success",   # 报名成功
    "waitlist_promotion",  # 候补转正
    "event_change",        # 活动变更
    "start_reminder",      # 开始提醒
    "post_survey",         # 会后问卷
}


@dataclass(frozen=True)
class FieldSpec:
    """订阅消息里的一个字段定义。"""

    key: str
    type: str  # thing / time / phrase / character_string
    label: str
    max_len: int
    source: str  # "model"（模型撰写）| "fact"（系统填入，逐字保留）


@dataclass(frozen=True)
class InSiteSpec:
    """站内通知字段级字数约束。"""

    title: int
    body: int
    action_text: int
    action_text_default: str


@dataclass(frozen=True)
class NoticeTypeSpec:
    """一种通知类型的定义。"""

    template_key: str
    label: str
    notification_type: str
    channels: tuple[str, ...]
    subscription_template_id: str
    fields: tuple[FieldSpec, ...]


@dataclass(frozen=True)
class NoticeTemplateConfig:
    """整份模板配置。"""

    feature_code: str
    prompt_template: str
    in_site: InSiteSpec
    notice_types: tuple[NoticeTypeSpec, ...]

    def by_template_key(self, key: str) -> NoticeTypeSpec:
        for t in self.notice_types:
            if t.template_key == key:
                return t
        raise KeyError(f"未定义的通知类型 template_key={key}")


@dataclass(frozen=True)
class ValidationIssue:
    path: str
    message: str


def load_config(path: str | Path) -> NoticeTemplateConfig:
    """把 yaml 解析成配置对象（不做语义校验，语义校验见 validate_config）。"""
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    if not isinstance(raw, dict):
        raise ValueError(f"配置不是 dict：{path}")

    in_site_raw = raw.get("in_site") or {}
    in_site = InSiteSpec(
        title=int(in_site_raw["title"]),
        body=int(in_site_raw["body"]),
        action_text=int(in_site_raw["action_text"]),
        action_text_default=str(in_site_raw.get("action_text_default", "查看详情")),
    )

    types: list[NoticeTypeSpec] = []
    for t in raw.get("notice_types") or []:
        fields = tuple(
            FieldSpec(
                key=f["key"],
                type=f["type"],
                label=f["label"],
                max_len=int(f["max_len"]),
                source=f["source"],
            )
            for f in t.get("subscription_fields") or []
        )
        types.append(
            NoticeTypeSpec(
                template_key=t["template_key"],
                label=t["label"],
                notification_type=t["notification_type"],
                channels=tuple(t.get("channels") or []),
                subscription_template_id=t["subscription_template_id"],
                fields=fields,
            )
        )

    return NoticeTemplateConfig(
        feature_code=str(raw.get("feature_code") or ""),
        prompt_template=str(raw.get("prompt_template") or ""),
        in_site=in_site,
        notice_types=tuple(types),
    )


def validate_config(config: NoticeTemplateConfig, prompt_path: str | Path) -> list[ValidationIssue]:
    """逐条校验配置；返回问题列表（空列表 == 通过）。"""
    issues: list[ValidationIssue] = []

    if config.feature_code != FEATURE_CODE:
        issues.append(
            ValidationIssue("feature_code", f"期望 {FEATURE_CODE}，实际 {config.feature_code!r}")
        )

    prompt = Path(prompt_path)
    if not prompt.exists():
        issues.append(ValidationIssue("prompt_template", f"提示词文件不存在：{prompt_path}"))
    else:
        text = prompt.read_text(encoding="utf-8")
        if FEATURE_CODE not in text:
            issues.append(
                ValidationIssue("prompt_template", f"提示词里缺少 feature_code={FEATURE_CODE}")
            )
        # 提示词里必须写明与配置一致的字数约束（避免两处悄悄分叉）
        for token in ("20 字", "30 字", "200 字", "6 字"):
            if token not in text:
                issues.append(
                    ValidationIssue("prompt_template", f"提示词里缺少字数约束「{token}」")
                )

    # 站内通知约束：yaml 里的业务约束不得超过平台固定上限（IN_SITE_LIMITS）
    for key, cap in IN_SITE_LIMITS.items():
        got = getattr(config.in_site, key)
        if got > cap:
            issues.append(
                ValidationIssue(f"in_site.{key}", f"{key} 上限超过平台固定上限 {cap}：{got}")
            )

    # 5 种通知类型齐全
    got_types = {t.notification_type for t in config.notice_types}
    missing = REQUIRED_NOTIFICATION_TYPES - got_types
    if missing:
        issues.append(ValidationIssue("notice_types", f"缺少通知类型：{sorted(missing)}"))
    extra = got_types - REQUIRED_NOTIFICATION_TYPES
    if extra:
        issues.append(ValidationIssue("notice_types", f"出现未定义的通知类型：{sorted(extra)}"))

    # 逐类型逐字段校验
    for t in config.notice_types:
        if not t.template_key:
            issues.append(ValidationIssue("notice_types.template_key", "template_key 为空"))
        if not t.subscription_template_id:
            issues.append(
                ValidationIssue(f"{t.template_key}.subscription_template_id", "模板编号为空")
            )
        if not t.fields:
            issues.append(ValidationIssue(f"{t.template_key}.fields", "订阅消息字段为空"))

        seen_keys: set[str] = set()
        fact_count = 0
        for f in t.fields:
            if f.key in seen_keys:
                issues.append(ValidationIssue(f"{t.template_key}.{f.key}", "字段 key 重复"))
            seen_keys.add(f.key)

            if f.type not in FIELD_TYPE_LIMITS:
                issues.append(
                    ValidationIssue(f"{t.template_key}.{f.key}", f"字段类型非法：{f.type!r}")
                )
                continue
            limit = FIELD_TYPE_LIMITS[f.type]
            if not (0 < f.max_len <= limit):
                issues.append(
                    ValidationIssue(
                        f"{t.template_key}.{f.key}",
                        f"max_len={f.max_len} 超出类型 {f.type} 上限 {limit}",
                    )
                )
            if f.source not in {"model", "fact"}:
                issues.append(
                    ValidationIssue(
                        f"{t.template_key}.{f.key}", f"source 非法：{f.source!r}"
                    )
                )
            if f.source == "fact":
                fact_count += 1
            if not f.label:
                issues.append(ValidationIssue(f"{t.template_key}.{f.key}", "label 为空"))

        if fact_count == 0:
            issues.append(
                ValidationIssue(f"{t.template_key}.fields", "缺少 source=fact 的事实字段（活动名称等应由系统填入）")
            )

    return issues


def load_and_validate(
    config_path: str | Path | None = None,
    prompt_path: str | Path | None = None,
) -> tuple[NoticeTemplateConfig, list[ValidationIssue]]:
    """加载并校验，返回 (config, issues)。"""
    config_path = config_path or ROOT / "config" / "ops" / "notice_templates.yaml"
    prompt_path = prompt_path or ROOT / "prompts" / "ops" / "copy_notice" / "v1.md"
    config = load_config(config_path)
    issues = validate_config(config, prompt_path)
    return config, issues
