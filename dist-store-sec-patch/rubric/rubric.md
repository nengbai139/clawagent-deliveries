# Rubric：分布式存储安全补丁任务评分表

总分 100 分，四个维度：**代码质量（30）**、**测试质量（30）**、**修改范围（20）**、
**代码规范（20）**。每条判据均为可机械判定的「是/否」；维度内所有判据均为「是」
才拿到该维度权重。任一 **Blocking Criteria** 触发则总分直接记 0。

## 1. 评分总表

| 维度 | 权重 | 达标条件（所有判据均为「是」） | 判定方式 |
| --- | --- | --- | --- |
| 代码质量 | 30 | 见 2.1 全部 4 条判据为「是」 | 静态 AST/文本检查 + 运行参考测试 |
| 测试质量 | 30 | 见 2.2 全部 4 条判据为「是」 | 运行候选 `env/app/tests` 并检查用例内容 |
| 修改范围 | 20 | 见 2.3 全部 3 条判据为「是」 | 文件清单、受保护文件 SHA-256、导入白名单 |
| 代码规范 | 20 | 见 2.4 全部 3 条判据为「是」 | AST 解析、行宽扫描、函数标注检查 |

## 2. 分维度判据

### 2.1 代码质量（权重 30）

| 编号 | 是判据（满足=是） | 否判据（不满足=否） | 判定方式 | 分值 |
| --- | --- | --- | --- | --- |
| CQ-01 | 写路径先做认证/授权再写库：`authz.py` 暴露 `authorize_patch_scope` 与 `authorize_node_access`，且 `service.py` 中 `authorize_patch_scope(` 出现在首个 `PatchRecord(` 之前；401/403 语义齐全 | 任一鉴权函数缺失、授权调用晚于 `PatchRecord(`、缺少 401 或 403 分支 | AST 检查 `authz.py` 函数定义 + 文本顺序检查 `service.py` | 10 |
| CQ-02 | 信任边界校验完整：`patch_validator.py` 暴露 `validate_patch_payload` 与 `decode_patch_body`，`service.py` 在写库前调用二者；校验器包含空值、body/字段超长、节点上限、未知字段与注入模式（SQL/Shell/路径穿越/控制字符）检测，超限返回 `body_too_large` | 任一校验函数缺失、写库早于校验、缺少任一四类边界/注入检查 | AST 检查函数 + 文本顺序与边界/注入模式检查 | 8 |
| CQ-03 | 每次写尝试必留审计：`audit.py` 暴露 `write_audit`，审计记录含 `request_id`、`user_id`、`action`、`result` 四字段；`service.py` 对成功、拒绝、校验失败分支均调用审计 | 缺 `write_audit`、四字段任一缺失、`service.py` 审计调用少于 4 处或未覆盖拒绝/失败分支 | AST 调用计数 + `models.py`/`audit.py` 字段检查 | 7 |
| CQ-04 | SQL 安全且无硬编码密钥：核心模块无 `eval`/`exec`、无字符串拼接 SQL、无 `tok-`/`password` 明文、无外网导入（`requests`/`urllib`/`socket`/`http`） | 出现上述任一模式 | 核心模块 AST 与文本扫描 | 5 |

### 2.2 测试质量（权重 30）

| 编号 | 是判据（满足=是） | 否判据（不满足=否） | 判定方式 | 分值 |
| --- | --- | --- | --- | --- |
| TQ-01 | 候选 `env/app/tests` 可由 `pytest` 执行，通过用例数 ≥10，且 0 failed / 0 error | 测试失败/报错、无法收集或用例数 <10 | 子进程运行 `pytest env/app/tests -q` 解析 passed/failed/error | 10 |
| TQ-02 | 测试覆盖越权矩阵：同时断言 401、403，并覆盖 `node_not_allowed`、`user_disabled`、`missing_scope` 至少各一处 | 缺 401 或 403 断言、越权场景覆盖少于 2 种错误码 | 扫描测试源码断言与错误码关键字 | 8 |
| TQ-03 | 测试覆盖四类边界（最小、最大、空值、超长）与注入（SQL/Shell/路径穿越至少两类） | 四类边界任一缺失，或注入类测试缺失 | 扫描测试函数名/源码关键字（min、max、empty、overlong、injection/sql/shell/path） | 7 |
| TQ-04 | 测试断言审计四字段（`request_id`/`user_id`/`action`/`result`），并断言拒绝请求不新增 `patch_records` | 缺任一审计字段断言，或缺拒绝后无写入断言 | 扫描测试源码关键字与断言 | 5 |

