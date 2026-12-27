# p5_flutter_perf · Flutter 移动端性能优化题

本目录是一道完整的「Flutter 移动端 · 性能优化」题目：商品列表全量构建 + 接口串行阻塞故障场景，
包含任务说明、初始 workspace、参考解、独立 verifier、测试与来源授权说明，可离线独立复现。

## 环境与版本

| 项 | 版本 / 说明 |
|---|---|
| Flutter SDK | 实测 `Flutter 3.50.4` stable（约束 `>=3.22.0`） |
| Dart SDK | 实测 `Dart 3.14.4` stable（约束 `>=3.4.0 <4.0.0`） |
| 测试框架 | `flutter_test`（Flutter SDK 内置） |
| 第三方依赖 | 无（仅 `flutter` / `flutter_test`；版本锁在 `pubspec.lock`） |
| 数据/后端 | 无数据库、无外部服务、无端口、无环境变量；`ApiMock` 固定种子 `20211` 生成 100 条虚构商品 |
| 运行平台 | Linux 6.8.0-124-generic aarch64，Ubuntu 24.04.4 LTS |

## 目录结构

```text
p5_flutter_perf/
├── TASK.md                      # 题目说明：场景、公开契约、优化要求、阈值表、复现方式
├── README.md                    # 本文件
├── SOURCES.md                   # 来源与授权说明（逐文件）
├── LICENSE.md                   # MIT 许可证与合规声明
├── pubspec.yaml / pubspec.lock  # 纯 Dart verifier harness（无依赖）
├── workspace/                   # 初始故障基线（可作为独立 Flutter 工程运行）
│   ├── pubspec.yaml / pubspec.lock / analysis_options.yaml
│   ├── lib/{main.dart,model/,page/,widget/,service/}
│   └── test/{migration_up_test.dart,migration_down_test.dart,concurrency_test.dart}
├── reference_solution/          # 参考解（与 workspace 同结构，修复列表页与接口桩）
├── test/                        # 规范测试副本（与两个工程 test/ 同源）
├── verifier/
│   ├── run.dart                 # 纯 Dart 一键验收入口（flutter test --reporter json 编排）
│   ├── rubric.md                # 判据表
│   ├── checks/{functional_check.dart,regression_check.dart,perf_check.dart,check_helpers.dart}
│   └── fixtures/                # alt_correct + 3 个不完整 + 2 个规避 + 篡改测试
└── ...
```

## 快速开始

前置：Flutter SDK ≥ 3.22 且 `flutter` 在 `PATH` 中（或设置 `FLUTTER_BIN=/path/to/flutter`）。
无需环境变量、端口、账号、数据库或网络。

```bash
cd p5_flutter_perf

# 一键全矩阵验收（约 5~10 分钟，首次 pub get 需联网拉取 SDK 传递依赖）
dart run verifier/run.dart

# 单独跑参考解自带测试（迁移 + 并发）
cd reference_solution && flutter pub get && flutter test

# 单独跑初始 workspace 自带测试（迁移通过、并发相关用例失败）
cd ../workspace && flutter pub get && flutter test

# 静态分析
cd ../reference_solution && flutter analyze
cd ../workspace && flutter analyze
```

也可以只跑某个场景：`dart run verifier/run.dart --only reference_solution`；
把每个场景原始 JSON 日志落盘：`dart run verifier/run.dart --logs /tmp/p5logs`。

`verifier/run.dart` 在 `mktemp` 临时目录复制候选工程、用 `verifier/checks/` 覆盖候选 `test/`，
再运行 `flutter test --reporter json`，不污染仓库。

## 性能阈值（5 轮中位数与升序第 95 百分位）

| 指标 | 阈值 | 口径 |
|---|---|---|
| 首屏 `firstFrame` | ≤ 800.0 ms | 挂载到首屏第一张 `ProductCard` 渲染完成（真实时钟，120ms 接口延迟） |
| 滚动单帧 `scrollP95` | ≤ 16.7 ms | 5 轮 × 12 个帧样本（60 样本）`jumpTo + pump(EnginePhase.build)` 主线程 build 耗时 |
| Widget 节点数 `widgetNodes` | ≤ 1500 | 首屏加载后 `tester.allWidgets.length` |
| 内存峰值 `memoryPeak` | ≤ 128.0 MiB | 首屏 + 10 次滚动期间 `ProcessInfo.currentRss` 增量 |
| 最终错误率 | ≤ 0.5%（0.005） | `RequestStats.errorRate` |

## 参数 / 回滚

所有可调参数均为 Dart 构造入参或顶层常量（`ProductListPage.pageSize`、`ApiMock.requestLatency /
chunkSize / maxConcurrency / timeout / maxRetries`、`verifier/checks/perf_check.dart` 阈值常量），
改源文件后重新运行测试生效，无需环境变量或重启服务。默认值与回滚值见 `TASK.md` §5。

## 验收对照

- 任务说明：`TASK.md`
- 逐文件来源：`SOURCES.md`；许可证与合规：`LICENSE.md`
- verifier 判据：`verifier/rubric.md`
- 订单级交付说明与实测原始输出：仓库 `docs/orders/20211.md`