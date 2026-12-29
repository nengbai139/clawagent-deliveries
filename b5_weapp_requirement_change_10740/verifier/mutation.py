#!/usr/bin/env python3
"""变异测试：向参考解注入 6 个缺陷，确认 verifier 全部杀死（score < 100 / status=fail）。"""
import argparse
import json
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from verifier import checks  # noqa: E402
from verifier.config import load_config  # noqa: E402

MUTANTS = [
    {
        "name": "wrong_platinum_label",
        "description": "字段映射变异：platinum 的 tier_label 写成错误的「黄金会员」",
        "search": "  platinum: { tier_label: '铂金会员', privileges: ['积分兑换', '生日礼遇', '专属客服', '机场贵宾厅'] }",
        "replace": "  platinum: { tier_label: '黄金会员', privileges: ['积分兑换', '生日礼遇', '专属客服', '机场贵宾厅'] }",
    },
    {
        "name": "drop_privileges",
        "description": "字段映射变异：privileges 恒为空数组",
        "search": "    privileges: Array.isArray(raw.privileges) ? raw.privileges.slice() : meta.privileges.slice(),",
        "replace": "    privileges: [],",
    },
    {
        "name": "write_v1_cache_shape",
        "description": "缓存结构变异：升级/加载后仍按 v1 的 member 字段写缓存",
        "search": "  return storage.setCache({ version: CACHE_VERSION, data: cloneMember(view) }, now);",
        "replace": "  return storage.setCache({ version: 1, member: cloneMember(view) }, now);",
    },
    {
        "name": "remove_legacy_migration",
        "description": "缓存迁移变异：不再识别 v1 旧缓存，直接回源请求",
        "search": "  if (cached.member) {\n    return cached.member; // v1 旧缓存迁移入口\n  }",
        "replace": "  // 变异：移除 v1 旧缓存迁移分支",
    },
    {
        "name": "skip_cache_refresh_after_upgrade",
        "description": "缓存路径变异：升级成功后不刷新缓存",
        "search": "        writeCache(promoted, Date.now());",
        "replace": "        // 变异：升级成功后不刷新缓存",
    },
    {
        "name": "no_rollback_on_upgrade_failure",
        "description": "错误分支变异：升级失败后不回滚乐观更新",
        "search": "        this.setData({ member: previous, upgrading: false, error: '升级失败，请稍后重试' });",
        "replace": "        this.setData({ member: this.data.member, upgrading: false, error: '升级失败，请稍后重试' });",
    },
]


def run_mutants(now=None, node=None, timeout=None, rounds=1):
    cfg = load_config()
    effective_now = cfg["now"] if now is None else int(now)
    effective_node = cfg["node"] if node is None else node
    effective_timeout = cfg["timeout"] if timeout is None else int(timeout)
    results = []
    for mutant in MUTANTS:
        with checks.prepared_submission("reference_solution") as workdir:
            target = Path(workdir) / "pages" / "member" / "member.js"
            source = target.read_text(encoding="utf-8")
            if mutant["search"] not in source:
                raise RuntimeError("变异体 %s 的锚点未找到" % mutant["name"])
            mutated = source.replace(mutant["search"], mutant["replace"], 1)
            if mutated == source:
                raise RuntimeError("变异体 %s 未产生差异" % mutant["name"])
            target.write_text(mutated, encoding="utf-8")
            round_summaries = []
            round_results = []
            for _ in range(rounds):
                check_results, summary = checks.evaluate(
                    workdir,
                    now=effective_now,
                    node=effective_node,
                    timeout=effective_timeout,
                )
                round_results.append(check_results)
                round_summaries.append(summary)
            # 保守口径：任一轮出现失败即判该变异体被杀死。
            failed = []
            for index in range(len(round_results[0])):
                entries = [round_checks[index] for round_checks in round_results]
                if any(not entry["passed"] for entry in entries):
                    first_fail = next(entry for entry in entries if not entry["passed"])
                    failed.append(
                        {
                            "name": first_fail["name"],
                            "kind": first_fail["kind"],
                            "message": first_fail["message"],
                        }
                    )
            killed = len(failed) > 0
            results.append(
                {
                    "name": mutant["name"],
                    "description": mutant["description"],
                    "killed": killed,
                    "score": min(summary["score"] for summary in round_summaries),
                    "status": "fail" if killed else "pass",
                    "failed_checks": failed,
                }
            )
    killed_count = sum(1 for item in results if item["killed"])
    return {
        "total": len(results),
        "killed": killed_count,
        "survived": len(results) - killed_count,
        "mutants": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="B5 verifier 变异测试（6 个变异体）")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--now", type=int, default=None)
    parser.add_argument("--node", default=None)
    parser.add_argument("--timeout", type=int, default=None)
    args = parser.parse_args(argv)
    payload = run_mutants(now=args.now, node=args.node, timeout=args.timeout, rounds=args.rounds)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in payload["mutants"]:
            print("[%s] %s — %s (score=%s, failed=%s)" % (
                "KILLED" if item["killed"] else "SURVIVED",
                item["name"],
                item["description"],
                item["score"],
                ",".join(check["name"] for check in item["failed_checks"]) or "-",
            ))
        print("killed=%s/%s survived=%s" % (payload["killed"], payload["total"], payload["survived"]))
    return 0 if payload["survived"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
