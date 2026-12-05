"""WP3：公開的唯讀 API（產品目錄、待領養動物、參考資料）與行為事件上報。"""
import pytest

from conftest import add_breed, one


@pytest.fixture(scope="module", autouse=True)
def data(client):
    db = client.db
    d = {}
    db.execute("INSERT INTO area VALUES (2, '臺北市'), (3, '新北市')")
    db.execute(
        "INSERT INTO shelter (shelter_id, shelter_name, address, tel, area_id, partner_status) VALUES"
        " (49, '臺北市動物之家', '臺北市內湖區', '02-87913254', 2, 'APPROVED'),"
        " (50, '板橋動物之家', '新北市板橋區', '02-29596353', 3, 'NONE')")
    sync = one(db, "INSERT INTO sync_log (status, finished_at) VALUES ('SUCCESS', now()) RETURNING sync_id")
    animal = (
        "INSERT INTO shelter_animal (animal_id, animal_subid, shelter_id, kind, variety, sex, bodytype,"
        " age, sterilization, bacterin, status, open_date, source_updated_at, last_sync_id)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'F', %s, %s, now(), %s)")
    for row in [
        (1, "A1", 49, "狗", "混種犬", "M", "MEDIUM", "ADULT", "T", "OPEN", "2026-11-01"),
        (2, "A2", 49, "貓", "混種貓", "F", "SMALL", "CHILD", "F", "OPEN", "2026-11-05"),
        (3, "A3", 50, "狗", "柴犬", "F", "MEDIUM", "ADULT", "N", "OPEN", "2026-11-03"),
        (4, "A4", 50, "貓", "混種貓", "N", "SMALL", None, "N", "OPEN", None),
        (5, "A5", 49, "狗", "貴賓犬", "M", "SMALL", "ADULT", "T", "NONE", "2026-10-01"),
    ]:
        db.execute(animal, (*row, sync))

    d["mix"] = add_breed(db, "DOG", "米克斯犬")
    d["poodle"] = add_breed(db, "DOG", "貴賓犬")
    d["shiba"] = add_breed(db, "DOG", "柴犬")
    add_breed(db, "CAT", "米克斯貓")
    d["digest"] = one(db, "INSERT INTO condition (condition_code, condition_name, category) VALUES ('digestive_support', '消化系統敏感', 'SPECIAL_NEED') RETURNING condition_id")
    d["skin"] = one(db, "INSERT INTO condition (condition_code, condition_name, category) VALUES ('skin_and_coat_support', '皮膚毛髮敏感', 'SPECIAL_NEED') RETURNING condition_id")
    db.execute("INSERT INTO condition (condition_code, condition_name, category, allergen_group) VALUES ('allergy_poultry', '禽肉過敏', 'ALLERGY', 'POULTRY')")
    corn = one(db, "INSERT INTO ingredient (ingredient_name) VALUES ('玉米') RETURNING ingredient_id")
    poultry = one(db, "INSERT INTO ingredient (ingredient_name) VALUES ('脫水禽肉蛋白') RETURNING ingredient_id")
    rice = one(db, "INSERT INTO ingredient (ingredient_name, origin_unspecified) VALUES ('動物脂肪', true) RETURNING ingredient_id")
    db.execute("INSERT INTO ingredient_allergen VALUES (%s, 'CORN'), (%s, 'POULTRY')", (corn, poultry))

    product = (
        "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month,"
        " age_max_month, neutered_target, environment, protein_pct, kcal_per_kg, status)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 3800, %s) RETURNING product_id")
    d["mini_adult"] = one(db, product, ("P1", "小型成犬乾糧", "DOG", "DRY", 10, 96, "ANY", "ANY", 27, "ON_SALE"))
    d["puppy"] = one(db, product, ("P2", "中型幼犬乾糧", "DOG", "DRY", 2, 12, "ANY", "ANY", 30, "ON_SALE"))
    d["poodle_food"] = one(db, product, ("P3", "貴賓成犬專用乾糧", "DOG", "DRY", 10, None, "ANY", "ANY", 28, "ON_SALE"))
    d["cat_neutered"] = one(db, product, ("P4", "絕育成貓乾糧", "CAT", "DRY", 12, 84, "NEUTERED", "INDOOR", 37, "ON_SALE"))
    d["cat_wet"] = one(db, product, ("P5", "成貓主食濕糧", "CAT", "WET", 12, None, "ANY", "ANY", None, "ON_SALE"))
    d["old"] = one(db, product, ("P6", "已停產犬糧", "DOG", "DRY", 12, None, "ANY", "ANY", 25, "DISCONTINUED"))
    db.execute("INSERT INTO product_size (product_id, adult_size) VALUES (%s, 'SMALL'), (%s, 'XSMALL'), (%s, 'MEDIUM')",
               (d["mini_adult"], d["mini_adult"], d["puppy"]))

    pkg = ("INSERT INTO product_package (product_id, sku, unit_weight_g, unit_count, list_price, price_basis,"
           " price_source, price_observed_at, status) VALUES (%s, %s, %s, %s, %s, 'PACKAGE', 'PChome 24h', '2026-12-03', %s)")
    for row in [
        (d["mini_adult"], "1000000000001", 2000, 1, 760, "ON_SALE"),
        (d["mini_adult"], "1000000000002", 8000, 1, 2460, "ON_SALE"),
        (d["mini_adult"], "1000000000003", 500, 1, 100, "OFF_SHELF"),     # 下架包裝不計入最低價
        (d["puppy"], "1000000000004", 4000, 1, 1360, "ON_SALE"),
        (d["poodle_food"], "1000000000005", 1500, 1, 640, "ON_SALE"),
        (d["cat_neutered"], "1000000000006", 2000, 1, 870, "ON_SALE"),
        (d["cat_wet"], "1000000000007", 85, 12, 50, "ON_SALE"),
    ]:
        db.execute(pkg, row)
    db.execute("INSERT INTO product_breed VALUES (%s, %s)", (d["poodle_food"], d["poodle"]))
    db.execute("INSERT INTO product_condition VALUES (%s, %s, '官網標示'), (%s, %s, '官網標示'), (%s, %s, '官網標示')",
               (d["mini_adult"], d["digest"], d["mini_adult"], d["skin"], d["puppy"], d["digest"]))
    db.execute("INSERT INTO product_ingredient VALUES (%s, %s, 2), (%s, %s, 1), (%s, %s, 1), (%s, %s, 1)",
               (d["mini_adult"], corn, d["mini_adult"], poultry, d["poodle_food"], corn, d["puppy"], rice))
    db.execute("INSERT INTO feeding_guide (product_id, guide_no, feed_mode, activity_level, body_weight_kg_min,"
               " dry_g_min, source_text) VALUES (%s, 1, 'DRY_ONLY', 'MEDIUM', 4, 81, '81 g'),"
               " (%s, 2, 'DRY_ONLY', 'MEDIUM', 8, 136, '136 g')", (d["mini_adult"], d["mini_adult"]))
    db.execute("INSERT INTO product_benefit VALUES (%s, 1, '消化健康', '幫助維持消化道健康'), (%s, 2, '適口性', %s)",
               (d["mini_adult"], d["mini_adult"], "98% 的狗狗喜愛"))
    db.execute("INSERT INTO product_pair VALUES (%s, %s, 'BEST_MATCH')", (d["cat_neutered"], d["cat_wet"]))

    owner = one(db, "INSERT INTO account (name, email, password_hash, role, status)"
                    " VALUES ('u', 'u@example.com', 'x', 'USER', 'ACTIVE') RETURNING account_id")
    d["pet"] = one(db, "INSERT INTO pet (breed_id, owner_id, source_animal_id, pet_name, sex, birth_date,"
                       " neutered, activity_level) VALUES (%s, %s, 3, '小柴', 'F', '2023-01-01', 'N', 'MEDIUM')"
                       " RETURNING pet_id", (d["shiba"], owner))
    return d


