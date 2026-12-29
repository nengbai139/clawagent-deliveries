"""TensorGraph 优化器：学习率调度与带动量的 SGD。"""

from __future__ import annotations

import math

import numpy as np


def lr_schedule(base_lr, step, total_steps, warmup_steps=0, min_lr=0.0):
    """计算第 step 步（1-based）的学习率：线性 warmup + 余弦退火。"""
    if warmup_steps > 0 and step <= warmup_steps:
        return base_lr * step / warmup_steps
    progress = (step - warmup_steps) / (total_steps - warmup_steps)
    return min_lr + 0.5 * (base_lr - min_lr) * (1.0 + math.cos(math.pi * progress))


class SGD:
    """带动量与可选 L2 权重衰减的 SGD 优化器。"""

    def __init__(
        self,
        params,
        base_lr=0.1,
        momentum=0.0,
        weight_decay=0.0,
        total_steps=1,
        warmup_steps=0,
        min_lr=0.0,
    ):
        """保存参数列表与超参数；速度缓冲按参数形状初始化为 0。"""
        self.params = list(params)
        self.base_lr = float(base_lr)
        self.momentum = float(momentum)
        self.weight_decay = float(weight_decay)
        self.total_steps = int(total_steps)
        self.warmup_steps = int(warmup_steps)
        self.min_lr = float(min_lr)
        self.step_count = 0
        self.lr = self.base_lr
        self._velocity = [np.zeros_like(p.data) for p in self.params]

    def step(self):
        """执行一步参数更新。"""
        self.step_count += 1
        for index, param in enumerate(self.params):
            if not param.requires_grad or param.grad is None:
                continue
            grad = param.grad
            if self.weight_decay:
                grad = grad + self.weight_decay * param.data
            velocity = self._velocity[index]
            velocity[:] = self.momentum * velocity + grad
            param.data -= self.lr * velocity
        self.lr = lr_schedule(
            self.base_lr,
            self.step_count,
            self.total_steps,
            warmup_steps=self.warmup_steps,
            min_lr=self.min_lr,
        )
