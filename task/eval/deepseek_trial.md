# 主流强模型试做记录（订单 22619）

## 模型与调用信息

| 项 | 值 |
|---|---|
| 模型 | `deepseek-chat`（DeepSeek，公开 API） |
| 返回模型名 | `deepseek-chat`（见原始响应 `model` 字段） |
| 接口 | `https://api.deepseek.com/anthropic/v1/messages` |
| 调用时间（UTC） | `2026-12-23T03:26:33Z` |
| 请求参数 | `max_tokens=8000`, `temperature=0.2`，单轮 user message |
| 消息 ID | `5d3b6c4d-7970-4cfe-bad4-58867786085b` |
| token 用量 | input 1553 / output 2408 |
| stop_reason | `end_turn` |
| 原始响应 SHA-256 | `122b2b13b0911e5e295233dca7d8919c529547d428d5ee86dfd84b4ea9a2eac1` |

## 原始输出（未改写、未删减）

- 完整 API 响应 JSON：`eval/deepseek_trial_response.json`
- 模型输出正文（逐字提取自响应 `content[].text`）：`eval/deepseek_output.txt`
- 发送给模型的完整 prompt：`eval/deepseek_prompt.txt`
- 调用元数据：`eval/deepseek_trial_meta.json`
- 模型输出落盘的候选文件：`eval/deepseek_candidate/code/jit_cacheir.py`、`eval/deepseek_candidate/tests_candidate/test_bounds_regression.py`

模型输出与基线的最小 diff：

```diff
-    if offset < 0 or offset >= cache.buf_len:
+    if offset < 0 or offset >= cache.buf_len or offset + size > cache.buf_len:
         raise JitSecurityError(
-            ERR_OFFSET_INVALID,
-            f"offset {offset} out of range [0, {cache.buf_len})",
+            ERR_OUT_OF_BOUNDS,
+            f"store [{offset}, {offset + size}) out of range [0, {cache.buf_len})",
         )
```

## 判分明细

判分命令（在 `task/` 下执行）：

```bash
python rubric.py --candidate eval/deepseek_candidate --json > eval/deepseek_score.json
```

完整 JSON：`eval/deepseek_score.json`

| 维度 | 得分 / 满分 | checkpoint 结果 |
|---|---:|---|
| 代码质量 Code Quality | 30.0 / 30 | `CQ1_direct_bounds` PASS, `CQ2_jit_bounds` PASS, `CQ3_guard_checks_end_and_code` PASS, `CQ4_shared_guard_called` PASS |
| 测试质量 Test Quality | 25.0 / 25 | `TQ1_candidate_tests_present` PASS, `TQ2_tests_pass_on_candidate` PASS (7 passed), `TQ3_tests_fail_on_baseline` PASS (3 passed / 4 failed) |
| 修改范围 Change Scope | 25.0 / 25 | `CS1_minimal_diff` PASS, `CS2_allowed_paths_only` PASS |
| 代码规范 Code Style | 20.0 / 20 | `ST1_compiles` PASS, `ST2_public_api_typed_documented` PASS, `ST3_no_debug_markers` PASS, `ST4_line_length` PASS |
| **合计** | **100.0 / 100** | `blocked=false`, `final_score=100.0` |

隐藏判分测试（`tests/test_jit_cacheir.py`）在模型输出上的原始计数：
`{'passed': 7, 'failed': 0, 'errors': 0, 'skipped': 0}`。

模型自带回归测试计数：
- 在模型修复后代码上：`{'passed': 7, 'failed': 0, 'errors': 0, 'skipped': 0}`
- 在未修复基线上：`{'passed': 3, 'failed': 4, 'errors': 0, 'skipped': 0}`

## 对照解

| 解 | raw_total | blocked | final_score | 报告 |
|---|---:|---|---:|---|
| 参考解 `solution/patch.diff` | 100.0 | false | 100.0 | `eval/reference_score.json` |
| 扰动解 `eval/perturbed_candidate` | 45.0 | false | 45.0 | `eval/perturbed_score.json` |
| 半补丁 `eval/partial_fix_candidate` | 60.0 | true | 0.0 | `eval/partial_fix_score.json` |
