#!/usr/bin/env bash
# mutmut 2.5.1 只把 pytest 退出码 == 1 当作测试失败；pytest 收集期异常会返回 3/4，
# 会被误判为「测试仍通过 ⇒ 变异存活」。这里把任何非 0 都归一为 1。
set -u
python3 -B -m pytest -x -q --noconftest tests/test_pipeline.py
rc=$?
if [ "$rc" -ne 0 ]; then
    exit 1
fi
exit 0
