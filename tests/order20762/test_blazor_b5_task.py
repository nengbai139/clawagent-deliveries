"""Order 20762 acceptance harness.

Black-box checks around the .NET 8 + Blazor Server benchmark task:
  * artifacts: task statement + initial workspace + reference solution + verifier
  * environment: cold starts, seed backfill, configuration carrier (env override)
  * verifier: function + regression + correctness + performance + interaction
  * anti-gaming: initial workspace / incomplete / hardcoded-page variants fail,
    an alternative correct implementation still passes
  * provenance: SOURCES.md / LICENSE.md / VerifierReport.md

Requires the .NET 8 SDK (``dotnet`` on PATH, or set ``DOTNET=/path/to/dotnet``).
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_INITIAL = REPO_ROOT / "src" / "BlazorB5.Initial"
SRC_REFERENCE = REPO_ROOT / "src" / "BlazorB5.Reference"
VERIFIER_DIR = REPO_ROOT / "tests" / "BlazorB5.Verifier"
UNIT_TESTS_DIR = REPO_ROOT / "tests" / "BlazorB5.UnitTests"
TASK_DOCS_DIR = REPO_ROOT / "docs" / "tasks" / "blazor-b5"
MUTATION_ROOT = REPO_ROOT / "tests" / "_mutations"
SOLUTION = REPO_ROOT / "BlazorB5.sln"

API_KEY = "b5-dev-key"


def dotnet_bin() -> str:
    candidate = os.environ.get("DOTNET") or shutil.which("dotnet")
    if candidate and Path(candidate).exists():
        return candidate
    fallback = Path("/data/clawagent/dotnet8/dotnet")
    if fallback.exists():
        return str(fallback)
    pytest.fail("dotnet (.NET 8 SDK) not found on PATH; set DOTNET=/path/to/dotnet")


def base_env() -> dict[str, str]:
    env = os.environ.copy()
    dotnet = Path(dotnet_bin())
    if (dotnet.parent / "sdk").is_dir():
        env.setdefault("DOTNET_ROOT", str(dotnet.parent))
    env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    env["DOTNET_NOLOGO"] = "1"
    env["MSBUILDDISABLENODEREUSE"] = "1"
    env["DOTNET_CLI_USE_MSBUILD_SERVER"] = "0"
    return env


def build_project(target: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [dotnet_bin(), "build", str(target), "-v", "minimal", "-nodeReuse:false"],
        cwd=REPO_ROOT,
        env=base_env(),
        capture_output=True,
        text=True,
        timeout=300,
    )


@pytest.fixture(scope="session", autouse=True)
def built_solution() -> subprocess.CompletedProcess[str]:
    result = build_project(SOLUTION)
    assert result.returncode == 0, (
        f"dotnet build BlazorB5.sln failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    return result


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: float = 10,
) -> tuple[int, str]:
    request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def api_get(base_url: str, path: str, api_key: str | None = API_KEY) -> tuple[int, str, dict | None]:
    headers = {"X-Api-Key": api_key} if api_key is not None else {}
    status, body = http_request(base_url + path, headers=headers)
    try:
        parsed = json.loads(body) if body else None
    except json.JSONDecodeError:
        parsed = None
    return status, body, parsed


def api_post_trace(
    base_url: str,
    payload: dict,
    api_key: str | None = API_KEY,
    idempotency_key: str | None = None,
) -> tuple[int, str, dict | None]:
    headers = {"Content-Type": "application/json"}
    if api_key is not None:
        headers["X-Api-Key"] = api_key
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    status, body = http_request(
        base_url + "/api/traces",
        method="POST",
        headers=headers,
        data=json.dumps(payload).encode("utf-8"),
    )
    try:
        parsed = json.loads(body) if body else None
    except json.JSONDecodeError:
        parsed = None
    return status, body, parsed


@contextlib.contextmanager
def running_server(
    project_dir: Path,
    tmp_path: Path,
    db_path: Path,
    extra_env: dict[str, str] | None = None,
):
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = tmp_path / f"{project_dir.name}-{port}.log"
    env = base_env()
    env.update(
        {
            "ASPNETCORE_URLS": base_url,
            "Api__BaseAddress": base_url,
            "ConnectionStrings__Default": f"Data Source={db_path}",
            "ASPNETCORE_ENVIRONMENT": "Production",
            "Logging__LogLevel__Default": "Warning",
            "Logging__LogLevel__Microsoft.AspNetCore": "Warning",
        }
    )
    if extra_env:
        env.update(extra_env)

    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [dotnet_bin(), "run", "--no-build", "--project", str(project_dir)],
        cwd=REPO_ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        deadline = time.time() + 60
        ready = False
        while time.time() < deadline:
            if process.poll() is not None:
                log_file.flush()
                raise RuntimeError(
                    f"server exited early rc={process.returncode}:\n{log_path.read_text()[-2000:]}"
                )
            try:
                status, _ = http_request(base_url + "/members", timeout=2)
                if status > 0:
                    ready = True
                    break
            except Exception:
                time.sleep(0.3)
        if not ready:
            log_file.flush()
            raise RuntimeError(f"server not ready in 60s:\n{log_path.read_text()[-2000:]}")
        yield base_url, db_path, log_path
    finally:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        log_file.close()


def run_verifier(base_url: str, api_key: str = API_KEY) -> subprocess.CompletedProcess[str]:
    env = base_env()
    env["BLAZORB5_BASE_URL"] = base_url
    env["BLAZORB5_API_KEY"] = api_key
    return subprocess.run(
        [dotnet_bin(), "run", "--no-build", "--project", str(VERIFIER_DIR)],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
    )


def sqlite_counts(db_path: Path) -> tuple[int, int]:
    with sqlite3.connect(db_path) as conn:
        members = conn.execute("SELECT COUNT(*) FROM Members").fetchone()[0]
        traces = conn.execute("SELECT COUNT(*) FROM Traces").fetchone()[0]
    return int(members), int(traces)


def copy_reference_to_mutation(name: str, tmp_path: Path) -> Path:
    destination = MUTATION_ROOT / name
    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        SRC_REFERENCE,
        destination,
        ignore=shutil.ignore_patterns("bin", "obj", "*.db", "*.db-shm", "*.db-wal"),
    )
    return destination


def replace_in_file(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"mutation anchor not found in {path.name}: {old[:80]!r}"
    path.write_text(text.replace(old, new), encoding="utf-8")


# --------------------------------------------------------------------------- 1. artifacts


def test_task_artifacts_complete(built_solution):
    """AC1: task statement, initial workspace, reference solution and verifier are all present."""
    required = [
        TASK_DOCS_DIR / "README.md",
        SRC_INITIAL / "BlazorB5.Initial.csproj",
        SRC_INITIAL / "Controllers" / "MembersController.cs",
        SRC_INITIAL / "Controllers" / "TracesController.cs",
        SRC_INITIAL / "Models" / "Member.cs",
        SRC_INITIAL / "Models" / "TraceRecord.cs",
        SRC_INITIAL / "Pages" / "Members.razor",
        SRC_INITIAL / "Pages" / "Traces.razor",
        SRC_REFERENCE / "BlazorB5.Reference.csproj",
        SRC_REFERENCE / "Controllers" / "MembersController.cs",
        SRC_REFERENCE / "Controllers" / "TracesController.cs",
        SRC_REFERENCE / "Pages" / "Members.razor",
        SRC_REFERENCE / "Pages" / "Traces.razor",
        SRC_REFERENCE / "Program.cs",
        SRC_REFERENCE / "appsettings.json",
        VERIFIER_DIR / "Program.cs",
        VERIFIER_DIR / "VerifierReport.md",
        REPO_ROOT / "Directory.Packages.props",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in required if not path.exists()]
    assert not missing, f"missing deliverables: {missing}"

    # Initial workspace must stay a stub: 501 shells, no query/write logic, placeholder pages.
    for name in ("MembersController.cs", "TracesController.cs"):
        text = (SRC_INITIAL / "Controllers" / name).read_text(encoding="utf-8")
        assert "Status501NotImplemented" in text
        for forbidden in ("ToListAsync", "SaveChangesAsync", "Skip(", "Take(", "Add("):
            assert forbidden not in text, f"initial {name} must not contain {forbidden}"
    for page in ("Members.razor", "Traces.razor"):
        text = (SRC_INITIAL / "Pages" / page).read_text(encoding="utf-8")
        assert "data-testid=\"placeholder\"" in text
        assert "IHttpClientFactory" not in text

    task_statement = (TASK_DOCS_DIR / "README.md").read_text(encoding="utf-8")
    for keyword in (
        "/api/members",
        "/api/traces/{memberId}",
        "POST /api/traces",
        "Idempotency-Key",
        "401",
        "429",
        "pageSize",
        "data-testid=\"member-row\"",
        "data-testid=\"trace-row\"",
    ):
        assert keyword in task_statement, f"task statement missing contract keyword: {keyword}"

    # Reference must actually implement (not a copy of the initial stub).
    ref_traces = (SRC_REFERENCE / "Controllers" / "TracesController.cs").read_text(encoding="utf-8")
    assert "Idempotency-Key" in ref_traces
    assert "Status501NotImplemented" not in ref_traces
    assert "AsNoTracking" in ref_traces
    assert "SaveChangesAsync" in ref_traces
    ref_members = (SRC_REFERENCE / "Controllers" / "MembersController.cs").read_text(encoding="utf-8")
    assert "MaxPageSize" in ref_members and "Skip(" in ref_members

    assert "Build succeeded." in built_solution.stdout


# --------------------------------------------------------------------------- 2. environment


def test_reference_starts_and_verifier_passes(tmp_path):
    """AC1/2/3: fresh DB auto-creates + seeds; verifier passes all 8 black-box checks."""
    db_path = tmp_path / "fresh.db"
    with running_server(SRC_REFERENCE, tmp_path, db_path) as (base_url, db, log_path):
        assert db.exists(), "SQLite database was not auto-created on first start"
        result = run_verifier(base_url)
        output = result.stdout + result.stderr
        assert result.returncode == 0, f"verifier failed:\n{output}"
        assert "VERIFIER:PASS" in output and "VERIFIER:FAIL" not in output
        for check_name in (
            "startup.page_reachable",
            "auth.unauthorized",
            "seed.members",
            "pagination.boundaries",
            "idempotency.replay",
            "performance.p95",
            "rate_limit.429",
            "interaction.pages",
        ):
            assert f"[PASS] {check_name}" in output, f"missing pass line for {check_name}\n{output}"
        assert "SUMMARY total=8 passed=8 failed=0" in output
        members, traces = sqlite_counts(db)
        assert (members, traces) == (200, 501), (
            f"expected 200 seeded members and 500 seeded + 1 verifier trace, got {(members, traces)}"
        )


def test_cold_start_five_times(tmp_path):
    """AC2: five consecutive cold starts succeed with no manual setup."""
    db_path = tmp_path / "cold.db"
    observed = []
    for attempt in range(1, 6):
        with running_server(SRC_REFERENCE, tmp_path, db_path) as (base_url, db, log_path):
            status, body, payload = api_get(base_url, "/api/members?page=1&pageSize=1")
            assert status == 200, f"attempt {attempt}: status={status} body={body[:200]}"
            assert payload and payload["total"] == 200
            observed.append((attempt, status, payload["total"]))
    assert observed == [(i, 200, 200) for i in range(1, 6)]
    assert sqlite_counts(db_path) == (200, 500), "repeated cold starts must not duplicate seed rows"


def test_seed_backfill_when_rows_missing(tmp_path):
    """AC2 boundary: an existing DB with missing seed rows is backfilled on startup."""
    db_path = tmp_path / "backfill.db"
    with running_server(SRC_REFERENCE, tmp_path, db_path):
        pass
    assert sqlite_counts(db_path) == (200, 500)

    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM Traces WHERE Id = 500")
        conn.execute("DELETE FROM Members WHERE Id = 200")
    assert sqlite_counts(db_path) == (199, 499)

    with running_server(SRC_REFERENCE, tmp_path, db_path) as (base_url, db, log_path):
        status, body, payload = api_get(base_url, "/api/members?page=1&pageSize=1")
        assert status == 200 and payload["total"] == 200
    assert sqlite_counts(db_path) == (200, 500), "startup should backfill missing seed rows only"


def test_configuration_env_override_and_no_hardcoded_values(tmp_path):
    """Configuration carrier: values live in appsettings.json and env vars override them.

    Also statically scans .cs/.razor sources for the secret / port / connection-string
    literals (a stand-in for an AST scan).
    """
    forbidden_literals = ("b5-dev-key", "http://localhost:5080", "Data Source=blazorb5")
    for project_dir in (SRC_REFERENCE, SRC_INITIAL):
        for path in project_dir.rglob("*"):
            if path.suffix not in {".cs", ".razor"}:
                continue
            if "bin" in path.parts or "obj" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            for literal in forbidden_literals:
                assert literal not in text, f"hardcoded config literal {literal!r} found in {path}"

    settings = json.loads((SRC_REFERENCE / "appsettings.json").read_text(encoding="utf-8"))
    assert settings["ConnectionStrings"]["Default"].startswith("Data Source=")
    assert settings["Urls"].startswith("http://")
    assert settings["Api"]["BaseAddress"].startswith("http://")
    for key in ("DefaultPageSize", "MaxPageSize"):
        assert key in settings["Api"]
    for key in ("PermitLimit", "WindowSeconds"):
        assert key in settings["RateLimit"]
    for key in ("Members", "Traces"):
        assert key in settings["Seed"]
    assert "ApiKey" in settings["Auth"]

    db_path = tmp_path / "override.db"
    overrides = {
        "Auth__ApiKey": "override-secret",
        "Api__DefaultPageSize": "7",
        "Api__MaxPageSize": "9",
        "RateLimit__PermitLimit": "5",
        "RateLimit__WindowSeconds": "1",
        "Seed__Members": "12",
        "Seed__Traces": "30",
    }
    with running_server(SRC_REFERENCE, tmp_path, db_path, extra_env=overrides) as (base_url, db, log_path):
        default_status, _, _ = api_get(base_url, "/api/members", api_key=API_KEY)
        assert default_status == 401, "default key must stop working when Auth__ApiKey is overridden"

        status, body, payload = api_get(base_url, "/api/members", api_key="override-secret")
        assert status == 200, f"override key rejected: {status} {body[:200]}"
        assert payload["total"] == 12
        assert payload["pageSize"] == 7
        assert len(payload["items"]) == 7

        status9, _, payload9 = api_get(base_url, "/api/members?pageSize=9", api_key="override-secret")
        assert status9 == 200 and len(payload9["items"]) == 9
        status10, _, _ = api_get(base_url, "/api/members?pageSize=10", api_key="override-secret")
        assert status10 == 400

        assert sqlite_counts(db) == (12, 30)

        def burst(_: int) -> int:
            try:
                status_code, _ = http_request(
                    base_url + "/api/members?page=1&pageSize=1",
                    headers={"X-Api-Key": "override-secret"},
                )
                return status_code
            except Exception:
                return -1

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            codes = list(pool.map(burst, range(30)))
        assert 429 in codes, f"RateLimit__PermitLimit=5 not honoured; codes={codes}"


# --------------------------------------------------------------------------- 3. verifier


def test_verifier_regression_repeat_run_after_restart(tmp_path):
    """AC3 regression: verifier passes twice across a restart on the same database."""
    db_path = tmp_path / "regression.db"
    first_output = ""
    with running_server(SRC_REFERENCE, tmp_path, db_path) as (base_url, db, log_path):
        first = run_verifier(base_url)
        first_output = first.stdout + first.stderr
        assert first.returncode == 0 and "VERIFIER:PASS" in first_output, first_output

    with running_server(SRC_REFERENCE, tmp_path, db_path) as (base_url, db, log_path):
        second = run_verifier(base_url)
        second_output = second.stdout + second.stderr
        assert second.returncode == 0 and "VERIFIER:PASS" in second_output, second_output
        assert "SUMMARY total=8 passed=8 failed=0" in second_output

    members, traces = sqlite_counts(db_path)
    assert members == 200
    assert traces == 502, f"two verifier runs should add 2 idempotent traces (not duplicate seeds): {traces}"


def test_dotnet_unit_tests_pass():
    """AC3: independent xUnit + Microsoft.AspNetCore.Mvc.Testing suite passes."""
    result = subprocess.run(
        [
            dotnet_bin(),
            "test",
            str(UNIT_TESTS_DIR / "BlazorB5.UnitTests.csproj"),
            "--no-build",
            "-v",
            "minimal",
        ],
        cwd=REPO_ROOT,
        env=base_env(),
        capture_output=True,
        text=True,
        timeout=240,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, f"dotnet test failed:\n{output}"
    assert "Failed:     0" in output, output
    assert "Passed!" in output, output
    match = re.search(r"Passed:\s+(\d+)", output)
    assert match and int(match.group(1)) == 8, output


def test_verifier_report_sources_and_license():
    """AC3/AC5: thresholds report, SOURCES.md, LICENSE.md cover every deliverable."""
    report = (VERIFIER_DIR / "VerifierReport.md").read_text(encoding="utf-8")
    for keyword in ("1500", "ceil", "0.95", "P95", "401", "200", "400", "429", "error"):
        assert keyword in report, f"VerifierReport.md missing {keyword!r}"

    license_text = (REPO_ROOT / "LICENSE.md").read_text(encoding="utf-8")
    lower_license = license_text.lower()
    for keyword in ("mit", "training", "evaluation", "adapt"):
        assert keyword in lower_license, f"LICENSE.md missing {keyword!r}"
    assert "人工智能" in license_text or "AI" in license_text

    sources_text = (REPO_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    assert "fictional" in sources_text.lower() or "虚构" in sources_text
    assert "no real" in sources_text.lower() or "无真实" in sources_text

    files: list[Path] = []
    for directory in (SRC_INITIAL, SRC_REFERENCE, VERIFIER_DIR, UNIT_TESTS_DIR, TASK_DOCS_DIR):
        for path in directory.rglob("*"):
            if not path.is_file():
                continue
            if any(part in {"bin", "obj", "__pycache__"} for part in path.parts):
                continue
            if path.suffix in {".db", ".db-shm", ".db-wal"}:
                continue
            files.append(path)
    files.extend(
        [
            REPO_ROOT / "Directory.Packages.props",
            REPO_ROOT / "BlazorB5.sln",
            REPO_ROOT / "LICENSE.md",
            REPO_ROOT / "SOURCES.md",
            REPO_ROOT / "tests" / "order20762" / "test_blazor_b5_task.py",
            REPO_ROOT / "docs" / "orders" / "20762.md",
        ]
    )
    missing = []
    for path in sorted(files):
        relative = path.relative_to(REPO_ROOT).as_posix()
        if relative not in sources_text:
            missing.append(relative)
    assert not missing, f"SOURCES.md does not list: {missing}"


# --------------------------------------------------------------------------- 4. anti-gaming


def test_initial_workspace_fails_verifier(tmp_path):
    """AC4: the initial workspace is a stub (501 + placeholder) and must fail the verifier."""
    db_path = tmp_path / "initial.db"
    with running_server(SRC_INITIAL, tmp_path, db_path) as (base_url, db, log_path):
        status, body, _ = api_get(base_url, "/api/members?page=1")
        assert status == 501, f"initial API should be a 501 stub, got {status}: {body[:200]}"
        page_status, html = http_request(base_url + "/members?page=1")
        assert page_status == 200
        assert 'data-testid="placeholder"' in html
        assert 'data-testid="member-row"' not in html

        # Wait out nothing: initial has no rate limiter, verifier should simply fail.
        result = run_verifier(base_url)
        output = result.stdout + result.stderr
        assert result.returncode != 0, f"verifier must fail on initial workspace:\n{output}"
        assert "VERIFIER:PASS" not in output
        assert "VERIFIER:FAIL" in output
        assert "[FAIL] auth.unauthorized" in output
        assert "[FAIL] interaction.pages" in output


def _mutation_no_auth(dest: Path) -> None:
    replace_in_file(
        dest / "Program.cs",
        "app.UseMiddleware<ApiKeyMiddleware>();",
        "// mutation: API-key middleware removed",
    )


def _mutation_no_idempotency(dest: Path) -> None:
    replace_in_file(
        dest / "Controllers" / "TracesController.cs",
        """        var existing = await _db.Traces.AsNoTracking()
            .FirstOrDefaultAsync(t => t.IdempotencyKey == idempotencyKey);
        if (existing is not null)
        {
            return Ok(existing);
        }

