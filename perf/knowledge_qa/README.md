# 知识问答流式压测工具（订单 2974 · S4-PERF-004）

测量**知识问答**接口的三个指标：**首字时间（TTFT）**、**完整回答时间**、**拒答响应时间**，
在 10 / 20 / 30 三档并发下各跑 3 轮，判定 **首字时间 P95 是否严格小于 3000ms**。

交付说明（技术栈 / 快速开始 / 验收标准逐条对应 / 验证记录）见
[`docs/orders/2974.md`](../../docs/orders/2974.md)。

## 1. 前置与依赖版本

| 项 | 要求 / 实测版本 |
|---|---|
| Python | **3.11+**（本次实测 3.12.3） |
| 第三方依赖 | **无**——压测脚本与 mock 只用标准库（`urllib` / `threading` / `http.server` / `json`） |
| 外部服务 | mock 模式**不需要**任何外部服务；`real` 模式只需要测试环境问答接口可达 + 一个令牌 |
| 数据库 / Redis | 本工具**不连**数据库与 Redis |
| 验收测试 | pytest 9.2.0（`tests/perf/test_knowledge_qa_load_test.py`） |

## 2. 文件

| 文件 | 说明 |
|---|---|
| `knowledge_qa_questions.jsonl` | 100 条虚构问题：`question_id` / `question` / `expected_refusal` / `refusal_reason`；恰 20 条拒答、80 条应回答 |
| `knowledge_qa_load_test.py` | 压测入口：调度、SSE 解析、计时、错误分类、JSONL 明细、报告生成、`--summarize` 复算 |
| `knowledge_qa_mock.py` | 本地替身：替代 S3-KB 知识检索（返回虚构片段）+ 模拟测试模型网关的时延特征；仅标准库 |
| `knowledge_qa_metrics.jsonl` | 逐请求明细（900 行 = 3 档 × 3 轮 × 100 题） |
| `knowledge_qa_performance_report.md` | 三档结果报告 |

## 3. 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `QA_GATEWAY_URL` | 空 | 测试环境问答接口根地址；为空且 `QA_KB_MODE=mock` 时脚本在进程内起本地 mock |
| `QA_TOKEN` | 空 | 访问令牌，**只从环境变量读取**，脚本不落盘、不写进报告 |
| `QA_KB_MODE` | `real`（有网关）/ `mock` | `real` = 真实测试环境接口；`mock` = 本地替身 |
| `QA_TIMEOUT_MS` | `30000` | 单请求超时（毫秒） |
| `QA_CHAT_PATH` | `/api/v1/qa/chat` | 问答接口路径 |
| `QA_QUESTIONS` | 本目录题集 | mock 读取题集以判断哪些问题应拒答 |
| `QA_MOCK_FAULT` | `none` | 故障注入：`none`/`http500`/`timeout`/`drop_done`/`bad_json`/`truncate` |
| `QA_MOCK_LATENCY_SCALE` | `1.0` | mock 时延缩放（压测脚本逻辑不变） |

## 4. 接口契约（real / mock 同构）

```http
POST {QA_GATEWAY_URL}/api/v1/qa/chat
Authorization: Bearer <QA_TOKEN>
Content-Type: application/json

{"question_id": "q001", "question": "……", "stream": true, "site_id": "site-fict-001"}
```

响应为 `text/event-stream`，一行一个 JSON 事件：

```text
data: {"type":"meta","question_id":"q001"}
: ping                                   ← 心跳，客户端必须忽略
data: {"type":"token","text":"根据知识库"}   ← 首个非空文本 token ⇒ 记 TTFT
data: {"type":"citation","doc_id":"kb-fict-001","title":"……"}
data: {"type":"refusal","text":"……","reason_code":"out_of_scope"}
data: {"type":"done","finish_reason":"stop"|"refusal"}   ← 终止事件，缺失即协议错误
```

## 5. 怎么跑

### 5.1 mock 模式（本地可复跑，不依赖任何外部服务）

```bash
cd perf/knowledge_qa
python3 knowledge_qa_load_test.py \
    --questions knowledge_qa_questions.jsonl \
    --concurrency 10,20,30 --rounds 3 --seed 42 \
    --metrics knowledge_qa_metrics.jsonl \
    --report knowledge_qa_performance_report.md
```

### 5.2 接真实测试环境（S3-KB + 测试模型网关）

