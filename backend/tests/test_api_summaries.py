"""收容所與家戶飼料總結（GROUP_SUMMARY、GROUP_SUMMARY_PET）。"""
import pytest

from conftest import add_breed, one


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def code(resp):
    return resp.json()["error"]["code"]


@pytest.fixture(scope="module")
def ctx(client):
    db = client.db
    c = {}
    db.execute("INSERT INTO area VALUES (2, '臺北市')")
    db.execute("INSERT INTO shelter (shelter_id, shelter_name, area_id, partner_status) VALUES"
               " (49, '甲收容所', 2, 'APPROVED'), (50, '乙收容所', 2, 'APPROVED')")
    c["dog"] = add_breed(db, "DOG", "米克斯犬")
    c["cat"] = add_breed(db, "CAT", "米克斯貓")
    cond = "INSERT INTO condition (condition_code, condition_name, category, vet_referral) VALUES (%s, %s, %s, %s) RETURNING condition_id"
    c["digest"] = one(db, cond, ("digestive_support", "消化系統敏感", "SPECIAL_NEED", False))
    c["kidney"] = one(db, cond, ("kidney_support", "腎臟疾病", "HEALTH", True))

    def product(code_, name, species="DOG", needs=(), price=800):
        pid = one(db, "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
                      " VALUES (%s, %s, %s, 'DRY', 12, 4000) RETURNING product_id", (code_, name, species))
        for need in needs:
            db.execute("INSERT INTO product_condition VALUES (%s, %s, '官網產品頁標示')", (pid, need))
        db.execute("INSERT INTO product_package (product_id, sku, unit_weight_g, list_price, price_basis, price_source,"
                   " price_observed_at) VALUES (%s, %s, 2000, %s, CASE WHEN %s::numeric IS NULL THEN NULL ELSE 'PACKAGE' END,"
                   " CASE WHEN %s::numeric IS NULL THEN NULL ELSE 'PChome 24h' END,"
                   " CASE WHEN %s::numeric IS NULL THEN NULL ELSE date '2026-12-03' END)",
                   (pid, code_, price, price, price, price))
        c[name] = pid

    product("D1", "通用犬糧", price=800)
    product("D2", "便宜犬糧", price=600)
    product("D3", "腸胃犬糧", needs=(c["digest"],), price=1000)
    product("D4", "無價格犬糧", price=None)
    product("C1", "通用貓糧", species="CAT")

    def register(email, **over):
        r = client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email,
                                                    "password": "password123", **over})
        c[email.split("@")[0]], c[email.split("@")[0] + "_id"] = r.json()["token"], r.json()["account"]["account_id"]

    register("staff@example.com", role="STAFF", shelter_id=49)
    register("staff_other@example.com", role="STAFF", shelter_id=50)
    register("pending@example.com", role="STAFF", shelter_id=49)
    register("owner@example.com")
    register("nopets@example.com")
    register("root@example.com")
    db.execute("UPDATE account SET role = 'ADMIN' WHERE account_id = %s", (c["root_id"],))
    db.execute("UPDATE account SET status = 'ACTIVE' WHERE account_id IN (%s, %s)", (c["staff_id"], c["staff_other_id"]))

    def pet(token, name, species="dog", weight=None, condition=None, status=None):
        h = auth(c[token])
        pid = client.post("/api/pets", headers=h, json={
            "pet_name": name, "breed_id": c[species], "sex": "M", "birth_date": "2021-01-01",
            "neutered": "T", "activity_level": "MEDIUM"}).json()["pet_id"]
        if weight:
            client.post(f"/api/pets/{pid}/records", headers=h, json={"weight_kg": weight})
        if condition:
            client.post(f"/api/pets/{pid}/conditions", headers=h, json={"condition_id": c[condition]})
        if status:
            db.execute("UPDATE pet SET status = %s WHERE pet_id = %s", (status, pid))
        c[name] = pid

    pet("staff", "小A", weight=6)
    pet("staff", "小B", weight=10)
    pet("staff", "小C", weight=8, condition="digest")
    pet("staff", "咪咪", species="cat", weight=4)
    pet("staff", "小D", weight=12, condition="kidney")
    pet("staff", "小E")                                    # 沒有體重：待補資料
    pet("staff", "已刪除", weight=5, status="DELETED")
    pet("staff_other", "別所狗", weight=5)
    pet("owner", "家裡狗", weight=7)
    pet("owner", "家裡貓", species="cat", weight=5)
    return c


