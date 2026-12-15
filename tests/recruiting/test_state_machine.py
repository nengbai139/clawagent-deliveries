"""验收 2：状态机合法流转通过、非法流转被拒，单测覆盖全部状态对。"""

import pytest

from app.recruiting.state_machine import STATES, TRANSITIONS, assert_transition, can_transition


def test_every_legal_transition_allowed():
    """全覆盖：from_state -> 表里列出的每个 to_state 都合法。"""
    for src, targets in TRANSITIONS.items():
        for tgt in targets:
            assert can_transition(src, tgt), f"{src} -> {tgt} 该合法"


def test_every_illegal_transition_rejected():
    """全覆盖：不在表里的状态对都非法（排除自环，自环单独测）。"""
    for src in STATES:
        for tgt in STATES:
            if tgt in TRANSITIONS[src] or src == tgt:
                continue
            assert not can_transition(src, tgt), f"{src} -> {tgt} 该非法"


@pytest.mark.parametrize("reason", ["", "   ", None])
def test_rejected_requires_reason(reason):
    """验收 5：「标记不合适」不填理由无法提交。"""
    with pytest.raises(ValueError):
        assert_transition("new", "rejected", reason)


def test_hired_is_terminal():
    assert TRANSITIONS["hired"] == set()


def test_same_state_rejected():
    with pytest.raises(ValueError):
        assert_transition("new", "new", "x")
