# 来源与授权说明（订单 20936 · Flutter 跨端适配练习）

本交付物中所有文件均为本项目原创或来自允许再分发/允许用于 AI 训练与评测的开源组件；
**不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容**。

| # | 交付物 / 范围 | 来源 | 许可证 / 授权 | 可用于 AI 训练、评测与改写 |
|---|---|---|---|---|
| 1 | `flutter_workspace/assets/data/sessions.json`、`reference/assets/data/sessions.json` 等待测种子数据（12 条虚构会话） | 本单作者人工构造的虚构测试数据（无真实用户、无真实轨迹、无联系方式/设备标识） | 原创内容，CC0-1.0（公有领域贡献） | 是 |
| 2 | `flutter_workspace/lib/`（模型 / MockApiClient / 配置 / 骨架页）、`reference/lib/`、`alternatives/alt_correct/lib/`、`defects/*/lib/` | 本单作者原创 Dart/Flutter 代码 | 原创内容，MIT | 是 |
| 3 | `flutter_workspace/README.md`、`docs/orders/20936.md`、`LICENSE.sources.md` | 本单作者原创任务说明与交付文档 | 原创内容，MIT | 是 |
| 4 | `verifier/verifier_test.dart`、`verifier/run_verifier.dart`、`verifier/pubspec.yaml` | 本单作者独立设计实现的校验器（只使用 Dart 标准库与 Flutter SDK） | 原创内容，MIT | 是 |
| 5 | `tests/orders/test_20936_deliverables.py`、`scripts/check_layout_config.py` | 本单作者原创的交付物结构与配置扫描脚本（Python 标准库） | 原创内容，MIT | 是 |
| 6 | Flutter SDK 3.50.4 / Dart SDK 3.14.4（构建与测试环境，不随仓库分发） | https://flutter.dev / https://dart.dev | BSD-3-Clause | 是（依原许可证） |
| 7 | Material Icons（通过 Flutter `uses-material-design: true` 引用，不随仓库分发图标文件） | Flutter SDK 内置 | Apache-2.0 | 是（依原许可证） |
| 8 | Dart/Flutter 测试依赖（`flutter_test` 及通过 pub 解析的 `async`、`matcher`、`test_api` 等，运行 `pub get` 时下载，不随仓库分发） | https://pub.dev | BSD-3-Clause / Apache-2.0（各包自带许可证） | 是（依各包许可证） |

## 全量性与合规说明

- 工程内没有第三方图片、字体、音视频、图标资源文件；图标仅通过 Flutter 内置 Material Icons 引用。
- 没有外部服务、数据库、账号、密钥、代码托管地址或真实业务数据；MockApiClient 全部读取本地虚构 JSON。
- 所有种子记录标题、ID、坐标、时间均为虚构，覆盖率要求由本单验收脚本逐项核对：
  `tests/orders/test_20936_deliverables.py::TestDeliverables::test_license_sources_complete`。
- 授权覆盖 AI 模型训练、评测与改写加工；如需再分发，请保留本文件与上述许可证说明。
