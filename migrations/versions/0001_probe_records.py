"""创建探针表 probe_records（仅测试库）。

Revision ID: 0001_probe_records
Revises:
Create Date: 2026-12-02
"""

from __future__ import annotations

import os

import sqlalchemy as sa
from alembic import op

revision = "0001_probe_records"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """建表；APP_ENV=prod 时直接拒绝，避免探针表流入生产库。"""
    if (os.getenv("APP_ENV") or "").strip().lower() == "prod":
        raise RuntimeError(
            "probe_records 仅用于测试库，APP_ENV=prod 时禁止执行该迁移"
        )
    op.create_table(
        "probe_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_probe_records_scope",
        "probe_records",
        ["org_id", "site_id", "owner_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_probe_records_scope", table_name="probe_records")
    op.drop_table("probe_records")
