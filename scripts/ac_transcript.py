"""逐条 AC 的接口取证：打印请求、状态码与可数结果，全部断言通过才退出 0。

用法：设置 DATABASE_URL 后执行 python -m scripts.ac_transcript
"""

from __future__ import annotations

import os
import sys
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import Uuid, String

from app.config import Settings
from app.db import Database
from app.iam.errors import ScopeConfigurationError
from app.main import create_app
from app.models import Base
from app.probe.seed import USERS, record_id, seed_probe_data
from scripts._isolation import isolated_url

FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str) -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{label}] {status} {detail}")
    if not condition:
        FAILURES.append(label)


class ScratchBase(DeclarativeBase):
    """仅用于演示启动期校验的临时模型基类。"""


class ScratchMissingSite(ScratchBase):
    """故意缺少 site_id 与归属列，用来证明启动期会拒绝。"""

    __tablename__ = "scratch_missing_site"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)


def main() -> int:
    url = (os.getenv("DATABASE_URL") or "").strip()
    if not url:
        print("DATABASE_URL 未设置", file=sys.stderr)
        return 2

    database = Database(isolated_url(url))
    Base.metadata.create_all(database.engine)
    with database.session() as session:
        seed_probe_data(session)
        if database.engine.dialect.name == "postgresql":
            print("server=" + session.execute(text("select version()")).scalar_one())

    settings = Settings(app_env="test", database_url=url)
    application = create_app(settings=settings, database=database)
    with TestClient(application) as client:
        for code, expected in (("self", 3), ("site", 6), ("org", 12)):
            response = client.get(
                f"/__probe__/{code}/records", params={"page_size": 100}
            )
            body = response.json()
            check(
                "AC1",
                response.status_code == 200
                and body["total"] == expected
                and len(body["items"]) == expected,
                f"scope={code} status={response.status_code} "
                f"total={body['total']} items={len(body['items'])}",
            )

        other = record_id("a2", 1)
        own = record_id("a1", 1)
        foreign_read = client.get(f"/__probe__/self/records/{other}")
        own_read = client.get(f"/__probe__/self/records/{own}")
        check(
            "AC2",
            foreign_read.status_code == 404 and own_read.status_code == 200,
            f"other_record_status={foreign_read.status_code} "
            f"own_record_status={own_read.status_code}",
        )

        denied = client.patch(
            f"/__probe__/self/records/{own}",
            json={"owner_id": str(USERS["a2"])},
        )
        after = client.get(f"/__probe__/self/records/{own}").json()
        check(
            "AC3",
            denied.status_code == 403 and after["owner_id"] == str(USERS["a1"]),
            f"patch_status={denied.status_code} owner_after={after['owner_id']}",
        )

        page_one = client.get(
            "/__probe__/self/records", params={"page": 1, "page_size": 2}
        ).json()
        page_two = client.get(
            "/__probe__/self/records", params={"page": 2, "page_size": 2}
        ).json()
        check(
            "AC4",
            page_one["total"] == page_two["total"] == 3
            and len(page_one["items"]) == 2
            and len(page_two["items"]) == 1,
            f"page1_items={len(page_one['items'])} "
            f"page2_items={len(page_two['items'])} total={page_one['total']}",
        )

    try:
        create_app(settings=Settings(app_env="test"), scope_model_list=[ScratchMissingSite])
        check("AC5", False, "缺少 site_id 的模型没有被拒绝")
    except ScopeConfigurationError as error:
        check(
            "AC5",
            "site_id" in str(error) and "owner_id" in str(error),
            f"ScopeConfigurationError: {error}",
        )

    production = create_app(
        settings=Settings(app_env="prod", database_url=url), database=database
    )
    with TestClient(production) as client:
        probe_status = client.get("/__probe__/self/records").status_code
        check(
            "AC6",
            probe_status == 404,
            f"probe_status_in_prod={probe_status}",
        )

    database.dispose()
    print(f"failures={len(FAILURES)}")
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    raise SystemExit(main())