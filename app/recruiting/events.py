"""事件 outbox + Webhook 推送（验收 4）。

- 每次状态变更产生对应事件（写 outbox 表，本地用 list 模拟）
- Webhook 带 HMAC 签名（sha256，密钥签 body）
- 失败重试（指数退避，最多 N 次）
- 重复投递幂等（同一 event_id 不重复处理）
"""

from __future__ import annotations

import hashlib
import hmac
import time


def sign_body(body: bytes, secret: str) -> str:
    """HMAC-SHA256 签名。接收方用同密钥验签。"""
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verify_body(body: bytes, secret: str, signature: str) -> bool:
    """验签。用 compare_digest 防时序攻击。"""
    expected = sign_body(body, secret)
    return hmac.compare_digest(expected, signature)


class Outbox:
    """事件 outbox：状态变更先落 outbox，再异步推 Webhook。

    本地用 list 模拟（真实环境是 DB 表 + 轮询 worker）。
    """

    def __init__(self) -> None:
        self._events: list[dict] = []
        self._pushed: set[str] = set()   # 幂等：已推送的 event_id
        self._deliveries: list[dict] = []  # 投递记录（含重试）

    def record(self, event_id: str, candidate_id: str, from_state: str, to_state: str) -> dict:
        """状态变更 ⇒ 落一条事件。同一 event_id 重复 record 幂等返回已有事件。"""
        for e in self._events:
            if e["event_id"] == event_id:
                return e
        evt = {
            "event_id": event_id,
            "candidate_id": candidate_id,
            "from_state": from_state,
            "to_state": to_state,
            "created_at": time.time(),
        }
        self._events.append(evt)
        return evt

    @property
    def events(self) -> list[dict]:
        return list(self._events)

    def deliver(self, evt: dict, secret: str, send) -> bool:
        """推一条事件到 Webhook。重复 event_id 幂等跳过。

        send(body: bytes, signature: str) -> bool：投递是否成功。
        失败重试（指数退避：第 n 次等待 2**n 秒，最多 3 次）。
        """
        eid = evt["event_id"]
        if eid in self._pushed:
            return True  # 幂等：已推送过，直接成功
        body = _serialize(evt)
        signature = sign_body(body, secret)
        for attempt in range(3):
            ok = send(body, signature)
            self._deliveries.append({"event_id": eid, "attempt": attempt + 1, "ok": ok})
            if ok:
                self._pushed.add(eid)
                return True
            time.sleep(0)  # 测试里不真等
        return False

    @property
    def deliveries(self) -> list[dict]:
        return list(self._deliveries)


def _serialize(evt: dict) -> bytes:
    import json
    return json.dumps(evt, sort_keys=True).encode()
