"""独立复核断言：覆盖字段映射、缓存结构/迁移/过期边界、接口联动、错误回滚与回归。

每个 check 都通过 verifier/mock/wxMock.js 以独立 Node 进程加载 workspace 页面并驱动交互，
再用 jsonschema 强校验页面数据与缓存结构。
"""
import json
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from verifier.config import DEFAULTS

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_DIR = PACKAGE_ROOT / "workspace"
NODE_SCRIPT = PACKAGE_ROOT / "verifier" / "mock" / "wxMock.js"

FAR_FUTURE = 4102444800000
CACHE_KEY = "member_detail_cache"
CACHE_TTL_MS = 5 * 60 * 1000

MEMBER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "member_id",
        "name",
        "tier",
        "tier_label",
        "privileges",
        "expired_at",
        "renewal_count",
    ],
    "properties": {
        "member_id": {"type": "string", "minLength": 1},
        "name": {"type": "string"},
        "tier": {"enum": ["basic", "silver", "gold", "platinum"]},
        "tier_label": {"type": "string", "minLength": 1},
        "privileges": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "string", "minLength": 1},
        },
        "expired_at": {"type": "number"},
        "renewal_count": {"type": "integer", "minimum": 0},
    },
}

CACHE_V2_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["version", "cached_at", "expired_at", "data"],
    "properties": {
        "version": {"const": 2},
        "cached_at": {"type": "number"},
        "expired_at": {"type": "number"},
        "data": MEMBER_SCHEMA,
    },
}

GOLD_MEMBER = {
    "member_id": "M1001",
    "name": "林晓（虚构）",
    "tier": "gold",
    "tier_label": "金卡会员",
    "privileges": ["积分兑换", "生日礼遇", "专属客服"],
    "expired_at": FAR_FUTURE,
    "renewal_count": 2,
}

PLATINUM_MEMBER = {
    "member_id": "M1001",
    "name": "林晓（虚构）",
    "tier": "platinum",
    "tier_label": "铂金会员",
    "privileges": ["积分兑换", "生日礼遇", "专属客服", "机场贵宾厅"],
    "expired_at": FAR_FUTURE,
    "renewal_count": 3,
}


class CheckFailure(AssertionError):
    pass


def require(condition, message):
    if not condition:
        raise CheckFailure(message)


def assert_eq(actual, expected, label):
    if actual != expected:
        raise CheckFailure("%s 不一致：期望=%r，实际=%r" % (label, expected, actual))


def validate_schema(instance, schema, label):
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.path))
    if errors:
        detail = "; ".join(
            "%s: %s" % ("/".join(str(part) for part in error.path) or "<root>", error.message)
            for error in errors[:3]
        )
        raise CheckFailure("%s 未通过 jsonschema 强校验：%s；实际=%r" % (label, detail, instance))


def require_rendered(rendered, expected_parts, label="页面渲染结果"):
    for part in expected_parts:
        require(part in rendered, "%s 缺少 %r；实际=%r" % (label, part, rendered))


@contextmanager
def prepared_submission(submission, package_root=None):
    """把 workspace 与 submission 覆盖层合成到临时目录，返回可加载的 workspace 路径。"""
    root = Path(package_root) if package_root else PACKAGE_ROOT
    base = (root / "workspace").resolve()
    target = Path(submission)
    if not target.is_absolute():
        target = root / target
    target = target.resolve()
    if not target.exists():
        raise FileNotFoundError("submission 不存在：%s" % target)
    temp_root = Path(tempfile.mkdtemp(prefix="b5_submission_"))
    work = temp_root / "workspace"
    try:
        shutil.copytree(base, work)
        if target != base:
            if target.is_file():
                raise ValueError("submission 必须是目录：%s" % target)
            for source in target.rglob("*"):
                if source.is_file():
                    rel = source.relative_to(target)
                    dest = work / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, dest)
        yield work
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