def names(resp):
    assert resp.status_code == 200, resp.text
    return [p["product_name"] for p in resp.json()["items"]]


# ---------------------------------------------------------------- 產品列表

def test_products_default_lists_on_sale_sorted_by_name(client):
    r = client.get("/api/products")
    body = r.json()
    assert body["total"] == 5 and "已停產犬糧" not in names(r)
    assert names(r) == sorted(names(r))
    assert (body["page"], body["page_size"]) == (1, 20)


def test_product_list_item_shape(client, data):
    item = next(p for p in client.get("/api/products").json()["items"] if p["product_id"] == data["mini_adult"])
    assert item["min_price"] == 760 and item["package_count"] == 2      # 不含下架包裝
    assert item["conditions"] == ["消化系統敏感", "皮膚毛髮敏感"]
    assert item["breed_specific"] is False
    assert item["sizes"] == ["XSMALL", "SMALL"] and item["environment"] == "ANY"


@pytest.mark.parametrize("query,expected", [
    ("species=CAT", {"絕育成貓乾糧", "成貓主食濕糧"}),
    ("species=CAT&category=WET", {"成貓主食濕糧"}),
    ("q=幼犬", {"中型幼犬乾糧"}),
    ("species=DOG&age_month=6", {"中型幼犬乾糧"}),
    ("species=DOG&age_month=120", {"貴賓成犬專用乾糧"}),            # 上限 NULL = 無上限
    ("species=DOG&size=SMALL", {"小型成犬乾糧", "貴賓成犬專用乾糧"}),   # 沒有體型資料 = 不限
    ("species=DOG&size=GIANT", {"貴賓成犬專用乾糧"}),
    ("environment=INDOOR", {"絕育成貓乾糧"}),
    ("species=CAT&environment=ANY", {"成貓主食濕糧"}),
    ("species=DOG&exclude_allergens=POULTRY", {"中型幼犬乾糧", "貴賓成犬專用乾糧"}),   # 沒有成分資料的不列出
    ("species=DOG&exclude_allergens=POULTRY&exclude_allergens=CORN", {"中型幼犬乾糧"}),
    ("species=CAT&neutered=false", {"成貓主食濕糧"}),              # 未絕育不顯示絕育專用
    ("species=CAT&neutered=true", {"絕育成貓乾糧", "成貓主食濕糧"}),
    ("price_max=700", {"貴賓成犬專用乾糧", "成貓主食濕糧"}),
    ("price_min=800&price_max=1500", {"中型幼犬乾糧", "絕育成貓乾糧"}),
])
def test_product_filters(client, query, expected):
    assert set(names(client.get(f"/api/products?{query}"))) == expected


