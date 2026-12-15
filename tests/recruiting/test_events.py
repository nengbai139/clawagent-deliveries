"""验收 4：状态变更事件 + Webhook HMAC 签名 + 失败重试 + 幂等。"""

from app.recruiting.events import Outbox, sign_body, verify_body


def test_hmac_signature_and_verify():
    body = b'{"event_id":"e1"}'
    sig = sign_body(body, "secret-key")
    assert verify_body(body, "secret-key", sig)
    assert not verify_body(body, "wrong-key", sig)


def test_state_change_records_event():
    box = Outbox()
    box.record("e1", "cand-1", "new", "contacted")
    assert len(box.events) == 1
    assert box.events[0]["to_state"] == "contacted"


def test_repeated_event_id_is_idempotent():
    box = Outbox()
    box.record("e1", "c1", "new", "contacted")
    box.record("e1", "c1", "new", "contacted")   # 重复 record
    assert len(box.events) == 1


def test_delivery_succeeds_first_try():
    box = Outbox()
    evt = box.record("e1", "c1", "new", "contacted")
    sent = []
    ok = box.deliver(evt, "secret", lambda b, s: sent.append((b, s)) or True)
    assert ok
    assert len(sent) == 1
    # 验签能过
    assert verify_body(sent[0][0], "secret", sent[0][1])


def test_repeated_delivery_is_idempotent():
    box = Outbox()
    evt = box.record("e1", "c1", "new", "contacted")
    box.deliver(evt, "secret", lambda b, s: True)
    # 再推同一条 ⇒ 不重发
    calls = []
    ok = box.deliver(evt, "secret", lambda b, s: calls.append(1) or True)
    assert ok
    assert calls == []


def test_delivery_retries_on_failure():
    box = Outbox()
    evt = box.record("e1", "c1", "new", "contacted")
    attempts = {"n": 0}

    def flaky(b, s):
        attempts["n"] += 1
        return attempts["n"] >= 3   # 前两次失败，第三次成功

    ok = box.deliver(evt, "secret", flaky)
    assert ok
    assert attempts["n"] == 3
    # 投递记录有 3 次尝试
    assert len(box.deliveries) == 3


def test_delivery_gives_up_after_3_failures():
    box = Outbox()
    evt = box.record("e1", "c1", "new", "contacted")
    ok = box.deliver(evt, "secret", lambda b, s: False)
    assert not ok
    assert len(box.deliveries) == 3
