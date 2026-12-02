"""查询过滤：三档可见条数、租户隔离、软删除、分页统计与导出复用。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from app.iam.context import DataScope, ScopeContext
from app.iam.data_scope import (
    export_rows,
    paginate,
    scoped_count,
    scoped_select,
)
from app.iam.errors import ScopeConfigurationError
from app.models.probe import ProbeRecord
from app.probe.seed import ORG_ID, SITE_A_ID, SITE_B_ID, USERS, probe_context
from tests.fixtures_models import DocRecord


def test_self_scope_sees_only_own_three_records(session):
    """AC1：self 档位只看到本人 3 条。"""
    ctx = probe_context("self")
    assert scoped_count(session, ProbeRecord, ctx) == 3
    owners = {row.owner_id for row in session.scalars(scoped_select(ProbeRecord, ctx))}
    assert owners == {USERS["a1"]}


def test_site_scope_sees_six_records_of_own_site(session):
    """AC1：site 档位看到本会所 2 名员工共 6 条。"""
    ctx = probe_context("site")
    assert scoped_count(session, ProbeRecord, ctx) == 6
    sites = {row.site_id for row in session.scalars(scoped_select(ProbeRecord, ctx))}
    assert sites == {SITE_A_ID}


def test_org_scope_sees_all_twelve_records(session):
    """AC1：org 档位看到集团内 2 个会所共 12 条。"""
    ctx = probe_context("org")
    assert scoped_count(session, ProbeRecord, ctx) == 12
    sites = {row.site_id for row in session.scalars(scoped_select(ProbeRecord, ctx))}
    assert sites == {SITE_A_ID, SITE_B_ID}


def test_org_scope_never_crosses_tenant(session):
    """租户隔离优先于档位：别的集团即使在 org 档位也不可见。"""
    other_org = uuid.uuid4()
    session.add(
        DocRecord(
            id=uuid.uuid4(),
            org_id=other_org,
            site_id=SITE_A_ID,
            owner_id=USERS["a1"],
            title="other tenant doc",
        )
    )
    session.commit()

    ctx = probe_context("org")
    assert scoped_count(session, DocRecord, ctx) == 0


def test_soft_deleted_records_are_excluded(session):
    """软删除记录不进入任何档位的列表与统计。"""
    session.add(
        DocRecord(
            id=uuid.uuid4(),
            org_id=ORG_ID,
            site_id=SITE_A_ID,
            owner_id=USERS["a1"],
            title="deleted doc",
            deleted_at=datetime.now(timezone.utc),
        )
    )
    session.commit()

    ctx = probe_context("self")
    assert scoped_count(session, DocRecord, ctx) == 0


@pytest.mark.parametrize("code,expected", [("self", 3), ("site", 6), ("org", 12)])
def test_pagination_total_equals_scoped_count(session, code, expected):
    """AC4：分页 total 只统计范围内数据，与范围内实际条数一致。"""
    ctx = probe_context(code)
    page = paginate(session, ProbeRecord, ctx, page=1, page_size=2)
    assert page.total == expected
    assert len(page.items) == min(2, expected)
    assert page.pages == (expected + 1) // 2


def test_pagination_second_page_keeps_total(session):
    """翻页不改变 total；越界页返回空列表但 total 仍是范围内总数。"""
    ctx = probe_context("self")
    first = paginate(session, ProbeRecord, ctx, page=1, page_size=2)
    second = paginate(session, ProbeRecord, ctx, page=2, page_size=2)
    beyond = paginate(session, ProbeRecord, ctx, page=9, page_size=2)

    assert (len(first.items), len(second.items)) == (2, 1)
    assert beyond.items == []
    assert first.total == second.total == beyond.total == 3


def test_export_and_aggregate_reuse_same_filter(session):
    """导出与聚合统计复用同一过滤函数，条数与列表 total 完全一致。"""
    for code in ("self", "site", "org"):
        ctx = probe_context(code)
        exported = export_rows(session, ProbeRecord, ctx)
        assert len(exported) == scoped_count(session, ProbeRecord, ctx)
        assert len(exported) == paginate(session, ProbeRecord, ctx, page=1, page_size=100).total


def test_site_scope_without_site_id_is_configuration_error():
    """site 档位缺少 site_id 属于配置错误，不做静默降级。"""
    with pytest.raises(ScopeConfigurationError):
        ScopeContext(
            user_id=USERS["a1"],
            org_id=ORG_ID,
            site_id=None,
            data_scope=DataScope.SITE,
        )


def test_scope_accepts_plain_string_value():
    """权限中心下发的 data_scope 是字符串，上下文负责收敛成枚举。"""
    ctx = ScopeContext(
        user_id=USERS["a1"],
        org_id=ORG_ID,
        site_id=SITE_A_ID,
        data_scope="site",
    )
    assert ctx.data_scope is DataScope.SITE
