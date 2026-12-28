# 任务说明：微信小程序 · 商品列表页性能优化（订单 #20234）

一道用于评测「模型能否在微信小程序里定位并修复列表页首屏慢、滚动卡顿、setData 过载」的题目包。
交付根目录：`wx_perf_product_list/`。

- **初始 workspace**：`workspace/` —— 能跑但慢的基线（串行请求、一次性 setData 100 条、无懒加载）。
- **参考解**：`reference_solution/` —— 两个文件（并发请求 + 每批 20 条 setData + `lazyLoad: true`）。
- **verifier**：`verifier/` —— `run.js` + `harness.js` + `config.js` + `checks/`（功能 12 / 回归 8 / 性能 3）。
- **来源与授权**：`SOURCES.md`、`LICENSE.md`。

## 1. 场景背景

「商品列表页」一次要展示 100 条商品（`workspace/utils/mockApi.js` 内联生成，全部虚构，无网络请求）。
基线版本三个问题导致首屏慢与滚动卡顿：

| # | 位置 | 缺陷 | 表现 |
|---|---|---|---|
| 1 | `workspace/pages/productList/productList.js` | 5 页数据**串行** `await`（每页 300ms） | 首屏 P95 ≈ 1500ms（门槛 500ms） |
| 2 | 同上 | 一次性 `setData({ products: all })` 写入 100 条 | 单次 setData 100 条（门槛 20 条） |
| 3 | 同上 | `lazyLoad: false` | 滚动 FPS 中位 ≈ 35（门槛 55） |

参考解的修法（供对照，**不是唯一解**）：`Promise.all` 并发拉 5 页；
每 20 条构造一次 patch（`products[i]`）写 `setData`；开启 `lazyLoad: true`。
功能与初始 workspace 保持一致（12 项功能检查与 8 项回归检查都过）。

## 2. 阈值（全部走环境变量，改 env 即生效，回滚值即默认值）

阈值统一在 `verifier/config.js` 读取环境变量，无需改代码：

| 参数 | 环境变量 | 默认（回滚值） |
|---|---|---|
| 首屏 P95 上限(ms) | `WX_FIRST_SCREEN_P95_MS` | 500 |
| 滚动 FPS 中位下限 | `WX_SCROLL_MIN_FPS` | 55 |
| 单次 setData 条数上限 | `WX_MAX_SETDATA_ITEMS` | 20 |
| 性能轮数 | `WX_PERF_ROUNDS` | 5 |
| mock 延迟(ms) | `WX_MOCK_DELAY_MS` | 300 |

## 3. 复现步骤

```bash
cd wx_perf_product_list

# 交付物清单/来源授权/小程序清单检查（7 项）
node verifier/manifestCheck.js

# 参考解：功能 12 / 回归 8 / 性能 3 全过
node verifier/run.js

# 初始 workspace：复现慢基线（功能 12 / 回归 8 过，性能 0/3）
node verifier/run.js --target workspace

# 阈值可覆盖性 / 基线稳定性 / 变体矩阵
node verifier/configCheck.js
node verifier/baselineCheck.js
node verifier/variantMatrix.js
```

微信开发者工具：导入 `wx_perf_product_list/workspace`（AppID 用测试号 / `touristappid`，基础库 3.3.4+），
点击编译即可运行；参考解 = 把 `reference_solution/` 下两个文件覆盖到 `workspace/` 同名路径。

## 4. 接口与契约

- `pages/productList/productList`：列表页，`app.json` 注册；`onLoad` 拉 100 条商品并渲染。
- `pages/productDetail/productDetail`：详情页，点击列表项带 `id` 跳转。
- `utils/mockApi.js`：`fetchProducts({ page, pageSize })` 返回该页商品（无网络，可离线跑）。
- 页面在 `vm` 沙箱里由 `verifier/harness.js` 驱动：记录 `setData` 次数/条数、渲染耗时、滚动 FPS。

## 5. 验收判据

verifier 三张卡全过才算通过：**功能 12/12**、**回归 8/8**、**性能 3/3**。

| 性能指标 | 门槛 |
|---|---|
| 首屏 P95 | ≤ 500 ms |
| 滚动 FPS 中位 | ≥ 55 |
| 单次 setData 条数 | ≤ 20 |

变体矩阵：2 个正例（参考解、另一份正确实现）全绿；3 个负例（串行请求 / 全量 setData / 无懒加载）
各自在对应性能检查上判 FAIL。

## 6. 约束

- 只允许改 `workspace/` 下的实现；**不得**修改 `verifier/`、`reference_solution/`。
- 不得硬编码阈值；不得在检查里写死目标结果；不得跳过请求。
- 不得引入 npm 依赖、外部网络、后端服务或真实 AppID。
