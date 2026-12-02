"""模型注册表。新增参与数据范围过滤的模型要加进 SCOPE_MODELS，启动期会统一校验。"""

from app.models.base import Base
from app.models.probe import ProbeRecord

SCOPE_MODELS: tuple[type, ...] = (ProbeRecord,)


def scope_models() -> list[type]:
    """返回需要在启动阶段做数据范围配置校验的模型。"""
    return list(SCOPE_MODELS)


__all__ = ["Base", "ProbeRecord", "SCOPE_MODELS", "scope_models"]
