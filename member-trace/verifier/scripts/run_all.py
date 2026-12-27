#!/usr/bin/env python3
"""
member-trace 独立 verifier（Python 3.11+ 标准库，无第三方依赖）。

四类评分项：
  1. functional   : 真实 HTTP 调用 + 两表断言 + 幂等/校验/错误路径 + P95 性能 + 前端构建/联动
  2. concurrency  : 同一会籍并发冲突流转，恰好一个成功、其余 409 回滚，日志仅新增 1 条
  3. migration    : 空库执行迁移脚本，逐项比对表/列/可空/主键/唯一约束/外键/种子数据（H2 必跑，MySQL 加跑）
  4. regression   : 注入两套故意缺陷样例（硬编码返回、漏审计日志+去唯一约束），verifier 必须拒绝

用法：
  python scripts/run_all.py                                  # H2 兜底路径（无需 MySQL）
  python scripts/run_all.py --db mysql://root@localhost:3306/member_trace
"""

import argparse
import concurrent.futures
import json
import os
import platform
import re
import shlex
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERIFIER_DIR = HERE.parent
TASK_ROOT = VERIFIER_DIR.parent
SOLUTION_DIR = TASK_ROOT / "solution"
DEFAULT_EXPECTED = VERIFIER_DIR / "expected_schema.json"
DEFECTS_DIR = VERIFIER_DIR / "fixtures" / "defects"
VARIANTS_DIR = VERIFIER_DIR / "fixtures" / "variants"
SCHEMA_PROBE_SRC = VERIFIER_DIR / "java" / "SchemaProbe.java"
FRONTEND_PROBE_SRC = VERIFIER_DIR / "frontend_probe.mjs"

H2_OPTS = "MODE=MySQL;DATABASE_TO_LOWER=TRUE;CASE_INSENSITIVE_IDENTIFIERS=TRUE"
H2_OPTS_MEM = H2_OPTS + ";DB_CLOSE_DELAY=-1;LOCK_TIMEOUT=10000"
P95_THRESHOLD_MS = 300.0
PERF_ROUNDS = 3
PERF_REQUESTS = 50


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(TASK_ROOT))
    except Exception:
        return str(path)


def log(message=""):
    print(message, flush=True)


def tail_text(path, limit=2500):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""
    return text[-limit:]


def resolve_tool(env_var, default):
    override = os.environ.get(env_var)
    if override:
        parts = shlex.split(override)
        if Path(parts[0]).exists() or shutil.which(parts[0]):
            return parts
        raise RuntimeError(f"环境变量 {env_var}={override!r} 指向的工具不存在")
    found = shutil.which(default)
    if not found:
        raise RuntimeError(f"未找到 {default}，请先安装并在 PATH 中可用（或用 {env_var} 指定）")
    return [found]


def find_driver_jar(kind, override=None):
    env_key = "H2_JAR" if kind == "h2" else "MYSQL_JDBC_JAR"
    candidate = override or os.environ.get(env_key)
    if candidate:
        path = Path(candidate)
        if not path.is_file():
            raise RuntimeError(f"{env_key} 指向的 jar 不存在：{candidate}")
        return path
    repo = Path(os.environ.get("M2_REPO") or (Path.home() / ".m2" / "repository"))
    if kind == "h2":
        patterns = ["com/h2database/h2/*/h2-*.jar"]
    else:
        patterns = [
            "com/mysql/mysql-connector-j/*/mysql-connector-j-*.jar",
            "mysql/mysql-connector-java/*/mysql-connector-java-*.jar",
        ]
    jars = []
    for pattern in patterns:
        for jar in repo.glob(pattern):
            if jar.is_file() and "sources" not in jar.name and "javadoc" not in jar.name:
                jars.append(jar)
    if not jars:
        raise RuntimeError(
            f"未在本地 Maven 仓库 {repo} 找到 {kind} JDBC 驱动；"
            "请先在 solution/backend 执行 mvn -DskipTests package（或用 H2_JAR/MYSQL_JDBC_JAR/M2_REPO 指定）"
        )
    jars.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return jars[0]


