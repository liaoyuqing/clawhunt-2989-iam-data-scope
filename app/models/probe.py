"""仅测试库使用的探针表。"""

from __future__ import annotations

import uuid

from sqlalchemy import String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProbeRecord(Base):
    """回归测试探针记录：1 个集团、2 个会所、每会所 2 名员工、每人 3 条。

    只用于验证三档数据范围的可见条数与读写约束，不承载任何业务语义。
    """

    __tablename__ = "probe_records"
    __owner_field__ = "owner_id"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
