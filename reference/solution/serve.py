"""uvicorn 启动入口：python -m reference.solution.serve。"""

from __future__ import annotations

import uvicorn

from task.config import load_settings

from .api import create_app

settings = load_settings()
app = create_app(settings=settings)


def main() -> None:
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
