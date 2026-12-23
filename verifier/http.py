"""Tiny stdlib HTTP client shared by the verifier modules."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass
class Response:
    status: int
    body: Any
    raw: bytes
    elapsed_ms: float


def request(
    base_url: str,
    method: str,
    path: str,
    body: Any = None,
    timeout: float = 30.0,
) -> Response:
    url = base_url.rstrip("/") + path
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except Exception:
        parsed = None
    return Response(status=status, body=parsed, raw=raw, elapsed_ms=elapsed_ms)


def get_json(base_url: str, path: str, timeout: float = 30.0) -> Response:
    return request(base_url, "GET", path, timeout=timeout)
