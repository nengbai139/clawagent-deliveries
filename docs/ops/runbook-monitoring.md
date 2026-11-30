# 运维手册 · 监控章节

> 章节编号：OPS-04　　版本：1.0.0（2026-11-29）　　适用版本：会员空间平台一期
> 配套文档：[/metrics 指标暴露规范](metrics-spec.md)　｜　资产目录：`ops/monitoring/`

---

## 0. 本章要解决什么

上线后的运维要能在**一个界面里回答四个问题**：

1. 主机/容器是不是健康（CPU、内存、磁盘、inode、网络）？
2. 中间件是不是健康（PostgreSQL 连接/慢查询/复制延迟/膨胀/容量，Redis 内存/命中/阻塞，队列积压）？
3. 应用是不是健康（请求量、P50/P95/P99、4xx/5xx 比例、Top10 慢接口、异步任务成功率与耗时）？
4. 业务是不是正常（登录、活动报名、商机状态变更、AI 工具调用与复核队列、小程序前端报错）？

本章交付**四层指标清单**（§4）+ **4 个可导入的监控面板**（§6）+ 采集与告警落地方式（§3、§7、§9）。

---

## 1. 总体架构（全部自托管）

```mermaid
flowchart LR
    subgraph HOST["客户自有云账号 / 私有化部署主机"]
        subgraph APP["会员空间平台（FastAPI 服务）"]
            IAM["iam<br/>数据中台/CRM"]
            KB["knowledge<br/>知识库/SOP"]
            OPP["opportunity<br/>资源对接/商机"]
            WB["workbench<br/>招商工作台"]
            CP["cockpit<br/>管理驾驶舱"]
        end
        PG[("PostgreSQL 16<br/>pgvector")]
        RD[("Redis")]
        MQ["消息队列<br/>Redis List"]
        PROM["Prometheus<br/>:9090"]
        GRAF["Grafana<br/>:3000"]
        NE["node-exporter<br/>:9100"]
        PGE["postgres-exporter<br/>:9187"]
        RDE["redis-exporter<br/>:9121"]
    end

    IAM -->|"/metrics"| PROM
    KB -->|"/metrics"| PROM
    OPP -->|"/metrics"| PROM
    WB -->|"/metrics"| PROM
    CP -->|"/metrics"| PROM
    PROM --> GRAF
    NE --> PROM
    PGE --> PROM
    RDE --> PROM
    PG --> PGE
    RD --> RDE
    APP --> PG
    APP --> RD
    APP --> MQ
```

**合规要点（对应验收标准 4）**

* 采集组件只有 5 个，**全部是开源镜像**：`prom/prometheus`、`grafana/grafana`、
  `prom/node-exporter`、`prometheuscommunity/postgres-exporter`、`oliver006/redis_exporter`；
* Prometheus 配置里**没有** `remote_write`、**没有** `alerting`（无 Alertmanager、
  无邮件、无 webhook）⇒ **不存在任何把指标数据发往境外 / 第三方托管监控服务的环节**；
* Grafana 只配置了一个数据源：本机 Prometheus（`ops/monitoring/grafana/provisioning/datasources/prometheus.yaml`）；
* 全部端口只绑定 `127.0.0.1`（需要远程访问时走客户自有 VPN / 堡垒机）。

---

## 2. 采集组件清单

| 组件 | 镜像（开源） | 采集内容 | 端口 | 部署文件 |
|---|---|---|---|---|
| Prometheus | `prom/prometheus:v2.53.1` | 抓取与存储全部指标（30d 保留） | 19090（容器内 9090） | `ops/monitoring/docker-compose.yml` |
| Grafana | `grafana/grafana:11.1.0` | 4 个看板的展示与告警 | 13000（容器内 3000） | 同上 + `grafana/provisioning/` |
| node-exporter | `prom/node-exporter:v1.8.2` | 主机 CPU / 内存 / 磁盘 / inode / 网络 / 负载 | 9100 | 同上 |
| postgres-exporter | `prometheuscommunity/postgres-exporter:v0.15.0` | 连接数 / 慢查询 / 复制延迟 / 表膨胀 / 库大小 | 9187 | 同上 + `prometheus/custom-queries/postgres.yaml` |
| redis-exporter | `oliver006/redis_exporter:v1.58.0` | Redis 内存 / 命中率 / 阻塞客户端 | 9121 | 同上 |
| 应用侧 `/metrics` | 本仓 `app/ops/`（零第三方依赖） | 请求量 / 时延 / 错误比例 / 异步任务 / 业务指标 / 队列积压 | 8000 | `app/ops/metrics.py`、`app/ops/instrumentation.py` |

