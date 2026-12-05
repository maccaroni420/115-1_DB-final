"""WP4：寵物檔案、體重與觀察、健康狀況、飲食歷程、回饋、從政府資料匯入。"""
import datetime as dt

import pytest

from conftest import add_breed, one


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def code(resp):
    return resp.json()["error"]["code"]


@pytest.fixture(scope="module")
def ctx(client):
    """兩位飼主、合作收容所的員工（啟用／待審核）、非合作收容所的員工，以及參考資料。"""
    db = client.db
    c = {}
    db.execute("INSERT INTO area VALUES (2, '臺北市')")
    db.execute(
        "INSERT INTO shelter (shelter_id, shelter_name, area_id, partner_status) VALUES"
        " (49, '合作收容所', 2, 'APPROVED'), (50, '非合作收容所', 2, 'NONE')")
    sync = one(db, "INSERT INTO sync_log (status, finished_at) VALUES ('SUCCESS', now()) RETURNING sync_id")
    animal = (
        "INSERT INTO shelter_animal (animal_id, animal_subid, shelter_id, kind, variety, sex, bodytype,"
        " age, sterilization, bacterin, status, source_updated_at, last_sync_id)"
        " VALUES (%s, %s, %s, %s, %s, %s, 'MEDIUM', %s, %s, 'F', 'OPEN', now(), %s)")
    db.execute(animal, (101, "N-101", 50, "狗", "柴犬", "F", "ADULT", "T", sync))
    db.execute(animal, (102, "N-102", 50, "貓", "混種貓", "M", "CHILD", "N", sync))
    db.execute(animal, (104, "P-104", 49, "狗", "混種犬", "M", "ADULT", "T", sync))
    db.execute(animal, (105, "N-105", 50, "狗", "混種犬", "M", "ADULT", "F", sync))

    for species, name in [("DOG", "米克斯犬"), ("DOG", "柴犬"), ("CAT", "米克斯貓"), ("CAT", "波斯貓")]:
        c[name] = add_breed(db, species, name)
    c["digest"] = one(db, "INSERT INTO condition (condition_code, condition_name, category) VALUES ('digestive_support', '消化系統敏感', 'SPECIAL_NEED') RETURNING condition_id")
    c["poultry"] = one(db, "INSERT INTO condition (condition_code, condition_name, category, allergen_group)"
                           " VALUES ('allergy_poultry', '禽肉過敏', 'ALLERGY', 'POULTRY') RETURNING condition_id")
    product = ("INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
               " VALUES (%s, %s, %s, 'DRY', 12, 3800) RETURNING product_id")
    c["dog_food"] = one(db, product, ("D1", "成犬乾糧", "DOG"))
    c["dog_food2"] = one(db, product, ("D2", "腸胃保健犬糧", "DOG"))
    c["cat_food"] = one(db, product, ("C1", "成貓乾糧", "CAT"))

    def register(email, **over):
        r = client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email,
                                                    "password": "password123", **over})
        assert r.status_code == 201, r.text
        return r.json()["token"], r.json()["account"]["account_id"]

    c["alice"], c["alice_id"] = register("alice@example.com")
    c["bob"], c["bob_id"] = register("bob@example.com")
    c["staff"], c["staff_id"] = register("staff@example.com", role="STAFF", shelter_id=49)
    c["staff_pending"], _ = register("pending@example.com", role="STAFF", shelter_id=49)
    c["staff_other"], _ = register("other@example.com", role="STAFF", shelter_id=50)
    db.execute("UPDATE account SET status = 'ACTIVE' WHERE email IN ('staff@example.com', 'other@example.com')")
    return c


def new_pet(client, token, **over):
    body = {"pet_name": "阿福", "sex": "M", "birth_date": "2022-05-01", "neutered": "T",
            "activity_level": "MEDIUM", **over}
    return client.post("/api/pets", headers=auth(token), json=body)


@pytest.fixture
def pet(client, ctx):
    r = new_pet(client, ctx["alice"], breed_id=ctx["米克斯犬"])
    assert r.status_code == 201, r.text
    return r.json()["pet_id"]


# ---------------------------------------------------------------- 寵物 CRUD

