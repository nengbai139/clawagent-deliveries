# 压测环境规格说明（订单 2961 · S4-PERF-001）

> ⚠️ **先说清楚「同规格」这件事**：客户的**生产规格只读摘要尚未提供**（需要
> 客户提供 vCPU / 内存 / 磁盘 / 网络 / PostgreSQL 与 Redis 的生产参数）。
> ⇒ ⇒ **本文件描述的是「同版本容器的开发替身」**，**不宣称已达到同规格**。
> ⇒ ⇒ 客户给出生产摘要后，只需按 §9「与生产环境的差异」逐条对齐即可，
> **数据生成脚本与基线哈希不受影响**（规模、分布、哈希只取决于
> `perf_data_profile.yaml` + 种子）。

## 1. 运行环境（本次交付证据的实际环境）

| 项 | 值 |
|---|---|
| 操作系统 | Ubuntu 24.04 (noble) / Linux 6.8.0-124-generic / aarch64 |
| CPU | 4 vCPU（容器内可见） |
| 内存 | 8 GB（容器内可见） |
| 磁盘 | 本地 overlayfs ≥ 20 GB 可用（压测数据 + WAL 需 ≥ 30 GB） |
| Python | 3.12.3（客户约定 ≥ 3.11；本单代码不依赖 3.12 特性） |
| SQLAlchemy | 2.1.9 |
| Alembic | 1.20.1 |
| psycopg | 3.3.9（PostgreSQL 16 驱动） |
| PyYAML | 6.0.1 |
| pytest | 9.2.0 |
| PostgreSQL | 16.15（Ubuntu 16.15-0ubuntu0.24.04.1），含 **pgvector 0.6.0** |
| Redis | 7.x（本单**不使用** Redis，见 §5） |
| 网络 | 压测库与应用库**同 VPC、不同实例**；压测库只开放应用网段 + 运维跳板机的 5432 |

## 2. PostgreSQL 16 + pgvector

| 项 | 说明 |
|---|---|
| 版本 | PostgreSQL 16.15（与客户约定的 PostgreSQL 16 主版本一致） |
| pgvector | 0.6.0；`CREATE EXTENSION IF NOT EXISTS vector`（压测迁移会自动尝试；**装不上就退化成 TEXT 列**，不影响生成/统计/哈希） |
| 压测 schema | **`perf`**（独立 schema，版本表 `perf.alembic_version`） |
| 表 | 8 张（见 `app/perf/schema.py` 与 `migrations/perf/versions/0001_perf_schema.py`） |
| 只读视图 | `perf.v_counts`（八行 `object|count`） |
| 关键参数 | `shared_buffers=4GB`、`effective_cache_size=8GB`、`work_mem=64MB`、`max_wal_size=8GB`、`checkpoint_timeout=15min`、`max_connections=200` |
| 时区 | **会话固定 UTC**（`SET TIME ZONE 'UTC'`）⇒ 日期口径与机器时区无关 |
| 写入方式 | PostgreSQL 走 `COPY ... FROM STDIN`（68.8 万行 ≈ 40 秒） |

## 3. Redis（本单不需要）

压测数据准备**不依赖 Redis**：数据生成/重置/校验全程只碰 PostgreSQL。
⇒ ⇒ 压测环境里的 Redis 是**给被压应用**用的（state / bind_ticket / TOTP challenge），
版本 7.x，实例规格随生产同规格配置（`REDIS_URL` 走环境变量）。

## 4. 拓扑

```text
                  ┌───────────────────────────────┐
   运维/开发机 ──▶│  压测环境（与生产同规格 VPC） │
                  │                               │
                  │  ┌─────────────┐  ┌────────┐ │
                  │  │ PostgreSQL16│  │ Redis7 │ │
                  │  │ + pgvector  │  │        │ │
                  │  │  schema perf│  └────────┘ │
                  │  └──────┬──────┘              │
                  └─────────┼─────────────────────┘
                            │ PERF_DATABASE_URL（只读环境变量）
                            ▼
                 perf_seed.py（generate / reset / verify）
```

* 压测 schema 与应用 schema（`public`）**物理隔离在同一实例的独立 schema 里**；
  客户若要求压测库与应用库分实例，只需把 `PERF_DATABASE_URL` 指向压测实例即可，
  **脚本不用改**（生成器只操作 `perf` schema）。
