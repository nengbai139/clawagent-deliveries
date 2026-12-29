#!/usr/bin/env python3
"""Runs one model trial for task #13617 against an Anthropic-compatible API.

Reads the task prompt built from the workspace sources/tests, sends it to the
configured endpoint, parses the returned file blocks, scores them with
``verifier/checks.py`` and writes a machine-readable trial record.

Environment:
    ANTHROPIC_BASE_URL       e.g. https://api.deepseek.com/anthropic
    ANTHROPIC_AUTH_TOKEN     API key for the endpoint
    ANTHROPIC_MODEL          model id (e.g. deepseek-flash)

Usage:
    python3 assets/run_model_trial.py --out assets/model_trial_<model>.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

TASK_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = TASK_ROOT / "workspace"
sys.path.insert(0, str(TASK_ROOT / "verifier"))

import checks  # noqa: E402

FILES_FOR_MODEL = [
    "src/rsa_padding.rs",
    "src/aes_ctr.rs",
    "src/constcmp.rs",
    "tests/oracle_test.rs",
    "tests/ctr_test.rs",
    "tests/constcmp_test.rs",
]

SYSTEM_PROMPT = (
    "You are a senior Rust security engineer doing a security-patching benchmark task. "
    "Return only the requested file blocks, no explanations."
)

INSTRUCTIONS = """Fix the three security defects in the fictitious Rust crate `cryptopatch-lib`.

Constraints:
- Only edit src/rsa_padding.rs, src/aes_ctr.rs and src/constcmp.rs. Do not change tests or Cargo.toml.
- Keep every public signature and type unchanged.
- rsa_padding: every malformed PKCS#1 v1.5 type-2 block must return Err(PadError::Invalid); valid blocks decode; no data-dependent early exit over secret bytes. Remove the TODO: FIX comment.
- aes_ctr: ctr_increment must use checked arithmetic, return Err(CtrError::CounterOverflow) on overflow and leave the counter unchanged (u128::MAX). Remove the TODO: FIX comment.
- constcmp: ct_eq must inspect every byte of equal-length inputs (constant-time accumulation, no early return) and store a.len() in LAST_COMPARE_UNITS. Remove the TODO: FIX comment.
- No `unsafe`, keep `cargo fmt` and `cargo clippy --all-targets -- -D warnings` clean.

Respond with exactly three blocks in this format (full file contents, nothing else):
===FILE src/rsa_padding.rs===
<full file content>
===END FILE===
===FILE src/aes_ctr.rs===
<full file content>
===END FILE===
===FILE src/constcmp.rs===
<full file content>
===END FILE===

Current files:
"""

FILE_BLOCK_RE = re.compile(
    r"===FILE\s+(?P<path>[\w./-]+)\s*===\s*\n(?P<content>.*?)\n===END FILE===",
    re.DOTALL,
)


def build_prompt() -> str:
    parts = [INSTRUCTIONS]
    for rel in FILES_FOR_MODEL:
        content = (WORKSPACE / rel).read_text(encoding="utf-8")
        parts.append(f"\n--- BEGIN {rel} ---\n{content}\n--- END {rel} ---\n")
    return "".join(parts)


def parse_files(text: str) -> dict[str, str]:
    files: dict[str, str] = {}
    for match in FILE_BLOCK_RE.finditer(text):
        rel = match.group("path").strip()
        content = match.group("content")
        if not content.endswith("\n"):
            content += "\n"
        files[rel] = content
    return files


def call_api(base_url: str, token: str, model: str, prompt: str) -> dict:
    url = base_url.rstrip("/") + "/v1/messages"
    body = json.dumps(
        {
            "model": model,
            "max_tokens": 16384,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "content-type": "application/json",
            "x-api-key": token,
            "anthropic-version": "2023-06-01",
        },
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read().decode("utf-8"))


def extract_text(payload: dict) -> str:
    chunks = []
    for block in payload.get("content", []):
        if block.get("type") == "text":
            chunks.append(block.get("text", ""))
    return "".join(chunks)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=os.environ.get("ANTHROPIC_MODEL", "deepseek-flash"))
    parser.add_argument("--base-url", default=os.environ.get("ANTHROPIC_BASE_URL", ""))
    parser.add_argument("--token", default=os.environ.get("ANTHROPIC_AUTH_TOKEN", ""))
    parser.add_argument("--out", required=True)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if not args.base_url or not args.token:
        parser.error("ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN (or --base-url/--token) required")

    prompt = build_prompt()
    started = time.monotonic()
    payload = call_api(args.base_url, args.token, args.model, prompt)
    request_seconds = round(time.monotonic() - started, 3)
    output_text = extract_text(payload)
    files = parse_files(output_text)
    missing = [rel for rel in FILES_FOR_MODEL[:3] if rel not in files]

    if missing:
        report = {"error": f"missing file blocks: {missing}", "total": 0, "passed": False}
        score_seconds = 0.0
    else:
        # Ignore anything outside the three allowed target files.
        overlay = {k: v for k, v in files.items() if k in FILES_FOR_MODEL[:3]}
        scoring_started = time.monotonic()
        report = checks.evaluate(
            overlay=overlay, rounds=args.rounds, label=f"model:{args.model}"
        )
        score_seconds = round(time.monotonic() - scoring_started, 3)

    record = {
        "schema": "cryptopatch-model-trial/v1",
        "task_id": "13617",
        "model_requested": args.model,
        "model_reported": payload.get("model"),
        "provider": args.base_url,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "protocol": "Anthropic-compatible /v1/messages, non-streaming, max_tokens=16384",
        "timing_seconds": {
            "request": request_seconds,
            "scoring": score_seconds,
            "total": round(request_seconds + score_seconds, 3),
        },
        "usage": payload.get("usage", {}),
        "stop_reason": payload.get("stop_reason"),
        "input": {
            "system": SYSTEM_PROMPT,
            "prompt": prompt,
        },
        "output": {
            "raw_text": output_text,
            "content_blocks": [
                {
                    "type": block.get("type"),
                    "length": len(block.get("thinking", "") or block.get("text", "")),
                }
                for block in payload.get("content", [])
            ],
            "parsed_files": sorted(files),
        },
        "submission_overlay": files,
        "verifier": report,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"model={args.model} reported={payload.get('model')} files={sorted(files)} "
        f"total={report.get('total')} raw_total={report.get('raw_total')} "
        f"passed={report.get('passed')} request_seconds={request_seconds}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
