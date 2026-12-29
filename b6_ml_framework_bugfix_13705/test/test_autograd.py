"""TensorGraph 自动微分反向算子的数值正确性测试。"""

from __future__ import annotations

import numpy as np
import pytest
from src import Tensor, matmul_backward, relu_backward


def _numeric_grad(fn, arr, eps=1e-6):
    """中心差分法计算 fn 对数组 arr 的数值梯度。"""
    grad = np.zeros_like(arr, dtype=np.float64)
    it = np.nditer(arr, flags=["multi_index"])
    while not it.finished:
        idx = it.multi_index
        original = arr[idx]
        plus = arr.copy()
        plus[idx] = original + eps
        minus = arr.copy()
        minus[idx] = original - eps
        grad[idx] = (fn(plus) - fn(minus)) / (2.0 * eps)
        arr[idx] = original
        it.iternext()
    return grad


def test_matmul_backward_gradients_match_numeric():
    """非方阵 A(2,3) @ B(3,4) 的解析梯度与数值差分逐元素误差 <= 1e-6。"""
    rng = np.random.default_rng(20261229)
    a = rng.normal(size=(2, 3))
    b = rng.normal(size=(3, 4))
    grad_out = rng.normal(size=(2, 4))

    grad_a, grad_b = matmul_backward(grad_out, a, b)
    expected_a = _numeric_grad(lambda aa: float(np.sum((aa @ b) * grad_out)), a.copy())
    expected_b = _numeric_grad(lambda bb: float(np.sum((a @ bb) * grad_out)), b.copy())

    assert grad_a.shape == a.shape
    assert grad_b.shape == b.shape
    np.testing.assert_allclose(grad_a, expected_a, atol=1e-6, rtol=1e-6)
    np.testing.assert_allclose(grad_b, expected_b, atol=1e-6, rtol=1e-6)


def test_matmul_backward_shapes_match_inputs():
    """matmul_backward 返回的 grad_a/grad_b 形状分别等于 a/b 的形状。"""
    a = np.arange(6.0).reshape(2, 3)
    b = np.arange(12.0).reshape(3, 4)
    grad_out = np.ones((2, 4))

    grad_a, grad_b = matmul_backward(grad_out, a, b)

    assert grad_a.shape == (2, 3)
    assert grad_b.shape == (3, 4)
    np.testing.assert_allclose(grad_b, a.T @ grad_out)


def test_matmul_backward_exact_values_for_square_matrices():
    """方阵下也能暴露转置错误：dA = G @ B^T，dB = A^T @ G。"""
    a = np.array([[1.0, 2.0], [3.0, 4.0]])
    b = np.array([[0.0, 1.0], [2.0, 3.0]])
    grad_out = np.array([[1.0, 0.0], [0.0, 1.0]])

    grad_a, grad_b = matmul_backward(grad_out, a, b)

    np.testing.assert_allclose(grad_a, grad_out @ b.T)
    np.testing.assert_allclose(grad_b, a.T @ grad_out)


def test_relu_backward_chain_rule():
    """relu_backward 必须乘上上游梯度 grad_out（链式法则）。"""
    x = np.array([-2.0, -0.5, 0.0, 0.5, 2.0])
    grad_out = np.array([1.0, 2.0, 3.0, 4.0, 5.0])

    grad_x = relu_backward(grad_out, x)

    np.testing.assert_allclose(grad_x, np.array([0.0, 0.0, 0.0, 4.0, 5.0]))


def test_relu_backward_zero_boundary_is_zero():
    """x == 0 处的次梯度按约定取 0，不得泄漏到正半轴。"""
    x = np.zeros((2, 2))
    grad_out = np.ones((2, 2))

    np.testing.assert_allclose(relu_backward(grad_out, x), np.zeros((2, 2)))


def test_relu_backward_matches_numeric():
    """relu_backward 与数值差分梯度一致。"""
    x = np.array([-1.5, -0.25, 0.75, 1.5])
    grad_out = np.array([2.0, -3.0, 4.0, 5.0])
    numeric = _numeric_grad(
        lambda arr: float(np.sum(np.maximum(arr, 0.0) * grad_out)), x.copy()
    )

    np.testing.assert_allclose(relu_backward(grad_out, x), numeric, atol=1e-6)


def test_mlp_backward_matches_numeric_finite_difference():
    """两层 MLP（matmul + add 广播 + relu）全部叶子梯度与有限差分误差 <= 1e-5。"""
    rng = np.random.default_rng(7)
    x_data = rng.normal(size=(3, 4))
    w1_data = rng.normal(size=(4, 5))
    b1_data = rng.normal(size=(1, 5))
    w2_data = rng.normal(size=(5, 2))
    b2_data = rng.normal(size=(1, 2))

    def forward_loss(x, w1, b1, w2, b2):
        hidden = np.maximum(x @ w1 + b1, 0.0)
        out = hidden @ w2 + b2
        return float(np.sum(out * out))

    x = Tensor(x_data)
    w1 = Tensor(w1_data, requires_grad=True)
    b1 = Tensor(b1_data, requires_grad=True)
    w2 = Tensor(w2_data, requires_grad=True)
    b2 = Tensor(b2_data, requires_grad=True)

    hidden = (x @ w1 + b1).relu()
    out = hidden @ w2 + b2
    loss = (out * out).sum()
    loss.backward()

    arrays = [x_data, w1_data, b1_data, w2_data, b2_data]
    for tensor, index in [(w1, 1), (b1, 2), (w2, 3), (b2, 4)]:
        expected = _numeric_grad(
            lambda arr, i=index: forward_loss(
                *(arrays[:i] + [arr] + arrays[i + 1 :])
            ),
            arrays[index].copy(),
        )
        np.testing.assert_allclose(tensor.grad, expected, atol=1e-5, rtol=1e-5)


def test_backward_rejects_non_scalar_without_grad():
    """非标量输出未提供 grad 时 backward 抛 ValueError。"""
    x = Tensor(np.ones((2, 2)), requires_grad=True)
    y = x.relu()
    with pytest.raises(ValueError):
        y.backward()


def test_tensor_ops_cover_public_api():
    """覆盖 __radd__/__rsub__/__rmul__/shape/backward 等公共 API 并校验梯度。"""
    x = Tensor([[1.0, -2.0]], requires_grad=True)
    assert x.shape == (1, 2)

    y = 3.0 - x
    z = 2.0 * x
    q = 1.0 + x
    (y + z + q).sum().backward()

    np.testing.assert_allclose(x.grad, np.full((1, 2), 2.0))

    a = Tensor([[4.0]], requires_grad=True)
    b = a * 2.0
    c = b - 1.0
    c.backward(np.ones_like(c.data))

    np.testing.assert_allclose(a.grad, np.full((1, 1), 2.0))
