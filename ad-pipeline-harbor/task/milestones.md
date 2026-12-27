# 里程碑拆解与检查点

起点：`2026-12-26T13:58:04Z`（会话首条 assistant 记录，空分支 `order-17372`）。
依赖关系与 `task/dependency-graph.md` 的 Mermaid 图一致；等待时长为相邻里程碑完成时间差；
token 记录取自会话 transcript JSONL 的 `message.usage` 实测值（按里程碑时间窗汇总，含 `input_tokens` / `cache_read_input_tokens` / `output_tokens`）。

| 里程碑 | 内容 | 依赖 | 检查点 | 时间戳 | 等待时长 | token 记录 |
|---|---|---|---|---|---|---|
| M1 | 环境与虚构种子 | — | `setup.sh` 输出空库 0 表；种子 3 广告主 / 6 计划 / 60 曝光；`generate_seed.py` 两次生成逐字节一致 | 2026-12-26T14:02:59Z | 295s | turns=29 input=63,395 cache_read=961,664 output=73,315 |
| M2 | 迁移与聚合参考解 | M1 | `migrate.py up` 建 6 表 3 索引 60 行并写 `schema_migrations=0001_ad_pipeline`；`down` 后 0 表；`pipeline.py` 5 轮聚合 P95=0.637ms（实测） | 2026-12-26T14:03:15Z | 16s | turns=4 input=776 cache_read=268,032 output=8,490 |
| M3 | 判分测试与 judge | M2 | 迁移测试 6 个 + 管道测试 12 个 = 18 passed；`judge.py --solution solution/` 输出 YES；`--solution empty/` 输出 NO | 2026-12-26T14:07:21Z | 246s | turns=42 input=27,598 cache_read=4,215,808 output=84,248 |
| M4 | 变异测试 | M3 | 53 个 AST 变异体；杀死 53；存活 0；杀死率 100.0%；首轮 62 变异体 74.19% 已修复 | 2026-12-26T14:08:14Z | 53s | turns=4 input=6,276 cache_read=482,304 output=1,924 |
| M5 | 里程碑·审计·授权文档 | M2, M4 | 交付文档齐全：brief/milestones/dependency-graph/model_trial/anti_cheat/SOURCES 共 6 份；文档验收测试全绿 | 2026-12-26T14:11:00Z | 166s | turns=34 input=24,948 cache_read=4,705,280 output=34,102 |
| M6 | 全量复跑与提交 | M3, M5 | `pytest tests/` 25 passed 0 failed；`judge` solution=YES / empty=NO；`git commit` 在 `order-17372` 成功 | 2026-12-26T14:13:00Z | 120s | turns=10 input=4,414 cache_read=1,535,488 output=14,858 |

## 检查点量化口径

- M1：`bash environment/setup.sh` 输出 `environment ready: data/ad_pipeline.db (empty sqlite), data/seed_data.json (advertisers=3, campaigns=6, impressions=60)`；SQLite `sqlite_master` 表数 = 0；种子 JSON SHA-256 两次一致。
- M2：`migrate.py up` 返回 `row_counts={"advertisers":3,"campaigns":6,"impressions":60}`、`indexes` 3 个；`down` 返回 `remaining_tables=[]`；`pipeline.py run` 返回 `rounds=5`、`campaign_count=6`。
- M3：`tests/test_migrations.py` 6 个测试 + `tests/test_pipeline.py` 12 个测试 = 18 passed；判分返回 `YES` / `NO` 与退出码 0 / 1 一致。
- M4：`tests/mutation_report.md` 汇总 `total=53 killed=53 survived=0 kill_rate=100.0%`，与 `tests/mutation_results.json` 一致。
- M5：`tests/test_harbor_package.py` 中文档类测试 4 项全绿；`licenses/SOURCES.md` 覆盖全部 11 类交付路径。
- M6：`pytest tests/ -q` 全绿；`git log -1 --oneline` 显示当前分支提交。
