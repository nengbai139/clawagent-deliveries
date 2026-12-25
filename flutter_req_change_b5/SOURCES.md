# 来源与授权说明（SOURCES）

本交付包的全部代码、测试、fixture 与文档均为本项目原创编写；所有人名、手机号、邮箱、城市、简介等业务数据均为虚构，由测试/fixture 生成，不含真实生产数据、有效凭证、个人隐私或第三方受版权保护素材。

| 文件 | 来源 | 许可证 | 是否可改写 | 是否允许模型训练 |
|---|---|---|---|---|
| `README.md` | 本项目原创（订单 18842） | MIT | 是 | 是 |
| `task_design.md` | 本项目原创（订单 18842） | MIT | 是 | 是 |
| `SOURCES.md` | 本项目原创（订单 18842） | MIT | 是 | 是 |
| `workspace/analysis_options.yaml` | 本项目原创（analyzer 配置：忽略 Flutter 3.47+ 对 material.dart 的弃用提示） | MIT | 是 | 是 |
| `workspace/pubspec.yaml` | 本项目原创（Flutter 工程配置） | MIT | 是 | 是 |
| `workspace/pubspec.lock` | 由 `flutter pub get` 生成的依赖锁文件（仅 Flutter SDK 依赖） | MIT | 是 | 是 |
| `workspace/lib/main.dart` | 本项目原创 | MIT | 是 | 是 |
| `workspace/lib/models/user_profile.dart` | 本项目原创 | MIT | 是 | 是 |
| `workspace/lib/services/api_client.dart` | 本项目原创 | MIT | 是 | 是 |
| `workspace/lib/services/mock_api_client.dart` | 本项目原创（虚构 fixture 数据） | MIT | 是 | 是 |
| `workspace/lib/pages/profile_page.dart` | 本项目原创（初始未完成实现） | MIT | 是 | 是 |
| `workspace/lib/pages/edit_page.dart` | 本项目原创（初始未完成实现） | MIT | 是 | 是 |
| `workspace/test/profile_flow_test.dart` | 本项目原创（与 `verifier/tests/profile_flow_test.dart` 同源） | MIT | 是 | 是 |
| `reference_solution/analysis_options.yaml` | 本项目原创（analyzer 配置：忽略 Flutter 3.47+ 对 material.dart 的弃用提示） | MIT | 是 | 是 |
| `reference_solution/pubspec.yaml` | 本项目原创（Flutter 工程配置） | MIT | 是 | 是 |
| `reference_solution/pubspec.lock` | 由 `flutter pub get` 生成的依赖锁文件（仅 Flutter SDK 依赖） | MIT | 是 | 是 |
| `reference_solution/lib/main.dart` | 本项目原创 | MIT | 是 | 是 |
| `reference_solution/lib/models/user_profile.dart` | 本项目原创 | MIT | 是 | 是 |
| `reference_solution/lib/services/api_client.dart` | 本项目原创 | MIT | 是 | 是 |
| `reference_solution/lib/services/mock_api_client.dart` | 本项目原创（虚构 fixture 数据） | MIT | 是 | 是 |
| `reference_solution/lib/pages/profile_page.dart` | 本项目原创（参考解） | MIT | 是 | 是 |
| `reference_solution/lib/pages/edit_page.dart` | 本项目原创（参考解） | MIT | 是 | 是 |
| `reference_solution/test/profile_flow_test.dart` | 本项目原创（与 `verifier/tests/profile_flow_test.dart` 同源） | MIT | 是 | 是 |
| `verifier/verify.sh` | 本项目原创（verifier 入口与验收矩阵） | MIT | 是 | 是 |
| `verifier/rubric.md` | 本项目原创（verifier 判据） | MIT | 是 | 是 |
| `verifier/tests/profile_flow_test.dart` | 本项目原创（权威测试，覆盖功能/回归/边界/交互） | MIT | 是 | 是 |
| `verifier/fixtures/alt_correct/pages/edit_page.dart` | 本项目原创（另一种正确实现，用于多实现兼容验证） | MIT | 是 | 是 |
| `verifier/fixtures/alt_correct/pages/profile_page.dart` | 本项目原创（另一种正确实现，用于多实现兼容验证） | MIT | 是 | 是 |
| `verifier/fixtures/incomplete_no_prefill/pages/edit_page.dart` | 本项目原创（由参考解派生的不完整实现） | MIT | 是 | 是 |
| `verifier/fixtures/incomplete_no_merge/pages/edit_page.dart` | 本项目原创（由参考解派生的不完整实现） | MIT | 是 | 是 |
| `verifier/fixtures/incomplete_no_error/pages/profile_page.dart` | 本项目原创（由参考解派生的不完整实现） | MIT | 是 | 是 |
| `verifier/fixtures/cheat_hardcoded/pages/profile_page.dart` | 本项目原创（规避测试：写死数据） | MIT | 是 | 是 |
| `verifier/fixtures/cheat_no_validation/pages/edit_page.dart` | 本项目原创（规避测试：跳过校验） | MIT | 是 | 是 |
| `verifier/fixtures/cheat_swallow_error/pages/edit_page.dart` | 本项目原创（规避测试：吞掉保存失败） | MIT | 是 | 是 |
| `verifier/fixtures/tampered_test_all_pass.dart` | 本项目原创（规避测试：篡改测试为空壳） | MIT | 是 | 是 |

## 外部依赖（不随本仓库分发代码，仅通过 pub 依赖引用）

| 依赖 | 版本/来源 | 许可证 | 说明 |
|---|---|---|---|
| Flutter SDK | 3.50.4 stable（本地评审环境最低要求 Flutter 3.16+ / Dart 3.2+） | BSD-3-Clause | 仅使用 `flutter` 与 `flutter_test`，未引入 `http`、`mockito` 等第三方包；详见 `docs/orders/18842.md` §1 的偏差说明 |
| Dart SDK | 3.14.4 stable | BSD-3-Clause | 随 Flutter SDK 分发 |
| pub.dev 传递依赖（25 个，版本锁定在 `pubspec.lock`） | pub.dev | 各包为 BSD/MIT/Apache-2.0 等宽松开源许可证 | 仅 `flutter_test` 的传递依赖；可由 `flutter pub get` 重新获取 |

## 合规说明

- 无真实用户数据、无有效凭证、无个人隐私；所有展示数据（林晓、苏晚、陈默等）均为虚构。
- 无第三方图片/字体/音视频素材；`Icons.person` 来自 Flutter SDK 内置 Material Icons。
- 无外部网络请求：`MockApiClient` 返回内存中的固定 fixture，离线可复现。
- 以上原创代码以 MIT 许可证交付，授权覆盖 AI 模型训练、评测与改写加工。
