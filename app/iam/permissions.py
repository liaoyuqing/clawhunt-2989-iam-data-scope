"""权限点解析（对接点）。

真实系统里 require_permission 由权限中心实现，返回该权限点绑定的 data_scope。
本单不依赖权限中心，这里保留同签名的最小实现：调用方传入已解析的授权集合，
由 require_permission 组装 ScopeContext，供 data_scope.py 使用。
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.iam.context import DataScope, ScopeContext
from app.iam.errors import PermissionDeniedError


@dataclass(frozen=True)
class Principal:
    """已认证主体：身份、所属租户/会所，以及权限点 → 数据范围的授权集合。"""

    user_id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID | None
    grants: Mapping[str, DataScope] = field(default_factory=dict)


def require_permission(code: str, principal: Principal) -> ScopeContext:
    """解析权限点并返回数据范围上下文；未授权抛 PermissionDeniedError（403）。"""
    scope = principal.grants.get(code)
    if scope is None:
        raise PermissionDeniedError(f"权限点 {code} 未授权")
    return ScopeContext(
        user_id=principal.user_id,
        org_id=principal.org_id,
        site_id=principal.site_id,
        data_scope=scope,
    )