```bash
export QA_TOKEN='<测试环境令牌>'
export QA_GATEWAY_URL='https://qa.example.test'
export QA_KB_MODE=real
export QA_TIMEOUT_MS=30000
cd perf/knowledge_qa
python3 knowledge_qa_load_test.py \
    --questions knowledge_qa_questions.jsonl \
    --concurrency 10,20,30 --rounds 3 --seed 42 \
    --metrics knowledge_qa_metrics.jsonl \
    --report knowledge_qa_performance_report.md
```

### 5.3 复算汇总（与报告逐字段对照）

```bash
python3 knowledge_qa_load_test.py --summarize knowledge_qa_metrics.jsonl
```

## 6. 统计口径

* 单调时钟**自发送前**起表。
* **TTFT**：收到第一个**非空文本 token**（拒答正文的首个文本片段也算）。
* **完整回答时间**：收到终止事件（`type=done`）**且正文读到 EOF**。
* **拒答响应时间**：仅对「预期拒答且实际拒答」的请求计至正文读完。
* SSE 心跳（`: ping`）、`meta` / `citation` 事件、空帧都不算 token；UTF-8 跨包拼接后再判定。
* **分位数**：升序 nearest-rank，1-based 序号 `ceil(p×N)`（N=300 ⇒ P50 第 150、P95 第 285）。
* **阈值**：TTFT P95 **严格小于** 3000ms，等于 3000ms 判否；比较用未取整值。
* **错误**：非 2xx、超时、断流、协议错误（非法事件 / 缺终止事件）、拒答判定不符都算错误；
  错误**不自动重试、不借用别轮数据**；延迟分位数只计成功响应，报告同时列出有效样本 / 计划样本。
* 样本缺失 ⇒ 结论为「无法判定」，不得宣称达标。

## 7. 结果说明（本次归档结果）

归档的 `knowledge_qa_metrics.jsonl` 与 `knowledge_qa_performance_report.md` 是
**mock 模式**下跑出来的（交付环境没有测试模型网关的访问凭据；报告第 4 行已标注 `mock`）。
mock 用虚构知识片段 + 稳定伪随机时延（首字延迟 0.25–1.2s、token 间隔约 5–14ms、预填充期间发 `: ping` 心跳）
模拟网关行为，**不替代**知识检索与模型网关的真实实现。

| 并发档 | 计划 | 有效 | 错误率 | 首字 P50 (ms) | 首字 P95 (ms) | 完整回答 P50 (ms) | 完整回答 P95 (ms) | 拒答 P50 (ms) | 拒答 P95 (ms) | 首字 P95 < 3000ms |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 300 | 300 | 0.00% | 715.0 | 1124.5 | 971.1 | 1405.1 | 533.1 | 1116.0 | 是 |
| 20 | 300 | 300 | 0.00% | 707.3 | 1109.6 | 958.4 | 1404.2 | 533.5 | 1043.4 | 是 |
| 30 | 300 | 300 | 0.00% | 710.5 | 1119.2 | 952.6 | 1405.8 | 539.3 | 1053.8 | 是 |

**总体判定：通过**（三档首字 P95 均严格小于 3000ms，900/900 请求有效、0 错误）。
这些数字代表**本地替身的时延特征**，不等于真实网关的 SLA；接入真实网关后用同一条命令重跑即可得真实数字。

## 8. 故障排查

| 现象 | 处理 |
|---|---|
| `QA_KB_MODE=real 时必须设置 QA_GATEWAY_URL` | 补 `QA_GATEWAY_URL`，或改用 `QA_KB_MODE=mock` |
| 大量 `timeout` | 调大 `QA_TIMEOUT_MS`；确认网关未限流 |
| 大量 `protocol_error` | 网关 SSE 契约可能变了：先 `curl -N` 看一眼事件序列，确认有 `type=done` |
| `refusal_mismatch` | 题集标记与网关实际拒答口径不一致，需要对齐拒答判定规则 |
| 端口占用 | mock 默认随机端口；也可 `python3 knowledge_qa_mock.py --port 8931` 手工起 |

## 9. 不在本工具范围内

* 不做知识库检索质量评测、不做答案质量打分；
* 不改任何业务接口；S3-KB 未合入时用本地 mock 顶替检索接口；
* 不做生产环境压测，只针对测试环境 / 本地替身。
