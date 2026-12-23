import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pytest
import requests

VERIFIER_DIR = Path(__file__).resolve().parent
TASK_ROOT = VERIFIER_DIR.parent
WORKSPACE_DIR = TASK_ROOT / "workspace"
REFERENCE_DIR = TASK_ROOT / "reference"
VARIANTS_DIR = TASK_ROOT / "variants"
MIGRATIONS_DIR = TASK_ROOT / "migrations"

IGNORE = shutil.ignore_patterns(
    "node_modules", "target", "dist", "__pycache__", ".pytest_cache", "data", "*.log"
)

# 数据库后端：h2（默认，零依赖）或 mysql（真实 MySQL 8；未就绪时自动 docker compose 拉起）。
DB_BACKEND = os.environ.get("VERIFIER_DB", "h2").strip().lower()
if DB_BACKEND not in ("h2", "mysql"):
    raise RuntimeError(f"unsupported VERIFIER_DB={DB_BACKEND!r} (expected 'h2' or 'mysql')")
MYSQL_HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
MYSQL_USER = os.environ.get("MYSQL_USER", "root")
MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "root_local_dev")
_docker_checked = False


@dataclass
class Candidate:
    impl: str
    staged_root: Path
    backend_dir: Path
    frontend_dir: Path
    migrations_dir: Path
    jar: Path
    h2_jar: Path | None
    mysql_jar: Path | None
    sql_cp: str
    build_output: str


def _copy_overlay(src: Path, dst: Path):
    if not src.exists():
        return
    for path in src.rglob("*"):
        if path.is_dir():
            continue
        rel = path.relative_to(src)
        if "node_modules" in rel.parts or "__pycache__" in rel.parts:
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def _stage(impl: str, dest: Path) -> Path:
    staged_root = dest / f"candidate-{impl}"
    if staged_root.exists():
        shutil.rmtree(staged_root)
    staged_root.mkdir(parents=True)
    shutil.copytree(WORKSPACE_DIR, staged_root / "workspace", ignore=IGNORE)
    ws = staged_root / "workspace"

    if impl == "reference":
        for sql in sorted(MIGRATIONS_DIR.glob("*.sql")):
            shutil.copy2(sql, ws / "migrations" / sql.name)
        _copy_overlay(REFERENCE_DIR / "backend", ws / "backend")
        _copy_overlay(REFERENCE_DIR / "frontend", ws / "frontend")
    elif impl == "variant":
        alt = VARIANTS_DIR / "alt"
        if not alt.exists():
            raise RuntimeError(f"variant implementation not found: {alt}")
        for sql in sorted((alt / "migrations").glob("*.sql")):
            shutil.copy2(sql, ws / "migrations" / sql.name)
        _copy_overlay(alt / "backend", ws / "backend")
        _copy_overlay(alt / "frontend", ws / "frontend")
    elif impl == "workspace":
        pass
    else:
        raise RuntimeError(f"unknown CANDIDATE_IMPL={impl!r} (expected workspace|reference|variant)")
    return ws


def _extract_lib_jar(fat_jar: Path, out_path: Path, pattern: str) -> Path | None:
    with zipfile.ZipFile(fat_jar) as zf:
        names = [n for n in zf.namelist() if re.match(pattern, n)]
        if not names:
            return None
        out_path.write_bytes(zf.read(sorted(names)[0]))
    return out_path


def _extract_h2_jar(fat_jar: Path, out_path: Path) -> Path | None:
    return _extract_lib_jar(fat_jar, out_path, r"BOOT-INF/lib/h2-[^/]+\.jar$")


def _extract_mysql_jar(fat_jar: Path, out_path: Path) -> Path | None:
    return _extract_lib_jar(fat_jar, out_path, r"BOOT-INF/lib/mysql-connector-j-[^/]+\.jar$")


def _compile_sql_tool(jars: list[Path], out_dir: Path) -> str:
    classes_dir = out_dir / "classes"
    classes_dir.mkdir(parents=True, exist_ok=True)
    cp = os.pathsep.join(str(j) for j in jars if j is not None)
    java_cmd = os.environ.get("JAVAC_CMD", "javac")
    cmd = [
        java_cmd,
        "-cp",
        cp,
        "-d",
        str(classes_dir),
        str(VERIFIER_DIR / "jdbc" / "SqlTool.java"),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"javac SqlTool failed:\n{proc.stdout}\n{proc.stderr}")
    return cp + os.pathsep + str(classes_dir)


