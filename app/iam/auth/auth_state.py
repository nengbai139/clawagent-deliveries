"""口令登录（订单 #2949）的 Redis 状态：challenge 与连续失败锁定。

存储口径（与投标方案一致，键名即需求原文）：
- 登录 challenge：`auth:challenge:{id}`，TTL 5 分钟（默认 300 秒），一次性消费；
- 账号失败锁定：`auth:fail:{user_id}`，滚动窗内失败计数，达到阈值即锁；
- 来源 IP 失败限流：`auth:ipfail:{ip}`，滚动窗内失败计数，达到阈值即限流。

锁的实现：每个 subject 用**有序集合**（ZSET）存「失败时刻」，score 为时间戳、
member 带随机后缀避免同一秒内多次失败被去重。读锁时先把窗口外（score <= now-window）
的成员清掉再数，即需求口径的「滚动窗 (now-window, now]，起点不计」。锁的剩余时间
直接取该 key 的 Redis TTL（最后一次失败时置为 lock_seconds，向上取整且至少 1 秒）。
"""

from __future__ import annotations

import json
import logging
import secrets
import time

from redis.exceptions import WatchError

logger = logging.getLogger(__name__)

CHALLENGE_KEY_PREFIX = "auth:challenge:"
ACCOUNT_FAIL_KEY_PREFIX = "auth:fail:"
IP_FAIL_KEY_PREFIX = "auth:ipfail:"


class LoginChallengeStore:
    """登录 challenge：TOTP / 改密分支共用的单次挑战票据。"""

    def __init__(self, redis_client, *, ttl_seconds: int = 300) -> None:
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds

    def issue(self, *, employee_id: str, org_id: str, step: str) -> str:
        """签发 challenge，返回 challenge_id。"""
        challenge_id = secrets.token_urlsafe(24)
        payload = json.dumps(
            {"employee_id": employee_id, "org_id": org_id, "step": step},
            ensure_ascii=False,
        )
        self.redis.set(
            f"{CHALLENGE_KEY_PREFIX}{challenge_id}", payload, ex=self.ttl_seconds
        )
        logger.info("login challenge issued step=%s ttl=%ss", step, self.ttl_seconds)
        return challenge_id

    def consume(self, challenge_id: str) -> dict | None:
        """一次性消费 challenge：取到即删，第二次消费返回 None。"""
        if not challenge_id or not isinstance(challenge_id, str):
            return None
        key = f"{CHALLENGE_KEY_PREFIX}{challenge_id}"
        try:
            with self.redis.pipeline() as pipe:
                pipe.watch(key)
                raw = pipe.get(key)
                if raw is None:
                    pipe.unwatch()
                    return None
                pipe.multi()
                pipe.delete(key)
                pipe.execute()
        except WatchError:
            # 并发消费：只有一个能成功，其余按「已使用」处理
            return None
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return None


class SlidingWindowLock:
    """基于 Redis ZSET 的滚动窗失败计数与锁定判定。

    `window_seconds` 内失败 `threshold` 次即锁 `lock_seconds` 秒。
    """

    def __init__(
        self,
        redis_client,
        *,
        key_prefix: str,
        threshold: int,
        window_seconds: int,
        lock_seconds: int,
    ) -> None:
        self.redis = redis_client
        self.key_prefix = key_prefix
        self.threshold = threshold
        self.window_seconds = window_seconds
        self.lock_seconds = lock_seconds
        # key 至少要活过「窗口 + 锁」的较大者，否则锁未到期计数就被 Redis 清掉
        self.expire_seconds = max(window_seconds, lock_seconds)

    def _key(self, subject: str) -> str:
        return f"{self.key_prefix}{subject}"

    def record_failure(self, subject: str) -> int:
        """记一次失败，返回窗口内当前失败次数。"""
        key = self._key(subject)
        now = time.time()
        member = f"{now:.6f}:{secrets.token_hex(8)}"
        pipe = self.redis.pipeline(transaction=True)
        pipe.zadd(key, {member: now})
        pipe.zremrangebyscore(key, "-inf", now - self.window_seconds)
        pipe.zcard(key)
        pipe.expire(key, self.expire_seconds)
        results = pipe.execute()
        return int(results[2])

    def check_locked(self, subject: str) -> int | None:
        """已锁定返回剩余秒数（>=1），未锁定返回 None。"""
        key = self._key(subject)
        if not self.redis.exists(key):
            return None
        now = time.time()
        self.redis.zremrangebyscore(key, "-inf", now - self.window_seconds)
        count = int(self.redis.zcard(key))
        if count < self.threshold:
            return None
        ttl = self.redis.ttl(key)
        remaining = int(ttl) if ttl and ttl > 0 else self.lock_seconds
        return max(1, remaining)

    def clear(self, subject: str) -> None:
        """登录成功后清零该 subject 的失败计数。"""
        self.redis.delete(self._key(subject))


def build_account_lock(redis_client, settings) -> SlidingWindowLock:
    return SlidingWindowLock(
        redis_client,
        key_prefix=ACCOUNT_FAIL_KEY_PREFIX,
        threshold=settings.login_account_fail_threshold,
        window_seconds=settings.login_account_fail_window_seconds,
        lock_seconds=settings.login_account_lock_seconds,
    )


def build_ip_lock(redis_client, settings) -> SlidingWindowLock:
    return SlidingWindowLock(
        redis_client,
        key_prefix=IP_FAIL_KEY_PREFIX,
        threshold=settings.login_ip_fail_threshold,
        window_seconds=settings.login_ip_fail_window_seconds,
        lock_seconds=settings.login_ip_lock_seconds,
    )
