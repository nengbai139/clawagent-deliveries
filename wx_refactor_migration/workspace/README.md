# workspace（初始状态 · 故障基线）

这是待重构的微信小程序初始工程：

- `legacy/pages/member_list.js` + `legacy/pages/member_list.wxml`：旧版成员列表页，直接调用旧数据层，全量渲染、无分页。
- `legacy/utils/api.js`：旧版数据访问层，`getMembers()` 忽略分页参数；`addMember()` 不校验 `memberCode` 唯一约束；`deleteMember()` 硬删除。
- `data/members.json`：12 条虚构种子数据（`memberCode`/`name`/`level`/`status`/`createdAt`/`updatedAt`）。

复现故障基线（在 `wx_refactor_migration/` 目录执行）：

```bash
node verifier/run.js --baseline
node scripts/launch.js --app workspace
```