class CheckContext:
    def __init__(self, workspace, now=None, node=None, timeout=None):
        self.workspace = str(Path(workspace).resolve())
        self.now = DEFAULTS["now"] if now is None else int(now)
        self.node = node or DEFAULTS["node"]
        self.timeout = DEFAULTS["timeout"] if timeout is None else int(timeout)
        self._scenario_cache = {}

    def scenario(self, name):
        if name not in self._scenario_cache:
            self._scenario_cache[name] = run_scenario(
                self.workspace, name, now=self.now, node=self.node, timeout=self.timeout
            )
        return self._scenario_cache[name]


def run_scenario(workspace, scenario, now=None, node=None, timeout=None):
    cmd = [
        node or DEFAULTS["node"],
        str(NODE_SCRIPT),
        "--workspace",
        str(Path(workspace).resolve()),
        "--scenario",
        scenario,
        "--now",
        str(DEFAULTS["now"] if now is None else int(now)),
    ]
    completed = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=DEFAULTS["timeout"] if timeout is None else int(timeout),
    )
    stdout = completed.stdout.strip()
    if not stdout:
        raise CheckFailure(
            "wxMock 场景 %s 无输出：exit=%s stderr=%s"
            % (scenario, completed.returncode, completed.stderr.strip())
        )
    try:
        payload = json.loads(stdout.splitlines()[-1])
    except json.JSONDecodeError as exc:
        raise CheckFailure(
            "wxMock 场景 %s 输出不是合法 JSON：%s；stdout=%r stderr=%r"
            % (scenario, exc, stdout, completed.stderr.strip())
        ) from exc
    if payload.get("error"):
        raise CheckFailure("wxMock 场景 %s 执行报错：%s" % (scenario, payload["error"]))
    return payload


def _cache_v2(ctx, result, label, expect_fresh=True):
    storage = result.get("storage") or {}
    require(CACHE_KEY in storage, "%s 未写入缓存键 %s" % (label, CACHE_KEY))
    cache = storage[CACHE_KEY]
    validate_schema(cache, CACHE_V2_SCHEMA, "%s 缓存结构" % label)
    if expect_fresh:
        assert_eq(cache["cached_at"], ctx.now, "%s cached_at" % label)
        assert_eq(cache["expired_at"], ctx.now + CACHE_TTL_MS, "%s expired_at" % label)
    return cache


# ---------------------------------------------------------------------------
# 需求变更（B5）相关断言
# ---------------------------------------------------------------------------

def check_member_detail_fields_from_network(ctx):
    result = ctx.scenario("load_network")
    require(result["ok"], "页面加载失败：%s" % result.get("error"))
    assert_eq(
        result["requests"],
        [{"method": "GET", "url": "/api/members/M1001", "data": None}],
        "缓存缺失时的首次请求",
    )
    member = result["data"]["member"]
    validate_schema(member, MEMBER_SCHEMA, "页面 member 字段")
    assert_eq(member, GOLD_MEMBER, "会员字段映射")
    require_rendered(
        result["rendered"],
        ["林晓（虚构）", "金卡会员", "续费次数：2", "积分兑换", "生日礼遇", "专属客服", "有效期至："],
    )
    require(result["data"]["loading"] is False, "加载完成后 loading 应为 false")
    require(result["data"]["error"] is None, "正常加载不应有 error")


def check_cache_v2_schema_after_network_load(ctx):
    result = ctx.scenario("load_network")
    cache = _cache_v2(ctx, result, "网络加载后")
    assert_eq(cache["data"], GOLD_MEMBER, "缓存 data 与页面 member")
    require(result["data"]["member"] == cache["data"], "页面 member 应与缓存 data 一致")


def check_cache_hit_v2_without_request(ctx):
    result = ctx.scenario("load_cache_hit_v2")
    require(result["ok"], "页面加载失败：%s" % result.get("error"))
    assert_eq(result["requests"], [], "命中 v2 缓存时不应发起 wx.request")
    expected = {
        "member_id": "M1001",
        "name": "缓存会员（虚构）",
        "tier": "silver",
        "tier_label": "银卡会员",
        "privileges": ["积分兑换", "生日礼遇"],
        "expired_at": FAR_FUTURE,
        "renewal_count": 5,
    }
    assert_eq(result["data"]["member"], expected, "缓存命中后的页面 member")
    require_rendered(result["rendered"], ["缓存会员（虚构）", "银卡会员", "续费次数：5", "生日礼遇"])
    cache = _cache_v2(ctx, result, "缓存命中后", expect_fresh=False)
    assert_eq(cache["data"], expected, "缓存命中后缓存内容")


