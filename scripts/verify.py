#!/usr/bin/env python3
"""End-to-end verifier entry point for order 18947.

Steps: fresh migration/seed (up -> down -> up) on empty DBs, frontend build and
static serving, 12 functional assertions, 6 regression assertions (workspace vs
reference), 3 cold-start performance rounds (P95 + error rate), trap checks
(indexes / SQL traces / frontend N+1), and LICENSE.md vs npm license comparison.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from verifier.assertions import run_functional, run_regression  # noqa: E402
from verifier.config import VerifierConfig, load_config  # noqa: E402
from verifier.http import get_json  # noqa: E402
from verifier.perf import evaluate_rounds, run_round  # noqa: E402
from verifier.trap import TrapContext, run_trap  # noqa: E402

EXPECTED_SEED = {"products": 200, "users": 20000, "orders": 50000, "order_items": 100000}


class Failure(RuntimeError):
    pass


def fmt_num(value: float) -> str:
    return f"{value:g}"


def sanitize(text: str, tmpdir: Path) -> str:
    text = text.replace(str(tmpdir), "<tmp>")
    text = text.replace(str(ROOT) + "/", "")
    return text


def run_cmd(cmd: list[str], cwd: Path, timeout: float = 180.0, env: dict | None = None) -> tuple[str, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise Failure(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}"
        )
    return proc.stdout, proc.stderr


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def require_port_free(port: int) -> None:
    if not port_free(port):
        raise Failure(
            f"port {port} is already in use. Stop the conflicting process or pass "
            f"--workspace-port / --reference-port (port conflict must be explicit)."
        )


def wait_port_free(port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if port_free(port):
            return
        time.sleep(0.05)
    raise Failure(f"port {port} did not become free after stopping the server")


class Server:
    def __init__(self, role: str, project: Path, port: int, db_path: Path, tmpdir: Path):
        self.role = role
        self.project = project
        self.port = port
        self.db_path = db_path
        self.tmpdir = tmpdir
        self.url = f"http://127.0.0.1:{port}"
        self.proc: subprocess.Popen | None = None
        self.log_path: Path | None = None
        self.startup_line = ""

    def start(self) -> None:
        wait_port_free(self.port)
        fd, log_name = tempfile.mkstemp(prefix=f"{self.role}-server-", suffix=".log", dir=str(self.tmpdir))
        os.close(fd)
        self.log_path = Path(log_name)
        env = os.environ.copy()
        env.update({"DB_PATH": str(self.db_path), "PORT": str(self.port), "TRACE_QUERIES": "1"})
        log_file = open(self.log_path, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            ["node", "server/index.js", "--port", str(self.port), "--db", str(self.db_path)],
            cwd=str(self.project),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        self._log_file = log_file
        try:
            self._wait_health()
        except Exception:
            self.stop()
            raise
        lines = self.read_log().strip().splitlines()
        self.startup_line = lines[0] if lines else ""

    def _wait_health(self) -> None:
        deadline = time.time() + 15.0
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise Failure(
                    f"{self.role} server exited early (code {self.proc.returncode}): "
                    f"{sanitize(self.read_log()[-600:], self.tmpdir)}"
                )
            try:
                r = get_json(self.url, "/api/health", 2.0)
                if r.status == 200:
                    return
            except Exception:
                pass
            time.sleep(0.05)
        raise Failure(f"{self.role} server did not become healthy on {self.url}")

    def read_log(self) -> str:
        if not self.log_path or not self.log_path.exists():
            return ""
        return self.log_path.read_text(encoding="utf-8", errors="replace")

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        if hasattr(self, "_log_file") and not self._log_file.closed:
            self._log_file.close()
        self.proc = None
        wait_port_free(self.port)


def prepare_db(role: str, project: Path, db_path: Path, tmpdir: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    rel_db = f"<tmp>/{db_path.name}"

    def run(args: list[str], parse_json: bool = False):
        print(f"[db:{role}] node db/run.js {' '.join(args)} --db {rel_db}")
        out, err = run_cmd(["node", "db/run.js", *args, "--db", str(db_path)], cwd=project)
        text = sanitize((out + err).strip(), tmpdir)
        for line in text.splitlines():
            print(f"  {line}")
        if parse_json:
            try:
                return text, json.loads(out)
            except json.JSONDecodeError as exc:
                raise Failure(f"{role}: db/run.js {' '.join(args)} did not print valid JSON: {exc}")
        return text, None

    run(["up"])
    _, status = run(["status"], parse_json=True)
    if "0001_init" not in status.get("migrations", []):
        raise Failure(f"{role}: schema_migrations missing 0001_init: {status}")
    for table in ("products", "users", "orders", "order_items"):
        if table not in status.get("tables", []):
            raise Failure(f"{role}: table {table} missing after up: {status}")

    down_out, _ = run(["down"])
    tables_line = [ln for ln in down_out.splitlines() if "tables_after_down" in ln]
    if not tables_line:
        raise Failure(f"{role}: down migration did not report tables_after_down")
    if any(t in tables_line[0] for t in ('"orders"', '"users"', '"products"', '"order_items"')):
        raise Failure(f"{role}: down migration left application tables behind: {tables_line[0]}")

    up_out, _ = run(["up"])
    if "migration 0001_init: applied" not in up_out:
        raise Failure(f"{role}: migration could not be re-applied after down: {up_out}")

    seed_out, _ = run(["seed"])
    compact_seed = seed_out.replace(" ", "")
    for table, expected in EXPECTED_SEED.items():
        marker = f'"{table}":{expected}'
        if marker not in compact_seed:
            raise Failure(f"{role}: seed output missing {marker}: {seed_out}")
    _, final_status = run(["status"], parse_json=True)
    print(f"[db:{role}] migrations={final_status['migrations']} indexes={final_status['indexes']}")


def build_frontend(role: str, project: Path, tmpdir: Path) -> str:
    print(f"[build:{role}] npm run build")
    out, err = run_cmd(["npm", "run", "build"], cwd=project, timeout=240)
    lines = sanitize((out + err).strip(), tmpdir).splitlines()
    for line in lines[-3:]:
        print(f"  {line}")
    dist_index = project / "dist" / "index.html"
    if not dist_index.exists():
        raise Failure(f"{role}: npm run build did not produce dist/index.html")
    print(f"[build:{role}] dist/index.html exists ({dist_index.stat().st_size} bytes)")
    return dist_index.read_text(encoding="utf-8")


def check_static_index(role: str, base_url: str) -> None:
    with urllib.request.urlopen(base_url + "/", timeout=10) as resp:
        status = resp.status
        html = resp.read().decode("utf-8", errors="replace")
    if status != 200 or 'id="root"' not in html or "/assets/" not in html:
        raise Failure(f"{role}: GET / did not serve the built React index.html (status={status})")


def print_results(results) -> int:
    for res in results:
        tag = "PASS" if res.ok else "FAIL"
        print(f"[{tag}] {res.name} — {res.detail}")
    ok = sum(1 for r in results if r.ok)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", default="./workspace")
    parser.add_argument("--reference", default="./reference")
    parser.add_argument("--rounds", type=int, default=None)
    parser.add_argument("--iterations", type=int, default=None)
    parser.add_argument("--p95-ms", type=float, default=None)
    parser.add_argument("--p95-quantile", type=float, default=None)
    parser.add_argument("--error-rate", type=float, default=None)
    parser.add_argument("--workspace-port", type=int, default=None)
    parser.add_argument("--reference-port", type=int, default=None)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--keep-artifacts", action="store_true")
    parser.add_argument("--license-file", default="LICENSE.md")
    args = parser.parse_args()

    cfg: VerifierConfig = load_config(
        {
            "rounds": args.rounds,
            "iterations": args.iterations,
            "p95_ms": args.p95_ms,
            "p95_quantile": args.p95_quantile,
            "max_error_rate": args.error_rate,
            "workspace_port": args.workspace_port,
            "reference_port": args.reference_port,
        }
    )

    workspace = (ROOT / args.workspace).resolve() if not Path(args.workspace).is_absolute() else Path(args.workspace)
    reference = (ROOT / args.reference).resolve() if not Path(args.reference).is_absolute() else Path(args.reference)

    node_version, _ = run_cmd(["node", "--version"], cwd=ROOT, timeout=30)
    npm_version, _ = run_cmd(["npm", "--version"], cwd=ROOT, timeout=30)
    print("== environment ==")
    print(f"node {node_version.strip()} | npm {npm_version.strip()} | python {sys.version.split()[0]}")
    print(f"platform {platform.platform()} | sqlite {sqlite3.sqlite_version}")
    print(
        f"config p95_ms={fmt_num(cfg.p95_ms)} p95_quantile={fmt_num(cfg.p95_quantile)} "
        f"error_rate={fmt_num(cfg.max_error_rate)} rounds={cfg.rounds} iterations={cfg.iterations} "
        f"ports ws={cfg.workspace_port} ref={cfg.reference_port}"
    )
    print(f"workspace={args.workspace} reference={args.reference}")

    for role, project in (("workspace", workspace), ("reference", reference)):
        for rel in ("package.json", "server/index.js", "db/run.js", "db/migrate.sql", "db/seed.sql", "src/data/loadOrders.js"):
            if not (project / rel).exists():
                raise Failure(f"{role}: missing required file {rel}")
        if not (project / "node_modules").exists():
            raise Failure(f"{role}: node_modules missing; run `npm install` in {args.workspace if role == 'workspace' else args.reference} first")

    require_port_free(cfg.workspace_port)
    require_port_free(cfg.reference_port)

    tmpdir = Path(tempfile.mkdtemp(prefix="verify-18947-"))
    ws_server = Server("workspace", workspace, cfg.workspace_port, tmpdir / "workspace.db", tmpdir)
    ref_server = Server("reference", reference, cfg.reference_port, tmpdir / "reference.db", tmpdir)
    trap_server = Server("trap", reference, cfg.reference_port, tmpdir / "reference.db", tmpdir)

    exit_code = 0
    try:
        print("\n== 1. fresh empty DB: migration up -> down -> up + seed ==")
        prepare_db("workspace", workspace, tmpdir / "workspace.db", tmpdir)
        prepare_db("reference", reference, tmpdir / "reference.db", tmpdir)

        print("\n== 2. start servers + frontend build/static ==")
        if not args.no_build:
            build_frontend("workspace", workspace, tmpdir)
            build_frontend("reference", reference, tmpdir)
        ws_server.start()
        print(f"[start:workspace] {sanitize(ws_server.startup_line, tmpdir)}")
        check_static_index("workspace", ws_server.url)
        print(f"[static:workspace] GET / -> 200 (built React index.html)")
        ref_server.start()
        print(f"[start:reference] {sanitize(ref_server.startup_line, tmpdir)}")
        check_static_index("reference", ref_server.url)
        print(f"[static:reference] GET / -> 200 (built React index.html)")

        print("\n== 3. functional assertions (12) on reference ==")
        functional = run_functional(ref_server.url, cfg)
        functional_ok = print_results(functional)

        print("\n== 4. regression assertions (6): workspace vs reference ==")
        regression = run_regression(ws_server.url, ref_server.url, cfg)
        regression_ok = print_results(regression)

        print("\n== 5. performance rounds (cold start per round) ==")
        ref_server.stop()
        rounds = []
        for round_index in range(1, cfg.rounds + 1):
            ref_server.start()
            print(f"[perf] round {round_index}: cold start -> {sanitize(ref_server.startup_line, tmpdir)}")
            round_data = run_round(ref_server.url, cfg)
            rounds.append(round_data)
            ls = round_data["list"]
            ds = round_data["detail"]
            print(
                f"[perf] round {round_index}: list P50={ls.p50_ms:.2f}ms P95={ls.p95_ms:.2f}ms "
                f"max={ls.max_ms:.2f}ms errors={ls.errors}/{ls.requests} | "
                f"detail P50={ds.p50_ms:.2f}ms P95={ds.p95_ms:.2f}ms "
                f"max={ds.max_ms:.2f}ms errors={ds.errors}/{ds.requests}"
            )
            ref_server.stop()
        perf = evaluate_rounds(rounds, cfg)
        print(
            f"[perf] summary: median list P95={perf.list_p95_ms:.2f}ms, "
            f"median detail P95={perf.detail_p95_ms:.2f}ms, "
            f"error_rate={perf.error_rate * 100:.4f}% ({perf.total_errors}/{perf.total_requests})"
        )
        for failure in perf.failures:
            print(f"[perf] FAILED: {failure}")

        print("\n== 6. trap checks (indexes / SQL plans / frontend N+1) ==")
        trap_server.start()
        print(f"[start:trap] {sanitize(trap_server.startup_line, tmpdir)}")
        ctx = TrapContext(
            cfg=cfg,
            reference_url=trap_server.url,
            workspace_url=ws_server.url,
            reference_db=str(tmpdir / "reference.db"),
            workspace_dir=str(workspace),
            reference_dir=str(reference),
            runner_path=str(ROOT / "verifier" / "frontend_runner.mjs"),
        )
        trap_results = run_trap(ctx)
        trap_ok = print_results(trap_results)
        trap_server.stop()

        print("\n== 7. license check ==")
        license_cmd = [
            sys.executable,
            "scripts/check_licenses.py",
            "--workspace",
            args.workspace,
            "--reference",
            args.reference,
            "--license-file",
            args.license_file,
        ]
        proc = subprocess.run(license_cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        print(sanitize((proc.stdout + proc.stderr).strip(), tmpdir))
        license_ok = proc.returncode == 0

        functional_pass = functional_ok == len(functional)
        regression_pass = regression_ok == len(regression)
        trap_pass = trap_ok == len(trap_results)
        error_pass = perf.error_rate <= cfg.max_error_rate

        print("\n== summary ==")
        print(f"functional: {functional_ok}/{len(functional)} passed")
        print(f"regression: {regression_ok}/{len(regression)} passed")
        print(
            f"perf: list median P95 {perf.list_p95_ms:.2f}ms (threshold {fmt_num(cfg.p95_ms)}ms), "
            f"detail median P95 {perf.detail_p95_ms:.2f}ms"
        )
        print(
            f"error_rate: {perf.error_rate * 100:.4f}% ({perf.total_errors}/{perf.total_requests}), "
            f"threshold {fmt_num(cfg.max_error_rate * 100)}%"
        )
        print(f"trap: {trap_ok}/{len(trap_results)} passed")
        print(f"license: {'passed' if license_ok else 'FAILED'}")

        if functional_pass and regression_pass and perf.passed and trap_pass and license_ok and error_pass:
            print(
                f"{functional_ok} functional passed, {regression_ok} regression passed, "
                f"perf P95 <= {fmt_num(cfg.p95_ms)}ms passed, "
                f"error_rate <= {fmt_num(cfg.max_error_rate * 100)}% passed"
            )
            exit_code = 0
        else:
            print(
                f"{functional_ok}/{len(functional)} functional passed, "
                f"{regression_ok}/{len(regression)} regression passed, "
                f"perf P95 <= {fmt_num(cfg.p95_ms)}ms {'passed' if perf.passed else 'FAILED'}, "
                f"error_rate <= {fmt_num(cfg.max_error_rate * 100)}% {'passed' if error_pass else 'FAILED'}, "
                f"trap {trap_ok}/{len(trap_results)} {'passed' if trap_pass else 'FAILED'}, "
                f"license {'passed' if license_ok else 'FAILED'}"
            )
            exit_code = 1
    finally:
        for srv in (ws_server, ref_server, trap_server):
            try:
                srv.stop()
            except Exception:
                pass
        if args.keep_artifacts:
            print(f"[artifacts] kept at {tmpdir}")
        else:
            shutil.rmtree(tmpdir, ignore_errors=True)
    return exit_code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Failure as exc:
        print(f"[FATAL] {exc}")
        sys.exit(2)
