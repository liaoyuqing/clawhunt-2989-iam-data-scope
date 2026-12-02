"""测试专用模型：验证启动期配置校验与协作人可见性，不进入业务模型注册表。"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.models.base import Base


class DetachedBase(DeclarativeBase):
    """与业务 Base 分离，避免污染正式模型的 metadata。"""


class LegacyNote(DetachedBase):
    """历史表：既没有 site_id 也没有归属列，启动期应被拒绝。"""

    __tablename__ = "legacy_notes"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)


class RenamedOwnerRecord(DetachedBase):
    """合规表：归属字段改名为 author_id，由 __owner_field__ 声明。"""

    __tablename__ = "renamed_owner_records"
    __owner_field__ = "author_id"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)


class DocCollaborator(Base):
    """协作关系表：record_id + user_id，供 __collaborator_table__ 使用。"""

    __tablename__ = "doc_collaborators"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    record_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doc_records.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class DocRecord(Base):
    """带软删除与协作人的测试模型，用于验证 self 档位的扩展规则。"""

    __tablename__ = "doc_records"
    __owner_field__ = "owner_id"
    __collaborator_table__ = DocCollaborator

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
