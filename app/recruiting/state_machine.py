"""候选人状态机（验收 2）：合法流转通过、非法流转被拒。

状态流转图：
    new --→ contacted --→ screening --→ interviewed --→ offered --→ hired
      │         │             │             │
      └─────────┴─────────────┴─────────────┴──→ rejected（任意状态都可拒）

「标记不合适」= rejected，必须填理由（验收 5）。
"""

from __future__ import annotations

# 合法的状态迁移表：from_state -> set(to_state)
TRANSITIONS: dict[str, set[str]] = {
    "new": {"contacted", "rejected"},
    "contacted": {"screening", "rejected"},
    "screening": {"interviewed", "rejected"},
    "interviewed": {"offered", "rejected"},
    "offered": {"hired", "rejected"},
    "hired": set(),  # 终态
    "rejected": set(),  # 终态
}

STATES = tuple(TRANSITIONS.keys())


def can_transition(current: str, target: str) -> bool:
    """判 current -> target 是否合法。未知状态一律拒。"""
    if current not in TRANSITIONS or target not in TRANSITIONS:
        return False
    return target in TRANSITIONS[current]


def assert_transition(current: str, target: str, reason: str | None = None) -> None:
    """执行一次流转；非法直接 raise。

    流转到 rejected 时 **必须带理由**（验收 5：「标记不合适」不填理由无法提交）。
    """
    if current == target:
        raise ValueError(f"状态未变：{current}")
    if not can_transition(current, target):
        raise ValueError(f"非法流转：{current} -> {target}")
    if target == "rejected" and not (reason and reason.strip()):
        raise ValueError("rejected 必须填理由（「标记不合适」不填理由无法提交）")
