"""迁移：探针表由 Alembic 创建，列与规格一致，可回滚。"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

REPO_ROOT = Path(__file__).resolve().parents[1]


def _alembic_config() -> Config:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    return config


def test_upgrade_creates_probe_records_with_expected_columns(
    migration_url, migration_schema, monkeypatch
):
    """迁移建出 probe_records 的 5 个业务列与版本表。"""
    monkeypatch.setenv("DATABASE_URL", migration_url)
    command.upgrade(_alembic_config(), "head")

    engine = create_engine(migration_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names(schema=migration_schema))
        assert "probe_records" in tables
        assert "alembic_version" in tables
        columns = {
            column["name"]
            for column in inspector.get_columns("probe_records", schema=migration_schema)
        }
        assert columns == {"id", "org_id", "site_id", "owner_id", "title"}
    finally:
        engine.dispose()


def test_downgrade_removes_probe_records(migration_url, migration_schema, monkeypatch):
    """回滚到 base 后探针表被删除，可重复执行迁移。"""
    monkeypatch.setenv("DATABASE_URL", migration_url)
    config = _alembic_config()
    command.upgrade(config, "head")
    command.downgrade(config, "base")

    engine = create_engine(migration_url)
    try:
        tables = set(inspect(engine).get_table_names(schema=migration_schema))
        assert "probe_records" not in tables
    finally:
        engine.dispose()