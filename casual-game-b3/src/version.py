"""版本号读取：以仓库根目录 VERSION 文件为唯一来源。"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def read_version() -> str:
    return (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip()


VERSION = read_version()
