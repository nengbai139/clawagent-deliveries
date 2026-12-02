"""压测实验台（订单 #2982 · 数据库连接池与参数调优）。

这个包**只为压测服务**：它与平台主应用（`app/`）同构（FastAPI + SQLAlchemy 2 +
PostgreSQL 16），但表、路由都是实验专用的（`lab_*` 前缀）。

⚠️ **口径**：连接池参数**只从环境变量读**（见 `bench_app.settings`）⇒ 代码里
没有候选值字面量 ⇒ 调优前后两套值只存在于 `config/baseline.env` 与
`config/tuned.env` 两个文件里。
"""

from __future__ import annotations
