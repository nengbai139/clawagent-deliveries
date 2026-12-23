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


@dataclass
class Candidate:
    impl: str
    staged_root: Path
    backend_dir: Path
    frontend_dir: Path
    migrations_dir: Path
    jar: Path
    h2_jar: Path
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


def _extract_h2_jar(fat_jar: Path, out_path: Path) -> Path:
    with zipfile.ZipFile(fat_jar) as zf:
        names = [n for n in zf.namelist() if re.match(r"BOOT-INF/lib/h2-[^/]+\.jar$", n)]
        if not names:
            raise RuntimeError(f"H2 jar not found inside {fat_jar}")
        out_path.write_bytes(zf.read(sorted(names)[0]))
    return out_path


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
    return Candidate(
        impl=impl,
        staged_root=ws,
        backend_dir=backend_dir,
        frontend_dir=frontend_dir,
        migrations_dir=migrations_dir,
        jar=jar,
        h2_jar=h2_jar,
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
    db_url = (
        f"jdbc:h2:file:{db_dir / 'shopdb'};MODE=MySQL;DATABASE_TO_LOWER=TRUE;"
        "AUTO_SERVER=TRUE"
    )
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
        "--spring.datasource.username=sa",
        "--spring.datasource.driver-class-name=org.h2.Driver",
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
    def __init__(self, cp: str):
        self.cp = cp

    def _run(self, db_url: str, sql: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["java", "-cp", self.cp, "SqlTool", db_url, sql],
            capture_output=True,
            text=True,
            timeout=60,
        )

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
def sql(candidate, tmp_path_factory):
    classes_dir = tmp_path_factory.mktemp("sqltool")
    java_cmd = os.environ.get("JAVAC_CMD", "javac")
    cmd = [
        java_cmd,
        "-cp",
        str(candidate.h2_jar),
        "-d",
        str(classes_dir),
        str(VERIFIER_DIR / "jdbc" / "SqlTool.java"),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"javac SqlTool failed:\n{proc.stdout}\n{proc.stderr}")
    return SqlHelper(f"{candidate.h2_jar}:{classes_dir}")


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
