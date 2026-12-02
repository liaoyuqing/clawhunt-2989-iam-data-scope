"""身份、权限与数据范围。"""

from app.iam.context import DataScope, ScopeContext
from app.iam.data_scope import (
    Page,
    check_object_scope,
    export_rows,
    guard_owner_assignment,
    is_collaborator,
    owner_field_name,
    paginate,
    resolve_site_id,
    scoped_count,
    scoped_select,
    validate_scope_models,
)
from app.iam.errors import (
    ForbiddenError,
    NotFoundError,
    PermissionDeniedError,
    ScopeConfigurationError,
)
from app.iam.permissions import Principal, require_permission

__all__ = [
    "DataScope",
    "ForbiddenError",
    "NotFoundError",
    "Page",
    "PermissionDeniedError",
    "Principal",
    "ScopeConfigurationError",
    "ScopeContext",
    "check_object_scope",
    "export_rows",
    "guard_owner_assignment",
    "is_collaborator",
    "owner_field_name",
    "paginate",
    "require_permission",
    "resolve_site_id",
    "scoped_count",
    "scoped_select",
    "validate_scope_models",
]
