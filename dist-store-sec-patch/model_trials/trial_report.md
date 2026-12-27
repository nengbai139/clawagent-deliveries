# 模型试做报告（Model Trials）

- 试做日期：2026-12-27
- 试做方式：在干净工作区（只含 `task/task.md`、`env/seed/seed.sql`、
  `env/docker-compose.yml`、`env/Dockerfile`、`env/requirements.txt` 与
  `env/app/{config,db,models}.py`，不含参考解、测试与 Rubric）中用
  Claude Code CLI (`2.1.326`) 调用 **DeepSeek（`deepseek-flash`）** 完成题目。
- 可复现脚本：`model_trials/run_trial.py`（`prepare` / `evaluate`）
- 原始输出：`model_trials/model_output.txt`
- 机器可读结果：`model_trials/trial_result.json`
- 模型产出代码快照：`model_trials/candidate_output/`

## 1. 试做汇总（模型 / 补丁摘要 / 判分 / 通过项 / 失败项）

| 模型 | 补丁摘要 | 判分 | 通过项 | 失败项 |
|---|---|---|---|---|
| DeepSeek (`deepseek-flash`) | 新建 `authz.py`（SHA-256 token 查找 + 401/403 默认拒绝）、`patch_validator.py`（body 4096B 上限 + 白名单/正则/注入模式）、`audit.py`（`request_id`/`user_id`/`action`/`result` 四字段）、`service.py`（鉴权→校验→节点授权→写库→审计的顺序管线）、`main.py`（`/healthz`、补丁/节点/审计端点）+ 50 个 pytest 用例 | **100 / 100**（未触发 Blocking Criteria） | 全部 14 条 Rubric 判据为「是」；50/50 自测通过；19/19 HTTP 契约冒烟检查通过 | 无 |

## 2. Rubric 分维度判分

| 维度 | 权重 | 得分 | 判据 | 判定 |
|---|---|---|---|---|
| 代码质量 | 30 | 30 | CQ-01 是 / CQ-02 是 / CQ-03 是 / CQ-04 是 | 通过 |
| 测试质量 | 30 | 30 | TQ-01 是 / TQ-02 是 / TQ-03 是 / TQ-04 是 | 通过 |
| 修改范围 | 20 | 20 | SC-01 是 / SC-02 是 / SC-03 是 | 通过 |
| 代码规范 | 20 | 20 | ST-01 是 / ST-02 是 / ST-03 是 | 通过 |
| **合计** | **100** | **100** | Blocking B1–B6 均未触发 | **Pass** |

- 候选自测：`50 passed`，`0 failed`，`0 errors`（`returncode = 0`）。
- 对照验收脚本（只用契约级 HTTP 行为，不依赖参考解内部接口）：
  `19/19` 项通过（`contract_smoke.all_ok = true`），包含无凭证 401、
  viewer 403、跨节点 403、合法 201 + 落库、审计四字段、空载荷 400、
  超长 body 413、SQL/Shell/路径穿越/节点注入 400、未知节点 404。
- 失败项：无。

## 3. 模型原始输出（摘要，全文见 `model_trials/model_output.txt`）

```text
Implemented the full secure patch control plane without modifying any base files.

Created files
- env/app/authz.py — SHA-256 API key resolution, Principal, scope/active/node authorization with default-deny 401/403 semantics.
- env/app/patch_validator.py — pure decode_patch_body (413 body_too_large) and validate_patch_payload with allowlist, regex limits, duplicate-node detection, control-char and injection-pattern rejection for notes.
- env/app/audit.py — resolve_request_id (validates X-Request-Id else UUID) and write_audit (validates fields/result, persists rows).
- env/app/service.py — ordered write pipeline: auth → scope → body/schema → node authorization → node existence → patch records → success audit; every attempt audited as success/denied/rejected.
- env/app/main.py — FastAPI factory (create_app) with /healthz, POST /api/storage/patches, GET /api/storage/nodes, GET /api/storage/audit, request-id echo and parameterized queries.
- env/app/tests/conftest.py, test_authz.py, test_patch_validator.py, test_audit.py, test_api.py — 50 tests covering all auth branches, validator boundary classes, audit rules, and HTTP flows.

Verification
python -m pytest env/app/tests -q → 50 passed, 1 warning (only a Starlette/httpx deprecation warning).
```

## 4. 复现命令

```bash
# 1) 准备干净工作区（不含参考解）
python model_trials/run_trial.py prepare --workspace /tmp/order22624-trial

# 2) 在 /tmp/order22624-trial 内调用模型（本机实测命令）
#    PATH=<venv>/bin:$PATH claude -p "$(cat model_trials/prompt.txt)" \
#      --permission-mode bypassPermissions --model deepseek-flash --output-format text

# 3) 按 Rubric 判分 + 契约冒烟检查
python model_trials/run_trial.py evaluate --workspace /tmp/order22624-trial \
  --model "DeepSeek (deepseek-flash)" --result-json model_trials/trial_result.json
```

> 运行环境（判分侧）：Linux x86_64，Python 3.12.3（venv），pytest 9.2.0，
> FastAPI 0.168.5，SQLAlchemy 2.1.10，Pydantic 2.14.4。
