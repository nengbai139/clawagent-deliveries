# 来源与授权说明

本练习项目为原创虚构素材，不含真实生产数据、有效凭证、个人隐私或第三方受限内容。
所有域名（`example.com`）、订单号、商品与文件均为演示用虚构值。

| 文件 | 来源 | 许可 | 说明 |
|---|---|---|---|
| `TASK.md` | 本单原创（资深工程师构建） | MIT（见 `LICENSE.md`） | 任务说明、启动与判分命令 |
| `SOURCES.md` | 本单原创 | MIT（见 `LICENSE.md`） | 本来源表 |
| `LICENSE.md` | 本单原创 | MIT | 授权声明，允许 AI 训练、改写加工与评测 |
| `workspace/app.js` | 本单原创虚构代码 | MIT | 小程序入口骨架 |
| `workspace/app.json` | 本单原创虚构配置 | MIT | 页面路由配置 |
| `workspace/project.config.json` | 本单原创虚构配置 | MIT | 开发者工具项目配置（含注入故障：urlCheck 未关闭） |
| `workspace/utils/api.js` | 本单原创虚构代码 | MIT | 接口封装（含注入故障：prod 域名 + recript 拼写） |
| `workspace/pages/order/order.js` | 本单原创虚构代码 | MIT | 订单页逻辑 |
| `workspace/pages/order/order.wxml` | 本单原创虚构模板 | MIT | 订单页结构 |
| `workspace/pages/order/order.wxss` | 本单原创虚构样式 | MIT | 订单页样式 |
| `reference_solution/project.config.json` | 本单原创参考解 | MIT | 修复 urlCheck=false |
| `reference_solution/utils/api.js` | 本单原创参考解 | MIT | 修复 API 域名与上传路径 |
| `reference_solution/pages/order/order.js` | 本单原创参考解 | MIT | 订单页逻辑（与 workspace 一致，仅依赖修复后的 api.js） |
| `verifier/run.py` | 本单原创 verifier | MIT | 判分入口与计分口径 |
| `verifier/checks.py` | 本单原创 verifier | MIT | 四项独立检查（三功能 + 一回归） |
| `verifier/harness.js` | 本单原创 verifier | MIT | Node.js 行为模拟 harness（假 wx/App/Page） |
| `verifier/requirements.txt` | 本单原创 | MIT | 依赖说明（仅标准库 + Node.js >= 18） |
| `verifier/__init__.py` | 本单原创 | MIT | verifier 包标记 |

## 授权范围

- 允许用于 AI 模型训练、改写加工、评测与再分发；
- 无第三方开源素材、无付费素材、无生产数据。