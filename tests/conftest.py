"""测试夹具：优先 PostgreSQL 16，缺省回落 SQLite；每个测试重新播种探针数据。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

os.environ.setdefault("APP_ENV", "test")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.probe.seed import seed_probe_data  # noqa: E402
from tests.fixtures_models import DocCollaborator, DocRecord  # noqa: E402,F401

REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_SCHEMA = "iam_scope_2989"
MIGRATION_SCHEMA = "iam_scope_2989_mig"
SQLITE_URL = f"sqlite+pysqlite:///{(REPO_ROOT / '.pytest_scope.sqlite3').as_posix()}"


def raw_database_url() -> str:
    """测试库连接串：从环境变量读，缺省用仓库内的临时 sqlite 文件。"""
    return (os.getenv("DATABASE_URL") or "").strip() or SQLITE_URL


def _is_postgres(url: str) -> bool:
    return url.startswith("postgresql")


def _bootstrap_schema(url: str, schema: str) -> None:
    """在 PostgreSQL 上建独立 schema，测试不碰 public 里的同名对象。"""
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    finally:
        engine.dispose()


def _with_search_path(url: str, schema: str) -> str:
    parsed = make_url(url)
    parsed = parsed.update_query_dict(
        {"options": f"-csearch_path={schema},public"}
    )
    return parsed.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def backend_name() -> str:
    return "postgresql" if _is_postgres(raw_database_url()) else "sqlite"


@pytest.fixture(scope="session")
def database_url() -> str:
    raw = raw_database_url()
    if not _is_postgres(raw):
        return raw
    _bootstrap_schema(raw, TEST_SCHEMA)
    return _with_search_path(raw, TEST_SCHEMA)


@pytest.fixture(scope="session")
def database(database_url: str):
    db = Database(database_url)
    Base.metadata.drop_all(db.engine)
    Base.metadata.create_all(db.engine)
    yield db
    db.dispose()


@pytest.fixture()
def session(database: Database):
    with database.session() as db_session:
        db_session.execute(delete(DocCollaborator))
        db_session.execute(delete(DocRecord))
        seed_probe_data(db_session)
        yield db_session
        db_session.rollback()


@pytest.fixture()
def settings(database_url: str) -> Settings:
    return Settings(app_env="test", database_url=database_url, max_page_size=100)


@pytest.fixture()
def application(settings: Settings, database: Database):
    return create_app(settings=settings, database=database)


@pytest.fixture()
def client(application, session):
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture()
def migration_schema() -> str | None:
    """PostgreSQL 下迁移落在独立 schema；sqlite 没有 schema 概念。"""
    return MIGRATION_SCHEMA if _is_postgres(raw_database_url()) else None


@pytest.fixture()
def migration_url(tmp_path: Path) -> str:
    """每次给迁移测试一个全新的 schema（sqlite 下是全新文件）。"""
    raw = raw_database_url()
    if not _is_postgres(raw):
        return f"sqlite+pysqlite:///{(tmp_path / 'migration.sqlite3').as_posix()}"
    _bootstrap_schema(raw, MIGRATION_SCHEMA)
    return _with_search_path(raw, MIGRATION_SCHEMA)
