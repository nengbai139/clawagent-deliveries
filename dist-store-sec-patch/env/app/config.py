"""Runtime configuration for the distributed-storage patch control plane.

All tunables come from environment variables so that the same code runs in the
local/SQLite fallback and inside the Docker Compose (PostgreSQL) environment.
No secret, host, or limit is hard-coded in the request path.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_DATABASE_URL = "sqlite+pysqlite:///./local_patching.db"
DEFAULT_MAX_PATCH_BODY_BYTES = 4096
DEFAULT_MAX_NOTES_CHARS = 500
DEFAULT_MAX_NODES_PER_PATCH = 16
DEFAULT_MAX_BODY_FOR_AUDIT = 128 * 1024


def _env_int(name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum or value > maximum:
        raise ValueError(f"{name} must be within [{minimum}, {maximum}], got {value}")
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean, got {raw!r}")


@dataclass(frozen=True)
class Settings:
    database_url: str = DEFAULT_DATABASE_URL
    auto_create_schema: bool = True
    max_patch_body_bytes: int = DEFAULT_MAX_PATCH_BODY_BYTES
    max_notes_chars: int = DEFAULT_MAX_NOTES_CHARS
    max_nodes_per_patch: int = DEFAULT_MAX_NODES_PER_PATCH
    sql_echo: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        database_url = os.environ.get("APP_DATABASE_URL", "").strip() or DEFAULT_DATABASE_URL
        return cls(
            database_url=database_url,
            auto_create_schema=_env_bool("APP_AUTO_CREATE_SCHEMA", True),
            max_patch_body_bytes=_env_int(
                "APP_MAX_PATCH_BODY_BYTES",
                DEFAULT_MAX_PATCH_BODY_BYTES,
                minimum=256,
                maximum=DEFAULT_MAX_BODY_FOR_AUDIT,
            ),
            max_notes_chars=_env_int(
                "APP_MAX_NOTES_CHARS",
                DEFAULT_MAX_NOTES_CHARS,
                minimum=0,
                maximum=4096,
            ),
            max_nodes_per_patch=_env_int(
                "APP_MAX_NODES_PER_PATCH",
                DEFAULT_MAX_NODES_PER_PATCH,
                minimum=1,
                maximum=256,
            ),
            sql_echo=_env_bool("APP_SQL_ECHO", False),
        )