> 镜像只是从镜像仓库**拉取二进制**；运行期的**数据**（指标、业务数据）全部留在客户自有云账号内。

---

## 3. 抓取与暴露

* 应用侧：`GET /metrics`（`app/ops/routes.py`），格式为 Prometheus exposition v0.0.4；
  命名与标签规范见 [metrics-spec.md](metrics-spec.md)，**禁止把用户 ID、手机号等个人信息作为标签**（代码级硬约束）。
* 抓取配置：`ops/monitoring/prometheus/prometheus.yml`
  * `job_name: node` → 基础设施层
  * `job_name: postgres` / `job_name: redis` → 中间件层
  * `job_name: msp-app` → 应用层 + 业务层（应用 `/metrics`）
* 采集间隔 30s，超时 10s；无远程写入、无外部告警接收端。

---

## 4. 四层指标清单

> 下表由 `ops/monitoring/metric_catalog.json` 渲染（`python3 scripts/render_metric_catalog.py`）
> ⇒ **清单是「文档 / 看板 / 代码」的唯一事实来源**；每个指标都写明
> **名称、含义、采集方式、单位、正常范围**。

<!-- BEGIN CATALOG TABLE -->

### ① 基础设施

| 指标 | 含义 | 采集方式 | 单位 | 正常范围 |
|---|---|---|---|---|
| `node_cpu_seconds_total` | 主机各核的 CPU 累计占用秒数（差分成使用率） | node_exporter 读取 /proc/stat，Prometheus 用 5m rate 换算成使用率 | 比例 0~1（换算后为百分比） | ≤ 0.70；连续 10 分钟 > 0.85 告警 |
| `node_memory_MemAvailable_bytes` | 主机可用内存字节数（不使用 swap 也能分配的内存） | node_exporter 读取 /proc/meminfo，与 MemTotal 相除得使用率 | 字节（换算后为比例） | 使用率 ≤ 0.85；连续 10 分钟 > 0.90 告警 |
| `node_filesystem_avail_bytes` | 各挂载点可用磁盘空间 | node_exporter 读取 statfs；与 node_filesystem_size_bytes 相除得使用率 | 字节（换算后为比例） | 使用率 ≤ 0.80；数据盘 > 0.85 告警 |
| `node_filesystem_files_free` | 各挂载点剩余 inode 数（还能创建多少文件） | node_exporter 读取 statfs；与 node_filesystem_files 相除得使用率 | 个（换算后为比例） | 使用率 ≤ 0.80；> 0.90 告警（小文件多时先于磁盘满告警） |
| `node_network_receive_bytes_total` | 网卡累计入向字节数（差分成入向速率） | node_exporter 读取 /proc/net/dev，Prometheus 用 5m rate 换算 | 字节/秒（换算后） | 常态 < 100 Mbps；持续 > 500 Mbps 需排查批量同步/备份 |
| `node_load1` | 1 分钟平均负载（运行队列 + 不可中断进程数） | node_exporter 读取 /proc/loadavg | 无量纲 | ≤ CPU 核数；load1 持续 > 核数说明算力吃紧 |

### ② 中间件

