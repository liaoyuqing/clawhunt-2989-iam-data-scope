"""探针接口：AC1 可见条数、AC2 读取 404、AC3 归属 403、AC4 分页 total。"""

from __future__ import annotations

import pytest

from app.models.probe import ProbeRecord
from app.probe.seed import SITE_A_ID, USERS, record_id


@pytest.mark.parametrize(
    "code,expected",
    [("self", 3), ("site", 6), ("org", 12)],
)
def test_list_returns_scoped_counts(client, code, expected):
    """AC1：三档范围下探针列表可见条数分别为 3、6、12。"""
    response = client.get(f"/__probe__/{code}/records", params={"page_size": 100})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == expected
    assert len(body["items"]) == expected
    assert body["scope"] == code


def test_self_employee_reads_own_record(client):
    """对照：本人记录读取成功。"""
    response = client.get(f"/__probe__/self/records/{record_id('a1', 1)}")
    assert response.status_code == 200
    assert response.json()["owner_id"] == str(USERS["a1"])


def test_self_employee_reads_other_record_404(client):
    """AC2：self 范围员工读取他人记录返回 404。"""
    response = client.get(f"/__probe__/self/records/{record_id('a2', 1)}")
    assert response.status_code == 404
    assert response.json()["detail"] == "record not found"


def test_self_employee_patches_other_record_404(client, session):
    """AC2：对他人的记录发起更新同样按不存在处理，不泄露存在性。"""
    response = client.patch(
        f"/__probe__/self/records/{record_id('a2', 1)}",
        json={"title": "hijacked title"},
    )
    assert response.status_code == 404


def test_self_employee_cannot_change_owner(client, session):
    """AC3：self 范围员工把 owner_id 改为他人返回 403，且记录未被改动。"""
    target = record_id("a1", 1)
    response = client.patch(
        f"/__probe__/self/records/{target}",
        json={"owner_id": str(USERS["a2"])},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "self 范围不能把记录归属改为其他员工"

    session.expire_all()
    record = session.get(ProbeRecord, target)
    assert record.owner_id == USERS["a1"]


def test_self_employee_can_update_title(client, session):
    """范围内的正常更新成功。"""
    target = record_id("a1", 1)
    response = client.patch(
        f"/__probe__/self/records/{target}",
        json={"title": "renamed by owner"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "renamed by owner"


def test_pagination_total_matches_scoped_rows(client):
    """AC4：分页 total 与范围内实际条数一致，翻页不变。"""
    first = client.get(
        "/__probe__/self/records", params={"page": 1, "page_size": 2}
    ).json()
    second = client.get(
        "/__probe__/self/records", params={"page": 2, "page_size": 2}
    ).json()
    assert first["total"] == second["total"] == 3
    assert (len(first["items"]), len(second["items"])) == (2, 1)
    assert first["pages"] == 2

    org_page = client.get(
        "/__probe__/org/records", params={"page": 3, "page_size": 5}
    ).json()
    assert org_page["total"] == 12
    assert len(org_page["items"]) == 2
    assert org_page["pages"] == 3


def test_create_defaults_site_id_to_current_site(client):
    """写入未给 site_id 时落当前会所，归属默认当前用户。"""
    response = client.post(
        "/__probe__/self/records", json={"title": "created without site"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["site_id"] == str(SITE_A_ID)
    assert body["owner_id"] == str(USERS["a1"])


def test_create_rejects_other_owner_in_self_scope(client):
    """self 范围创建时也不能把归属指定为他人。"""
    response = client.post(
        "/__probe__/self/records",
        json={"title": "for someone else", "owner_id": str(USERS["a2"])},
    )
    assert response.status_code == 403


def test_unknown_probe_code_is_404(client):
    """未知探针代码不暴露有效取值。"""
    assert client.get("/__probe__/unknown/records").status_code == 404


def test_healthz_is_available(client):
    """健康检查与探针互不影响。"""
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
