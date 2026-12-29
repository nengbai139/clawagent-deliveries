# B5 需求变更 · 微信小程序 · 会籍详情页字段与缓存同步（#10740）

## 1. 任务说明

这是一个**实际可运行、可判分的微信小程序全栈需求变更题**。

初始项目位于 `workspace/`，是一个虚构的「会员中心」小程序：只有会籍详情页
`pages/member/member` 与权益说明页 `pages/privileges/privileges`，数据来自本地 mock
服务（由 `verifier/mock/wxMock.js` 模拟 `wx.request` / `wx.setStorageSync` /
`wx.navigateTo`），不依赖微信开发者工具、真实账号或外网接口。

### 需求变更 B5

产品要在会籍详情页支持新的会员等级 `platinum`（铂金会员），并同步升级详情页字段与本地缓存结构：

1. **会员等级与字段映射**
   - 等级枚举：`basic` / `silver` / `gold` / `platinum`。
   - 详情页 `page.data.member` 必须包含 7 个字段：
     `member_id`、`name`、`tier`、`tier_label`、`privileges`、`expired_at`、`renewal_count`。
   - 映射表：
     | tier | tier_label | privileges |
     |---|---|---|
     | `basic` | 普通会员 | `["积分兑换"]` |
     | `silver` | 银卡会员 | `["积分兑换", "生日礼遇"]` |
     | `gold` | 金卡会员 | `["积分兑换", "生日礼遇", "专属客服"]` |
     | `platinum` | 铂金会员 | `["积分兑换", "生日礼遇", "专属客服", "机场贵宾厅"]` |
   - 旧数据缺少 `renewal_count` 时回填 `0`；缺少 `tier_label` / `privileges` 时按 `tier` 回填。
   - 页面 WXML 必须展示 `tier_label`、`renewal_count` 与 `privileges`（同时保留姓名、等级、有效期）。

2. **缓存结构升级为 v2，并兼容迁移 v1**
   - 缓存键仍为 `member_detail_cache`。
   - v1 旧缓存（可能由旧版页面写入）：
     `{ version: 1, cached_at, expired_at, member: { member_id, name, tier, expired_at } }`
   - v2 新缓存：
     `{ version: 2, cached_at, expired_at, data: { member_id, name, tier, tier_label, privileges, expired_at, renewal_count } }`
   - 命中有效 v1 缓存时必须**就地迁移**为 v2（不回源请求），补齐新字段并写回缓存。
   - 缓存过期判定：`expired_at` 为缓存过期时间上界（毫秒）；`expired_at >= 当前时间` 判为未过期
     （**恰好相等不算过期**）；`expired_at < 当前时间` 或缺少 `expired_at` 时返回 `null` 触发回源。

3. **页面与接口联动**
   - 首次进入页面：命中有效缓存直接渲染；未命中则 `GET /api/members/{memberId}` 并写入 v2 缓存。
   - 升级：点击绑定 `bindtap="onUpgradeTap"` 的按钮（`data-tier` 传目标等级）或调用
     `handleTierUpgrade(targetTier)`，调用 `PUT /api/members/{memberId}/tier`，请求体 `{ tier }`，
     成功后页面字段、`renewal_count` 与 v2 缓存同步刷新。
   - 升级失败（网络失败或 HTTP 5xx）：页面必须**回滚**乐观更新，保留升级前的 `member` 与旧缓存，
     并展示错误文案 `升级失败，请稍后重试`。
   - 非法等级（不在枚举内）：不得发起升级请求，页面与缓存保持不变，错误文案 `不支持的会员等级`。

4. **回归要求（保留旧功能）**
   - 首次加载失败展示 `加载失败，请稍后重试`、会员不存在（404）展示 `会员不存在`，失败时不写缓存。
   - 点击「查看权益说明」仍通过 `wx.navigateTo` 跳转 `/pages/privileges/privileges?tier=<tier>`。
   - 首次回源后再次 `loadMember()` 仍能命中缓存，不再重复请求。

## 2. 初始 workspace（`workspace/`）

| 路径 | 说明 |
|---|---|
| `workspace/app.js` `app.json` `app.wxss` `sitemap.json` | 小程序入口与全局样式 |
| `workspace/pages/member/member.{js,wxml,wxss,json}` | 会籍详情页 v1 实现（只展示旧 4 字段、写 v1 缓存、升级失败不回滚） |
| `workspace/pages/privileges/privileges.{js,wxml,wxss,json}` | 权益说明页（回归用） |
| `workspace/services/memberService.js` | `getMember()` / `upgradeTier()`：校验等级枚举并封装 `wx.request` |
| `workspace/utils/storage.js` | `getCache()` / `setCache()`：读取缓存并校验 `expired_at` 边界 |
| `workspace/data/seed.js` | 虚构种子数据：`M1001`（gold, renewal 2）、`M1002`（basic, renewal 0）、`M1003`（silver, 缺 renewal_count） |

## 3. 参考解与 verifier

- `reference_solution/`：参考解（覆盖 `pages/member/member.js` 与 `member.wxml`）。
- `verifier/run.py`：判分入口，输出 `status` / `score` / `details[]`；默认 3 轮取中位数。
- `verifier/checks.py`：独立复核断言（12 条需求断言 + 3 条回归断言，含 `jsonschema` 强校验与 WXML 渲染交互断言）。
- `verifier/mock/wxMock.js`：`miniprogram-simulate` 未就绪时的同构运行时替身，模拟 `wx.navigateTo`、`wx.setStorageSync`、`wx.request`。
- `verifier/mutation.py`：6 个变异体（字段映射 / 缓存结构 / 缓存迁移 / 缓存刷新 / 失败回滚等）确认全部被杀。
- `verifier/alternative_solution/`：同构替代正确实现，确认 verifier 不依赖单一写法。
- `test/`：pytest 套件（页面交互、缓存迁移、回归与任务包契约）。

## 4. 环境与依赖

- Node.js 18+（实测 Node.js v26.13.1，npm 11.20.0）
- Python 3.10+（实测 Python 3.12.3，pytest 9.2.0，jsonschema 4.26.0）
- `npm install` 安装 `miniprogram-simulate` 1.x；`pip install -r requirements.txt` 安装 pytest 与 jsonschema。
- 全部数据为虚构种子数据，不包含真实生产数据、有效凭证、个人隐私或支付/手机号字段。

## 5. 启动与判分命令

在 `b5_weapp_requirement_change_10740/` 目录下执行：

```bash
npm install
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest test/ -v
.venv/bin/python verifier/run.py --submission workspace --json
.venv/bin/python verifier/run.py --submission reference_solution --json
```

也可以直接使用已安装 pytest 的环境执行 `pytest test/ -v` 与
`python verifier/run.py --submission workspace --json`、
`python verifier/run.py --submission reference_solution --json`。

判分口径：`workspace`（空提交/初始态）输出 `status=fail, score=0`；`reference_solution` 输出
`status=pass, score=100`；3 轮交互断言取中位数；`verifier/config.py` 支持环境变量
`B5_VERIFIER_ROUNDS` / `B5_VERIFIER_NOW` / `B5_VERIFIER_NODE` / `B5_VERIFIER_TIMEOUT_SECONDS`。

## 6. 提交要求（做题者）

只修改 `workspace/` 下的页面与工具文件，保留既有回归功能。完成后运行上面的
`pytest test/ -v` 与 `verifier/run.py --submission workspace --json` 自检：
`workspace` 的得分应达到 100。
