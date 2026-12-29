# 来源与授权清单（SOURCES）

本任务包全部文件来源可追溯：除运行时通过包管理器安装的第三方依赖外，均为本次交付原创编写的
虚构示例；不包含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。授权见 `LICENSE.md`
（MIT，允许改写、再分发、AI 模型训练与评测）。

| 文件 | 来源 | 说明 / 许可证 |
|---|---|---|
| `TASK.md` | 本次原创 | 任务说明、需求变更与判分命令；MIT |
| `SOURCES.md` | 本次原创 | 本来源清单；MIT |
| `LICENSE.md` | 本次原创 | MIT 许可证与训练/评测授权说明；MIT |
| `package.json` | 本次原创 | Node 依赖声明（`miniprogram-simulate` 1.x）；MIT |
| `package-lock.json` | npm 生成 | 依赖锁定文件，由 `npm install` 生成；MIT |
| `requirements.txt` | 本次原创 | Python 测试依赖（pytest、jsonschema）；MIT |
| `pytest.ini` | 本次原创 | pytest 配置；MIT |
| `.gitignore` | 本次原创 | 忽略本地依赖/缓存；MIT |
| `workspace/app.js` | 本次原创 | 小程序入口；MIT |
| `workspace/app.json` | 本次原创 | 小程序页面注册；MIT |
| `workspace/app.wxss` | 本次原创 | 全局样式；MIT |
| `workspace/sitemap.json` | 本次原创 | 小程序 sitemap 配置；MIT |
| `workspace/pages/member/member.js` | 本次原创 | 初始 v1 会籍详情页逻辑（需求变更前基线）；MIT |
| `workspace/pages/member/member.wxml` | 本次原创 | 初始 v1 页面模板；MIT |
| `workspace/pages/member/member.wxss` | 本次原创 | 页面样式；MIT |
| `workspace/pages/member/member.json` | 本次原创 | 页面配置；MIT |
| `workspace/pages/privileges/privileges.js` | 本次原创 | 权益说明页逻辑（回归用）；MIT |
| `workspace/pages/privileges/privileges.wxml` | 本次原创 | 权益说明页模板；MIT |
| `workspace/pages/privileges/privileges.wxss` | 本次原创 | 权益说明页样式；MIT |
| `workspace/pages/privileges/privileges.json` | 本次原创 | 权益说明页配置；MIT |
| `workspace/services/memberService.js` | 本次原创 | 会员接口封装（`getMember` / `upgradeTier`）；MIT |
| `workspace/utils/storage.js` | 本次原创 | 本地缓存读写与 `expired_at` 边界判断；MIT |
| `workspace/data/seed.js` | 本次原创 | 虚构种子数据（M1001/M1002/M1003）；MIT |
| `reference_solution/pages/member/member.js` | 本次原创 | 参考解页面逻辑（字段映射、缓存迁移、失败回滚）；MIT |
| `reference_solution/pages/member/member.wxml` | 本次原创 | 参考解页面模板（展示新字段与权益列表）；MIT |
| `verifier/__init__.py` | 本次原创 | verifier 包标识；MIT |
| `verifier/run.py` | 本次原创 | 判分入口（3 轮中位数、status/score/details）；MIT |
| `verifier/checks.py` | 本次原创 | 12 条需求断言 + 3 条回归断言 + jsonschema 强校验；MIT |
| `verifier/config.py` | 本次原创 | 环境变量配置载体（轮数/时钟/Node/超时）；MIT |
| `verifier/mutation.py` | 本次原创 | 6 个变异体注入与杀死检查；MIT |
| `verifier/mock/wxMock.js` | 本次原创 | 同构小程序运行时替身（模拟 `wx.navigateTo` / `wx.setStorageSync` / `wx.request` 与 mock 服务端）；MIT |
| `verifier/alternative_solution/pages/member/member.js` | 本次原创 | 同构替代正确实现（async/await + switch 映射）；MIT |
| `verifier/alternative_solution/pages/member/member.wxml` | 本次原创 | 同构替代正确实现模板；MIT |
| `test/conftest.py` | 本次原创 | pytest fixtures（默认参考解，可用 `B5_SUBMISSION` 切换）；MIT |
| `test/_harness.py` | 本次原创 | 测试调用 verifier 断言的薄封装；MIT |
| `test/test_member_page.py` | 本次原创 | 页面字段、升级联动、回滚与非法等级测试；MIT |
| `test/test_cache.py` | 本次原创 | 缓存 v2 结构、命中、v1 迁移与过期边界测试；MIT |
| `test/test_regression.py` | 本次原创 | 回归、任务包完整性、稳定性、变异与配置/授权测试；MIT |

## 虚构数据声明

`workspace/data/seed.js`、`verifier/mock/wxMock.js` 及 `test/` 中的所有会员编号、姓名、等级、
权益、时间戳均为虚构，不含任何真实生产数据、有效凭证、个人隐私或支付/手机号字段。
