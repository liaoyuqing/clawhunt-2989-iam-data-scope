# 会员空间平台 · 数据范围过滤器（本人 / 本会所 / 集团）

工单 2989（backend / hard）。本仓库交付 `app/iam/data_scope.py`：把权限中心下发的 `data_scope` 转成 SQLAlchemy 查询条件，并提供单条记录校验、写入默认值、启动期模型配置校验，以及仅测试环境挂载的回归探针。

三档范围：

| 档位 | 可见范围 | 过滤条件 |
| --- | --- | --- |
| `self` | 本人记录；声明了协作表的模型还包含协作人记录 | `owner_id = ctx.user_id`（或 `__owner_field__` 指定的列）`OR id IN (协作表)` |
| `site` | 本会所全部记录 | `site_id = ctx.site_id` |
| `org` | 本集团内全部会所记录 | 只受 `org_id = ctx.org_id` 租户过滤 |

任何档位都先叠加租户过滤与软删除过滤（模型含 `deleted_at` 时），跨集团数据在任何档位都不可见。

## 目录结构

```
app/
  config.py              运行配置，只从环境变量读取
  db.py                  engine / session 工厂与 FastAPI 依赖
  main.py                create_app：模型校验、异常映射、按环境挂载探针
  iam/
    context.py           DataScope 枚举与 ScopeContext
    errors.py            ScopeConfigurationError / NotFoundError / ForbiddenError
    permissions.py       require_permission 对接点（同签名最小实现）
    data_scope.py        本单核心：scoped_select / check_object_scope 等
  models/
    base.py              声明式基类
    probe.py             仅测试库的探针表 probe_records
  probe/
    seed.py              探针数据与探针身份
    routes.py            探针路由（APP_ENV=test 才挂载）
migrations/              Alembic 迁移（探针表）
scripts/                 可复跑的取证脚本
tests/                   pytest 用例
docs/checks/             真实运行输出（本 README 的证据索引）
```

## 运行环境

- Python 3.11+
- PostgreSQL 16（首选；实测 16.16）；本机没有 PostgreSQL 时可用 SQLite 降级，差异见文末「已知边界」
- 依赖见 `requirements.txt`：FastAPI 0.115.6、SQLAlchemy 2.0.36、Alembic 1.14.0、psycopg 3.2.3、pytest 8.3.4、httpx 0.27.2

## 安装

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 配置

所有配置只从环境变量读取，代码与仓库不含任何连接串或口令。可参考 `.env.example`：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_ENV` | `prod` | `test` 时挂载探针路由；`prod` 时探针不存在 |
| `DATABASE_URL` | 本地 sqlite 文件 | SQLAlchemy 连接串，生产用 PostgreSQL 16 |
| `SQL_ECHO` | `false` | 是否打印 SQL |
| `DEFAULT_PAGE_SIZE` | `20` | 默认页大小 |
| `MAX_PAGE_SIZE` | `100` | 页大小上限 |

## 建表与启动

```
set APP_ENV=test
set DATABASE_URL=postgresql+psycopg://app_user:change-me@db.internal.example:5432/member_space
python -m alembic upgrade head
python -m uvicorn app.main:app --port 8000
```

健康检查 `GET /healthz` 返回 `{"status": "ok", "app_env": "test"}`。

探针表 `probe_records` 只用于测试库：迁移在 `APP_ENV=prod` 时直接拒绝执行，避免测试表流入生产。

## 测试

```
python -m pytest -v
```

实测结果：**45 passed**（PostgreSQL 16.16 与 SQLite 两条路径各 45 条，全绿）。原始输出：

- `docs/checks/pytest-postgresql16.log` — PostgreSQL 16.16 上的完整 `pytest -v` 输出，末行 `45 passed`
- `docs/checks/pytest-sqlite-fallback.log` — 无 PostgreSQL 时 SQLite 降级路径的同一套用例

测试库连接串同样从 `DATABASE_URL` 读取；未设置时用仓库根目录的临时 sqlite 文件，用例会在独立 schema 中建表、播种、清理。

## 模型声明方式

参与数据范围过滤的模型必须含 `org_id` 与 `site_id`，归属字段默认 `owner_id`：

```python
import uuid
from sqlalchemy import String, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class Contract(Base):
    __tablename__ = "contracts"
    __owner_field__ = "owner_id"              # 可省略，默认就是 owner_id
    __collaborator_table__ = ContractMember   # 可选：声明后协作人也可见

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
```

约定：

- 归属字段改名用类属性 `__owner_field__ = "author_id"`；
- 协作表需含 `record_id`（指向记录主键）与 `user_id`（协作人）；
- 模型含 `deleted_at` 时自动排除软删除记录；
- 新模型要登记到 `app/models/__init__.py` 的 `SCOPE_MODELS`，启动时统一校验；缺 `site_id`、缺租户列或归属列都会在 `create_app()` 阶段抛 `ScopeConfigurationError`，进程不会带病启动。

## 核心用法

```python
from app.iam import (
    check_object_scope,
    guard_owner_assignment,
    paginate,
    require_permission,
    resolve_site_id,
    scoped_select,
)

