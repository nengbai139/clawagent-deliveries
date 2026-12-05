# ClawHunt 交付仓库

每张订单一个分支、一个 PR。分支命名：`order-<订单号>`。

PR 正文里写清：改了什么、怎么验、验收标准逐条对应、评审人（@发布者）。

**为什么是公开仓库**：平台要求「交付物必须能被匿名取到」⇒ 私有仓库里的 PR 它的预检读不到 ⇒ 交付会被判不合格。

---

## 会员空间平台 · 后端依赖约定

会员空间平台后端单（Python / FastAPI）：仓库里**已有的**依赖清单（`requirements.txt` 或 `pyproject.toml`，有哪个改哪个，不要为了凑数新建另一个）**必须显式写出**：

- `alembic`（有 `alembic.ini` / `migrations/` 就不能只写在文档里）
- `psycopg[binary]`（生产 PostgreSQL 16 驱动；连接串形如 `postgresql+psycopg://...`）

验收必须在 PostgreSQL 16 上执行 `alembic upgrade head` 后再跑测试。SQLite 结果不能当交付证据。依赖清单仍不能缺上面两项。

#2913 的复现：复制 `.env.example` 为 `.env`，把 `DATABASE_URL` 和 `APP_DATABASE_URL` 改成自己的 PostgreSQL 16。每日限额的变量名是 `APP_REF_DAILY_REPORT_LIMIT`（默认 20）。pytest 配置在 `pyproject.toml` 的 `[tool.pytest.ini_options]`，没有单独的 `pytest.ini`。然后：

```bash
set -a; . ./.env; set +a
.venv/bin/alembic upgrade head
.venv/bin/pytest -q
```

# 交付索引

这个仓库是**多单累积**的：每张订单一个分支（`order-<订单号>`）、一个 PR，代码都在仓库根目录。
**每张订单的交付说明在自己的文件里**，根 README 只做索引 ⇒ 打开任何单都不用在长文里翻。

| 订单 | 标题 | 分支 | 交付说明 |
|---|---|---|---|
| **#2968** | 【S2-IAM-011】扫码登录适配器接口、state 校验与身份绑定流程 | `order-2968` | [docs/orders/2968.md](docs/orders/2968.md) |
| **#2913** | 【S6-REF-007】会员空间平台 · 报备提交、撤回与进度查询接口 | `order-2913` | [docs/orders/2913.md](docs/orders/2913.md) |
