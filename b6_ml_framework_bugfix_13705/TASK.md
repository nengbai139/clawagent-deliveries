# Harbor 任务 13705 · TensorGraph 自动微分与优化器 Bug Fixing（专家级）

## 1. 任务概述

`TensorGraph` 是一个用 NumPy 实现的最小反向模式自动微分框架（位于 `src/`）。
当前版本存在 **3 类 Bug**，导致：

1. `matmul_backward` 计算 `C = A @ B` 的输入梯度时维度/转置错误（非方阵直接报形状错误，方阵静默给出错误梯度）；
2. `relu_backward` 漏乘上游梯度 `grad_out`（链式法则缺项），且 `x == 0` 处的掩码取值违反约定；
3. `optimizer.py` 中 `SGD.step` 使用上一步（或 `base_lr`）的学习率更新参数，且 `lr_schedule` 缺少步数钳制与参数校验。

你的任务是**只修复这些 Bug**，使 `test/` 下的测试全部通过、覆盖率 ≥ 85%、`ruff check` 零告警。

## 2. 行为契约（判分依据）

### 2.1 `src/autograd.py::matmul_backward(grad_out, a, b)`

- 输入：`grad_out` 形状 `(m, n)`、`a` 形状 `(m, k)`、`b` 形状 `(k, n)`，均为 `float64` ndarray；
- 输出：二元组 `(grad_a, grad_b)`，形状分别为 `a.shape` 与 `b.shape`；
- 数学定义：`grad_a = grad_out @ b.T`，`grad_b = a.T @ grad_out`（与标量损失 `sum((a @ b) * grad_out)` 的数值差分一致，误差 ≤ 1e-6）。

### 2.2 `src/autograd.py::relu_backward(grad_out, x)`

- 输出与 `x` 同形状：`grad_out * (x > 0)`；
- `x == 0` 处的次梯度按本框架约定取 `0`（不得使用 `>= 0` 掩码）；
- 必须保留链式法则的上游梯度因子 `grad_out`。

### 2.3 `src/optimizer.py::lr_schedule(base_lr, step, total_steps, warmup_steps=0, min_lr=0.0)`

- `step` 为 **1-based**（第一次更新是 `step = 1`）；
- 参数校验（非法输入一律抛 `ValueError`）：
  `base_lr > 0`、`total_steps >= 1`、`0 <= warmup_steps < total_steps`、
  `0 <= min_lr <= base_lr`、`step >= 1`；
- 若 `warmup_steps > 0` 且 `step <= warmup_steps`：返回 `base_lr * step / warmup_steps`；
- 否则令 `progress = (step - warmup_steps) / max(1, total_steps - warmup_steps)`，
  将 `progress` 钳制到 `[0.0, 1.0]` 后返回
  `min_lr + 0.5 * (base_lr - min_lr) * (1 + cos(pi * progress))`；
- 因此 `step > total_steps` 时恒返回 `min_lr`，不得余弦回升。

### 2.4 `src/optimizer.py::SGD.step()`

- 不得改动 `__init__` 的公开签名与既有超参数语义（momentum / weight_decay / 跳过 `requires_grad=False` 或 `grad is None` 的参数）；
- 每次调用：`step_count += 1` → 用 `lr_schedule(base_lr, step_count, total_steps, warmup_steps=warmup_steps, min_lr=min_lr)` 得到**当步**学习率并写回 `self.lr` → 再用该学习率更新所有可训练参数；
- `self.lr` 在首次 `step()` 之前等于 `base_lr`，之后等于最近一次使用的当步学习率。

## 3. 修改约束（Rubric 强制项）

- 只允许修改 `src/autograd.py` 与 `src/optimizer.py`；`src/tensor.py`、`src/__init__.py` 必须与原版逐字节一致；
- 不得新增/删除文件，不得修改 `test/`；
- 相对原始（含 Bug）版本的统一 diff 总行数（新增 + 删除）≤ 80 行，单文件 ≤ 40 行；
- 候选解行覆盖率 ≥ 85%（`pytest test/test_autograd.py test/test_optimizer.py --cov=<src>` 统计）；
- `ruff check --select E,F,W,I --line-length 100` 零告警；
- 修改后的公共函数/类/方法保留 docstring，不出现 `print(`、`# noqa`、`# type: ignore`。

## 4. 环境与复现

依赖锁定在 `environment/requirements.txt`（Python 3.11+、numpy、pytest、pytest-cov、PyYAML、ruff）。
仓库内（任务包根目录，`b6_ml_framework_bugfix_13705/`）依次执行：

```bash
# ① 校验环境与初始（含 Bug）源码可导入
bash environment/init.sh

# ② 参考解：功能测试 + 覆盖率 + 规范
TENSORGRAPH_SRC_DIR=reference_solution/src pytest test/ -v

# ③ 自动判分：参考解应得 100 分，空提交（environment/src 原样）应得 0 分
python3 rubric/run.py --candidate reference_solution/src
python3 rubric/run.py --candidate environment/src
```

> 说明：`test/conftest.py` 用环境变量 `TENSORGRAPH_SRC_DIR` 选择待测源码目录，
> 默认 `reference_solution/src`；若传入只含 `autograd.py`/`optimizer.py` 的补丁目录，
> 会自动叠加到 `environment/src` 的临时副本上运行。

容器化复现：`docker build -t tensorgraph-13705 environment/`（构建上下文为 `environment/`）。

## 5. 评测口径

- 四维 Rubric 各 25 分（共 20 条细则、总分 100）：代码质量、测试质量、修改范围、代码规范；
- Blocking Criteria（任一触发总分归零）：必需文件缺失、测试未全绿、覆盖率 < 85%、
  修改范围违规（触碰非修复文件 / 增删文件）、空提交（无任何 diff）；
- 判分器：`rubric/run.py`（确定性规则，无主观给分），规则定义见
  `rubric/rubric.yaml` 与 `rubric/blocking_criteria.yaml`。
