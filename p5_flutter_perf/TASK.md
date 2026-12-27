# 任务：Flutter 移动端 · 商品列表性能优化

> 全部商品数据均为虚构，由 `workspace/lib/service/api_mock.dart` 的固定种子 `20211` 生成（100 条），
> 不含真实商品、价格、库存或个人信息；不访问网络、数据库或外部账号。

## 1. 场景

`workspace/` 是一个可编译运行的 Flutter 购物 App 商品目录模块：

- `ProductListPage`：展示 100 条商品，点击卡片进入 `ProductDetailPage`。
- `ApiMock`：离线商品接口桩，固定种子生成 100 条虚构商品；每个分片请求固定延迟 `120ms`。
- 当前基线在真机/模拟器上存在明显卡顿：
  1. 首次加载一次性拉取全部 100 条，`api_mock` 内 10 个分片请求**严格串行** ⇒ 接口等待 `10 × 120ms = 1200ms`；
  2. 列表使用 `ListView(children: [...])` 一次性构建 100 张商品卡片；
  3. `build` 中对每条商品同步 `jsonDecode/jsonEncode` 解析图片路径；
  4. 滚动通知里 `setState` 触发整棵树重建并重复解码全部 100 条；
  5. `ApiMock` 没有超时控制与重试。

你的任务是在**不破坏既有功能**的前提下优化列表页与接口桩，使其满足下面的功能与性能验收标准。

## 2. 公开契约（必须保留）

| 契约 | 要求 |
|---|---|
| `ProductApi.fetchProducts({int page = 1, int pageSize = 20})` | 返回 `Future<List<Product>>`；`page` 从 1 开始；短页/空页语义正确 |
| `Product` 字段 | `id / title / priceCents / imageUrl / skus` |
| 异常类型 | `ApiTimeoutException`、`ApiRetryExhaustedException` |
| `ProductListPage({ProductApi? api, int pageSize = 20})` | 构造签名与 Key 保留；注入的 `api` 必须被使用（不得写死数据） |
| 既有页面 Key | `product_list_scaffold`、`product_list_view`、`product_list_loading`、`product_list_error`、`product_list_retry`、`product_list_empty`、`product_count_label`、`product_card_<id>`、`product_title_<id>`、`product_price_<id>`、`product_image_<id>`、`product_detail_page`、`detail_title`、`detail_price`、`detail_sku_count`、`detail_sku_<skuId>` |
| 既有功能 | 商品卡片展示标题/价格/图片路径；点击进入详情并显示 SKU；加载失败展示错误与重试；空目录展示空态；`CatalogCache` v1↔v2 迁移；`formatPriceCents` 两位小数 |

## 3. 优化要求

### 3.1 列表页

- `ListView.builder` 按需构建；
- **分页**：每页 `widget.pageSize` 条（默认 20），首屏只加载第 1 页；滚动接近底部加载下一页，直至 100 条；
- 每张卡片外包 `RepaintBoundary` 隔离重绘；
- 图片路径解析放到 **isolate**（`Isolate.run` / `compute`），只解析一次并缓存；滚动不得触发 `setState` 整树重建；
- 首屏/滚动/节点数/内存需满足 §4 阈值。

### 3.2 接口桩 `ApiMock`

- 分片请求并发化：默认 `maxConcurrency = 4`；
- 单次请求超时默认 `timeout = 3000ms`，超时抛 `ApiTimeoutException`；
- 失败自动重试默认 `maxRetries = 1`，用尽后抛 `ApiRetryExhaustedException`（`lastError` 保留最后一次原因）；
- `RequestStats` 可观测 `requests / attempts / retries / transientFailures / failedRequests / timeouts / errorRate`；
- 最终错误率 `errorRate <= 0.5%`（`0.005`）；
- 保持 `seed = 20211`、`totalProducts = 100`、`requestLatency = 120ms`、`transientFailureEvery` / `slowChunkIndices` 注入能力。

### 3.3 回归要求

