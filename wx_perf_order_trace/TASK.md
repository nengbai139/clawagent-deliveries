# 微信小程序 · 订单列表性能优化（困难）

## 场景

`workspace/` 是一个无需登录、无外部服务的微信小程序：首页展示 500 条虚构订单
（`data/seed.js` 生成），通过 `utils/api.js` 模拟接口逐条拉取，点击订单跳转到详情页
`pages/list/list`。

当前首页 `workspace/pages/index/index.js` 存在以下性能与健壮性问题：

1. **setData 过频**：进入页面时多次逐字段 `setData`，且一次性把 500 条订单写入 `orders`。
2. **接口串行阻塞**：`onLoad` 中用 `for ... await` 逐条调用 `api.fetchOrder`，总耗时约等于
   500 × 接口延迟（默认 1ms/次，实测约 540–570ms）。
3. **长列表一次性渲染**：首屏直接渲染全部 500 条订单。
4. **瞬时接口错误未恢复**：`api.fetchOrder` 可能对部分订单在第一次尝试时抛出
   `MOCK_API_TRANSIENT_ERROR`（通过 `transientErrorEvery` 配置注入），未重试会导致页面加载失败。

## 你的任务

只修改 `workspace/pages/index/` 下的页面代码（可改 `index.js` / `index.wxml` / `index.wxss`，
也可新增同目录辅助文件），保持 `data/seed.js`、`utils/api.js`、`app.json` 和详情页契约不变：

- 进入页面 `setData` 调用次数 ≤ 2（含首次加载完成，边界值 2 判通过）。
- 首屏渲染订单条数 1–20；滚动到底（`bindscrolltolower`）分批追加，每次追加 1–20 条，
  最终可浏览全部 500 条。
- 拉取接口必须并行（最大重叠请求数 ≥ 2），并处理瞬时错误使最终错误率为 0。
- 保留功能：订单数据与 `data/seed.js` 生成结果一致，`priceText` 格式为 `¥12.34`
  （`price_cents / 100` 保留两位小数），`data-id` 点击后跳转
  `/pages/list/list?order_id=<order_id>`，详情页能显示该订单。

`utils/api.js` 与 `data/seed.js` 是固定模拟基础设施，verifier 会校验其 SHA-256；
修改它们（例如伪造并发统计或缩减数据量）判为规避测试。

## 依赖与运行环境

- Node.js 16+（本仓库实测 Node.js v26.13.1，且只使用 Node 内置模块，无 npm 依赖）
- Python 3.11+ 与 `pytest>=8.0`（测试驱动；本仓库实测 Python 3.12.3 / pytest 9.2.0）
- 不需要微信账号、网络、数据库或密钥。
- 可选：微信开发者工具 Stable 版可直接导入 `workspace/` 预览；本仓库的 verifier 使用
  `verifier/harness.js` 模拟 `Page` / `setData` / `wx.navigateTo` 运行时，保证 Linux CI 上
  结果确定、可复现。

```bash
# 在当前目录（wx_perf_order_trace/）执行
python3 verifier/run.py --candidate workspace --rounds 10                    # 初始 workspace，应 FAIL
python3 verifier/run.py --candidate workspace \
  --solution reference_solution/pages/index/index.js --rounds 10             # 参考解，应 PASS
python3 -m pytest test/perf_check.py -v                                      # 完整回归套件
```

## 判分口径（边界值取上界，等于阈值判通过）

| 指标 | 阈值 | 采样 |
|---|---|---|
| 进入页面 setData 次数 | ≤ 2 | 10 轮取中位数 |
| 首屏渲染条数 | 1–20 | 10 轮取中位数 |
| 每次滚动追加条数 | ≤ 20，最终 500 | 10 轮取中位数 |
| 接口最大并发重叠 | ≥ 2 | 10 轮取中位数 |
| 接口总墙钟时间 | ≤ 375ms（串行基线 500ms 的 75%） | 10 轮取中位数 |
| 瞬时错误后最终错误率 | = 0.0（每 7 单注入 1 次首试失败） | 1 轮确定性注入 |

评分只看行为与指标，不匹配变量名、注释或具体写法；不同正确实现均可通过。
