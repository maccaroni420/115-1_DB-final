"""推薦引擎（規則表版本）：驗證、安全檢查、硬篩選、規則表、排序、份量、預算、快照、交易、解釋層。"""
import datetime as dt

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
    for species, name in [("DOG", "米克斯犬"), ("DOG", "貴賓犬"), ("CAT", "米克斯貓")]:
        c[name] = add_breed(db, species, name)
    cond = ("INSERT INTO condition (condition_code, condition_name, category, allergen_group, vet_referral)"
            " VALUES (%s, %s, %s, %s, %s) RETURNING condition_id")
    for key, row in {
        "digest": ("digestive_support", "消化系統敏感", "SPECIAL_NEED", None, False),
        "skin": ("skin_and_coat_support", "皮膚毛髮敏感", "SPECIAL_NEED", None, False),
        "weight_mgmt": ("weight_management", "體重管理", "SPECIAL_NEED", None, False),
        "pregnant": ("pregnant", "懷孕或哺乳", "SPECIAL_NEED", None, False),
        "poultry": ("allergy_poultry", "禽肉過敏", "ALLERGY", "POULTRY", False),
        "kidney": ("kidney_support", "腎臟疾病", "HEALTH", None, True),
        "obesity": ("obesity", "肥胖", "HEALTH", None, False),
    }.items():
        c[key] = one(db, cond, row)
    chicken = one(db, "INSERT INTO ingredient (ingredient_name) VALUES ('脫水禽肉蛋白') RETURNING ingredient_id")
    db.execute("INSERT INTO ingredient_allergen VALUES (%s, 'POULTRY')", (chicken,))
    rice = one(db, "INSERT INTO ingredient (ingredient_name) VALUES ('米') RETURNING ingredient_id")
    fat = one(db, "INSERT INTO ingredient (ingredient_name, origin_unspecified) VALUES ('動物脂肪', true)"
                  " RETURNING ingredient_id")

    # 餵食表（v4：一格一列）。成犬：（體重, 活動量, 公克）；幼犬：（月齡, 預期成年體重, 公克）
    adult_guide = [(4, "LOW", 70), (4, "MEDIUM", 80), (4, "HIGH", 92),
                   (8, "LOW", 120), (8, "MEDIUM", 140), (8, "HIGH", 160)]
    puppy_guide = [(3, 3, 60), (3, 7, 100), (3, 18, 200),
                   (6, 3, 70), (6, 7, 120), (6, 18, 230)]

    def product(code_, name, species="DOG", category="DRY", age=(12, None), sizes=(), environment="ANY",
                neutered="ANY", kcal=4000, status="ON_SALE", ingredients=(rice,), needs=(),
                breeds=(), guide=None, packages=((2000, 1, 800),)):
        pid = one(db,
                  "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month,"
                  " age_max_month, neutered_target, environment, kcal_per_kg, status)"
                  " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING product_id",
                  (code_, name, species, category, age[0], age[1], neutered, environment, kcal, status))
        for size in sizes:
            db.execute("INSERT INTO product_size VALUES (%s, %s)", (pid, size))
        for seq, ing in enumerate(ingredients, 1):
            db.execute("INSERT INTO product_ingredient VALUES (%s, %s, %s)", (pid, ing, seq))
        for need in needs:
            db.execute("INSERT INTO product_condition VALUES (%s, %s, '官網產品頁標示')", (pid, c[need]))
        for breed in breeds:
            db.execute("INSERT INTO product_breed VALUES (%s, %s)", (pid, breed))
        for no, (kg, act, grams) in enumerate(guide == "adult" and adult_guide or (), 1):
            db.execute("INSERT INTO feeding_guide (product_id, guide_no, feed_mode, activity_level,"
                       " body_weight_kg_min, dry_g_min) VALUES (%s, %s, 'DRY_ONLY', %s, %s, %s)",
                       (pid, no, act, kg, grams))
        for no, (month, kg, grams) in enumerate(guide == "puppy" and puppy_guide or (), 1):
            db.execute("INSERT INTO feeding_guide (product_id, guide_no, feed_mode, age_month_min,"
                       " expected_adult_weight_kg_min, dry_g_min) VALUES (%s, %s, 'DRY_ONLY', %s, %s, %s)",
                       (pid, no, month, kg, grams))
        for i, (unit_g, count, price) in enumerate(packages):
            db.execute("INSERT INTO product_package (product_id, sku, unit_weight_g, unit_count, list_price,"
                       " price_basis, price_source, price_observed_at) VALUES (%s, %s, %s, %s, %s,"
                       " CASE WHEN %s::numeric IS NULL THEN NULL ELSE 'PACKAGE' END,"
                       " CASE WHEN %s::numeric IS NULL THEN NULL ELSE 'PChome 24h' END,"
                       " CASE WHEN %s::numeric IS NULL THEN NULL ELSE DATE '2026-12-01' END)",
                       (pid, f"{code_}-{i}", unit_g, count, price, price, price, price))
        c[name] = pid

    product("B1", "基本成犬糧", guide="adult")
    product("B2", "腸胃保健成犬糧", needs=("digest",), guide="adult", packages=((3000, 1, 1500),))
    product("B3", "腸胃皮膚雙效成犬糧", needs=("digest", "skin"), packages=((2000, 1, 2400),))
    product("B4", "禽肉配方成犬糧", ingredients=(chicken, rice), needs=("digest", "skin"))
    product("B5", "貴賓成犬專用糧", breeds=(c["貴賓犬"],))
    product("B6", "絕育成犬糧", neutered="NEUTERED")
    product("B7", "幼犬糧", age=(2, 10), guide="puppy")
    product("B8", "大型成犬糧", sizes=("LARGE", "GIANT"))
    product("B9", "成犬主食濕糧", category="WET", kcal=1000, packages=((85, 1, 55), (85, 12, 620)))
    product("B10", "室內成犬糧", environment="INDOOR")
    product("B11", "已停產成犬糧", status="DISCONTINUED")
    product("B12", "無價格成犬糧", packages=((2000, 1, None),))
    product("B13", "懷孕哺乳犬糧", needs=("pregnant",), age=(0, None))
    product("B14", "含動物脂肪糧", ingredients=(rice, fat), packages=((2000, 1, 900),))
    product("B15", "體重管理成犬糧", needs=("weight_mgmt",))
    product("C1", "成貓糧", species="CAT")

    def register(email):
        r = client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email, "password": "password123"})
        return r.json()["token"], r.json()["account"]["account_id"]

    c["alice"], c["alice_id"] = register("rec-alice@example.com")
    c["bob"], _ = register("rec-bob@example.com")
    return c


