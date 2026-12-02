#!/usr/bin/env bash
# 把一份 PostgreSQL 参数文件挂进**标准的 conf.d 目录**并重启（订单 #2982）
#
# 用法：
#   PGDATA=/var/lib/postgresql/16/main \
#   PGCTL=/usr/lib/postgresql/16/bin/pg_ctl \
#   scripts/apply_pg_config.sh config/postgresql.baseline.conf.example
#
# ⚠️ **用 PostgreSQL 官方的 include_dir 机制**（不自定义 include 行）：
#    Debian/Ubuntu 的 postgresql.conf 末尾本来就有 `include_dir = 'conf.d'`
#    （发行版打包时通常被注释掉）⇒ ⇒ 本脚本只做两件事：
#      ① 确保这行是**生效**的（被注释就打开，没有就追加一行）；
#      ② 把参数文件拷进 "$PGDATA/conf.d/2982.conf"。
#    ⇒ ⇒ 参数以**提交进仓库的那份文件**为准（不 ALTER SYSTEM、不手改正文）
#    ⇒ ⇒ **可回滚**：换回另一份文件再跑一次即可。
#
# ⚠️ **为什么不用自定义 include 行**（2026-12-03 评审侧 critic 指出）：
#    自定义的 `include_if_exists = 'conf.d/2982.conf'` 挂在 postgresql.conf
#    **末尾** ⇒ ⇒ 一旦发行版或管理员在它之后又写了同名参数 ⇒ **后写的赢**
#    ⇒ ⇒ 我们的调优值会被悄悄覆盖 ⇒ ⇒ 用官方 `include_dir`（发行版自己
#    就在用、语义标准、参数文件统一放在 conf.d/）⇒ ⇒ 行为可预期。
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

# ── ① 确保官方 include_dir 是生效的 ────────────────────────────────
CONF_DIR_LINE="include_dir = 'conf.d'"
if grep -qE "^[[:space:]]*include_dir[[:space:]]*=[[:space:]]*'conf\.d'" "$PGDATA/postgresql.conf"; then
  echo "postgresql.conf 里 include_dir 'conf.d' 已是生效的 ✓"
elif grep -qE "^[[:space:]]*#[[:space:]]*include_dir[[:space:]]*=[[:space:]]*'conf\.d'" "$PGDATA/postgresql.conf"; then
  # 发行版把官方那行注释掉了 ⇒ **打开它**（只动这一行，不碰别的参数）
  sed -i "s|^[[:space:]]*#[[:space:]]*\(include_dir[[:space:]]*=[[:space:]]*'conf\.d'\)|\1|" \
    "$PGDATA/postgresql.conf"
  echo "已打开 postgresql.conf 里被注释掉的 include_dir 'conf.d' ✓"
else
  printf '\n# 订单 #2982：启用官方 include_dir（参数文件见 conf.d/2982.conf）\n%s\n' "$CONF_DIR_LINE" \
    >> "$PGDATA/postgresql.conf"
  echo "postgresql.conf 里没有 include_dir ⇒ 已追加一行 ✓"
fi

# ── ② 把参数文件放进标准 drop-in 目录 ───────────────────────────────
mkdir -p "$PGDATA/conf.d"
cp "$CONF_FILE" "$PGDATA/conf.d/2982.conf"
echo "已安装参数文件：$PGDATA/conf.d/2982.conf（源：$CONF_FILE）"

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
