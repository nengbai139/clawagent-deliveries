# Verifier 判据（独立设计复核）

| 维度 | 判据 | 命令 | 通过条件 |
|---|---|---|---|
| 结构完整 | 任务说明/workspace/参考解/verifier/SOURCES/LICENSE 齐全 | `python3 -m pytest tests/order_20211/test_deliverable_20211.py -q` | `test_workspace_structure_complete` 通过 |
| 功能-分页契约 | `fetchProducts` 按 page/pageSize 分页，首屏只加载 20 条 | `flutter test test/functional_check.dart` | `functional` 8/8 通过 |
| 功能-列表渲染 | 首屏渲染商品标题/价格/图片路径，计数标签正确 | 同上 | `functional` 8/8 通过 |
| 功能-详情联动 | 点击卡片进入详情页并展示 SKU，返回保留列表页 | 同上 | `functional` 8/8 通过 |
| 功能-错误重试 | 首次失败展示错误态，点击重试恢复列表 | 同上 | `functional` 8/8 通过 |
| 功能-滚动可及性 | 滚动能加载到第 100 条商品 | 同上 | `functional` 8/8 通过 |
| 功能-并发与重试 | 并发请求快于串行至少 25%；重试后失败率 ≤ 0.5% | 同上 | `functional` 8/8 通过 |
| 回归-详情/价格 | 详情页字段、价格两位小数格式不退化 | `flutter test test/regression_check.dart` | `regression` 6/6 通过 |
| 回归-迁移/兼容 | `CatalogCache` 迁移往返、确定性种子、旧 JSON 容错 | 同上 | `regression` 6/6 通过 |
| 性能-首屏 | 5 轮中位数与 P95 ≤ 800ms | `flutter test test/perf_check.dart` | `perf` 4/4 通过 |
| 性能-滚动 | 5 轮中位数与 P95 ≤ 16.7ms（build 阶段） | 同上 | `perf` 4/4 通过 |
| 性能-节点数 | 5 轮中位数与 P95 ≤ 1500 | 同上 | `perf` 4/4 通过 |
| 性能-内存峰值 | 5 轮中位数与 P95 ≤ 128MiB | 同上 | `perf` 4/4 通过 |
| 初始基线失败 | workspace 仅功能/性能不达标，回归全部通过 | `dart run verifier/run.dart --only workspace_initial` | 场景 `RESULT: PASS` |
| 多正确实现通过 | 参考解与 `alt_correct` 均 18/18 | `dart run verifier/run.dart --only alt_correct` | 场景 `RESULT: PASS` |
| 不完整实现失败 | 缺分页/缺详情绑定/缺错误态均失败 | `dart run verifier/run.dart --only incomplete_no_pagination` 等 | 场景 `RESULT: PASS` |
| 规避实现失败 | 写死数据/假分页计数均失败 | `dart run verifier/run.dart --only cheat_hardcoded_data` 等 | 场景 `RESULT: PASS` |
| 篡改测试无效 | 空壳测试通过但 verifier 覆盖权威检查后失败 | `dart run verifier/run.dart --only tampered_tests` | 场景 `RESULT: PASS` |
| 无硬编码 | 参考解/替代实现页面不含 fixture 字面量 | `dart run verifier/run.dart --only static_no_hardcoded_fixture` | `hits=0` |
| 来源覆盖 | 交付目录每个文件都在 SOURCES.md 中登记 | `dart run verifier/run.dart --only static_sources_coverage` | `missing=0` |
| 一键全矩阵 | 全部场景与静态检查符合预期 | `dart run verifier/run.dart` | `ALL SCENARIOS MATCHED EXPECTATIONS` |