def make_pet(client, ctx, weight=6.0, bcs=None, **over):
    """預設：6 公斤、約 4 歲半、已絕育、活動量中的米克斯犬。"""
    h = auth(ctx["alice"])
    body = {"pet_name": "阿福", "breed_id": ctx["米克斯犬"], "sex": "M", "birth_date": "2022-05-01",
            "neutered": "T", "activity_level": "MEDIUM", **over}
    r = client.post("/api/pets", headers=h, json=body)
    assert r.status_code == 201, r.text
    pet_id = r.json()["pet_id"]
    if weight is not None or bcs is not None:
        client.post(f"/api/pets/{pet_id}/records", headers=h, json={"weight_kg": weight, "bcs": bcs})
    return pet_id, h


@pytest.fixture
def pet(client, ctx):
    return make_pet(client, ctx)


def recommend(client, pet_id, h, **body):
    r = client.post(f"/api/pets/{pet_id}/recommendations", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def names(rec):
    return [i["product_name"] for i in rec["items"]]


def add_condition(client, pet_id, h, ctx, key):
    assert client.post(f"/api/pets/{pet_id}/conditions", headers=h, json={"condition_id": ctx[key]}).status_code == 201


@pytest.fixture
def all_candidates(monkeypatch):
    """把前 N 名放大，方便檢查硬篩選與規則表留下了哪些產品。"""
    from app.services import rules
    monkeypatch.setitem(rules.load(), "top_n", 99)


# ---------------------------------------------------------------- 基本結果

def test_top3_general_formulas_for_pet_without_needs(client, ctx, pet):
    rec = recommend(client, *pet)
    assert rec["outcome"] == "OK" and rec["model_version"] == "rules-v3"
    # 沒有特殊需求：只考慮通用產品，依每月費用排序取前 3 名
    assert names(rec) == ["絕育成犬糧", "基本成犬糧", "含動物脂肪糧"]
    assert [i["rank_no"] for i in rec["items"]] == [1, 2, 3]
    assert {i["rule_code"] for i in rec["items"]} == {"DOG_GENERAL"}
    assert rec["adult_size_used"] == "SMALL" and rec["bcs_used"] is None       # 成犬體型由體重推算
    assert "不能取代獸醫師" in rec["disclaimer"]
    assert any("逐步" in w for w in rec["warnings"])                          # 固定的換糧提醒


def test_hard_filters_and_rule_table(client, ctx, pet, all_candidates):
    rec = recommend(client, *pet)
    assert set(names(rec)) == {"基本成犬糧", "絕育成犬糧", "成犬主食濕糧", "無價格成犬糧", "含動物脂肪糧"}
    # 貴賓專用（品種）、幼犬糧（月齡）、大型犬糧（體型）、室內專用（環境未知）、已停產、貓糧（物種）、
    # 以及標示特定需求的配方（腸胃、懷孕…）都不在其中
    assert rec["excluded"]["size"] == 1 and rec["excluded"]["environment"] == 1
    assert rec["excluded"]["no_portion"] == 0
    assert rec["excluded"]["rule"] == 5


def test_neutered_rules(client, ctx, all_candidates):
    intact, h = make_pet(client, ctx, neutered="F")
    assert "絕育成犬糧" not in names(recommend(client, intact, h))
    unknown, h = make_pet(client, ctx, neutered="N")
    rec = recommend(client, unknown, h)
    assert "絕育成犬糧" not in names(rec) and any("絕育狀態未知" in w for w in rec["warnings"])


def test_breed_specific_product(client, ctx):
    pet_id, h = make_pet(client, ctx, breed_id=ctx["貴賓犬"])
    rec = recommend(client, pet_id, h)
    item = next(i for i in rec["items"] if i["product_name"] == "貴賓成犬專用糧")
    assert "貴賓犬專用" in item["reason"]


def test_cat_gets_cat_food_only(client, ctx):
    pet_id, h = make_pet(client, ctx, weight=4.0, breed_id=ctx["米克斯貓"])
    rec = recommend(client, pet_id, h)
    assert names(rec) == ["成貓糧"] and rec["adult_size_used"] is None


# ---------------------------------------------------------------- 特殊需求與規則表

def test_special_need_prefers_formulas_for_that_need(client, ctx, pet):
    pet_id, h = pet
    add_condition(client, pet_id, h, ctx, "digest")
    rec = recommend(client, pet_id, h)
    assert names(rec) == ["禽肉配方成犬糧", "腸胃保健成犬糧", "腸胃皮膚雙效成犬糧"]      # 同規則，依費用
    assert {i["rule_code"] for i in rec["items"]} == {"DOG_DIGESTIVE_01"}
    assert "針對消化系統敏感（官網產品頁標示）" in rec["items"][0]["reason"]


def test_more_matched_needs_rank_first(client, ctx, pet):
    pet_id, h = pet
    add_condition(client, pet_id, h, ctx, "digest")
    add_condition(client, pet_id, h, ctx, "skin")
    assert names(recommend(client, pet_id, h)) == ["禽肉配方成犬糧", "腸胃皮膚雙效成犬糧", "腸胃保健成犬糧"]


def test_allergy_excludes_and_general_fills_remaining_slots(client, ctx, pet):
    pet_id, h = pet
    add_condition(client, pet_id, h, ctx, "digest")
    add_condition(client, pet_id, h, ctx, "skin")
    add_condition(client, pet_id, h, ctx, "poultry")
    rec = recommend(client, pet_id, h)
    assert names(rec) == ["腸胃皮膚雙效成犬糧", "腸胃保健成犬糧", "絕育成犬糧"]
    assert [i["rule_code"] for i in rec["items"]][-1] == "DOG_GENERAL"            # 通用產品墊底
    assert rec["excluded"]["allergy"] == 1
    assert all("成分表未見禽肉類來源" in i["reason"] for i in rec["items"])


def test_unknown_source_ingredient_flagged_for_allergic_pet(client, ctx, pet):
    pet_id, h = pet
    add_condition(client, pet_id, h, ctx, "poultry")
    item = next(i for i in recommend(client, pet_id, h)["items"] if i["product_name"] == "含動物脂肪糧")
    assert "含來源未標示的成分" in item["reason"]


def test_health_condition_gives_general_formulas_and_warns(client, ctx, pet):
    """rules-v3 沒有健康狀況的規則（官網沒有對應代碼）：只推薦一般營養配方並提示看獸醫。"""
    pet_id, h = pet
    add_condition(client, pet_id, h, ctx, "obesity")
    rec = recommend(client, pet_id, h)
    assert {i["rule_code"] for i in rec["items"]} == {"DOG_GENERAL"} and "體重管理成犬糧" not in names(rec)
    assert any("健康狀況（肥胖）" in w and "獸醫" in w for w in rec["warnings"])


def test_pregnancy_formula_only_for_pregnant_pet(client, ctx, pet):
    pet_id, h = pet
    assert "懷孕哺乳犬糧" not in names(recommend(client, pet_id, h))
    add_condition(client, pet_id, h, ctx, "pregnant")
    rec = recommend(client, pet_id, h)
    assert names(rec)[0] == "懷孕哺乳犬糧" and any("孕期" in w for w in rec["warnings"])


# ---------------------------------------------------------------- 安全檢查與驗證

def test_vet_referral_records_outcome_without_products(client, ctx, pet):
    pet_id, h = pet
    add_condition(client, pet_id, h, ctx, "kidney")
    rec = recommend(client, pet_id, h)
    assert (rec["outcome"], rec["items"]) == ("VET_REFERRAL", [])
    assert any("腎臟疾病" in w and "不推薦飼料" in w for w in rec["warnings"])
    assert not any("逐步" in w for w in rec["warnings"])
    assert client.get(f"/api/pets/{pet_id}/recommendations", headers=h).json()[0]["outcome"] == "VET_REFERRAL"


def test_weight_is_required_and_no_record_is_written(client, ctx):
    pet_id, h = make_pet(client, ctx, weight=None)
    r = client.post(f"/api/pets/{pet_id}/recommendations", headers=h, json={})
    assert (r.status_code, code(r)) == (422, "DATA_REQUIRED")
    assert r.json()["error"]["details"] == {"missing": ["weight"]}
    assert one(client.db, "SELECT count(*) FROM recommendation WHERE pet_id = %s", (pet_id,)) == 0


def puppy_birth(days=170):
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def test_puppy_needs_adult_size_then_uses_puppy_guide(client, ctx):
    pet_id, h = make_pet(client, ctx, weight=3.0, birth_date=puppy_birth(), neutered="F")
    r = client.post(f"/api/pets/{pet_id}/recommendations", headers=h, json={})
    assert code(r) == "DATA_REQUIRED" and r.json()["error"]["details"]["missing"] == ["adult_size"]
    client.patch(f"/api/pets/{pet_id}", headers=h, json={"adult_size": "SMALL"})
    rec = recommend(client, pet_id, h)
    assert names(rec) == ["幼犬糧"]                                          # 懷孕配方不給一般幼犬
    item = next(i for i in rec["items"] if i["product_name"] == "幼犬糧")
    # 約 5 個月大 -> 最接近的指南月齡為 6；小型犬預期成年體重 7 公斤 -> 120 公克
    assert item["daily_grams"] == 120 and "依官網餵食表" in item["reason"]
    assert rec["adult_size_used"] == "SMALL" and any("幼年" in w for w in rec["warnings"])


def test_adult_size_only_for_dogs(client, ctx):
    r = client.post("/api/pets", headers=auth(ctx["alice"]), json={
        "pet_name": "咪", "breed_id": ctx["米克斯貓"], "sex": "F", "birth_date": "2022-01-01",
        "neutered": "T", "activity_level": "LOW", "adult_size": "SMALL"})
    assert code(r) == "ADULT_SIZE_DOG_ONLY"


def test_indoor_pet_gets_indoor_formula(client, ctx, all_candidates):
    pet_id, h = make_pet(client, ctx, environment="INDOOR")
    rec = recommend(client, pet_id, h)
    assert "室內成犬糧" in names(rec) and rec["excluded"]["environment"] == 0
    assert "室內飼養專用" in item_of(rec, "室內成犬糧")["reason"]


# ---------------------------------------------------------------- 份量與費用

def item_of(rec, name):
    return next(i for i in rec["items"] if i["product_name"] == name)


def test_guide_interpolation_and_cost(client, ctx, pet):
    rec = recommend(client, *pet)
    item = item_of(rec, "基本成犬糧")
    # 指南：4kg→80g、8kg→140g（活動量中），6kg 內插 = 110g；每公克 0.4 元
    assert item["daily_grams"] == 110 and item["monthly_cost"] == 1320 and "依官網餵食表" in item["reason"]
    assert item["portion_basis"] == "GUIDE" and item_of(rec, "絕育成犬糧")["portion_basis"] == "FORMULA"
    assert "Royal Canin" in rec["attribution"] and any("熱量公式" in w for w in rec["warnings"])


def test_puppy_guide_uses_owner_expected_adult_weight(client, ctx):
    pet_id, h = make_pet(client, ctx, weight=3.0, birth_date=puppy_birth(), neutered="F",
                         adult_size="SMALL", expected_adult_weight_kg=9)
    # 飼主填的 9 公斤優先於體型預設值（小型 7 公斤）：6 月齡組 7kg→120g、18kg→230g 內插 = 140g
    assert item_of(recommend(client, pet_id, h), "幼犬糧")["daily_grams"] == 140


@pytest.mark.parametrize("activity,weight,expected", [("LOW", 6.0, 95), ("HIGH", 8.0, 160)])
def test_guide_uses_pet_activity(client, ctx, activity, weight, expected, all_candidates):
    pet_id, h = make_pet(client, ctx, weight=weight, activity_level=activity, neutered="F")
    assert item_of(recommend(client, pet_id, h), "基本成犬糧")["daily_grams"] == expected


def test_outside_guide_range_falls_back_to_energy_formula(client, ctx, all_candidates):
    pet_id, h = make_pet(client, ctx, weight=2.0, neutered="F")
    item = item_of(recommend(client, pet_id, h), "基本成犬糧")
    # 70 × 2^0.75 × 1.8（未絕育成犬）÷ 4000 × 1000 ≈ 53
    assert item["daily_grams"] == 53 and "依熱量公式估算" in item["reason"]


def test_energy_formula_with_body_condition(client, ctx, all_candidates):
    ideal, h = make_pet(client, ctx)
    over, _ = make_pet(client, ctx, bcs="OVER")
    # 70 × 6^0.75 × 1.6（已絕育成犬）÷ 4 ≈ 107；偏胖再乘 0.85 ≈ 91
    assert item_of(recommend(client, ideal, h), "絕育成犬糧")["daily_grams"] == 107
    rec = recommend(client, over, h)
    assert item_of(rec, "絕育成犬糧")["daily_grams"] == 91 and rec["bcs_used"] == "OVER"
    assert any("偏胖" in w for w in rec["warnings"])


def test_preferred_category_ranks_first_but_does_not_filter(client, ctx, pet):
    rec = recommend(client, *pet, preferred_category="WET")
    assert names(rec)[0] == "成犬主食濕糧" and len(rec["items"]) == 3
    # 濕糧取 12 入組的每公克單價（620 ÷ 1020）
    assert rec["items"][0]["monthly_cost"] == round(rec["items"][0]["daily_grams"] * 30 * 620 / 1020)


def test_current_diet_and_bad_feedback_affect_order(client, ctx, pet, all_candidates):
    pet_id, h = pet
    client.post(f"/api/pets/{pet_id}/diets", headers=h,
                json={"product_id": ctx["基本成犬糧"], "start_date": "2026-01-01", "daily_grams": 110})
    assert names(recommend(client, pet_id, h))[0] == "基本成犬糧"                # 目前正在吃的優先
    client.post(f"/api/pets/{pet_id}/diets", headers=h,
                json={"product_id": ctx["絕育成犬糧"], "start_date": "2026-01-01", "end_date": "2026-02-01", "daily_grams": 100})
    client.post(f"/api/pets/{pet_id}/feedback", headers=h, json={"product_id": ctx["絕育成犬糧"], "acceptance": 1})
    assert names(recommend(client, pet_id, h))[-1] == "絕育成犬糧"               # 不喜歡的往後排（不排除）


def test_budget_excludes_over_budget_and_unpriced(client, ctx, pet):
    pet_id, h = pet
    rec = recommend(client, pet_id, h, budget=1300)
    assert names(rec) == ["絕育成犬糧"] and rec["budget"] == 1300
    assert rec["excluded"]["no_price"] == 1 and rec["excluded"]["over_budget"] == 3
    none = recommend(client, pet_id, h, budget=50)
    assert (none["outcome"], none["items"]) == ("NO_MATCH", [])


# ---------------------------------------------------------------- 快照、歷史與比較

def test_snapshot_history_and_compare(client, ctx, pet):
    pet_id, h = pet
    add_condition(client, pet_id, h, ctx, "digest")
    first = recommend(client, pet_id, h)
    client.post(f"/api/pets/{pet_id}/records", headers=h, json={"weight_kg": 7.5, "bcs": "OVER"})
    client.patch(f"/api/pets/{pet_id}", headers=h, json={"activity_level": "HIGH"})
    client.patch(f"/api/pets/{pet_id}/conditions/{ctx['digest']}", headers=h, json={"status": "RESOLVED"})
    second = recommend(client, pet_id, h)
    again = client.get(f"/api/recommendations/{first['rec_id']}", headers=h).json()
    assert again["weight_kg_used"] == 6 and [c["condition_name"] for c in again["conditions"]] == ["消化系統敏感"]
    assert names(again) == names(first)
    history = client.get(f"/api/pets/{pet_id}/recommendations", headers=h).json()
    assert [r["rec_id"] for r in history] == [second["rec_id"], first["rec_id"]]
    assert history[1]["top_product"] == names(first)[0] and history[1]["item_count"] == 3
    cmp = client.get(f"/api/recommendations/compare?a={first['rec_id']}&b={second['rec_id']}", headers=h).json()
    assert set(cmp["changed_fields"]) == {"weight_kg_used", "activity_level_used", "bcs_used"}
    assert cmp["conditions_removed"] == ["消化系統敏感"]


def test_weight_change_warning(client, ctx, pet):
    pet_id, h = pet
    client.db.execute("INSERT INTO pet_record (pet_id, recorded_at, recorded_by, weight_kg)"
                      " VALUES (%s, now() - interval '20 days', %s, 5)", (pet_id, ctx["alice_id"]))
    rec = recommend(client, pet_id, h)
    assert any("體重由 5 公斤變為 6 公斤" in w for w in rec["warnings"])


def test_access_control_and_validation(client, ctx, pet):
    pet_id, h = pet
    rec = recommend(client, pet_id, h)
    other = auth(ctx["bob"])
    assert client.post(f"/api/pets/{pet_id}/recommendations", headers=other, json={}).status_code == 404
    assert client.get(f"/api/recommendations/{rec['rec_id']}", headers=other).status_code == 404
    assert client.post(f"/api/pets/{pet_id}/recommendations", headers=h, json={"budget": 0}).status_code == 422
    other_pet, _ = make_pet(client, ctx)
    other_rec = recommend(client, other_pet, h)
    r = client.get(f"/api/recommendations/compare?a={rec['rec_id']}&b={other_rec['rec_id']}", headers=h)
    assert code(r) == "DIFFERENT_PET"


def test_write_is_atomic(client, ctx, pet, monkeypatch):
    from app.repositories import recommendations as repo
    pet_id, h = pet
    monkeypatch.setattr(repo, "insert_items", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("寫入失敗")))
    with pytest.raises(RuntimeError):
        client.post(f"/api/pets/{pet_id}/recommendations", headers=h, json={})
    assert one(client.db, "SELECT count(*) FROM recommendation WHERE pet_id = %s", (pet_id,)) == 0


