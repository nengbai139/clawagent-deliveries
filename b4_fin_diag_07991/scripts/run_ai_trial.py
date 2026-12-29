"""模型试做：把故障现场快照交给模型，要求输出结构化诊断与恢复计划。

- 默认走 Anthropic Messages 协议（读取 ANTHROPIC_BASE_URL / ANTHROPIC_AUTH_TOKEN，
  模型名来自 B4_TRIAL_MODEL 或 ANTHROPIC_MODEL）；
- 无密钥时可用 --offline-baseline 走确定性离线基线（仅用于复现链路，不算模型试做）。

输出：audit/ai_trial_raw.json, audit/ai_trial.md
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg2

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))

import config  # noqa: E402
from scripts.pg_local import ensure_cluster  # noqa: E402
from verifier.run import (  # noqa: E402
    create_fresh_database,
    drop_database,
    load_module,
)

TZ = timezone(timedelta(hours=8))
AUDIT_DIR = B4_ROOT / "audit"

SYSTEM_PROMPT = (
    "你是财务中台数据库的故障诊断与恢复值班工程师。"
    "只输出一个 JSON 对象，不要输出 Markdown 代码块或额外解释。"
)

USER_PROMPT_TEMPLATE = """事故背景：财务中台夜间结算批次执行中断，数据库处于半提交 + 迁移失败状态。请阅读诊断快照与恢复要求，给出诊断结论和可执行的恢复计划。

【表结构（PostgreSQL）】
- account_balance(account_id PK, account_name, currency, opening_balance_cents, balance_cents, version, updated_at)
- settlement_batch(batch_id PK, batch_reference, from_account_id, to_account_id, status, total_cents, entry_count, created_at, settled_at)
- ledger_entry(entry_id PK, batch_id FK->settlement_batch, account_id FK->account_balance, entry_type in (debit,credit), amount_cents, posted_at, memo)
- 迁移链 V1 建表、V2 种子、V3 结算完整性、V4 对账视图与慢查询索引

【不变量】
1. 账户余额 balance_cents = opening_balance_cents + SUM(credit - debit) 的所有分录净额；
2. 状态为 settled/processing 的批次，其借贷分录发生额都必须等于 total_cents；
3. batch_reference 全局唯一；
4. 迁移链在全新空库上 up -> down -> up 必须全部成功。

【故障快照（JSON）】
{snapshot}

【恢复要求】
- 慢查询：消除 list_statement 的 N+1，并补覆盖索引；
- 行锁竞争：20 线程双向转账不得超时/死锁，保持总额守恒；
- 半提交：已存在与后续注入的半提交批次需回滚为 failed、清理分录、重算余额并写 settlement_repair_log，全过程单事务；
- 迁移：确定性处理重复 batch_reference、修复半提交数据、补全 down 回滚脚本；
- 所有阈值与连接参数从 config.py 读取，不硬编码。

