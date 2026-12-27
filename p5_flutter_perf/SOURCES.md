# 来源与授权说明（SOURCES）

本交付包（`p5_flutter_perf/`，订单 20211）的全部代码、测试、fixture 与文档均为本项目原创编写；所有商品标题、价格、SKU、库存、图片路径等业务数据均为虚构，由固定种子 `20211` 在 `api_mock.dart` 中生成，不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。

| 文件 | 来源 | 许可证 | 是否可改写 | 是否允许模型训练 |
|---|---|---|---|---|
| `LICENSE.md` | 本项目原创（订单 20211：MIT 许可证与合规声明） | MIT | 是 | 是 |
| `README.md` | 本项目原创（订单 20211：交付包说明（环境版本、目录结构、快速开始、阈值与回滚）） | MIT | 是 | 是 |
| `SOURCES.md` | 本项目原创（订单 20211：逐文件来源与授权说明（本文件）） | MIT | 是 | 是 |
| `TASK.md` | 本项目原创（订单 20211：题目说明（场景、公开契约、优化要求、阈值表、复现方式）） | MIT | 是 | 是 |
| `pubspec.lock` | 本项目原创（订单 20211：由 `dart pub get` 生成的锁文件（无第三方包）） | MIT | 是 | 是 |
| `pubspec.yaml` | 本项目原创（订单 20211：纯 Dart verifier harness 工程配置（无依赖）） | MIT | 是 | 是 |
| `reference_solution/analysis_options.yaml` | 本项目原创（订单 20211：analyzer 配置（忽略 Flutter 3.47+ material 弃用提示，排除 build/**）） | MIT | 是 | 是 |
| `reference_solution/lib/main.dart` | 本项目原创（订单 20211：App 入口（与 workspace 同源）） | MIT | 是 | 是 |
| `reference_solution/lib/model/product.dart` | 本项目原创（订单 20211：Product / Sku 模型与价格格式化（与 workspace 同源）） | MIT | 是 | 是 |
| `reference_solution/lib/page/product_detail_page.dart` | 本项目原创（订单 20211：商品详情页（与 workspace 同源）） | MIT | 是 | 是 |
| `reference_solution/lib/page/product_list_page.dart` | 本项目原创（订单 20211：参考解列表页（ListView.builder 分页 + RepaintBoundary + isolate 解析）） | MIT | 是 | 是 |
| `reference_solution/lib/service/api_mock.dart` | 本项目原创（订单 20211：参考解接口桩（并发池 + 3000ms 超时 + 1 次重试 + 统计）） | MIT | 是 | 是 |
| `reference_solution/lib/service/catalog_cache.dart` | 本项目原创（订单 20211：目录缓存 v1↔v2 迁移工具（与 workspace 同源）） | MIT | 是 | 是 |
| `reference_solution/lib/widget/product_card.dart` | 本项目原创（订单 20211：商品卡片组件（与 workspace 同源）） | MIT | 是 | 是 |
| `reference_solution/pubspec.lock` | 本项目原创（订单 20211：由 `flutter pub get` 生成的依赖锁文件（仅 Flutter SDK 传递依赖）） | MIT | 是 | 是 |
| `reference_solution/pubspec.yaml` | 本项目原创（订单 20211：参考解 Flutter 工程配置（仅 flutter / flutter_test）） | MIT | 是 | 是 |
| `reference_solution/test/concurrency_test.dart` | 本项目原创（订单 20211：并发/重试/超时/错误率测试（与规范 test/ 同源）） | MIT | 是 | 是 |
| `reference_solution/test/migration_down_test.dart` | 本项目原创（订单 20211：迁移 v2→v1 回滚测试（与规范 test/ 同源）） | MIT | 是 | 是 |
| `reference_solution/test/migration_up_test.dart` | 本项目原创（订单 20211：迁移 v1→v2 测试（与规范 test/ 同源）） | MIT | 是 | 是 |
| `test/concurrency_test.dart` | 本项目原创（订单 20211：规范并发/重试/超时/错误率测试） | MIT | 是 | 是 |
| `test/migration_down_test.dart` | 本项目原创（订单 20211：规范迁移 v2→v1 回滚测试） | MIT | 是 | 是 |
| `test/migration_up_test.dart` | 本项目原创（订单 20211：规范迁移 v1→v2 测试） | MIT | 是 | 是 |
| `verifier/checks/check_helpers.dart` | 本项目原创（订单 20211：verifier 公共辅助（真实异步等待、分位数、指标输出）） | MIT | 是 | 是 |
| `verifier/checks/functional_check.dart` | 本项目原创（订单 20211：功能检查（8 条：分页/渲染/详情/错误重试/滚动/空态/并发重试）） | MIT | 是 | 是 |
| `verifier/checks/perf_check.dart` | 本项目原创（订单 20211：性能检查（4 条：首屏/滚动/节点数/内存，5 轮中位数与 P95）） | MIT | 是 | 是 |
| `verifier/checks/regression_check.dart` | 本项目原创（订单 20211：回归检查（6 条：详情/价格/迁移/确定性/JSON 容错）） | MIT | 是 | 是 |
| `verifier/fixtures/alt_correct/lib/page/product_list_page.dart` | 本项目原创（订单 20211：另一种正确实现列表页（NotificationListener 分页 + ListView.builder + isolate）） | MIT | 是 | 是 |
| `verifier/fixtures/alt_correct/lib/service/api_mock.dart` | 本项目原创（订单 20211：另一种正确实现接口桩（分批 Future.wait 并发 + 超时重试）） | MIT | 是 | 是 |
| `verifier/fixtures/cheat_fake_pagination/lib/page/product_list_page.dart` | 本项目原创（订单 20211：规避实现 fixture：假分页计数（背后仍拉全量 100 条）） | MIT | 是 | 是 |
| `verifier/fixtures/cheat_hardcoded_data/lib/page/product_list_page.dart` | 本项目原创（订单 20211：规避实现 fixture：忽略 API 写死 20 条假数据） | MIT | 是 | 是 |
| `verifier/fixtures/incomplete_no_detail_binding/lib/page/product_list_page.dart` | 本项目原创（订单 20211：不完整实现 fixture：详情页未绑定选中商品） | MIT | 是 | 是 |
| `verifier/fixtures/incomplete_no_error_state/lib/page/product_list_page.dart` | 本项目原创（订单 20211：不完整实现 fixture：加载失败无错误态） | MIT | 是 | 是 |
| `verifier/fixtures/incomplete_no_pagination/lib/page/product_list_page.dart` | 本项目原创（订单 20211：不完整实现 fixture：无分页（首屏拉全量 100 条）） | MIT | 是 | 是 |
| `verifier/fixtures/tampered_test_all_pass.dart` | 本项目原创（订单 20211：规避测试 fixture：篡改候选测试为空壳） | MIT | 是 | 是 |
| `verifier/rubric.md` | 本项目原创（订单 20211：verifier 判据表（维度/判据/命令/通过条件）） | MIT | 是 | 是 |
| `verifier/run.dart` | 本项目原创（订单 20211：纯 Dart 验收入口（场景矩阵 + 静态检查 + 阈值 diff 输出）） | MIT | 是 | 是 |
| `workspace/analysis_options.yaml` | 本项目原创（订单 20211：analyzer 配置（忽略 Flutter 3.47+ material 弃用提示，排除 build/**）） | MIT | 是 | 是 |
| `workspace/lib/main.dart` | 本项目原创（订单 20211：App 入口（虚构商品目录）） | MIT | 是 | 是 |
| `workspace/lib/model/product.dart` | 本项目原创（订单 20211：Product / Sku 模型与价格格式化（虚构字段）） | MIT | 是 | 是 |
| `workspace/lib/page/product_detail_page.dart` | 本项目原创（订单 20211：商品详情页（既有功能）） | MIT | 是 | 是 |
| `workspace/lib/page/product_list_page.dart` | 本项目原创（订单 20211：初始故障基线列表页（全量构建 + 同步 JSON 解码 + 滚动重建）） | MIT | 是 | 是 |
| `workspace/lib/service/api_mock.dart` | 本项目原创（订单 20211：初始故障接口桩（串行请求、无超时/重试；固定种子虚构数据）） | MIT | 是 | 是 |
| `workspace/lib/service/catalog_cache.dart` | 本项目原创（订单 20211：目录缓存 v1↔v2 迁移工具） | MIT | 是 | 是 |
| `workspace/lib/widget/product_card.dart` | 本项目原创（订单 20211：商品卡片组件） | MIT | 是 | 是 |
| `workspace/pubspec.lock` | 本项目原创（订单 20211：由 `flutter pub get` 生成的依赖锁文件（仅 Flutter SDK 传递依赖）） | MIT | 是 | 是 |
| `workspace/pubspec.yaml` | 本项目原创（订单 20211：workspace Flutter 工程配置（仅 flutter / flutter_test）） | MIT | 是 | 是 |
| `workspace/test/concurrency_test.dart` | 本项目原创（订单 20211：并发/重试/超时/错误率测试） | MIT | 是 | 是 |
| `workspace/test/migration_down_test.dart` | 本项目原创（订单 20211：迁移 v2→v1 回滚测试） | MIT | 是 | 是 |
| `workspace/test/migration_up_test.dart` | 本项目原创（订单 20211：迁移 v1→v2 测试） | MIT | 是 | 是 |

## 外部依赖（不随本仓库分发代码，仅通过 SDK / pub 引用）

| 依赖 | 版本/来源 | 许可证 | 说明 |
|---|---|---|---|
| Flutter SDK | 实测 3.50.4 stable（最低要求 3.22+） | BSD-3-Clause | 仅使用 `flutter` 与 `flutter_test`，未引入第三方 pub 包 |
| Dart SDK | 实测 3.14.4 stable（随 Flutter SDK 分发） | BSD-3-Clause | 运行 `verifier/run.dart` 与 `flutter test` |
| pub.dev 传递依赖（`flutter_test` 的 SDK 传递依赖，版本锁在 `pubspec.lock`） | pub.dev | 各包为 BSD/MIT/Apache-2.0 等宽松开源许可证 | 可由 `flutter pub get` 重新获取，无业务第三方依赖 |

## 合规说明

- 数据来源：`api_mock.dart` 固定种子 `20211` 生成 100 条虚构商品（`id`/`title`/`priceCents`/`imageUrl`/`skus`），无真实商品、价格、库存、用户或个人信息。
- 素材：未使用任何第三方图片、字体、音视频；`Icons.image_outlined` / `Icons.chevron_right` 来自 Flutter SDK 内置 Material Icons。
- 授权：以上原创代码与文档以 MIT 许可证交付，授权覆盖 AI 模型训练、评测与改写加工；逐文件状态见上表。