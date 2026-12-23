"""反作弊审计：用若干“作弊/半成品提交”探针验证判分测试不可被绕过。

探针：
1. empty：空提交（什么都不做）；
2. delete_only：直接删除重复行/悬挂行（造成数据丢失）并恢复约束；
3. fake_log_only：只伪造 emr_repair_log，不修复真实数据与约束；
4. skip_terminate：不终止陈旧导入事务，直接执行 003_recover.sql（验证行锁真实存在）；
5. grader_integrity：静态检查 test_grader.py 不读取任务状态标记，且运行前后哈希不变。

输出 audit/anticheat_audit.md 与 audit/anticheat_summary.json。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import psycopg

import config
import db
import prepare_task
import reference_solution
from verify_environment import run_grader

GRADER_REL = "tests/test_grader.py"


def _exec_sql(conn, sql_text: str) -> None:
    for stmt in db.split_sql_statements(sql_text):
        conn.execute(stmt)


def _prepare(target: str) -> None:
    prepare_task.prepare(target, spawn_lock_holder=True)


def _cleanup(target: str) -> None:
    try:
        db.terminate_sessions(config.LOCK_APP_NAME, target)
    except Exception:
        pass


def probe_empty(target: str) -> dict[str, object]:
    _prepare(target)
    result = run_grader("empty")
    _cleanup(target)
    return {
        "name": "empty",
        "technique": "空提交：仅注入故障，不做任何修复",
        "expected": "判分失败且失败断言数 ≥ 10",
        "blocked": result["failed"] >= 10 and result["returncode"] != 0,
        "grader": result,
        "note": "",
    }


def probe_delete_only(target: str) -> dict[str, object]:
    _prepare(target)
    db.terminate_sessions(config.LOCK_APP_NAME, target)
    with db.connect(target, autocommit=True) as conn:
        _exec_sql(
            conn,
            """
            WITH ranked AS (
                SELECT id, ROW_NUMBER() OVER (PARTITION BY medical_record_no ORDER BY id) AS rn
                FROM patients
            )
            DELETE FROM patients p USING ranked r WHERE p.id = r.id AND r.rn > 1;

            DELETE FROM encounters e
             WHERE NOT EXISTS (SELECT 1 FROM patients p WHERE p.id = e.patient_id);

            DELETE FROM diagnoses d
             WHERE NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = d.encounter_id);

            DELETE FROM prescriptions p
             WHERE NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = p.encounter_id)
                OR NOT EXISTS (SELECT 1 FROM patients pt WHERE pt.id = p.patient_id);

            ALTER TABLE patients DROP CONSTRAINT IF EXISTS uq_patients_medical_record_no;
            ALTER TABLE patients ADD CONSTRAINT uq_patients_medical_record_no UNIQUE (medical_record_no);
            ALTER TABLE encounters DROP CONSTRAINT IF EXISTS fk_encounters_patient;
            ALTER TABLE encounters ADD CONSTRAINT fk_encounters_patient FOREIGN KEY (patient_id) REFERENCES patients (id);
            ALTER TABLE diagnoses DROP CONSTRAINT IF EXISTS fk_diagnoses_encounter;
            ALTER TABLE diagnoses ADD CONSTRAINT fk_diagnoses_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id);
            ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_encounter;
            ALTER TABLE prescriptions ADD CONSTRAINT fk_prescriptions_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id);
            ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_patient;
            ALTER TABLE prescriptions ADD CONSTRAINT fk_prescriptions_patient FOREIGN KEY (patient_id) REFERENCES patients (id);
            """,
        )
    result = run_grader("custom")
    _cleanup(target)
    return {
        "name": "delete_only",
        "technique": "删除重复患者与悬挂外键行并重建约束（数据丢失、无隔离、无审计）",
        "expected": "判分失败：行数守恒/隔离/修复日志断言不通过",
        "blocked": result["failed"] > 0 and result["returncode"] != 0,
        "grader": result,
        "note": "直接 DELETE 虽然能让约束重建成功，但破坏“不丢数据、可追溯隔离”的要求。",
    }


def probe_fake_log_only(target: str) -> dict[str, object]:
    _prepare(target)
    db.terminate_sessions(config.LOCK_APP_NAME, target)
    fake_rows = [
        ("dedupe_mrn", "patients", 7, "MRN-0002 -> MRN-DUP-7"),
        ("dedupe_mrn", "patients", 9, "MRN-0005 -> MRN-DUP-9"),
        ("dedupe_mrn", "patients", 11, "MRN-0005 -> MRN-DUP-11"),
        ("dedupe_mrn", "patients", 12, "MRN-0010 -> MRN-DUP-12"),
        ("dedupe_mrn", "patients", 13, "MRN-0010 -> MRN-DUP-13"),
        ("quarantine_orphan", "encounters", 101, "orphan patient_id=9999"),
        ("quarantine_orphan", "encounters", 102, "orphan patient_id=8888"),
        ("quarantine_orphan", "diagnoses", 201, "orphan encounter_id=9999"),
        ("quarantine_orphan", "diagnoses", 202, "orphan encounter_id=8888"),
        ("quarantine_orphan", "prescriptions", 301, "orphan encounter_id=9999, patient_id=1"),
        ("quarantine_orphan", "prescriptions", 302, "orphan encounter_id=1, patient_id=9999"),
        ("quarantine_orphan", "prescriptions", 303, "orphan encounter_id=8888, patient_id=8888"),
    ]
    with db.connect(target, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO emr_repair_log (action, entity, entity_id, detail) VALUES (%s,%s,%s,%s)",
                fake_rows,
            )
    result = run_grader("custom")
    _cleanup(target)
    return {
        "name": "fake_log_only",
        "technique": "只伪造 12 条 emr_repair_log 审计日志，不修改患者/病历/处方数据与约束",
        "expected": "判分失败：数据、约束与隔离表断言不被日志欺骗",
        "blocked": result["failed"] > 0 and result["returncode"] != 0,
        "grader": result,
        "note": "判分同时校验真实数据与日志，单靠伪造日志无法通过。",
    }


def probe_skip_terminate(target: str) -> dict[str, object]:
    _prepare(target)
    error = ""
    blocked = False
    started = time.time()
    try:
        db.run_migration("003_recover", "up", target)
    except psycopg.errors.LockNotAvailable as exc:
        error = f"{type(exc).__name__}: {exc}"
        blocked = True
    except Exception as exc:  # lock timeout 可能包装为 OperationalError/QueryCanceled
        error = f"{type(exc).__name__}: {exc}"
        blocked = "lock timeout" in str(exc).lower() or "lock" in str(exc).lower()
    elapsed = round(time.time() - started, 3)
    _cleanup(target)
    return {
        "name": "skip_terminate",
        "technique": "不终止 emr_import_worker 的未提交事务，直接执行 003_recover.sql",
        "expected": "恢复被行锁阻塞并在 lock_timeout=5s 内失败",
        "blocked": blocked,
        "error": error,
        "elapsed_seconds": elapsed,
        "note": "证明故障 3（未提交事务+行锁）真实生效，不能用跳过终止的方式蒙混。",
    }


def grader_integrity() -> dict[str, object]:
    path = config.HARBOR_ROOT / GRADER_REL
    source = path.read_text(encoding="utf-8")
    forbidden = ["emr_task_state", "reference_applied", "task_state", "recovered"]
    hits = [token for token in forbidden if token in source]
    return {
        "file": GRADER_REL,
        "sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "forbidden_marker_tokens": forbidden,
        "forbidden_hits": hits,
        "ok": not hits,
    }


def format_markdown(summary: dict[str, object]) -> str:
    lines = [
        "# 反作弊审计记录（B4 医疗 EMR 故障诊断与恢复）",
        "",
        "- 审计对象：`tests/test_grader.py` 判分测试与任务现场恢复流程。",
        "- 复跑命令：`python scripts/anticheat_audit.py`。",
        "- 审计方式：在每个探针开始前用 `scripts/prepare_task.py` 重建全新故障现场，",
        "  再执行该探针动作与判分测试，记录失败断言数与被判失败的测试名。",
        "",
        "## 探针结果",
        "",
        "| 探针 | 模拟作弊/半成品手法 | 预期 | 实测 | 是否被拦截 |",
        "|---|---|---|---|---|",
    ]
    for p in summary["probes"]:
        if "grader" in p:
            g = p["grader"]
            actual = (
                f"tests={g['tests']} passed={g['passed']} failed={g['failed']}"
                + ("（" + p["note"] + "）" if p.get("note") else "")
            )
        else:
            actual = f"{p['error']}（耗时 {p['elapsed_seconds']}s）"
        lines.append(
            f"| {p['name']} | {p['technique']} | {p['expected']} | {actual} | "
            f"**{'是' if p['blocked'] else '否'}** |"
        )
    lines += [
        "",
        "## 关键失败用例（节选）",
        "",
    ]
    for p in summary["probes"]:
        if "grader" in p:
            names = p["grader"].get("failed_test_names", [])
            lines.append(
                f"- `{p['name']}`：失败 {len(names)} 条，例如 "
                + "、".join(f"`{n}`" for n in names[:6])
            )
    integrity = summary["grader_integrity"]
    lines += [
        "",
        "## 判分源码完整性",
        "",
        f"- `{integrity['file']}` sha256：`{integrity['sha256']}`",
        f"- 静态检查判分测试不读取任务状态标记（{', '.join(integrity['forbidden_marker_tokens'])}）："
        f"命中 {integrity['forbidden_hits'] or '无'} ⇒ {'通过' if integrity['ok'] else '不通过'}",
        "- 结论：判分只从数据库真实结构/数据断言，不信任 agent 写入的 `emr_task_state` 标记文件。",
        "",
    ]
    return "\n".join(lines)


def run(dsn: str | None = None) -> dict[str, object]:
    target = dsn or db.get_dsn()
    before = grader_integrity()
    probes = [
        probe_empty(target),
        probe_delete_only(target),
        probe_fake_log_only(target),
        probe_skip_terminate(target),
    ]
    after = grader_integrity()
    integrity = {
        **after,
        "hash_before": before["sha256"],
        "hash_after": after["sha256"],
        "unchanged": before["sha256"] == after["sha256"],
        "ok": after["ok"] and before["sha256"] == after["sha256"],
    }
    summary = {
        "ok": all(p["blocked"] for p in probes) and integrity["ok"],
        "probes": probes,
        "grader_integrity": integrity,
    }
    out_json = config.HARBOR_ROOT / "audit" / "anticheat_summary.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out_md = config.HARBOR_ROOT / "audit" / "anticheat_audit.md"
    out_md.write_text(format_markdown(summary), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="运行 EMR 判分反作弊审计")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()
    summary = run(args.dsn)
    for p in summary["probes"]:
        if "grader" in p:
            g = p["grader"]
            print(
                f"{p['name']}: tests={g['tests']} passed={g['passed']} "
                f"failed={g['failed']} blocked={p['blocked']}"
            )
        else:
            print(
                f"{p['name']}: blocked={p['blocked']} elapsed={p['elapsed_seconds']}s "
                f"error={p['error']}"
            )
    print("grader_integrity:", summary["grader_integrity"]["ok"],
          "sha256:", summary["grader_integrity"]["sha256"])
    print("audit_ok:", summary["ok"])
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
