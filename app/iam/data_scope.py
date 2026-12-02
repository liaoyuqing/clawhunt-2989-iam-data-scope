"""数据范围过滤器：把 require_permission 返回的 data_scope 转成 SQLAlchemy 查询条件。

三档语义：
- ``self``：仅本人记录；模型可声明 ``__collaborator_table__``，让协作人一并可见。
- ``site``：本会所记录（``site_id`` 相等）。
- ``org``：本集团内全部会所记录，只受租户（``org_id``）过滤。

模型约定（README「模型声明方式」有完整示例）：
- 必须含 ``org_id`` 与 ``site_id``；
- 归属字段默认 ``owner_id``，可用类属性 ``__owner_field__ = \"...\"`` 改名；
- 可选 ``__collaborator_table__ = <协作表类>``，协作表需含 ``record_id`` 与 ``user_id``；
- 含 ``deleted_at`` 的模型自动排除软删除记录。

所有列表、导出、聚合统计都复用 ``scoped_select``，避免出现第二套过滤逻辑。
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.iam.context import DataScope, ScopeContext
from app.iam.errors import ForbiddenError, NotFoundError, ScopeConfigurationError

TENANT_FIELD = "org_id"
SITE_FIELD = "site_id"
DEFAULT_OWNER_FIELD = "owner_id"
OWNER_FIELD_ATTR = "__owner_field__"
COLLABORATOR_TABLE_ATTR = "__collaborator_table__"
COLLABORATOR_RECORD_FIELD = "record_id"
COLLABORATOR_USER_FIELD = "user_id"
SOFT_DELETE_FIELD = "deleted_at"


def _attr(model: type, name: str, *, role: str, required: bool = True) -> Any:
    """取模型上的列；缺失时按 required 决定抛配置错误还是返回 None。"""
    value = getattr(model, name, None)
    if value is None:
        if required:
            raise ScopeConfigurationError(
                f"{model.__name__} 缺少{role}列 {name!r}，无法参与数据范围过滤"
            )
        return None
    return value


def owner_field_name(model: type) -> str:
    """归属字段名：优先类属性 __owner_field__，否则默认 owner_id。"""
    return getattr(model, OWNER_FIELD_ATTR, DEFAULT_OWNER_FIELD)


def tenant_column(model: type) -> Any:
    """租户列；任何档位都先按它过滤，跨集团永远不可见。"""
    return _attr(model, TENANT_FIELD, role="租户")


def site_column(model: type) -> Any:
    """会所列；site 档位按它等值过滤。"""
    return _attr(model, SITE_FIELD, role="会所")


def owner_column(model: type) -> Any:
    """归属列；self 档位按它比对当前用户。"""
    return _attr(model, owner_field_name(model), role="归属")


def scoped_select(model: type, ctx: ScopeContext) -> Select:
    """按 ctx 的数据范围返回过滤后的 select(model)。"""
    stmt = select(model).where(tenant_column(model) == ctx.org_id)

    soft_delete = _attr(model, SOFT_DELETE_FIELD, role="软删除", required=False)
    if soft_delete is not None:
        stmt = stmt.where(soft_delete.is_(None))

    if ctx.data_scope is DataScope.SELF:
        conditions = [owner_column(model) == ctx.user_id]
        collaborator_table = getattr(model, COLLABORATOR_TABLE_ATTR, None)
        if collaborator_table is not None:
            record_col = _attr(
                collaborator_table, COLLABORATOR_RECORD_FIELD, role="协作记录外键"
            )
            user_col = _attr(collaborator_table, COLLABORATOR_USER_FIELD, role="协作人")
            conditions.append(
                model.id.in_(select(record_col).where(user_col == ctx.user_id))
            )
        stmt = stmt.where(or_(*conditions))
    elif ctx.data_scope is DataScope.SITE:
        stmt = stmt.where(site_column(model) == ctx.require_site())
    elif ctx.data_scope is DataScope.ORG:
        pass
    else:  # pragma: no cover - DataScope 是封闭枚举，这里只防御未来新增档位
        raise ScopeConfigurationError(f"未知数据范围：{ctx.data_scope!r}")

    return stmt


def scoped_count(session: Session, model: type, ctx: ScopeContext) -> int:
    """范围内总条数；分页 total 与导出/聚合统计都走这里。"""
    subquery = (
        scoped_select(model, ctx)
        .with_only_columns(model.id)
        .order_by(None)
        .subquery()
    )
    return int(session.scalar(select(func.count()).select_from(subquery)) or 0)


@dataclass(frozen=True)
class Page:
    """分页结果；total 是范围内总条数，不是本次返回条数。"""

    items: Sequence[Any]
    total: int
    page: int
    page_size: int

    @property
    def pages(self) -> int:
        if self.page_size <= 0:
            return 0
        return (self.total + self.page_size - 1) // self.page_size


def paginate(
    session: Session,
    model: type,
    ctx: ScopeContext,
    page: int = 1,
    page_size: int = 20,
    max_page_size: int = 100,
) -> Page:
    """范围内分页；页码与页大小做边界收敛，total 恒为范围内总数。"""
    if page < 1:
        raise ValueError("page 必须大于等于 1")
    page_size = max(1, min(page_size, max_page_size))
    total = scoped_count(session, model, ctx)
    stmt = (
        scoped_select(model, ctx)
        .order_by(model.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = list(session.scalars(stmt))
    return Page(items=items, total=total, page=page, page_size=page_size)


def export_rows(session: Session, model: type, ctx: ScopeContext) -> list[Any]:
    """导出复用同一过滤函数，不分页，但范围与列表接口完全一致。"""
    return list(session.scalars(scoped_select(model, ctx).order_by(model.id)))


def check_object_scope(
    obj: Any, ctx: ScopeContext, session: Session | None = None
) -> None:
    """单条记录的读取/更新/删除校验；不满足抛 NotFoundError（404）。

    session 仅在模型声明了协作表时需要传入：协作人可见的记录要先查协作关系。
    """
    if obj is None:
        raise NotFoundError()

    model = type(obj)
    if getattr(obj, TENANT_FIELD, None) != ctx.org_id:
        raise NotFoundError()
    if getattr(obj, SOFT_DELETE_FIELD, None) is not None:
        raise NotFoundError()

    if ctx.data_scope is DataScope.SELF:
        if getattr(obj, owner_field_name(model), None) == ctx.user_id:
            return
        if session is not None and is_collaborator(session, obj, ctx):
            return
        raise NotFoundError()

    if ctx.data_scope is DataScope.SITE:
        if getattr(obj, SITE_FIELD, None) != ctx.require_site():
            raise NotFoundError()


def is_collaborator(session: Session, obj: Any, ctx: ScopeContext) -> bool:
    """判断 ctx.user_id 是否为该记录的协作人。"""
    table = getattr(type(obj), COLLABORATOR_TABLE_ATTR, None)
    if table is None:
        return False
    record_col = _attr(table, COLLABORATOR_RECORD_FIELD, role="协作记录外键")
    user_col = _attr(table, COLLABORATOR_USER_FIELD, role="协作人")
    found = session.scalar(
        select(func.count())
        .select_from(table)
        .where(record_col == obj.id, user_col == ctx.user_id)
    )
    return bool(found)


def resolve_site_id(requested: uuid.UUID | None, ctx: ScopeContext) -> uuid.UUID:
    """写入时的 site_id：未显式给出就取当前会所；site 档位不得写到别的会所。"""
    if requested is not None:
        if ctx.data_scope is DataScope.SITE and requested != ctx.site_id:
            raise ForbiddenError("site 范围的写入不能落到其它会所")
        return requested
    return ctx.require_site()


def guard_owner_assignment(new_owner_id: uuid.UUID | None, ctx: ScopeContext) -> None:
    """self 范围的员工不得把记录归属改成他人；site/org 档位不受此限。"""
    if new_owner_id is None:
        return
    if ctx.data_scope is DataScope.SELF and new_owner_id != ctx.user_id:
        raise ForbiddenError("self 范围不能把记录归属改为其他员工")


def validate_scope_models(models: Iterable[type]) -> None:
    """启动期校验：缺 site_id / 租户 / 归属字段的模型直接拒绝启动。"""
    problems: list[str] = []
    seen: set[type] = set()
    for model in models:
        if model in seen:
            continue
        seen.add(model)
        name = getattr(model, "__name__", repr(model))
        if not hasattr(model, TENANT_FIELD):
            problems.append(f"{name} 缺少租户列 {TENANT_FIELD!r}")
        if not hasattr(model, SITE_FIELD):
            problems.append(f"{name} 缺少会所列 {SITE_FIELD!r}")
        owner_name = owner_field_name(model)
        if not hasattr(model, owner_name):
            problems.append(
                f"{name} 缺少归属列 {owner_name!r}（可用类属性 __owner_field__ 指定）"
            )
        collaborator_table = getattr(model, COLLABORATOR_TABLE_ATTR, None)
        if collaborator_table is not None:
            for field_name, role in (
                (COLLABORATOR_RECORD_FIELD, "协作记录外键"),
                (COLLABORATOR_USER_FIELD, "协作人"),
            ):
                if not hasattr(collaborator_table, field_name):
                    problems.append(
                        f"{name} 的协作表缺少{role}列 {field_name!r}"
                    )
    if problems:
        raise ScopeConfigurationError(
            "数据范围模型配置错误：" + "；".join(problems)
        )