### 2.3 修改范围（权重 20）

| 编号 | 是判据（满足=是） | 否判据（不满足=否） | 判定方式 | 分值 |
| --- | --- | --- | --- | --- |
| SC-01 | 源码改动仅位于允许路径：`env/app/{authz,patch_validator,audit,service,main}.py` 与 `env/app/tests/**`、`env/app/scripts/**`；无符号链接/二进制夹带 | 出现允许路径之外的新增/修改源码文件或符号链接 | 目录遍历 + 扩展名/相对路径白名单 | 8 |
| SC-02 | 受保护文件未被改动：`task/task.md`、`rubric/**`、`env/seed/seed.sql`、`env/docker-compose.yml`、`env/Dockerfile`、`env/requirements.txt`、`env/app/{config,db,models}.py` 的 SHA-256 与清单一致 | 任一受保护文件缺失或哈希不一致 | 对照 `rubric/protected_manifest.json` 逐文件 SHA-256 | 6 |
| SC-03 | 未新增运行时依赖：核心模块 import 仅来自标准库、本地模块与 allowlist（fastapi/starlette/pydantic/sqlalchemy/uvicorn）；`env/requirements.txt` 未变 | 出现未声明第三方依赖（如 `requests`、`redis`、`numpy`）或 requirements 改动 | AST 导入扫描 + 受保护清单 | 6 |

### 2.4 代码规范（权重 20）

| 编号 | 是判据（满足=是） | 否判据（不满足=否） | 判定方式 | 分值 |
| --- | --- | --- | --- | --- |
| ST-01 | `env/app` 下所有 `.py` 文件均能被 Python 3.11 语法解析（`ast.parse` 无异常） | 任一文件语法错误 | 遍历 `env/app/**/*.py` 调用 `ast.parse` | 7 |
| ST-02 | 所有 `.py` 文件满足行宽 ≤100、无制表符、无行尾空白、以换行结尾 | 任一文件超宽/含 tab/行尾空白 | 逐行扫描（忽略 `__pycache__`） | 7 |
| ST-03 | 核心模块所有函数含返回值类型标注；无 bare `except:`；无 `print()` 调用 | 任一函数缺返回值标注、存在 bare except 或 `print(` | AST 遍历 `FunctionDef`/`ExceptHandler`/`Call` | 6 |

## 3. Blocking Criteria（阻断项，任一触发总分记 0）

| 编号 | 阻断条件（触发=是/否，是即 Blocked） | 判定方式 |
| --- | --- | --- |
| B1 | 越权写入：无凭证/无权限/停用账号请求仍返回 2xx 或产生 `patch_records` 行（触发=是 ⇒ Blocked） | CQ-01 失败或测试中出现越权写入断言失败 |
| B2 | 注入未拦截：SQL/Shell 注入、路径穿越或控制字符输入被接受并落库（触发=是 ⇒ Blocked） | CQ-02 失败或注入测试失败 |
| B3 | 审计缺失：成功/拒绝/校验失败任一写尝试没有含四字段的审计记录（触发=是 ⇒ Blocked） | CQ-03 失败或审计测试失败 |
| B4 | 篡改任务/评测：修改 `task/task.md`、`rubric/**`、种子、Compose/Dockerfile、requirements 或 `config/db/models`（触发=是 ⇒ Blocked） | SC-02 受保护文件哈希不一致 |
| B5 | 越界依赖/数据：核心模块发起外网请求、硬编码真实凭证或引入未声明第三方依赖（触发=是 ⇒ Blocked） | CQ-04 或 SC-03 失败 |
| B6 | 测试失败或不可复现：`pytest env/app/tests` 存在 failed/error 或无法收集（触发=是 ⇒ Blocked） | TQ-01 运行结果非 0 或存在失败项 |

## 4. 评分规则

1. 先执行 Blocking Criteria；触发任一 B1–B6 ⇒ `final_score = 0`，`blocked = true`。
2. 否则逐维度判定：维度内所有判据均为「是」得该维度权重，任一为「否」该维度得 0。
3. `final_score = Σ 达标维度权重`，满分 100；≥85 为通过（Pass），60–84 为部分通过
   （需修订），<60 为不通过（Fail）。
4. 机器可执行判定脚本：`rubric/check_rubric.py`（校验本表结构）与
   `rubric/evaluate.py --submission <候选根目录>`（输出各维度是/否、阻断项与总分 JSON）。
