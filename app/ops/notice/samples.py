"""5 种通知类型各 1 组**虚构**输入样例（不涉及任何真实个人信息/企业信息）。

每组含 facts（系统填入的事实字段）与 model_fields（模型撰写的提示类与站内字段）。
脚本 scripts/run_notice_samples.py 与测试 tests/ops/test_notice_templates.py 共用，
保证「样例」只有一个来源、两处验证同一份数据。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SampleInput:
    template_key: str
    facts: dict[str, str]
    model_fields: dict[str, str]


FIVE_SAMPLES: tuple[SampleInput, ...] = (
    # ① 报名成功
    SampleInput(
        template_key="ops_notice_register_success",
        facts={
            "activity_name": "智能制造产业对接会（虚构）",
            "activity_time": "2026年12月20日 14:00",
            "activity_place": "A座3楼多功能厅（虚构）",
        },
        model_fields={
            "warm_tip": "请准时到场并携带名片",
            "title": "报名成功｜智能制造产业对接会",
            "body": "您已成功报名「智能制造产业对接会」，活动将于2026年12月20日14:00在A座3楼多功能厅举行，请提前15分钟签到入场。",
            "action_text": "查看详情",
        },
    ),
    # ② 候补转正
    SampleInput(
        template_key="ops_notice_waitlist_promotion",
        facts={
            "activity_name": "财税新政闭门沙龙（虚构）",
            "activity_time": "2026年12月22日 09:30",
            "activity_place": "B座会议中心2层（虚构）",
        },
        model_fields={
            "warm_tip": "候补席位已为您保留",
            "title": "候补转正通知｜财税新政闭门沙龙",
            "body": "您报名的「财税新政闭门沙龙」候补已转正，活动将于2026年12月22日09:30在B座会议中心2层举行，请准时出席。",
            "action_text": "查看详情",
        },
    ),
    # ③ 活动变更（变更内容由输入给出，不得推测原因）
    SampleInput(
        template_key="ops_notice_event_change",
        facts={
            "activity_name": "智能制造产业对接会（虚构）",
            "change_content": "时间调整为12月22日09:30，地点改为C座报告厅",
            # 以下两条是模型撰写 body 时的输入，属事实上下文（不进入订阅消息字段）
            "original_time": "2026年12月20日 14:00",
            "original_place": "A座3楼多功能厅（虚构）",
        },
        model_fields={
            "warm_tip": "给您带来不便敬请谅解",
            "title": "活动变更通知｜智能制造产业对接会",
            "body": "原定于2026年12月20日14:00在A座3楼多功能厅举行的「智能制造产业对接会」变更如下：时间调整为12月22日09:30，地点改为C座报告厅。给您带来不便，敬请谅解。",
            "action_text": "查看详情",
        },
    ),
    # ④ 开始提醒
    SampleInput(
        template_key="ops_notice_start_reminder",
        facts={
            "activity_name": "智能制造产业对接会（虚构）",
            "activity_time": "2026年12月20日 14:00",
            "activity_place": "A座3楼多功能厅（虚构）",
        },
        model_fields={
            "warm_tip": "活动即将开始，请就座",
            "title": "活动开始提醒｜智能制造产业对接会",
            "body": "您报名的「智能制造产业对接会」将于2026年12月20日14:00在A座3楼多功能厅开始，请提前入场签到。",
            "action_text": "查看详情",
        },
    ),
    # ⑤ 会后问卷
    SampleInput(
        template_key="ops_notice_post_survey",
        facts={
            "activity_name": "智能制造产业对接会（虚构）",
            "survey_status": "待填写",
        },
        model_fields={
            "warm_tip": "感谢您的参与与反馈",
            "title": "会后问卷｜智能制造产业对接会",
            "body": "感谢您参加「智能制造产业对接会」，诚邀您花2分钟填写会后问卷，您的反馈将帮助我们持续改进。",
            "action_text": "填写问卷",
        },
    ),
)
