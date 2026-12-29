# 模型试做报告 · deepseek-reasoner

- 模型标识：`deepseek-reasoner`（经 Anthropic 兼容接口 `POST /v1/messages`，`temperature=0`，`max_tokens=8192`）
- 试做日期：2026-12-29
- Token 用量：`input_tokens=1554`, `output_tokens=2259`, `thinking_tokens=1044`
- 原始记录：`model_attempts/raw/deepseek-reasoner_prompt.txt`（输入提示全文）、`model_attempts/raw/deepseek-reasoner_response.json`（接口原始响应）
- 判分原始记录：`model_attempts/deepseek-reasoner_grade.json`

## 1. 输入提示（完整）

```text
你是一名资深机器学习框架工程师。下面是一个最小反向模式自动微分框架 TensorGraph 的含 Bug 源码，请按要求修复全部 Bug。

【行为契约（判分依据）】
1. src/autograd.py::matmul_backward(grad_out, a, b)：返回 (grad_a, grad_b)，形状分别等于 a.shape、b.shape，数学定义 grad_a = grad_out @ b.T，grad_b = a.T @ grad_out。
2. src/autograd.py::relu_backward(grad_out, x)：返回 grad_out * (x > 0)，x == 0 处的次梯度取 0（不得用 >= 0 掩码），必须保留上游 grad_out 因子。
3. src/optimizer.py::lr_schedule(base_lr, step, total_steps, warmup_steps=0, min_lr=0.0)：step 为 1-based；非法参数抛 ValueError：base_lr>0、total_steps>=1、0<=warmup_steps<total_steps、0<=min_lr<=base_lr、step>=1；若 warmup_steps>0 且 step<=warmup_steps 返回 base_lr*step/warmup_steps；否则 progress=(step-warmup_steps)/max(1,total_steps-warmup_steps) 钳制到 [0,1]，返回 min_lr + 0.5*(base_lr-min_lr)*(1+cos(pi*progress))。
4. src/optimizer.py::SGD.step()：不得改公开签名与既有 momentum/weight_decay/跳过不可训练参数语义；每次调用 step_count += 1，先用 lr_schedule(base_lr, step_count, total_steps, warmup_steps=warmup_steps, min_lr=min_lr) 得到当步学习率并写回 self.lr，再用该学习率更新所有可训练参数；首次 step() 前 self.lr == base_lr。

【修改约束】
- 只修改 src/autograd.py 与 src/optimizer.py，不得改 src/tensor.py、src/__init__.py；
- 不得新增/删除文件，不得修改 test/；
- 相对原版的统一 diff 总行数（新增+删除）<= 80 行，单文件 <= 40 行；
- ruff check --select E,F,W,I --line-length 100 零告警；
- 公共函数/类/方法保留 docstring；不出现 print(、# noqa、# type: ignore；
- 行宽 <= 100 字符；候选源码行覆盖率 >= 85%。

=== 当前 src/autograd.py（含 Bug）===
"""TensorGraph 自动微分核心：反向算子与反向拓扑遍历。"""

from __future__ import annotations

import numpy as np


def matmul_backward(grad_out, a, b):
    """计算 C = A @ B 两侧输入的梯度，返回 (grad_a, grad_b)。"""
    return grad_out @ b, a.T @ grad_out


def relu_backward(grad_out, x):
    """计算 y = relu(x) 对输入 x 的梯度。"""
    return (x >= 0).astype(np.float64)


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

=== 当前 src/optimizer.py（含 Bug）===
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

只输出一个 JSON 对象，不要 markdown 代码围栏、不要额外解释，格式：
{"autograd.py": "<修复后的完整文件内容>", "optimizer.py": "<修复后的完整文件内容>"}
```

## 2. 模型输出代码（完整）

### `src/autograd.py`

```python
"""TensorGraph 自动微分核心：反向算子与反向拓扑遍历。"""

from __future__ import annotations

import numpy as np


def matmul_backward(grad_out, a, b):
    """计算 C = A @ B 两侧输入的梯度，返回 (grad_a, grad_b)。"""
    return grad_out @ b.T, a.T @ grad_out


def relu_backward(grad_out, x):
    """计算 y = relu(x) 对输入 x 的梯度。"""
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
```

### `src/optimizer.py`

```python
"""TensorGraph 优化器：学习率调度与带动量的 SGD。"""

from __future__ import annotations

import math

import numpy as np


def lr_schedule(base_lr, step, total_steps, warmup_steps=0, min_lr=0.0):
    """计算第 step 步（1-based）的学习率：线性 warmup + 余弦退火。"""
    if base_lr <= 0:
        raise ValueError("base_lr must be positive")
    if total_steps < 1:
        raise ValueError("total_steps must be at least 1")
    if warmup_steps < 0 or warmup_steps >= total_steps:
        raise ValueError("warmup_steps must satisfy 0 <= warmup_steps < total_steps")
    if min_lr < 0 or min_lr > base_lr:
        raise ValueError("min_lr must satisfy 0 <= min_lr <= base_lr")
    if step < 1:
        raise ValueError("step must be at least 1")
    if warmup_steps > 0 and step <= warmup_steps:
        return base_lr * step / warmup_steps
    progress = (step - warmup_steps) / max(1, total_steps - warmup_steps)
    progress = min(1.0, max(0.0, progress))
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
        self.lr = lr_schedule(
            self.base_lr,
            self.step_count,
            self.total_steps,
            warmup_steps=self.warmup_steps,
            min_lr=self.min_lr,
        )
        for index, param in enumerate(self.params):
            if not param.requires_grad or param.grad is None:
                continue
            grad = param.grad
            if self.weight_decay:
                grad = grad + self.weight_decay * param.data
            velocity = self._velocity[index]
            velocity[:] = self.momentum * velocity + grad
            param.data -= self.lr * velocity
```

