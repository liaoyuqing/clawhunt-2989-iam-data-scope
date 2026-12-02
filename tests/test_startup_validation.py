"""启动期校验：缺列模型拒绝启动、探针只在 test 环境挂载。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.iam.errors import ScopeConfigurationError
from app.main import create_app
from tests.fixtures_models import LegacyNote, RenamedOwnerRecord


def test_model_without_site_and_owner_columns_is_rejected():
    """⑤：模型缺少 site_id 与归属字段时，启动阶段直接抛配置错误。"""
    with pytest.raises(ScopeConfigurationError) as excinfo:
        create_app(settings=Settings(app_env="test"), scope_model_list=[LegacyNote])

    message = str(excinfo.value)
    assert "LegacyNote" in message
    assert "site_id" in message
    assert "owner_id" in message


def test_custom_owner_field_is_accepted():
    """用 __owner_field__ 改名的模型可以通过启动校验。"""
    application = create_app(
        settings=Settings(app_env="test"),
        scope_model_list=[RenamedOwnerRecord],
    )
    assert application.state.settings.app_env == "test"


def test_default_scope_models_pass_validation():
    """仓库自带的模型注册表能正常启动。"""
    application = create_app(settings=Settings(app_env="test"))
    assert application.title.startswith("Member Space")


def test_probe_routes_are_mounted_in_test_env(client):
    """APP_ENV=test 时探针可用。"""
    assert client.get("/__probe__/self/records").status_code == 200


def test_probe_routes_are_absent_outside_test_env(database, database_url):
    """⑥：非 test 环境不挂载探针，路由表现为 404。"""
    production = create_app(
        settings=Settings(app_env="prod", database_url=database_url),
        database=database,
    )
    with TestClient(production) as test_client:
        assert test_client.get("/healthz").status_code == 200
        assert test_client.get("/__probe__/self/records").status_code == 404


def test_invalid_app_env_is_rejected(monkeypatch):
    """APP_ENV 取值非法时拒绝装配，避免误把探针带上生产。"""
    monkeypatch.setenv("APP_ENV", "staging")
    from app.config import load_settings

    with pytest.raises(ValueError):
        load_settings()
