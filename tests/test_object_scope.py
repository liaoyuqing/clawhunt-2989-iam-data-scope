"""单条记录校验：越权读取返回 404、归属变更返回 403、协作人与写入默认值。"""

from __future__ import annotations

import uuid

import pytest

from app.iam.data_scope import (
    check_object_scope,
    guard_owner_assignment,
    resolve_site_id,
    scoped_count,
)
from app.iam.errors import ForbiddenError, NotFoundError
from app.models.probe import ProbeRecord
from app.probe.seed import ORG_ID, SITE_A_ID, SITE_B_ID, USERS, probe_context, record_id
from tests.fixtures_models import DocCollaborator, DocRecord


def test_self_scope_reads_own_record(session):
    """本人记录正常返回，不抛异常。"""
    ctx = probe_context("self")
    own = session.get(ProbeRecord, record_id("a1", 1))
    check_object_scope(own, ctx, session)
    assert own.owner_id == USERS["a1"]


def test_self_scope_reads_other_record_as_not_found(session):
    """AC2：self 员工读取同会所他人的记录返回 404，而不是 403。"""
    ctx = probe_context("self")
    other = session.get(ProbeRecord, record_id("a2", 1))
    with pytest.raises(NotFoundError):
        check_object_scope(other, ctx, session)


def test_site_scope_reads_other_site_as_not_found(session):
    """site 档位读取另一会所记录同样是 404。"""
    ctx = probe_context("site")
    other_site = session.get(ProbeRecord, record_id("b1", 1))
    with pytest.raises(NotFoundError):
        check_object_scope(other_site, ctx, session)


def test_org_scope_reads_any_site_of_the_tenant(session):
    """org 档位可读集团内任一会所记录。"""
    ctx = probe_context("org")
    for user_key in ("a1", "b1"):
        record = session.get(ProbeRecord, record_id(user_key, 1))
        check_object_scope(record, ctx, session)


def test_cross_tenant_record_is_not_found(session):
    """跨集团记录即使 org 档位也按不存在处理。"""
    foreign = ProbeRecord(
        id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        site_id=SITE_A_ID,
        owner_id=USERS["a1"],
        title="foreign record",
    )
    session.add(foreign)
    session.commit()

    ctx = probe_context("org")
    with pytest.raises(NotFoundError):
        check_object_scope(foreign, ctx, session)


def test_self_scope_cannot_assign_another_owner():
    """AC3：self 员工把 owner_id 改成他人返回 403。"""
    ctx = probe_context("self")
    with pytest.raises(ForbiddenError):
        guard_owner_assignment(USERS["a2"], ctx)


def test_self_scope_may_assign_self_as_owner():
    """归属保持不变是允许的。"""
    ctx = probe_context("self")
    guard_owner_assignment(USERS["a1"], ctx)
    guard_owner_assignment(None, ctx)


def test_site_and_org_scope_may_assign_owner():
    """site / org 档位的管理岗可以在集团内调整归属。"""
    guard_owner_assignment(USERS["a2"], probe_context("site"))
    guard_owner_assignment(USERS["b2"], probe_context("org"))


def test_collaborator_can_read_shared_record(session):
    """声明 __collaborator_table__ 后，协作人也在 self 档位可见。"""
    doc = DocRecord(
        id=uuid.uuid4(),
        org_id=ORG_ID,
        site_id=SITE_A_ID,
        owner_id=USERS["a2"],
        title="shared doc",
    )
    session.add(doc)
    session.flush()
    session.add(
        DocCollaborator(id=uuid.uuid4(), record_id=doc.id, user_id=USERS["a1"])
    )
    session.commit()

    ctx = probe_context("self")
    assert scoped_count(session, DocRecord, ctx) == 1
    check_object_scope(doc, ctx, session)


def test_non_collaborator_still_cannot_read(session):
    """没有协作关系的记录对 self 员工仍是 404。"""
    doc = DocRecord(
        id=uuid.uuid4(),
        org_id=ORG_ID,
        site_id=SITE_A_ID,
        owner_id=USERS["a2"],
        title="private doc",
    )
    session.add(doc)
    session.commit()

    ctx = probe_context("self")
    with pytest.raises(NotFoundError):
        check_object_scope(doc, ctx, session)


def test_site_id_defaults_to_current_site():
    """写入未带 site_id 时取当前会所。"""
    assert resolve_site_id(None, probe_context("self")) == SITE_A_ID
    assert resolve_site_id(None, probe_context("org")) == SITE_B_ID


def test_site_scope_cannot_write_to_another_site():
    """site 档位的写入不得落到别的会所。"""
    with pytest.raises(ForbiddenError):
        resolve_site_id(SITE_B_ID, probe_context("site"))