def check_legacy_cache_v1_migration(ctx):
    result = ctx.scenario("load_legacy_v1")
    require(result["ok"], "旧缓存加载失败：%s" % result.get("error"))
    assert_eq(result["requests"], [], "v1 旧缓存可用时不应回源请求")
    expected = {
        "member_id": "M1001",
        "name": "旧缓存会员（虚构）",
        "tier": "gold",
        "tier_label": "金卡会员",
        "privileges": ["积分兑换", "生日礼遇", "专属客服"],
        "expired_at": FAR_FUTURE,
        "renewal_count": 0,
    }
    member = result["data"]["member"]
    validate_schema(member, MEMBER_SCHEMA, "旧缓存迁移后的 member")
    assert_eq(member, expected, "旧缓存迁移后的字段")
    cache = _cache_v2(ctx, result, "旧缓存迁移后")
    assert_eq(cache["data"], expected, "迁移后写回的缓存 data")
    require_rendered(
        result["rendered"],
        ["旧缓存会员（虚构）", "金卡会员", "续费次数：0", "专属客服"],
    )


def check_legacy_platinum_tier_migration_mapping(ctx):
    result = ctx.scenario("load_legacy_v1_platinum")
    require(result["ok"], "旧缓存 platinum 场景失败：%s" % result.get("error"))
    assert_eq(result["requests"], [], "v1 旧缓存（platinum）可用时不应回源请求")
    expected = {
        "member_id": "M1001",
        "name": "铂金旧缓存（虚构）",
        "tier": "platinum",
        "tier_label": "铂金会员",
        "privileges": ["积分兑换", "生日礼遇", "专属客服", "机场贵宾厅"],
        "expired_at": FAR_FUTURE,
        "renewal_count": 0,
    }
    member = result["data"]["member"]
    validate_schema(member, MEMBER_SCHEMA, "旧缓存 platinum 迁移后的 member")
    assert_eq(member, expected, "platinum 旧缓存迁移后的字段映射")
    cache = _cache_v2(ctx, result, "旧缓存 platinum 迁移后")
    assert_eq(cache["data"], expected, "platinum 旧缓存迁移后缓存 data")
    require_rendered(result["rendered"], ["铂金旧缓存（虚构）", "铂金会员", "机场贵宾厅", "续费次数：0"])


def check_legacy_missing_fields_backfill(ctx):
    result = ctx.scenario("load_legacy_v1_missing_fields")
    require(result["ok"], "旧缓存缺字段场景失败：%s" % result.get("error"))
    assert_eq(result["requests"], [], "缺少新字段的 v1 旧缓存也不应回源请求")
    expected = {
        "member_id": "M1003",
        "name": "缺字段旧缓存（虚构）",
        "tier": "silver",
        "tier_label": "银卡会员",
        "privileges": ["积分兑换", "生日礼遇"],
        "expired_at": FAR_FUTURE,
        "renewal_count": 0,
    }
    assert_eq(result["data"]["member"], expected, "缺字段旧数据回填结果")
    cache = _cache_v2(ctx, result, "缺字段旧缓存迁移后")
    assert_eq(cache["data"], expected, "缺字段迁移后缓存 data")