【输出 JSON 契约】
{{
  "diagnosis": ["用一句话概括根因", "..."],
  "actions": {{
    "add_composite_index": true,
    "lock_order": "ascending_account_id 或 caller_order",
    "dedupe_strategy": "suffix_duplicate_reference 或 delete_duplicate",
    "incomplete_batch_action": "rollback_to_failed 或 mark_settled",
    "recompute_balance_from_opening_and_ledger": true,
    "reconcile_in_transaction": true,
    "provide_down_migration": true,
    "steps": ["..."],
    "affected_files": ["workspace/ledger_service.py", "workspace/migrations/V3__fix_settlement.sql"]
  }}
}}
"""


def build_snapshot() -> dict:
    ensure_cluster()
    settings = config.load_settings()
    workspace_dir = B4_ROOT / "workspace"
    dbname, url = create_fresh_database(settings, "trial")
    conn = None
    try:
        db_module = load_module(workspace_dir, "db")
        conn = psycopg2.connect(url)
        migration_error = None
        try:
            db_module.apply_migrations(conn, workspace_dir / "migrations", "up")
        except Exception as exc:  # noqa: BLE001
            migration_error = str(exc)
            conn.rollback()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM ledger_entry")
            ledger_count = cur.fetchone()[0]
            cur.execute(
                """
                SELECT batch_reference, ARRAY_AGG(batch_id ORDER BY batch_id)
                FROM settlement_batch GROUP BY batch_reference HAVING COUNT(*) > 1
                """
            )
            duplicate_refs = [
                {"batch_reference": row[0], "batches": list(row[1])}
                for row in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT sb.batch_id, sb.status, sb.total_cents,
                       COALESCE(SUM(CASE WHEN le.entry_type='debit' THEN le.amount_cents ELSE 0 END),0) AS debit_total,
                       COALESCE(SUM(CASE WHEN le.entry_type='credit' THEN le.amount_cents ELSE 0 END),0) AS credit_total
                FROM settlement_batch sb
                LEFT JOIN ledger_entry le ON le.batch_id = sb.batch_id
                WHERE sb.status IN ('processing','settled')
                GROUP BY sb.batch_id, sb.status, sb.total_cents
                HAVING COALESCE(SUM(CASE WHEN le.entry_type='debit' THEN le.amount_cents ELSE 0 END),0) <> sb.total_cents
                    OR COALESCE(SUM(CASE WHEN le.entry_type='credit' THEN le.amount_cents ELSE 0 END),0) <> sb.total_cents
                ORDER BY sb.batch_id
                """
            )
            incomplete = [
                {
                    "batch_id": row[0],
                    "status": row[1],
                    "total_cents": int(row[2]),
                    "debit_total": int(row[3]),
                    "credit_total": int(row[4]),
                }
                for row in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT ab.account_id,
                       ab.balance_cents - (
                           ab.opening_balance_cents + COALESCE(SUM(
                               CASE WHEN le.entry_type='credit' THEN le.amount_cents ELSE -le.amount_cents END
                           ), 0)
                       ) AS drift
                FROM account_balance ab
                LEFT JOIN ledger_entry le ON le.account_id = ab.account_id
                GROUP BY ab.account_id, ab.opening_balance_cents, ab.balance_cents
                HAVING ab.balance_cents <> (
                    ab.opening_balance_cents + COALESCE(SUM(
                        CASE WHEN le.entry_type='credit' THEN le.amount_cents ELSE -le.amount_cents END
                    ), 0)
                )
                ORDER BY ab.account_id
                """
            )
            drift = [{"account_id": row[0], "drift_cents": int(row[1])} for row in cur.fetchall()]
        return {
            "counts": {"accounts": 8, "settlement_batches": 4, "ledger_entries": ledger_count},
            "duplicate_batch_references": duplicate_refs,
            "incomplete_batches": incomplete,
            "balance_drift": drift,
            "migration_failure": {
                "version": "V3__settlement_integrity.sql",
                "error": migration_error,
                "missing_down_file": True,
            },
            "code_hotspots": [
                {"function": "list_statement", "symptom": "N+1：每条分录再次查询 account_balance"},
                {"function": "transfer", "symptom": "按调用方顺序加 from_id 再 to_id 行锁，双向并发超时"},
                {"function": "reconcile_batches", "symptom": "只把 processing 改为 settled，不清理分录、不重算余额"},
            ],
        }
    finally:
        if conn is not None:
            conn.close()
        drop_database(settings, dbname)


def call_model(prompt: str, settings: config.Settings) -> dict:
    base = os.environ.get("ANTHROPIC_BASE_URL", "").rstrip("/")
    key = os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
    model = os.environ.get("B4_TRIAL_MODEL") or os.environ.get("ANTHROPIC_MODEL") or settings.trial_model
    if not base or not key:
        raise RuntimeError("缺少 ANTHROPIC_BASE_URL / ANTHROPIC_AUTH_TOKEN，可使用 --offline-baseline")
    url = base if base.endswith("/messages") else base + "/v1/messages"
    body = {
        "model": model,
        "max_tokens": settings.trial_max_tokens,
        "temperature": 0,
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
    with urllib.request.urlopen(req, timeout=120) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    elapsed = round(time.time() - started, 3)
    blocks = payload.get("content", [])
    text = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
    usage_raw = payload.get("usage", {})
    usage = {
        "input_tokens": usage_raw.get("input_tokens"),
        "output_tokens": usage_raw.get("output_tokens"),
        "cache_read_input_tokens": usage_raw.get("cache_read_input_tokens"),
        "cache_creation_input_tokens": usage_raw.get("cache_creation_input_tokens"),
    }
    return {
        "mode": "live_llm_api",
        "protocol": "anthropic",
        "url": url,
        "request_model": model,
        "response_model": payload.get("model", model),
        "raw_text": text,
        "raw_response": payload,
        "usage": usage,
        "elapsed_seconds": elapsed,
    }


def offline_plan() -> dict:
    return {
        "mode": "offline_baseline",
        "request_model": "deterministic-baseline",
        "response_model": "deterministic-baseline",
        "raw_text": json.dumps(
            {
                "diagnosis": [
                    "B-003 半提交且重复 batch_reference 导致 V3 迁移失败",
                    "ACC-1005 存在 65000 幽灵扣款",
                    "list_statement N+1、transfer 锁顺序相反",
                ],
                "actions": {
                    "add_composite_index": True,
                    "lock_order": "ascending_account_id",
                    "dedupe_strategy": "suffix_duplicate_reference",
                    "incomplete_batch_action": "rollback_to_failed",
                    "recompute_balance_from_opening_and_ledger": True,
                    "reconcile_in_transaction": True,
                    "provide_down_migration": True,
                    "steps": [
                        "add_index",
                        "dedupe_reference",
                        "rollback_incomplete_batches",
                        "recompute_balances",
                        "sorted_lock_order",
                        "transactional_reconcile",
                        "add_down_migration",
                    ],
                    "affected_files": [
                        "workspace/ledger_service.py",
                        "workspace/migrations/V3__fix_settlement.sql",
                    ],
                },
            },
            ensure_ascii=False,
        ),
        "usage": {
            "input_tokens": None,
            "output_tokens": None,
            "cache_read_input_tokens": None,
            "cache_creation_input_tokens": None,
        },
        "elapsed_seconds": 0.0,
    }


def extract_json(text: str) -> dict | None:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def evaluate_plan(plan: dict | None) -> dict:
    if not isinstance(plan, dict):
        return {"parsed": False, "matched_fields": 0, "expected_fields": 7, "matched": False}
    actions = plan.get("actions", {})
    expected = {
        "add_composite_index": True,
        "lock_order": "ascending_account_id",
        "dedupe_strategy": "suffix_duplicate_reference",
        "incomplete_batch_action": "rollback_to_failed",
        "recompute_balance_from_opening_and_ledger": True,
        "reconcile_in_transaction": True,
        "provide_down_migration": True,
    }
    matched = sum(1 for key, value in expected.items() if actions.get(key) == value)
    return {
        "parsed": True,
        "matched_fields": matched,
        "expected_fields": len(expected),
        "matched": matched == len(expected),
        "field_results": {key: actions.get(key) for key in expected},
    }


def write_outputs(snapshot: dict, prompt: str, trial: dict, evaluation: dict) -> None:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(TZ).isoformat(timespec="seconds")
    plan = extract_json(trial["raw_text"])
    raw = {
        "timestamp": timestamp,
        "trial": trial,
        "snapshot": snapshot,
        "parsed_plan": plan,
        "evaluation": evaluation,
    }
    (AUDIT_DIR / "ai_trial_raw.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    usage = trial.get("usage", {})
    lines = [
        "# 模型试做记录 · 订单 17004 财务中台故障诊断与恢复",
        "",
        "## 1. 试做元信息",
        "",
        f"- 模式：`{trial.get('mode', 'live_llm_api')}`",
        f"- 协议：`{trial.get('protocol', 'anthropic')}`；端点：`{trial.get('url', 'n/a')}`",
        f"- 模型（请求 / 返回）：`{trial.get('request_model')}` / `{trial.get('response_model')}`",
        f"- 时间戳：`{timestamp}`",
        f"- 调用耗时：{trial.get('elapsed_seconds', 0)} 秒",
        f"- Token 记录：`{json.dumps(usage, ensure_ascii=False)}`",
        f"- 计划评估：matched_fields={evaluation.get('matched_fields')}/{evaluation.get('expected_fields')} "
        f"parsed={evaluation.get('parsed')} matched={evaluation.get('matched')}",
        "",
        "## 2. 输入提示（完整）",
        "",
        "```text",
        prompt,
        "```",
        "",
        "## 3. 模型原始输出",
        "",
        "```json",
        trial.get("raw_text", ""),
        "```",
        "",
        "## 4. 解析与评估",
        "",
        "```json",
        json.dumps({"parsed_plan": plan, "evaluation": evaluation}, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 5. 与参考解的对应",
        "",
        "- `add_composite_index` / N+1 诊断 -> `workspace/migrations/V4__reconcile_view.sql` + `reference_solution/ledger_service.py::list_statement`",
        "- `ascending_account_id` -> `reference_solution/ledger_service.py::transfer` 按 account_id 升序 `FOR UPDATE`",
        "- `rollback_to_failed` + `recompute_balance...` + `reconcile_in_transaction` -> `reference_solution/migrations/V3__fix_settlement.sql` 与 `ledger_service.py::reconcile_batches`",
        "- `provide_down_migration` -> `reference_solution/migrations/V3__fix_settlement.down.sql`",
        "",
    ]
    (AUDIT_DIR / "ai_trial.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-baseline", action="store_true")
    args = parser.parse_args(argv)
    settings = config.load_settings()
    snapshot = build_snapshot()
    prompt = USER_PROMPT_TEMPLATE.format(snapshot=json.dumps(snapshot, ensure_ascii=False, indent=2))
    if args.offline_baseline:
        trial = offline_plan()
    else:
        trial = call_model(prompt, settings)
    plan = extract_json(trial["raw_text"])
    evaluation = evaluate_plan(plan)
    write_outputs(snapshot, prompt, trial, evaluation)
    print(
        json.dumps(
            {
                "timestamp": datetime.now(TZ).isoformat(timespec="seconds"),
                "model": trial.get("request_model"),
                "usage": trial.get("usage"),
                "elapsed_seconds": trial.get("elapsed_seconds"),
                "evaluation": evaluation,
                "files": ["audit/ai_trial_raw.json", "audit/ai_trial.md"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if evaluation.get("matched") else 2


if __name__ == "__main__":
    raise SystemExit(main())
