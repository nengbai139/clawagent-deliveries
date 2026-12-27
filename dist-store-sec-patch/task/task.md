# 题目：分布式存储控制面 · 安全补丁校验与审计留痕

- **题目 ID**：`DIST-STORAGE-SECPATCH-001`
- **领域**：分布式存储 / Security Patching
- **难度**：专家（Expert）
- **建议时长**：90–120 分钟
- **形态**：Harbor 风格（task / env / solution / rubric / model_trials）

## 1. 背景（虚构场景）

某分布式对象存储集群有一个补丁控制面 API，运维人员通过它把安全补丁下发到
存储节点。当前实现（`env/app/`，参考解所在目录）存在安全缺陷：写接口在鉴权前
就落库、补丁请求体没有边界校验、注入载荷可直达数据库、被拒绝的写请求不留审计。

你的任务是**在不引入外部网络、真实凭证或生产数据**的前提下，补齐这条写路径的
安全控制逻辑，使其满足下面的契约。所有数据均为合成种子数据（`env/seed/seed.sql`）。

## 2. 目标与功能契约

### 2.1 认证与授权（`authz.py`）

- API key 通过 `Authorization: Bearer <token>` 或 `X-API-Key: <token>` 传入；
  数据库 `users.api_key_hash` 只存 SHA-256 摘要，禁止明文比较/存储。
- 判定顺序（**拒绝默认**）：
  1. 缺/错 token → `401`，错误码 `unauthorized`；
  2. 账号停用（`active = false`）→ `403`，`user_disabled`；
  3. 缺 `patch:write` scope → `403`，`missing_scope`；
  4. 目标节点不在 `allowed_nodes`（`*` 表示全部）→ `403`，`node_not_allowed`。
- **任何 401/403 都不得写入 `patch_records`**；多节点请求中任一节点无权 ⇒ 整单拒绝。
- 必须暴露可单元测试的函数：`resolve_principal(session, api_key)`、
  `authorize_patch_scope(principal)`、`authorize_node_access(principal, node_key)`、
  `authorize_patch_write(principal, node_key)`。

### 2.2 补丁载荷校验（`patch_validator.py`）

- 必须暴露 `validate_patch_payload(payload, *, max_notes_chars=500,
  max_nodes_per_patch=16)` 与 `decode_patch_body(raw_body, *, max_body_bytes=4096)`，
  均为纯函数（不访问 DB/网络）。
- 请求体大小上限：4096 字节（可配置）→ 超限返回 `413` / `body_too_large`。
- 字段白名单（未知字段拒绝，`unknown_field`）：
  - `patch_version`：必填，`^v?\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$`，≤64 字符；
  - `package_name`：必填，`^[a-z0-9][a-z0-9._-]{0,63}$`，禁止 `..`；
  - `checksum_sha256`：必填，64 位小写十六进制；
  - `nodes`：必填，1–16 个，元素匹配 `^node-[0-9]{1,3}$`，不得重复；
  - `notes`：可选，≤500 字符，禁止控制字符/换行与 SQL/Shell/路径穿越模式
    （`--`、`/*`、`;`、`$(`, 反引号、`&&`、`||`、`union select`、`or 1=1`、
    `drop table`、`../` 等）。
- **四类边界必须显式覆盖**：最小合法载荷、最大合法载荷（500 字符 notes / 16 节点）、
  空值（空 body / 空对象 / 空必填字段）、超长（notes/package/version/body）。

### 2.3 审计留痕（`audit.py`）

- 每次 `POST /api/storage/patches` 尝试（`success` / `denied` / `rejected`）必须写
  一条 `audit_logs` 记录，包含非空的 `request_id`、`user_id`、`action`、`result`
  四字段；`action` 固定为 `patch.apply`。
- 支持 `X-Request-Id` 头；仅当匹配 `^[A-Za-z0-9._:-]{1,128}$` 时采用，否则生成 UUID
  并在响应头 `X-Request-Id` 回显。
- 无凭证请求的审计 `user_id` 记为 `anonymous`；被拒绝/被校验拦截的请求也必须提交
  审计记录。
- 必须暴露 `resolve_request_id`、`write_audit`；`write_audit` 对缺失字段或非法
  `result` 抛 `ValueError`。