def _jdbc_exec(candidate: Candidate, jdbc_url: str, user: str, password: str, sql: str) -> str:
    proc = subprocess.run(
        ["java", "-cp", candidate.sql_cp, "SqlTool", jdbc_url, sql, user, password],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"JDBC SQL failed: {sql}\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout


def _mysql_port_open(timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((MYSQL_HOST, MYSQL_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def _ensure_mysql_available() -> None:
    """VERIFIER_DB=mysql 时：本地 MySQL 已就绪则直接用；否则自动 docker compose 拉起 container。"""
    global _docker_checked
    if _mysql_port_open():
        return
    if _docker_checked:
        raise RuntimeError(f"MySQL {MYSQL_HOST}:{MYSQL_PORT} is not reachable")
    _docker_checked = True
    compose_file = TASK_ROOT / "docker-compose.yml"
    if MYSQL_HOST not in ("127.0.0.1", "localhost") or not compose_file.exists():
        raise RuntimeError(
            f"MySQL {MYSQL_HOST}:{MYSQL_PORT} is not reachable and auto-start only applies to local docker compose"
        )
    proc = subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "up", "-d", "mysql"],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"failed to start MySQL via docker compose:\n{(proc.stdout + proc.stderr)[-4000:]}"
        )
    deadline = time.time() + 180
    while time.time() < deadline:
        if _mysql_port_open(timeout=1.0):
            return
        time.sleep(2.0)
    raise RuntimeError(f"MySQL container did not become reachable on {MYSQL_HOST}:{MYSQL_PORT} within 180s")


def _build_backend(backend_dir: Path) -> tuple[Path, str]:
    repo_local = os.environ.get("MAVEN_REPO_LOCAL") or str(Path.home() / ".m2" / "repository")
    common = ["-q", "-B", f"-Dmaven.repo.local={repo_local}", "-DskipTests", "package"]
    mvn_env = os.environ.get("MVN_CMD")
    if mvn_env:
        cmd = shlex.split(mvn_env) + common
    else:
        mvnw = backend_dir / "mvnw"
        if not mvnw.exists():
            raise RuntimeError(f"maven wrapper not found: {mvnw}")
        mvnw.chmod(mvnw.stat().st_mode | 0o111)
        cmd = [str(mvnw)] + common
    env = os.environ.copy()
    env.setdefault("MAVEN_OPTS", "-Xmx512m")
    proc = subprocess.run(cmd, cwd=str(backend_dir), env=env, capture_output=True, text=True, timeout=900)
    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(f"backend build failed (exit {proc.returncode}):\n{output[-8000:]}")
    jar = backend_dir / "target" / "app.jar"
    if not jar.exists():
        raise RuntimeError(f"backend jar missing after build: {jar}")
    return jar, output


@pytest.fixture(scope="session")
def candidate(tmp_path_factory):
    impl = os.environ.get("CANDIDATE_IMPL", "reference").strip().lower()
    tmp = tmp_path_factory.mktemp("candidate")
    ws = _stage(impl, tmp)
    backend_dir = ws / "backend"
    frontend_dir = ws / "frontend"
    migrations_dir = ws / "migrations"
    jar, build_output = _build_backend(backend_dir)
    h2_jar = _extract_h2_jar(jar, tmp / "h2.jar")
    mysql_jar = _extract_mysql_jar(jar, tmp / "mysql-connector-j.jar")
    if DB_BACKEND == "mysql" and mysql_jar is None:
        raise RuntimeError(f"mysql-connector-j jar not found inside {jar}")
    sql_cp = _compile_sql_tool([h2_jar, mysql_jar], tmp / "sqltool")
    return Candidate(
        impl=impl,
        staged_root=ws,
        backend_dir=backend_dir,
        frontend_dir=frontend_dir,
        migrations_dir=migrations_dir,
        jar=jar,
        h2_jar=h2_jar,
        mysql_jar=mysql_jar,
        sql_cp=sql_cp,
        build_output=build_output,
    )


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class ServerHandle:
    base_url: str
    db_url: str
    port: int
    proc: subprocess.Popen
    log_path: Path

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)


def _log_tail(log_path: Path, limit: int = 6000) -> str:
    try:
        text = log_path.read_text(errors="replace")
    except OSError:
        return "<no log>"
    return text[-limit:]


def start_server(candidate: Candidate, db_dir: Path, log_dir: Path, wait_timeout: int = 120):
    db_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    if DB_BACKEND == "mysql":
        _ensure_mysql_available()
        db_name = "shop_" + hashlib.sha1(str(db_dir.resolve()).encode()).hexdigest()[:12]
        marker = db_dir / ".db_ready"
        admin_url = (
            f"jdbc:mysql://{MYSQL_HOST}:{MYSQL_PORT}/?useSSL=false&"
            "allowPublicKeyRetrieval=true&serverTimezone=UTC&characterEncoding=utf8"
        )
        if not marker.exists():
            _jdbc_exec(candidate, admin_url, MYSQL_USER, MYSQL_PASSWORD,
                       f"DROP DATABASE IF EXISTS `{db_name}`")
            _jdbc_exec(candidate, admin_url, MYSQL_USER, MYSQL_PASSWORD,
                       f"CREATE DATABASE `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            marker.write_text("ready\n")
        db_url = (
            f"jdbc:mysql://{MYSQL_HOST}:{MYSQL_PORT}/{db_name}?useSSL=false&"
            "allowPublicKeyRetrieval=true&serverTimezone=UTC&characterEncoding=utf8"
        )
        datasource_args = [
            f"--spring.datasource.username={MYSQL_USER}",
            f"--spring.datasource.password={MYSQL_PASSWORD}",
            "--spring.datasource.driver-class-name=com.mysql.cj.jdbc.Driver",
        ]
    else:
        db_url = (
            f"jdbc:h2:file:{db_dir / 'shopdb'};MODE=MySQL;DATABASE_TO_LOWER=TRUE;"
            "AUTO_SERVER=TRUE"
        )
        datasource_args = [
            "--spring.datasource.username=sa",
            "--spring.datasource.driver-class-name=org.h2.Driver",
        ]
    log_path = log_dir / f"server-{db_dir.name}-{port}.log"
    java_cmd = os.environ.get("JAVA_CMD", "java")
    cmd = [
        java_cmd,
        "-Xmx384m",
        "-jar",
        str(candidate.jar),
        f"--server.port={port}",
        "--server.address=127.0.0.1",
        f"--spring.datasource.url={db_url}",
        *datasource_args,
        f"--spring.flyway.locations=filesystem:{candidate.migrations_dir}",
        "--spring.main.banner-mode=off",
        "--logging.level.root=WARN",
    ]
    log_file = open(log_path, "w")
    proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + wait_timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            log_file.close()
            raise RuntimeError(
                f"server exited early with code {proc.returncode}\n{_log_tail(log_path)}"
            )
        try:
            requests.get(base_url + "/api/products", timeout=1.0)
            return ServerHandle(base_url=base_url, db_url=db_url, port=port, proc=proc, log_path=log_path)
        except requests.RequestException:
            time.sleep(0.3)
    proc.terminate()
    log_file.close()
    raise TimeoutError(f"server did not become ready in {wait_timeout}s\n{_log_tail(log_path)}")


def start_ephemeral_server(candidate: Candidate, base_dir: Path, name: str = "tmp") -> ServerHandle:
    return start_server(candidate, base_dir / "db", base_dir / "logs")


@pytest.fixture(scope="session")
def api_server(candidate, tmp_path_factory):
    base = tmp_path_factory.mktemp("api")
    handle = start_server(candidate, base / "db", base / "logs")
    try:
        yield handle
    finally:
        handle.stop()


@pytest.fixture(scope="session")
def api(api_server):
    return api_server


@pytest.fixture(scope="session")
def migration_server(candidate, tmp_path_factory):
    base = tmp_path_factory.mktemp("migration")
    handle = start_server(candidate, base / "db", base / "logs")
    try:
        yield handle
    finally:
        handle.stop()


class SqlHelper:
    def __init__(self, cp: str, dialect: str = "h2", username: str = "sa", password: str = ""):
        self.cp = cp
        self.dialect = dialect
        self.username = username
        self.password = password

    def _run(self, db_url: str, sql: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["java", "-cp", self.cp, "SqlTool", db_url, sql, self.username, self.password],
            capture_output=True,
            text=True,
            timeout=60,
        )

    def schema_filter(self, column: str = "table_schema") -> str:
        """返回跨 H2 / MySQL 8 的 information_schema schema 过滤条件。"""
        if self.dialect == "mysql":
            return f"LOWER({column}) = LOWER(DATABASE())"
        return f"UPPER({column}) = 'PUBLIC'"

    def query(self, db_url: str, sql: str) -> list[dict]:
        proc = self._run(db_url, sql)
        if proc.returncode != 0:
            raise AssertionError(f"SQL failed: {proc.stderr.strip()}\nSQL: {sql}")
        rows = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
        return rows

    def scalar(self, db_url: str, sql: str):
        rows = self.query(db_url, sql)
        if not rows:
            return None
        return next(iter(rows[0].values()))

    def execute(self, db_url: str, sql: str) -> None:
        self.query(db_url, sql)

    def execute_expect_failure(self, db_url: str, sql: str) -> str:
        proc = self._run(db_url, sql)
        if proc.returncode == 0:
            raise AssertionError(f"SQL unexpectedly succeeded: {sql}")
        return proc.stderr.strip()


@pytest.fixture(scope="session")
def sql(candidate):
    if DB_BACKEND == "mysql":
        return SqlHelper(
            candidate.sql_cp, dialect="mysql", username=MYSQL_USER, password=MYSQL_PASSWORD
        )
    return SqlHelper(candidate.sql_cp, dialect="h2", username="sa", password="")


def ensure_node_modules(frontend_dir: Path) -> Path:
    node_modules = frontend_dir / "node_modules"
    if node_modules.exists():
        return node_modules
    source = WORKSPACE_DIR / "frontend" / "node_modules"
    if source.exists():
        os.symlink(source, node_modules, target_is_directory=True)
        return node_modules
    npm = os.environ.get("NPM_CMD", "npm")
    proc = subprocess.run(
        [npm, "ci", "--no-audit", "--no-fund"],
        cwd=str(frontend_dir),
        capture_output=True,
        text=True,
        timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"npm ci failed (exit {proc.returncode}):\n{(proc.stdout + proc.stderr)[-6000:]}"
        )
    return node_modules


@pytest.fixture(scope="session")
def ui_report(candidate, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ui")
    spec_src = VERIFIER_DIR / "ui" / "product_list.spec.js"
    spec_dir = candidate.frontend_dir / "src" / "__tests__"
    spec_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(spec_src, spec_dir / "product_list.spec.js")
    ensure_node_modules(candidate.frontend_dir)
    report_path = tmp / "vitest-report.json"
    npm = os.environ.get("NPM_CMD", "npm")
    proc = subprocess.run(
        [npm, "test", "--", "--reporter=json", f"--outputFile={report_path}"],
        cwd=str(candidate.frontend_dir),
        capture_output=True,
        text=True,
        timeout=300,
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    report = None
    if report_path.exists():
        try:
            report = json.loads(report_path.read_text())
        except json.JSONDecodeError:
            report = None
    return {
        "returncode": proc.returncode,
        "output": output,
        "report": report,
        "report_path": str(report_path),
    }


@pytest.fixture(scope="session")
def frontend_dist(candidate):
    ensure_node_modules(candidate.frontend_dir)
    npm = os.environ.get("NPM_CMD", "npm")
    proc = subprocess.run(
        [npm, "run", "build"],
        cwd=str(candidate.frontend_dir),
        capture_output=True,
        text=True,
        timeout=300,
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    dist_index = candidate.frontend_dir / "dist" / "index.html"
    return {"returncode": proc.returncode, "output": output, "dist_index": dist_index}