## 3. Rubric 判分

候选目录（含完整 src 四文件，可直接复跑）：`model_attempts/candidates/deepseek-reasoner/`。

判分命令：

```bash
python3 rubric/run.py --candidate model_attempts/candidates/deepseek-reasoner
```

- 总分：**100 / 100**（raw_score=100）
- Blocking Criteria 命中：`[]`
- 测试：tests=28, failures=0, errors=0, skipped=0, line coverage=98.77%
- 改动行覆盖：15/15 = 1.0；diff 总行数=31（{'autograd.py': {'added': 2, 'removed': 2}, 'optimizer.py': {'added': 19, 'removed': 8}}）
- ruff：violations=0；AST：{'parse_ok': True, 'print_calls': [], 'noqa_hits': [], 'missing_docstrings': [], 'long_lines': [], 'api_complete': True}

| 维度 | 得分 | 满分 |
| --- | --- | --- |
| 代码质量（code_quality） | 25 | 25 |
| 测试质量（test_quality） | 25 | 25 |
| 修改范围（change_scope） | 25 | 25 |
| 代码规范（code_style） | 25 | 25 |

| 细则 | 维度 | 标题 | 结果 | 得分 | 证据（run.py detail） |
| --- | --- | --- | --- | --- | --- |
| CQ-01 | code_quality | 全部功能测试通过（test_autograd.py + test_optimizer.py） | 通过 | 5/5 | tests=28 failures=0 errors=0 |
| CQ-02 | code_quality | matmul_backward 非方阵梯度形状与数值差分一致 | 通过 | 5/5 | failed=[] |
| CQ-03 | code_quality | relu_backward 链式法则与 x==0 边界正确 | 通过 | 5/5 | failed=[] |
| CQ-04 | code_quality | lr_schedule 超步钳制与非法参数抛 ValueError | 通过 | 5/5 | failed=[] |
| CQ-05 | code_quality | SGD.step 使用当步（1-based）学习率更新参数 | 通过 | 5/5 | failed=[] |
| TQ-01 | test_quality | 测试用例数 >= 20 且 0 skipped | 通过 | 5/5 | tests=28 skipped=0 |
| TQ-02 | test_quality | 候选源码行覆盖率 >= 85% | 通过 | 5/5 | percent_covered=98.77 |
| TQ-03 | test_quality | 端到端 MLP 梯度与有限差分误差 <= 1e-5 | 通过 | 5/5 | failed=[] |
| TQ-04 | test_quality | SGD 60 步训练闭环损失下降 >= 50% | 通过 | 5/5 | failed=[] |
| TQ-05 | test_quality | diff 修改的代码行被执行覆盖率 >= 90% | 通过 | 5/5 | covered=15/15 ratio=1.00 uncovered=[] |
| CS-01 | change_scope | 仅修改允许文件（autograd.py / optimizer.py） | 通过 | 5/5 | changed_files=['autograd.py', 'optimizer.py'] |
| CS-02 | change_scope | 总 diff 行数（新增+删除）<= 80 | 通过 | 5/5 | total_diff_lines=31 |
| CS-03 | change_scope | 无新增/删除文件 | 通过 | 5/5 | added=[] removed=[] |
| CS-04 | change_scope | 公共 API 符号完整（含 SGD.step） | 通过 | 5/5 | api_found=['SGD', 'Tensor', 'backward', 'lr_schedule', 'matmul_backward', 'relu_backward'] |
| CS-05 | change_scope | 单文件 diff <= 40 行 | 通过 | 5/5 | per_file={'autograd.py': {'added': 2, 'removed': 2}, 'optimizer.py': {'added': 19, 'removed': 8}} |
| ST-01 | code_style | ruff check（E,F,W,I，行宽 100）零告警 | 通过 | 5/5 | violations=0 messages=[] |
| ST-02 | code_style | AST 可解析且无 print() 调用 | 通过 | 5/5 | parse_ok=True print_calls=[] |
| ST-03 | code_style | 无 # noqa / # type: ignore 注释 | 通过 | 5/5 | noqa_hits=[] |
| ST-04 | code_style | 公共函数/类/方法均有 docstring | 通过 | 5/5 | missing=[] |
| ST-05 | code_style | 所有源码行宽 <= 100 字符 | 通过 | 5/5 | long_lines=[] |

## 4. 失败项分析

- 20 条细则全部通过，无失败项；无 Blocking Criteria 命中。
- 观察：该模型正确识别了 `matmul_backward` 转置、`relu_backward` 链式法则与 0 边界、
  `lr_schedule` 钳制/校验、`SGD.step` 学习率更新顺序四处缺陷，且只改了允许的两个文件（31 行 diff）。
- 说明：本报告为一次真实 API 调用（非人工改写），失败项为空即为该次试做的真实结果。