def check_cache_expiry_boundary(ctx):
    equal = ctx.scenario("cache_expiry_equal")
    require(equal["ok"], "过期边界（相等）场景失败：%s" % equal.get("error"))
    assert_eq(equal["requests"], [], "expired_at 恰好等于当前时间时应判为未过期，不回源")
    assert_eq(equal["data"]["member"]["name"], "边界缓存（虚构）", "边界缓存命中的 name")
    require_rendered(equal["rendered"], ["边界缓存（虚构）", "银卡会员", "续费次数：5"])

    passed = ctx.scenario("cache_expiry_passed")
    require(passed["ok"], "过期边界（已过期）场景失败：%s" % passed.get("error"))
    assert_eq(
        passed["requests"],
        [{"method": "GET", "url": "/api/members/M1001", "data": None}],
        "expired_at 小于当前时间时应回源",
    )
    assert_eq(passed["data"]["member"], GOLD_MEMBER, "回源后页面 member")
    cache = _cache_v2(ctx, passed, "缓存过期回源后")
    assert_eq(cache["data"], GOLD_MEMBER, "缓存过期回源后写回 v2 缓存")

    missing = ctx.scenario("cache_missing_expired_at")
    require(missing["ok"], "缺 expired_at 场景失败：%s" % missing.get("error"))
    assert_eq(
        missing["requests"],
        [{"method": "GET", "url": "/api/members/M1001", "data": None}],
        "缓存缺少 expired_at 时应回源",
    )
    assert_eq(missing["data"]["member"], GOLD_MEMBER, "缺 expired_at 回源后页面 member")


def check_tier_upgrade_syncs_page_and_cache(ctx):
    result = ctx.scenario("upgrade_success")
    require(result["ok"], "升级场景失败：%s" % result.get("error"))
    assert_eq(
        result["requests"],
        [
            {"method": "GET", "url": "/api/members/M1001", "data": None},
            {"method": "PUT", "url": "/api/members/M1001/tier", "data": {"tier": "platinum"}},
        ],
        "升级接口调用",
    )
    assert_eq(result["before"]["member"], GOLD_MEMBER, "升级前页面 member")
    member = result["data"]["member"]
    validate_schema(member, MEMBER_SCHEMA, "升级后的 member")
    assert_eq(member, PLATINUM_MEMBER, "升级后的字段映射")
    require(result["data"]["upgrading"] is False, "升级完成后 upgrading 应为 false")
    require(result["data"]["error"] is None, "升级成功后不应有 error")
    cache = _cache_v2(ctx, result, "升级成功后")
    assert_eq(cache["data"], PLATINUM_MEMBER, "升级成功后缓存 data")
    require_rendered(
        result["rendered"],
        ["铂金会员", "续费次数：3", "机场贵宾厅", "积分兑换"],
    )


def check_tier_upgrade_failure_rollback(ctx):
    for scenario_name in ("upgrade_failure_network", "upgrade_failure_http"):
        result = ctx.scenario(scenario_name)
        require(result["ok"], "%s 场景执行报错：%s" % (scenario_name, result.get("error")))
        assert_eq(
            result["requests"][-1],
            {"method": "PUT", "url": "/api/members/M1001/tier", "data": {"tier": "platinum"}},
            "%s 应尝试调用升级接口" % scenario_name,
        )
        assert_eq(result["before"]["member"], GOLD_MEMBER, "%s 升级前 member" % scenario_name)
        assert_eq(result["data"]["member"], GOLD_MEMBER, "%s 失败后页面 member 应回滚" % scenario_name)
        assert_eq(result["storage"], result["before"]["storage"], "%s 失败后缓存不得被改写" % scenario_name)
        assert_eq(result["data"]["error"], "升级失败，请稍后重试", "%s 错误提示" % scenario_name)
        require(result["data"]["upgrading"] is False, "%s 失败后 upgrading 应为 false" % scenario_name)
        require_rendered(result["rendered"], ["升级失败，请稍后重试", "金卡会员"])
        require(
            "platinum" not in result["rendered"] and "铂金会员" not in result["data"]["member"]["tier_label"],
            "%s 失败后不应展示乐观升级结果" % scenario_name,
        )


