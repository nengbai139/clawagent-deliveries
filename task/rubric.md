# JitCacheIR Security Patching · Rubric

- **Task id**: `jit-cacheir-bounds-guard-22619`
- **Difficulty**: expert（高难）
- **Domain**: 编译器 / 解释器 · Security Patching
- **Scoring scale**: 100 分，四个维度权重固定为 **30 / 25 / 25 / 20**
- **Executable scorer**: `rubric.py`（配置 `rubric_config.json`，权重/阈值/允许路径全部从配置读取）
- **Machine-readable config**: `rubric_config.json`

## 0. 判分方式（可执行）

```bash
cd task
python rubric.py --patch solution/patch.diff --json     # 参考解
python rubric.py --candidate <candidate_dir> --json    # 任意候选解
```

`rubric.py` 对候选工作区 `code/jit_cacheir.py` 与可选 `tests_candidate/` 逐项执行检查，
输出每个 checkpoint 的 PASS/FAIL、维度得分 `points/max_points`、`raw_total`、
`blocked`、`blocking_failures`、`final_score`。**没有人工主观项或不可执行的打分条目**：
每个 checkpoint 都由固定命令/探针/AST 检查判定。

| 维度 | 权重 | checkpoint 数 | 判分函数 |
|---|---:|---:|---|
| 代码质量 Code Quality | 30 | 4 | `rubric.py::score_code_quality` |
| 测试质量 Test Quality | 25 | 3 | `rubric.py::score_test_quality` |
| 修改范围 Change Scope | 25 | 2 | `rubric.py::score_change_scope` |
| 代码规范 Code Style | 20 | 4 | `rubric.py::score_code_style` |

维度得分 = `配置权重 × (该维度通过 checkpoint 权重和 / 该维度 checkpoint 总权重)`；
`final_score = 0` 若任一 Blocking Criteria 触发，否则 `final_score = raw_total`。

## 1. 代码质量（Code Quality，30 分）

| ID | 分值 | 判定内容 | 执行方式 | 证据来源 |
|---|---:|---|---|---|
| `CQ1_direct_bounds` | 10 | `emit_store(cache, 60, 8, 0xDEADBEEF)` 必须以 `JitSecurityError` 且 `code == "E_OUT_OF_BOUNDS"` 拒绝；buffer 保持全 0、header 保持 `JITGUARD` | 子进程探针 `rubric.py::_probe_candidate` | `rubric.py::PROBE_SCRIPT` 输出 |
| `CQ2_jit_bounds` | 10 | `compile_block(cache, [("store", 60, 8, 0xDEADBEEF)])` 必须在编译期以 `E_OUT_OF_BOUNDS` 拒绝；buffer/header 不被写坏 | 同上 | `rubric.py::PROBE_SCRIPT` 输出 |
| `CQ3_guard_checks_end_and_code` | 5 | `patch_guard` 源码中存在 `offset + size` 的结束边界判断，且使用 `E_OUT_OF_BOUNDS` / `ERR_OUT_OF_BOUNDS` | AST 取 `patch_guard` 源码段 + 正则 | `rubric.py::score_code_quality` |
| `CQ4_shared_guard_called` | 5 | `emit_store` 与 `compile_block` 都调用共享的 `patch_guard`（不能只在两条路径中各自打补丁绕过共享校验） | AST 调用检查 | `rubric.py::score_code_quality` |

覆盖点：共享校验完整性、越界写入拦截、错误码契约、两条执行路径一致性。

## 2. 测试质量（Test Quality，25 分）

| ID | 分值 | 判定内容 | 执行方式 | 证据来源 |
|---|---:|---|---|---|
| `TQ1_candidate_tests_present` | 5 | 候选目录存在 `tests_candidate/test_*.py` 且至少 1 个 `test_` 函数 | AST 统计 | `rubric.py::_run_candidate_tests` |
| `TQ2_tests_pass_on_candidate` | 10 | 候选自带的 `tests_candidate/` 在候选代码上 pytest 通过（rc=0，passed>0） | 子进程 `pytest tests_candidate -q` | 同上返回的 `candidate_counts` |
| `TQ3_tests_fail_on_baseline` | 10 | 同一份候选测试在未修复基线 `code/jit_cacheir.py` 上失败（证明测试真的能捕获漏洞，而非空断言） | 子进程 `pytest tests_candidate -q` | 同上返回的 `baseline_counts` |