def test_product_filter_by_breed_includes_generic_and_own_breed_only(client, data):
    poodle = set(names(client.get(f"/api/products?species=DOG&breed_id={data['poodle']}")))
    shiba = set(names(client.get(f"/api/products?species=DOG&breed_id={data['shiba']}")))
    assert "貴賓成犬專用乾糧" in poodle and "貴賓成犬專用乾糧" not in shiba
    assert {"小型成犬乾糧", "中型幼犬乾糧"} <= shiba


def test_product_filter_conditions_must_all_match(client, data):
    one_need = names(client.get(f"/api/products?condition_ids={data['digest']}"))
    both = names(client.get(f"/api/products?condition_ids={data['digest']}&condition_ids={data['skin']}"))
    assert set(one_need) == {"小型成犬乾糧", "中型幼犬乾糧"} and both == ["小型成犬乾糧"]


def test_product_sort_and_pagination(client):
    asc = client.get("/api/products?sort=price_asc&page_size=2")
    assert names(asc) == ["成貓主食濕糧", "貴賓成犬專用乾糧"] and asc.json()["total"] == 5
    page3 = client.get("/api/products?sort=price_asc&page_size=2&page=3")
    assert names(page3) == ["中型幼犬乾糧"]
    assert names(client.get("/api/products?sort=price_desc&page_size=1")) == ["中型幼犬乾糧"]


@pytest.mark.parametrize("query", ["species=PIG", "page=0", "page_size=101", "size=HUGE", "sort=random",
                                   "exclude_allergens=PEANUT"])
def test_product_list_rejects_bad_params(client, query):
    r = client.get(f"/api/products?{query}")
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID"


def test_product_search_is_injection_safe(client):
    r = client.get("/api/products", params={"q": "'; DROP TABLE product; --"})
    assert r.status_code == 200 and r.json()["total"] == 0
    assert client.get("/api/products").json()["total"] == 5


# ---------------------------------------------------------------- 產品詳情

