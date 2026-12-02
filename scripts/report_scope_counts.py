"""打印三档数据范围在探针数据上的可见条数（可复跑的文本证据）。

用法：设置 DATABASE_URL 后执行 python -m scripts.report_scope_counts
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import text

from app.db import Database
from app.iam.data_scope import scoped_count
from app.models import Base
from app.models.probe import ProbeRecord
from app.probe.seed import probe_context, seed_probe_data
from scripts._isolation import isolated_url


def main() -> int:
    raw = (os.getenv("DATABASE_URL") or "").strip()
    if not raw:
        print("DATABASE_URL 未设置", file=sys.stderr)
        return 2

    database = Database(isolated_url(raw))
    Base.metadata.create_all(database.engine)
    with database.session() as session:
        inserted = seed_probe_data(session)
        print(f"dialect={database.engine.dialect.name}")
        if database.engine.dialect.name == "postgresql":
            print("server=" + session.execute(text("select version()")).scalar_one())
            print("schema=" + session.execute(text("select current_schema()")).scalar_one())
        print(f"seeded_records={inserted}")
        for code in ("self", "site", "org"):
            ctx = probe_context(code)
            visible = scoped_count(session, ProbeRecord, ctx)
            print(
                f"scope={code} user={ctx.user_id} site={ctx.site_id} "
                f"visible={visible}"
            )
    database.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