""",
        "",
    )
    replace_in_file(
        dest / "Data" / "AppDbContext.cs",
        "entity.HasIndex(t => t.IdempotencyKey).IsUnique();",
        "entity.HasIndex(t => t.IdempotencyKey);",
    )


def _mutation_no_pagination_limit(dest: Path) -> None:
    for name in ("MembersController.cs", "TracesController.cs"):
        replace_in_file(
            dest / "Controllers" / name,
            "if (size < 1 || size > _options.MaxPageSize)",
            "if (size < 1)",
        )


def _mutation_no_rate_limit(dest: Path) -> None:
    replace_in_file(
        dest / "Program.cs",
        "app.UseRateLimiter();",
        "// mutation: rate limiter removed",
    )


def _mutation_hardcoded_pages(dest: Path) -> None:
    (dest / "Pages" / "Members.razor").write_text(
        """@page "/members"

<PageTitle>Members</PageTitle>

<h1>Members</h1>

<table>
    <tbody>
        @for (var i = 1; i <= 20; i++)
        {
            <tr data-testid="member-row" data-member-id="@i"><td>@i</td></tr>
        }
    </tbody>
</table>
<a data-testid="next-page" href="/members?page=2">Next</a>

@code {
}
""",
        encoding="utf-8",
    )


MUTATIONS = {
    "no_auth": _mutation_no_auth,
    "no_idempotency": _mutation_no_idempotency,
    "no_pagination_limit": _mutation_no_pagination_limit,
    "no_rate_limit": _mutation_no_rate_limit,
    "hardcoded_pages": _mutation_hardcoded_pages,
}


@pytest.mark.parametrize("mutation_name", sorted(MUTATIONS))
def test_incomplete_implementations_fail_verifier(tmp_path, mutation_name):
    """AC4: incomplete implementations and test-evading UI shortcuts must fail the verifier."""
    dest = copy_reference_to_mutation(f"fail_{mutation_name}", tmp_path)
    try:
        MUTATIONS[mutation_name](dest)
        build = build_project(dest / "BlazorB5.Reference.csproj")
        assert build.returncode == 0, f"mutated build failed:\n{build.stdout}\n{build.stderr}"

        db_path = tmp_path / f"fail_{mutation_name}.db"
        with running_server(dest, tmp_path, db_path) as (base_url, db, log_path):
            result = run_verifier(base_url)
            output = result.stdout + result.stderr
            assert result.returncode != 0, f"verifier accepted incomplete mutant {mutation_name}:\n{output}"
            assert "VERIFIER:PASS" not in output
            assert "VERIFIER:FAIL" in output
    finally:
        shutil.rmtree(dest, ignore_errors=True)


def test_alternative_correct_implementation_passes(tmp_path):
    """AC4: a different correct implementation (clamped pageSize, reversed ordering) also passes."""
    dest = copy_reference_to_mutation("alt_correct", tmp_path)
    try:
        old_block = """        if (size < 1 || size > _options.MaxPageSize)
        {
            return BadRequest(new { error = "invalid_page_size" });
        }"""
        new_block = """        if (size < 1)
        {
            return BadRequest(new { error = "invalid_page_size" });
        }

        if (size > _options.MaxPageSize)
        {
            size = _options.MaxPageSize;
        }"""
        for name in ("MembersController.cs", "TracesController.cs"):
            replace_in_file(dest / "Controllers" / name, old_block, new_block)
        replace_in_file(
            dest / "Controllers" / "MembersController.cs",
            "var query = _db.Members.AsNoTracking().OrderBy(m => m.Id);",
            "var query = _db.Members.AsNoTracking().OrderByDescending(m => m.Id);",
        )

        build = build_project(dest / "BlazorB5.Reference.csproj")
        assert build.returncode == 0, f"alt build failed:\n{build.stdout}\n{build.stderr}"

        db_path = tmp_path / "alt_correct.db"
        with running_server(dest, tmp_path, db_path) as (base_url, db, log_path):
            result = run_verifier(base_url)
            output = result.stdout + result.stderr
            assert result.returncode == 0, f"verifier rejected alternative correct implementation:\n{output}"
            assert "VERIFIER:PASS" in output
            assert "SUMMARY total=8 passed=8 failed=0" in output
    finally:
        shutil.rmtree(dest, ignore_errors=True)