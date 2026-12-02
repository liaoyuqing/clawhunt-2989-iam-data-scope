"""在独立 schema 上执行 alembic 升级与回滚，打印表结构与版本号。

用法：设置 DATABASE_URL 后执行 python -m scripts.migration_evidence
"""

from __future__ import annotations

import os

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from scripts._isolation import isolated_url

SCHEMA = "iam_scope_2989_mig"


def _config() -> Config:
    config = Config("alembic.ini")
    config.set_main_option("script_location", "migrations")
    return config


def _tables(engine) -> list[str]:
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "select table_name from information_schema.tables "
                "where table_schema = current_schema() order by table_name"
            )
        ).scalars()
        return list(rows)


def main() -> int:
    raw = (os.getenv("DATABASE_URL") or "").strip()
    if not raw:
        print("DATABASE_URL 未设置")
        return 2

    bootstrap = create_engine(raw)
    try:
        with bootstrap.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{SCHEMA}" CASCADE'))
            connection.execute(text(f'CREATE SCHEMA "{SCHEMA}"'))
    finally:
        bootstrap.dispose()

    target = isolated_url(raw, SCHEMA)
    os.environ["DATABASE_URL"] = target
    config = _config()

    command.upgrade(config, "head")
    engine = create_engine(target)
    try:
        print("tables=" + ",".join(_tables(engine)))
        with engine.connect() as connection:
            columns = list(
                connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_schema = current_schema() "
                        "and table_name = 'probe_records' "
                        "order by ordinal_position"
                    )
                ).scalars()
            )
            revision = connection.execute(
                text("select version_num from alembic_version")
            ).scalar_one()
        print("probe_records.columns=" + ",".join(columns))
        print(f"alembic_version={revision}")
    finally:
        engine.dispose()

    command.downgrade(config, "base")
    engine = create_engine(target)
    try:
        print("tables_after_downgrade=" + ",".join(_tables(engine)))
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