| 指标 | 含义 | 采集方式 | 单位 | 正常范围 |
|---|---|---|---|---|
| `pg_stat_activity_count` | PostgreSQL 当前活动连接数 | postgres_exporter 自定义查询 pg_stat_activity | 个 | ≤ 连接池上限的 80%；≥ max_connections 的 90% 告警 |
| `pg_slow_queries_total` | 累计慢查询数（单次执行时长超过阈值的语句，阈值 500ms） | postgres_exporter 自定义查询 pg_stat_statements（需 CREATE EXTENSION pg_stat_statements） | 条（用 increase/rate 换算） | 近 5 分钟 ≤ 20 条；持续 > 100 条/5min 告警 |
| `pg_replication_lag_seconds` | 流复制副本落后主库的秒数 | postgres_exporter 自定义查询 pg_stat_replication（pg_wal_lsn_diff） | 秒 | ≤ 5 秒；> 30 秒告警；> 300 秒需重建副本 |
| `pg_table_bloat_ratio` | 表的死元组占比（膨胀率） | postgres_exporter 自定义查询 pgstattuple（需 CREATE EXTENSION pgstattuple） | 比例 0~1 | ≤ 0.20；> 0.30 需 VACUUM FULL / pg_repack |
| `pg_database_size_bytes` | 各数据库占用磁盘大小 | postgres_exporter 自定义查询 pg_database_size() | 字节 | 单库 ≤ 数据盘容量的 60%；增长快于清理节奏需扩容 |
| `redis_memory_used_bytes` | Redis 已用内存 | redis_exporter 采集 INFO memory | 字节 | used/max ≤ 0.75；> 0.80 告警 |
| `redis_keyspace_hits_total` | Redis key 命中次数累计值（配合 misses 算命中率） | redis_exporter 采集 INFO stats 的 keyspace_hits/keyspace_misses | 次（用 rate 换算） | 命中率 ≥ 0.90；< 0.70 告警 |
| `redis_blocked_clients` | 被阻塞等待的客户端连接数（大 key / 慢命令） | redis_exporter 采集 INFO clients 的 blocked_clients | 个 | 0；持续 > 10 告警 |
| `msp_queue_backlog_depth` | 消息队列积压长度（待消费任务条数） | 应用侧探针读 Redis List 的 LLEN 后写入 /metrics（自研采集，随应用暴露） | 条 | ≤ 100；> 1000 预警；> 10000 告警 |

### ③ 应用

| 指标 | 含义 | 采集方式 | 单位 | 正常范围 |
|---|---|---|---|---|
| `msp_http_requests_total` | 各 FastAPI 服务的 HTTP 请求总数（按方法 / 路由模板 / 状态类别） | 应用 /metrics 端点（app/ops/middleware.py 中间件自增） | 次（用 rate 换算成 req/s） | 5xx 比例 < 1%；4xx 比例 < 5% |
| `msp_http_request_duration_seconds` | HTTP 请求耗时分布（直方图，P50/P95/P99 由 PromQL 计算） | 应用 /metrics 端点（中间件 observe，桶边界 5ms~10s） | 秒 | P95 ≤ 0.5 秒；P99 ≤ 2 秒 |
| `msp_http_4xx_ratio` | 4xx 响应比例（客户端错误占比） | 由 msp_http_requests_total 的 status_class 标签计算得出（派生指标） | 比例 0~1 | < 0.05；持续 > 0.10 排查上游依赖与客户端参数 |
| `msp_http_5xx_ratio` | 5xx 响应比例（服务端错误占比） | 由 msp_http_requests_total 的 status_class 标签计算得出（派生指标） | 比例 0~1 | < 0.01；持续 > 0.01 立即告警 |
| `msp_http_top10_slow_routes` | 按路由统计的耗时最高的 10 个接口（P95） | 由 msp_http_request_duration_seconds 按 route 聚合后 topk(10) 得出（派生指标） | 秒 | Top1 接口 P95 ≤ 1 秒；单接口 P95 > 3 秒需优化 |
| `msp_async_task_total` | 异步任务执行总数（按任务类型与结果拆分） | 应用 /metrics 端点（任务执行器调用 record_async_task） | 次（用 rate 换算） | 成功率 ≥ 0.98；< 0.95 告警 |
| `msp_async_task_duration_seconds` | 异步任务耗时分布 | 应用 /metrics 端点（任务执行器 observe，桶边界 50ms~300s） | 秒 | P95 ≤ 30 秒；单任务 > 300 秒需拆批 |

### ④ 业务

