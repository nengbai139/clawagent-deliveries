# 来源与授权清单

全部文件均为平台委派原创；种子数据与文案全部为手工编写的虚构数据，
不含真实生产数据、有效凭证、个人隐私或第三方无权素材。
表头字段：文件 | 来源 | 许可证 | 可用于 AI 训练 | 可改写加工。

| 文件 | 来源 | 许可证 | 可用于 AI 训练 | 可改写加工 |
| --- | --- | --- | --- | --- |
| `TASK.md` | 平台委派原创（题目说明） | CC0-1.0 | 是 | 是 |
| `SOURCES.md` | 平台委派原创（本清单） | CC0-1.0 | 是 | 是 |
| `LICENSE.md` | 平台委派原创（授权与虚构声明） | CC0-1.0 | 是 | 是 |
| `workspace/app.json` | 平台委派原创（虚构小程序配置，含注入故障） | CC0-1.0 | 是 | 是 |
| `workspace/app.js` | 平台委派原创（虚构小程序入口） | CC0-1.0 | 是 | 是 |
| `workspace/project.config.json` | 平台委派原创（touristappid 占位配置） | CC0-1.0 | 是 | 是 |
| `workspace/utils/request.js` | 平台委派原创（含 baseURL 重复前缀故障） | CC0-1.0 | 是 | 是 |
| `workspace/pages/index/index.js` | 平台委派原创（虚构首页逻辑） | CC0-1.0 | 是 | 是 |
| `workspace/pages/index/index.wxml` | 平台委派原创（虚构首页模板） | CC0-1.0 | 是 | 是 |
| `workspace/pages/order/order.js` | 平台委派原创（含回调与错误处理故障） | CC0-1.0 | 是 | 是 |
| `workspace/pages/order/order.wxml` | 平台委派原创（虚构订单页模板） | CC0-1.0 | 是 | 是 |
| `workspace/mock/wx.request.mock.js` | 平台委派原创（虚构 wx.request mock 与种子数据） | CC0-1.0 | 是 | 是 |
| `reference_solution/app.json` | 平台委派原创（分包 root 参考修复） | CC0-1.0 | 是 | 是 |
| `reference_solution/utils/request.js` | 平台委派原创（URL 拼接参考修复） | CC0-1.0 | 是 | 是 |
| `reference_solution/pages/order/order.js` | 平台委派原创（回调/错误处理参考修复） | CC0-1.0 | 是 | 是 |
| `verifier/run.sh` | 平台委派原创（独立 verifier 入口） | CC0-1.0 | 是 | 是 |
| `verifier/suite/functional_check.sh` | 平台委派原创（功能检查封装） | CC0-1.0 | 是 | 是 |
| `verifier/suite/deploy_check.sh` | 平台委派原创（部署清单检查封装） | CC0-1.0 | 是 | 是 |
| `verifier/suite/regression_check.sh` | 平台委派原创（等价实现回归检查封装） | CC0-1.0 | 是 | 是 |
| `verifier/lib/common.cjs` | 平台委派原创（探针与检查卡工具） | CC0-1.0 | 是 | 是 |
| `verifier/lib/probe_workspace.cjs` | 平台委派原创（无头页面探测） | CC0-1.0 | 是 | 是 |
| `verifier/lib/functional_check.cjs` | 平台委派原创（功能/交互/性能预算检查） | CC0-1.0 | 是 | 是 |
| `verifier/lib/deploy_check.cjs` | 平台委派原创（app.json 分包与文件检查） | CC0-1.0 | 是 | 是 |
| `verifier/lib/regression_check.cjs` | 平台委派原创（等价实现回归检查） | CC0-1.0 | 是 | 是 |
| `verifier/fixtures/mock/wx.request.mock.js` | 平台委派原创（可信 mock 夹具，与初始 workspace 同源） | CC0-1.0 | 是 | 是 |
| `verifier/fixtures/alt_solution/app.json` | 平台委派原创（等价正确实现夹具） | CC0-1.0 | 是 | 是 |
| `verifier/fixtures/alt_solution/utils/request.js` | 平台委派原创（URL 归一化等价实现夹具） | CC0-1.0 | 是 | 是 |
| `verifier/fixtures/alt_solution/pages/order/order.js` | 平台委派原创（async/await 等价实现夹具） | CC0-1.0 | 是 | 是 |
| `test/startup_repro_test.sh` | 平台委派原创（初始故障三连复现测试） | CC0-1.0 | 是 | 是 |
| `test/negative_incomplete_test.sh` | 平台委派原创（不完整/规避实现负向测试） | CC0-1.0 | 是 | 是 |
| `test/positive_alt_solution_test.sh` | 平台委派原创（等价正确实现正向测试） | CC0-1.0 | 是 | 是 |
| `test/acceptance.test.mjs` | 平台委派原创（验收标准逐条自动化测试） | CC0-1.0 | 是 | 是 |
| `../docs/orders/20472.md` | 平台委派原创（本订单交付说明） | CC0-1.0 | 是 | 是 |
| `../README.md` | 平台委派原创（仅追加本订单索引行，历史内容归各自订单） | CC0-1.0 | 是 | 是 |