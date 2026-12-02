"""IAM 领域异常；由 app.main 统一映射为 HTTP 状态码。"""

from __future__ import annotations


class ScopeConfigurationError(RuntimeError):
    """模型或上下文不满足数据范围约定。应用启动阶段抛出，进程不应继续启动。"""


class NotFoundError(Exception):
    """记录不存在或不在调用者数据范围内。统一映射 404，避免泄露记录是否存在。"""

    def __init__(self, detail: str = "record not found") -> None:
        super().__init__(detail)
        self.detail = detail


class ForbiddenError(Exception):
    """记录可见但操作不被允许（例如 self 范围把归属改给他人）。映射 403。"""

    def __init__(self, detail: str = "operation not permitted") -> None:
        super().__init__(detail)
        self.detail = detail


class PermissionDeniedError(Exception):
    """调用者不具备该权限点。映射 403。"""

    def __init__(self, detail: str = "permission denied") -> None:
        super().__init__(detail)
        self.detail = detail
