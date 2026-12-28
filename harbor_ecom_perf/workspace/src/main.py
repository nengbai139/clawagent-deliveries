"""FastAPI application factory for the Harbor ecom-perf task."""
from __future__ import annotations

from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI

from .api.order import router as order_router
from .config import get_int_env


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Sync route handlers run in AnyIO worker threads. Raise the default limit
    # (40) so concurrency is bounded by DB_POOL_SIZE rather than the thread cap.
    anyio.to_thread.current_default_thread_limiter().total_tokens = get_int_env(
        "APP_MAX_THREADS", 200
    )
    yield


app = FastAPI(title="Harbor Ecom Perf", version="1.0.0", lifespan=lifespan)
app.include_router(order_router)


@app.get("/health", status_code=200)
def health() -> dict[str, str]:
    return {"status": "ok"}
