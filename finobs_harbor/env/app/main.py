"""命令行入口：执行一次对账或输出 Prometheus 指标。"""

from __future__ import annotations

import argparse
import json

import psycopg

from app import config, ledger_svc

try:  # 故障基线尚未实现 observe.py，允许 reconcile 子命令先跑通
    from app import observe
except ImportError:  # pragma: no cover
    observe = None  # type: ignore[assignment]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="finobs")
    sub = parser.add_subparsers(dest="command", required=True)
    reconcile_cmd = sub.add_parser("reconcile", help="对账 ledger_raw -> ledger_entry")
    reconcile_cmd.add_argument("--trace-id", default=None)
    sub.add_parser("metrics", help="输出 Prometheus 文本格式指标")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if observe is not None:
        observe.configure_logging()
    if args.command == "reconcile":
        with psycopg.connect(config.database_url()) as conn:
            result = ledger_svc.reconcile(conn, trace_id=args.trace_id)
            conn.commit()
        print(json.dumps(result, sort_keys=True, ensure_ascii=False, default=str))
        return 0
    if args.command == "metrics":
        if observe is None:
            raise SystemExit("observe.py is not implemented")
        print(observe.METRICS.render(), end="")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