def test_create_pet_for_user(client, ctx):
    r = new_pet(client, ctx["alice"], breed_id=ctx["柴犬"], pet_name="小柴")
    p = r.json()
    assert r.status_code == 201
    assert (p["owner_id"], p["shelter_id"], p["source_animal_id"]) == (ctx["alice_id"], None, None)
    assert (p["breed_name"], p["species"], p["status"]) == ("柴犬", "DOG", "ACTIVE")   # 物種來自品種
    today = dt.date.today()
    assert p["age_months"] == (today.year - 2022) * 12 + today.month - 5 - (1 if today.day < 1 else 0)
    assert p["latest_weight_kg"] is None


def test_create_pet_for_staff_belongs_to_shelter(client, ctx):
    p = new_pet(client, ctx["staff"], breed_id=ctx["米克斯貓"], pet_name="咪咪").json()
    assert (p["owner_id"], p["shelter_id"], p["shelter_name"]) == (None, 49, "合作收容所")


@pytest.mark.parametrize("over,expected", [
    ({"breed_id": 99999}, "BREED_NOT_FOUND"),
    ({"pet_name": ""}, "INVALID"),
    ({"sex": "X"}, "INVALID"),
    ({"birth_date": "2999-01-01"}, "INVALID"),
    ({"activity_level": "NA"}, "INVALID"),
])
def test_create_pet_validation(client, ctx, over, expected):
    r = new_pet(client, ctx["alice"], **{"breed_id": ctx["米克斯犬"], **over})
    assert (r.status_code, code(r)) == (422, expected)


def test_pet_requires_login(client):
    assert client.get("/api/pets").status_code == 401
    assert new_pet(client, "bad-token", breed_id=1).status_code == 401


def test_list_pets_only_own(client, ctx, pet):
    mine = client.get("/api/pets", headers=auth(ctx["alice"])).json()
    assert pet in [p["pet_id"] for p in mine["items"]] and mine["total"] == len(mine["items"])
    assert pet not in [p["pet_id"] for p in client.get("/api/pets", headers=auth(ctx["bob"])).json()["items"]]


def test_staff_list_is_shelter_scoped_paged_and_searchable(client, ctx):
    new_pet(client, ctx["staff"], breed_id=ctx["米克斯犬"], pet_name="搜尋用小白")
    r = client.get("/api/pets?q=搜尋用&page_size=1", headers=auth(ctx["staff"])).json()
    assert r["total"] == 1 and r["items"][0]["pet_name"] == "搜尋用小白" and r["items"][0]["shelter_id"] == 49


def test_update_pet(client, ctx, pet):
    r = client.patch(f"/api/pets/{pet}", headers=auth(ctx["alice"]),
                     json={"pet_name": "阿福二世", "activity_level": "HIGH", "breed_id": ctx["柴犬"]})
    p = r.json()
    assert (p["pet_name"], p["activity_level"], p["breed_name"], p["sex"]) == ("阿福二世", "HIGH", "柴犬", "M")
    r = client.patch(f"/api/pets/{pet}", headers=auth(ctx["alice"]), json={"breed_id": 99999})
    assert code(r) == "BREED_NOT_FOUND"
    assert client.patch(f"/api/pets/{pet}", headers=auth(ctx["alice"]), json={"status": "DELETED"}).status_code == 422