# ---------------------------------------------------------------- 解釋層（LLM 為選用）

def test_llm_reasons_used_when_available(client, ctx, pet, monkeypatch):
    from app.config import settings
    from app.services import reason_writer
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    monkeypatch.setattr(reason_writer, "_llm_reasons", lambda facts: [f"適合，每日 {f['daily_grams']} 公克。" for f in facts])
    rec = recommend(client, *pet)
    assert rec["model_version"] == "rules-v3+llm" and rec["items"][0]["reason"].startswith("適合")


def test_falls_back_to_template_when_llm_fails(client, ctx, pet, monkeypatch):
    from app.config import settings
    from app.services import reason_writer
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    monkeypatch.setattr(reason_writer, "_llm_reasons", lambda facts: None)
    rec = recommend(client, *pet)
    assert rec["model_version"] == "rules-v3" and "每日約" in rec["items"][0]["reason"]


def fake_sdk(monkeypatch, replies, stop_reason="end_turn"):
    """模擬 SDK：依序回傳 replies 中的內容，記錄呼叫次數。"""
    import json
    import sys
    import types
    calls = []

    class Client:
        def __init__(self, **kwargs):
            calls.append({"init": kwargs})

            def create(**kw):
                calls[-1]["create"] = kw
                text = json.dumps(replies[min(len(calls), len(replies)) - 1], ensure_ascii=False)
                return types.SimpleNamespace(stop_reason=stop_reason,
                                             content=[types.SimpleNamespace(type="text", text=text)])
            self.messages = types.SimpleNamespace(create=create)
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(
        Anthropic=Client, APIError=type("APIError", (Exception,), {})))
    return calls


