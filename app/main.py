"""应用装配：配置、数据范围模型校验、异常映射、按环境挂载探针。"""

from __future__ import annotations

from collections.abc import Sequence

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import Settings, load_settings
from app.db import Database
from app.iam.data_scope import validate_scope_models
from app.iam.errors import (
    ForbiddenError,
    NotFoundError,
    PermissionDeniedError,
    ScopeConfigurationError,
)
from app.models import scope_models
from app.probe.routes import router as probe_router


def create_app(
    settings: Settings | None = None,
    scope_model_list: Sequence[type] | None = None,
    database: Database | None = None,
) -> FastAPI:
    """装配应用。

    scope_model_list 允许测试注入不合规模型，用来验证启动期配置校验。
    """
    settings = settings or load_settings()
    validate_scope_models(
        scope_model_list if scope_model_list is not None else scope_models()
    )

    application = FastAPI(
        title="Member Space IAM Data Scope",
        version="1.0.0",
        description="本人 / 本会所 / 集团三档数据范围过滤器",
    )
    application.state.settings = settings
    application.state.db = database or Database(
        settings.database_url, echo=settings.sql_echo
    )

    @application.exception_handler(NotFoundError)
    async def _not_found(request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": exc.detail})

    @application.exception_handler(ForbiddenError)
    async def _forbidden(request: Request, exc: ForbiddenError) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": exc.detail})

    @application.exception_handler(PermissionDeniedError)
    async def _denied(
        request: Request, exc: PermissionDeniedError
    ) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": exc.detail})

    @application.exception_handler(ScopeConfigurationError)
    async def _misconfigured(
        request: Request, exc: ScopeConfigurationError
    ) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @application.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "app_env": settings.app_env}

    if settings.is_test:
        application.include_router(probe_router)

    return application


app = create_app()
