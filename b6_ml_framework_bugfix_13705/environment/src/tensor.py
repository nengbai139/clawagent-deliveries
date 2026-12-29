"""TensorGraph 核心张量：反向模式自动微分图的构建与运行期实现。"""

from __future__ import annotations

import numpy as np

from .autograd import backward, matmul_backward, relu_backward


def _unbroadcast(grad: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    """把广播过的梯度归约回原始操作数的形状。"""
    while grad.ndim > len(shape):
        grad = grad.sum(axis=0)
    for axis, size in enumerate(shape):
        if size == 1 and grad.shape[axis] != 1:
            grad = grad.sum(axis=axis, keepdims=True)
    return grad


def _accumulate(tensor: Tensor, grad: np.ndarray) -> None:
    """把梯度累加到 requires_grad 张量上（非 requires_grad 节点忽略）。"""
    if not tensor.requires_grad:
        return
    if tensor.grad is None:
        tensor.grad = np.zeros_like(tensor.data)
    tensor.grad = tensor.grad + grad


class Tensor:
    """带计算图的 float64 张量；requires_grad=True 时参与反向传播。"""

    def __init__(self, data, requires_grad: bool = False):
        """用数组数据构造张量，可标记是否需要梯度。"""
        self.data = np.asarray(data, dtype=np.float64)
        self.requires_grad = bool(requires_grad)
        self.grad = np.zeros_like(self.data) if self.requires_grad else None
        self._prev: tuple[Tensor, ...] = ()
        self._backward = lambda: None

    @property
    def shape(self) -> tuple[int, ...]:
        """返回张量形状。"""
        return self.data.shape

    def __add__(self, other) -> Tensor:
        """加法：广播由 _unbroadcast 在反向时还原。"""
        other = other if isinstance(other, Tensor) else Tensor(other)
        out = Tensor(
            self.data + other.data,
            requires_grad=self.requires_grad or other.requires_grad,
        )

        def _backward() -> None:
            _accumulate(self, _unbroadcast(out.grad, self.shape))
            _accumulate(other, _unbroadcast(out.grad, other.shape))

        out._prev = (self, other)
        out._backward = _backward
        return out

    def __radd__(self, other) -> Tensor:
        """右加法：other + self。"""
        return self + other

    def __sub__(self, other) -> Tensor:
        """减法：反向时梯度对第二个操作数取负。"""
        other = other if isinstance(other, Tensor) else Tensor(other)
        out = Tensor(
            self.data - other.data,
            requires_grad=self.requires_grad or other.requires_grad,
        )

        def _backward() -> None:
            _accumulate(self, _unbroadcast(out.grad, self.shape))
            _accumulate(other, _unbroadcast(-out.grad, other.shape))

        out._prev = (self, other)
        out._backward = _backward
        return out

    def __rsub__(self, other) -> Tensor:
        """右减法：other - self。"""
        other = other if isinstance(other, Tensor) else Tensor(other)
        return other - self

    def __mul__(self, other) -> Tensor:
        """逐元素乘法。"""
        other = other if isinstance(other, Tensor) else Tensor(other)
        out = Tensor(
            self.data * other.data,
            requires_grad=self.requires_grad or other.requires_grad,
        )

        def _backward() -> None:
            _accumulate(self, _unbroadcast(out.grad * other.data, self.shape))
            _accumulate(other, _unbroadcast(out.grad * self.data, other.shape))

        out._prev = (self, other)
        out._backward = _backward
        return out

    def __rmul__(self, other) -> Tensor:
        """右乘法：other * self。"""
        return self * other

    def __matmul__(self, other) -> Tensor:
        """矩阵乘法：C = A @ B，输入梯度交给 autograd.matmul_backward。"""
        return self.matmul(other)

    def matmul(self, other) -> Tensor:
        """矩阵乘法：C = A @ B，反向使用 matmul_backward 计算两侧梯度。"""
        other = other if isinstance(other, Tensor) else Tensor(other)
        out = Tensor(
            self.data @ other.data,
            requires_grad=self.requires_grad or other.requires_grad,
        )

        def _backward() -> None:
            grad_a, grad_b = matmul_backward(out.grad, self.data, other.data)
            _accumulate(self, grad_a)
            _accumulate(other, grad_b)

        out._prev = (self, other)
        out._backward = _backward
        return out

    def relu(self) -> Tensor:
        """ReLU 激活：y = max(x, 0)，输入梯度交给 autograd.relu_backward。"""
        out = Tensor(np.maximum(self.data, 0.0), requires_grad=self.requires_grad)

        def _backward() -> None:
            _accumulate(self, relu_backward(out.grad, self.data))

        out._prev = (self,)
        out._backward = _backward
        return out

    def sum(self) -> Tensor:
        """对全部元素求和，得到标量张量。"""
        out = Tensor(self.data.sum(), requires_grad=self.requires_grad)

        def _backward() -> None:
            _accumulate(self, np.broadcast_to(out.grad, self.shape).copy())

        out._prev = (self,)
        out._backward = _backward
        return out

    def backward(self, grad: np.ndarray | None = None) -> None:
        """对当前张量触发反向传播；非标量输出必须显式传入 grad。"""
        backward(self, grad)