def test_environment_and_expected_adult_weight(client, ctx, pet):
    """v4：生活環境與預期成年體重（選填，可清除）；犬同時填體型時體重須落在體型範圍內。"""
    h = auth(ctx["alice"])
    p = client.patch(f"/api/pets/{pet}", headers=h, json={
        "environment": "INDOOR", "adult_size": "SMALL", "expected_adult_weight_kg": 8.5}).json()
    assert (p["environment"], p["adult_size"], p["expected_adult_weight_kg"]) == ("INDOOR", "SMALL", 8.5)
    r = client.patch(f"/api/pets/{pet}", headers=h, json={"expected_adult_weight_kg": 30})
    assert (r.status_code, code(r)) == (422, "EXPECTED_WEIGHT_SIZE_MISMATCH")
    r = client.patch(f"/api/pets/{pet}", headers=h, json={"adult_size": "LARGE"})      # 8.5 不在大型範圍
    assert code(r) == "EXPECTED_WEIGHT_SIZE_MISMATCH"
    p = client.patch(f"/api/pets/{pet}", headers=h, json={"environment": None, "expected_adult_weight_kg": None}).json()
    assert (p["environment"], p["expected_adult_weight_kg"], p["adult_size"]) == (None, None, "SMALL")
    for bad in ({"environment": "BARN"}, {"expected_adult_weight_kg": 0}, {"expected_adult_weight_kg": 120}):
        assert client.patch(f"/api/pets/{pet}", headers=h, json=bad).status_code == 422
    # 貓也可以填預期成年體重（幼貓餵食表用），但不能填體型
    cat = new_pet(client, ctx["alice"], breed_id=ctx["米克斯貓"], environment="INDOOR", expected_adult_weight_kg=4.5)
    assert cat.status_code == 201 and cat.json()["expected_adult_weight_kg"] == 4.5


def test_delete_pet_is_soft_and_keeps_history(client, ctx, pet):
    client.post(f"/api/pets/{pet}/records", headers=auth(ctx["alice"]), json={"weight_kg": 9.5})
    assert client.delete(f"/api/pets/{pet}", headers=auth(ctx["alice"])).status_code == 204
    assert client.get(f"/api/pets/{pet}", headers=auth(ctx["alice"])).status_code == 404
    assert one(client.db, "SELECT status FROM pet WHERE pet_id = %s", (pet,)) == "DELETED"
    assert one(client.db, "SELECT count(*) FROM pet_record WHERE pet_id = %s", (pet,)) == 1


# ---------------------------------------------------------------- 存取控制

def test_other_user_gets_404_everywhere(client, ctx, pet):
    h = auth(ctx["bob"])
    assert client.get(f"/api/pets/{pet}", headers=h).status_code == 404
    assert client.patch(f"/api/pets/{pet}", headers=h, json={"pet_name": "x"}).status_code == 404
    assert client.delete(f"/api/pets/{pet}", headers=h).status_code == 404
    for sub in ("records", "conditions", "diets", "feedback"):
        assert client.get(f"/api/pets/{pet}/{sub}", headers=h).status_code == 404
    assert client.post(f"/api/pets/{pet}/records", headers=h, json={"weight_kg": 1}).status_code == 404


def test_staff_access_rules(client, ctx, pet):
    shelter_pet = new_pet(client, ctx["staff"], breed_id=ctx["米克斯犬"]).json()["pet_id"]
    assert client.get(f"/api/pets/{shelter_pet}", headers=auth(ctx["staff"])).status_code == 200
    # 飼主的寵物、別間收容所的寵物都看不到
    assert client.get(f"/api/pets/{pet}", headers=auth(ctx["staff"])).status_code == 404
    assert client.get(f"/api/pets/{shelter_pet}", headers=auth(ctx["staff_other"])).status_code == 404
    # 同收容所但帳號尚未啟用
    r = client.get(f"/api/pets/{shelter_pet}", headers=auth(ctx["staff_pending"]))
    assert (r.status_code, code(r)) == (403, "STAFF_PENDING")
    assert code(client.get("/api/pets", headers=auth(ctx["staff_pending"]))) == "STAFF_PENDING"
    # 收容所不是合作夥伴
    r = new_pet(client, ctx["staff_other"], breed_id=ctx["米克斯犬"])
    assert (r.status_code, code(r)) == (403, "SHELTER_NOT_PARTNER")


def test_staff_loses_access_after_pet_moves_to_owner(client, ctx):
    shelter_pet = new_pet(client, ctx["staff"], breed_id=ctx["米克斯犬"]).json()["pet_id"]
    client.post(f"/api/pets/{shelter_pet}/records", headers=auth(ctx["staff"]), json={"weight_kg": 12})
    client.db.execute("UPDATE pet SET shelter_id = NULL, owner_id = %s WHERE pet_id = %s",
                      (ctx["alice_id"], shelter_pet))
    assert client.get(f"/api/pets/{shelter_pet}", headers=auth(ctx["staff"])).status_code == 404
    records = client.get(f"/api/pets/{shelter_pet}/records", headers=auth(ctx["alice"])).json()
    # 飼主看得到收容期間由員工留下的紀錄
    assert [(r["weight_kg"], r["recorded_by_role"]) for r in records] == [(12, "STAFF")]


