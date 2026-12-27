# 分布式存储 · Security Patching（Harbor 风格题目）

- 题目 ID：`DIST-STORAGE-SECPATCH-001`
- 领域：分布式存储 / Security Patching；难度：专家
- 素材：全部为虚构合成数据；来源与授权见 `env/LICENSE.assets.md`

## 快速开始

### 1) Docker Compose（PostgreSQL 14 路径）

```bash
cd dist-store-sec-patch
docker compose up -d
curl -s http://127.0.0.1:8080/healthz
pytest env/app/tests -v --tb=short
```

- API 地址：`http://127.0.0.1:8080`（与题面、`env/docker-compose.yml` 一致）
- PostgreSQL：`postgresql+psycopg://patchuser:synthetic-local-password@db:5432/patchdb`
- 种子：`env/seed/seed.sql`（合成用户/节点/审计初始记录）

### 2) 无 Docker 降级（SQLite 内存库路径）

```bash
cd dist-store-sec-patch
python -m venv .venv && .venv/bin/pip install -r env/requirements.txt
.venv/bin/python env/mock/run_mock.py    # http://127.0.0.1:8080
.venv/bin/python -m pytest env/app/tests -v --tb=short
```

行为差异与说明见 `env/mock/README.md`。

## 交付物索引

| 部分 | 路径 | 内容 |
|---|---|---|
| 题目正文 | `task/task.md` | 任务、环境、契约、排除项、提交要求 |
| 环境 | `env/docker-compose.yml`、`env/Dockerfile`、`env/seed/seed.sql`、`env/app/`、`env/mock/` | PostgreSQL 14 + Python 3.11 FastAPI 参考环境与合成种子 |
| 参考解 | `solution/reference.md` | 修复思路、关键代码、边界用例矩阵 |
| Rubric | `rubric/rubric.md`、`rubric/check_rubric.py`、`rubric/evaluate.py` | 四维是/否判据、权重、Blocking Criteria、机器检查器 |
| 模型试做 | `model_trials/trial_report.md`、`model_trials/trial_result.json` | 主流强模型试做输出与判分 |
| 授权 | `env/LICENSE.assets.md` | 素材来源、许可证、合成数据声明 |

## 验收与自检

```bash
cd dist-store-sec-patch
pytest env/app/tests -v --tb=short
python rubric/check_rubric.py
python rubric/evaluate.py --submission .
```

实测结果与逐条验收映射见仓库根 `docs/orders/22624.md`。
