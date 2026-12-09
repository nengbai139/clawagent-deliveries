"""订单 2445 · 订阅消息与站内通知：字段级字数约束（feature_code=ops.copy.notice）。

覆盖验收标准 1~4 与正文规则「无金额计算 / L2 草稿」。
所有样例均为虚构数据（app/ops/notice/samples.py）。
"""

from __future__ import annotations

import pytest

from app.ops.notice.checker import (
    check_lengths,
    find_amount_patterns,
    find_reason_markers,
)
from app.ops.notice.composer import (
    NoticeValidationError,
    compare_fact_fields,
    compose_notice,
)
from app.ops.notice.loader import load_and_validate
from app.ops.notice.samples import FIVE_SAMPLES


@pytest.fixture(scope="module")
def config_and_issues():
    return load_and_validate()


@pytest.fixture(scope="module")
def config(config_and_issues):
    config, issues = config_and_issues
    assert issues == [], f"配置应先通过加载器校验，实际有 {len(issues)} 个问题：{issues}"
    return config


def _composed(config, sample):
    return compose_notice(config, sample.template_key, sample.facts, sample.model_fields)


# ---- 验收标准 1 -----------------------------------------------------------
def test_template_passes_loader_validation(config_and_issues):
    """模板通过加载器校验（0 个问题）。"""
    config, issues = config_and_issues
    assert config.feature_code == "ops.copy.notice"
    assert issues == []
    # 5 种通知类型齐全
    got = {t.notification_type for t in config.notice_types}
    assert got == {
        "register_success",
        "waitlist_promotion",
        "event_change",
        "start_reminder",
        "post_survey",
    }


# ---- 验收标准 2 -----------------------------------------------------------
def test_all_samples_thing_within_20_and_action_text_within_6(config):
    """5 组样例：每个 thing 字段 ≤20 字、action_text ≤6 字（检查器输出）。"""
    for sample in FIVE_SAMPLES:
        notice = _composed(config, sample)
        report = check_lengths(notice, config)
        assert report.checks, "检查器应产出检查项"
        for c in report.checks:
            if c.kind == "subscription" and c.field_type == "thing":
                assert c.length <= 20, f"{sample.template_key}.{c.key}={c.length}字 超过 20"
            if c.kind == "in_site" and c.key == "action_text":
                assert c.length <= 6, f"{sample.template_key}.action_text={c.length}字 超过 6"
        assert report.ok


# ---- 验收标准 3 -----------------------------------------------------------
def test_fact_fields_match_input_verbatim(config):
    """样例输出中事实字段的值与系统输入逐字一致。"""
    for sample in FIVE_SAMPLES:
        notice = _composed(config, sample)
        for cmp in compare_fact_fields(notice, sample.facts):
            assert cmp.matches, (
                f"{sample.template_key}.{cmp.key} 不一致："
                f"输入={cmp.input_value!r} 输出={cmp.output_value!r}"
            )


# ---- 验收标准 4 -----------------------------------------------------------
def test_event_change_contains_no_extra_reason(config):
    """活动变更样例中未出现输入里没有的变更原因。"""
    sample = next(s for s in FIVE_SAMPLES if s.template_key == "ops_notice_event_change")
    notice = _composed(config, sample)
    # 变更内容（输入）必须原样出现在正文里
    assert sample.facts["change_content"] in notice.body
    # 不得出现推测原因标记
    markers = find_reason_markers(notice.body)
    assert markers == [], f"正文里出现推测原因标记：{markers}"


# ---- 正文规则：无金额计算 --------------------------------------------------
def test_no_amount_calculation_in_samples(config):
    """任何样例都不得出现费用/金额计算（AI 不计算金额）。"""
    for sample in FIVE_SAMPLES:
        notice = _composed(config, sample)
        hits = find_amount_patterns(notice.title + notice.body + notice.action_text)
        assert hits == [], f"{sample.template_key} 出现金额/费用片段：{hits}"


# ---- 约束是可执行的（fail-closed）-----------------------------------------
def test_overlength_thing_field_is_rejected(config):
    """thing 字段超 20 字 ⇒ 组装必须抛异常（fail-closed）。"""
    sample = FIVE_SAMPLES[0]
    bad = dict(sample.model_fields, warm_tip="这是一条超过二十个字的温馨提示文案用来验证约束会被拒绝执行")
    with pytest.raises(NoticeValidationError) as exc:
        compose_notice(config, sample.template_key, sample.facts, bad)
    assert "字数超限" in str(exc.value)


def test_overlength_action_text_is_rejected(config):
    """action_text 超 6 字 ⇒ 组装必须抛异常。"""
    sample = FIVE_SAMPLES[0]
    bad = dict(sample.model_fields, action_text="点击这里查看活动详情")
    with pytest.raises(NoticeValidationError) as exc:
        compose_notice(config, sample.template_key, sample.facts, bad)
    assert "字数超限" in str(exc.value)


def test_overlength_title_and_body_are_rejected(config):
    """title 超 30 字 / body 超 200 字 ⇒ 组装必须抛异常。"""
    sample = FIVE_SAMPLES[0]
    bad = dict(sample.model_fields, title="这是一个超过三十个字的站内通知标题用来验证字数约束会被拒绝执行到位")
    with pytest.raises(NoticeValidationError):
        compose_notice(config, sample.template_key, sample.facts, bad)

    bad = dict(sample.model_fields, body="长" * 201)
    with pytest.raises(NoticeValidationError):
        compose_notice(config, sample.template_key, sample.facts, bad)


def test_missing_fact_field_is_rejected(config):
    """事实字段缺失 ⇒ 组装必须抛异常（不能拿模型编）。"""
    sample = FIVE_SAMPLES[0]
    facts = dict(sample.facts)
    del facts["activity_name"]
    with pytest.raises(NoticeValidationError):
        compose_notice(config, sample.template_key, facts, sample.model_fields)


def test_amount_in_body_is_rejected(config):
    """body 里出现金额数字 ⇒ 组装必须抛异常。"""
    sample = FIVE_SAMPLES[0]
    bad = dict(sample.model_fields, body="报名费 ¥100 元，请到场缴纳。")
    with pytest.raises(NoticeValidationError) as exc:
        compose_notice(config, sample.template_key, sample.facts, bad)
    assert "金额" in str(exc.value)


# ---- L2 草稿入库（SQLAlchemy 2 声明式 + 迁移链建表）-----------------------
def test_notice_draft_persists_with_draft_status(engine):
    """组装结果可落库为 L2 草稿（status=draft），且本单不会推到 pushed。"""
    from sqlalchemy.orm import Session

    from app.ops.notice.models import NoticeDraft, STATUS_DRAFT

    config, _ = load_and_validate()
    sample = FIVE_SAMPLES[0]
    notice = _composed(config, sample)

    draft = NoticeDraft(
        org_id="org-fake-001",
        site_id=None,
        feature_code="ops.copy.notice",
        template_key=notice.template_key,
        notification_type=notice.notification_type,
        channel=notice.channels[0],
        subscription_template_id=notice.subscription_template_id,
        title=notice.title,
        body=notice.body,
        action_text=notice.action_text,
        subscription_fields_json=str(
            [(f.key, f.value) for f in notice.subscription_fields]
        ),
        fact_fields_json=str(sample.facts),
        status=STATUS_DRAFT,
        created_by="test",
    )
    with Session(engine) as session:
        session.add(draft)
        session.commit()
        got = session.get(NoticeDraft, draft.id)
        assert got is not None
        assert got.status == "draft"
        assert got.deleted_at is None
        # 清理，保证用例在共享库上可重复跑
        session.delete(got)
        session.commit()
