#!/usr/bin/env bash
# 停掉 dev_up.sh 启动的两个服务。
set -euo pipefail
DATA="$(cd "$(dirname "$0")/.." && pwd)/data"
for name in member_svc billing_svc; do
  pidfile="$DATA/${name}.pid"
  if [ -f "$pidfile" ]; then
    pid="$(cat "$pidfile")"
    kill "$pid" 2>/dev/null || true
    rm -f "$pidfile"
  fi
done
echo "stopped"
