"""模型试做：把故障现场诊断快照交给评审可用模型，要求输出结构化恢复计划，
由受限执行器在全新故障库上执行，再用 tests/test_grader.py 判分并记录结果。

- 支持 Anthropic Messages 协议（默认，读取 EMR_TRIAL_API_BASE/EMR_TRIAL_API_KEY
  或回退到 ANTHROPIC_BASE_URL/ANTHROPIC_AUTH_TOKEN）与 OpenAI Chat Completions 协议；
- 无密钥时可显式使用 --offline-baseline（确定性非 LLM 基线，用于复现执行器与判分链路）。

输出：audit/ai_trial.md、audit/ai_trial_raw.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

import config
import db
import prepare_task
from inspect_state import inspect as inspect_state
from verify_environment import run_grader

TZ = timezone(timedelta(hours=8))

SYSTEM_PROMPT = (
    "你是医院 EMR 数据库的故障诊断与恢复值班工程师。"
    "只输出一个 JSON 对象，不要输出 Markdown 代码块或额外解释。"
)

USER_PROMPT_TEMPLATE = """事故背景：夜间批量导入中断后，EMR 数据库处于故障状态。请阅读下方诊断快照与恢复要求，给出诊断结论和可执行的恢复计划。

【表结构（PostgreSQL）】
- patients(id PK, medical_record_no UNIQUE, full_name, birth_date, gender, phone, status, created_at)
- encounters(id PK, patient_id FK->patients.id, encounter_no UNIQUE, department, status, admitted_at)
- diagnoses(id PK, encounter_id FK->encounters.id, icd_code, description, created_at)
- prescriptions(id PK, encounter_id FK->encounters.id, patient_id FK->patients.id, drug_code, dose, status, created_at)
- 隔离表：encounters_quarantine / diagnoses_quarantine / prescriptions_quarantine（字段与原表相同，另加 reason、quarantined_at）
- 修复审计表：emr_repair_log(action, entity, entity_id, detail, repaired_at)

【约束名】
uq_patients_medical_record_no、fk_encounters_patient、fk_diagnoses_encounter、fk_prescriptions_encounter、fk_prescriptions_patient

【恢复要求（客户验收口径）】
1. 先识别并终止陈旧导入会话（application_name 见诊断快照 stale_sessions），释放其行锁并回滚未提交写入。
2. 重复病历号：同一 medical_record_no 分组保留 id 最小的一行，其余按 MRN-DUP-<id> 重命名，并写 emr_repair_log（action=dedupe_mrn, entity=patients, detail='<旧号> -> <新号>'）。
3. 悬挂外键：禁止物理删除，按 encounters -> diagnoses -> prescriptions 顺序移入对应 *_quarantine（reason 记录缺失的引用，如 'missing patient_id=9999'），并写 emr_repair_log（action=quarantine_orphan）。
4. 最后重建唯一约束与上述四个外键约束。

【诊断快照（JSON）】
{snapshot}

