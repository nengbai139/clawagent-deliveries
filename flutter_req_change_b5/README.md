# B5 需求变更 · Flutter 移动端（用户资料展示与编辑）

本目录是一道完整的「Flutter 移动端 · 需求变更」题目：包含任务说明、初始 workspace、参考解、verifier 与来源授权说明，可离线独立复现。

## 环境与版本

- Flutter SDK：最低 3.16+（实测 `Flutter 3.50.4` stable，渠道 stable）
- Dart SDK：最低 3.2+（实测 `Dart 3.14.4`，随 Flutter SDK 分发）
- 测试框架：`flutter_test`（Flutter SDK 内置）
- 运行平台：Linux aarch64（Ubuntu 24.04.4）；无数据库、无后端服务、无外部账号
- 第三方依赖：无（仅 `flutter` 与 `flutter_test`，版本锁在 `pubspec.lock`）

## 目录结构

```text
flutter_req_change_b5/
├── README.md                 # 本文件
├── task_design.md            # 任务说明：两轮需求变更、缺陷埋点、公开契约、完成判据
├── SOURCES.md                # 来源与授权说明（逐文件）
├── workspace/                # 初始 workspace（未完成实现，verifier 应失败）
│   ├── pubspec.yaml / pubspec.lock
│   ├── lib/{main.dart,models/,services/,pages/}
│   └── test/profile_flow_test.dart   # 权威测试副本
├── reference_solution/       # 参考解（verifier 应全绿）
│   ├── pubspec.yaml / pubspec.lock
│   ├── lib/...
│   └── test/profile_flow_test.dart
└── verifier/
    ├── verify.sh             # 一键验收矩阵
    ├── rubric.md             # 维度 / 判据 / 命令 / 是/否
    ├── tests/profile_flow_test.dart  # 权威测试（21 条）
    └── fixtures/             # 多实现兼容与规避测试 fixture
```

## 快速开始

在干净目录执行（需要 `flutter` 在 PATH 中，或设置 `FLUTTER_BIN`）：

```bash
cd flutter_req_change_b5/verifier
./verify.sh
```

`verify.sh` 会在临时目录复制工程、用 `verifier/tests/profile_flow_test.dart` 覆盖测试并依次验证：

1. `workspace_initial`：初始 workspace 应失败（实测 8 passed / 13 failed）；
2. `reference_solution`：参考解应全绿（实测 21 passed / 0 failed）；
3. `alt_correct`：另一种正确实现应全绿（实测 21 passed / 0 failed）；
4. `incomplete_*`：三种不完整实现均应失败；
5. `cheat_*`：三种规避测试实现均应失败；
6. `tampered_tests`：把测试改成空壳后，verifier 覆盖权威测试仍应失败；
7. `static_no_hardcoded_fixture` 与 `static_sources_coverage`：静态检查。

单独运行某一套：

```bash
cd reference_solution
flutter pub get
flutter test

cd ../workspace
flutter pub get
flutter test            # 期望：失败（13 failed）
```

把参考解覆盖进 workspace（在临时副本里做，避免污染初始 workspace）：

```bash
cp -r workspace /tmp/b5_ws && cp -r reference_solution/lib/. /tmp/b5_ws/lib/
cd /tmp/b5_ws && flutter pub get && flutter test   # 21 passed
```

## 复现说明

- 无需外部服务/账号/端口；`MockApiClient` 返回内存 fixture，不访问网络。
- 若评审机已有 pub 缓存，`flutter pub get --offline` 可完全离线解析；首次需联网拉取 `flutter_test` 的传递依赖（仅 pub.dev 开源包，版本见 `pubspec.lock`）。
- 若环境无法安装 Flutter：题目源码为纯 Dart 语法，可用 `dart analyze` 做静态检查，但完整行为校验依赖 `flutter_test` 的 widget 测试。

## 与投标方案的已知偏差

投标方案提到 `http` 一次实现接口桩替代、`flutter_test` + `mockito` 验证。交付时为降低评审环境的网络依赖并保证离线稳定复现，未引入 `http`/`mockito`，改为纯 Dart 的 `ApiClient` 抽象 + `MockApiClient`（固定 fixture、可注入失败与挂起），测试仅依赖 Flutter SDK 内置的 `flutter_test`。所有投标承诺的交付物、场景与校验维度不变。
