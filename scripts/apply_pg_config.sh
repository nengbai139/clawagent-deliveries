#!/usr/bin/env bash
# 把一份 PostgreSQL 参数文件挂进数据目录并重启（订单 #2982）
#
# 用法：
#   PGDATA=/var/lib/postgresql/16/main \
#   PGCTL=/usr/lib/postgresql/16/bin/pg_ctl \
#   scripts/apply_pg_config.sh config/postgresql.baseline.conf.example
#
# ⚠️ **参数以配置文件为准**（不 ALTER SYSTEM、不手改 postgresql.conf 正文）：
#    本脚本把参数文件拷到 "$PGDATA/conf.d/2982.conf"，并在 postgresql.conf
#    末尾加一行 include（幂等）⇒ **可回滚**：换回另一份文件再跑一次即可。
#
# ⚠️ **max_connections / shared_buffers 只在重启后生效** ⇒ 本脚本一定重启；
#    重启后请用 `psql ... -Atc "show max_connections; show shared_buffers; show work_mem"`
#    核验（README 里有同样的命令）。
#
# ⚠️ **建议设置 PGLOG**（例：`PGLOG=$PWD/data/logs/pg_ctl.log`）：不加的话，
#    新起的 postgres 进程会**继承本脚本的 stdout** ⇒ 本脚本的输出被管道接走时
#    （`| tee ...`），管道迟迟等不到 EOF ⇒ 看起来像「卡住不动」。
#    给了 PGLOG 之后，postgres 的标准输出写进日志文件，不再占着管道。
set -euo pipefail

CONF_FILE="${1:?用法：apply_pg_config.sh <参数文件>}"
: "${PGDATA:?必须设置 PGDATA（PostgreSQL 数据目录）}"
PGCTL="${PGCTL:-pg_ctl}"
PSQL="${PSQL:-psql}"
PGHOST="${PGHOST:-127.0.0.1}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-postgres}"
PGDATABASE="${PGDATABASE:-postgres}"

if [ ! -f "$CONF_FILE" ]; then
  echo "参数文件不存在：$CONF_FILE" >&2
  exit 1
fi

mkdir -p "$PGDATA/conf.d"
cp "$CONF_FILE" "$PGDATA/conf.d/2982.conf"
INCLUDE_LINE="include_if_exists = 'conf.d/2982.conf'"
if ! grep -qF "$INCLUDE_LINE" "$PGDATA/postgresql.conf"; then
  printf '\n# 订单 #2982：连接池与参数调优（由 scripts/apply_pg_config.sh 挂载）\n%s\n' "$INCLUDE_LINE" \
    >> "$PGDATA/postgresql.conf"
fi

echo "restarting PostgreSQL with $CONF_FILE ..."
if [ -n "${PGLOG:-}" ]; then
  "$PGCTL" -D "$PGDATA" -l "$PGLOG" -w -t 60 restart
else
  "$PGCTL" -D "$PGDATA" -w -t 60 restart
fi
sleep 2

echo "effective values:"
"$PSQL" -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -Atc \
  "show max_connections; show shared_buffers; show work_mem;"
