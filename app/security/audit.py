"""合规审计日志：只追加 + 哈希链防篡改 + 异常告警。

哈希链：
    row_hash[i] = sha256(str(prev_hash[i]) + canonical_json(content[i]))
    prev_hash[i] = row_hash[i-1]（首条为 None）
其中 content[i] = 该行的业务字段（不含 prev_hash / row_hash）。
任意一行被篡改 ⇒ 从该行起 row_hash 全部对不上 ⇒ 校验脚本能指出**第一个**被篡改的位置。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.security.models import ComplianceAuditLog

# 审计动作
ACTION_VAULT_TOKENIZE = "vault.tokenize"
ACTION_VAULT_DETOKENIZE = "vault.detokenize"
ACTION_VAULT_DETOKENIZE_DENIED = "vault.detokenize.denied"
ACTION_CANDIDATE_VIEW = "candidate.view"
ACTION_CANDIDATE_EXPORT = "candidate.export"
ACTION_CANDIDATE_MODIFY = "candidate.modify"
ACTION_DELETE = "data.delete"
ACTION_CONFIG_CHANGE = "config.change"

# 待审计动作的集合（查看 / 修改 / 导出 / 删除 / 配置变更）
AUDITED_ACTIONS = {
    ACTION_VAULT_DETOKENIZE,
    ACTION_VAULT_DETOKENIZE_DENIED,
    ACTION_CANDIDATE_VIEW,
    ACTION_CANDIDATE_EXPORT,
    ACTION_CANDIDATE_MODIFY,
    ACTION_DELETE,
    ACTION_CONFIG_CHANGE,
}

CHAIN_FIELDS = ("prev_hash", "row_hash")


def _content_of(row: dict) -> dict:
    return {k: v for k, v in row.items() if k not in CHAIN_FIELDS}


def _canonical(content: dict) -> str:
    return json.dumps(content, sort_keys=True, ensure_ascii=False, default=str)


def _row_hash(prev_hash: str | None, content: dict) -> str:
    return hashlib.sha256((str(prev_hash) + _canonical(content)).encode("utf-8")).hexdigest()


def append_audit(rows: list[dict]) -> list[dict]:
    """纯函数：给一批审计行（按传入顺序）补 prev_hash / row_hash。"""
    out: list[dict] = []
    prev: str | None = None
    for row in rows:
        content = _content_of(row)
        row_hash = _row_hash(prev, content)
        out.append({**row, "prev_hash": prev, "row_hash": row_hash})
        prev = row_hash
    return out


def verify_chain(rows: list[dict]) -> list[int]:
    """纯函数：校验哈希链，返回**被篡改行**的位置下标（0 起）。

    首行 prev_hash 不参与比对；篡改某行 ⇒ 该行 row_hash 对不上 ⇒ 返回其下标。
    """
    broken: list[int] = []
    prev: str | None = None
    for i, row in enumerate(rows):
        content = _content_of(row)
        expect = _row_hash(prev, content)
        if row.get("row_hash") != expect:
            broken.append(i)
        prev = row.get("row_hash")
    return broken


def record_audit(
    db: Session,
    *,
    action: str,
    actor_type: str,
    actor_id: str | None,
    org_id: str = "org-001",
    site_id: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    detail: dict | None = None,
) -> ComplianceAuditLog:
    """往合规审计表追加一条（只追加，不提供 update / delete 接口）。"""
    prev = db.execute(
        select(func.max(ComplianceAuditLog.seq))
    ).scalar() or 0
    seq = prev + 1

    prev_hash = db.execute(
        select(ComplianceAuditLog.row_hash).where(ComplianceAuditLog.seq == prev)
    ).scalar_one_or_none()

    content = {
        "action": action,
        "actor_type": actor_type,
        "actor_id": actor_id,
        "target_type": target_type,
        "target_id": target_id,
        "detail": detail or {},
    }
    row_hash = _row_hash(prev_hash, content)

    entry = ComplianceAuditLog(
        org_id=org_id,
        site_id=site_id,
        seq=seq,
        action=action,
        actor_type=actor_type,
        actor_id=actor_id,
        target_type=target_type,
        target_id=target_id,
        detail=json.dumps(detail or {}, ensure_ascii=False, default=str),
        prev_hash=prev_hash,
        row_hash=row_hash,
        created_by=actor_id,
    )
    db.add(entry)
    db.commit()
    return entry


def load_chain(db: Session) -> list[dict]:
    """按 seq 顺序读出审计链，用于校验脚本 / 测试。"""
    rows = db.execute(
        select(ComplianceAuditLog).order_by(ComplianceAuditLog.seq)
    ).scalars().all()
    return [_row_to_chain_dict(r) for r in rows]


def _row_to_chain_dict(r: ComplianceAuditLog) -> dict:
    return {
        "action": r.action,
        "actor_type": r.actor_type,
        "actor_id": r.actor_id,
        "target_type": r.target_type,
        "target_id": r.target_id,
        "detail": json.loads(r.detail) if r.detail else {},
        "prev_hash": r.prev_hash,
        "row_hash": r.row_hash,
    }


def detect_anomalies(
    rows: list[dict],
    *,
    window_seconds: int = 60,
    view_threshold: int = 20,
    export_threshold: int = 5,
    now: datetime | None = None,
) -> list[dict]:
    """异常告警：单人在短时间窗口内大量查看 / 导出。

    返回告警列表 [{actor_id, action, count, window_seconds, at}]。
    """
    now = now or datetime.now(timezone.utc)
    window_start = now - timedelta(seconds=window_seconds)
    counter: dict[tuple[str, str], int] = {}
    for row in rows:
        at = row.get("created_at") or row.get("at")
        if at is None:
            continue
        action = row.get("action", "")
        if action not in {ACTION_CANDIDATE_VIEW, ACTION_CANDIDATE_EXPORT}:
            continue
        if isinstance(at, str):
            at = datetime.fromisoformat(at.replace("Z", "+00:00"))
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        if at < window_start or at > now:
            continue
        actor = row.get("actor_id")
        counter[(actor, action)] = counter.get((actor, action), 0) + 1

    alerts = []
    for (actor, action), count in counter.items():
        threshold = view_threshold if action == ACTION_CANDIDATE_VIEW else export_threshold
        if count >= threshold:
            alerts.append({
                "actor_id": actor,
                "action": action,
                "count": count,
                "window_seconds": window_seconds,
                "at": now.isoformat(),
            })
    return alerts