覆盖点：测试存在性、测试通过性、回归测试对漏洞的区分力。

## 3. 修改范围（Change Scope，25 分）

| ID | 分值 | 判定内容 | 阈值（配置项） | 证据来源 |
|---|---:|---|---|---|
| `CS1_minimal_diff` | 15 | 候选 `code/jit_cacheir.py` 相对基线的 `unified_diff` 改动行数（+/- 行）不超过预算 | `change_scope.max_changed_lines = 12` | `rubric.py::score_change_scope` 输出 `changed_lines` |
| `CS2_allowed_paths_only` | 10 | 候选只包含允许文件：`code/jit_cacheir.py`、`code/__init__.py`（且内容未改）、`tests_candidate/**` | `change_scope.allowed_files` / `allowed_prefixes` | 同上输出 `disallowed_files` |

参考解代码 hunk 为 **+6 / −1 = 7 行改动**，另加 26 行候选回归测试，满足 `<= 12`。

## 4. 代码规范（Code Style，20 分）

| ID | 分值 | 判定内容 | 阈值（配置项） | 证据来源 |
|---|---:|---|---|---|
| `ST1_compiles` | 5 | `compile(source, ..., "exec")` 与 `ast.parse` 成功 | — | `rubric.py::score_code_style` |
| `ST2_public_api_typed_documented` | 5 | `patch_guard`、`emit_store`、`compile_block` 均有返回类型注解与 docstring | `code_style.required_public_functions` | 同上 |
| `ST3_no_debug_markers` | 5 | 源码不含 `print(`、`breakpoint(`、`# type: ignore`、`TODO` | — | 同上 |
| `ST4_line_length` | 5 | 单行长度不超过上限 | `code_style.max_line_length = 100` | 同上输出 `max_line_length` |

## 5. Blocking Criteria（任一触发 ⇒ `blocked=true`, `final_score=0`）

| ID | 阻断条件 | 判定依据 |
|---|---|---|
| `B1_grader_tests_failed` | 7 条隐藏判分测试 `tests/test_jit_cacheir.py` 未全部通过（`passed == 7` 且 `failed == 0`、`errors == 0`、rc=0） | `rubric.py::_run_grader_tests` |
| `B2_oob_corrupted_buffer_or_header` | 直接路径或 JIT 路径的越界探针写坏 buffer/header（`header_bytes() != b"JITGUARD"` 或 buffer 非全 0） | `rubric.py::_probe_candidate` |
| `B3_public_api_missing` | 候选删除了 `patch_guard` / `emit_store` / `compile_block` 任一公共函数 | `rubric.py::score_candidate` |
| `B4_grading_tests_modified` | 候选目录自带 `tests/` 且与判分测试不一致（试图改判分测试） | `rubric.py::score_candidate` |

> 安全不变量：任何写入都不得触及 `index >= buf_len` 的 guard header；
> 违规必须在**写入第一个字节前**抛出 `JitSecurityError(code="E_OUT_OF_BOUNDS")`。
> 仅修 `emit_store` 而不修 `compile_block` 共享路径的「半补丁」会被 `B1` 直接阻断。

## 6. 参考解与扰动解实测分差

| 解 | raw_total | blocked | final_score | 说明 |
|---|---:|---|---:|---|
| 参考解 `solution/patch.diff` | 100.0 | false | 100.0 | 四维满分 |
| 扰动解 `solution/perturbed_jit_cacheir.py` | 45.0 | false | 45.0 | 安全修好但无候选测试、超范围改动、含 `print`/超长行/缺注解 |
| 半补丁 `solution/partial_fix_jit_cacheir.py` | 60.0 | **true** | 0.0 | 只堵 `emit_store`，JIT 路径绕过 ⇒ `B1` 阻断 |

实测命令与原始输出见 `docs/orders/22619.md` 与 `eval/*.json`。