class ProbeRunner:
    def __init__(self, driver_jar, workdir):
        self.driver_jar = Path(driver_jar)
        self.javac = resolve_tool("MEMBER_TRACE_JAVAC", "javac")
        self.java = resolve_tool("MEMBER_TRACE_JAVA", "java")
        self.out_dir = Path(workdir) / f"probe_{self.driver_jar.stem}"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        cmd = self.javac + [
            "-encoding", "UTF-8",
            "-cp", str(self.driver_jar),
            "-d", str(self.out_dir),
            str(SCHEMA_PROBE_SRC),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"编译 SchemaProbe 失败：{(proc.stdout + proc.stderr)[-2000:]}")

    def run(self, *args, timeout=120):
        cmd = self.java + [
            "-cp", f"{self.out_dir}{os.pathsep}{self.driver_jar}",
            "SchemaProbe",
            *[str(a) for a in args],
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0:
            raise RuntimeError(f"SchemaProbe {args[0]} 失败：{(proc.stdout + proc.stderr)[-2000:]}")
        line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
        return json.loads(line)


def normalize_type(type_name):
    text = re.sub(r"\(.*\)", "", str(type_name or "")).strip().upper()
    mapping = {
        "CHARACTER VARYING": "VARCHAR",
        "CHAR": "VARCHAR",
        "CHARACTER": "VARCHAR",
        "INT": "INTEGER",
        "INT4": "INTEGER",
        "INT8": "BIGINT",
        "NUMERIC": "DECIMAL",
    }
    return mapping.get(text, text)


def normalize_schema(raw):
    tables = {}
    for table_name, table in sorted((raw.get("tables") or {}).items()):
        columns = [
            {
                "name": str(c.get("name", "")).lower(),
                "type": normalize_type(c.get("type")),
                "nullable": bool(c.get("nullable")),
            }
            for c in table.get("columns", [])
        ]
        columns.sort(key=lambda c: c["name"])
        primary_key = [str(c).lower() for c in table.get("primaryKey", [])]
        unique_keys = sorted(
            tuple(sorted(str(c).lower() for c in key)) for key in table.get("uniqueKeys", [])
        )
        foreign_keys = []
        for fk in table.get("foreignKeys", []):
            foreign_keys.append(
                {
                    "columns": [str(c).lower() for c in fk.get("columns", [])],
                    "refTable": str(fk.get("refTable", "")).lower(),
                    "refColumns": [str(c).lower() for c in fk.get("refColumns", [])],
                }
            )
        foreign_keys.sort(key=lambda f: (f["refTable"], f["columns"], f["refColumns"]))
        tables[str(table_name).lower()] = {
            "columns": columns,
            "primaryKey": primary_key,
            "uniqueKeys": unique_keys,
            "foreignKeys": foreign_keys,
        }
    seed_counts = {str(k).lower(): int(v) for k, v in (raw.get("seedCounts") or {}).items()}
    return {"tables": tables, "seedCounts": seed_counts}


def compare_schema(actual, expected):
    diffs = []
    exp_tables = expected.get("tables", {})
    act_tables = actual.get("tables", {})
    for table_name, exp_table in exp_tables.items():
        act_table = act_tables.get(table_name)
        if act_table is None:
            diffs.append(f"缺少表 {table_name}")
            continue
        exp_cols = {c["name"]: c for c in exp_table["columns"]}
        act_cols = {c["name"]: c for c in act_table["columns"]}
        for col_name, exp_col in exp_cols.items():
            act_col = act_cols.get(col_name)
            if act_col is None:
                diffs.append(f"{table_name}: 缺少列 {col_name}")
                continue
            if act_col["type"] != exp_col["type"]:
                diffs.append(
                    f"{table_name}.{col_name}: 类型应为 {exp_col['type']}，实际 {act_col['type']}"
                )
            if act_col["nullable"] != exp_col["nullable"]:
                diffs.append(
                    f"{table_name}.{col_name}: nullable 应为 {exp_col['nullable']}，实际 {act_col['nullable']}"
                )
        for col_name in sorted(set(act_cols) - set(exp_cols)):
            diffs.append(f"{table_name}: 多余列 {col_name}")
        if sorted(act_table["primaryKey"]) != sorted(exp_table["primaryKey"]):
            diffs.append(
                f"{table_name}: 主键应为 {exp_table['primaryKey']}，实际 {act_table['primaryKey']}"
            )
        exp_unique = set(exp_table["uniqueKeys"])
        act_unique = set(act_table["uniqueKeys"])
        for missing in sorted(exp_unique - act_unique):
            diffs.append(f"{table_name}: 缺少唯一约束 {list(missing)}")
        for extra in sorted(act_unique - exp_unique):
            diffs.append(f"{table_name}: 多余唯一约束 {list(extra)}")

        def fk_key(fk):
            return json.dumps(fk, ensure_ascii=False, sort_keys=True)

        exp_fks = {fk_key(fk) for fk in exp_table.get("foreignKeys", [])}
        act_fks = {fk_key(fk) for fk in act_table.get("foreignKeys", [])}
        for missing in sorted(exp_fks - act_fks):
            diffs.append(f"{table_name}: 缺少外键 {missing}")
        for extra in sorted(act_fks - exp_fks):
            diffs.append(f"{table_name}: 多余外键 {extra}")
    for extra_table in sorted(set(act_tables) - set(exp_tables)):
        diffs.append(f"多余表 {extra_table}")
    for table_name, exp_count in (expected.get("seedCounts") or {}).items():
        act_count = actual.get("seedCounts", {}).get(table_name)
        if act_count != exp_count:
            diffs.append(f"{table_name}: 种子数据应为 {exp_count} 行，实际 {act_count}")
    return diffs


def parse_mysql_url(url):
    match = re.match(
        r"^mysql(?:\+[a-z0-9]+)?://(?:(?P<user>[^:@/]*)(?::(?P<password>[^@/]*))?@)?"
        r"(?P<host>[^:/?]+)(?::(?P<port>\d+))?/(?P<db>[^?]+)",
        url,
    )
    if not match:
        raise ValueError(f"无法解析 MySQL 连接串：{url}（示例：mysql://root@localhost:3306/member_trace）")
    return {
        "user": match.group("user") or "root",
        "password": match.group("password") or "",
        "host": match.group("host"),
        "port": int(match.group("port") or 3306),
        "db": match.group("db"),
    }


def mysql_admin_url(cfg):
    return (
        f"jdbc:mysql://{cfg['host']}:{cfg['port']}/"
        "?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=UTC&characterEncoding=utf8"
    )


def mysql_db_url(cfg, db):
    return (
        f"jdbc:mysql://{cfg['host']}:{cfg['port']}/{db}"
        "?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=UTC&characterEncoding=utf8"
    )


def pick_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def http_json(method, url, payload=None, timeout=15):
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    started = time.perf_counter()
    status = 0
    raw = ""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        status = exc.code
        raw = exc.read().decode("utf-8", errors="replace")
    except Exception as exc:  # connection refused / timeout
        status = 0
        raw = f"connection_error: {exc}"
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    parsed = None
    try:
        parsed = json.loads(raw) if raw else None
    except Exception:
        parsed = None
    return status, parsed, raw, elapsed_ms


def body_code(body):
    return body.get("code") if isinstance(body, dict) else None


def body_data(body):
    return body.get("data") if isinstance(body, dict) else None


def build_backend(backend_dir, mvn, label):
    jar = backend_dir / "target" / "member-trace-backend-0.0.1-SNAPSHOT.jar"
    cmd = mvn + ["-q", "-B", "-DskipTests", "package"]
    proc = subprocess.run(cmd, cwd=str(backend_dir), capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        detail = (proc.stdout + "\n" + proc.stderr)[-4000:]
        raise RuntimeError(f"{label} 构建失败：\n{detail}")
    if not jar.is_file():
        raise RuntimeError(f"{label} 构建后未找到 {rel(jar)}")
    return jar


class BackendApp:
    def __init__(self, jar, db_url, db_user, db_password, port, log_path):
        self.jar = Path(jar)
        self.db_url = db_url
        self.db_user = db_user
        self.db_password = db_password
        self.port = port
        self.log_path = Path(log_path)
        self.proc = None
        self._log_handle = None
        self.base_url = f"http://127.0.0.1:{port}"

    def start(self, timeout=90):
        java = resolve_tool("MEMBER_TRACE_JAVA", "java")
        cmd = java + [
            "-Xmx384m",
            "-jar", str(self.jar),
            f"--server.port={self.port}",
            f"--spring.datasource.url={self.db_url}",
            f"--spring.datasource.username={self.db_user}",
            f"--spring.datasource.password={self.db_password}",
            "--spring.flyway.enabled=true",
            "--logging.level.root=WARN",
        ]
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_handle = open(self.log_path, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            cmd,
            stdout=self._log_handle,
            stderr=subprocess.STDOUT,
            cwd=str(self.jar.parent),
        )
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                tail = tail_text(self.log_path)
                raise RuntimeError(f"后端进程提前退出（code={self.proc.returncode}）：\n{tail}")
            status, body, _raw, _ = http_json("GET", self.base_url + "/api/health", timeout=2)
            if status == 200 and body_code(body) == "ok":
                return
            time.sleep(0.35)
        tail = tail_text(self.log_path)
        raise RuntimeError(f"后端在 {timeout}s 内未就绪：\n{tail}")

    def stop(self):
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        finally:
            if self._log_handle:
                self._log_handle.close()
                self._log_handle = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()


VALIDATION_ERROR_CODES = {"status_mismatch", "invalid_transition", "concurrent_update"}


def run_backend_functional(base_url):
    """核心后端功能断言，返回失败信息列表（空列表表示全部通过）。"""
    failures = []

    def check(condition, message):
        if not condition:
            failures.append(message)

    # 1. health
    status, body, raw, _ = http_json("GET", base_url + "/api/health")
    check(status == 200 and body_code(body) == "ok", f"GET /api/health 期望 200/code=ok，实际 {status} {raw[:160]}")

    # 2. seed list
    status, body, raw, _ = http_json("GET", base_url + "/api/membership/records")
    records = body_data(body)
    check(status == 200 and body_code(body) == "ok", f"GET /api/membership/records 期望 200/code=ok，实际 {status} {raw[:160]}")
    check(isinstance(records, list) and len(records) == 3,
          f"种子会籍应为 3 条，实际 {len(records) if isinstance(records, list) else records}")
    if isinstance(records, list) and len(records) == 3:
        check([r.get("id") for r in records] == [1, 2, 3], f"会籍 id 顺序应为 [1,2,3]，实际 {[r.get('id') for r in records]}")
        check([r.get("status") for r in records] == ["ACTIVE", "FROZEN", "CANCELLED"],
              f"种子状态应为 ACTIVE/FROZEN/CANCELLED，实际 {[r.get('status') for r in records]}")
        check([r.get("memberNo") for r in records] == ["M-1001", "M-1002", "M-1003"],
              f"种子 memberNo 应为 M-1001/M-1002/M-1003，实际 {[r.get('memberNo') for r in records]}")

    # 3. filters
    status, body, raw, _ = http_json("GET", base_url + "/api/membership/records?status=FROZEN")
    filtered = body_data(body)
    check(status == 200 and isinstance(filtered, list) and len(filtered) == 1 and filtered[0].get("id") == 2,
          f"按 status=FROZEN 过滤应仅返回 id=2，实际 {status} {raw[:200]}")
    keyword_url = base_url + "/api/membership/records?keyword=" + urllib.parse.quote("林晓")
    status, body, raw, _ = http_json("GET", keyword_url)
    filtered = body_data(body)
    check(status == 200 and isinstance(filtered, list) and len(filtered) == 1 and filtered[0].get("id") == 1,
          f"按 keyword=林晓 过滤应仅返回 id=1，实际 {status} {raw[:200]}")

    # 4. seed logs
    status, body, raw, _ = http_json("GET", base_url + "/api/membership/records/2/logs")
    logs = body_data(body)
    check(status == 200 and isinstance(logs, list) and len(logs) == 1,
          f"会籍 2 初始应有 1 条日志，实际 {status} {raw[:200]}")
    if isinstance(logs, list) and logs:
        check(logs[0].get("operator") == "system-seed" and logs[0].get("fromStatus") == "ACTIVE"
              and logs[0].get("toStatus") == "FROZEN",
              f"会籍 2 种子日志字段不符：{logs[0]}")
    status, body, raw, _ = http_json("GET", base_url + "/api/membership/records/1/logs")
    check(status == 200 and body_data(body) == [], f"会籍 1 初始日志应为空，实际 {status} {raw[:200]}")
    status, body, _raw, _ = http_json("GET", base_url + "/api/membership/records/9999/logs")
    check(status == 404 and body_code(body) == "membership_not_found",
          f"不存在的会籍日志应 404 membership_not_found，实际 {status} code={body_code(body)}")

    # 5. valid transition + audit log
    payload = {
        "membershipId": 1,
        "fromStatus": "ACTIVE",
        "toStatus": "FROZEN",
        "operator": "ops-001",
        "remark": "会员申请冻结",
        "requestId": "req-func-001",
    }
    status, body, raw, _ = http_json("POST", base_url + "/api/membership/transition", payload)
    result = body_data(body)
    check(status == 200 and body_code(body) == "ok", f"合法流转应 200/code=ok，实际 {status} {raw[:240]}")
    check(isinstance(result, dict) and result.get("status") == "FROZEN"
          and result.get("fromStatus") == "ACTIVE" and result.get("toStatus") == "FROZEN",
          f"合法流转响应字段不符：{raw[:240]}")
    first_log_id = result.get("logId") if isinstance(result, dict) else None
    check(isinstance(first_log_id, int) and first_log_id > 0, f"合法流转应返回正整数 logId，实际 {first_log_id}")
    check(isinstance(result, dict) and result.get("idempotent") is False, f"首次流转 idempotent 应为 false：{raw[:240]}")

    def get_record(record_id):
        st, bd, rw, _ = http_json("GET", base_url + "/api/membership/records")
        if st != 200 or not isinstance(body_data(bd), list):
            return None
        for row in body_data(bd):
            if row.get("id") == record_id:
                return row
        return None

    def get_logs(record_id):
        st, bd, rw, _ = http_json("GET", base_url + f"/api/membership/records/{record_id}/logs")
        if st != 200 or not isinstance(body_data(bd), list):
            return None
        return body_data(bd)

    record1 = get_record(1)
    check(record1 is not None and record1.get("status") == "FROZEN",
          f"流转后查表会籍 1 状态应为 FROZEN，实际 {record1}")
    logs1 = get_logs(1)
    check(isinstance(logs1, list) and len(logs1) == 1, f"流转后会籍 1 应有 1 条审计日志，实际 {logs1}")
    if isinstance(logs1, list) and len(logs1) == 1:
        lg = logs1[0]
        check(lg.get("fromStatus") == "ACTIVE" and lg.get("toStatus") == "FROZEN"
              and lg.get("operator") == "ops-001" and lg.get("remark") == "会员申请冻结"
              and lg.get("requestId") == "req-func-001",
              f"审计日志字段不符：{lg}")
        check(lg.get("id") == first_log_id, f"响应 logId={first_log_id} 与日志 id={lg.get('id')} 不一致")

    # 6. idempotent replay
    status, body, raw, _ = http_json("POST", base_url + "/api/membership/transition", payload)
    replay = body_data(body)
    check(status == 200 and body_code(body) == "ok", f"幂等重放应 200/code=ok，实际 {status} {raw[:240]}")
    check(isinstance(replay, dict) and replay.get("idempotent") is True, f"幂等重放 idempotent 应为 true：{raw[:240]}")
    check(isinstance(replay, dict) and replay.get("logId") == first_log_id,
          f"幂等重放应返回原 logId={first_log_id}，实际 {replay}")
    logs1_after_replay = get_logs(1)
    check(isinstance(logs1_after_replay, list) and len(logs1_after_replay) == 1,
          f"幂等重放不应新增日志，实际 {logs1_after_replay}")

    # 7. status mismatch
    mismatch = dict(payload, toStatus="CANCELLED", requestId="req-func-002")
    status, body, raw, _ = http_json("POST", base_url + "/api/membership/transition", mismatch)
    check(status == 409 and body_code(body) == "status_mismatch",
          f"前置状态不一致应 409 status_mismatch，实际 {status} code={body_code(body)} {raw[:200]}")
    check(len(get_logs(1) or []) == 1, "status_mismatch 后不应新增日志")
    check((get_record(1) or {}).get("status") == "FROZEN", "status_mismatch 后状态不应变化")

    # 8. invalid transition from terminal status
    invalid = {
        "membershipId": 3, "fromStatus": "CANCELLED", "toStatus": "ACTIVE",
        "operator": "ops-001", "remark": "非法恢复", "requestId": "req-func-003",
    }
    status, body, raw, _ = http_json("POST", base_url + "/api/membership/transition", invalid)
    check(status == 409 and body_code(body) == "invalid_transition",
          f"终态非法流转应 409 invalid_transition，实际 {status} code={body_code(body)} {raw[:200]}")
    check(len(get_logs(3) or []) == 0, "非法流转后不应写入日志")
    check((get_record(3) or {}).get("status") == "CANCELLED", "非法流转后状态不应变化")

    # 9. validation errors
    bad_cases = [
        ("operator 为空", dict(invalid, membershipId=2, fromStatus="FROZEN", toStatus="ACTIVE", operator="", requestId="req-v-1")),
        ("requestId 为空", dict(invalid, membershipId=2, fromStatus="FROZEN", toStatus="ACTIVE", operator="ops", requestId="")),
        ("toStatus 非法", dict(invalid, membershipId=2, fromStatus="FROZEN", toStatus="BOGUS", operator="ops", requestId="req-v-2")),
        ("请求体为空", {}),
    ]
    for label, bad in bad_cases:
        status, body, raw, _ = http_json("POST", base_url + "/api/membership/transition", bad)
        check(status == 400 and body_code(body) == "validation_error",
              f"{label} 应 400 validation_error，实际 {status} code={body_code(body)} {raw[:160]}")

    # 10. not found
    missing = {
        "membershipId": 9999, "fromStatus": "ACTIVE", "toStatus": "FROZEN",
        "operator": "ops-001", "remark": None, "requestId": "req-func-404",
    }
    status, body, raw, _ = http_json("POST", base_url + "/api/membership/transition", missing)
    check(status == 404 and body_code(body) == "membership_not_found",
          f"不存在的会籍应 404 membership_not_found，实际 {status} code={body_code(body)} {raw[:200]}")

    # 11. second valid transition on record 2 (FROZEN -> ACTIVE), logs ordered asc
    second = {
        "membershipId": 2, "fromStatus": "FROZEN", "toStatus": "ACTIVE",
        "operator": "ops-002", "remark": "解冻", "requestId": "req-func-005",
    }
    status, body, raw, _ = http_json("POST", base_url + "/api/membership/transition", second)
    check(status == 200 and body_code(body) == "ok", f"会籍 2 FROZEN->ACTIVE 应成功，实际 {status} {raw[:200]}")
    record2 = get_record(2)
    check(record2 is not None and record2.get("status") == "ACTIVE", f"会籍 2 状态应变为 ACTIVE，实际 {record2}")
    logs2 = get_logs(2)
    check(isinstance(logs2, list) and len(logs2) == 2, f"会籍 2 应有 2 条日志，实际 {logs2}")
    if isinstance(logs2, list) and len(logs2) == 2:
        check(logs2[0].get("id") < logs2[1].get("id"), "操作日志应按 id 升序返回")
        check(logs2[1].get("fromStatus") == "FROZEN" and logs2[1].get("toStatus") == "ACTIVE"
              and logs2[1].get("operator") == "ops-002" and logs2[1].get("requestId") == "req-func-005",
              f"会籍 2 新增日志字段不符：{logs2[1]}")

    return failures


def run_performance(base_url):
    p95_list = []
    errors = 0
    for _ in range(PERF_ROUNDS):
        latencies = []
        for _ in range(PERF_REQUESTS):
            status, body, _raw, elapsed_ms = http_json("GET", base_url + "/api/membership/records")
            latencies.append(elapsed_ms)
            if status != 200 or body_code(body) != "ok":
                errors += 1
        latencies.sort()
        p95_list.append(round(latencies[47], 2))  # 50 次升序第 48 位
    return p95_list, errors


def run_frontend(frontend_dir, node, npm):
    failures = []
    info = {}
    if not (frontend_dir / "node_modules").is_dir():
        if (frontend_dir / "package-lock.json").is_file():
            install_cmd = npm + ["ci", "--no-audit", "--no-fund"]
        else:
            install_cmd = npm + ["install", "--no-audit", "--no-fund"]
        proc = subprocess.run(install_cmd, cwd=str(frontend_dir), capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            failures.append(f"前端依赖安装失败：{(proc.stdout + proc.stderr)[-1200:]}")
            return failures, info
    proc = subprocess.run(npm + ["run", "build"], cwd=str(frontend_dir), capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        failures.append(f"前端 npm run build 失败：{(proc.stdout + proc.stderr)[-1200:]}")
    else:
        index_path = frontend_dir / "dist" / "index.html"
        assets = list((frontend_dir / "dist" / "assets").glob("*.js")) if (frontend_dir / "dist" / "assets").is_dir() else []
        if not index_path.is_file() or not assets:
            failures.append("前端构建产物缺失（dist/index.html 或 dist/assets/*.js）")
        else:
            info["build"] = f"dist/index.html + {len(assets)} 个 JS 资产"
    proc = subprocess.run(
        node + [str(FRONTEND_PROBE_SRC), str(frontend_dir)],
        cwd=str(frontend_dir), capture_output=True, text=True, timeout=120,
    )
    probe_payload = None
    try:
        probe_payload = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.stdout.strip() else None
    except Exception:
        probe_payload = None
    if probe_payload is None:
        failures.append(f"前端联动探针输出无法解析：{(proc.stdout + proc.stderr)[-800:]}")
    else:
        checks = probe_payload.get("checks", [])
        passed = sum(1 for c in checks if c.get("ok"))
        info["probe"] = f"{passed}/{len(checks)} 项通过"
        for failure in probe_payload.get("failures", []):
            failures.append(f"前端联动探针：{failure}")
    return failures, info


def run_deliverable_checks(mvn):
    """交付物完整性自检：题目说明/workspace/参考解/verifier/来源授权，以及 workspace 可编译。"""
    failures = []
    info = {}
    required = [
        TASK_ROOT / "README.md",
        TASK_ROOT / "SOURCES.md",
        TASK_ROOT / "LICENSE",
        TASK_ROOT / "requirements" / "brief.md",
        TASK_ROOT / "workspace" / "README.md",
        TASK_ROOT / "workspace" / "backend" / "pom.xml",
        TASK_ROOT / "workspace" / "backend" / "src/main/resources/db/migration/V1__init.sql",
        TASK_ROOT / "workspace" / "frontend" / "package.json",
        TASK_ROOT / "workspace" / "frontend" / "src/views/MemberTrace.vue",
        SOLUTION_DIR / "backend" / "pom.xml",
        SOLUTION_DIR / "backend" / "src/main/resources/db/migration/V1__init.sql",
        SOLUTION_DIR / "frontend" / "package.json",
        SOLUTION_DIR / "frontend" / "src/views/MemberTrace.vue",
        VERIFIER_DIR / "scripts" / "run_all.py",
        VERIFIER_DIR / "expected_schema.json",
    ]
    for path in required:
        if not path.is_file():
            failures.append(f"缺少交付物 {rel(path)}")
    info["required_files"] = f"{len(required) - len([f for f in failures if f.startswith('缺少交付物')])}/{len(required)}"

    sources_path = TASK_ROOT / "SOURCES.md"
    if sources_path.is_file():
        sources_text = sources_path.read_text(encoding="utf-8")
        for token in ["MIT", "Apache-2.0", "Vue", "Spring Boot", "虚构"]:
            if token not in sources_text:
                failures.append(f"SOURCES.md 缺少来源/授权要素：{token}")
    license_path = TASK_ROOT / "LICENSE"
    if license_path.is_file() and not license_path.read_text(encoding="utf-8").lstrip().startswith("MIT License"):
        failures.append("LICENSE 不是 MIT 许可证文本")

    ws_service = TASK_ROOT / "workspace/backend/src/main/java/com/example/membertrace/service/MembershipService.java"
    if ws_service.is_file():
        ws_text = ws_service.read_text(encoding="utf-8")
        if "not_implemented" not in ws_text or "TODO" not in ws_text:
            failures.append("初始 workspace 应保留核心逻辑 TODO/not_implemented 桩")
    sol_repo = SOLUTION_DIR / "backend/src/main/java/com/example/membertrace/repository/MembershipRepository.java"
    sol_service = SOLUTION_DIR / "backend/src/main/java/com/example/membertrace/service/MembershipService.java"
    if sol_repo.is_file():
        repo_text = sol_repo.read_text(encoding="utf-8")
        if "FOR UPDATE" not in repo_text or "insertLog" not in repo_text:
            failures.append("参考解缺少行锁（FOR UPDATE）或审计日志写入（insertLog）")
    if sol_service.is_file():
        service_text = sol_service.read_text(encoding="utf-8")
        if "@Transactional" not in service_text or "findByRequestId" not in service_text:
            failures.append("参考解服务层缺少事务或幂等键检查")

    try:
        build_backend(TASK_ROOT / "workspace" / "backend", mvn, "workspace/backend")
        info["workspace_build"] = "ok"
    except Exception as exc:
        failures.append(f"初始 workspace 构建失败：{exc}")
    return failures, info


def run_functional_category(app, frontend_dir, node, npm, mvn):
    failures = run_backend_functional(app.base_url)
    metrics = {}

    p95_list, errors = run_performance(app.base_url)
    total_requests = PERF_ROUNDS * PERF_REQUESTS
    error_rate = errors / total_requests
    metrics["p95_ms"] = p95_list
    metrics["p95_median_ms"] = round(statistics.median(p95_list), 2)
    metrics["p95_max_ms"] = max(p95_list)
    metrics["perf_requests"] = total_requests
    metrics["error_rate"] = round(error_rate, 6)
    if errors:
        failures.append(f"性能轮次出现非 200 响应：errors={errors}/{total_requests}")
    for idx, p95 in enumerate(p95_list, start=1):
        if p95 > P95_THRESHOLD_MS:
            failures.append(f"第 {idx} 轮 GET /api/membership/records P95={p95}ms 超过阈值 {P95_THRESHOLD_MS}ms")

    fe_failures, fe_info = run_frontend(frontend_dir, node, npm)
    failures.extend(fe_failures)
    metrics["frontend"] = fe_info

    deliverable_failures, deliverable_info = run_deliverable_checks(mvn)
    failures.extend(deliverable_failures)
    metrics["deliverables"] = deliverable_info
    return failures, metrics


def run_concurrency_category(base_url):
    failures = []
    metrics = {}

    def race(payloads):
        barrier = threading.Barrier(len(payloads))

        def send(payload):
            barrier.wait(timeout=15)
            return http_json("POST", base_url + "/api/membership/transition", payload, timeout=25)

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(payloads)) as pool:
            futures = [pool.submit(send, payload) for payload in payloads]
            return [future.result(timeout=35) for future in futures]

    def query_records():
        st, bd, rw, _ = http_json("GET", base_url + "/api/membership/records")
        if st != 200 or not isinstance(body_data(bd), list):
            return []
        return body_data(bd)

    def query_logs(record_id):
        st, bd, rw, _ = http_json("GET", base_url + f"/api/membership/records/{record_id}/logs")
        if st != 200 or not isinstance(body_data(bd), list):
            return None
        return body_data(bd)

    def validate_round(label, record_id, payloads, before_logs, expected_seed_status):
        results = race(payloads)
        statuses = [r[0] for r in results]
        winners = [i for i, s in enumerate(statuses) if s == 200]
        losers = [i for i, s in enumerate(statuses) if s == 409]
        other = [s for s in statuses if s not in (200, 409)]
        round_metric = {
            "requests": len(payloads),
            "statuses": statuses,
        }
        if other:
            failures.append(f"{label}: 并发响应出现非 200/409 状态：{statuses}")
        if len(winners) != 1:
            failures.append(f"{label}: 应恰好 1 个成功，实际成功 {len(winners)} 个（状态 {statuses}）")
            return round_metric
        if len(losers) != len(payloads) - 1:
            failures.append(f"{label}: 其余请求应全部 409，实际 {statuses}")
        winner_index = winners[0]
        winner_payload = payloads[winner_index]
        winner_body = results[winner_index][1]
        winner_data = body_data(winner_body)
        if not isinstance(winner_data, dict):
            failures.append(f"{label}: 成功响应 data 非对象：{results[winner_index][2][:200]}")
            return round_metric
        final_status = winner_data.get("status")
        if final_status != winner_payload["toStatus"]:
            failures.append(
                f"{label}: 成功响应 status={final_status} 与请求目标 {winner_payload['toStatus']} 不一致"
            )
        for idx in losers:
            code = body_code(results[idx][1])
            if code not in VALIDATION_ERROR_CODES:
                failures.append(f"{label}: 失败请求 code={code} 不在预期冲突码集合 {sorted(VALIDATION_ERROR_CODES)}")
        records = query_records()
        record = next((r for r in records if r.get("id") == record_id), None)
        if record is None or record.get("status") != final_status:
            failures.append(
                f"{label}: 最终会籍 {record_id} 状态应为 {final_status}，实际 {record.get('status') if record else None}"
            )
        logs = query_logs(record_id)
        if logs is None:
            failures.append(f"{label}: 查询会籍 {record_id} 日志失败")
        else:
            if len(logs) != before_logs + 1:
                failures.append(
                    f"{label}: 日志应从 {before_logs} 条增至 {before_logs + 1} 条，实际 {len(logs)} 条"
                )
            else:
                last = logs[-1]
                if (last.get("fromStatus") != expected_seed_status or last.get("toStatus") != final_status
                        or last.get("requestId") != winner_payload["requestId"]):
                    failures.append(f"{label}: 新增日志字段不符：{last}")
        round_metric["winner_request"] = winner_payload["requestId"]
        round_metric["final_status"] = final_status
        return round_metric

    # A. 两个同源冲突请求（ACTIVE -> FROZEN vs ACTIVE -> CANCELLED）
    before_logs_1 = query_logs(1)
    if before_logs_1 is None:
        failures.append("并发轮 A: 初始查询会籍 1 日志失败")
        before_logs_1 = []
    payloads_a = [
        {"membershipId": 1, "fromStatus": "ACTIVE", "toStatus": "FROZEN",
         "operator": "conc-ops", "remark": "并发冻结", "requestId": "conc-a-freeze"},
        {"membershipId": 1, "fromStatus": "ACTIVE", "toStatus": "CANCELLED",
         "operator": "conc-ops", "remark": "并发注销", "requestId": "conc-a-cancel"},
    ]
    metrics["round_a"] = validate_round("并发轮 A", 1, payloads_a, len(before_logs_1), "ACTIVE")

    # B. 8 路并发争抢 FROZEN 会籍（4 个 ACTIVE + 4 个 CANCELLED，不同 requestId）
    before_logs_2 = query_logs(2)
    if before_logs_2 is None:
        failures.append("并发轮 B: 初始查询会籍 2 日志失败")
        before_logs_2 = []
    payloads_b = []
    for i in range(4):
        payloads_b.append({
            "membershipId": 2, "fromStatus": "FROZEN", "toStatus": "ACTIVE",
            "operator": "conc-ops", "remark": f"并发解冻 {i}", "requestId": f"conc-b-activate-{i}",
        })
    for i in range(4):
        payloads_b.append({
            "membershipId": 2, "fromStatus": "FROZEN", "toStatus": "CANCELLED",
            "operator": "conc-ops", "remark": f"并发注销 {i}", "requestId": f"conc-b-cancel-{i}",
        })
    metrics["round_b"] = validate_round("并发轮 B", 2, payloads_b, len(before_logs_2), "FROZEN")
    metrics["rounds"] = 2
    return failures, metrics


def run_migration_category(sql_path, expected, db_cfg, probe_h2, probe_mysql, workdir):
    failures = []
    metrics = {}
    expected_norm = normalize_schema(expected)

    h2_file = Path(workdir) / "migration_h2"
    h2_url = f"jdbc:h2:file:{h2_file};{H2_OPTS}"
    raw_h2 = probe_h2.run("probe", h2_url, "sa", "", str(sql_path))
    diffs_h2 = compare_schema(normalize_schema(raw_h2), expected_norm)
    metrics["h2"] = {
        "tables": len(raw_h2.get("tables", {})),
        "seedCounts": raw_h2.get("seedCounts", {}),
        "diffs": diffs_h2,
    }
    for diff in diffs_h2:
        failures.append(f"h2 迁移结构: {diff}")

    if db_cfg and db_cfg.get("kind") == "mysql":
        check_db = db_cfg["db"] + "_migration_check"
        admin_url = mysql_admin_url(db_cfg)
        try:
            probe_mysql.run("create-db", admin_url, db_cfg["user"], db_cfg["password"], check_db)
            raw_mysql = probe_mysql.run(
                "probe", mysql_db_url(db_cfg, check_db),
                db_cfg["user"], db_cfg["password"], str(sql_path),
            )
            diffs_mysql = compare_schema(normalize_schema(raw_mysql), expected_norm)
            metrics["mysql"] = {
                "table": check_db,
                "tables": len(raw_mysql.get("tables", {})),
                "seedCounts": raw_mysql.get("seedCounts", {}),
                "diffs": diffs_mysql,
            }
            for diff in diffs_mysql:
                failures.append(f"mysql 迁移结构: {diff}")
        except Exception as exc:
            failures.append(f"mysql 迁移检查失败：{exc}")
        finally:
            try:
                probe_mysql.run("drop-db", admin_url, db_cfg["user"], db_cfg["password"], check_db)
            except Exception:
                pass
    return failures, metrics


def run_regression_category(mvn, expected, probe_h2, workdir, node, npm):
    failures = []
    metrics = {}
    expected_norm = normalize_schema(expected)
    fixtures = sorted(p for p in DEFECTS_DIR.iterdir() if (p / "manifest.json").is_file())
    if not fixtures:
        return ["未找到任何缺陷样例 fixture"], metrics

    for fixture in fixtures:
        manifest = json.loads((fixture / "manifest.json").read_text(encoding="utf-8"))
        name = manifest.get("name", fixture.name)
        expect_fail = set(manifest.get("expect_fail_categories", []))
        fixture_backend = fixture / "backend"
        if not fixture_backend.is_dir():
            failures.append(f"{name}: 缺少 backend 覆盖目录")
            continue
        with tempfile.TemporaryDirectory(prefix=f"member_trace_defect_{fixture.name}_") as td:
            td_path = Path(td)
            defect_backend = td_path / "backend"
            shutil.copytree(
                SOLUTION_DIR / "backend", defect_backend,
                ignore=shutil.ignore_patterns("target", "*.log"),
            )
            shutil.copytree(fixture_backend, defect_backend, dirs_exist_ok=True)
            try:
                jar = build_backend(defect_backend, mvn, f"缺陷样例 {name}")
            except Exception as exc:
                failures.append(f"{name}: 缺陷样例应可编译但不能通过 verifier：{exc}")
                continue

            failed_categories = []
            details = {}
            migration_sql = defect_backend / "src/main/resources/db/migration/V1__init.sql"
            try:
                h2_url = f"jdbc:h2:file:{td_path / 'mig'};{H2_OPTS}"
                raw = probe_h2.run("probe", h2_url, "sa", "", str(migration_sql))
                diffs = compare_schema(normalize_schema(raw), expected_norm)
                if diffs:
                    failed_categories.append("migration")
                    details["migration"] = diffs
            except Exception as exc:
                failed_categories.append("migration")
                details["migration"] = [f"probe error: {exc}"]

            port = pick_free_port()
            app_url = f"jdbc:h2:mem:mt_defect_{fixture.name}_{os.getpid()};{H2_OPTS_MEM}"
            app = BackendApp(jar, app_url, "sa", "", port, td_path / "app.log")
            try:
                app.start()
                func_failures = run_backend_functional(app.base_url)
                if func_failures:
                    failed_categories.append("functional")
                    details["functional"] = func_failures
            except Exception as exc:
                failed_categories.append("functional")
                details["functional"] = [f"app error: {exc}"]
            finally:
                app.stop()

            missing = expect_fail - set(failed_categories)
            metrics[name] = {
                "expected_fail_categories": sorted(expect_fail),
                "actual_fail_categories": failed_categories,
                "failure_counts": {k: len(v) for k, v in details.items()},
                "failure_samples": {k: v[:3] for k, v in details.items()},
                "all_failures": details,
            }
            if not failed_categories:
                failures.append(f"{name}: verifier 未能拒绝该缺陷样例（所有检查均通过）")
            elif missing:
                failures.append(
                    f"{name}: 期望在 {sorted(expect_fail)} 失败，实际只在 {failed_categories} 失败"
                )

    variant_failures, variant_metrics = run_variant_category(
        mvn, expected, probe_h2, workdir, node, npm
    )
    if variant_metrics:
        metrics["variants"] = variant_metrics
    failures.extend(variant_failures)
    return failures, metrics


def run_variant_category(mvn, expected, probe_h2, workdir, node, npm):
    """不同正确实现回归：用另一套等价实现覆盖参考解后，功能/并发/迁移/前端探针仍须全部通过。"""
    failures = []
    metrics = {}
    expected_norm = normalize_schema(expected)
    if not VARIANTS_DIR.is_dir():
        return ["未找到 fixtures/variants 目录（不同正确实现样例）"], metrics
    variants = sorted(p for p in VARIANTS_DIR.iterdir() if (p / "manifest.json").is_file())
    if not variants:
        return ["未找到任何不同正确实现 variant"], metrics

    for variant in variants:
        manifest = json.loads((variant / "manifest.json").read_text(encoding="utf-8"))
        name = manifest.get("name", variant.name)
        expect_pass = manifest.get(
            "expect_pass_categories", ["functional", "concurrency", "migration", "frontend"]
        )
        info = {
            "expected_pass_categories": sorted(expect_pass),
            "failed_categories": [],
            "failure_samples": {},
            "ok": False,
        }
        with tempfile.TemporaryDirectory(prefix=f"member_trace_variant_{variant.name}_") as td:
            td_path = Path(td)
            variant_backend = td_path / "backend"
            shutil.copytree(
                SOLUTION_DIR / "backend", variant_backend,
                ignore=shutil.ignore_patterns("target", "*.log"),
            )
            if (variant / "backend").is_dir():
                shutil.copytree(variant / "backend", variant_backend, dirs_exist_ok=True)
            try:
                jar = build_backend(variant_backend, mvn, f"正确实现变体 {name}")
            except Exception as exc:
                info["failed_categories"].append("build")
                info["failure_samples"]["build"] = [str(exc)]
                metrics[name] = info
                failures.append(f"{name}: 不同正确实现应可编译：{exc}")
                continue

            if "migration" in expect_pass:
                migration_sql = variant_backend / "src/main/resources/db/migration/V1__init.sql"
                try:
                    h2_url = f"jdbc:h2:file:{td_path / 'mig'};{H2_OPTS}"
                    raw = probe_h2.run("probe", h2_url, "sa", "", str(migration_sql))
                    diffs = compare_schema(normalize_schema(raw), expected_norm)
                    info["migration"] = {
                        "tables": len(raw.get("tables", {})),
                        "seedCounts": raw.get("seedCounts", {}),
                        "diffs": diffs,
                    }
                    if diffs:
                        info["failed_categories"].append("migration")
                        info["failure_samples"]["migration"] = diffs
                except Exception as exc:
                    info["failed_categories"].append("migration")
                    info["failure_samples"]["migration"] = [f"probe error: {exc}"]

            if "functional" in expect_pass:
                port = pick_free_port()
                app_url = f"jdbc:h2:mem:mt_variant_func_{variant.name}_{os.getpid()};{H2_OPTS_MEM}"
                app = BackendApp(jar, app_url, "sa", "", port, td_path / "app_functional.log")
                try:
                    app.start()
                    func_failures = run_backend_functional(app.base_url)
                    p95_list, errors = run_performance(app.base_url)
                    total_requests = PERF_ROUNDS * PERF_REQUESTS
                    info["p95_ms"] = p95_list
                    info["p95_median_ms"] = round(statistics.median(p95_list), 2)
                    info["p95_max_ms"] = max(p95_list)
                    info["perf_requests"] = total_requests
                    info["error_rate"] = round(errors / total_requests, 6)
                    if errors:
                        func_failures.append(
                            f"性能轮次出现非 200 响应：errors={errors}/{total_requests}"
                        )
                    for idx, p95 in enumerate(p95_list, start=1):
                        if p95 > P95_THRESHOLD_MS:
                            func_failures.append(
                                f"第 {idx} 轮 GET /api/membership/records P95={p95}ms "
                                f"超过阈值 {P95_THRESHOLD_MS}ms"
                            )
                    if func_failures:
                        info["failed_categories"].append("functional")
                        info["failure_samples"]["functional"] = func_failures
                except Exception as exc:
                    info["failed_categories"].append("functional")
                    info["failure_samples"]["functional"] = [f"app error: {exc}"]
                finally:
                    app.stop()

            if "frontend" in expect_pass:
                variant_frontend = td_path / "frontend"
                shutil.copytree(
                    SOLUTION_DIR / "frontend", variant_frontend,
                    ignore=shutil.ignore_patterns("node_modules", "dist", "*.log"),
                )
                if (variant / "frontend").is_dir():
                    shutil.copytree(variant / "frontend", variant_frontend, dirs_exist_ok=True)
                node_modules = SOLUTION_DIR / "frontend" / "node_modules"
                if node_modules.is_dir():
                    os.symlink(node_modules, variant_frontend / "node_modules")
                fe_failures, fe_info = run_frontend(variant_frontend, node, npm)
                info["frontend"] = fe_info
                if fe_failures:
                    info["failed_categories"].append("frontend")
                    info["failure_samples"]["frontend"] = fe_failures

            if "concurrency" in expect_pass:
                port = pick_free_port()
                app_url = f"jdbc:h2:mem:mt_variant_conc_{variant.name}_{os.getpid()};{H2_OPTS_MEM}"
                app = BackendApp(jar, app_url, "sa", "", port, td_path / "app_concurrency.log")
                try:
                    app.start()
                    conc_failures, conc_metrics = run_concurrency_category(app.base_url)
                    info["concurrency"] = conc_metrics
                    if conc_failures:
                        info["failed_categories"].append("concurrency")
                        info["failure_samples"]["concurrency"] = conc_failures
                except Exception as exc:
                    info["failed_categories"].append("concurrency")
                    info["failure_samples"]["concurrency"] = [f"app error: {exc}"]
                finally:
                    app.stop()

        failed_set = set(info["failed_categories"])
        missing_pass = [c for c in expect_pass if c in failed_set]
        info["ok"] = not missing_pass and not info["failed_categories"]
        metrics[name] = info
        for cat in missing_pass:
            samples = info["failure_samples"].get(cat) or ["<no detail>"]
            failures.append(
                f"{name}: 不同正确实现在 {cat} 应通过但失败：{samples[0]}"
            )
    return failures, metrics


def collect_environment():
    env = {
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "machine": platform.machine() if "platform" in globals() else os.uname().machine,
    }
    for key, env_var, default, flag in (
        ("java", "MEMBER_TRACE_JAVA", "java", "-version"),
        ("node", "MEMBER_TRACE_NODE", "node", "--version"),
        ("npm", "MEMBER_TRACE_NPM", "npm", "--version"),
        ("mvn", "MEMBER_TRACE_MVN", "mvn", "-version"),
    ):
        try:
            cmd = resolve_tool(env_var, default) + [flag]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            text = (proc.stdout + proc.stderr).strip().splitlines()
            env[key] = text[0] if text else None
        except Exception:
            env[key] = None
    return env


def main():
    parser = argparse.ArgumentParser(description="member-trace 独立 verifier")
    parser.add_argument("--db", default="h2",
                        help="h2（默认兜底）或 mysql://user:pass@host:3306/member_trace")
    parser.add_argument("--port", type=int, default=0, help="后端监听端口（0=自动选择空闲端口）")
    parser.add_argument("--skip-build", action="store_true", help="跳过 solution 后端构建（复用 target/）")
    parser.add_argument("--only", default="", help="只跑指定类别，逗号分隔：functional,concurrency,migration,regression")
    parser.add_argument("--h2-jar", default=None)
    parser.add_argument("--mysql-jar", default=None)
    parser.add_argument("--report", default=None,
                        help="将完整结果（含所有检查明细与环境版本）写入 JSON 文件")
    args = parser.parse_args()

    started_all = time.time()
    db_arg = args.db.strip()
    if db_arg == "h2":
        db_cfg = {"kind": "h2"}
    elif db_arg.startswith("mysql://"):
        db_cfg = {"kind": "mysql", **parse_mysql_url(db_arg)}
    else:
        log(f"无法识别的 --db 参数：{db_arg}（支持 h2 或 mysql://user:pass@host:3306/db）")
        return 2

    selected = [c.strip() for c in args.only.split(",") if c.strip()]
    all_categories = ["functional", "concurrency", "migration", "regression"]
    if selected:
        unknown = set(selected) - set(all_categories)
        if unknown:
            log(f"未知类别：{sorted(unknown)}")
            return 2
        categories = [c for c in all_categories if c in selected]
    else:
        categories = all_categories

    results = {}

    try:
        mvn = resolve_tool("MEMBER_TRACE_MVN", "mvn")
        node = resolve_tool("MEMBER_TRACE_NODE", "node")
        npm = resolve_tool("MEMBER_TRACE_NPM", "npm")
        solution_backend = SOLUTION_DIR / "backend"
        solution_frontend = SOLUTION_DIR / "frontend"

        log(f"== member-trace verifier == db={db_arg} categories={','.join(categories)}")
        if args.skip_build and (solution_backend / "target" / "member-trace-backend-0.0.1-SNAPSHOT.jar").is_file():
            solution_jar = solution_backend / "target" / "member-trace-backend-0.0.1-SNAPSHOT.jar"
            log(f"[build] 跳过构建，复用 {rel(solution_jar)}")
        else:
            t0 = time.time()
            solution_jar = build_backend(solution_backend, mvn, "solution/backend")
            log(f"[build] solution/backend 构建完成 ({time.time() - t0:.1f}s) -> {rel(solution_jar)}")

        with tempfile.TemporaryDirectory(prefix="member_trace_verify_") as workdir:
            workdir_path = Path(workdir)
            h2_jar = find_driver_jar("h2", args.h2_jar)
            probe_h2 = ProbeRunner(h2_jar, workdir_path)
            probe_mysql = None
            if db_cfg.get("kind") == "mysql":
                mysql_jar = find_driver_jar("mysql", args.mysql_jar)
                probe_mysql = ProbeRunner(mysql_jar, workdir_path)
            expected = json.loads(Path(DEFAULT_EXPECTED).read_text(encoding="utf-8"))

            # 1. functional
            if "functional" in categories:
                t0 = time.time()
                port = args.port or pick_free_port()
                try:
                    if db_cfg["kind"] == "mysql":
                        probe_mysql.run(
                            "create-db", mysql_admin_url(db_cfg),
                            db_cfg["user"], db_cfg["password"], db_cfg["db"],
                        )
                        app_url = mysql_db_url(db_cfg, db_cfg["db"])
                        db_user, db_pass = db_cfg["user"], db_cfg["password"]
                    else:
                        app_url = f"jdbc:h2:mem:mt_functional_{os.getpid()};{H2_OPTS_MEM}"
                        db_user, db_pass = "sa", ""
                    app = BackendApp(solution_jar, app_url, db_user, db_pass, port, workdir_path / "app_functional.log")
                    with app:
                        failures, metrics = run_functional_category(app, solution_frontend, node, npm, mvn)
                    results["functional"] = {"failures": failures, "metrics": metrics, "seconds": time.time() - t0}
                except Exception as exc:
                    results["functional"] = {"failures": [str(exc)], "metrics": {}, "seconds": time.time() - t0}

            # 2. concurrency
            if "concurrency" in categories:
                t0 = time.time()
                port = args.port or pick_free_port()
                try:
                    if db_cfg["kind"] == "mysql":
                        probe_mysql.run(
                            "create-db", mysql_admin_url(db_cfg),
                            db_cfg["user"], db_cfg["password"], db_cfg["db"],
                        )
                        app_url = mysql_db_url(db_cfg, db_cfg["db"])
                        db_user, db_pass = db_cfg["user"], db_cfg["password"]
                    else:
                        app_url = f"jdbc:h2:mem:mt_concurrency_{os.getpid()};{H2_OPTS_MEM}"
                        db_user, db_pass = "sa", ""
                    app = BackendApp(solution_jar, app_url, db_user, db_pass, port, workdir_path / "app_concurrency.log")
                    with app:
                        failures, metrics = run_concurrency_category(app.base_url)
                    results["concurrency"] = {"failures": failures, "metrics": metrics, "seconds": time.time() - t0}
                except Exception as exc:
                    results["concurrency"] = {"failures": [str(exc)], "metrics": {}, "seconds": time.time() - t0}

            # 3. migration
            if "migration" in categories:
                t0 = time.time()
                sql_path = solution_backend / "src/main/resources/db/migration/V1__init.sql"
                try:
                    failures, metrics = run_migration_category(
                        sql_path, expected, db_cfg, probe_h2, probe_mysql, workdir_path
                    )
                except Exception as exc:
                    failures, metrics = [str(exc)], {}
                results["migration"] = {"failures": failures, "metrics": metrics, "seconds": time.time() - t0}

            # 4. regression
            if "regression" in categories:
                t0 = time.time()
                try:
                    failures, metrics = run_regression_category(
                        mvn, expected, probe_h2, workdir_path, node, npm
                    )
                except Exception as exc:
                    failures, metrics = [str(exc)], {}
                results["regression"] = {"failures": failures, "metrics": metrics, "seconds": time.time() - t0}
    except Exception as exc:
        log(f"verifier 启动失败：{exc}")
        return 2

    log("")
    passed = 0
    failed = 0
    for category in categories:
        item = results.get(category) or {"failures": ["未执行"], "metrics": {}, "seconds": 0}
        ok = len(item["failures"]) == 0
        passed += 1 if ok else 0
        failed += 0 if ok else 1
        status = "PASS" if ok else "FAIL"
        log(f"[{status}] {category} ({item['seconds']:.1f}s)")
        metrics = item.get("metrics") or {}
        if category == "functional" and metrics:
            if "p95_ms" in metrics:
                log(
                    f"    - 接口性能: {PERF_ROUNDS} 轮 x {PERF_REQUESTS} 请求，"
                    f"P95(第48位)={metrics['p95_ms']}ms，"
                    f"median={metrics.get('p95_median_ms')}ms，max={metrics.get('p95_max_ms')}ms，"
                    f"阈值={P95_THRESHOLD_MS}ms，error_rate={metrics.get('error_rate')}"
                )
            if metrics.get("frontend"):
                fe = metrics["frontend"]
                parts = [f"{k}={v}" for k, v in fe.items()]
                log(f"    - 前端: {'; '.join(parts)}")
            if metrics.get("deliverables"):
                dlv = metrics["deliverables"]
                parts = [f"{k}={v}" for k, v in dlv.items()]
                log(f"    - 交付物自检: {'; '.join(parts)}")
        if category == "concurrency" and metrics:
            for key in ("round_a", "round_b"):
                if key in metrics:
                    item_m = metrics[key]
                    log(
                        f"    - {key}: requests={item_m.get('requests')} statuses={item_m.get('statuses')} "
                        f"winner={item_m.get('winner_request')} final={item_m.get('final_status')}"
                    )
        if category == "migration" and metrics:
            if "h2" in metrics:
                log(f"    - h2: tables={metrics['h2']['tables']} seedCounts={metrics['h2']['seedCounts']} diffs={len(metrics['h2']['diffs'])}")
            if "mysql" in metrics:
                log(f"    - mysql: tables={metrics['mysql']['tables']} seedCounts={metrics['mysql']['seedCounts']} diffs={len(metrics['mysql']['diffs'])}")
        if category == "regression" and metrics:
            for name, info in metrics.items():
                if name == "variants":
                    continue
                counts = info.get("failure_counts") or {}
                log(
                    f"    - {name}: expected_fail={info.get('expected_fail_categories')} "
                    f"actual_fail={info.get('actual_fail_categories')} "
                    f"failure_counts={counts}"
                )
                for fail_cat, samples in (info.get("failure_samples") or {}).items():
                    count = counts.get(fail_cat, len(samples))
                    if samples:
                        log(f"      · {fail_cat}（共 {count} 项）: {str(samples[0])[:220]}")
                        for extra in samples[1:3]:
                            log(f"        - {str(extra)[:220]}")
            for vname, vinfo in (metrics.get("variants") or {}).items():
                log(
                    f"    - {vname}: expected_pass={vinfo.get('expected_pass_categories')} "
                    f"ok={vinfo.get('ok')} failed={vinfo.get('failed_categories')} "
                    f"p95_ms={vinfo.get('p95_ms')} error_rate={vinfo.get('error_rate')}"
                )
                fe = vinfo.get("frontend") or {}
                if fe:
                    log(f"      · frontend: {'; '.join(f'{k}={v}' for k, v in fe.items())}")
                for fail_cat, samples in (vinfo.get("failure_samples") or {}).items():
                    for sample in samples[:2]:
                        log(f"      · {fail_cat}: {str(sample)[:220]}")
        for failure in item["failures"]:
            for line in str(failure).splitlines():
                log(f"    ! {line}")
    total = passed + failed
    elapsed = round(time.time() - started_all, 1)
    log("")
    log(f"{passed} passed, {failed} failed  (score={passed}/{total}, elapsed={elapsed}s)")
    if args.report:
        report = {
            "db": db_arg,
            "categories": categories,
            "summary": {
                "passed": passed,
                "failed": failed,
                "total": total,
                "score": f"{passed}/{total}",
                "elapsed_seconds": elapsed,
            },
            "environment": collect_environment(),
            "results": results,
        }
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