* 压测链的 Alembic 版本表在 `perf` schema ⇒ 与应用链（`public.alembic_version`）
  **互不干扰**。

## 5. 一键重置与基线

| 项 | 命令 / 值 |
|---|---|
| 建表 | `python3.11 -m alembic -c alembic_perf.ini upgrade head` |
| 生成 | `python3.11 perf_seed.py generate --manifest perf_seed_manifest.json` |
| **一键重置** | `python3.11 perf_seed.py reset --manifest perf_seed_manifest.json --confirm-perf-reset` |
| 校验 | `python3.11 perf_seed.py verify --manifest perf_seed_manifest.json --compare <快照>` |
| 基线哈希 | `perf_seed_manifest.json` 的 `expected_sha256`（**重置/生成都不会自动改写**） |
| 重置耗时 | 68.8 万行 ≈ 43 秒（4 vCPU / PG 16 本地盘） |

## 6. 权限

| 角色 | 需要 |
|---|---|
| 压测环境运维 | 建库/建角色、装 pgvector、给应用账号 `perf` schema 的 DML + DDL 权限 |
| 压测执行人 | `PERF_DATABASE_URL`（只读环境变量注入，不写进代码/仓库）、`perf` schema 的 `SELECT/INSERT/TRUNCATE` |
| 客户 | 提供生产规格只读摘要 + 测试云账号/VPC/子网/安全组 + PG16/pgvector + Redis 测试实例 + 部署权限 |

**密钥口径**：连接串、密码**只从环境变量读取**（`PERF_DATABASE_URL`）⇒ 不落库、
不写死在代码里、不进仓库。

## 7. 安全闸门（清库前逐条校验）

| # | 闸门 | 不满足时的行为 |
|---|---|---|
| 1 | `PERF_ENVIRONMENT=perf` | 拒绝清库 |
| 2 | `PERF_DATABASE_URL` 显式给出（**不读** `APP_DATABASE_URL`） | 拒绝执行 |
| 3 | `manifest.profile_sha256` == 画像文件 sha256 | 拒绝清库（画像变了 ⇒ 基线变了） |
| 4 | 库里的 Alembic 版本 == `manifest.schema_revision` | 拒绝清库 |
| 5 | 八张表确实在 `perf` schema 里 | 拒绝执行 |
| 6 | `reset` 必须带 `--confirm-perf-reset` | 拒绝清库 |
| 7 | 并发重置串行化（`pg_advisory_xact_lock`） | 第二个重置等待 |

## 8. 本地复核（没有 PostgreSQL 也能跑）

```bash
docker compose up -d          # PostgreSQL 16 + pgvector + Redis
export PERF_DATABASE_URL='postgresql+psycopg://postgres:postgres@127.0.0.1:5432/perf'
export PERF_ENVIRONMENT=perf
python3 -m alembic -c alembic_perf.ini upgrade head
python3 -m pytest -q test_perf_seed.py
```

⚠️ **不设 `PERF_DATABASE_URL` 时**，测试会自动退化到 **SQLite 文件库**
（同一套代码路径；SQLite 没有 schema 概念 ⇒ 表不带前缀）⇒ 评审机器上
「一条命令就能复核」；但**正式口径（数量、哈希）以 PostgreSQL 16 为准**。

## 9. 与生产环境的差异（待客户提供生产摘要后对齐）

| 维度 | 当前（开发替身） | 生产同规格（待对齐） | 对数据基线的影响 |
|---|---|---|---|
| CPU / 内存 / 磁盘 | 4 vCPU / 8 GB / overlayfs | 待客户提供 | **无**（只影响生成耗时与压测并发度） |
| PostgreSQL | 16.15 + pgvector 0.6.0 | 16.x + pgvector | **无**（列类型已做降级兜底） |
| Redis | 未使用（本单不需要） | 随生产 | **无** |
| 租户/场地维度 | 5 个运营主体 / 50 个场地（画像参数） | 客户真实规模 | **有** ⇒ 改画像 ⇒ 必须重新冻结 manifest |
| 网络 | 单机 | VPC + 安全组 | **无** |
| 权限 | 本地超级用户 | 最小权限账号 | **无** |
