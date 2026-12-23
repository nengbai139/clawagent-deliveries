#!/usr/bin/env bash
# grader 容器入口：参考解（默认）或空提交 -> 判分测试 -> 写退出码 -> 保持容器存活以便 docker compose exec。
set -uo pipefail

if [ "${EMR_SOLUTION:-reference}" = "reference" ]; then
  python scripts/reference_solution.py || echo "REFERENCE_SOLUTION_FAILED"
fi

python -m pytest tests/test_grader.py -v --tb=short
rc=$?
echo "GRADER_EXIT_CODE=${rc}"
exec sleep infinity
