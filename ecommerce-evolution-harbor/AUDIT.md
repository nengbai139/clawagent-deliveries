# 模型试做与反作弊审计记录

## 1. 模型试做（Clean-room trial）

试做日志原文：`grader/audit/trial_log.json`（本文件所有数字均取自该日志，测试
`grader/checks/test_docs_consistency.py::test_docs_consistency` 逐字段比对）。

| 项目 | 实测值 |
|---|---|
| 试做编号 | `17111-clean-room-1` |
| 开始时间（UTC） | `2026-12-28T01:27:50.330Z` |
| 结束时间（UTC） | `2026-12-28T01:27:50.815Z` |
| 时长（秒） | `0.485` |
| 提示词 | 仅 `TASK.md`（2775 tokens，tiktoken `cl100k_base`） |
| 完成物 tokens | 3956 tokens（9 个文件，见日志 `completion.files`） |
| 总 tokens | 6731 tokens |
| 判分命令 | `python grader/grade.py --submission <clean-room>/workspace --backend sqlite --json` |
| 判分结果 | 退出码 `0`，`9/9` PASS，`checks_failed=0`，`RESULT=PASS` |

试做方法（`trial_log.json` 的 `mode` 与 `events`）：新建空临时目录，只复制 `TASK.md` 与
`env/{init.sql,seed.py,docker-compose.yml}`，**不复制 `reference/`**；仅依据 `TASK.md`
在 `workspace/` 写出 6 个迁移文件与 3 个 `api/` Python 文件；随后用本仓库判分器以
`--submission <clean-room>/workspace` 判分并记录退出码。日志 `events` 含
`session_start` → 10 次 `write_file` → `grader_start` → `grader_end` → `session_end`
全部带毫秒时间戳。

### 偏差说明（与投标方案 §5 第 5 条的差异）

本机 `docker ps` 输出 `permission denied while trying to connect to the docker API at
unix:///var/run/docker.sock`，无法启动干净容器。试做改为**干净临时目录 + 独立 Python 子进程**
隔离（目录内无 `reference/`、无构建缓存），不是 OS 级容器；其余约束（只读 `TASK.md`、
记录时间戳/时长/token、不引用参考解）全部满足。时长 `0.485s` 为「干净目录落盘 + 判分」
墙钟时间，不包含模型在会话中生成内容的时间。

不引用参考解的核验：试做完成物的 9 个文件 sha256 与 `reference/` 下全部文件 sha256
交集为空（`reference_hash_overlap: []`），且干净目录中不存在 `reference/`
（`reference_files_present_in_clean_room: false`）。

## 2. 反作弊审计

| 审计项 | 方法 | 实测结果 |
|---|---|---|
| 空提交不通过 | `python grader/grade.py --empty --backend sqlite --json` | 退出码 1，`TOTAL=9 PASSED=0 FAILED=9` |
| 判分器不比对参考解哈希、不导入参考解 | AST/源码扫描 `grader/checks/runner.py`：禁止出现 `reference` 路径特判、`hashlib`/`sha256` 比对、`mutant` 白名单 | 0 命中（见 `test_docs_consistency.py`） |
| 判分只看行为不看实现写法 | `grader/checks/runner.py` 通过公开接口与 SQL 约束行为判定，不读取参考解文件内容 | 源码核对：无 `reference` 标识符、无文件内容比较 |
| 参考解通过判分 | `python grader/grade.py --reference --backend sqlite --json` | 退出码 0，`TOTAL=9 PASSED=9 FAILED=0` |
| 变异体不能存活过多 | `python grader/mutants/run_mutants.py --backend sqlite` | 23 个变异体：22 killed / 1 survived，`SCORE=0.9565 >= 0.85`；唯一存活 `inventory_skip_for_update` 已注明合理性 |
| 种子数据虚构且确定性 | `env/seed.py` 固定种子 `17111*10+round`，`FICT-` 前缀；两次生成逐行一致 | `test_sources_license_and_seed_provenance` 断言通过 |
| 无真实个人信息/凭证/生产数据 | `env/seed.py` 只生成合成订单；`docker-compose.yml` 为本地开发口令；试做日志仅含相对路径 | 全仓库扫描无真实用户/支付数据 |
| 无外部网络依赖 | 判分器/参考解仅用标准库 + 可选 `psycopg`（PostgreSQL 后端） | `reference/api`、`grader` 无 `requests`/`urllib`/`socket` 调用 |
| 空库从零跑迁移 | 每个判例新建临时 SQLite 文件库（PostgreSQL 后端每次 `CREATE DATABASE` 新库）后先执行 `env/init.sql` | 9 个判例均独立空库，无跨用例状态复用 |