def summarize(client, token, **body):
    r = client.post("/api/summaries", headers=auth(token), json=body)
    assert r.status_code == 201, r.text
    return r.json()


def rec_count(client):
    return one(client.db, "SELECT count(*) FROM recommendation")


# ---------------------------------------------------------------- 收容所總結

def test_shelter_summary_contents(client, ctx):
    s = summarize(client, ctx["staff"])
    assert (s["scope"], s["shelter_name"], s["pet_count"]) == ("SHELTER", "甲收容所", 6)   # 不含已刪除與別所
    assert (s["ok"], s["vet_referral"], s["no_match"], s["pending"]) == (4, 1, 0, 1)
    # 集合覆蓋：三隻狗都能用「便宜犬糧」，貓用「通用貓糧」——只需要兩種產品
    assert [(p["product_name"], p["pet_count"]) for p in s["products"]] == [("便宜犬糧", 3), ("通用貓糧", 1)]
    dog_food = s["products"][0]
    by_name = {p["pet_name"]: p for p in s["pets"]}
    assert dog_food["daily_grams"] == sum(by_name[n]["daily_grams"] for n in ("小A", "小B", "小C"))
    assert dog_food["grams_30_days"] == dog_food["daily_grams"] * 30
    assert dog_food["monthly_cost"] == round(dog_food["daily_grams"] * 30 * 0.3)
    assert s["monthly_cost"] == sum(p["monthly_cost"] for p in s["products"])
    assert s["attention"] == {"vet_referral": ["小D"], "no_match": [], "pending": ["小E"]}
    assert by_name["小E"]["status"] == "PENDING" and by_name["小E"]["rec_id"] is None
    assert by_name["小D"]["status"] == "VET_REFERRAL" and by_name["小D"]["product_id"] is None
    assert any("腎臟疾病" in w for w in by_name["小D"]["warnings"])
    assert s["summary_text"].startswith("・本次共 6 隻寵物") and s["model_version"] == "summary-rules-v3"
    assert "不能取代獸醫師" in s["disclaimer"]


def test_summary_reuses_recent_identical_recommendations(client, ctx):
    summarize(client, ctx["staff"])
    before = rec_count(client)
    s = summarize(client, ctx["staff"])
    assert s["reused_recommendations"] == 5 and rec_count(client) == before   # 5 隻有推薦的全部沿用
    client.post(f"/api/pets/{ctx['小A']}/records", headers=auth(ctx["staff"]), json={"weight_kg": 6.5})
    s = summarize(client, ctx["staff"])
    assert s["reused_recommendations"] == 4 and rec_count(client) == before + 1   # 只有小A重新推薦


def test_budget_overage_is_only_reported(client, ctx):
    s = summarize(client, ctx["staff"], budget=100)
    assert s["budget"] == 100 and s["over_budget"] == s["monthly_cost"] - 100 > 0
    assert [p["product_name"] for p in s["products"]] == ["便宜犬糧", "通用貓糧"]       # 不自動替換
    assert "超出整體預算" in s["summary_text"]


def test_summary_is_a_snapshot(client, ctx):
    s = summarize(client, ctx["staff"])
    client.db.execute("UPDATE pet SET shelter_id = NULL, owner_id = %s WHERE pet_id = %s", (ctx["owner_id"], ctx["小B"]))
    try:
        again = client.get(f"/api/summaries/{s['summary_id']}", headers=auth(ctx["staff"])).json()
        assert "小B" in [p["pet_name"] for p in again["pets"]] and again["pet_count"] == 6   # 送養後舊總結不變
        assert summarize(client, ctx["staff"])["pet_count"] == 5                           # 新總結不含已送養
    finally:
        client.db.execute("UPDATE pet SET owner_id = NULL, shelter_id = 49 WHERE pet_id = %s", (ctx["小B"],))


def test_summary_history(client, ctx):
    rows = client.get("/api/summaries", headers=auth(ctx["staff"])).json()
    assert rows and rows[0]["pet_count"] >= 5 and rows[0]["pending_count"] == 1
    assert {"ok_count", "vet_referral_count", "no_match_count", "product_count"} <= set(rows[0])


