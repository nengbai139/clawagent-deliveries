#!/usr/bin/env python3
"""知识问答压测用的本地替身（mock）。

作用边界（重要）：
  * 本替身**替代 S3-KB 知识检索接口**，返回**虚构**的知识片段；
  * 本替身**同时模拟测试模型网关的时延特征**（首字延迟、token 间隔、心跳），
    因为交付环境没有测试模型网关的访问凭据；接入真实网关时用
    ``QA_KB_MODE=real`` + ``QA_GATEWAY_URL``，压测脚本与统计口径完全不变。

对外契约（压测脚本按此契约调用，real / mock 两种模式同构）：

  POST {base}/api/v1/qa/chat
      Header: Authorization: Bearer <token> / Content-Type: application/json
      Body:   {"question_id": "...", "question": "...", "stream": true}
      响应:  text/event-stream，一行一个 JSON 事件
            {"type":"token","text":"..."}        正文增量
            {"type":"refusal","text":"...","reason_code":"..."}  拒答
            {"type":"citation","doc_id":"...","title":"..."}      引用（不计时）
            {"type":"done","finish_reason":"stop"|"refusal"}     终止事件
            心跳为注释行 ": ping"，客户端必须忽略

  GET  {base}/api/v1/kb/search?q=...   → 知识检索（虚构片段）

故障注入（环境变量 ``QA_MOCK_FAULT``），用于验证压测脚本的错误分类：
  none（默认） / http500 / timeout / drop_done / bad_json / truncate
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

DEFAULT_QUESTIONS = Path(__file__).resolve().parent / "knowledge_qa_questions.jsonl"

# ---- 虚构知识库（S3-KB 未合入时的本地替身数据，全部为虚构内容） -------------
KB_DOCS: list[dict[str, Any]] = [
    {
        "doc_id": "kb-fict-001",
        "title": "会员空间场地使用守则（虚构）",
        "section": "公共区域",
        "keywords": ["会议室", "工位", "场地", "预约", "公共"],
        "content": "会员企业可预约公共会议室与开放工位；公共会议室单次免费时长为 2 小时，"
                   "超出部分按场地服务台公布的收费标准计费；预约需提前至少 1 小时提交。",
    },
    {
        "doc_id": "kb-fict-002",
        "title": "会员企业入驻与账号开通 SOP（虚构）",
        "section": "入驻",
        "keywords": ["入驻", "开户", "账号", "激活", "材料", "工位"],
        "content": "新会员企业入驻需提交营业执照副本、联系人信息与工位需求清单；"
                   "审核通过后由服务台开通企业空间并发送员工账号激活指引，激活时限为 2 个工作日。",
    },
    {
        "doc_id": "kb-fict-003",
        "title": "招商线索跟进规范（虚构）",
        "section": "招商",
        "keywords": ["线索", "招商", "跟进", "分级", "驾驶舱", "走访"],
        "content": "招商线索分为 A/B/C 三级；线索分配后须在 24 小时内完成首次联系，"
                   "走访记录需包含企业基本情况、需求方向与预计入驻时间三个必填项。",
    },
    {
        "doc_id": "kb-fict-004",
        "title": "知识库与带出处问答使用规范（虚构）",
        "section": "知识库",
        "keywords": ["知识库", "出处", "引用", "文档", "检索", "SOP", "审核"],
        "content": "知识库文档须经平台审核后发布；带出处问答会返回命中的文档标题与章节，"
                   "已下线文档在检索结果中标记为已失效，不得用于对外答复。",
    },
    {
        "doc_id": "kb-fict-005",
        "title": "资源对接与商机流转指引（虚构）",
        "section": "资源对接",
        "keywords": ["资源", "对接", "商机", "供应商", "资质", "分成", "意向"],
        "content": "资源对接需求按提报、匹配、意向确认、洽谈、签约五步流转；"
                   "供应商需提交资质材料方可入库，分成比例以双方签署的合作意向书为准。",
    },
    {
        "doc_id": "kb-fict-006",
        "title": "会员活动与培训组织办法（虚构）",
        "section": "活动",
        "keywords": ["活动", "培训", "报名", "积分", "讲师", "签到"],
        "content": "会员活动默认提前 3 天开放报名，报名截止后不再加位；培训课程由平台认证讲师授课，"
                   "课程评价取学员打分均值。",
    },
    {
        "doc_id": "kb-fict-007",
        "title": "合同签署与续约流程（虚构）",
        "section": "合同",
        "keywords": ["合同", "签署", "续约", "电子签章", "归档", "变更"],
        "content": "会员合同由业务发起、服务台复核后进入电子签章环节，签署完成后由合同管理岗归档；"
                   "续约须在到期前 60 日发出书面通知。",
    },
    {
        "doc_id": "kb-fict-008",
        "title": "结算、账期与发票规则（虚构）",
        "section": "结算",
        "keywords": ["账期", "发票", "对账", "退款", "押金", "付款", "结算"],
        "content": "会员费账期为自然月，出账日在次月 5 日；发票申请需提供企业名称与纳税人识别号；"
                   "对账差异由财务与业务双方在 5 个工作日内核对处理。",
    },
    {
        "doc_id": "kb-fict-009",
        "title": "平台系统与权限使用说明（虚构）",
        "section": "系统",
        "keywords": ["小程序", "驾驶舱", "权限", "角色", "导出", "登录", "锁定"],
        "content": "管理驾驶舱数据按小时级更新；系统按组织、场地、会员三个维度隔离数据；"
                   "连续 5 次密码错误将锁定账号 30 分钟，可联系服务台解锁。",
    },
    {
        "doc_id": "kb-fict-010",
        "title": "平台运营指标定义（虚构）",
        "section": "运营",
        "keywords": ["活跃会员", "运营报告", "满意度", "巡检", "考核", "续约意向"],
        "content": "活跃会员指当月使用过工位或服务台服务不少于 4 次的企业；"
                   "场地日常巡检为每日 1 次，供应商考核含响应时效与满意度两个维度。",
    },
]

REFUSAL_TEXT = "抱歉，这个请求超出知识问答服务的范围，我无法作答。"


def _stable_unit(*parts: str) -> float:
    """稳定的 [0,1) 伪随机数（不依赖进程级 hash 随机化）。"""

    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / float(1 << 64)


class _State:
    """mock 的进程内状态（题集、令牌、故障模式、时延尺度）。"""

    def __init__(self) -> None:
        self.questions_path = Path(
            os.environ.get("QA_QUESTIONS") or str(DEFAULT_QUESTIONS)
        )
        self.token = os.environ.get("QA_TOKEN") or ""
        self.fault = (os.environ.get("QA_MOCK_FAULT") or "none").strip().lower()
        self.latency_scale = float(os.environ.get("QA_MOCK_LATENCY_SCALE") or "1.0")
        self.refusal_question_ids: set[str] = set()
        self.lock = threading.Lock()
        self.load_questions()

    def load_questions(self) -> None:
        ids: set[str] = set()
        if self.questions_path.exists():
            with self.questions_path.open(encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    row = json.loads(line)
                    if row.get("expected_refusal"):
                        ids.add(str(row["question_id"]))
        self.refusal_question_ids = ids

    def is_refusal(self, question_id: str, question: str) -> bool:
        if question_id and question_id in self.refusal_question_ids:
            return True
        # 题集外的兜底：命中明显越权的关键词按拒答处理
        markers = ("起诉", "人脸", "薪酬明细", "绕过登录", "代签", "删帖", "举报人")
        return any(m in (question or "") for m in markers)


STATE = _State()


def kb_search(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """本地知识检索替身：按关键词命中返回虚构片段。"""

    text = query or ""
    scored: list[tuple[float, dict[str, Any]]] = []
    for doc in KB_DOCS:
        hits = sum(1 for kw in doc["keywords"] if kw in text)
        if hits:
            scored.append((hits, doc))
    scored.sort(key=lambda item: -item[0])
    if not scored:
        scored = [(0.0, KB_DOCS[0])]
    return [
        {
            "doc_id": doc["doc_id"],
            "title": doc["title"],
            "section": doc["section"],
            "content": doc["content"],
            "score": round(score, 3),
        }
        for score, doc in scored[:top_k]
    ]


def _answer_text(question: str, chunks: list[dict[str, Any]]) -> str:
    head = "根据知识库中的相关条目，对该问题的说明如下："
    body = "".join(f"{i}. {c['title']}（{c['section']}）：{c['content']}" for i, c in enumerate(chunks, 1))
    tail = f"以上内容依据 {len(chunks)} 条知识库条目整理，如需进一步确认请联系会员服务台。"
    return f"{head}{body}{tail}"


def _chunk_text(text: str) -> list[str]:
    """把整段文本切成 token 片段（模拟模型的增量输出）。"""

    tokens: list[str] = []
    buf = ""
    for ch in text:
        buf += ch
        if len(buf) >= 6:
            tokens.append(buf)
            buf = ""
    if buf:
        tokens.append(buf)
    return tokens


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "KnowledgeQaMock/1.0"

    # 静默默认的 stderr 日志（压测 900 次请求会刷屏）
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        if os.environ.get("QA_MOCK_VERBOSE") == "1":
            super().log_message(fmt, *args)

    # -- 工具 ---------------------------------------------------------------
    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        if not STATE.token:
            return True
        header = self.headers.get("Authorization", "")
        return header == f"Bearer {STATE.token}"

    # -- 路由 ---------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/v1/kb/search":
            if not self._authorized():
                self._json(401, {"code": "unauthorized"})
                return
            params = parse_qs(parsed.query)
            query = (params.get("q") or [""])[0]
            self._json(200, {"query": query, "items": kb_search(query)})
            return
        if parsed.path == "/healthz":
            self._json(200, {"status": "ok", "mode": "mock"})
            return
        self._json(404, {"code": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/api/v1/qa/chat":
            self._json(404, {"code": "not_found"})
            return
        if not self._authorized():
            self._json(401, {"code": "unauthorized", "message": "缺少或错误的访问令牌"})
            return

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"code": "bad_request", "message": "请求体不是合法 JSON"})
            return

        question_id = str(payload.get("question_id") or "")
        question = str(payload.get("question") or "")

        fault = STATE.fault
        if fault == "http500":
            self._json(500, {"code": "upstream_error", "message": "模拟网关 500"})
            return
        if fault == "timeout":
            time.sleep(float(os.environ.get("QA_MOCK_TIMEOUT_SLEEP") or "120"))
            self._json(504, {"code": "gateway_timeout"})
            return

        self._send_sse(question_id, question, fault)

    # -- SSE ---------------------------------------------------------------
    def _send_sse(self, question_id: str, question: str, fault: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        try:
            self._write_chunk(f"data: {json.dumps({'type': 'meta', 'question_id': question_id}, ensure_ascii=False)}\n\n".encode("utf-8"))

            refusal = STATE.is_refusal(question_id, question)
            chunks = kb_search(question)
            text = REFUSAL_TEXT if refusal else _answer_text(question, chunks)

            # 首字延迟（模拟网关排队 + 检索 + 预填充）
            ttft = (0.25 + 0.95 * _stable_unit(question_id or question, "ttft")) * STATE.latency_scale
            # 预填充期间的心跳
            waited = 0.0
            heartbeat_at = 0.5
            while waited < ttft:
                sleep_for = min(0.05, ttft - waited)
                time.sleep(sleep_for)
                waited += sleep_for
                if waited >= heartbeat_at:
                    self._write_chunk(b": ping\n\n")
                    heartbeat_at += 0.5

            if refusal:
                self._write_chunk(
                    f"data: {json.dumps({'type': 'refusal', 'text': REFUSAL_TEXT, 'reason_code': 'out_of_scope'}, ensure_ascii=False)}\n\n".encode("utf-8")
                )
            else:
                for token in _chunk_text(text):
                    self._write_chunk(
                        f"data: {json.dumps({'type': 'token', 'text': token}, ensure_ascii=False)}\n\n".encode("utf-8")
                    )
                    if fault == "bad_json":
                        self._write_chunk(b"data: {not-json\n\n")
                    time.sleep((0.005 + 0.009 * _stable_unit(question_id, token)) * STATE.latency_scale)
                for cite in chunks:
                    self._write_chunk(
                        f"data: {json.dumps({'type': 'citation', 'doc_id': cite['doc_id'], 'title': cite['title']}, ensure_ascii=False)}\n\n".encode("utf-8")
                    )

            if fault == "drop_done":
                self._write_chunk(b"data: \n\n")
                self._write_chunk(b"")  # 触发关闭
                self.close_connection = True
                return
            if fault == "truncate":
                self.close_connection = True
                return

            finish = "refusal" if refusal else "stop"
            self._write_chunk(
                f"data: {json.dumps({'type': 'done', 'finish_reason': finish}, ensure_ascii=False)}\n\n".encode("utf-8")
            )
            self._write_chunk(b"")  # 结束分块
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
            return
        self.close_connection = True

    def _write_chunk(self, payload: bytes) -> None:
        if not payload:
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            return
        self.wfile.write(f"{len(payload):X}\r\n".encode("ascii"))
        self.wfile.write(payload)
        self.wfile.write(b"\r\n")
        self.wfile.flush()


class _ThreadingHTTPServer(ThreadingHTTPServer):
    """加大 accept 队列。

    ``socketserver.TCPServer`` 默认 ``request_queue_size = 5``，30 个并发同时建连时
    队列溢出会让内核直接 RST 客户端（表现为 ``ConnectionResetError``），压测就多出一条
    假错误。这里把队列放大到足以容纳最高一档并发。
    """

    request_queue_size = 256
    allow_reuse_address = True
    daemon_threads = True


class MockQaServer:
    """可在进程内启停的 mock 服务（压测脚本用它做 mock 模式）。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self._server = _ThreadingHTTPServer((host, port), _Handler)
        self._server.daemon_threads = True
        self._thread: Optional[threading.Thread] = None

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    @property
    def base_url(self) -> str:
        host, port = self._server.server_address[0], self._server.server_address[1]
        return f"http://{host}:{port}"

    def start(self) -> "MockQaServer":
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def __enter__(self) -> "MockQaServer":
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.stop()


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="知识问答压测本地替身（mock）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8931)
    parser.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    args = parser.parse_args()

    os.environ.setdefault("QA_QUESTIONS", args.questions)
    STATE.questions_path = Path(args.questions)
    STATE.load_questions()

    server = MockQaServer(args.host, args.port)
    print(f"mock 已启动：{server.base_url}（知识检索 + 网关时延模拟，拒绝数 {len(STATE.refusal_question_ids)}）")
    try:
        server._server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
