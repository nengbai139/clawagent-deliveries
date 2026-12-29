#!/usr/bin/env bash
# 任务 13705 环境初始化自检：校验依赖版本与初始（含 Bug）源码可导入。
set -euo pipefail

cd "$(dirname "$0")/.."

python3 - <<'PY'
import sys
import numpy
import pytest
import coverage
import yaml

print(
    "python={} numpy={} pytest={} coverage={} pyyaml={}".format(
        sys.version.split()[0],
        numpy.__version__,
        pytest.__version__,
        coverage.__version__,
        yaml.__version__,
    )
)
PY

PYTHONPATH=environment python3 - <<'PY'
import src

assert hasattr(src, "Tensor")
assert hasattr(src, "SGD")
print("TensorGraph starter import OK:", sorted(src.__all__))
PY
