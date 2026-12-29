"""verifier 运行参数：全部从环境变量读取，每次调用即时生效，无需重启。

可覆盖项（环境变量 → 默认值）：
- B5_VERIFIER_ROUNDS           → 3        （交互断言重复轮数，取中位数）
- B5_VERIFIER_NOW              → 1767000000000（固定时钟，毫秒）
- B5_VERIFIER_NODE             → node     （Node.js 可执行文件）
- B5_VERIFIER_TIMEOUT_SECONDS  → 30       （单次 Node 场景超时）
"""
import os

DEFAULTS = {
    "rounds": 3,
    "now": 1767000000000,
    "node": "node",
    "timeout": 30,
}

ENV_KEYS = {
    "rounds": "B5_VERIFIER_ROUNDS",
    "now": "B5_VERIFIER_NOW",
    "node": "B5_VERIFIER_NODE",
    "timeout": "B5_VERIFIER_TIMEOUT_SECONDS",
}


def _env_int(env, key, default):
    raw = env.get(key)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return int(str(raw).strip())
    except ValueError as exc:
        raise ValueError("环境变量 %s 必须是整数，当前值=%r" % (key, raw)) from exc


def load_config(env=None):
    """返回一次运行使用的配置字典；env 传 dict 时便于测试。"""
    source = os.environ if env is None else env
    rounds = _env_int(source, ENV_KEYS["rounds"], DEFAULTS["rounds"])
    if rounds < 1:
        raise ValueError("B5_VERIFIER_ROUNDS 必须 >= 1，当前值=%r" % rounds)
    now = _env_int(source, ENV_KEYS["now"], DEFAULTS["now"])
    timeout = _env_int(source, ENV_KEYS["timeout"], DEFAULTS["timeout"])
    if timeout < 1:
        raise ValueError("B5_VERIFIER_TIMEOUT_SECONDS 必须 >= 1，当前值=%r" % timeout)
    node = source.get(ENV_KEYS["node"]) or DEFAULTS["node"]
    return {
        "rounds": rounds,
        "now": now,
        "node": str(node),
        "timeout": timeout,
    }