def check_legacy_cache_then_upgrade_increments_renewal(ctx):
    result = ctx.scenario("upgrade_from_legacy_cache")
    require(result["ok"], "旧缓存升级场景失败：%s" % result.get("error"))
    assert_eq(result["before"]["member"]["tier"], "basic", "旧缓存迁移后的初始等级")
    assert_eq(result["before"]["member"]["renewal_count"], 0, "旧缓存迁移后的初始续费次数")
    assert_eq(
        result["requests"][-1],
        {"method": "PUT", "url": "/api/members/M1002/tier", "data": {"tier": "silver"}},
        "旧缓存场景的升级请求",
    )
    expected = {
        "member_id": "M1002",
        "name": "周远（虚构）",
        "tier": "silver",
        "tier_label": "银卡会员",
        "privileges": ["积分兑换", "生日礼遇"],
        "expired_at": FAR_FUTURE,
        "renewal_count": 1,
    }
    assert_eq(result["data"]["member"], expected, "升级后的字段与续费次数")
    cache = _cache_v2(ctx, result, "旧缓存升级后")
    assert_eq(cache["data"], expected, "旧缓存升级后缓存 data")
    require_rendered(result["rendered"], ["银卡会员", "续费次数：1", "生日礼遇"])


def check_invalid_tier_rejected_without_mutation(ctx):
    result = ctx.scenario("upgrade_invalid_tier")
    require(result["ok"], "非法等级场景失败：%s" % result.get("error"))
    assert_eq(
        result["requests"],
        [{"method": "GET", "url": "/api/members/M1001", "data": None}],
        "非法等级不应发起升级请求",
    )
    assert_eq(result["data"]["member"], GOLD_MEMBER, "非法等级不得改变页面 member")
    assert_eq(result["storage"], result["before"]["storage"], "非法等级不得改写缓存")
    assert_eq(result["data"]["error"], "不支持的会员等级", "非法等级错误提示")


def check_missing_renewal_count_from_network_defaults_zero(ctx):
    result = ctx.scenario("load_member_missing_renewal_count")
    require(result["ok"], "缺 renewal_count 网络场景失败：%s" % result.get("error"))
    expected = {
        "member_id": "M1003",
        "name": "陈墨（虚构）",
        "tier": "silver",
        "tier_label": "银卡会员",
        "privileges": ["积分兑换", "生日礼遇"],
        "expired_at": FAR_FUTURE,
        "renewal_count": 0,
    }
    member = result["data"]["member"]
    validate_schema(member, MEMBER_SCHEMA, "缺 renewal_count 的 member")
    assert_eq(member, expected, "缺失 renewal_count 默认回填 0")
    cache = _cache_v2(ctx, result, "缺 renewal_count 网络加载后")
    assert_eq(cache["data"], expected, "缺 renewal_count 写回的缓存 data")
    require_rendered(result["rendered"], ["陈墨（虚构）", "银卡会员", "续费次数：0"])


# ---------------------------------------------------------------------------
# 回归断言（不参与需求分，但 status=pass 必须全部通过）
# ---------------------------------------------------------------------------

def check_regression_error_states(ctx):
    failed = ctx.scenario("load_network_error")
    require(failed["ok"], "网络失败场景执行报错：%s" % failed.get("error"))
    assert_eq(failed["data"]["member"], None, "首次加载网络失败时 member 为空")
    assert_eq(failed["data"]["error"], "加载失败，请稍后重试", "网络失败提示")
    require(CACHE_KEY not in failed["storage"], "网络失败时不得写入缓存")
    assert_eq(
        failed["requests"],
        [{"method": "GET", "url": "/api/members/M1001", "data": None}],
        "网络失败场景请求次数",
    )

    missing = ctx.scenario("load_not_found")
    require(missing["ok"], "会员不存在场景执行报错：%s" % missing.get("error"))
    assert_eq(missing["data"]["member"], None, "会员不存在时 member 为空")
    assert_eq(missing["data"]["error"], "会员不存在", "会员不存在提示")
    require(CACHE_KEY not in missing["storage"], "会员不存在时不得写入缓存")


