"""数据范围枚举与请求上下文。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum

from app.iam.errors import ScopeConfigurationError


class DataScope(str, Enum):
    """三档数据范围。取值与权限中心下发的 data_scope 字符串一致。"""

    SELF = "self"
    SITE = "site"
    ORG = "org"


@dataclass(frozen=True)
class ScopeContext:
    """一次请求的数据范围上下文，由 require_permission 生成。"""

    user_id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID | None
    data_scope: DataScope

    def __post_init__(self) -> None:
        if not isinstance(self.data_scope, DataScope):
            object.__setattr__(self, "data_scope", DataScope(self.data_scope))
        if self.org_id is None:
            raise ScopeConfigurationError("数据范围上下文缺少 org_id")
        if self.data_scope is DataScope.SITE and self.site_id is None:
            raise ScopeConfigurationError("site 范围需要上下文携带 site_id")

    def require_site(self) -> uuid.UUID:
        """返回当前会所；缺失即配置错误，不做静默降级。"""
        if self.site_id is None:
            raise ScopeConfigurationError("site 范围需要上下文携带 site_id")
        return self.site_id
