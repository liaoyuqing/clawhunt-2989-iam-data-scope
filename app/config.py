"""运行配置：一律从环境变量读取，不在代码里落任何连接串或密钥。"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_DATABASE_URL = "sqlite+pysqlite:///./var/app.db"
VALID_ENVS = ("test", "dev", "prod")


@dataclass(frozen=True)
class Settings:
    """应用配置。APP_ENV 决定是否挂载仅测试用的探针路由。"""

    app_env: str = "prod"
    database_url: str = DEFAULT_DATABASE_URL
    sql_echo: bool = False
    default_page_size: int = 20
    max_page_size: int = 100

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"


def _flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def load_settings() -> Settings:
    """从环境变量装载配置；非法 APP_ENV 直接拒绝启动。"""
    app_env = (os.getenv("APP_ENV") or "prod").strip().lower()
    if app_env not in VALID_ENVS:
        raise ValueError(
            "APP_ENV 取值非法：" + repr(app_env) + "，允许 " + "/".join(VALID_ENVS)
        )
    database_url = (os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL).strip()
    return Settings(
        app_env=app_env,
        database_url=database_url,
        sql_echo=_flag("SQL_ECHO"),
        default_page_size=int(os.getenv("DEFAULT_PAGE_SIZE") or 20),
        max_page_size=int(os.getenv("MAX_PAGE_SIZE") or 100),
    )