- `test/migration_up_test.dart`、`test/migration_down_test.dart`：`CatalogCache` v1↔v2 往返迁移通过；
- `test/concurrency_test.dart`：并发加速、瞬时失败重试、超时重试耗尽、错误率可观测通过；
- 详情页、价格格式、空态、错误重试、`Product.fromJson` 容错不得退化。

## 4. 性能阈值（5 轮取中位数与升序第 95 百分位）

| 指标 | 阈值 | 量测口径 |
|---|---|---|
| 首屏耗时 `firstFrame` | P95 / 中位数 ≤ `800.0 ms` | 挂载 `ProductListPage` 到首屏第一张 `ProductCard` 渲染完成（真实时钟，默认 120ms 接口延迟） |
| 列表滚动 `scrollP95` | P95 / 中位数 ≤ `16.7 ms` | 每次 `jumpTo` + `pump(EnginePhase.build)` 的单帧主线程构建耗时（headless 软件渲染不纳入 raster 固定开销） |
| Widget 节点数 `widgetNodes` | P95 / 中位数 ≤ `1500` | 首屏加载后 `tester.allWidgets.length` |
| 内存峰值增量 `memoryPeak` | P95 / 中位数 ≤ `128.0 MiB` | 首屏加载 + 10 次滚动期间 `ProcessInfo.currentRss` 增量 |
| 最终错误率 | ≤ `0.5%`（`0.005`） | `RequestStats.errorRate`（重试后仍失败的逻辑请求 / 逻辑请求总数） |

## 5. 可调参数与回滚

参数全部是 Dart 构造入参 / 顶层常量，不需要环境变量、配置文件或重启服务；改动源文件后重新运行 `flutter test` / `dart run verifier/run.dart` 即生效。

| 参数 | 载体 | 默认 | 回滚值 |
|---|---|---|---|
| `pageSize` | `ProductListPage(pageSize:)` | `20` | `20` |
| `requestLatency` | `ApiMock(requestLatency:)` | `120ms` | `120ms` |
| `chunkSize` | `ApiMock(chunkSize:)` | `10` | `10` |
| `maxConcurrency` | `ApiMock(maxConcurrency:)` | `4`（参考解） | `4` |
| `timeout` | `ApiMock(timeout:)` | `3000ms` | `3000ms` |
| `maxRetries` | `ApiMock(maxRetries:)` | `1` | `1` |
| 性能阈值 | `verifier/checks/perf_check.dart` 顶层常量 | `800ms / 16.7ms / 1500 / 128MiB` | 恢复同值 |

## 6. 复现与验证

```bash
# 前置：Flutter SDK >= 3.22（实测 Flutter 3.50.4 / Dart 3.14.4），flutter 在 PATH 中
cd p5_flutter_perf

# 1) 全矩阵验收（初始 workspace 失败、参考解/替代正确实现通过、不完整/规避实现失败）
dart run verifier/run.dart

# 2) 参考解自带测试（迁移 + 并发）
cd reference_solution && flutter pub get && flutter test && cd ..

# 3) 初始 workspace 自带测试（并发相关用例应失败，体现待优化缺陷）
cd workspace && flutter pub get && flutter test ; cd ..

# 4) 静态分析
cd reference_solution && flutter analyze && cd ../workspace && flutter analyze
```

无端口、无环境变量、无外部账号/数据库/网络依赖；`ApiMock` 返回内存 fixture。
如 `flutter` 不在 PATH，可设置 `FLUTTER_BIN=/path/to/flutter dart run verifier/run.dart`。

## 7. 交付判据

- `verifier/run.dart` 输出 `ALL SCENARIOS MATCHED EXPECTATIONS` 且退出码 0；
- 参考解与另一种正确实现均 `18/18` 通过；
- 初始 workspace 与不完整/规避实现均至少有一类检查失败；
- 篡改候选 `test/` 为空壳测试无效：verifier 覆盖权威检查后仍失败；
- `SOURCES.md` 覆盖全部文件且授权合规（`static_sources_coverage` 缺失 0）。