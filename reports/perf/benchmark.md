# 性能基线（真实运行输出）

- 时间（UTC）：2026-12-23T01:43:49Z
- Python：3.12.3；平台：Linux-6.8.0-124-generic-aarch64-with-glibc2.39
- 数据集：{'patients': 150, 'encounters': 450, 'observations': 31500}
- 口径：11 轮，前 2 轮预热，末 9 轮取 P95 的中位数；P95 用 numpy.percentile(method='linear')；错误率=非 2xx/总请求

| 端点 | 末9轮 P95 中位数 (ms) | 末9轮 P95 范围 (ms) | 错误率 | 总请求 | 单请求 SQL 上界 |
|---|---:|---|---:|---:|---:|
| GET /api/v1/patients/{id}/summary | 2.1764 | 1.8523–2.3015 | 0.0 | 220 | 1 |
| POST /api/v1/patients/summaries | 3.7859 | 3.6406–4.2527 | 0.0 | 220 | 1 |
| GET /api/v1/patients/{id}/detail | 2.7851 | 2.1871–3.0079 | 0.0 | 220 | 2 |

复现命令：`.venv/bin/python scripts/benchmark.py`