# ---------------------------------------------------------------- 體重與觀察

def test_records_history_and_latest_weight(client, ctx, pet):
    h = auth(ctx["alice"])
    assert client.post(f"/api/pets/{pet}/records", headers=h, json={"weight_kg": 10.2, "appetite": 4}).status_code == 201
    client.post(f"/api/pets/{pet}/records", headers=h, json={"stool": 3, "note": " 今天有點軟便 "})
    client.post(f"/api/pets/{pet}/records", headers=h, json={"weight_kg": 10.6, "activity": "HIGH"})
    client.post(f"/api/pets/{pet}/records", headers=h, json={"appetite": 5})
    records = client.get(f"/api/pets/{pet}/records", headers=h).json()
    assert [r["weight_kg"] for r in records] == [None, 10.6, None, 10.2]        # 新到舊，保留每一筆
    assert records[2]["note"] == "今天有點軟便" and records[0]["recorded_by_role"] == "USER"
    p = client.get(f"/api/pets/{pet}", headers=h).json()
    assert p["latest_weight_kg"] == 10.6                                         # 最新一筆「有體重」的紀錄


def test_records_date_range(client, ctx, pet):
    h = auth(ctx["alice"])
    client.db.execute(
        "INSERT INTO pet_record (pet_id, recorded_at, recorded_by, weight_kg) VALUES"
        " (%s, '2026-01-10 08:00+08', %s, 9), (%s, '2026-02-10 08:00+08', %s, 9.5)",
        (pet, ctx["alice_id"], pet, ctx["alice_id"]))
    r = client.get(f"/api/pets/{pet}/records?date_from=2026-01-01&date_to=2026-01-31", headers=h).json()
    assert [x["weight_kg"] for x in r] == [9]


@pytest.mark.parametrize("body", [{}, {"note": ""}, {"weight_kg": 0}, {"appetite": 6}, {"stool": 0},
                                  {"activity": "NA"}, {"weight_kg": 1000}])
def test_record_validation(client, ctx, pet, body):
    assert client.post(f"/api/pets/{pet}/records", headers=auth(ctx["alice"]), json=body).status_code == 422


# ---------------------------------------------------------------- 健康狀況

def test_conditions_add_resolve_and_reactivate(client, ctx, pet):
    h = auth(ctx["alice"])
    r = client.post(f"/api/pets/{pet}/conditions", headers=h,
                    json={"condition_id": ctx["poultry"], "since_date": "2026-01-05", "note": "吃雞肉會癢"})
    assert r.status_code == 201
    item = r.json()[0]
    assert (item["condition_name"], item["category"], item["allergen_group"], item["status"], item["since_date"]) == (
        "禽肉過敏", "ALLERGY", "POULTRY", "ACTIVE", "2026-01-05")
    client.post(f"/api/pets/{pet}/conditions", headers=h, json={"condition_id": ctx["digest"]})

    r = client.patch(f"/api/pets/{pet}/conditions/{ctx['poultry']}", headers=h, json={"status": "RESOLVED"})
    by_name = {c["condition_name"]: c for c in r.json()}
    assert by_name["禽肉過敏"]["status"] == "RESOLVED" and by_name["禽肉過敏"]["note"] == "吃雞肉會癢"
    assert r.json()[0]["condition_name"] == "消化系統敏感"                       # 持續中的排前面
    assert by_name["消化系統敏感"]["since_date"] == dt.date.today().isoformat()  # 沒給日期預設今天

    # 同一狀況再次新增：不會重複，而是重新設為持續中
    again = client.post(f"/api/pets/{pet}/conditions", headers=h, json={"condition_id": ctx["poultry"]}).json()
    assert len(again) == 2 and {c["status"] for c in again} == {"ACTIVE"}


