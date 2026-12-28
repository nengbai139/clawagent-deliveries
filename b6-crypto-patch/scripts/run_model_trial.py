#!/usr/bin/env python3
"""Run one model trial against task.md and record raw output verbatim.

Reads the Anthropic-compatible Messages API configuration from the
environment:
    ANTHROPIC_BASE_URL     e.g. https://api.anthropic.com
    ANTHROPIC_AUTH_TOKEN   or ANTHROPIC_API_KEY

The model receives the solver-facing contents of task.md (which does NOT include
the reference solution code) and is asked to produce the patched module. Raw
response JSON, extracted text, and provenance metadata are stored under
``--out-dir``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON_BLOCK_RE = re.compile(r"```python[ \t]*\r?\n(.*?)```", re.DOTALL)

SYSTEM_PROMPT = (
    "You are a senior cryptography engineer completing a benchmark task. "
    "Follow the interface contract exactly and return the complete patched "
    "module in the first fenced python block, followed by pytest tests in a "
    "second fenced python block."
)


def call_messages_api(base_url: str, token: str, payload: dict) -> dict:
    """POST to the Anthropic-compatible ``/v1/messages`` endpoint."""
    url = base_url.rstrip("/") + "/v1/messages"
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": token,
            "authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, help="directory under model_runs/")
    parser.add_argument("--model", default=os.environ.get("ANTHROPIC_MODEL", "deepseek-flash"))
    parser.add_argument("--prompt-file", default=str(ROOT / "task.md"))
    parser.add_argument("--max-tokens", type=int, default=8192)
    parser.add_argument("--temperature", type=float, default=1.0)
    args = parser.parse_args(argv)

    base_url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    token = os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")
    if not token:
        print("missing ANTHROPIC_AUTH_TOKEN / ANTHROPIC_API_KEY", file=sys.stderr)
        return 2

    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    payload = {
        "model": args.model,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": prompt}],
    }

    started = time.time()
    response = call_messages_api(base_url, token, payload)
    elapsed = time.time() - started

    text_parts = [
        block.get("text", "")
        for block in response.get("content", [])
        if block.get("type") == "text"
    ]
    raw_text = "".join(text_parts)

    out_dir = Path(args.out_dir)
    solution_dir = out_dir / "solution"
    solution_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "output.md").write_text(raw_text, encoding="utf-8")
    (out_dir / "response.json").write_text(
        json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    blocks = [block.rstrip("\n") for block in PYTHON_BLOCK_RE.findall(raw_text)]
    if blocks:
        (solution_dir / "vuln_app.py").write_text(blocks[0] + "\n", encoding="utf-8")

    meta = {
        "run_name": out_dir.name,
        "requested_model": args.model,
        "response_model": response.get("model"),
        "response_id": response.get("id"),
        "stop_reason": response.get("stop_reason"),
        "usage": response.get("usage"),
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "elapsed_seconds": round(elapsed, 2),
        "prompt_file": Path(args.prompt_file).name,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "response_text_sha256": hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
        "python_block_count": len(blocks),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(
        f"run={out_dir.name} response_id={meta['response_id']} "
        f"response_model={meta['response_model']} stop_reason={meta['stop_reason']} "
        f"text_chars={len(raw_text)} python_blocks={len(blocks)} "
        f"elapsed_seconds={meta['elapsed_seconds']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
