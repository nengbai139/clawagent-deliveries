# 任务说明 · B5 重构迁移：微信小程序「成员列表」分页与数据一致性重构

## 1. 场景背景

这是一个虚构的微信小程序会员管理场景（数据全部为虚构种子，不涉及真实用户/支付/凭证）。
现有 `workspace/` 中的旧版成员列表存在典型耦合与数据完整性问题：

- 页面 `workspace/legacy/pages/member_list.js` 直接 `require('../utils/api')`，一次全量拉取并渲染所有成员；
- 旧数据层 `workspace/legacy/utils/api.js` 的 `getMembers()` 忽略 `page/pageSize`，`addMember()` 不校验
  `memberCode` 唯一约束，`deleteMember()` 是硬删除，也没有并发写锁；
- 种子数据 `workspace/data/members.json` 共 12 条，字段：
  `memberCode` / `name` / `level` / `status` / `createdAt` / `updatedAt`。

你的任务是在 `workspace/`（或新目录）完成一次**重构迁移**：把页面改链到新的服务层，
补齐分页、唯一约束、软删除、行锁/事务边界与可逆迁移脚本，并保留旧版故障基线可复现。

## 2. 初始 workspace 与故障复现

```text
workspace/
├── app.json
├── project.config.json          # 微信开发者工具可导入（compileType=miniprogram，libVersion=3.5.0）
├── app.js
├── data/members.json            # 12 条虚构种子数据
└── legacy/
    ├── utils/api.js             # 全量/无唯一约束/硬删除/无锁
    └── pages/member_list.{js,wxml}
```

在 `wx_refactor_migration/` 目录下复现故障基线（零外部依赖，只需 Node.js 18+）：

```bash
node verifier/run.js --baseline
node scripts/launch.js --app workspace
```

也可用微信开发者工具 Stable 打开 `workspace/project.config.json` 预览旧版页面。
基线预期：`member_list.onLoad` 一次渲染 12 条；重复 `memberCode` 可写入多条；删除为硬删除。

## 3. 目标契约

重构后页面/服务/迁移需满足以下公开契约（`reference_solution/` 是其中一种正确实现）：

### 3.1 服务层 `services/memberService.js`

导出函数：`bindStore(store)`、`getMembers(options)`、`createMember(input)`、`removeMember(memberCode)`。

- `bindStore(store)`：绑定由运行环境注入的 Store（verifier 会注入受控 Store）。
- `getMembers({page, pageSize})` 返回 `{list, total, page, pageSize}`：
  - 默认 `page=1`、`pageSize=10`，`pageSize` 上限 100；
  - 非法/小于 1 的 `page` 降级为 1，非法/小于 1 的 `pageSize` 降级为 10（例如 `page=0` ⇒ `page=1`）；
  - `pageSize=1` 是合法边界；
  - `total` 为未删除成员总数，`list` 为当前页；越界页返回空 `list` 且保留 `total`；
  - 已软删除成员不出现在任何页。
- `createMember({memberCode, name, level, status?})`：
  - `memberCode` 重复时**抛错**，错误对象 `error.code === 'DUPLICATE_CODE'`；
  - 同一 `memberCode` 并发新增时，**仅一条成功**，其余抛 `DUPLICATE_CODE`；
  - 同一 `memberCode` 的写操作需通过行锁/互斥锁串行化（Store 会记录并发重叠次数）。
- `removeMember(memberCode)`：软删除，把原始行 `status` 更新为 `'deleted'` 并写入非空 `deletedAt`，
  行仍保留在 Store 中；返回 `{memberCode, removed: true}`，重复删除返回 `removed: false`。
- 不调用 `legacy/utils/api`，不发起网络请求。

### 3.2 迁移脚本 `migrations/up.js` / `migrations/down.js`

导出 `{ up }` 与 `{ down }`（异步；`up(store, seed)`）。

- `up`：在空白 Store 上建立 `memberCode` 唯一索引、`deletedAt` 列、行锁与软删除标记，并写入种子数据；
  重复执行幂等（不重复插入、不报错）。
- `down`：回滚 schema（删除唯一索引、`deletedAt` 列、行锁与软删除标记）并清空迁移数据，数据不残留；
  重复执行幂等；`down` 后再次 `up` 可恢复。

### 3.3 Store 接口（由 verifier/运行时注入）

```js
store.schema // { uniqueIndexes: string[], columns: string[], rowLock: boolean, softDelete: boolean }
await store.findAll() / store.findOne(memberCode)
await store.insert(row)     // 唯一索引冲突会抛 error.code='UNIQUE_VIOLATION'
await store.update(memberCode, patch) / store.remove(memberCode) / store.clear()
await store.createUniqueIndex(field) / dropUniqueIndex(field)
await store.addColumn(name) / dropColumn(name)
await store.enableRowLock() / disableRowLock()
await store.enableSoftDelete() / disableSoftDelete()
```

### 3.4 页面 `pages/member_list.js` + `pages/member_list.wxml`

- 页面只通过 `memberService` 获取数据，不直接引用旧 `legacy/utils/api`。
- `data` 至少包含 `list`、`total`、`page`、`pageSize`；
- `onLoad(options)` 支持 `options.pageSize`（缺省 10），首屏只渲染当前页；
- 提供 `nextPage()`、`prevPage()`、`onReachBottom()`、`onPullDownRefresh()`、`onAdd(event)`、`onRemove(event)` 交互；
- 列表换页不重叠，删除后刷新且总数递减。

## 4. 验收判据

1. `functional`：分页字段口径、`page=0`/`pageSize=1` 边界、新增唯一约束、软删除与幂等。
2. `regression`：页面已改链 `memberService`、分页不回归旧接口全量拉取、页面交互（翻页/下拉/删除）正确。
3. `migration`：空库 `up` 建表建索引并幂等、`down` 可逆且数据不残留。
4. `concurrency`：并发同 `memberCode` 仅 1 条成功且写操作串行（`maxConcurrentMutations=1`），
   不同编号并发全部成功，并满足性能预算（默认块耗时 ≤ 5000ms，`getMembers` 平均 ≤ 250ms）。

## 5. 运行与复现

环境：Node.js 18+（本交付实测 Node v26.13.1），零 npm 运行时依赖；微信开发者工具 Stable 可选。

```bash
cd wx_refactor_migration
node verifier/run.js                       # 校验 reference_solution，全绿退出码 0
node verifier/run.js --solution workspace  # 校验你在 workspace 中的重构实现
node verifier/run.js --fixture incomplete  # 不完整实现 ⇒ 退出码非 0
node verifier/run.js --fixture evasive     # 规避实现 ⇒ 退出码非 0
node verifier/run.js --fixture alt_correct # 不同正确实现 ⇒ 退出码 0
node verifier/run.js --baseline            # 旧版故障基线可复现
```

阈值与并发参数集中在 `verifier/lib/config.js`，可用环境变量覆盖，例如
`VERIFIER_CONCURRENCY_WORKERS=5 node verifier/run.js`；不设变量即恢复默认值。

## 6. 数据与合规

- 所有成员数据为虚构样例（`data/members.json` 中姓名均标注「虚构」），可重新生成、可逐项比对。
- 不使用真实账号、密钥、支付或云端服务；verifier 禁止任何网络请求。
- 来源与许可证见 `SOURCES.md` 与 `LICENSE.md`。