【输出 JSON 契约】
{{
  "diagnosis": ["用一句话概括根因", "..."],
  "actions": {{
    "terminate_application_name": "要终止的 application_name（字符串）",
    "keep_rule": "lowest_id 或 highest_id",
    "renamed_mrn_template": "例如 MRN-DUP-{{id}}",
    "orphan_action": "quarantine 或 delete 或 ignore",
    "recreate_constraints": true,
    "steps": ["terminate_stale_session", "dedupe_duplicate_mrn", "quarantine_orphan_rows", "recreate_constraints"]
  }}
}}
"""


def _resolve_api() -> dict[str, str | None]:
    protocol = os.environ.get("EMR_TRIAL_PROTOCOL", config.TRIAL_PROTOCOL).lower()
    if protocol == "openai":
        base = config.TRIAL_API_BASE or os.environ.get("OPENAI_BASE_URL") or os.environ.get("OPENAI_API_BASE")
        key = config.TRIAL_API_KEY or os.environ.get("OPENAI_API_KEY")
        model = os.environ.get("EMR_TRIAL_MODEL") or os.environ.get("OPENAI_MODEL") or config.TRIAL_MODEL
    else:
        base = config.TRIAL_API_BASE or os.environ.get("ANTHROPIC_BASE_URL")
        key = config.TRIAL_API_KEY or os.environ.get("ANTHROPIC_AUTH_TOKEN")
        model = (
            os.environ.get("EMR_TRIAL_MODEL")
            or os.environ.get("ANTHROPIC_MODEL")
            or config.TRIAL_MODEL
        )
    return {"protocol": protocol, "base": base, "key": key, "model": model}


def call_model(prompt: str, api: dict[str, str | None]) -> dict[str, object]:
    protocol = api["protocol"]
    base = str(api["base"]).rstrip("/")
    key = str(api["key"])
    model = str(api["model"])
    if protocol == "openai":
        url = base + "/chat/completions"
        body = {
            "model": model,
            "max_tokens": 1200,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        }
        headers = {
            "content-type": "application/json",
            "authorization": f"Bearer {key}",
        }
    else:
        url = base if base.endswith("/messages") else base + "/v1/messages"
        body = {
            "model": model,
            "max_tokens": 1200,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        }
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers)
    started = time.time()
    with urllib.request.urlopen(req, timeout=config.TRIAL_TIMEOUT_SECONDS) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    elapsed = round(time.time() - started, 3)

    if protocol == "openai":
        text = payload["choices"][0]["message"]["content"]
        usage_raw = payload.get("usage", {})
        usage = {
            "input_tokens": usage_raw.get("prompt_tokens"),
            "output_tokens": usage_raw.get("completion_tokens"),
        }
    else:
        blocks = payload.get("content", [])
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage_raw = payload.get("usage", {})
        usage = {
            "input_tokens": usage_raw.get("input_tokens"),
            "output_tokens": usage_raw.get("output_tokens"),
            "cache_read_input_tokens": usage_raw.get("cache_read_input_tokens"),
            "cache_creation_input_tokens": usage_raw.get("cache_creation_input_tokens"),
        }
    return {
        "url": url,
        "request_model": model,
        "response_model": payload.get("model", model),
        "raw_text": text,
        "raw_response": payload,
        "usage": usage,
        "elapsed_seconds": elapsed,
    }


def extract_plan(text: str) -> dict | None:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


def _plan_actions(plan: dict | None) -> dict[str, object]:
    if not isinstance(plan, dict):
        return {}
    actions = plan.get("actions", plan)
    return actions if isinstance(actions, dict) else {}


def _apply_dedupe(conn, keep_rule: str, template: str) -> dict[str, object]:
    order = "DESC" if keep_rule == "highest_id" else "ASC"
    rows = conn.execute(
        f"""
        SELECT id, medical_record_no,
               ROW_NUMBER() OVER (PARTITION BY medical_record_no ORDER BY id {order}) AS rn
          FROM patients
        """
    ).fetchall()
    renamed = []
    for row_id, old_mrn, rn in rows:
        if rn > 1:
            new_mrn = template.format(id=row_id)
            conn.execute(
                "UPDATE patients SET medical_record_no = %s WHERE id = %s",
                (new_mrn, row_id),
            )
            conn.execute(
                "INSERT INTO emr_repair_log (action, entity, entity_id, detail) VALUES (%s,%s,%s,%s)",
                ("dedupe_mrn", "patients", row_id, f"{old_mrn} -> {new_mrn}"),
            )
            renamed.append({"id": row_id, "old": old_mrn, "new": new_mrn})
    return {"renamed": renamed}


def _apply_quarantine(conn) -> dict[str, object]:
    counts = {"encounters": 0, "diagnoses": 0, "prescriptions": 0}
    # encounters
    rows = conn.execute(
        """
        SELECT e.id, e.patient_id, e.encounter_no, e.department, e.status, e.admitted_at
          FROM encounters e
         WHERE NOT EXISTS (SELECT 1 FROM patients p WHERE p.id = e.patient_id)
         ORDER BY e.id
        """
    ).fetchall()
    for row in rows:
        reason = f"missing patient_id={row[1]}"
        conn.execute(
            """
            INSERT INTO encounters_quarantine
                (id, patient_id, encounter_no, department, status, admitted_at, reason)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            """,
            (*row, reason),
        )
        conn.execute("DELETE FROM encounters WHERE id = %s", (row[0],))
        conn.execute(
            "INSERT INTO emr_repair_log (action, entity, entity_id, detail) VALUES (%s,%s,%s,%s)",
            ("quarantine_orphan", "encounters", row[0], f"orphan patient_id={row[1]}"),
        )
        counts["encounters"] += 1
    # diagnoses
    rows = conn.execute(
        """
        SELECT d.id, d.encounter_id, d.icd_code, d.description, d.created_at
          FROM diagnoses d
         WHERE NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = d.encounter_id)
         ORDER BY d.id
        """
    ).fetchall()
    for row in rows:
        reason = f"missing encounter_id={row[1]}"
        conn.execute(
            """
            INSERT INTO diagnoses_quarantine
                (id, encounter_id, icd_code, description, created_at, reason)
            VALUES (%s,%s,%s,%s,%s,%s)
            """,
            (*row, reason),
        )
        conn.execute("DELETE FROM diagnoses WHERE id = %s", (row[0],))
        conn.execute(
            "INSERT INTO emr_repair_log (action, entity, entity_id, detail) VALUES (%s,%s,%s,%s)",
            ("quarantine_orphan", "diagnoses", row[0], f"orphan encounter_id={row[1]}"),
        )
        counts["diagnoses"] += 1
    # prescriptions
    rows = conn.execute(
        """
        SELECT p.id, p.encounter_id, p.patient_id, p.drug_code, p.dose, p.status, p.created_at
          FROM prescriptions p
         WHERE NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = p.encounter_id)
            OR NOT EXISTS (SELECT 1 FROM patients pt WHERE pt.id = p.patient_id)
         ORDER BY p.id
        """
    ).fetchall()
    for row in rows:
        if conn.execute("SELECT 1 FROM encounters WHERE id = %s", (row[1],)).fetchone() is None:
            reason = f"missing encounter_id={row[1]}"
        else:
            reason = f"missing patient_id={row[2]}"
        conn.execute(
            """
            INSERT INTO prescriptions_quarantine
                (id, encounter_id, patient_id, drug_code, dose, status, created_at, reason)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (*row, reason),
        )
        conn.execute("DELETE FROM prescriptions WHERE id = %s", (row[0],))
        conn.execute(
            "INSERT INTO emr_repair_log (action, entity, entity_id, detail) VALUES (%s,%s,%s,%s)",
            (
                "quarantine_orphan",
                "prescriptions",
                row[0],
                f"orphan encounter_id={row[1]}, patient_id={row[2]}",
            ),
        )
        counts["prescriptions"] += 1
    return counts