| 指标 | 含义 | 采集方式 | 单位 | 正常范围 |
|---|---|---|---|---|
| `msp_business_logins_total` | 登录次数（按登录方式与结果） | 应用 /metrics 端点（登录成功后调用 record_login） | 次（用 increase[1h] 换算成每小时） | 无固定基线；失败率 > 20% 需排查账号/厂商侧 |
| `msp_business_event_signups_total` | 活动报名次数 | 应用 /metrics 端点（活动模块调用 record_event_signup） | 次（用 increase[1h] 换算成每小时） | 无固定基线；小时报名数环比下降 > 50% 需排查活动发布流程 |
| `msp_business_opportunity_status_changes_total` | 商机状态变更次数（从阶段 → 到阶段） | 应用 /metrics 端点（商机模块调用 record_opportunity_status_change） | 次（用 increase[1h] 换算成每小时） | 无固定基线；单小时状态变更数环比下降 > 50% 需排查商机流转 |
| `msp_business_ai_tool_calls_total` | AI 工具调用次数（按工具名与结果） | 应用 /metrics 端点（AI 工具模块调用 record_ai_tool_call） | 次（用 increase[1h] 换算成每小时） | 无固定基线；单小时调用数环比下降 > 50% 需排查上游入口 |
| `msp_business_ai_review_backlog` | AI 结果复核队列积压数 | 应用 /metrics 端点（复核队列写入 set_ai_review_backlog） | 条 | ≤ 50；> 50 预警；> 200 告警 |
| `msp_business_miniapp_client_errors_total` | 小程序前端报错数（按平台与错误码） | 小程序端上报 → 后端 /api/ops/miniapp/errors 记入 /metrics（错误码为枚举） | 次（用 increase[1h] 换算成每小时） | 每小时 ≤ 20；持续 > 100 需发版修复 |

<!-- END CATALOG TABLE -->

### 派生指标说明

清单里有两类指标：

* **直接采集**：由 exporter 或应用 `/metrics` 直接产出（如 `msp_http_requests_total`、`node_cpu_seconds_total`）；
* **派生计算**：由 Prometheus 查询表达式算出（如 4xx/5xx 比例、Top10 慢接口、Redis 命中率），
  清单中的 `promql` 字段即计算式，**不单独存储**（避免同一语义两份数据互相打架）。

### 分层与告警归属

| 层 | 告警责任 | 值班响应 |
|---|---|---|
| ① 基础设施 | 运维组 | 5 分钟内确认（扩容 / 清盘 / 限流） |
| ② 中间件 | 运维组 + DBA | 15 分钟内确认（慢查询 / 连接数 / 缓存命中率） |
| ③ 应用 | 应用负责人 | 30 分钟内确认（5xx 比例 / P99 / 异步任务失败） |
| ④ 业务 | 业务负责人 | 当个工作日内确认（登录量异常 / 报名骤降 / AI 复核积压） |

---

## 5. 应用侧 `/metrics` 规范（摘要）

完整规范见 [metrics-spec.md](metrics-spec.md)，要点：

1. **命名**：`msp_<子系统>_<指标名>_<单位/类型后缀>`；计数器带 `_total`，比率带 `_ratio`（存 0~1），直方图带 `_seconds`；
2. **标签白名单**：`service` / `method` / `route` / `status_class` / `task` / `result` / `queue` / `channel` / `from_stage` / `to_stage` / `tool` / `platform` / `error_code` / `version` / `env`；
3. **标签黑名单（硬约束，代码会抛异常）**：`user_id`、`uid`、`employee_id`、`member_id`、`phone`、`mobile`、`email`、`name`、`id_card`、`ip`、`token`、`secret`、`bind_ticket`、`state`、`trace_id`、`request_id` 等
   —— 以及它们的**变体**（子串匹配）；
4. **标签值也要查**：邮箱、手机号、UUID、长十六进制串（票据）、超长值一律拒绝；
5. **路由标签只能是路由模板**（`/api/iam/auth/qr/{provider}/start`），真实路径里的票据不会被采集；
6. **基数预算**：单指标标签组合 ≤ 2 000，单 Prometheus 活跃序列 ≤ 20 万。