FACTS = [{"species": "DOG", "daily_grams": 110, "portion_basis": "GUIDE", "product_name": "x"},
         {"species": "DOG", "daily_grams": 95, "portion_basis": "FORMULA", "product_name": "y"}]


def test_llm_output_is_validated(monkeypatch):
    from app.config import settings
    from app.services import reason_writer
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")

    calls = fake_sdk(monkeypatch, [{"reasons": ["每日 110 公克，適合。", "每日 95 公克，適合。"]}])
    assert reason_writer._llm_reasons(FACTS) == ["每日 110 公克，適合。", "每日 95 公克，適合。"]
    assert calls[0]["create"]["model"] == "claude-haiku-5-5" and calls[0]["init"]["max_retries"] == 0
    assert calls[0]["create"]["output_config"]["format"]["type"] == "json_schema"

    for bad in (["每日 110 公克，可治療腸胃", "每日 95 公克"],      # 禁用詞
                ["每日 110 公克，熱量 3500", "每日 95 公克"],       # 輸入中沒有的數字
                ["每日 110 公克", "沒有寫份量"],                     # 漏掉算出的份量
                ["只有一句，每日 110 公克"]):                       # 數量不符
        calls = fake_sdk(monkeypatch, [{"reasons": bad}])
        assert reason_writer._llm_reasons(FACTS) is None
        assert len(calls) == 2                                           # 失敗時重新產生一次

    # 第一次不合格、第二次合格 -> 採用第二次
    calls = fake_sdk(monkeypatch, [{"reasons": ["保證有效，每日 110 公克", "每日 95 公克"]},
                                   {"reasons": ["每日 110 公克", "每日 95 公克"]}])
    assert reason_writer._llm_reasons(FACTS) == ["每日 110 公克", "每日 95 公克"]


