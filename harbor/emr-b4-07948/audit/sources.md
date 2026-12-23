# 来源与授权说明（B4 医疗 EMR 故障诊断与恢复 · 任务 #07948）

## 1. 自写部分声明

`harbor/emr-b4-07948/` 下除第三方依赖外的全部内容——包括任务说明 `README.md`、
`docker-compose.yml`、`Dockerfile`、`db/migrations/*.sql`、`scripts/*.py`、
`tests/test_grader.py`、`tests/test_deliverables.py`、`tests/mutation_report.md`、
`docs/milestones.md`、`audit/*.md`——**均为原创，可授权模型训练与评测并允许改写加工**。
未拷贝任何开源实现后删规格，也未使用无权对外交付的第三方素材。

## 2. 第三方组件与许可证

| 组件 | 版本/镜像 | 来源 URL | 许可证全名 | 用途 |
|---|---|---|---|---|
| Python | 3.11（Docker）/ 3.12.3（本地验证） | https://www.python.org/ | Python Software Foundation License Version 2 | 运行时 |
| pytest | 9.2.0 | https://docs.pytest.org/ | MIT License | 判分测试与变异测试执行器 |
| psycopg | 3.3.10（`psycopg[binary]`） | https://www.psycopg.org/psycopg3/ | GNU Lesser General Public License v3.0 | PostgreSQL 驱动 |
| PostgreSQL | 14（`postgres:14-alpine`）/ 16.16（本地验证） | https://www.postgresql.org/ | PostgreSQL License | 任务数据库 |
| postgres 官方镜像 | `postgres:14-alpine` | https://hub.docker.com/_/postgres | PostgreSQL License（镜像内 Alpine 组件为 MIT License 等适用许可证） | Docker 环境数据库容器 |
| Docker Engine / Compose | Compose v2（语法兼容） | https://docs.docker.com/compose/ | Apache License 2.0 | 容器编排（可选路径） |

说明：第三方组件仅以依赖/运行时形式使用，未修改其源码，也未将其代码打包进交付源码。
评测与训练使用本仓库自写的脚本、SQL 迁移与测试即可复现，不需要第三方账号或密钥。

## 3. 数据虚构与脱敏声明

- 全部样例数据由 `scripts/seed_data.py` 确定性生成：12 名 `虚构患者01`～`虚构患者12`、
  16 条就诊、20 条诊断、18 条处方；姓名、电话（`1380000NNNN` 占位）、诊断描述均为虚构。
- 故障注入数据（重复病历号、悬挂外键行、未提交导入事务）同样由 `scripts/fault_inject.py`
  与 `scripts/lock_holder.py` 构造，不来自任何真实医院、真实患者或生产数据库。
- **不含真实生产数据、个人隐私（PII）、有效凭证或密钥**；`docker-compose.yml` 中的
  `emr_local_only` 仅为本地一次性容器口令，不是有效生产凭证。
- 未对真实数据做“脱敏改写”，而是从零虚构生成，因此不存在可被还原的个人身份信息。

## 4. 合规结论

- 素材/代码来源可追溯：自写 + 上表第三方依赖，均附来源 URL 与许可证全名。
- 授权范围覆盖 AI 模型训练与评测，并允许改写加工。
- 无侵权风险、无隐私泄露、无有效凭证。
