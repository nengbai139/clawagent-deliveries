#!/bin/sh
# 判分入口：sh grading/run.sh（参考解输出 PASS/退出码 0；空提交输出 FAIL/退出码 1）
set -eu
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "${PYTHON:-python3}" "$DIR/run_grading.py" "$@"
