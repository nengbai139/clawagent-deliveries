#!/usr/bin/env python3
"""校验审计日志哈希链；任意一行被篡改后，能指出第一个被篡改的位置。

用法：
    python scripts/verify_audit_chain.py              # 演示：完好链 OK + 篡改检出
    python scripts/verify_audit_chain.py --file audit.json   # 校验 JSON 导出
    python scripts/verify_audit_chain.py --db         # 校验数据库（APP_DATABASE_URL）

退出码：0 = 链完好；1 = 检出篡改。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.security.audit import append_audit, load_chain, verify_chain  # noqa: E402


def _report(broken: list[int]) -> int:
    if not broken:
        print("audit chain: OK")
        return 0
    for idx in broken:
        print(f"tampered at index {idx}")
    return 1


def verify_rows(rows: list[dict]) -> int:
    return _report(verify_chain(rows))


def _demo() -> int:
    rows = append_audit([
        {"action": "candidate.view", "actor_id": "u-1", "target_id": "c-1"},
        {"action": "vault.detokenize", "actor_id": "u-1", "target_id": "t-1"},
        {"action": "candidate.export", "actor_id": "u-2", "target_id": "c-1"},
    ])
    print("[demo] 完好链：")
    code = _report(verify_chain(rows))
    # 篡改第 2 行（index 1）
    tampered = [dict(r) for r in rows]
    tampered[1]["action"] = "candidate.export"  # 篡改动作
    print("[demo] 篡改第 2 行后：")
    _report(verify_chain(tampered))
    return code


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", help="审计链 JSON 文件路径")
    parser.add_argument("--db", action="store_true", help="从数据库读取（APP_DATABASE_URL）")
    args = parser.parse_args()

    if args.file:
        with open(args.file, "r", encoding="utf-8") as fh:
            rows = json.load(fh)
        return verify_rows(rows)

    if args.db:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        import os

        url = os.getenv("APP_DATABASE_URL", "sqlite+pysqlite:///:memory:")
        engine = create_engine(url)
        with sessionmaker(bind=engine)() as session:
            return verify_rows(load_chain(session))

    return _demo()


if __name__ == "__main__":
    raise SystemExit(main())
