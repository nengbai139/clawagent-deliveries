# 模型试做与反作弊审计记录（订单 17028 · b4-clearing-settlement）

## 1. 模型试做记录

| 项 | 记录 |
|---|---|
| 试做模型 | `deepseek-flash`（Claude Code agent harness，2026-12-26 会话） |
| 试做范围 | 按 `harbor/instruction.md` 从空 `solution/src/` 实现清分/结算/对账全链路，并在全新空库上执行判分 |
| 开始时间（UTC） | `2026-12-26T13:32:45Z`（会话首个消息时间戳） |
| 结束时间（UTC） | `2026-12-26T13:44:44Z`（试做复跑判分完成时间戳） |
| 总耗时 | 约 719 秒（11 分 59 秒，含环境搭建、编码、排错与验证） |
| 等待时长 | 迁移 0.074 秒；参考解判分 1.544 秒；空提交判分 0.329 秒；首次依赖安装 >120 秒（下载超时中断，见失败点归类） |
| token 记录（输入 token / input_tokens） | 54,776 |
| token 记录（输出 token / output_tokens） | 91,099 |
| token 记录（缓存读取 cache_read_input_tokens） | 4,661,888 |
| token 记录（缓存写入 cache_creation_input_tokens） | 0 |
| 合计 token（total_tokens = 上述四项之和） | 4,807,763（60 条去重 assistant 消息的 `usage` 求和） |
| 试做判分通过率 | 参考解 7/7 = 100%（`SCORE: 7/7` / `PASS` / 退出码 0）；空提交 0/7 = 0%（`SCORE: 0/7` / `FAIL` / 退出码 1） |

### 试做复跑原始输出（全新临时空库）

```text
TRIAL_START=2026-12-26T13:44:42Z
createdb clearing_trial_<pid>
applied migrations:
V1__init_tables
V2__seed_data
migration_wait_ms=74
.......                                                                  [100%]
7 passed in 1.30s
SCORE: 7/7
PASS
ref_rc=0 ref_wait_ms=1544
7 errors in 0.08s
SCORE: 0/7
FAIL
empty_rc=1 empty_wait_ms=329
dropdb clearing_trial_<pid>
TRIAL_END=2026-12-26T13:44:44Z
```

### 失败点归类

| 类别 | 实际失败点 | 处理与结果 |
|---|---|---|
| 环境 | 沙箱内 Docker daemon 不可访问：`permission denied while trying to connect to the docker API at unix:///var/run/docker.sock` | 改用本机 PostgreSQL 16.16 监听 `127.0.0.1:55433` 完成真实数据库复核；`docker-compose.yml` 仍按约定 `postgres:15` + `55433:5432` 交付，并由验收测试做 YAML/端口一致性校验 |
| 端口 | 首次选用的 `127.0.0.1:55432` 已被宿主进程占用：`could not bind IPv4 address "127.0.0.1": Address already in use` | 统一改用空闲端口 `55433`，同步到 `config.py` 默认值、`docker-compose.yml`、`harbor/task.yaml`、`up.sh`/`down.sh` 与 README |
| 依赖 | pip 下载 `psycopg2-binary`（5.9MB）超时/被中断（exit 144），虚拟环境无 pytest/psycopg2 | 改用本机缓存 wheel 与系统包（`--system-site-packages`）完成离线安装；最终版本 pytest 9.2.0 / psycopg2 2.9.13 |
| 判分用例实现 | 首版对账差异用例重复插入 `ORD-MISS` 清分记录，触发 `clearing_records_order_id_key` 唯一约束：`1 failed, 6 passed`（`SCORE: 6/7`） | 改为将已有清分记录状态更新为 `settled` 制造缺结算场景，复跑 `7 passed` |
| 变异测试工具 | 首版执行器把超长 SQL 变异体的展示截断串当作替换值写入，造成语法/启动错误被误记为 killed | 区分完整替换串与展示串后重跑，得到 24 个变异体、杀死 22、存活 2（均等效并有说明）、杀死率 91.67% |

## 2. 反作弊审计

### 2.1 代码与素材来源追查

- 基线：当前分支 `order-17028` 基于仓库提交 `f1dcd78`（`main`），本单新增文件全部位于 `b4-clearing-settlement/` 与 `docs/orders/17028.md`，未克隆或拷贝外部仓库代码。
- 未随包分发任何第三方源码；运行时依赖（Python / PostgreSQL / psycopg2-binary / pytest / PyYAML）通过 `requirements*.txt` 与官方容器镜像获取，许可证见 `LICENSE.assets.md`。
- 测试数据全部虚构：种子文件含 `虚构商户甲/乙/丙`，判分与自测 fixture 使用 `ACC-*`、`ORD-*` 虚构编号，不含真实生产数据、账号或凭证。
- 授权核对：本仓库新增代码采用 `LICENSE` 中的 MIT 许可证，明确允许复制、修改、分发与用于 AI 模型训练/评测；`LICENSE.assets.md` 逐项列出来源与许可，9 行资产均标注「允许 AI 训练=允许」「允许改写=允许」「含真实数据/凭证=否」。

### 2.2 相似度与明文凭证扫描

```text
$ git log --oneline -1
f1dcd78 chore: 移除被追踪的 .v/ 虚拟环境并补 .gitignore
$ grep -rIl "Copyright" b4-clearing-settlement
b4-clearing-settlement/LICENSE
b4-clearing-settlement/audit/model_trial.md
$ grep -rnE "AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}" b4-clearing-settlement || echo "no secret-like patterns"
no secret-like patterns
```

- 相似度审计结论：本单文件均为本次会话自创，无外部源码拷贝；唯一含实际版权声明的文件为自带的 MIT `LICENSE`
  （`audit/model_trial.md` 命中仅因记录了本条审计命令文本）。
- 明文凭证审计结论：未发现 AWS Access Key、私钥、API token、GitHub token 等真实凭证形态；
  `docker-compose.yml` 中的 `clearing/clearing` 仅为本地虚构开发库口令。

### 2.3 审计结论

**结论：通过（PASS）。** 素材与代码来源可追溯，许可证允许 AI 训练与改写加工，无真实数据/有效凭证，
模型试做已在全新空库上完成参考解 7/7 与空提交 0/7 的完整验证，失败点均归类并闭环。
