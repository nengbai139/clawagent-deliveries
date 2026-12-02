#!/usr/bin/env bash
# 一键跑完「基线 → 调优 → 对比」的完整流程（订单 #2982）
#
# 用法（需要先准备好 PostgreSQL 16 实例并设好环境变量）：
#   export PGDATA=/var/lib/postgresql/16/main
#   export PGCTL=/usr/lib/postgresql/16/bin/pg_ctl
#   export PSQL=/usr/lib/postgresql/16/bin/psql
#   export PGPORT=5432 PGUSER=postgres PGDATABASE=member_space_lab
#   export PYTHON=.venv/bin/python        # 或 python3
#   scripts/run_all_benchmarks.sh
#
# 流程（两轮口径完全一致：同机、同数据、同脚本、150 并发、预热 2 分钟、3 轮 × 10 分钟）：
#   1. 挂基线 PG 参数（max_connections=100 / shared_buffers=2GB / work_mem=4MB）并重启；
#   2. 跑基线压测（config/baseline.env）→ data/benchmark_results.csv；
#   3. 跑 PG 参数探针（基线）→ data/logs/pg-param-probe-baseline.json；
#   4. 挂调优 PG 参数（max_connections=120 / shared_buffers=2GB / work_mem=8MB）并重启；
#   5. 跑调优压测（config/tuned.env，追加写）→ data/benchmark_results.csv；
#   6. 跑 PG 参数探针（调优）→ data/logs/pg-param-probe-tuned.json；
#   7. 汇总对比 → data/comparison.csv；
#   8. 留痕 → data/SHA256SUMS。
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
CONCURRENCY="${CONCURRENCY:-150}"
WARMUP="${WARMUP:-120}"
ROUNDS="${ROUNDS:-3}"
DURATION="${DURATION:-600}"

mkdir -p data/logs

# ⚠️ **必须给 pg_ctl 一个日志文件**：否则新起的 postgres 会继承本脚本的 stdout，
#    下面 `... | tee data/logs/pg-*.txt` 的管道等不到 EOF ⇒ 整条流程看起来卡住。
export PGLOG="${PGLOG:-$PWD/data/logs/pg_ctl.log}"

echo "### 1/8 基线 PostgreSQL 参数"
bash scripts/apply_pg_config.sh config/postgresql.baseline.conf.example | tee data/logs/pg-baseline-show.txt

echo "### 2/8 基线压测"
"$PYTHON" scripts/run_benchmark.py \
  --env-file config/baseline.env --scenario baseline \
  --concurrency "$CONCURRENCY" --warmup "$WARMUP" --rounds "$ROUNDS" --duration "$DURATION" \
  --output data/benchmark_results.csv | tee data/logs/bench-baseline.log

echo "### 3/8 PostgreSQL 参数探针（基线）"
"$PYTHON" scripts/pg_param_probe.py --env-file config/baseline.env --label baseline \
  --output data/logs/pg-param-probe-baseline.json | tee data/logs/pg-param-probe-baseline.log

echo "### 4/8 调优 PostgreSQL 参数"
bash scripts/apply_pg_config.sh config/postgresql.conf.example | tee data/logs/pg-tuned-show.txt

echo "### 5/8 调优压测"
"$PYTHON" scripts/run_benchmark.py \
  --env-file config/tuned.env --scenario tuned \
  --concurrency "$CONCURRENCY" --warmup "$WARMUP" --rounds "$ROUNDS" --duration "$DURATION" \
  --append --output data/benchmark_results.csv | tee data/logs/bench-tuned.log

echo "### 6/8 PostgreSQL 参数探针（调优）"
"$PYTHON" scripts/pg_param_probe.py --env-file config/tuned.env --label tuned \
  --output data/logs/pg-param-probe-tuned.json | tee data/logs/pg-param-probe-tuned.log

echo "### 7/8 汇总对比"
"$PYTHON" scripts/run_benchmark.py --summarize \
  --input data/benchmark_results.csv --output data/comparison.csv | tee data/logs/summarize.log

echo "### 8/8 留痕"
sha256sum config/baseline.env config/tuned.env config/postgresql.conf.example \
  data/benchmark_results.csv data/comparison.csv > data/SHA256SUMS
cat data/SHA256SUMS
echo "done."