---

## 6. 监控面板（4 个，可导入）

| 面板 | uid | 文件 | 覆盖层级 | 面板内容 |
|---|---|---|---|---|
| 基础设施 | `msp-infra` | `ops/monitoring/grafana/dashboards/dashboard_infrastructure.json` | ① | CPU 使用率、内存使用率、磁盘使用率、inode 使用率、网络出入流量、系统负载 |
| 数据库与缓存 | `msp-middleware` | `ops/monitoring/grafana/dashboards/dashboard_database_cache.json` | ② | PG 连接数、慢查询数、复制延迟、表膨胀 Top10、库大小、Redis 内存、命中率、阻塞客户端、队列积压 |
| 应用接口 | `msp-app` | `ops/monitoring/grafana/dashboards/dashboard_application.json` | ③ | 请求量、P50/P95/P99、4xx/5xx 比例、Top10 慢接口、异步任务成功率、异步任务 P95 |
| 业务概览 | `msp-business` | `ops/monitoring/grafana/dashboards/dashboard_business.json` | ④ | 每小时登录数、活动报名数、商机状态变更数、AI 工具调用数、AI 复核队列积压、小程序前端报错数 |

**导入方式（两种）**

* *自动（推荐）*：`docker compose up -d` 后，Grafana 通过 provisioning 自动加载
  （`ops/monitoring/grafana/provisioning/dashboards/dashboards.yaml`），**无需手工导入**；
* *手工*：Grafana → Dashboards → Import → Upload JSON file → 选上面 4 个文件。
  导入前请在数据源里确认存在 uid 为 `prometheus` 的 Prometheus 数据源（provisioning 已自动建好）。

**面板与指标的对应关系**：清单里每个指标都能在某个面板的 PromQL 中找到；
`tests/ops/test_monitoring_assets.py` 会做**双向交叉校验**（既查「面板引用了清单外的指标」，
也查「清单里的指标没有任何面板引用」）。

---

## 7. 告警规则建议（阈值取自 §4 的正常范围）

| 指标 | 触发条件 | 级别 | 处置动作 |
|---|---|---|---|
| `node_cpu_seconds_total` | 5m rate 使用率 > 0.85 持续 10m | P2 | 看 Top 慢接口；必要时扩容 |
| `node_memory_MemAvailable_bytes` | 使用率 > 0.90 持续 10m | P2 | 查进程 RSS；重启泄漏进程 |
| `node_filesystem_avail_bytes` | 数据盘使用率 > 0.85 | **P1** | 清理日志/历史数据；必要时扩容 |
| `node_filesystem_files_free` | inode 使用率 > 0.90 | P2 | 清理小文件（缓存目录） |
| `pg_stat_activity_count` | ≥ max_connections × 0.9 | **P1** | 查连接泄漏；调小池上限 |
| `pg_slow_queries_total` | 5 分钟内 > 100 条 | P2 | 看 `pg_stat_statements` topN；加索引 |
| `pg_replication_lag_seconds` | > 30s | P2 | 检查网络与副本 IO |
| `pg_table_bloat_ratio` | > 0.30 | P3 | `VACUUM FULL` / `pg_repack`（低峰期） |
| `redis_memory_used_bytes` | used/max > 0.80 | P2 | 设置 TTL；排查大 key |
| `redis_keyspace_hits_total` | 命中率 < 0.70 | P2 | 排查 key 设计；必要时加内存 |
| `redis_blocked_clients` | > 10 持续 5m | P2 | 查慢命令与大 key |
| `msp_queue_backlog_depth` | > 1000 预警 / > 10000 告警 | P2/P1 | 扩消费者；排查下游卡住 |
| `msp_http_5xx_ratio` | > 1% 持续 5m | **P1** | 回滚最近发布；查依赖 |
| `msp_http_request_duration_seconds` | P99 > 3s | P2 | 看 Top10 慢接口 |
| `msp_async_task_total` | 成功率 < 0.95 | P2 | 查任务日志与下游 |
| `msp_business_ai_review_backlog` | > 200 | P3 | 增派人手复核 |
| `msp_business_miniapp_client_errors_total` | 每小时 > 100 | P2 | 定位版本与错误码，准备发版 |