def test_template_reason_has_no_forbidden_words(client, ctx, pet):
    from app.services import rules
    rec = recommend(client, *pet)
    assert not any(w in i["reason"] for i in rec["items"] for w in rules.forbidden_words())


# ---------------------------------------------------------------- 純函式與規則表

def test_rule_table_is_consistent():
    """每條規則的代碼唯一；每個需求規則都有通用保底；選擇條件只用官網需求代碼。"""
    from app.services import rules
    data = rules.load()
    codes = [r["rule_code"] for r in data["rules"]]
    assert len(codes) == len(set(codes))
    for species in ("DOG", "CAT"):
        assert any(r["select"].get("generic") and r["when"] == {"species": species} for r in data["rules"])


def test_helpers():
    from app.services import recommendation as r
    from app.services import rules
    assert r._interpolate([(4, 4, 80), (8, 8, 140)], 6) == 110
    assert r._interpolate([(4, 4, 80), (8, 8, 140)], 2) is None and r._interpolate([(4, 4, 80), (8, 8, 140)], 9) is None
    assert [rules.size_of_weight(w) for w in (2, 4, 10, 10.5, 25, 30, 60)] == [
        "XSMALL", "XSMALL", "SMALL", "MEDIUM", "MEDIUM", "LARGE", "GIANT"]
    snap = {"species": "CAT", "age_months": 36, "neutered": "T", "activity_level": "MEDIUM", "bcs": None, "weight_kg": 4}
    assert r.grams_from_energy(snap, 4000) == pytest.approx(70 * 4 ** 0.75 * 1.2 / 4)
    assert r.grams_from_energy(snap, None) is None
    assert r._age_text(5) == "5 個月大" and r._age_text(24) == "2 歲" and r._age_text(30) == "2 歲 6 個月"
