"""招聘工作台 HTTP 接口（验收 7：OpenAPI 文档 + 契约测试）。

把 app/recruiting 的核心逻辑包成 REST 接口：
  POST /api/v1/leads/import      批量导入线索（含重复）⇒ 去重
  POST /api/v1/candidates/{id}/transition   状态流转（带审计事件）
  POST /api/v1/stations/{id}/slots/reserve  预约抢名额（不超卖）
  GET  /api/v1/candidates         工作台列表（手机号默认掩码）
  POST /api/v1/candidates/{id}/phone        查看完整号码（填理由）

FastAPI 自动生成 /openapi.json ⇒ 验收 7 的 OpenAPI 文档不用手写。
"""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .dedup import dedup_leads
from .events import Outbox
from .masking import VaultMock, mask_phone
from .slots import SlotPool
from .state_machine import assert_transition

app = FastAPI(title="骑手招聘工作台 API", version="1.0.0")

# 内存态（演示用；生产接 PG/Redis）
_outbox = Outbox()
_vault = VaultMock()
_slots: dict[str, SlotPool] = {}
_leads: list[dict] = []
_candidates: dict[str, dict] = {}


class LeadIn(BaseModel):
    phone: str
    name: str


class ImportResp(BaseModel):
    received: int
    unique: int
    dropped_duplicates: int


@app.post("/api/v1/leads/import", response_model=ImportResp)
def import_leads(leads: list[LeadIn]):
    raw = [{"phone": l.phone, "name": l.name} for l in leads]
    kept, dropped = dedup_leads(raw)
    global _leads
    _leads = kept
    return ImportResp(received=len(raw), unique=len(kept), dropped_duplicates=dropped)


class TransitionIn(BaseModel):
    to_state: str
    reason: Optional[str] = None


@app.post("/api/v1/candidates/{cid}/transition")
def transition(cid: str, body: TransitionIn):
    cur = _candidates.get(cid, {}).get("state", "new")
    try:
        assert_transition(cur, body.to_state, body.reason)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    _candidates.setdefault(cid, {"state": cur})["state"] = body.to_state
    _outbox.record(f"{cid}:{cur}->{body.to_state}", cid, cur, body.to_state)
    return {"candidate_id": cid, "state": body.to_state}


class ReserveIn(BaseModel):
    request_id: str


@app.post("/api/v1/stations/{sid}/slots/reserve")
def reserve(sid: str, body: ReserveIn):
    pool = _slots.get(sid)
    if pool is None:
        raise HTTPException(status_code=404, detail="站点不存在")
    if not pool.try_reserve(body.request_id):
        raise HTTPException(status_code=409, detail="名额已抢光")
    return {"request_id": body.request_id, "remaining": pool.remaining}


@app.get("/api/v1/candidates")
def list_candidates():
    """工作台列表：手机号默认掩码。"""
    return [
        {"id": cid, "state": c["state"], "phone_masked": mask_phone(c.get("phone", ""))}
        for cid, c in _candidates.items()
    ]


class RevealIn(BaseModel):
    reason: str
    operator: str


@app.post("/api/v1/candidates/{cid}/phone")
def reveal_phone(cid: str, body: RevealIn):
    token = _candidates.get(cid, {}).get("phone_token")
    if not token:
        raise HTTPException(status_code=404, detail="候选人不存在")
    try:
        full = _vault.reveal(token, body.reason, body.operator)
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"phone": full}
