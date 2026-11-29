# 自托管监控环境（Prometheus + Grafana + exporters）

> 归属：订单 #2933【S4-GO-019】运维手册·监控章节
> 运维手册正文：[docs/ops/runbook-monitoring.md](../../docs/ops/runbook-monitoring.md)
> 指标暴露规范：[docs/ops/metrics-spec.md](../../docs/ops/metrics-spec.md)

---

## 1. 这是什么

一套**全部在客户自有云账号内运行**的监控环境：

| 服务 | 作用 | 端口（只绑 127.0.0.1） |
|---|---|---|
| Prometheus | 抓取与存储指标 | 9090 |
| Grafana | 4 个看板的展示与告警 | 3000 |
| node-exporter | 主机 CPU/内存/磁盘/inode/网络/负载 | 9100 |
| postgres-exporter | PG 连接数/慢查询/复制延迟/膨胀/库大小 | 9187 |
| redis-exporter | Redis 内存/命中率/阻塞客户端 | 9121 |

**没有**任何托管监控服务（Prometheus Cloud / Datadog / 阿里云监控 / Sentry 等），
**没有** `remote_write`，**没有**外部告警接收端（无邮件、无 webhook、无 IM 机器人）
⇒ 指标数据不离开客户环境。

## 2. 起停

```bash
cd ops/monitoring

# 凭据只从环境变量注入，不写进仓库
export GRAFANA_ADMIN_PASSWORD='<运维组自定>'
export POSTGRES_EXPORTER_DATA_SOURCE_NAME='postgresql://monitor:***@<pg主机>:5432/postgres?sslmode=disable'
export REDIS_EXPORTER_ADDR='<redis主机>:6379'
export REDIS_EXPORTER_PASSWORD='<redis 口令>'

docker compose up -d        # 起
docker compose ps           # 看状态
docker compose down         # 停（保留数据卷）
docker compose down -v      # 停并清空数据卷
```

验证：

```bash
curl -s http://localhost:9090/-/ready            # Prometheus
curl -s http://localhost:9090/api/v1/targets     # 抓取目标状态
curl -s http://localhost:3000/api/health         # Grafana
```

## 3. 看板

4 个看板 JSON 在 `grafana/dashboards/`，**compose 启动后由 provisioning 自动加载**
（Grafana → Dashboards → 文件夹「会员空间平台」）。也可手工 Import：

```bash
curl -s -X POST http://localhost:3000/api/dashboards/db \
  -H 'Content-Type: application/json' \
  -u admin:"$GRAFANA_ADMIN_PASSWORD" \
  -d "$(jq -n --slurpfile d grafana/dashboards/dashboard_infrastructure.json \
        '{dashboard:$d[0], folderId:0, overwrite:true}')"
```

> 重新生成看板 JSON：`python3 scripts/build_dashboards.py`
> （校验一致性：`python3 scripts/build_dashboards.py --check`）

## 4. 离线复核（无 Docker 也能看）

```bash
python3 scripts/generate_fake_traffic.py    # 生成虚构流量数据
python3 scripts/render_panel_screenshots.py  # 渲染面板截图 → docs/ops/screenshots/
```

截图由**同一批看板 JSON + 同一批虚构数据**渲染 ⇒ 与 Grafana 里的面板一一对应。
仓库里同时提供 SVG（矢量，浏览器/GitHub 直接可看）与 PNG（方便贴文档）；
PNG 由 `scripts/svg_to_png.mjs` 转换（需要一次性安装 Node 依赖，见该文件头部注释）。

## 5. 告警配置（全部在 Grafana 内部）

客户私有化环境**不接外部告警通道** ⇒ 告警规则写在 Grafana 的
Alerting → Alert rules 里，通知渠道用本地方式：

* 告警规则阈值见运维手册 §7（`docs/ops/runbook-monitoring.md`）；
* 通知渠道建议：Grafana 内置 **Contact point → 内部 Webhook**（指向客户自有
  告警网关，由该网关决定是否转发到微信/邮件）——**不要**直接填外部 SaaS 地址。

## 6. 排错

| 现象 | 排查 |
|---|---|
| Prometheus Targets 全是 down | `docker compose logs prometheus`；检查目标端口与容器网络 |
| 面板显示 `No data` | 指标名与 PromQL 是否匹配（对照 `metric_catalog.json`）；Prometheus 里 `/api/v1/query` 直接试 |
| Grafana 无面板 | provisioning 路径是否正确（`/var/lib/grafana/dashboards`）；`docker compose logs grafana` |
| PG 自定义指标缺失 | 扩展 `pg_stat_statements` / `pgstattuple` 是否已创建；`PG_EXPORTER_EXTEND_QUERY_PATH` 是否挂载成功 |
| 应用指标缺失 | 应用是否暴露 `/metrics`；`prometheus.yml` 里 `msp-app` 目标地址是否可达 |

## 7. 文件

```
ops/monitoring/
├── docker-compose.yml
├── prometheus/
│   ├── prometheus.yml                 # 抓取配置（无 remote_write / 无 alerting）
│   └── custom-queries/postgres.yaml   # 5 个 PG 自定义指标
├── grafana/
│   ├── provisioning/
│   │   ├── datasources/prometheus.yaml
│   │   └── dashboards/dashboards.yaml
│   └── dashboards/*.json              # 4 个看板
├── load/k6_smoke.js                   # 可选压测脚本
├── metric_catalog.json                # 四层指标清单（唯一事实来源）
└── README.md
```
