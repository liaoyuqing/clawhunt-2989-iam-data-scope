"""取证脚本的 schema 隔离：PostgreSQL 上落到独立 schema，SQLite 直接用文件。"""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

EVIDENCE_SCHEMA = "iam_scope_2989_evidence"


def isolated_url(raw: str, schema: str = EVIDENCE_SCHEMA) -> str:
    """返回带 search_path 的连接串；PostgreSQL 下先确保 schema 存在。"""
    url = make_url(raw)
    if url.get_backend_name() != "postgresql":
        return raw
    engine = create_engine(raw)
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
    finally:
        engine.dispose()
    return url.update_query_dict(
        {"options": f"-csearch_path={schema},public"}
    ).render_as_string(hide_password=False)