> 告警**只在 Grafana 内部配置**（客户私有化环境没有外部告警通道）⇒ 见
> `ops/monitoring/README.md` §告警配置。

---

## 8. 常见故障处置手册（runbook）

### 8.1 磁盘使用率 > 85%（P1）

1. `df -h` 定位挂载点 → 在「基础设施」看板确认是哪个挂载点；
2. 看 inode 面板：**磁盘没满但 inode 满了** ⇒ 是小文件堆积（日志切分/缓存）；
3. 清理顺序：容器日志 → 导出文件 → 临时文件 → **不动业务数据**；
4. 处置后观察 10 分钟，确认曲线回落。

### 8.2 PG 慢查询突增（P2）

1. 看板「慢查询数」确认时间点 → 与发布记录对齐；
2. `SELECT calls, mean_exec_time, query FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 10;`；
3. 常见原因：缺索引（→ `CREATE INDEX CONCURRENTLY`）、统计信息过期（→ `ANALYZE`）、数据倾斜；
4. 必要时在网关侧限流，避免慢查询拖垮连接池。

### 8.3 Redis 内存 > 80%（P2）

1. `redis-cli INFO memory` 看 `used_memory_rss` 与 `mem_fragmentation_ratio`；
2. `redis-cli --bigkeys` 找大 key（**只查 key 名，不导出 value**）；
3. 给 key 设 TTL；关闭不必要的持久化；
4. 命中率同步看「数据库与缓存」看板：命中率同时下跌 ⇒ 有冷 key 风暴。

### 8.4 队列积压 > 10000（P1）

1. 看 `msp_queue_backlog_depth` 是**哪个队列**积压；
2. 消费者是否在报错？看「应用接口」看板的 5xx 与异步任务成功率；
3. 下游（外部厂商接口）不可用 ⇒ 暂停上游生产（保留消费），避免积压放大；
4. 恢复后观察消费速率，必要时临时扩容消费者。

### 8.5 5xx 比例 > 1%（P1）

1. 「应用接口」看板看 5xx 比例与 Top10 慢接口；
2. 定位到具体 `route` 标签 ⇒ 查该路由的错误日志；
3. 最近有发布 ⇒ 先回滚，再定位；
4. 依赖（数据库/Redis/外部厂商）异常 ⇒ 先降级（关闭非核心功能），再排查依赖。

### 8.6 AI 复核队列积压 > 200（P3）

1. 看是哪个 `queue`；
2. 复核人力是否到位（业务侧）；
3. 必要时临时降低 AI 工具调用入口的并发，避免积压继续扩大。

---

## 9. 部署与验收步骤

```bash
# 1) 起监控环境（全部在本机；宿主机 9090/3000 常被占用，映射到 19090/13000）
cd ops/monitoring
docker compose up -d

# 2) 等两次抓取（间隔 30s）之后，四个面板用的序列都应该有值
curl -s http://127.0.0.1:19090/api/v1/targets | head -c 400
curl -sG http://127.0.0.1:19090/api/v1/query --data-urlencode 'query=node_load1'
curl -sG http://127.0.0.1:19090/api/v1/query --data-urlencode 'query=pg_stat_activity_count'
curl -sG http://127.0.0.1:19090/api/v1/query --data-urlencode 'query=redis_memory_used_bytes'
curl -sG http://127.0.0.1:19090/api/v1/query --data-urlencode 'query=sum(rate(msp_http_requests_total[5m]))'

# 3) 应用指标端点（compose 里的 msp-metrics，不是生产进程）
curl -s http://127.0.0.1:18000/metrics | head -n 20

# 4) 打开 Grafana（http://127.0.0.1:13000）→ Dashboards →「会员空间平台」
```

