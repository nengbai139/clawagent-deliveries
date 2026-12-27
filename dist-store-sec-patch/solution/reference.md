# 参考解：分布式存储控制面安全补丁校验与审计留痕

参考实现位于 `env/app/`（Python 3.11 / FastAPI / SQLAlchemy 2.0 / PostgreSQL 14 或 SQLite）。
本文件只说明**补丁思路与决定性代码段**；完整实现与测试见 `env/app/`。

## 1. 修复思路（从脆弱的写路径到 fail-closed）

原始写路径的五个缺陷与对应修复：

| # | 缺陷 | 参考解修复 | 代码位置 |
|---|---|---|---|
| 1 | 未鉴权/未授权即可写入 | 先 `resolve_principal` + `authorize_patch_scope`，再解析 body；拒绝分支直接返回且不触碰 `patch_records` | `env/app/authz.py`、`env/app/service.py` |
| 2 | 请求体无大小/schema 边界 | `decode_patch_body` 限 4096 字节；`validate_patch_payload` 白名单 + 正则 + 长度 + 注入模式 | `env/app/patch_validator.py` |
| 3 | 多节点部分越权可绕过 | 校验完全部节点权限后才开始写；任一节点越权整单 403 | `env/app/service.py::apply_patch` |
| 4 | 被拒绝写操作不留痕 | 每个返回分支（401/403/400/413/404/201）都调用 `write_audit`，同一事务提交 | `env/app/audit.py`、`env/app/service.py` |
| 5 | 请求 ID 可伪造/缺失 | `X-Request-Id` 仅接受安全字符集，否则生成 UUID 并回显 | `env/app/audit.py::resolve_request_id` |

## 2. 关键实现代码

### 2.1 授权判定（`env/app/authz.py`，节选）

```python
def authorize_patch_scope(principal: Principal | None) -> AuthzDecision:
    if principal is None:
        return AuthzDecision(False, 401, "unauthorized", "missing or unknown API key")
    if not principal.active:
        return AuthzDecision(False, 403, "user_disabled", "account is disabled")
    if WRITE_SCOPE not in principal.scopes:
        return AuthzDecision(False, 403, "missing_scope", "missing patch:write scope")
    return AuthzDecision(True, 200, None, "authorized")

def authorize_node_access(principal: Principal, node_key: str) -> AuthzDecision:
    if ALL_NODES in principal.allowed_nodes or node_key in principal.allowed_nodes:
        return AuthzDecision(True, 200, None, "authorized")
    return AuthzDecision(False, 403, "node_not_allowed",
                         f"principal {principal.username} may not patch {node_key}")
```

### 2.2 写路径编排（`env/app/service.py::apply_patch`，节选）

```python
scope_decision = authorize_patch_scope(principal)
if not scope_decision.allowed:
    _audit(session, request_id=request_id, user_id=user_id,
           result="denied", detail=scope_decision.error_code)
    return ApplyResult(scope_decision.status_code, _error_body(...))

body_failure, payload = decode_patch_body(
    raw_body, max_body_bytes=settings.max_patch_body_bytes)
if body_failure is not None:
    _audit(session, request_id=request_id, user_id=user_id,
           result="rejected", detail=body_failure.issues[0].code)
    return ApplyResult(413 if first_code == "body_too_large" else 400, ...)

validation = validate_patch_payload(
    payload, max_notes_chars=settings.max_notes_chars,
    max_nodes_per_patch=settings.max_nodes_per_patch)
...
for node_key in nodes:            # 全部节点都授权后才写
    decision = authorize_node_access(principal, node_key)
    if not decision.allowed:
        _audit(..., result="denied", detail=f"{decision.error_code}:{node_key}")
        return ApplyResult(403, ...)
```

### 2.3 负载边界与注入拦截（`env/app/patch_validator.py`，节选）

```python
ALLOWED_FIELDS = frozenset(
    {"patch_version", "package_name", "checksum_sha256", "nodes", "notes"})

INJECTION_PATTERNS = (
    ("sql_comment", re.compile(r"--|/\*|\*/")),
    ("sql_union", re.compile(r"\bunion\s+select\b", re.IGNORECASE)),
    ("sql_or_true", re.compile(r"\bor\s+1\s*=\s*1\b", re.IGNORECASE)),
    ("sql_drop", re.compile(r"\bdrop\s+table\b", re.IGNORECASE)),
    ("shell_meta", re.compile(r"[;|`$()<>]")),
    ("path_traversal", re.compile(r"\.\./|\.\.\\")),
    ("control_char", re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\r\n]")),
)

def decode_patch_body(raw_body: bytes, *, max_body_bytes: int = 4096):
    if len(raw_body) == 0:
        return ValidationResult(False, (_issue("$", "empty_body", ...),)), None
    if len(raw_body) > max_body_bytes:
        return ValidationResult(False, (_issue("$", "body_too_large", ...),)), None
    ...
```

### 2.4 审计四字段（`env/app/audit.py::write_audit`，节选）

```python
ALLOWED_RESULTS = frozenset({"success", "denied", "rejected", "error"})

def write_audit(session, *, request_id, user_id, action, result, detail=None, created_at=None):
    if not request_id or not REQUEST_ID_RE.fullmatch(request_id):
        raise ValueError("audit request_id must be non-empty and match REQUEST_ID_RE")
    if not user_id or not action:
        raise ValueError("audit user_id/action must be non-empty")
    if result not in ALLOWED_RESULTS:
        raise ValueError(f"audit result {result!r} is not allowed")
    row = AuditLog(id=uuid.uuid4().hex, request_id=request_id, user_id=user_id,
                   action=action, result=result, detail=detail,
                   created_at=created_at or utc_now_iso())
    session.add(row)
    session.flush()
    return row
```

## 3. 边界用例矩阵

| 类别 | 输入 | 期望 | 测试 |
|---|---|---|---|
| 最小合法 | 仅四个必填字段、`package_name="a"`、`node-1` | 201 | `test_injection::test_minimum_valid_payload_is_accepted` |
| 最大合法 | `notes` 500 字符 / 16 个节点 | 201 / validator ok | `test_injection::test_maximum_valid_payload_is_accepted`、`test_validator_accepts_maximum_node_count` |
| 空值 | 空 body、`{}`、空必填字段 | 400 (`empty_body`/`empty_payload`/`empty`) | `test_injection::test_empty_*` |
| 超长 | notes 501、package 65、version >64、body 5000 | 400 或 413 | `test_injection::test_overlong_*` |
| SQL 注入 | package/notes 含 `'; DROP TABLE`、`OR '1'='1'`、`--` | 400，表结构完好 | `test_injection::test_sql_injection_*` |
| Shell 注入 | notes 含 `$(id) && rm -rf /` | 400 `injection_shell_meta` | `test_injection::test_shell_injection_in_notes_is_rejected` |
| 路径穿越 | package `../etc/passwd` | 400 | `test_injection::test_path_traversal_package_is_rejected` |
| 越权 | 无 token 401、viewer 403、disabled 403、跨节点 403 | 无 `patch_records` 新增 | `test_authz::test_*` |
| 审计 | 成功/拒绝/拒绝校验均写四字段 | 4 字段非空 | `test_audit::test_*` |

## 4. 测试与验证入口

```bash
cd dist-store-sec-patch
pytest env/app/tests -v --tb=short
python rubric/check_rubric.py
python rubric/evaluate.py --submission .
```

实测输出见 `docs/orders/22624.md`（仓库根目录下）与 `model_trials/trial_report.md`。