ctx = require_permission("contract.read", principal)   # 权限中心对接点
stmt = scoped_select(Contract, ctx)                    # 列表 / 导出 / 聚合共用
page = paginate(session, Contract, ctx, page=1, page_size=20)  # total 只统计范围内
check_object_scope(record, ctx, session)               # 越权读取抛 404
guard_owner_assignment(new_owner_id, ctx)              # self 档位改他人归属抛 403
site_id = resolve_site_id(body.site_id, ctx)           # 写入默认取当前会所
```

`NotFoundError` / `ForbiddenError` / `PermissionDeniedError` 由 `create_app()` 统一映射为 404 / 403 / 403，响应体只含 `detail`，不泄露记录是否存在。

## 回归探针（仅 `APP_ENV=test`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/__probe__/{code}/records?page=&page_size=` | 按该权限点范围过滤后分页返回，`total` 为范围内总数 |
| GET | `/__probe__/{code}/records/{id}` | 单条读取，越权返回 404 |
| POST | `/__probe__/{code}/records` | 创建，`site_id` 默认取当前会所 |
| PATCH | `/__probe__/{code}/records/{id}` | 改 `title` 或 `owner_id`，越权 404、self 改归属 403 |

`code` 取 `self` / `site` / `org`，分别对应三档权限点。探针数据固定为：1 个集团、2 个会所、每会所 2 名员工、每人 3 条记录，共 12 条，三档可见条数应为 3 / 6 / 12。

## 验收条款对照

| AC | 要求 | 用例 | 实测 |
| --- | --- | --- | --- |
| 1 | 三档探针列表可见条数 3 / 6 / 12 | `tests/test_probe_api.py::test_list_returns_scoped_counts`（参数化 3 条）、`tests/test_scope_filters.py::test_self_scope_sees_only_own_three_records` 等 | 3 / 6 / 12 |
| 2 | self 员工读取他人记录返回 404 | `tests/test_probe_api.py::test_self_employee_reads_other_record_404`、`tests/test_object_scope.py::test_self_scope_reads_other_record_as_not_found` | 404 |
| 3 | self 员工把 owner_id 改为他人返回 403 | `tests/test_probe_api.py::test_self_employee_cannot_change_owner`、`tests/test_object_scope.py::test_self_scope_cannot_assign_another_owner` | 403，归属未变 |
| 4 | 分页 total 与范围内条数一致 | `tests/test_probe_api.py::test_pagination_total_matches_scoped_rows`、`tests/test_scope_filters.py::test_pagination_total_equals_scoped_count` | 3 / 6 / 12，翻页不变 |

另外覆盖：租户隔离、软删除、协作人可见、写入默认会所、site 档位不得跨会所写入、启动期模型校验、非 test 环境探针不挂载、迁移升级与回滚。

## 证据索引（`docs/checks/`）

| 文件 | 内容 |
| --- | --- |
| `environment.log` | Python、依赖版本与 `select version()` 实测输出 |
| `pytest-postgresql16.log` | PostgreSQL 16.16 上 `pytest -v` 全量输出，末行 `45 passed` |
| `pytest-sqlite-fallback.log` | SQLite 降级路径同一套用例输出，末行 `45 passed` |
| `alembic-postgresql16.log` | `alembic upgrade head` / `downgrade base` 真实日志、表名、列名与版本号 |
| `scope-counts.log` | 三档范围可见条数 3 / 6 / 12 的文本输出 |
| `ac-transcript.log` | 逐条 AC 的请求、状态码与可数结果，`failures=0` |

重跑取证：

```
set APP_ENV=test
set DATABASE_URL=postgresql+psycopg://app_user:change-me@db.internal.example:5432/member_space
python -m scripts.environment_report
python -m scripts.migration_evidence
python -m scripts.report_scope_counts
python -m scripts.ac_transcript
```

脚本在 PostgreSQL 上使用独立 schema（`iam_scope_2989_evidence` / `iam_scope_2989_mig`），不会碰 `public` 里的对象。

## 与既有系统的对接点

1. **权限中心**：`require_permission(code, principal)` 是唯一入口，返回 `ScopeContext(user_id, org_id, site_id, data_scope)`。真实系统替换该函数实现即可，`data_scope.py` 只依赖 `ScopeContext`。
2. **业务列表 / 导出 / 聚合**：统一调用 `scoped_select`，禁止另写过滤条件；分页用 `paginate`，导出用 `export_rows`，统计用 `scoped_count`。
3. **单条读写**：读取、更新、删除前调用 `check_object_scope`；更新归属前调用 `guard_owner_assignment`；创建时 `site_id` 走 `resolve_site_id`。
4. **审计与权限中心未接入**：本单不依赖外部服务，探针身份由 `app/probe/seed.py` 的固定映射提供，仅用于回归测试。

## 已知边界

- 探针身份是代码里的固定映射，不接真实登录态与令牌校验；生产不挂载探针。
- `check_object_scope` 对声明了协作表的模型需要传入 `session` 才能判定协作人；不传时只认归属人。
- SQLite 降级差异：无 schema 隔离、UUID 以 CHAR(32) 存储、无并发写约束、无原生 UUID 类型；生产必须使用 PostgreSQL 16。
- 分页 `total` 用 `COUNT(*)` 子查询实时统计，超大表下可改为估算或缓存，本单未实现。
- 迁移只创建探针表；正式业务表的迁移由各业务工单负责。
- 探针接口是测试夹具，不保证与正式接口的响应字段完全一致。

