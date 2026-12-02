"""声明式基类。"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """业务模型基类；探针模型与正式模型共用。"""