def test_condition_errors(client, ctx, pet):
    h = auth(ctx["alice"])
    assert code(client.post(f"/api/pets/{pet}/conditions", headers=h, json={"condition_id": 99999})) == "CONDITION_NOT_FOUND"
    assert client.patch(f"/api/pets/{pet}/conditions/{ctx['digest']}", headers=h, json={"status": "RESOLVED"}).status_code == 404
    assert client.post(f"/api/pets/{pet}/conditions", headers=h,
                       json={"condition_id": ctx["digest"], "since_date": "2999-01-01"}).status_code == 422


# ---------------------------------------------------------------- 飲食歷程

def test_diet_history_with_platform_and_other_food(client, ctx, pet):
    h = auth(ctx["alice"])
    r = client.post(f"/api/pets/{pet}/diets", headers=h,
                    json={"food_name": " 他牌雞肉飼料 ", "start_date": "2026-01-01", "end_date": "2026-02-01", "daily_grams": 120})
    assert r.status_code == 201
    diets = client.post(f"/api/pets/{pet}/diets", headers=h,
                        json={"product_id": ctx["dog_food"], "start_date": "2026-02-01", "daily_grams": 110.5}).json()
    assert [(d["product_name"], d["food_name"], d["end_date"], d["daily_grams"]) for d in diets] == [
        ("成犬乾糧", None, None, 110.5), (None, "他牌雞肉飼料", "2026-02-01", 120)]
    assert diets[0]["recorded_by_role"] == "USER"

    diet_id = diets[0]["diet_id"]
    ended = client.patch(f"/api/pets/{pet}/diets/{diet_id}", headers=h, json={"end_date": "2026-03-01"}).json()
    assert ended[0]["end_date"] == "2026-03-01" and ended[0]["daily_grams"] == 110.5
    # 停止日期早於開始日期：由資料庫 CHECK 擋下
    r = client.patch(f"/api/pets/{pet}/diets/{diet_id}", headers=h, json={"end_date": "2026-01-01"})
    assert (r.status_code, code(r)) == (422, "RULE_VIOLATION")
    assert client.patch(f"/api/pets/{pet}/diets/999999", headers=h, json={"note": "x"}).status_code == 404


@pytest.mark.parametrize("body,expected", [
    ({"start_date": "2026-01-01", "daily_grams": 100}, "INVALID"),                              # 沒有食物
    ({"food_name": "x", "start_date": "2026-02-01", "end_date": "2026-01-01", "daily_grams": 100}, "INVALID"),
    ({"food_name": "x", "start_date": "2026-01-01", "daily_grams": 0}, "INVALID"),
    ({"product_id": 999999, "start_date": "2026-01-01", "daily_grams": 100}, "PRODUCT_NOT_FOUND"),
])
def test_diet_validation(client, ctx, pet, body, expected):
    r = client.post(f"/api/pets/{pet}/diets", headers=auth(ctx["alice"]), json=body)
    assert (r.status_code, code(r)) == (422, expected)


def test_diet_rejects_product_for_other_species(client, ctx, pet):
    r = client.post(f"/api/pets/{pet}/diets", headers=auth(ctx["alice"]),
                    json={"product_id": ctx["cat_food"], "start_date": "2026-01-01", "daily_grams": 60})
    assert code(r) == "PRODUCT_SPECIES_MISMATCH"


# ---------------------------------------------------------------- 回饋

def test_feedback_only_for_products_the_pet_has_eaten(client, ctx, pet):
    h = auth(ctx["alice"])
    r = client.post(f"/api/pets/{pet}/feedback", headers=h, json={"product_id": ctx["dog_food2"], "acceptance": 4})
    assert (r.status_code, code(r)) == (422, "NOT_EATEN")
    client.post(f"/api/pets/{pet}/diets", headers=h,
                json={"product_id": ctx["dog_food2"], "start_date": "2026-01-01", "daily_grams": 100})
    r = client.post(f"/api/pets/{pet}/feedback", headers=h,
                    json={"product_id": ctx["dog_food2"], "acceptance": 4, "comment": "很愛吃"})
    assert r.status_code == 201
    fb = r.json()[0]
    assert (fb["product_name"], fb["acceptance"], fb["comment"], fb["feedback_date"]) == (
        "腸胃保健犬糧", 4, "很愛吃", dt.date.today().isoformat())

    updated = client.patch(f"/api/feedback/{fb['feedback_id']}", headers=h, json={"acceptance": 2}).json()
    assert (updated[0]["acceptance"], updated[0]["comment"]) == (2, "很愛吃")
    assert client.patch(f"/api/feedback/{fb['feedback_id']}", headers=auth(ctx["bob"]), json={"acceptance": 5}).status_code == 404
    assert client.patch("/api/feedback/999999", headers=h, json={"acceptance": 5}).status_code == 404
    assert client.post(f"/api/pets/{pet}/feedback", headers=h,
                       json={"product_id": ctx["dog_food2"], "acceptance": 6}).status_code == 422


