"""WP7：報告用分析（db/analysis/）與管理者統計 API。

用 gen_synthetic 的 small profile 產生資料（同 test_gen_synthetic），確認每個分析都能在 v4 結構上執行、
有結果；MongoDB 在測試中停用，Mongo 分析以模擬的 pipeline 結果測試合併與轉表邏輯。
"""
import datetime as dt

import pytest

from conftest import one
from test_gen_synthetic import run as generate_small


@pytest.fixture(scope="module")
def generated(client):
    return generate_small(client.db)


@pytest.fixture(scope="module")
def tokens(client, generated):
    def register(email, role=None):
        r = client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email,
                                                    "password": "password123"})
        assert r.status_code == 201, r.text
        if role:
            client.db.execute("UPDATE account SET role = %s WHERE email = %s", (role, email))
        return {"Authorization": f"Bearer {r.json()['token']}"}
    return {"admin": register("stats-admin@example.com", "ADMIN"), "user": register("stats-user@example.com")}


SQL_ANALYSES = ["a1_weight_anomalies", "a2_acceptance_by_condition", "a3_outcome_by_shelter",
                "a4_need_coverage_gap", "a5_adoption_throughput", "a6_portion_basis_by_product"]


@pytest.mark.parametrize("name", SQL_ANALYSES)
def test_every_sql_analysis_runs_on_v4_schema(generated, name):
    from app.services import stats
    r = stats.run(name, include_private=True)
    assert r["title"] and r["purpose"] and r["decision"] and r["limits"]
    assert r["columns"] and all(c["title"] != c["key"] for c in r["columns"])   # 每個欄位都有中文名稱
    assert r["source"] == "PostgreSQL" and r["synthetic_data"] is True
    if name in ("a3_outcome_by_shelter", "a4_need_coverage_gap", "a5_adoption_throughput"):
        assert r["rows"], f"{name} 在合成資料上應有結果"


def test_catalog_lists_only_deidentified_analyses(client, tokens):
    r = client.get("/api/admin/stats", headers=tokens["admin"])
    assert r.status_code == 200
    names = [s["name"] for s in r.json()]
    assert "a1_weight_anomalies" not in names and len(names) == 8
    assert all(s["title"] and s["decision"] for s in r.json())


def test_stats_api_permissions_and_privacy(client, tokens):
    assert client.get("/api/admin/stats", headers=tokens["user"]).status_code == 403
    assert client.get("/api/admin/stats/a3_outcome_by_shelter", headers=tokens["user"]).status_code == 403
    # 含個別寵物的分析不能從 API 取得
    assert client.get("/api/admin/stats/a1_weight_anomalies", headers=tokens["admin"]).status_code == 404
    assert client.get("/api/admin/stats/drop_table", headers=tokens["admin"]).status_code == 404
    r = client.get("/api/admin/stats/a5_adoption_throughput", headers=tokens["admin"])
    assert r.status_code == 200 and r.json()["rows"]
    # 彙總結果沒有寵物或帳號識別欄位
    keys = {c["key"] for c in r.json()["columns"]}
    assert not keys & {"pet_id", "owner_id", "account_id", "email"}
    # 每一個可由 API 取得的 SQL 分析都一樣（Mongo 分析在測試中停用，另由 test_m2／test_m3 檢查轉表）
    from app.services import stats
    for name in stats.PUBLIC:
        r = client.get(f"/api/admin/stats/{name}", headers=tokens["admin"])
        if r.status_code == 503:
            continue
        assert r.status_code == 200, (name, r.text)
        keys = {c["key"] for c in r.json()["columns"]}
        assert not keys & {"pet_id", "owner_id", "account_id", "email", "pet_name", "owner_name"}, name


def test_mongo_analysis_without_mongo_is_503(client, tokens):
    r = client.get("/api/admin/stats/m3_usage_by_hour", headers=tokens["admin"])
    assert r.status_code == 503 and r.json()["error"]["code"] == "MONGO_UNAVAILABLE"


def test_m2_divides_mongo_clicks_by_sql_exposures(client, generated, monkeypatch):
    from app.repositories import stats as repo
    from app.services import stats
    since, until = dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc), dt.datetime(2100, 1, 1, tzinfo=dt.timezone.utc)
    shown_1 = one(client.db, "SELECT count(*) FROM recommendation_item WHERE rank_no = 1")
    monkeypatch.setattr(repo, "aggregate", lambda name: [
        {"rank_no": 1, "clicks": 10, "first_ts": since, "last_ts": until},
        {"rank_no": 2, "clicks": 3, "first_ts": since, "last_ts": until},
    ])
    r = stats.run("m2_ctr_by_rank")
    first = r["rows"][0]
    assert first == {"rank_no": 1, "exposures": shown_1, "clicks": 10, "ctr_pct": round(1000 / shown_1, 1)}
    assert r["source"] == "MongoDB＋PostgreSQL"


def test_m3_becomes_24_by_7_table(generated, monkeypatch):
    from app.repositories import stats as repo
    from app.services import stats
    monkeypatch.setattr(repo, "aggregate", lambda name: [
        {"weekday": 1, "hour": 21, "events": 50}, {"weekday": 7, "hour": 3, "events": 2}])
    r = stats.run("m3_usage_by_hour")
    assert len(r["rows"]) == 24 and [c["key"] for c in r["columns"]][1:] == stats.WEEKDAYS
    assert r["rows"][21]["週一"] == 50 and r["rows"][3]["週日"] == 2 and r["rows"][0]["週三"] == 0


def test_m1_filters_become_readable(generated, monkeypatch):
    from app.repositories import stats as repo
    from app.services import stats
    cid, cname = client_condition(generated)
    monkeypatch.setattr(repo, "aggregate", lambda name: [
        {"filters": {"species": "DOG", "condition_ids": [cid], "exclude_allergens": ["ZZZ"], "price_max": 500},
         "searches": 9, "distinct_accounts": 4, "last_seen": dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)}])
    row = stats.run("m1_zero_result_searches")["rows"][0]
    assert row["filters"] == f"物種：狗；需求：{cname}；排除過敏原：ZZZ；最高價：500"


def client_condition(_generated):
    from app.db import transaction
    with transaction() as conn:
        r = conn.execute("SELECT condition_id, condition_name FROM condition ORDER BY condition_id LIMIT 1").fetchone()
    return r["condition_id"], r["condition_name"]


def test_analysis_headers_are_parsed():
    from app.repositories.stats import _parse_header
    meta = _parse_header("-- X1 標題\n-- 目的：第一行\n--       第二行\n-- 限制：無\n-- 其他說明\nSELECT 1;")
    assert meta == {"title": "X1 標題", "purpose": "第一行第二行", "limits": "無"}
