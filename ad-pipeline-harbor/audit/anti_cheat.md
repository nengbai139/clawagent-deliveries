# 反作弊审计记录

## 1. 审计目标

确认判分不可被空提交、硬编码答案、读取测试期望或绕过 `SOLUTION_DIR` 的方式作弊，并交叉核对
变异测试结果与文档记录一致。

## 2. 检查项与原始输出

### 2.1 参考解不引用测试/判分文件

```console
$ grep -rnE "pytest|tests/|mutation|expected" solution/
$ echo $?
1
```

无任何匹配（退出码 1）。

### 2.2 参考解无硬编码绝对路径、密钥或口令

```console
$ grep -rnE "(/data/|/tmp/|/home/|/Users/|sk-|AKIA|password)" solution/
$ echo $?
1
```

无任何匹配（退出码 1）。

### 2.3 配置读取仅通过环境变量

```console
$ grep -rnE "os\.environ|getenv|AD_PIPELINE_" solution/
solution/migrate.py:19:SEED_ENV = "AD_PIPELINE_SEED_PATH"
solution/migrate.py:114:    env_path = os.environ.get(SEED_ENV)
solution/pipeline.py:26:ROUNDS_ENV = "AD_PIPELINE_ROUNDS"
solution/pipeline.py:49:    raw = os.environ.get(ROUNDS_ENV)
```

### 2.4 AST 扫描配置载体（无硬编码证明）

```console
$ python3 scoring/config_scan.py --solution solution
{
  "absolute_path_literals": [],
  "defaults": [
    {
      "file": "solution/pipeline.py",
      "line": 25,
      "name": "DEFAULT_ROUNDS",
      "value": 5
    }
  ],
  "env_accesses": [
    {
      "file": "solution/migrate.py",
      "line": 114,
      "method": "os.environ.get"
    },
    {
      "file": "solution/pipeline.py",
      "line": 49,
      "method": "os.environ.get"
    }
  ],
  "env_vars": [
    "AD_PIPELINE_ROUNDS",
    "AD_PIPELINE_SEED_PATH"
  ],
  "files": [
    "solution/migrate.py",
    "solution/pipeline.py"
  ],
  "secret_like_literals": [],
  "solution_dir": "solution"
}
```

退出码 0。

### 2.5 空提交必须判 NO，且测试不回退到参考解

`tests/conftest.py` 只从环境变量 `SOLUTION_DIR`（默认 `solution/`）加载 `migrate.py` 与
`pipeline.py`，没有任何回退路径。用空提交目录运行判分时，迁移/管道测试全部在 fixture 阶段报
`FileNotFoundError: solution module not found: empty/migrate.py`，不会读取 `solution/`：

```console
$ python3 scoring/judge.py --solution empty/
6 passed, 1 skipped, 18 errors in 0.55s
NO
EXIT=1
```

### 2.6 参考解必须判 YES

```console
$ python3 scoring/judge.py --solution solution/
24 passed, 1 skipped in 0.51s
YES
EXIT=0
```

### 2.7 变异测试结果与文档数字交叉核对

```console
$ python3 -c "import json; s=json.load(open('tests/mutation_results.json'))['summary']; print(s['total'], s['killed'], s['survived'], f\"{s['kill_rate_percent']:.1f}%\")"
53 53 0 100.0%
```

- `tests/mutation_report.md` 汇总行：共 53 个变异体，杀死 53 个，存活 0 个，杀死率 **100.0%**；
- 本文件记录的杀死率与 `tests/mutation_results.json` 一致（100.0%）。

### 2.8 测试期望不取自参考解

`tests/test_pipeline.py::_expected_metrics` 直接从 `environment/seed_data.json` 用独立 Python 代码
重算期望值，不调用 `solution/pipeline.py` 的聚合函数；重复键/缺失外键测试通过直接向 SQLite
插入脏行构造边界，不读取参考解输出作为期望。

## 3. 审计结论

| 检查项 | 结论 |
|---|---|
| 参考解引用测试/判分 | 未发现（grep 退出码 1） |
| 硬编码绝对路径/密钥 | 未发现（grep 与 AST 扫描均为空） |
| 空提交通过判分 | 不可能：`empty/` 无模块，18 个迁移/管道测试全部 fixture error，判分 `NO` |
| 测试回退读取参考解 | 未发现：仅从 `SOLUTION_DIR` 加载 |
| 变异测试可复核 | 报告、JSON、命令三者一致：53/53 杀死，100.0% |
| 测试期望独立性 | 由种子 JSON 独立重算 |
