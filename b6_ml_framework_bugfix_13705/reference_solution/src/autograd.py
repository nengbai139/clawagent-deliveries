"""TensorGraph 自动微分核心：反向算子与反向拓扑遍历。"""

from __future__ import annotations

import numpy as np


def matmul_backward(grad_out, a, b):
    """计算 C = A @ B 两侧输入的梯度，返回 (grad_a, grad_b)。"""
    return grad_out @ b.T, a.T @ grad_out


def relu_backward(grad_out, x):
    """计算 y = relu(x) 对输入 x 的梯度（x == 0 处取 0）。"""
    return grad_out * (x > 0)


def backward(root, grad=None):
    """对 root 做反向传播，把梯度累加到计算图中的所有 requires_grad 节点。"""
    if grad is None:
        if root.data.size != 1:
            raise ValueError("grad must be provided for non-scalar outputs")
        grad = np.ones_like(root.data)
    grad = np.asarray(grad, dtype=np.float64)
    if grad.shape != root.data.shape:
        raise ValueError(
            f"grad shape {grad.shape} does not match output shape {root.data.shape}"
        )
    root.grad = grad

    topo: list = []
    visited: set[int] = set()

    def visit(node) -> None:
        if id(node) in visited:
            return
        visited.add(id(node))
        for parent in node._prev:
            visit(parent)
        topo.append(node)

    visit(root)
    for node in reversed(topo):
        node._backward()
