# wx_refactor_migration

「B5 重构迁移·微信小程序·成员列表」完整题目包：

- 任务说明：`TASK.md`
- 初始 workspace（故障基线）：`workspace/`
- 参考解：`reference_solution/`
- 验证器：`verifier/`（`node verifier/run.js`）
- 来源与授权：`SOURCES.md`、`LICENSE.md`

快速验证（Node.js 18+，零外部依赖）：

```bash
node verifier/run.js
node verifier/run.js --fixture incomplete
node verifier/run.js --fixture evasive
node verifier/run.js --fixture alt_correct
node verifier/run.js --baseline
```
