#!/usr/bin/env python3
"""Manual smoke helper: apply a synthetic patch against a running instance.

Usage:
    python scripts/apply_demo_patch.py --base-url http://127.0.0.1:8080 \
        --token tok-alice-admin --node node-1
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--token", default="tok-alice-admin")
    parser.add_argument("--node", default="node-1")
    parser.add_argument("--version", default="1.4.2")
    parser.add_argument("--package", default="storage-agent")
    parser.add_argument(
        "--checksum",
        default="a" * 64,
    )
    args = parser.parse_args()

    payload = {
        "patch_version": args.version,
        "package_name": args.package,
        "checksum_sha256": args.checksum,
        "nodes": [args.node],
        "notes": "synthetic demo patch",
    }
    request = urllib.request.Request(
        f"{args.base_url.rstrip('/')}/api/storage/patches",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {args.token}",
            "Content-Type": "application/json",
            "X-Request-Id": "demo-smoke-001",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            print(response.status)
            print(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(exc.code)
        print(exc.read().decode("utf-8"))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