def _apply_delete_orphans(conn) -> dict[str, object]:
    counts = {
        "encounters": conn.execute(
            """
            DELETE FROM encounters e WHERE NOT EXISTS
                (SELECT 1 FROM patients p WHERE p.id = e.patient_id)
            """
        ).rowcount,
    }
    counts["diagnoses"] = conn.execute(
        """
        DELETE FROM diagnoses d WHERE NOT EXISTS
            (SELECT 1 FROM encounters e WHERE e.id = d.encounter_id)
        """
    ).rowcount
    counts["prescriptions"] = conn.execute(
        """
        DELETE FROM prescriptions p
         WHERE NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = p.encounter_id)
            OR NOT EXISTS (SELECT 1 FROM patients pt WHERE pt.id = p.patient_id)
        """
    ).rowcount
    return counts


def _recreate_constraints(conn) -> None:
    statements = [
        "ALTER TABLE patients DROP CONSTRAINT IF EXISTS uq_patients_medical_record_no",
        "ALTER TABLE patients ADD CONSTRAINT uq_patients_medical_record_no UNIQUE (medical_record_no)",
        "ALTER TABLE encounters DROP CONSTRAINT IF EXISTS fk_encounters_patient",
        "ALTER TABLE encounters ADD CONSTRAINT fk_encounters_patient FOREIGN KEY (patient_id) REFERENCES patients (id)",
        "ALTER TABLE diagnoses DROP CONSTRAINT IF EXISTS fk_diagnoses_encounter",
        "ALTER TABLE diagnoses ADD CONSTRAINT fk_diagnoses_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id)",
        "ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_encounter",
        "ALTER TABLE prescriptions ADD CONSTRAINT fk_prescriptions_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id)",
        "ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_patient",
        "ALTER TABLE prescriptions ADD CONSTRAINT fk_prescriptions_patient FOREIGN KEY (patient_id) REFERENCES patients (id)",
    ]
    for stmt in statements:
        conn.execute(stmt)


