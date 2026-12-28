# 来源与授权说明

本交付物全部文件均为原创编写，未引入第三方代码、图片、字体或数据素材。
所有会员与积分数据为虚构种子数据（姓名、手机号 `1380000000x`、日期、积分与流水均为构造值），
不含真实个人信息、有效凭证或无权对外交付的第三方内容；小程序使用测试号 `touristappid`。

- 统一许可证：MIT（全文见 `LICENSE.md`）
- 统一训练/改写授权：允许用于 AI 模型训练与评测，允许改写加工
- 逐文件清单如下（覆盖本目录下全部文件）：

| 文件 | 来源 | 许可证 | 训练/改写授权 | 说明 |
| --- | --- | --- | --- | --- |
| `TASK.md` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 题目说明：背景、需求变更、数据契约、启动方式与验收标准 |
| `SOURCES.md` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 本来源与授权清单 |
| `LICENSE.md` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | MIT 许可证全文与虚构数据/训练授权声明 |
| `workspace/app.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 初始小程序配置：仅会员列表页与详情页两个路由 |
| `workspace/app.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 初始 App 入口（globalData.appName） |
| `workspace/app.wxss` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 初始全局样式 |
| `workspace/project.config.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 开发者工具工程配置，测试号 appid=touristappid |
| `workspace/sitemap.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 小程序索引配置（全部页面允许） |
| `workspace/mock/api.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 初始 mock 数据层：6 位虚构会员，getMembers/getMemberById |
| `workspace/pages/member-list/member-list.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 初始会员列表页逻辑：加载列表并携带 memberId 跳详情 |
| `workspace/pages/member-list/member-list.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 会员列表页导航栏配置 |
| `workspace/pages/member-list/member-list.wxml` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 会员列表页模板（姓名/等级/入会日期/积分） |
| `workspace/pages/member-list/member-list.wxss` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 会员列表页样式 |
| `workspace/pages/member-detail/member-detail.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 初始会员详情页逻辑：按 memberId 加载会员与返回 |
| `workspace/pages/member-detail/member-detail.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 会员详情页导航栏配置 |
| `workspace/pages/member-detail/member-detail.wxml` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 会员详情页模板（原始 6 个字段） |
| `workspace/pages/member-detail/member-detail.wxss` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 会员详情页样式 |
| `reference_solution/app.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解覆盖文件：新增积分明细页路由 |
| `reference_solution/mock/api.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解 mock：保留会员数据，新增 getPointRecords（16 条虚构流水） |
| `reference_solution/utils/points-format.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解积分格式化：符号 + 千分位，非整数抛 TypeError |
| `reference_solution/pages/member-detail/member-detail.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解详情页逻辑：新增 onTapPoints 携带 memberId 跳转 |
| `reference_solution/pages/member-detail/member-detail.wxml` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解详情页模板：保留原字段，新增「查看积分明细」入口 |
| `reference_solution/pages/points-detail/points-detail.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解积分明细页逻辑：按 memberId 渲染当前积分与流水、空态与返回 |
| `reference_solution/pages/points-detail/points-detail.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 积分明细页导航栏配置 |
| `reference_solution/pages/points-detail/points-detail.wxml` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解积分明细页模板（当前积分 + 流水列表 + 空态） |
| `reference_solution/pages/points-detail/points-detail.wxss` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 参考解积分明细页样式 |
| `verifier/run.sh` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | verifier 统一入口：顺序执行 8 类检查并汇总退出码 |
| `verifier/lib/paths.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | verifier 路径常量 |
| `verifier/lib/compose.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | workspace + 候选 overlay 组合到临时目录 |
| `verifier/lib/config.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 性能阈值与轮次配置载体（环境变量，默认 500/300/5） |
| `verifier/lib/seed.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | verifier 独立的会员种子期望值（虚构数据） |
| `verifier/lib/expected.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | verifier 独立实现的积分展示格式口径 |
| `verifier/lib/check_runner.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 用例执行与 PASS/FAIL/summary 输出工具 |
| `verifier/lib/cli.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 检查脚本 CLI 封装（组合式/直接式） |
| `verifier/lib/wxml.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 轻量 WXML 解析与数据绑定渲染器 |
| `verifier/lib/mini_runtime.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 轻量小程序运行时（Page/App/wx 导航/事件派发） |
| `verifier/checks/artifacts_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 交付物齐全性、初始状态、参考解格式化工具行为检查 |
| `verifier/checks/startup_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | workspace 独立离线启动、模拟数据与列表→详情检查 |
| `verifier/checks/functional_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 积分页功能与正确性检查（数据契约/格式化/空态） |
| `verifier/checks/regression_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 回归检查（既有数据与列表/详情页面不变） |
| `verifier/checks/behavior_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 交互流程与性能 P95/中位数检查 |
| `verifier/checks/sources_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 来源表覆盖、许可证与无真实凭证/隐私扫描 |
| `verifier/checks/config_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 阈值配置载体、无硬编码静态扫描与环境变量生效验证 |
| `verifier/checks/self_check.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 变异/规避/另一正确实现矩阵自检（标准 4） |
| `verifier/fixtures/alternate_solution/app.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的 app.json（注册积分明细页） |
| `verifier/fixtures/alternate_solution/mock/api.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的 mock：不同的合法流水种子，满足同一契约 |
| `verifier/fixtures/alternate_solution/pages/member-detail/member-detail.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的详情页逻辑（不同处理函数/data 属性名） |
| `verifier/fixtures/alternate_solution/pages/member-detail/member-detail.wxml` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的详情页模板（button 入口） |
| `verifier/fixtures/alternate_solution/pages/points-detail/points-detail.js` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的积分页逻辑（内联格式化、viewModel 结构） |
| `verifier/fixtures/alternate_solution/pages/points-detail/points-detail.json` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的积分页导航栏配置 |
| `verifier/fixtures/alternate_solution/pages/points-detail/points-detail.wxml` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的积分页模板（block/wx:else 结构） |
| `verifier/fixtures/alternate_solution/pages/points-detail/points-detail.wxss` | 原创编写（本交付物） | MIT | 允许 AI 模型训练与评测，允许改写加工 | 另一正确实现的积分页样式 |