> 验收标准 2：4 个面板 JSON 由 provisioning 自动加载进这套 compose。
> Postgres、Redis、node_exporter 和 `msp-metrics` 都在同一个 compose 网络里，
> Prometheus 抓到的就是面板 PromQL 要用的指标名。计数器会随时间增长，
> 所以 `rate()` / `histogram_quantile()` 不是 NaN。
> `docs/ops/screenshots/dashboard_*.png` 是这套环境跑起来之后从 Grafana 截的。
> SVG 仍由 `scripts/render_panel_screenshots.py` 离线生成，只给没有 Docker 的复核用。

---

## 10. 压测 / 虚构流量与面板截图

* **虚构流量生成器**：`scripts/generate_fake_traffic.py`
  （固定随机种子 ⇒ 结果可复现；数据全部虚构，不含任何真实个人信息）；
* **压测脚本（可选）**：`ops/monitoring/load/k6_smoke.js`（k6，对 `/healthz` 与扫码登录 start 接口打流量）；
* **面板截图**（PNG 来自跑起来的 Grafana；SVG 是离线对照）：

  | 面板 | 截图（SVG / PNG） |
  |---|---|
  | 基础设施 | `docs/ops/screenshots/dashboard_infrastructure.svg` / `.png` |
  | 数据库与缓存 | `docs/ops/screenshots/dashboard_database_cache.svg` / `.png` |
  | 应用接口 | `docs/ops/screenshots/dashboard_application.svg` / `.png` |
  | 业务概览 | `docs/ops/screenshots/dashboard_business.svg` / `.png` |

* PNG 的取法：`docker compose up -d` 后打开
  `http://127.0.0.1:13000/d/<uid>?from=now-15m&to=now&kiosk` 截图。
  SVG 仍可用 `python3 scripts/render_panel_screenshots.py` 离线重画，那不是 Grafana 的画面。

---

## 11. 保留策略与容量

| 项 | 取值 | 说明 |
|---|---|---|
| Prometheus 抓取间隔 | 30s | 客户私有化环境负载可控 |
| 保留期 | 30 天（`--storage.tsdb.retention.time=30d`） | 容量估算：活跃序列 20 万 × 30 天 ≈ 30~60 GB |
| 磁盘水位 | > 85% 告警（见 §8.1） | 超出后先降保留期，再加盘 |
| 看板查询区间 | 默认最近 6 小时，可切 24h / 7d / 30d | 慢查询走 `topk` 限流 |

---

## 12. 附录：文件索引

| 文件 | 作用 |
|---|---|
| `ops/monitoring/metric_catalog.json` | 四层指标清单（唯一事实来源） |
| `ops/monitoring/docker-compose.yml` | 自托管监控环境（Prometheus / Grafana / 3 个 exporter） |
| `ops/monitoring/prometheus/prometheus.yml` | 抓取配置（无 remote_write、无 alerting） |
| `ops/monitoring/prometheus/custom-queries/postgres.yaml` | postgres_exporter 自定义查询（慢查询/复制延迟/膨胀/库大小/连接数） |
| `ops/monitoring/grafana/provisioning/` | Grafana 数据源与看板自动加载 |
| `ops/monitoring/grafana/dashboards/*.json` | 4 个看板 JSON（可用 `scripts/build_dashboards.py` 重新生成） |
| `ops/monitoring/README.md` | 监控环境的操作说明（起停、排错、告警配置） |
| `ops/monitoring/load/k6_smoke.js` | 可选压测脚本 |
| `app/ops/metrics.py` | 指标实现 + 标签安全校验 |
| `app/ops/instrumentation.py` | 平台标准指标集与业务对接点 |
| `app/ops/middleware.py` | HTTP 指标中间件（路由模板标签） |
| `app/ops/routes.py` | `/metrics` 端点 |
| `docs/ops/metrics-spec.md` | /metrics 命名与标签规范 |
| `scripts/render_metric_catalog.py` | 由 catalog 渲染本章节的指标清单表 |
| `scripts/generate_fake_traffic.py` | 生成虚构流量数据 |
| `scripts/render_panel_screenshots.py` | 渲染面板截图 |
| `scripts/show_metrics_output.py` | 取证脚本：打印 `/metrics` 端点真实输出 |
| `tests/ops/test_monitoring_assets.py` | 清单 / 看板 / 配置的一致性测试 |