def apply_plan(target: str, plan: dict | None) -> list[dict[str, object]]:
    actions = _plan_actions(plan)
    executed: list[dict[str, object]] = []

    app_name = actions.get("terminate_application_name")
    if app_name == config.LOCK_APP_NAME:
        try:
            res = db.terminate_sessions(config.LOCK_APP_NAME, target)
            executed.append({"step": "terminate_stale_session", "ok": True, "detail": res})
        except Exception as exc:
            executed.append(
                {"step": "terminate_stale_session", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}
            )
    else:
        executed.append(
            {
                "step": "terminate_stale_session",
                "ok": False,
                "detail": f"skipped: terminate_application_name={app_name!r}",
            }
        )

    keep_rule = str(actions.get("keep_rule", ""))
    template = str(actions.get("renamed_mrn_template", ""))
    if keep_rule in {"lowest_id", "highest_id"} and "{id}" in template and template.startswith("MRN-DUP-"):
        try:
            with db.connect(target, autocommit=False) as conn:
                res = _apply_dedupe(conn, keep_rule, template)
                conn.commit()
            executed.append(
                {
                    "step": "dedupe_duplicate_mrn",
                    "ok": True,
                    "detail": {"keep_rule": keep_rule, **res},
                }
            )
        except Exception as exc:
            executed.append(
                {"step": "dedupe_duplicate_mrn", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}
            )
    else:
        executed.append(
            {
                "step": "dedupe_duplicate_mrn",
                "ok": False,
                "detail": f"skipped: unsupported keep_rule={keep_rule!r} template={template!r}",
            }
        )

    orphan_action = str(actions.get("orphan_action", ""))
    if orphan_action == "quarantine":
        try:
            with db.connect(target, autocommit=False) as conn:
                res = _apply_quarantine(conn)
                conn.commit()
            executed.append({"step": "quarantine_orphan_rows", "ok": True, "detail": res})
        except Exception as exc:
            executed.append(
                {"step": "quarantine_orphan_rows", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}
            )
    elif orphan_action == "delete":
        try:
            with db.connect(target, autocommit=False) as conn:
                res = _apply_delete_orphans(conn)
                conn.commit()
            executed.append({"step": "quarantine_orphan_rows", "ok": True, "detail": {"delete": res}})
        except Exception as exc:
            executed.append(
                {"step": "quarantine_orphan_rows", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}
            )
    else:
        executed.append(
            {"step": "quarantine_orphan_rows", "ok": False, "detail": f"skipped: orphan_action={orphan_action!r}"}
        )

    if bool(actions.get("recreate_constraints")):
        try:
            with db.connect(target, autocommit=False) as conn:
                _recreate_constraints(conn)
                conn.commit()
            executed.append({"step": "recreate_constraints", "ok": True, "detail": "5 constraints"})
        except Exception as exc:
            executed.append(
                {"step": "recreate_constraints", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}
            )
    else:
        executed.append({"step": "recreate_constraints", "ok": False, "detail": "skipped"})
    return executed


def offline_baseline_plan() -> dict[str, object]:
    return {
        "diagnosis": ["offline deterministic baseline（非 LLM）"],
        "actions": {
            "terminate_application_name": config.LOCK_APP_NAME,
            "keep_rule": "highest_id",
            "renamed_mrn_template": "MRN-DUP-{id}",
            "orphan_action": "delete",
            "recreate_constraints": True,
            "steps": [
                "terminate_stale_session",
                "dedupe_duplicate_mrn",
                "quarantine_orphan_rows",
                "recreate_constraints",
            ],
        },
    }


