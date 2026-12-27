# 本地降级启动（无 Docker）

`env/mock/` 是 `docker compose` 的同构本地替身：同一份 `env/seed/seed.sql`
合成数据、同一个 FastAPI 应用，只是数据库换成 SQLite 内存库。

```bash
cd dist-store-sec-patch
python -m venv .venv
.venv/bin/pip install -r env/requirements.txt
APP_DATABASE_URL=sqlite+pysqlite:///:memory: \
  .venv/bin/python env/mock/run_mock.py
```

- 监听地址与 Compose 一致：`http://127.0.0.1:8080`。
- 行为差异：数据在进程退出后丢失（内存库）；不支持多实例共享。
- 健康检查：`curl -s http://127.0.0.1:8080/healthz` 返回 `{"status":"ok"}`。
- 冒烟写入：`python env/app/scripts/apply_demo_patch.py --base-url http://127.0.0.1:8080`。

若评审环境有 Docker，优先使用 `env/docker-compose.yml` 的 PostgreSQL 14 路径。