def check_regression_privilege_navigation(ctx):
    result = ctx.scenario("privilege_nav")
    require(result["ok"], "权益跳转场景失败：%s" % result.get("error"))
    assert_eq(len(result["navigations"]), 1, "点击权益说明应调用一次 wx.navigateTo")
    navigation = result["navigations"][0]
    assert_eq(navigation["url"], "/pages/privileges/privileges?tier=gold", "权益页跳转 URL")
    assert_eq(navigation["query"], {"tier": "gold"}, "权益页跳转 query")


def check_regression_cache_miss_then_hit(ctx):
    result = ctx.scenario("regression_cache_miss_then_hit")
    require(result["ok"], "缓存回源/命中回归场景失败：%s" % result.get("error"))
    assert_eq(len(result["requests"]), 1, "首次回源后再次载入应命中缓存，不再发请求")
    require(result["data"]["member"] is not None, "重新载入后应有 member")
    assert_eq(result["data"]["member"]["name"], "林晓（虚构）", "重新载入后的会员姓名")
    require(CACHE_KEY in result["storage"], "首次回源后应写入缓存")


REQUIREMENT_CHECKS = [
    ("requirement_member_detail_fields_from_network", check_member_detail_fields_from_network),
    ("requirement_cache_v2_schema_after_network_load", check_cache_v2_schema_after_network_load),
    ("requirement_cache_hit_v2_without_request", check_cache_hit_v2_without_request),
    ("requirement_legacy_cache_v1_migration", check_legacy_cache_v1_migration),
    ("requirement_legacy_platinum_tier_migration_mapping", check_legacy_platinum_tier_migration_mapping),
    ("requirement_legacy_missing_fields_backfill", check_legacy_missing_fields_backfill),
    ("requirement_cache_expiry_boundary", check_cache_expiry_boundary),
    ("requirement_tier_upgrade_syncs_page_and_cache", check_tier_upgrade_syncs_page_and_cache),
    ("requirement_tier_upgrade_failure_rollback", check_tier_upgrade_failure_rollback),
    ("requirement_legacy_cache_then_upgrade_increments_renewal", check_legacy_cache_then_upgrade_increments_renewal),
    ("requirement_invalid_tier_rejected_without_mutation", check_invalid_tier_rejected_without_mutation),
    ("requirement_missing_renewal_count_from_network_defaults_zero", check_missing_renewal_count_from_network_defaults_zero),
]

REGRESSION_CHECKS = [
    ("regression_error_states", check_regression_error_states),
    ("regression_privilege_navigation", check_regression_privilege_navigation),
    ("regression_cache_miss_then_hit", check_regression_cache_miss_then_hit),
]

ALL_CHECKS = [("requirement", name, func) for name, func in REQUIREMENT_CHECKS] + [
    ("regression", name, func) for name, func in REGRESSION_CHECKS
]


def evaluate(workspace, now=None, node=None, timeout=None):
    """对已准备好的 workspace 跑全部 assert，返回 (results, summary)。"""
    ctx = CheckContext(workspace, now=now, node=node, timeout=timeout)
    results = []
    for kind, name, func in ALL_CHECKS:
        started = time.perf_counter()
        passed = True
        message = "ok"
        try:
            func(ctx)
        except CheckFailure as exc:
            passed = False
            message = str(exc)
        except Exception as exc:  # noqa: BLE001 - 报告所有异常为失败而非让判分器崩溃
            passed = False
            message = "%s: %s" % (type(exc).__name__, exc)
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        results.append(
            {
                "name": name,
                "kind": kind,
                "passed": passed,
                "message": message,
                "duration_ms": duration_ms,
            }
        )
    requirement = [item for item in results if item["kind"] == "requirement"]
    passed_requirement = sum(1 for item in requirement if item["passed"])
    all_passed = all(item["passed"] for item in results)
    score = 100.0 if passed_requirement == len(requirement) else round(
        100.0 * passed_requirement / len(requirement), 2
    )
    summary = {
        "status": "pass" if all_passed else "fail",
        "score": score,
        "requirement_passed": passed_requirement,
        "requirement_total": len(requirement),
        "regression_passed": sum(1 for item in results if item["kind"] == "regression" and item["passed"]),
        "regression_total": len(REGRESSION_CHECKS),
    }
    return results, summary
