# 来源与授权说明

本目录 `wx_perf_order_trace/` 下全部代码、文本与测试数据均为本次交付原创编写，
不含任何第三方仓库内容、真实生产数据、有效凭证或个人隐私。

## 数据来源

- `workspace/data/seed.js` 使用固定种子 `20240521` 的 Lehmer LCG 生成 500 条虚构订单，
  字段仅 `order_id`、`sku_id`、`price_cents`、`created_at`，不指向真实用户、商品或交易。
- 评审无需任何外部账号、网络服务或数据库；`utils/api.js` 的延迟与瞬时错误为本地模拟。

## 逐文件来源与许可

| 文件 | 来源 | 许可证 | 说明 |
|---|---|---|---|
| `TASK.md` | 本次原创 | MIT | 任务说明 |
| `SOURCES.md` | 本次原创 | MIT | 本文件，来源与授权 |
| `LICENSE.md` | 本次原创 | MIT | 授权条款 |
| `__init__.py` | 本次原创 | MIT | 测试包标记（空文件） |
| `workspace/app.json` | 本次原创 | MIT | 小程序页面配置 |
| `workspace/app.js` | 本次原创 | MIT | 小程序入口 |
| `workspace/app.wxss` | 本次原创 | MIT | 全局样式 |
| `workspace/project.config.json` | 本次原创 | MIT | 开发者工具项目配置（`touristappid`，无需真实 AppID） |
| `workspace/sitemap.json` | 本次原创 | MIT | 页面索引规则 |
| `workspace/data/seed.js` | 本次原创 | MIT | 虚构种子数据生成器 |
| `workspace/utils/api.js` | 本次原创 | MIT | 本地模拟接口（延迟 / 瞬时错误注入 / 并发统计） |
| `workspace/pages/index/index.js` | 本次原创 | MIT | 含性能缺陷的初始首页逻辑 |
| `workspace/pages/index/index.wxml` | 本次原创 | MIT | 首页模板 |
| `workspace/pages/index/index.wxss` | 本次原创 | MIT | 首页样式 |
| `workspace/pages/list/list.js` | 本次原创 | MIT | 订单详情页逻辑 |
| `workspace/pages/list/list.wxml` | 本次原创 | MIT | 订单详情页模板 |
| `workspace/pages/list/list.wxss` | 本次原创 | MIT | 订单详情页样式 |
| `reference_solution/pages/index/index.js` | 本次原创 | MIT | 参考解（并行拉取、重试、单次批合并、分批懒渲染） |
| `reference_solution/README.md` | 本次原创 | MIT | 参考解说明 |
| `verifier/run.py` | 本次原创 | MIT | 独立 verifier（阈值判定、10 轮中位数、规避检测） |
| `verifier/harness.js` | 本次原创 | MIT | 确定性 Node 运行时桩（无第三方依赖） |
| `test/perf_check.py` | 本次原创 | MIT | pytest 验收测试 |
| `test/__init__.py` | 本次原创 | MIT | 测试包标记（空文件） |

## 授权范围

上述全部文件采用 MIT 许可证（见 `LICENSE.md`），授权覆盖：
AI 模型训练、模型评测、复制、修改、改写加工、再分发与商业使用，无需额外署名。
素材与代码来源可追溯，权利与合规满足「来源可追溯、授权覆盖训练与评测并允许改写加工」要求。
