"""导出 OpenAPI 文档（交付物之一）。

用法：
    python3 scripts/export_openapi.py

产物：`docs/api/openapi.json`（仓库相对路径）。
⚠️ 用内存 SQLite 起一个应用实例，只为拿到路由与模型生成的 schema ⇒ 不碰任何真实库。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

OUT_REL = Path("docs/api/openapi.json")


def main() -> int:
    settings = Settings.from_env().with_overrides(
        app_env="local", database_url="sqlite+pysqlite:///:memory:"
    )
    app = create_app(settings=settings)
    schema = app.openapi()

    out = ROOT / OUT_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    paths = sorted(schema.get("paths", {}))
    print(f"OpenAPI {schema.get('openapi')} 已导出：{OUT_REL}")
    print(f"共 {len(paths)} 条路径：")
    for path in paths:
        print(f"  {path}  ({', '.join(sorted(schema['paths'][path]))})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