# ---------------------------------------------------------------- 從政府資料匯入

def test_import_fills_from_animal_and_estimates_birth(client, ctx):
    r = client.post("/api/pets/import", headers=auth(ctx["alice"]), json={"animal_id": 101})
    p = r.json()
    assert r.status_code == 201, r.text
    assert (p["source_animal_id"], p["breed_name"], p["sex"], p["neutered"], p["owner_id"]) == (
        101, "柴犬", "F", "T", ctx["alice_id"])
    assert p["birth_estimated"] is True and 35 <= p["age_months"] <= 36          # 成年 -> 粗估 3 歲
    assert p["pet_name"] == "柴犬" and p["activity_level"] == "MEDIUM"
    # 動物詳情會反映已建檔
    assert client.get("/api/animals/101").json()["pet_id"] == p["pet_id"]


def test_import_with_overrides_and_mixed_breed_fallback(client, ctx):
    r = client.post("/api/pets/import", headers=auth(ctx["bob"]),
                    json={"animal_id": 102, "pet_name": "奶茶", "birth_date": "2026-06-01", "activity_level": "HIGH"})
    p = r.json()
    assert (p["pet_name"], p["breed_name"], p["species"], p["birth_estimated"], p["activity_level"]) == (
        "奶茶", "米克斯貓", "CAT", False, "HIGH")


def test_import_same_animal_twice_conflicts(client, ctx):
    assert client.post("/api/pets/import", headers=auth(ctx["alice"]), json={"animal_id": 105}).status_code == 201
    r = client.post("/api/pets/import", headers=auth(ctx["bob"]), json={"animal_id": 105})
    assert r.status_code == 409 and r.json()["error"]["message"] == "此動物已有平台寵物檔案"
    assert one(client.db, "SELECT count(*) FROM pet WHERE source_animal_id = 105") == 1


def test_import_rules(client, ctx):
    h = auth(ctx["alice"])
    r = client.post("/api/pets/import", headers=h, json={"animal_id": 104})
    assert (r.status_code, code(r)) == (409, "USE_TRANSFER")                      # 合作收容所走移轉
    assert client.post("/api/pets/import", headers=h, json={"animal_id": 999}).status_code == 404
    assert client.post("/api/pets/import", headers=auth(ctx["staff"]), json={"animal_id": 101}).status_code == 403


def test_import_rejects_breed_of_wrong_species(client, ctx):
    client.db.execute(
        "INSERT INTO shelter_animal (animal_id, animal_subid, shelter_id, kind, variety, sex, bodytype,"
        " sterilization, bacterin, status, source_updated_at, last_sync_id)"
        " SELECT 106, 'N-106', 50, '狗', '混種犬', 'M', 'SMALL', 'F', 'F', 'OPEN', now(), max(sync_id) FROM sync_log")
    r = client.post("/api/pets/import", headers=auth(ctx["alice"]), json={"animal_id": 106, "breed_id": ctx["波斯貓"]})
    assert code(r) == "BREED_SPECIES_MISMATCH"


def test_delete_blocked_while_transfer_pending(client, ctx):
    shelter_pet = new_pet(client, ctx["staff"], breed_id=ctx["米克斯犬"]).json()["pet_id"]
    client.db.execute("INSERT INTO adoption_transfer (pet_id, shelter_id, staff_id, adopter_id) VALUES (%s, 49, %s, %s)",
                      (shelter_pet, ctx["staff_id"], ctx["alice_id"]))
    r = client.delete(f"/api/pets/{shelter_pet}", headers=auth(ctx["staff"]))
    assert (r.status_code, code(r)) == (409, "TRANSFER_PENDING")