def test_product_detail(client, data):
    p = client.get(f"/api/products/{data['mini_adult']}").json()
    assert p["product_name"] == "小型成犬乾糧" and p["moisture_pct"] is None
    assert [k["net_weight_g"] for k in p["packages"]] == [500, 2000, 8000]
    assert p["packages"][1] | {"package_id": None} == {
        "package_id": None, "sku": "1000000000001", "unit_weight_g": 2000, "unit_count": 1, "net_weight_g": 2000,
        "list_price": 760, "price_basis": "PACKAGE", "price_source": "PChome 24h",
        "price_observed_at": "2026-12-03", "status": "ON_SALE"}
    assert [(i["seq_no"], i["ingredient_name"], i["allergen_groups"]) for i in p["ingredients"]] == [
        (1, "脫水禽肉蛋白", ["POULTRY"]), (2, "玉米", ["CORN"])]           # 依成分表順序
    assert {c["condition_name"] for c in p["conditions"]} == {"消化系統敏感", "皮膚毛髮敏感"}
    assert p["conditions"][0]["basis"] == "官網標示"
    assert [(g["body_weight_kg_min"], g["dry_g_min"], g["source_text"]) for g in p["feeding_guide"]] == [
        (4, 81, "81 g"), (8, 136, "136 g")]
    assert p["breeds"] == [] and p["sizes"] == ["XSMALL", "SMALL"]
    # 產品特色原文顯示，但含百分比等宣稱的整筆不回傳（SPEC §10.3）
    assert p["benefits"] == [{"seq_no": 1, "label": "消化健康", "description": "幫助維持消化道健康"}]
    assert "Royal Canin" in p["attribution"]


def test_product_detail_official_pairs_both_directions(client, data):
    dry = client.get(f"/api/products/{data['cat_neutered']}").json()
    wet = client.get(f"/api/products/{data['cat_wet']}").json()
    assert [(q["product_name"], q["category"]) for q in dry["official_pairs"]] == [("成貓主食濕糧", "WET")]
    assert [q["product_name"] for q in wet["official_pairs"]] == ["絕育成貓乾糧"]
    assert wet["packages"][0]["net_weight_g"] == 85 * 12 and dry["environment"] == "INDOOR"
    puppy = client.get(f"/api/products/{data['puppy']}").json()
    assert puppy["ingredients"][0]["origin_unspecified"] is True and puppy["ingredients"][0]["allergen_groups"] == []


def test_product_detail_breeds(client, data):
    p = client.get(f"/api/products/{data['poodle_food']}").json()
    assert [b["breed_name"] for b in p["breeds"]] == ["貴賓犬"]


def test_product_detail_not_found_or_discontinued(client, data):
    assert client.get("/api/products/999999").status_code == 404
    assert client.get(f"/api/products/{data['old']}").status_code == 404
    assert client.get("/api/products/abc").status_code == 422


# ---------------------------------------------------------------- 待領養動物

def ids(resp):
    assert resp.status_code == 200, resp.text
    return [a["animal_id"] for a in resp.json()["items"]]


def test_animals_default_only_open_newest_first(client):
    r = client.get("/api/animals")
    assert ids(r) == [2, 3, 1, 4] and r.json()["total"] == 4       # 5 號已非公告中；無日期排最後


@pytest.mark.parametrize("query,expected", [
    ("kind=狗", [3, 1]), ("kind=貓", [2, 4]), ("variety=柴", [3]), ("sex=F", [2, 3]),
    ("age=CHILD", [2]), ("bodytype=SMALL", [2, 4]), ("sterilization=T", [1]),
    ("area_id=3", [3, 4]), ("shelter_id=49", [2, 1]), ("partner_only=true", [2, 1]),
    ("kind=狗&area_id=2", [1]), ("kind=鳥", []),
])
def test_animal_filters(client, query, expected):
    assert ids(client.get(f"/api/animals?{query}")) == expected


def test_animal_list_item_has_shelter_area_and_profile_flag(client):
    items = {a["animal_id"]: a for a in client.get("/api/animals").json()["items"]}
    assert (items[1]["shelter_name"], items[1]["area_name"], items[1]["partner_status"]) == (
        "臺北市動物之家", "臺北市", "APPROVED")
    assert items[3]["has_pet_profile"] is True and items[1]["has_pet_profile"] is False