# ---------------------------------------------------------------- 家戶總結與權限

def test_household_summary_and_privacy(client, ctx):
    s = summarize(client, ctx["owner"])
    assert (s["scope"], s["owner_id"], s["pet_count"], s["ok"]) == ("HOUSEHOLD", ctx["owner_id"], 2, 2)
    assert {p["product_name"] for p in s["products"]} == {"便宜犬糧", "通用貓糧"}
    url = f"/api/summaries/{s['summary_id']}"
    for other in ("staff", "nopets", "root"):                                   # Admin 也看不到個別總結
        assert client.get(url, headers=auth(ctx[other])).status_code in (403, 404)
    shelter = summarize(client, ctx["staff"])
    assert client.get(f"/api/summaries/{shelter['summary_id']}", headers=auth(ctx["owner"])).status_code == 404
    assert client.get(f"/api/summaries/{shelter['summary_id']}", headers=auth(ctx["staff_other"])).status_code == 404
    assert [r["summary_id"] for r in client.get("/api/summaries", headers=auth(ctx["owner"])).json()] == [s["summary_id"]]


def test_summary_permissions(client, ctx):
    assert code(client.post("/api/summaries", headers=auth(ctx["nopets"]), json={})) == "NO_PETS"
    assert code(client.post("/api/summaries", headers=auth(ctx["pending"]), json={})) == "STAFF_PENDING"
    assert client.post("/api/summaries", headers=auth(ctx["root"]), json={}).status_code == 403
    assert client.post("/api/summaries", json={}).status_code == 401
    assert client.post("/api/summaries", headers=auth(ctx["owner"]), json={"budget": 0}).status_code == 422
    assert client.get("/api/summaries/999999", headers=auth(ctx["owner"])).status_code == 404


# ---------------------------------------------------------------- 純函式與摘要驗證

def test_greedy_set_cover():
    from app.services.summary import assign_products
    item = lambda pid, rank, per_gram=0.4: {"product_id": pid, "rank_no": rank, "daily_grams": 100, "per_gram": per_gram}
    ok = {1: [item("A", 1), item("X", 2)], 2: [item("B", 1), item("X", 2)], 3: [item("X", 1)], 4: [item("C", 1)]}
    assert assign_products(ok) == {1: "X", 2: "X", 3: "X", 4: "C"}
    # 同樣涵蓋數時選每月費用較低者，再同分選排名較前者
    tie = {1: [item("P", 1, 0.5), item("Q", 2, 0.3)]}
    assert assign_products(tie) == {1: "Q"}
    tie = {1: [item("P", 1), item("Q", 2)]}
    assert assign_products(tie) == {1: "P"}


def test_llm_summary_is_validated(monkeypatch):
    import json
    import sys
    import types

    from app.config import settings
    from app.services import reason_writer
    facts = {"pet_count": 3, "ok": 2, "vet_referral": 1, "no_match": 0, "pending": 0, "monthly_cost": 1500,
             "unknown_price_products": 0, "budget": None, "over_budget": 0,
             "products": [{"product_name": "便宜犬糧", "pet_count": 2, "daily_grams": 220, "grams_30_days": 6600,
                           "monthly_cost": 1500}]}

    def fake(points):
        response = types.SimpleNamespace(stop_reason="end_turn", content=[
            types.SimpleNamespace(type="text", text=json.dumps({"points": points}, ensure_ascii=False))])

        class Client:
            def __init__(self, **kw):
                self.messages = types.SimpleNamespace(create=lambda **k: response)
        monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(
            Anthropic=Client, APIError=type("APIError", (Exception,), {})))

    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    fake(["3 隻寵物中 2 隻有推薦", "便宜犬糧涵蓋 2 隻，每月約 1500 元", "1 隻需轉介獸醫"])
    text, version = reason_writer.write_summary(facts)
    assert version == "summary-rules-v3+llm" and text.count("・") == 3
    fake(["3 隻寵物", "可治療腎臟", "每月 1500 元"])                      # 禁用詞 -> 模板
    assert reason_writer.write_summary(facts)[1] == "summary-rules-v3"
    fake(["3 隻寵物", "每月 9999 元", "1 隻需轉介"])                       # 不在輸入中的數字 -> 模板
    assert reason_writer.write_summary(facts)[1] == "summary-rules-v3"
