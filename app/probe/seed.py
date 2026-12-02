"""探针测试数据与探针身份。

固定数据：1 个集团、2 个会所、每会所 2 名员工、每人 3 条记录，共 12 条。
UUID 由 uuid5 派生，重复播种结果稳定，便于测试断言与人工核对。
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.iam.context import DataScope, ScopeContext
from app.iam.errors import NotFoundError
from app.iam.permissions import Principal, require_permission
from app.models.probe import ProbeRecord

_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt/2989/probe")

ORG_ID = uuid.uuid5(_NAMESPACE, "org")
SITE_A_ID = uuid.uuid5(_NAMESPACE, "site/a")
SITE_B_ID = uuid.uuid5(_NAMESPACE, "site/b")

USERS: dict[str, uuid.UUID] = {
    "a1": uuid.uuid5(_NAMESPACE, "user/a1"),
    "a2": uuid.uuid5(_NAMESPACE, "user/a2"),
    "b1": uuid.uuid5(_NAMESPACE, "user/b1"),
    "b2": uuid.uuid5(_NAMESPACE, "user/b2"),
}

USER_SITE: dict[str, uuid.UUID] = {
    "a1": SITE_A_ID,
    "a2": SITE_A_ID,
    "b1": SITE_B_ID,
    "b2": SITE_B_ID,
}

RECORDS_PER_USER = 3


def record_id(user_key: str, index: int) -> uuid.UUID:
    """探针记录 id：按员工与序号派生，测试可直接引用。"""
    return uuid.uuid5(_NAMESPACE, f"record/{user_key}/{index}")


def seed_probe_data(session: Session) -> int:
    """清空并重建探针数据，返回写入条数（12）。"""
    session.execute(delete(ProbeRecord))
    rows: list[ProbeRecord] = []
    for user_key, user_id in USERS.items():
        site_id = USER_SITE[user_key]
        for index in range(1, RECORDS_PER_USER + 1):
            rows.append(
                ProbeRecord(
                    id=record_id(user_key, index),
                    org_id=ORG_ID,
                    site_id=site_id,
                    owner_id=user_id,
                    title=f"probe record {user_key}-{index}",
                )
            )
    session.add_all(rows)
    session.commit()
    return len(rows)


def _principal(user_key: str, code: str, scope: DataScope) -> Principal:
    return Principal(
        user_id=USERS[user_key],
        org_id=ORG_ID,
        site_id=USER_SITE[user_key],
        grants={code: scope},
    )


PROBE_CODES: dict[str, tuple[str, DataScope]] = {
    "self": ("a1", DataScope.SELF),
    "site": ("a2", DataScope.SITE),
    "org": ("b1", DataScope.ORG),
}


def probe_context(code: str) -> ScopeContext:
    """把探针代码解析成数据范围上下文；未知代码按 404 处理，不暴露有效取值。"""
    entry = PROBE_CODES.get(code)
    if entry is None:
        raise NotFoundError("probe code not found")
    user_key, scope = entry
    return require_permission(f"probe.records.{code}", _principal(user_key, f"probe.records.{code}", scope))