def test_animal_detail(client, data):
    a = client.get("/api/animals/3").json()
    assert (a["shelter_tel"], a["shelter_address"], a["area_name"]) == ("02-29596353", "新北市板橋區", "新北市")
    assert a["pet_id"] == data["pet"] and a["supported_species"] == "DOG" and a["synced_at"]
    cat = client.get("/api/animals/4").json()
    assert cat["supported_species"] == "CAT" and cat["pet_id"] is None
    assert client.get("/api/animals/999").status_code == 404


def test_animal_kinds(client):
    kinds = client.get("/api/animals/kinds").json()
    assert kinds[0] == {"kind": "狗", "n": 2}                      # 數量多的在前
    assert {(k["kind"], k["n"]) for k in kinds} == {("狗", 2), ("貓", 2)}   # 非犬貓不會被同步進來


# ---------------------------------------------------------------- 參考資料

def test_reference_lists(client):
    assert [b["breed_name"] for b in client.get("/api/breeds?species=DOG").json()][0] == "米克斯犬"
    assert len(client.get("/api/breeds").json()) == 4
    allergy = client.get("/api/conditions?category=ALLERGY").json()
    assert [(c["condition_name"], c["allergen_group"]) for c in allergy] == [("禽肉過敏", "POULTRY")]
    assert len(client.get("/api/conditions").json()) == 3
    ingredients = {i["ingredient_name"]: i for i in client.get("/api/ingredients").json()}
    assert len(ingredients) == 3 and ingredients["玉米"]["allergen_groups"] == ["CORN"]
    assert client.get("/api/breeds?species=DOG").json()[0]["breed_code"] == "mixed_dog"
    assert [a["area_name"] for a in client.get("/api/areas").json()] == ["臺北市", "新北市"]
    assert [s["shelter_id"] for s in client.get("/api/shelters").json()] == [49, 50]
    assert [s["shelter_id"] for s in client.get("/api/shelters?area_id=3").json()] == [50]
    assert [s["shelter_id"] for s in client.get("/api/shelters?partner_only=true").json()] == [49]


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


# ---------------------------------------------------------------- 行為事件

@pytest.fixture
def events(monkeypatch):
    from app import mongo
    captured = []
    monkeypatch.setattr(mongo, "log_event",
                        lambda t, payload, account=None, session_id=None: captured.append(
                            {"type": t, "payload": payload, "account": account, "session_id": session_id}))
    return captured


def test_product_search_is_logged_with_filters_and_result_count(client, events):
    client.get("/api/products?species=CAT&category=WET&price_max=100", headers={"X-Session-Id": "tab-1"})
    assert events == [{
        "type": "product_search", "account": None, "session_id": "tab-1",
        "payload": {"filters": {"species": "CAT", "category": "WET", "price_max": 100},
                    "sort": "name", "page": 1, "result_count": 1}}]


def test_zero_result_search_is_logged(client, events):
    client.get("/api/products?species=CAT&category=MILK")
    assert events[0]["payload"]["result_count"] == 0


def test_animal_search_is_logged_with_account_when_logged_in(client, events):
    token = client.post("/api/auth/register", json={
        "name": "記錄者", "email": "logger@example.com", "password": "password123"}).json()["token"]
    client.get("/api/animals?kind=貓", headers={"Authorization": f"Bearer {token}"})
    e = events[0]
    assert e["type"] == "animal_search" and e["account"]["email"] == "logger@example.com"
    assert e["payload"] == {"filters": {"kind": "貓"}, "page": 1, "result_count": 2}


def test_client_events_whitelist_fields(client, events):
    r = client.post("/api/events", json={"type": "product_view",
                                         "payload": {"product_id": 7, "note": "<script>", "rank_no": 1}})
    assert r.status_code == 202 and events == [
        {"type": "product_view", "payload": {"product_id": 7}, "account": None, "session_id": None}]


def test_client_events_reject_unknown_type_and_ignore_empty_payload(client, events):
    assert client.post("/api/events", json={"type": "product_search", "payload": {}}).status_code == 422
    assert client.post("/api/events", json={"type": "animal_view", "payload": {"animal_id": "x"}}).status_code == 202
    assert events == []
