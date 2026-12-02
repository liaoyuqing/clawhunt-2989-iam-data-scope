"""回归探针路由，只在 APP_ENV=test 时由 create_app 挂载。"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_session
from app.iam.data_scope import (
    check_object_scope,
    guard_owner_assignment,
    paginate,
    resolve_site_id,
    scoped_select,
)
from app.iam.errors import NotFoundError
from app.models.probe import ProbeRecord
from app.probe.seed import probe_context

router = APIRouter(prefix="/__probe__", tags=["probe"])


class RecordCreate(BaseModel):
    """创建探针记录；site_id 不传则取当前会所。"""

    title: str = Field(min_length=1, max_length=200)
    site_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None


class RecordPatch(BaseModel):
    """局部更新；只处理显式传入的字段。"""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    owner_id: uuid.UUID | None = None


def _serialize(record: ProbeRecord) -> dict[str, str]:
    return {
        "id": str(record.id),
        "org_id": str(record.org_id),
        "site_id": str(record.site_id),
        "owner_id": str(record.owner_id),
        "title": record.title,
    }


@router.get("/{code}/records")
def list_records(
    code: str,
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> dict:
    """按权限点范围过滤后分页返回；total 只统计范围内数据。"""
    ctx = probe_context(code)
    settings = request.app.state.settings
    result = paginate(
        session,
        ProbeRecord,
        ctx,
        page=page,
        page_size=page_size,
        max_page_size=settings.max_page_size,
    )
    return {
        "scope": code,
        "page": result.page,
        "page_size": result.page_size,
        "pages": result.pages,
        "total": result.total,
        "items": [_serialize(item) for item in result.items],
    }


@router.get("/{code}/records/{record_id}")
def read_record(
    code: str,
    record_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> dict:
    """单条读取；不在范围内返回 404，与“记录不存在”不可区分。"""
    ctx = probe_context(code)
    record = session.get(ProbeRecord, record_id)
    check_object_scope(record, ctx, session)
    return _serialize(record)


@router.post("/{code}/records", status_code=201)
def create_record(
    code: str,
    body: RecordCreate,
    session: Session = Depends(get_session),
) -> dict:
    """创建记录：site_id 默认取当前会所，self 范围不得指定他人为归属。"""
    ctx = probe_context(code)
    guard_owner_assignment(body.owner_id, ctx)
    record = ProbeRecord(
        id=uuid.uuid4(),
        org_id=ctx.org_id,
        site_id=resolve_site_id(body.site_id, ctx),
        owner_id=body.owner_id or ctx.user_id,
        title=body.title,
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return _serialize(record)


@router.patch("/{code}/records/{record_id}")
def patch_record(
    code: str,
    record_id: uuid.UUID,
    body: RecordPatch,
    session: Session = Depends(get_session),
) -> dict:
    """局部更新：先做范围校验（404），再校验归属变更（403）。"""
    ctx = probe_context(code)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="至少需要提供一个可更新字段")
    if "owner_id" in changes and changes["owner_id"] is None:
        raise HTTPException(status_code=422, detail="owner_id 不能为 null")

    record = session.get(ProbeRecord, record_id)
    check_object_scope(record, ctx, session)
    guard_owner_assignment(changes.get("owner_id"), ctx)

    if "owner_id" in changes:
        record.owner_id = changes["owner_id"]
    if "title" in changes:
        record.title = changes["title"]

    session.flush()
    visible = session.scalar(
        scoped_select(ProbeRecord, ctx).where(ProbeRecord.id == record.id)
    )
    if visible is None:
        session.rollback()
        raise NotFoundError()
    session.commit()
    session.refresh(record)
    return _serialize(record)