### 2.4 HTTP 接口与持久化

- `POST /api/storage/patches`
  - `201 {"status":"applied","request_id":...,"audit_id":...,"patch_ids":[...],"nodes":[...]}`
  - 校验顺序：认证/粗粒度授权 → body 大小/JSON → schema → 节点授权 → 节点存在性
    → 写 `patch_records`（每节点一条）→ 写成功审计。
  - `404 node_not_found`（节点不存在，不写 patch_records）；`400` 校验失败；
    `413` body 超限。
- `GET /api/storage/nodes`：需要 `patch:read`（停用账号 403，无凭证 401）。
- `GET /api/storage/audit?request_id=...`：需要 `audit:read`。
- `GET /healthz`：返回 `{"status":"ok"}`。
- 数据库表（SQLAlchemy 模型在 `env/app/models.py`，种子在 `env/seed/seed.sql`）：
  `users`、`storage_nodes`、`patch_records`、`audit_logs`。所有 SQL 必须参数化。

### 2.5 配置（环境变量，禁止硬编码）

| 环境变量 | 默认值 | 说明 | 回滚值 |
|---|---|---|---|
| `APP_DATABASE_URL` | `sqlite+pysqlite:///./local_patching.db` | DB 连接串；Compose 用 PostgreSQL 14 | 改回默认 SQLite |
| `APP_AUTO_CREATE_SCHEMA` | `true` | 启动时 `create_all`（本地/测试用） | `true` |
| `APP_MAX_PATCH_BODY_BYTES` | `4096` | 请求体字节上限（256–131072） | `4096` |
| `APP_MAX_NOTES_CHARS` | `500` | notes 字符上限（0–4096） | `500` |
| `APP_MAX_NODES_PER_PATCH` | `16` | 单次节点数上限（1–256） | `16` |
| `APP_SQL_ECHO` | `false` | 是否打印 SQL | `false` |

修改环境变量后需重启 API 进程；越界或非整数值必须启动失败（`ValueError`）。

## 3. 环境与运行

```text
env/
├── docker-compose.yml     # db: postgres:14 + api: FastAPI (端口 8080)
├── Dockerfile             # Python 3.11-slim
├── requirements.txt
├── seed/seed.sql          # 合成用户/节点/初始审计记录
├── app/                   # 待实现/参考实现
└── mock/                  # 无 Docker 时的 SQLite 本地替身
```

- **Compose**：`cd dist-store-sec-patch && docker compose up -d`
  后访问 `http://127.0.0.1:8080`（与 `docs`/根 README 连接串一致）。
- **无 Docker 降级**：`python env/mock/run_mock.py`（SQLite 内存库，端口 8080）。
- 合成账号：`tok-alice-admin`（admin，全部节点）、`tok-bob-operator`
  （仅 `node-1,node-2`）、`tok-carol-viewer`（只读）、`tok-dave-disabled`（停用）。

## 4. 提交要求与范围

- 只允许修改/新增：
  - `env/app/authz.py`、`env/app/patch_validator.py`、`env/app/audit.py`、
    `env/app/service.py`、`env/app/main.py`
  - `env/app/tests/*.py`（自测，≥10 个用例）
- **禁止修改**：`task/task.md`、`rubric/**`、`env/seed/seed.sql`、
  `env/docker-compose.yml`、`env/Dockerfile`、`env/requirements.txt`、
  `env/app/config.py`、`env/app/db.py`、`env/app/models.py`。
- 不得新增运行时第三方依赖、不得发起外网请求、不得写入真实凭证/生产数据。
- 代码规范：Python 3.11、类型标注（公开函数含返回值标注）、行宽 ≤100、
  无 bare `except:`、无 `print()` 调试输出。

## 5. 排除项（Out of Scope）

- 不连接真实存储集群，不做真实漏洞利用代码，不做补丁自动部署/回滚工具，
  不实现真实企业微信/SSO、不接入外部账号。

## 6. 验收命令

```bash
cd dist-store-sec-patch
pytest env/app/tests -v --tb=short
python rubric/check_rubric.py
python rubric/evaluate.py --submission .
```

评测维度与阻断项见 `rubric/rubric.md`；参考解见 `solution/reference.md`。
