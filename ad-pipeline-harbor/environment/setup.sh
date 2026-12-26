#!/usr/bin/env bash
# 一键准备 Harbor 任务环境：生成确定性虚构种子数据 + 创建空 SQLite 库。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${AD_PIPELINE_DATA_DIR:-$ROOT/data}"
PYTHON="${PYTHON:-python3}"

if [[ "$DATA_DIR" == "$ROOT/"* ]]; then
  DISPLAY_DIR="${DATA_DIR#"$ROOT/"}"
else
  DISPLAY_DIR="$DATA_DIR"
fi

mkdir -p "$DATA_DIR"
"$PYTHON" "$ROOT/environment/generate_seed.py" --out "$DATA_DIR/seed_data.json"

if ! cmp -s "$DATA_DIR/seed_data.json" "$ROOT/environment/seed_data.json"; then
  echo "seed drift: generated seed differs from environment/seed_data.json" >&2
  exit 1
fi

rm -f "$DATA_DIR/ad_pipeline.db"

"$PYTHON" - "$DATA_DIR/ad_pipeline.db" "$DATA_DIR/seed_data.json" "$DISPLAY_DIR" <<'PY'
import json
import sqlite3
import sys

db_path, seed_path, display_dir = sys.argv[1], sys.argv[2], sys.argv[3]
conn = sqlite3.connect(db_path)
tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
conn.close()
if tables:
    raise SystemExit(f"expected empty database, found tables: {tables}")

with open(seed_path, encoding="utf-8") as fh:
    seed = json.load(fh)
if seed.get("meta", {}).get("fictional") is not True:
    raise SystemExit("seed data must be marked fictional=true")

print(
    "environment ready: "
    f"{display_dir}/ad_pipeline.db (empty sqlite), "
    f"{display_dir}/seed_data.json "
    f"(advertisers={len(seed['advertisers'])}, campaigns={len(seed['campaigns'])}, "
    f"impressions={len(seed['impressions'])})"
)
PY
