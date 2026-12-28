# 微信小程序 · 需求变更题：会员积分明细页

## 1. 背景

`workspace/` 是一个可离线运行的微信小程序「会员中心」，当前包含两个页面与一个本地 mock 数据层：

- `pages/member-list/member-list`：会员列表页（首页），展示 6 位虚构会员的姓名、等级、入会日期、积分；点击条目进入详情页。
- `pages/member-detail/member-detail`：会员详情页，按 `memberId` 展示姓名、会员编号、等级、手机号、入会日期、当前积分，并提供「返回列表」。
- `mock/api.js`：纯数据层，导出 `getMembers()`、`getMemberById(id)`，返回虚构种子数据；积分 `points` 为整数，允许负值（含 `0` 与负数用例）。

数据全部为虚构种子数据，无后端、无数据库、无网络请求、无真实账号或凭证。

## 2. 需求变更

在产品评审后，客户提出如下变更需求（原页面功能必须保留）：

1. **新增积分明细页**：路由为 `pages/points-detail/points-detail`，需在 `app.json` 的 `pages` 中注册，并补齐该页的 `.js/.json/.wxml/.wxss` 四个文件。
2. **数据联动**：在 `mock/api.js` 新增 `getPointRecords(memberId)`，返回该会员的积分流水数组；未知或缺失 `memberId` 返回 `[]`。每条流水结构：
   `{ id, time, type, delta, balance, remark }`，其中 `time` 为 `YYYY-MM-DD HH:mm`，`delta` 与 `balance` 为整数（允许负值）。
   数据一致性约束：流水按 `time` 倒序；`sum(delta) === member.points`；最新一条（倒序第一条）的 `balance === member.points`；相邻记录满足 `records[i].balance - records[i].delta === records[i+1].balance`。返回值必须是副本，调用方修改不得污染后续查询。
3. **详情页入口**：在会员详情页新增一个可点击入口，其文案包含「积分明细」；点击后跳转到积分明细页，并在 URL query 中携带当前会员的 `memberId`（例如 `/pages/points-detail/points-detail?memberId=M1001`）。
4. **积分明细页展示**：
   - 按 `memberId` 读取会员与流水；
   - 展示会员姓名，以及「当前积分」标签与紧随其后的格式化积分值；
   - 展示每条流水的 `time`、`type`、格式化后的 `delta` 与 `balance`、`remark`，顺序与接口返回一致（时间倒序）；
   - 格式化规则：正整数带 `+` 且千分位分隔（如 `+1,280`），负整数带 `-` 且千分位分隔（如 `-120`），`0` 显示 `0`；不得改变原始数值；
   - `memberId` 未知/缺失/为空时，渲染「未找到该会员」空态且不抛出异常、不展示任何会员数据；
   - 提供返回动作（如按钮「返回」），调用 `wx.navigateBack()`。
5. **回归要求**：会员列表页、会员详情页原有字段、列表到详情的跳转（携带 `memberId`）、返回动作保持原有行为不变；`getMembers()` 与 `getMemberById(id)` 的返回结构不变。
6. **性能口径**：首页渲染 P95 ≤ 500ms、详情页切到积分明细页 P95 ≤ 300ms，各取 5 轮中位数（默认阈值可通过环境变量覆盖，见 `verifier/lib/config.js`）。

实现方式不限于参考解的写法：不要求必须使用 `utils/points-format.js` 或同名函数/数据字段，但页面渲染结果、路由跳转、数据契约必须满足以上要求。

## 3. 初始 workspace

```text
workspace/
├── app.json
├── app.js
├── app.wxss
├── project.config.json
├── sitemap.json
├── mock/api.js
└── pages/
    ├── member-list/member-list.{js,json,wxml,wxss}
    └── member-detail/member-detail.{js,json,wxml,wxss}
```

初始状态下不含积分明细页，也不含 `getPointRecords`。

## 4. 启动方式

### 4.1 微信开发者工具（Stable 版）

1. 用微信开发者工具打开 `workspace/` 目录；
2. `project.config.json` 已配置测试号 `appid: touristappid`，无需真实 AppID、后端或数据库；
3. 编译后首页为会员列表，点击任一会员进入详情页。

### 4.2 无开发者工具时的 Node 兜底

`mock/api.js` 为 CommonJS 纯数据层，进入本题目录 `wx_requirement_change/` 后可直接用 Node 验证：

```bash
node -e "const api=require('./workspace/mock/api.js'); console.log(api.getMembers().length, api.getMemberById('M1003'))"
```

verifier 自带轻量小程序运行时（解析 `app.json` / `Page()` / WXML 数据绑定与 `wx.*` 导航 API），可在无微信开发者工具的 Linux 环境完整执行行为与性能检查。

## 5. 参考解

`reference_solution/` 是 overlay（覆盖到 `workspace/` 之上即得到完整实现）：

- `app.json`：新增 `pages/points-detail/points-detail` 路由；
- `mock/api.js`：保留原会员数据与 `getMembers/getMemberById`，新增 `getPointRecords(memberId)`（6 位会员共 16 条虚构流水，覆盖正/负/零积分与负余额）；
- `pages/points-detail/points-detail.{js,json,wxml,wxss}`：积分明细页；
- `pages/member-detail/member-detail.{js,wxml}`：保留原字段与返回动作，新增「查看积分明细」入口；
- `utils/points-format.js`：`formatPoints(points)` 符号 + 千分位格式化，非整数抛 `TypeError`，不改变原始数值。

## 6. 验收标准

1. **一道完整的「微信小程序·需求变更」题**：任务说明、初始 workspace、参考解、verifier 齐全。
2. **环境能独立启动并稳定复现**：`workspace/` 无需外部依赖即可启动并渲染会员列表、可进入详情。
3. **verifier 由工程师独立设计复核**：覆盖功能（字段/格式化/联动）、回归（既有页面与数据不变）、正确性校验，以及交互流程与性能口径。
4. **不完整实现与规避测试不通过；不同正确实现均通过**：verifier 对删减实现、断链导航、回归破坏、硬编码首位会员等变体判失败；对参考解与另一份结构不同的正确实现均判通过。
5. **附来源与授权说明**：`SOURCES.md` 覆盖全部交付文件，`LICENSE.md` 明确 MIT 许可、虚构数据与训练/改写授权。

## 7. 运行 verifier

```bash
cd wx_requirement_change/verifier
bash run.sh
# 或验证指定候选实现（overlay 目录）：
node checks/functional_check.js ../reference_solution
node checks/regression_check.js ../reference_solution
node checks/behavior_check.js ../reference_solution
```

退出码 0 表示全部检查通过；输出中每个检查项均以 `模块名::函数名 — 明细` 形式逐条列出。