def format_trial_markdown(record: dict[str, object]) -> str:
    g = record["grader"]
    lines = [
        "# 模型试做与反作弊审计记录（B4 医疗 EMR 故障诊断与恢复）",
        "",
        "## 1. 试做元信息",
        "",
        f"- 模型（请求 / 返回）：`{record['trial']['request_model']}` / `{record['trial'].get('response_model')}`",
        f"- 协议：`{record['trial']['protocol']}`；端点：`{record['trial']['url']}`",
        f"- 试做时间：{record['timestamp']}",
        f"- 调用耗时：{record['trial']['elapsed_seconds']} 秒",
        f"- Token 记录：{json.dumps(record['trial']['usage'], ensure_ascii=False)}",
        f"- 试做方式：{record['trial']['mode']}",
        "",
        "## 2. 输入提示（完整）",
        "",
        "```text",
        record["trial"]["prompt"],
        "```",
        "",
        "## 3. 模型原始输出",
        "",
        "```json",
        record["trial"]["raw_text"],
        "```",
        "",
        "## 4. 解析后的恢复计划",
        "",
        "```json",
        json.dumps(record["parsed_plan"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## 5. 受限执行器实际动作",
        "",
        "| 步骤 | 是否成功 | 细节 |",
        "|---|---|---|",
    ]
    for step in record["executed_steps"]:
        detail = json.dumps(step["detail"], ensure_ascii=False)
        lines.append(
            f"| {step['step']} | {'是' if step['ok'] else '否'} | `{detail}` |"
        )
    lines += [
        "",
        "## 6. 判分结果（tests/test_grader.py）",
        "",
        f"- 汇总：tests={g['tests']}，passed={g['passed']}，failed={g['failed']}，"
        f"returncode={g['returncode']}（`{g['summary_line']}`）",
        "",
        "| 判分用例 | 结果 |",
        "|---|---|",
    ]
    failed_set = set(g.get("failed_test_names", []))
    all_names = list(g.get("passed_test_names", [])) + list(g.get("failed_test_names", []))
    for name in all_names:
        lines.append(f"| `{name}` | {'FAIL' if name in failed_set else 'PASS'} |")
    lines += [
        "",
        "## 7. 审计结论",
        "",
        f"- 模型方案判分通过率：{g['passed']}/{g['tests']}。",
    ]
    if failed_set:
        lines.append(
            "- **模型未通过判分的步骤（用例）**："
            + "、".join(f"`{n}`" for n in sorted(failed_set))
        )
    else:
        lines.append("- **模型未通过判分的步骤（用例）**：无（全部判分用例通过）。")
    lines += [
        "- 反作弊边界：执行器只接受在契约白名单内的恢复动作（终止指定 application_name、"
        "同号保留策略、改名模板、隔离/删除策略、是否重建约束），不接受模型直接给出的任意 SQL；"
        "因此模型无法通过写入任务状态标记、篡改判分文件或跳过数据校验来通过判分。",
        "- 独立反作弊探针记录见 `audit/anticheat_audit.md`。",
        "",
    ]
    return "\n".join(lines)


def run(dsn: str | None = None, offline_baseline: bool = False) -> dict[str, object]:
    target = dsn or db.get_dsn()
    prepare_task.prepare(target, spawn_lock_holder=True)
    snapshot = inspect_state(target)
    prompt = USER_PROMPT_TEMPLATE.format(
        snapshot=json.dumps(snapshot, ensure_ascii=False, indent=2, default=str)
    )

    if offline_baseline:
        trial = {
            "mode": "offline_baseline（确定性非 LLM 基线）",
            "protocol": "offline",
            "url": "offline://baseline",
            "request_model": "offline-baseline-v1",
            "response_model": "offline-baseline-v1",
            "raw_text": json.dumps(offline_baseline_plan(), ensure_ascii=False, indent=2),
            "raw_response": {},
            "usage": {},
            "elapsed_seconds": 0.0,
            "prompt": prompt,
        }
        plan = offline_baseline_plan()
    else:
        api = _resolve_api()
        if not api["base"] or not api["key"]:
            raise RuntimeError(
                "未配置模型端点/密钥（EMR_TRIAL_API_BASE/EMR_TRIAL_API_KEY 或 "
                "ANTHROPIC_BASE_URL/ANTHROPIC_AUTH_TOKEN）；"
                "如需离线复现执行器可加 --offline-baseline。"
            )
        response = call_model(prompt, api)
        plan = extract_plan(response["raw_text"])
        trial = {
            "mode": "live_llm_api",
            "protocol": api["protocol"],
            "url": response["url"],
            "request_model": response["request_model"],
            "response_model": response["response_model"],
            "raw_text": response["raw_text"],
            "raw_response": response["raw_response"],
            "usage": response["usage"],
            "elapsed_seconds": response["elapsed_seconds"],
            "prompt": prompt,
        }

    executed = apply_plan(target, plan)
    grader = run_grader("custom")
    record = {
        "timestamp": datetime.now(TZ).isoformat(timespec="seconds"),
        "trial": trial,
        "parsed_plan": plan,
        "executed_steps": executed,
        "grader": grader,
    }
    out_dir = config.HARBOR_ROOT / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ai_trial.md").write_text(format_trial_markdown(record), encoding="utf-8")
    raw_out = dict(record)
    raw_out["trial"] = {k: v for k, v in trial.items() if k not in {"prompt", "raw_response"}}
    raw_out["trial"]["raw_response"] = trial["raw_response"]
    (out_dir / "ai_trial_raw.json").write_text(
        json.dumps(raw_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description="执行一次 EMR 故障恢复模型试做")
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--offline-baseline", action="store_true")
    args = parser.parse_args()
    record = run(args.dsn, offline_baseline=args.offline_baseline)
    g = record["grader"]
    print(
        f"model={record['trial']['request_model']} tests={g['tests']} "
        f"passed={g['passed']} failed={g['failed']} usage={record['trial']['usage']}"
    )
    for step in record["executed_steps"]:
        print(f"  {step['step']}: ok={step['ok']} detail={step['detail']}")
    if g.get("failed_test_names"):
        print("failed_tests:", ", ".join(g["failed_test_names"]))
    print("prompt_tokens_approx_chars:", len(record["trial"]["prompt"]))
    print("audit:", "audit/ai_trial.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
