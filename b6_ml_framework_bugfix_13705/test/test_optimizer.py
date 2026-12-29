"""TensorGraph 优化器与学习率调度的确定性测试。"""

from __future__ import annotations

import numpy as np
import pytest
from src import SGD, Tensor, lr_schedule


def test_lr_schedule_warmup_linear_values():
    """warmup 阶段 lr 严格线性：base_lr=0.1、warmup_steps=4 时第 1..4 步为 0.025/0.05/0.075/0.1。"""
    values = [
        lr_schedule(0.1, step, total_steps=10, warmup_steps=4)
        for step in (1, 2, 3, 4)
    ]
    np.testing.assert_allclose(values, [0.025, 0.05, 0.075, 0.1])


def test_lr_schedule_cosine_decay_values():
    """warmup 结束后按余弦退火：第 7 步（进度 0.5）恰好为 (base_lr+min_lr)/2。"""
    assert lr_schedule(0.1, 7, total_steps=10, warmup_steps=4) == pytest.approx(0.05)
    assert lr_schedule(0.1, 10, total_steps=10, warmup_steps=4) == pytest.approx(0.0)
    step5 = lr_schedule(0.1, 5, total_steps=10, warmup_steps=4)
    assert step5 == pytest.approx(0.5 * 0.1 * (1.0 + np.cos(np.pi * 1.0 / 6.0)))


def test_lr_schedule_respects_min_lr():
    """带 min_lr 时退火末端落在 min_lr，且 midpoint 为 (base_lr+min_lr)/2。"""
    assert lr_schedule(0.1, 5, total_steps=10, min_lr=0.01) == pytest.approx(0.055)
    assert lr_schedule(0.1, 10, total_steps=10, min_lr=0.01) == pytest.approx(0.01)


def test_lr_schedule_clamps_after_total_steps():
    """step > total_steps 时必须钳制在 min_lr，不能余弦回升。"""
    for step in (10, 11, 12, 50, 1000):
        assert lr_schedule(0.1, step, total_steps=10, warmup_steps=4, min_lr=0.02) == (
            pytest.approx(0.02)
        )


def test_lr_schedule_never_exceeds_base_lr():
    """全区间内学习率始终落在 [min_lr, base_lr]。"""
    for step in range(1, 31):
        value = lr_schedule(0.2, step, total_steps=12, warmup_steps=3, min_lr=0.01)
        assert 0.01 - 1e-12 <= value <= 0.2 + 1e-12


@pytest.mark.parametrize(
    ("base_lr", "step", "total_steps", "warmup_steps", "min_lr"),
    [
        (0.0, 1, 10, 0, 0.0),
        (-0.1, 1, 10, 0, 0.0),
        (0.1, 1, 0, 0, 0.0),
        (0.1, 1, 10, 10, 0.0),
        (0.1, 1, 10, -1, 0.0),
        (0.1, 1, 10, 0, -0.01),
        (0.1, 1, 10, 0, 0.2),
        (0.1, 0, 10, 0, 0.0),
        (0.1, -3, 10, 0, 0.0),
    ],
)
def test_lr_schedule_rejects_invalid_arguments(
    base_lr, step, total_steps, warmup_steps, min_lr
):
    """非法参数必须抛 ValueError（而不是静默返回数值或 ZeroDivisionError）。"""
    with pytest.raises(ValueError):
        lr_schedule(base_lr, step, total_steps, warmup_steps=warmup_steps, min_lr=min_lr)


def test_sgd_first_step_uses_schedule_lr_for_step_1():
    """首步必须用 lr_schedule(step=1) 更新参数：warmup=4 ⇒ lr=0.025，2.0 -> 1.975。"""
    param = Tensor([2.0], requires_grad=True)
    param.grad = np.array([1.0])
    opt = SGD([param], base_lr=0.1, total_steps=10, warmup_steps=4)

    opt.step()

    assert opt.step_count == 1
    assert opt.lr == pytest.approx(0.025)
    np.testing.assert_allclose(param.data, [1.975])


def test_sgd_second_step_uses_step_2_lr():
    """第二步用 lr_schedule(step=2)=0.05：2.0 -> 1.975 -> 1.925。"""
    param = Tensor([2.0], requires_grad=True)
    param.grad = np.array([1.0])
    opt = SGD([param], base_lr=0.1, total_steps=10, warmup_steps=4)

    opt.step()
    opt.step()

    assert opt.lr == pytest.approx(0.05)
    np.testing.assert_allclose(param.data, [1.925])


def test_sgd_momentum_and_weight_decay():
    """momentum=0.9、weight_decay=0.5 时两步更新值逐项可复算。"""
    param = Tensor([3.0], requires_grad=True)
    param.grad = np.array([1.0])
    opt = SGD(
        [param],
        base_lr=0.1,
        momentum=0.9,
        weight_decay=0.5,
        total_steps=10,
        warmup_steps=2,
    )

    opt.step()
    np.testing.assert_allclose(opt.lr, 0.05)
    np.testing.assert_allclose(param.data, [3.0 - 0.05 * 2.5])

    param.grad = np.array([1.0])
    opt.step()
    np.testing.assert_allclose(opt.lr, 0.1)
    first_effective_grad = 1.0 + 0.5 * 2.875
    velocity = 0.9 * 2.5 + first_effective_grad
    np.testing.assert_allclose(param.data, [2.875 - 0.1 * velocity])


def test_sgd_skips_params_without_grad():
    """requires_grad=False 或 grad 为 None 的参数必须原样跳过。"""
    frozen = Tensor([5.0], requires_grad=False)
    no_grad = Tensor([7.0], requires_grad=True)
    no_grad.grad = None
    trainable = Tensor([2.0], requires_grad=True)
    trainable.grad = np.array([1.0])

    opt = SGD([frozen, no_grad, trainable], base_lr=0.1, total_steps=10, warmup_steps=4)
    opt.step()

    np.testing.assert_allclose(frozen.data, [5.0])
    np.testing.assert_allclose(no_grad.data, [7.0])
    np.testing.assert_allclose(trainable.data, [1.975])


def test_sgd_training_loop_reduces_loss():
    """60 步 SGD 闭环训练：MSE 损失至少下降 50%。"""
    rng = np.random.default_rng(0)
    x_data = rng.normal(size=(16, 3))
    true_w = np.array([[1.5], [-2.0], [0.5]])
    target = x_data @ true_w + 0.25

    w = Tensor(rng.normal(size=(3, 1)), requires_grad=True)
    b = Tensor(np.zeros((1, 1)), requires_grad=True)
    opt = SGD([w, b], base_lr=0.1, total_steps=60, warmup_steps=5, min_lr=0.01)
    x = Tensor(x_data)
    t = Tensor(target)

    def compute_loss():
        diff = x @ w + b - t
        return (diff * diff).sum() * (1.0 / len(x_data))

    initial_loss = float(compute_loss().data)
    final_loss = initial_loss
    for _ in range(60):
        w.grad = np.zeros_like(w.data)
        b.grad = np.zeros_like(b.data)
        loss = compute_loss()
        loss.backward()
        opt.step()
        final_loss = float(loss.data)

    assert initial_loss > 0.0
    assert final_loss < 0.5 * initial_loss
