"""骑手招聘 Agent 化信息收集平台 · 任务 2/5 本地 mock 服务。

按「共用接口契约 v1」提供三类依赖的最小可联调 mock：

- 任务 1 会话接口：POST /api/v1/agent/sessions、POST /api/v1/agent/sessions/{id}/messages
- 任务 3 预约接口：GET /api/v1/stations、POST /api/v1/bookings、改约 / 取消
- 任务 5 同意与权利接口：POST /api/v1/consents、GET/PATCH /api/v1/me、
  GET /api/v1/me/export、POST /api/v1/me/revoke
- 保险箱：POST /api/v1/vault/tokenize、POST /api/v1/vault/detokenize

只用合成数据，不含任何真实个人信息。
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="骑手招聘 · 任务2/5 本地 mock", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------------
# 内存存储（合成数据）
# --------------------------------------------------------------------------

STATIONS: List[Dict[str, Any]] = [
    {
        "id": "st-001",
        "name": "朝阳站",
        "lat": 39.9219,
        "lng": 116.4436,
        "open_quota": 12,
        "distance_m": 850,
        "slots": [
            {"slot_start": "2026-12-22T09:00:00+08:00", "remaining": 4},
            {"slot_start": "2026-12-22T14:00:00+08:00", "remaining": 6},
            {"slot_start": "2026-12-23T09:00:00+08:00", "remaining": 2},
        ],
    },
    {
        "id": "st-002",
        "name": "望京站",
        "lat": 39.9967,
        "lng": 116.4703,
        "open_quota": 8,
        "distance_m": 2300,
        "slots": [
            {"slot_start": "2026-12-22T10:00:00+08:00", "remaining": 3},
            {"slot_start": "2026-12-22T15:00:00+08:00", "remaining": 5},
        ],
    },
    {
        "id": "st-003",
        "name": "国贸站",
        "lat": 39.9087,
        "lng": 116.4605,
        "open_quota": 5,
        "distance_m": 4100,
        "slots": [
            {"slot_start": "2026-12-22T11:00:00+08:00", "remaining": 2},
        ],
    },
]

POLICY_CARDS: List[Dict[str, Any]] = [
    {
        "keywords": ["保险", "意外", "安全"],
        "title": "意外险与安全",
        "text": "上岗首日自动投保意外险；配送途中佩戴头盔、遵守交通规则。",
        "citation": {"title": "骑手招募政策 第 3 条", "source": "mock://policy/insurance"},
    },
    {
        "keywords": ["工资", "结算", "薪资", "收入", "发薪"],
        "title": "薪资结算",
        "text": "按单计酬，每周三结算上周收入；首月保底 3000 元（全勤）。",
        "citation": {"title": "骑手招募政策 第 5 条", "source": "mock://policy/pay"},
    },
    {
        "keywords": ["住宿", "宿舍", "住"],
        "title": "住宿安排",
        "text": "站点可协助安排员工宿舍，月租 300 元，水电均摊。",
        "citation": {"title": "骑手招募政策 第 7 条", "source": "mock://policy/housing"},
    },
    {
        "keywords": ["健康证", "体检"],
        "title": "健康证办理",
        "text": "健康证可到站点统一办理，费用 80 元，入职满 1 个月报销。",
        "citation": {"title": "骑手招募政策 第 9 条", "source": "mock://policy/health"},
    },
]

DISCLAIMER = "以上为 AI 摘要，具体以站点公示与招聘专员解释为准。"

CONSENT_VERSION = "v1.0"

# 会话 / 候选人 / 预约 / 同意 / 事件 outbox
SESSIONS: Dict[str, Dict[str, Any]] = {}
CANDIDATES: Dict[str, Dict[str, Any]] = {}
BOOKINGS: Dict[str, Dict[str, Any]] = {}
CONSENTS: Dict[str, Dict[str, Any]] = {}
EVENTS: List[Dict[str, Any]] = []


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _emit(kind: str, payload: Dict[str, Any]) -> None:
    """outbox：事件落盘（mock 只存内存，便于测试断言）。"""
    EVENTS.append({"kind": kind, "at": _now(), "payload": payload})


def _tokenize(kind: str, value: str) -> str:
    return f"tok_{kind}_{uuid.uuid4().hex[:12]}"


# 7 项报名字段（与契约一致）
FIELD_ORDER = [
    ("name", "姓名"),
    ("phone", "手机号"),
    ("birth_ym", "出生年月（YYYY-MM）"),
    ("area_text", "所在区域（到街道级）"),
    ("job_type", "工作类型（全职/兼职/待定）"),
    ("has_ebike", "是否有电动车"),
    ("start_text", "可开始时间"),
]

JOB_TYPES = {"fulltime": "全职", "parttime": "兼职", "undecided": "待定"}


def _normalize_job_type(text: str) -> Optional[str]:
    t = text.strip().lower()
    if t in ("全职", "fulltime", "full-time", "全"):
        return "fulltime"
    if t in ("兼职", "parttime", "part-time", "兼"):
        return "parttime"
    if t in ("待定", "undecided", "未定"):
        return "undecided"
    return None


def _normalize_ebike(text: str) -> Optional[bool]:
    t = text.strip().lower()
    if t in ("是", "有", "yes", "y", "true", "1"):
        return True
    if t in ("否", "没有", "无", "no", "n", "false", "0"):
        return False
    return None


class SessionCreate(BaseModel):
    source_channel: str = "direct"
    consent_id: Optional[str] = None


class MessageIn(BaseModel):
    text: str
    client_msg_id: Optional[str] = None


class ConsentIn(BaseModel):
    version: str = CONSENT_VERSION
    at: str
    source_channel: str = "direct"
    session_id: Optional[str] = None


class MePatch(BaseModel):
    field: str
    value: str


class BookingIn(BaseModel):
    candidate_id: str
    station_id: str
    slot_start: str


class RescheduleIn(BaseModel):
    slot_start: str


def _progress(session: Dict[str, Any]) -> Dict[str, Any]:
    fields = [k for k, _ in FIELD_ORDER if session["fields"].get(k) not in (None, "")]
    return {"done": len(fields), "total": len(FIELD_ORDER), "fields": fields}


def _next_field(session: Dict[str, Any]) -> Optional[str]:
    for key, _label in FIELD_ORDER:
        if session["fields"].get(key) in (None, ""):
            return key
    return None


def _station_card() -> Dict[str, Any]:
    return {
        "type": "station_list",
        "stations": [
            {
                "id": s["id"],
                "name": s["name"],
                "distance_m": s["distance_m"],
                "open_quota": s["open_quota"],
                "slots": s["slots"],
            }
            for s in STATIONS
        ],
    }


def _policy_card(text: str) -> Optional[Dict[str, Any]]:
    for card in POLICY_CARDS:
        if any(k in text for k in card["keywords"]):
            return {
                "type": "policy_answer",
                "title": card["title"],
                "text": card["text"],
                "citation": card["citation"],
                "disclaimer": DISCLAIMER,
            }
    return None


def _validate_field(key: str, text: str) -> (bool, Any, str):
    t = text.strip()
    if key == "name":
        if len(t) < 2 or len(t) > 20:
            return False, None, "请填写 2-20 字的姓名"
        return True, t, ""
    if key == "phone":
        if not re.fullmatch(r"1\d{10}", t):
            return False, None, "请填写 11 位手机号"
        return True, t, ""
    if key == "birth_ym":
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", t):
            return False, None, "出生年月格式应为 YYYY-MM，例如 1998-05"
        return True, t, ""
    if key == "area_text":
        if len(t) < 2:
            return False, None, "请填写所在区域（到街道级）"
        return True, t, ""
    if key == "job_type":
        v = _normalize_job_type(t)
        if v is None:
            return False, None, "请选择：全职 / 兼职 / 待定"
        return True, v, ""
    if key == "has_ebike":
        v = _normalize_ebike(t)
        if v is None:
            return False, None, "请回答：是 / 否"
        return True, v, ""
    if key == "start_text":
        if len(t) < 1:
            return False, None, "请填写可开始时间，例如 随时 / 下周"
        return True, t, ""
    return False, None, "未知字段"


def _is_minor(birth_ym: str) -> bool:
    try:
        year = int(birth_ym[:4])
    except Exception:
        return False
    return datetime.now().year - year < 18


# --------------------------------------------------------------------------
# 路由：健康检查
# --------------------------------------------------------------------------


@app.get("/api/v1/health")
def health() -> Dict[str, Any]:
    return {"status": "ok"}


# --------------------------------------------------------------------------
# 路由：任务 5 同意与权利
# --------------------------------------------------------------------------


@app.post("/api/v1/consents")
def create_consent(body: ConsentIn) -> Dict[str, Any]:
    cid = f"consent-{uuid.uuid4().hex[:10]}"
    rec = {
        "consent_id": cid,
        "version": body.version or CONSENT_VERSION,
        "at": body.at,
        "source_channel": body.source_channel,
        "session_id": body.session_id,
        "revoked": False,
    }
    CONSENTS[cid] = rec
    return rec


@app.get("/api/v1/consents/{consent_id}")
def get_consent(consent_id: str) -> Dict[str, Any]:
    if consent_id not in CONSENTS:
        raise HTTPException(status_code=404, detail="consent not found")
    return CONSENTS[consent_id]


@app.get("/api/v1/me")
def get_me(session_id: str) -> Dict[str, Any]:
    s = SESSIONS.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="session not found")
    cand = CANDIDATES.get(s["candidate_id"]) if s.get("candidate_id") else None
    return {"candidate": cand, "progress": _progress(s), "session_id": session_id}


@app.patch("/api/v1/me")
def patch_me(body: MePatch, session_id: str) -> Dict[str, Any]:
    s = SESSIONS.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="session not found")
    cand = CANDIDATES.get(s["candidate_id"]) if s.get("candidate_id") else None
    if not cand:
        raise HTTPException(status_code=404, detail="candidate not found")
    key = body.field
    if key not in dict(FIELD_ORDER):
        raise HTTPException(status_code=400, detail="unknown field")
    ok, val, msg = _validate_field(key, body.value)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    if key in ("name", "phone"):
        cand[f"{key}_token"] = _tokenize(key, str(val))
    else:
        cand[key] = val
    s["fields"][key] = True
    cand["updated_at"] = _now()
    _emit("candidate.updated", {"candidate_id": cand["id"], "field": key})
    return {"candidate": cand, "progress": _progress(s)}


@app.get("/api/v1/me/export")
def export_me(session_id: str) -> Dict[str, Any]:
    s = SESSIONS.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="session not found")
    cand = CANDIDATES.get(s["candidate_id"]) if s.get("candidate_id") else None
    return {"exported_at": _now(), "candidate": cand, "consent": CONSENTS.get(s.get("consent_id") or "")}


@app.post("/api/v1/me/revoke")
def revoke_me(session_id: str) -> Dict[str, Any]:
    s = SESSIONS.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="session not found")
    cid = s.get("candidate_id")
    if cid and cid in CANDIDATES:
        CANDIDATES[cid]["status"] = "revoked"
        CANDIDATES[cid]["deleted_at"] = _now()
    for b in BOOKINGS.values():
        if b.get("candidate_id") == cid and b.get("status") == "booked":
            b["status"] = "cancelled"
    if s.get("consent_id") in CONSENTS:
        CONSENTS[s["consent_id"]]["revoked"] = True
    _emit("candidate.revoked", {"candidate_id": cid})
    return {"ok": True, "revoked": True, "deleted_candidate": cid}


# --------------------------------------------------------------------------
# 路由：保险箱（任务 5）
# --------------------------------------------------------------------------


@app.post("/api/v1/vault/tokenize")
def tokenize(body: Dict[str, str]) -> Dict[str, Any]:
    return {"token": _tokenize(body.get("type", "value"), body.get("value", ""))}


@app.post("/api/v1/vault/detokenize")
def detokenize(body: Dict[str, str]) -> Dict[str, Any]:
    return {"value": "<masked>", "reason": body.get("reason", "")}


# --------------------------------------------------------------------------
# 路由：任务 1 会话接口
# --------------------------------------------------------------------------


@app.post("/api/v1/agent/sessions")
def create_session(body: SessionCreate) -> Dict[str, Any]:
    sid = f"sess-{uuid.uuid4().hex[:12]}"
    s = {
        "session_id": sid,
        "source_channel": body.source_channel or "direct",
        "consent_id": body.consent_id,
        "candidate_id": None,
        "fields": {},
        "messages": [],
        "state": "collecting",
        "created_at": _now(),
    }
    SESSIONS[sid] = s
    greeting = (
        "你好，我是 AI 招聘助手。请先完成告知同意，然后我会帮你用 1-2 分钟完成报名。"
    )
    s["messages"].append({"role": "assistant", "text": greeting})
    return {
        "session_id": sid,
        "reply": greeting,
        "quick_replies": [],
        "progress": _progress(s),
        "actions": [],
        "state": "collecting",
    }


@app.get("/api/v1/agent/sessions/{sid}")
def get_session(sid: str) -> Dict[str, Any]:
    s = SESSIONS.get(sid)
    if not s:
        raise HTTPException(status_code=404, detail="session not found")
    return {
        "session_id": sid,
        "source_channel": s["source_channel"],
        "state": s["state"],
        "messages": s["messages"],
        "progress": _progress(s),
        "candidate_id": s["candidate_id"],
        "consent_id": s["consent_id"],
    }


@app.post("/api/v1/agent/sessions/{sid}/messages")
def send_message(sid: str, body: MessageIn) -> Dict[str, Any]:
    s = SESSIONS.get(sid)
    if not s:
        raise HTTPException(status_code=404, detail="session not found")
    text = (body.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")

    s["messages"].append({"role": "user", "text": text})

    # 1) 人工转接
    if "转人工" in text or text.lower() in ("human", "agent"):
        s["state"] = "handoff"
        reply = "已为你转接人工招聘专员，请稍候；也可以直接拨打 400-000-0000。"
        s["messages"].append({"role": "assistant", "text": reply})
        _emit("handoff.requested", {"session_id": sid})
        return {
            "reply": reply,
            "quick_replies": [],
            "progress": _progress(s),
            "actions": ["handoff"],
        }

    # 2) 政策问答（有出处标签 + 免责声明）
    card = _policy_card(text)
    if card is not None:
        reply = f"{card['title']}：{card['text']}"
        s["messages"].append({"role": "assistant", "text": reply})
        return {
            "reply": reply,
            "quick_replies": ["继续报名"],
            "progress": _progress(s),
            "actions": [],
            "card": card,
        }

    # 3) 报名信息收集
    nxt = _next_field(s)
    if nxt is None:
        reply = "7 项报名信息已收集完整，下面为你推荐附近站点。"
        s["messages"].append({"role": "assistant", "text": reply})
        return {
            "reply": reply,
            "quick_replies": ["查看推荐站点"],
            "progress": _progress(s),
            "actions": ["show_stations"],
            "card": _station_card(),
        }

    ok, val, err = _validate_field(nxt, text)
    if not ok:
        label = dict(FIELD_ORDER)[nxt]
        reply = f"{err}。请重新填写{label}。"
        s["messages"].append({"role": "assistant", "text": reply})
        return {
            "reply": reply,
            "quick_replies": _quick_replies(nxt),
            "progress": _progress(s),
            "actions": [],
        }

    # 未成年：终止流程（end_minor）
    if nxt == "birth_ym" and _is_minor(val):
        s["state"] = "ended_minor"
        reply = "未满 18 周岁暂不符合报名条件，已为你结束流程；如有疑问可联系人工。"
        s["messages"].append({"role": "assistant", "text": reply})
        _emit("candidate.ended_minor", {"session_id": sid})
        return {
            "reply": reply,
            "quick_replies": [],
            "progress": _progress(s),
            "actions": ["end_minor"],
        }

    s["fields"][nxt] = True
    if nxt in ("name", "phone"):
        token = _tokenize(nxt, val)
        s.setdefault("tokens", {})[nxt] = token
    else:
        s.setdefault("values", {})[nxt] = val

    # 第一个字段收集成功时建候选人记录
    if s["candidate_id"] is None:
        cid = f"cand-{uuid.uuid4().hex[:10]}"
        s["candidate_id"] = cid
        CANDIDATES[cid] = {
            "id": cid,
            "name_token": None,
            "phone_token": None,
            "birth_ym": None,
            "area_text": None,
            "job_type": None,
            "has_ebike": None,
            "start_text": None,
            "experience_text": None,
            "health_cert": "unknown",
            "source_channel": s["source_channel"],
            "station_id": None,
            "status": "collecting",
            "consent_version": CONSENTS.get(s.get("consent_id") or "", {}).get("version"),
            "consent_at": CONSENTS.get(s.get("consent_id") or "", {}).get("at"),
            "retention_until": None,
            "created_at": _now(),
            "updated_at": _now(),
        }
        _emit("candidate.created", {"candidate_id": cid, "source_channel": s["source_channel"]})

    # 把 token / 值同步进 candidate
    cand = CANDIDATES.get(s["candidate_id"]) if s["candidate_id"] else None
    if cand:
        if nxt in ("name", "phone"):
            cand[f"{nxt}_token"] = s["tokens"][nxt]
        else:
            cand[nxt] = val
        cand["updated_at"] = _now()
        if len(s["fields"]) >= len(FIELD_ORDER):
            cand["status"] = "complete"
            _emit("candidate.completed", {"candidate_id": cand["id"]})

    nxt2 = _next_field(s)
    if nxt2 is None:
        reply = "7 项报名信息已收集完整！下面为你推荐附近站点，选择可约时段即可预约到站面试。"
        s["messages"].append({"role": "assistant", "text": reply})
        return {
            "reply": reply,
            "quick_replies": ["查看推荐站点"],
            "progress": _progress(s),
            "actions": ["show_stations"],
            "card": _station_card(),
        }

    label = dict(FIELD_ORDER)[nxt2]
    reply = f"已记录。请继续填写：{label}。"
    s["messages"].append({"role": "assistant", "text": reply})
    return {
        "reply": reply,
        "quick_replies": _quick_replies(nxt2),
        "progress": _progress(s),
        "actions": [],
    }


def _quick_replies(field: str) -> List[str]:
    if field == "job_type":
        return ["全职", "兼职", "待定"]
    if field == "has_ebike":
        return ["是", "否"]
    return []


# --------------------------------------------------------------------------
# 路由：任务 3 预约接口
# --------------------------------------------------------------------------


@app.get("/api/v1/stations")
def list_stations() -> Dict[str, Any]:
    return {"stations": STATIONS}


@app.post("/api/v1/bookings")
def create_booking(body: BookingIn) -> Dict[str, Any]:
    if not any(s["id"] == body.station_id for s in STATIONS):
        raise HTTPException(status_code=404, detail="station not found")
    bid = f"bk-{uuid.uuid4().hex[:10]}"
    rec = {
        "id": bid,
        "candidate_id": body.candidate_id,
        "station_id": body.station_id,
        "slot_start": body.slot_start,
        "status": "booked",
        "created_at": _now(),
    }
    BOOKINGS[bid] = rec
    cand = CANDIDATES.get(body.candidate_id)
    if cand:
        cand["station_id"] = body.station_id
        cand["status"] = "booked"
    _emit("booking.created", {"booking_id": bid, "station_id": body.station_id})
    return rec


@app.get("/api/v1/bookings/{booking_id}")
def get_booking(booking_id: str) -> Dict[str, Any]:
    if booking_id not in BOOKINGS:
        raise HTTPException(status_code=404, detail="booking not found")
    return BOOKINGS[booking_id]


@app.post("/api/v1/bookings/{booking_id}/reschedule")
def reschedule_booking(booking_id: str, body: RescheduleIn) -> Dict[str, Any]:
    if booking_id not in BOOKINGS:
        raise HTTPException(status_code=404, detail="booking not found")
    b = BOOKINGS[booking_id]
    b["slot_start"] = body.slot_start
    b["updated_at"] = _now()
    return b


@app.post("/api/v1/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: str) -> Dict[str, Any]:
    if booking_id not in BOOKINGS:
        raise HTTPException(status_code=404, detail="booking not found")
    b = BOOKINGS[booking_id]
    b["status"] = "cancelled"
    b["updated_at"] = _now()
    _emit("booking.cancelled", {"booking_id": booking_id})
    return b


# --------------------------------------------------------------------------
# 调试：事件 outbox
# --------------------------------------------------------------------------


@app.get("/api/v1/events")
def list_events() -> Dict[str, Any]:
    return {"events": EVENTS}
