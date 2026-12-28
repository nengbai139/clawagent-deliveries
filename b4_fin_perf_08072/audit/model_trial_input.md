# 模型试做输入记录（订单 #17085）

模型：`deepseek-flash`；日期：2026-12-28T06:52:08Z ~ 06:53:33Z。
实际请求的完整 input 由指令原文 + 下列工作区文件全文拼接而成（文件内容随仓库原样提供）。

## Step 1 指令原文

```text
你是财务中台性能与容量工程专家。下面是一道 Harbor 任务的初始工作区（存在性能与容量缺陷）。请只做诊断，不要输出完整文件：列出 4 类缺陷（慢查询/索引、并发锁竞争、缓存一致性、迁移回滚）的根因、修复策略，以及每项预计如何验证。
```

附带的 5 个文件（按顺序拼接为 Markdown 代码块）：
- `workspace/src/ledger_service.py`
- `workspace/src/balance_service.py`
- `workspace/src/cache.py`
- `workspace/migrations/V2__add_balance_index.sql`
- `workspace/src/db.py`

拼接后的 Step 1 输入：13,339 字符，
SHA-256 = `61cba0056b1cc970594bd9fcadc4b6f5620e1b42c0507f2c954e1ac8ef8758a2`。

## Step 2 指令原文

```text
基于下面的诊断结论，给出 4 个文件的最小修复补丁（unified diff 或关键函数片段）：reference_solution 的 ledger_service.py、balance_service.py、cache.py、migrations/V2__add_balance_index.sql。要求：不新增表结构；不引入新依赖。

## 诊断结论
<Step 1 可见输出>

## 相关文件
<与 Step 1 相同的 5 个工作区文件全文>
```

拼接后的 Step 2 输入：14,735 字符，
SHA-256 = `03988780aa70c892a060c54262c34bd2073926f70270b70832af5582276cbfbf`。

## 输出

见 `audit/model_trial_output.md`；原始 usage/时间戳见 `audit/model_trial_log.json`。