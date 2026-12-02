"""打印运行环境与数据库版本，作为可复跑的环境证据。

用法：设置 DATABASE_URL 后执行 python -m scripts.environment_report
"""

from __future__ import annotations

import os
import platform

import alembic
import fastapi
import httpx
import psycopg
import pytest
import sqlalchemy
from sqlalchemy import create_engine, text


def main() -> int:
    print(f"python={platform.python_version()}")
    print(f"implementation={platform.python_implementation()}")
    print(f"platform={platform.platform()}")
    print(f"fastapi={fastapi.__version__}")
    print(f"sqlalchemy={sqlalchemy.__version__}")
    print(f"alembic={alembic.__version__}")
    print(f"pytest={pytest.__version__}")
    print(f"psycopg={psycopg.__version__}")
    print(f"httpx={httpx.__version__}")

    url = (os.getenv("DATABASE_URL") or "").strip()
    if not url:
        print("database=not-configured")
        return 0

    engine = create_engine(url)
    try:
        print(f"dialect={engine.dialect.name}")
        with engine.connect() as connection:
            if engine.dialect.name == "postgresql":
                print("server=" + connection.execute(text("select version()")).scalar_one())
            else:
                print("server=" + connection.execute(text("select sqlite_version()")).scalar_one())
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
