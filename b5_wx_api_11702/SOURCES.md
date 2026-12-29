# 来源与授权说明

所有代码与数据均为本题自写虚构内容，不含真实生产数据、真实 openid、有效凭证或第三方受版权保护的代码。
运行时使用的 `wx.request`、`Page`、`App`、`wx.navigateTo` 等为微信小程序公开框架 API，未复制任何第三方库源码。

| 文件/目录 | 来源 | 许可证/授权 |
|---|---|---|
| `TASK.md` | 本题自写任务说明 | MIT（见 `LICENSE.md`） |
| `SOURCES.md`、`LICENSE.md` | 本题自写 | MIT |
| `pytest.ini`、`requirements.txt` | 本题自写配置 | MIT |
| `workspace/migrations/V1__init.sql` | 自写 DDL + 虚构种子数据（openid-demo-001..007） | MIT |
| `workspace/server/init_db.sql` | 自写 DDL + 虚构种子数据 | MIT |
| `workspace/server/app.py` | 自写 FastAPI 入口与本地令牌路由 | MIT |
| `workspace/server/db.py` | 自写 SQLite 访问层与迁移执行器 | MIT |
| `workspace/server/auth.py` | 自写 HMAC-SHA256 本地令牌签发/解析（标准库） | MIT |
| `workspace/server/member_api.py` | 自写初始缺陷实现 | MIT |
| `workspace/miniprogram/app.js`、`app.json` | 自写页面骨架 | MIT |
| `workspace/miniprogram/utils/request.js` | 自写 wx.request 封装（含缺陷） | MIT |
| `workspace/miniprogram/pages/member/member.js`、`member.wxml`、`member.wxss` | 自写会员查询入口页 | MIT |
| `workspace/miniprogram/pages/level/level.js`、`level.wxml`、`level.wxss` | 自写等级列表页 | MIT |
| `reference_solution/migrations/V2__idempotency_keys.sql` | 自写幂等键表迁移 | MIT |
| `reference_solution/server/auth.py` | 自写令牌校验参考解 | MIT |
| `reference_solution/server/member_api.py` | 自写接口参考解 | MIT |
| `reference_solution/miniprogram/pages/member/member.js` | 自写跳转修复参考解 | MIT |
| `reference_solution/miniprogram/utils/request.js` | 自写鉴权请求头参考解 | MIT |
| `verifier/mock_client.py` | 自写 HTTP 客户端、服务进程管理与页面模拟 | MIT |
| `verifier/checks.py` | 自写 7 条检查与变异测试 | MIT |
| `verifier/run.py` | 自写汇总评分入口 | MIT |
| `verifier/conftest.py`、`verifier/__init__.py` | 自写 pytest 夹具 | MIT |
| `test/api_test.py` | 自写接口/回归/配置测试 | MIT |
| `test/ui_bridge_test.py` | 自写页面联调测试 | MIT |
| `test/mutation_test.py` | 自写评分区分度/变异测试 | MIT |
| `test/conftest.py`、`test/__init__.py` | 自写测试夹具 | MIT |

种子数据全部虚构：`openid-demo-001..007` 及其等级/积分均为演示用随机设定，不对应任何真实用户。
