#!/usr/bin/env python3
"""compose 内的应用/业务指标。

看板用 rate() 和 histogram_quantile()。计数器不涨，分位就是 NaN，
面板显示 No data。这里按墙钟递增，标签只用手册白名单。
"""
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROUTES = (
    "/api/iam/auth/login",
    "/api/iam/auth/qr/{provider}/start",
    "/healthz",
)
BUCKETS = ("0.05", "0.1", "0.25", "0.5", "1", "2.5")


def exposition(tick: int) -> str:
    lines = []

    def sample(name, labels, value):
        if labels:
            body = ",".join(f'{k}="{v}"' for k, v in labels.items())
            lines.append(f"{name}{{{body}}} {value}")
        else:
            lines.append(f"{name} {value}")

    for route in ROUTES:
        for status, step in (("2xx", 50), ("4xx", 2), ("5xx", 1)):
            sample(
                "msp_http_requests_total",
                {"service": "iam", "route": route, "status_class": status},
                tick * step,
            )
        seen = tick * 40
        for le in BUCKETS:
            sample(
                "msp_http_request_duration_seconds_bucket",
                {"service": "iam", "route": route, "le": le},
                seen,
            )
        sample(
            "msp_http_request_duration_seconds_bucket",
            {"service": "iam", "route": route, "le": "+Inf"},
            seen,
        )
        sample("msp_http_request_duration_seconds_sum", {"service": "iam", "route": route}, tick * 4)
        sample("msp_http_request_duration_seconds_count", {"service": "iam", "route": route}, seen)

    for result, step in (("success", 20), ("error", 1)):
        sample(
            "msp_async_task_total",
            {"service": "iam", "task": "review", "result": result},
            tick * step,
        )
    seen = tick * 20
    for le in BUCKETS:
        sample(
            "msp_async_task_duration_seconds_bucket",
            {"service": "iam", "task": "review", "le": le},
            seen,
        )
    sample(
        "msp_async_task_duration_seconds_bucket",
        {"service": "iam", "task": "review", "le": "+Inf"},
        seen,
    )
    sample("msp_async_task_duration_seconds_sum", {"service": "iam", "task": "review"}, tick * 2)
    sample("msp_async_task_duration_seconds_count", {"service": "iam", "task": "review"}, seen)

    sample("msp_queue_backlog_depth", {"queue": "review"}, 12)
    sample("msp_business_logins_total", {"service": "iam"}, tick * 3)
    sample("msp_business_event_signups_total", {"service": "iam"}, tick * 2)
    for stage in ("new", "qualified"):
        sample(
            "msp_business_opportunity_status_changes_total",
            {"service": "iam", "to_stage": stage},
            tick,
        )
    for tool in ("summary", "classify"):
        sample("msp_business_ai_tool_calls_total", {"service": "iam", "tool": tool}, tick)
    sample("msp_business_ai_review_backlog", {"queue": "ai-review"}, 7)
    for platform in ("ios", "android"):
        sample(
            "msp_business_miniapp_client_errors_total",
            {"service": "iam", "platform": platform},
            tick,
        )
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?", 1)[0] != "/metrics":
            self.send_response(404)
            self.end_headers()
            return
        body = exposition(int(time.time())).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
