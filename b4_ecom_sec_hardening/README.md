# b4_ecom_sec_hardening

Harbor task package: **B4 安全加固与合规改造 · 电商交易（困难）**.

## Layout

| Path | Purpose |
|---|---|
| `TASK.md` | Task statement, API contract, environment variables, acceptance rules |
| `workspace/` | Initial defective Spring Boot 3.2.12 + PostgreSQL 15 project and failing tests |
| `reference_solution/` | Fixed services/util and V2 security migration |
| `verifier/` | Grading, migration, concurrency, mutation, hardcode scan, acceptance self-tests |
| `MILESTONES.md` / `DEPENDENCY_GRAPH.md` | Milestones, checkpoints, dependency graph |
| `AUDIT.md` / `SOURCES.md` / `LICENSE.md` | Model trial + anti-cheat audit, source provenance, licenses |

## Quick start

```bash
# From the repository root:
docker compose -f b4_ecom_sec_hardening/docker-compose.yml up -d db
bash b4_ecom_sec_hardening/verifier/run.sh
```

The verifier auto-detects an existing PostgreSQL (default `localhost:5432`), otherwise tries
Docker, otherwise starts a local ephemeral cluster with `initdb`/`pg_ctl`.

See the delivery report at `../docs/orders/17191.md` for actual command outputs and the
acceptance-criteria-to-test table.
