"""WP6：管理者功能——帳號、產品維護、分類、政府資料同步。"""
import time

import pytest

from conftest import one


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def code(resp):
    return resp.json()["error"]["code"]


@pytest.fixture(scope="module")
def ctx(client):
    db = client.db
    c = {}

    def register(name, role=None):
        r = client.post("/api/auth/register", json={"name": name, "email": f"{name}@example.com", "password": "password123"})
        c[name], c[name + "_id"] = r.json()["token"], r.json()["account"]["account_id"]
        if role:
            db.execute("UPDATE account SET role = %s WHERE account_id = %s", (role, c[name + "_id"]))

    register("root", "ADMIN")
    register("user1")
    register("user2")
    c["admin"] = auth(c["root"])
    c["dog"] = one(db, "INSERT INTO breed (species, breed_name) VALUES ('DOG', '柴犬') RETURNING breed_id")
    c["cat"] = one(db, "INSERT INTO breed (species, breed_name) VALUES ('CAT', '波斯貓') RETURNING breed_id")
    return c


PRODUCT = {"rc_item_code": "T100", "product_name": "測試成犬糧", "species": "DOG", "category": "DRY",
           "age_min_month": 12, "protein_pct": 26.5, "kcal_per_kg": 3900}


@pytest.fixture(scope="module")
def product(client, ctx):
    r = client.post("/api/admin/products", headers=ctx["admin"], json=PRODUCT)
    assert r.status_code == 201, r.text
    return r.json()["product_id"]


# ---------------------------------------------------------------- 權限

@pytest.mark.parametrize("method,path", [
    ("get", "/api/admin/accounts"), ("get", "/api/admin/products"), ("get", "/api/admin/conditions"),
    ("get", "/api/admin/sync-logs"), ("post", "/api/admin/sync/run"), ("get", "/api/admin/animals/quality"),
])
def test_admin_endpoints_require_admin(client, ctx, method, path):
    assert getattr(client, method)(path).status_code == 401
    assert getattr(client, method)(path, headers=auth(ctx["user1"])).status_code == 403


# ---------------------------------------------------------------- 帳號

def test_list_accounts_with_filters(client, ctx):
    r = client.get("/api/admin/accounts", headers=ctx["admin"]).json()
    assert r["total"] == 3 and "password_hash" not in r["items"][0]
    assert [a["name"] for a in client.get("/api/admin/accounts?role=ADMIN", headers=ctx["admin"]).json()["items"]] == ["root"]
    assert client.get("/api/admin/accounts?q=USER2", headers=ctx["admin"]).json()["total"] == 1


def test_suspend_takes_effect_immediately_and_can_be_restored(client, ctx):
    user = auth(ctx["user2"])
    assert client.get("/api/me", headers=user).status_code == 200
    r = client.patch(f"/api/admin/accounts/{ctx['user2_id']}", headers=ctx["admin"], json={"status": "SUSPENDED"})
    assert r.status_code == 204
    assert client.get("/api/me", headers=user).status_code == 401          # 不必等登入憑證過期
    client.patch(f"/api/admin/accounts/{ctx['user2_id']}", headers=ctx["admin"], json={"status": "ACTIVE"})
    assert client.get("/api/me", headers=user).status_code == 200


def test_account_status_rules(client, ctx):
    admin = ctx["admin"]
    assert code(client.patch(f"/api/admin/accounts/{ctx['root_id']}", headers=admin, json={"status": "SUSPENDED"})) == "SELF"
    assert client.patch("/api/admin/accounts/999999", headers=admin, json={"status": "SUSPENDED"}).status_code == 404
    assert client.patch(f"/api/admin/accounts/{ctx['user1_id']}", headers=admin, json={"status": "DELETED"}).status_code == 422


# ---------------------------------------------------------------- 產品

def test_create_product_and_validation(client, ctx, product):
    p = client.get(f"/api/admin/products/{product}", headers=ctx["admin"]).json()
    assert (p["product_name"], p["status"], p["neutered_target"], p["moisture_pct"], p["protein_pct"]) == (
        "測試成犬糧", "ON_SALE", "ANY", None, 26.5)
    dup = client.post("/api/admin/products", headers=ctx["admin"], json=PRODUCT)
    assert dup.status_code == 409 and dup.json()["error"]["message"] == "此官網產品編號已存在"
    for bad in ({"species": "PIG"}, {"protein_pct": 120}, {"age_min_month": -1}, {"product_name": ""}):
        assert client.post("/api/admin/products", headers=ctx["admin"], json={**PRODUCT, "rc_item_code": "T999", **bad}).status_code == 422
    r = client.post("/api/admin/products", headers=ctx["admin"],
                    json={**PRODUCT, "rc_item_code": "T998", "age_min_month": 24, "age_max_month": 12})
    assert r.status_code == 422


def test_update_product_partial_and_db_check(client, ctx, product):
    r = client.patch(f"/api/admin/products/{product}", headers=ctx["admin"],
                     json={"product_name": "測試成犬糧（新）", "fat_pct": 14, "age_max_month": 96})
    p = r.json()
    assert (p["product_name"], p["fat_pct"], p["age_max_month"], p["protein_pct"]) == ("測試成犬糧（新）", 14, 96, 26.5)
    r = client.patch(f"/api/admin/products/{product}", headers=ctx["admin"], json={"age_min_month": 120})
    assert (r.status_code, code(r)) == (422, "RULE_VIOLATION")              # 低於上限由資料庫 CHECK 把關
    assert client.patch("/api/admin/products/999999", headers=ctx["admin"], json={"fat_pct": 1}).status_code == 404


def test_packages(client, ctx, product):
    admin = ctx["admin"]
    p = client.post(f"/api/admin/products/{product}/packages", headers=admin,
                    json={"sku": "4710000000011", "net_weight_g": 2000, "list_price": 780}).json()
    package_id = p["packages"][0]["package_id"]
    assert p["packages"][0]["status"] == "ON_SALE"
    assert client.post(f"/api/admin/products/{product}/packages", headers=admin,
                       json={"sku": "4710000000011", "net_weight_g": 8000, "list_price": 2400}).status_code == 409
    assert client.post(f"/api/admin/products/{product}/packages", headers=admin,
                       json={"sku": "abc", "net_weight_g": 8000, "list_price": 2400}).status_code == 422
    assert client.post(f"/api/admin/products/{product}/packages", headers=admin,
                       json={"sku": "4710000000099", "net_weight_g": 8000, "list_price": 0}).status_code == 422
    no_price = client.post(f"/api/admin/products/{product}/packages", headers=admin,
                           json={"sku": "4710000000098", "net_weight_g": 15000}).json()
    assert [k["list_price"] for k in no_price["packages"] if k["sku"] == "4710000000098"] == [None]   # 未提供價格
    p = client.patch(f"/api/admin/products/{product}/packages/{package_id}", headers=admin,
                     json={"list_price": 820, "status": "OFF_SHELF"}).json()
    assert (p["packages"][0]["list_price"], p["packages"][0]["status"], p["packages"][0]["net_weight_g"]) == (820, "OFF_SHELF", 2000)
    assert client.patch(f"/api/admin/products/{product}/packages/999999", headers=admin, json={"list_price": 1}).status_code == 404
    # 下架的包裝不計入目錄的最低價
    listed = client.get("/api/products?q=測試成犬糧").json()["items"][0]
    assert listed["min_price"] is None and listed["package_count"] == 1   # 只剩沒有價格的上架包裝


def test_product_conditions_breeds_and_guide_enforce_db_rules(client, ctx, product):
    admin = ctx["admin"]
    need = client.post("/api/admin/conditions", headers=admin, json={"condition_code": "joint_support", "condition_name": "關節保健", "category": "SPECIAL_NEED"}).json()
    allergy = client.post("/api/admin/conditions", headers=admin,
                          json={"condition_code": "allergy_beef", "condition_name": "牛肉過敏", "category": "ALLERGY", "allergen_group": "BEEF"}).json()

    p = client.put(f"/api/admin/products/{product}/conditions", headers=admin,
                   json=[{"condition_id": need["condition_id"], "basis": "官網產品頁標示"}]).json()
    assert [(c["condition_name"], c["basis"]) for c in p["conditions"]] == [("關節保健", "官網產品頁標示")]
    # 過敏類別不可作為產品適用需求（trigger）；失敗時原本的設定不變
    r = client.put(f"/api/admin/products/{product}/conditions", headers=admin,
                   json=[{"condition_id": allergy["condition_id"], "basis": "x"}])
    assert (r.status_code, r.json()["error"]["message"]) == (422, "產品適用需求不可為過敏類別的狀況")
    assert len(client.get(f"/api/admin/products/{product}", headers=admin).json()["conditions"]) == 1
    kidney = client.post("/api/admin/conditions", headers=admin, json={
        "condition_code": "kidney_support", "condition_name": "腎臟疾病", "category": "HEALTH", "vet_referral": True}).json()
    r = client.put(f"/api/admin/products/{product}/conditions", headers=admin,
                   json=[{"condition_id": kidney["condition_id"], "basis": "x"}])
    assert (r.status_code, r.json()["error"]["message"]) == (422, "產品適用需求不可為需轉介獸醫的狀況")

    assert [b["breed_name"] for b in client.put(f"/api/admin/products/{product}/breeds", headers=admin, json=[ctx["dog"]]).json()["breeds"]] == ["柴犬"]
    r = client.put(f"/api/admin/products/{product}/breeds", headers=admin, json=[ctx["cat"]])
    assert (r.status_code, r.json()["error"]["message"]) == (422, "產品適用品種的物種必須與產品物種相同")
    # 已設定適用品種的產品不可改物種（trigger）
    r = client.patch(f"/api/admin/products/{product}", headers=admin, json={"species": "CAT"})
    assert r.json()["error"]["message"] == "產品已設定適用品種，不可變更物種"

    guide = [{"body_weight_kg": 5, "activity_level": "MEDIUM", "daily_grams": 90},
             {"body_weight_kg": 10, "activity_level": "MEDIUM", "daily_grams": 150}]
    assert len(client.put(f"/api/admin/products/{product}/feeding-guide", headers=admin, json=guide).json()["feeding_guide"]) == 2
    r = client.put(f"/api/admin/products/{product}/feeding-guide", headers=admin, json=[guide[0], guide[0]])
    assert r.status_code == 409                                            # 同一組體重／活動量／月齡不可重複
    assert len(client.get(f"/api/admin/products/{product}", headers=admin).json()["feeding_guide"]) == 2


def test_discontinue_hides_from_catalog_but_keeps_history(client, ctx, product):
    admin = ctx["admin"]
    assert client.get(f"/api/products/{product}").status_code == 200
    assert client.post(f"/api/admin/products/{product}/discontinue", headers=admin).json()["status"] == "DISCONTINUED"
    assert client.get(f"/api/products/{product}").status_code == 404
    assert client.get("/api/products?q=測試成犬糧").json()["total"] == 0
    listed = client.get("/api/admin/products?q=測試成犬糧", headers=admin).json()
    assert listed["total"] == 1 and listed["items"][0]["status"] == "DISCONTINUED"
    assert one(client.db, "SELECT count(*) FROM product WHERE product_id = %s", (product,)) == 1   # 不是刪除
    assert client.post(f"/api/admin/products/{product}/relist", headers=admin).json()["status"] == "ON_SALE"
    assert client.post("/api/admin/products/999999/discontinue", headers=admin).status_code == 404


# ---------------------------------------------------------------- 分類

def test_condition_crud_and_delete_restricted_when_in_use(client, ctx, product):
    admin = ctx["admin"]
    assert code(client.post("/api/admin/conditions", headers=admin, json={"condition_code": "x", "condition_name": "x", "category": "ALLERGY"})) == "ALLERGEN_GROUP"
    assert code(client.post("/api/admin/conditions", headers=admin,
                            json={"condition_code": "x", "condition_name": "x", "category": "HEALTH", "allergen_group": "BEEF"})) == "ALLERGEN_GROUP"
    assert code(client.post("/api/admin/conditions", headers=admin,
                            json={"condition_code": "y", "condition_name": "y", "category": "SPECIAL_NEED",
                                  "vet_referral": True})) == "VET_REFERRAL_HEALTH_ONLY"
    assert client.post("/api/admin/conditions", headers=admin,
                       json={"condition_code": "Bad Code", "condition_name": "z", "category": "HEALTH"}).status_code == 422
    c = client.post("/api/admin/conditions", headers=admin, json={"condition_code": "low_fat_diet", "condition_name": "低脂飲食", "category": "DIET_LIMIT"}).json()
    assert client.post("/api/admin/conditions", headers=admin, json={"condition_code": "low_fat_diet_2", "condition_name": "低脂飲食", "category": "HEALTH"}).status_code == 409
    renamed = client.put(f"/api/admin/conditions/{c['condition_id']}", headers=admin,
                         json={"condition_code": "low_fat_diet", "condition_name": "低脂低熱量飲食", "category": "DIET_LIMIT"}).json()
    assert renamed["condition_name"] == "低脂低熱量飲食"
    assert client.delete(f"/api/admin/conditions/{c['condition_id']}", headers=admin).status_code == 204
    assert client.delete(f"/api/admin/conditions/{c['condition_id']}", headers=admin).status_code == 404

    usage = {x["condition_name"]: x for x in client.get("/api/admin/conditions", headers=admin).json()}
    assert usage["關節保健"]["product_count"] == 1 and usage["牛肉過敏"]["pet_count"] == 0
    # 仍被產品使用的分類不能刪除（ON DELETE RESTRICT）
    r = client.delete(f"/api/admin/conditions/{usage['關節保健']['condition_id']}", headers=admin)
    assert (r.status_code, code(r)) == (409, "REFERENCED")
    # 已被產品引用的分類不可改成過敏類別（trigger）
    r = client.put(f"/api/admin/conditions/{usage['關節保健']['condition_id']}", headers=admin,
                   json={"condition_code": "joint_support", "condition_name": "關節保健", "category": "ALLERGY", "allergen_group": "BEEF"})
    assert r.json()["error"]["message"] == "此狀況已被產品引用，不可改為過敏類別或轉介獸醫"


def test_ingredient_allergen_can_be_corrected(client, ctx):
    ing = one(client.db, "INSERT INTO ingredient (ingredient_name) VALUES ('水解動物蛋白') RETURNING ingredient_id")
    r = client.patch(f"/api/admin/ingredients/{ing}", headers=ctx["admin"], json={"allergen_group": "POULTRY"})
    assert r.json()["allergen_group"] == "POULTRY"
    assert client.patch(f"/api/admin/ingredients/{ing}", headers=ctx["admin"], json={"allergen_group": None}).json()["allergen_group"] is None
    assert client.patch(f"/api/admin/ingredients/{ing}", headers=ctx["admin"], json={"allergen_group": "PEANUT"}).status_code == 422
    assert client.patch("/api/admin/ingredients/999999", headers=ctx["admin"], json={"allergen_group": None}).status_code == 404


# ---------------------------------------------------------------- 政府資料同步

def raw(animal_id, **over):
    row = {"animal_id": animal_id, "animal_subid": f"S{animal_id}", "animal_area_pkid": 2,
           "animal_shelter_pkid": 49, "animal_place": "", "animal_kind": "狗", "animal_Variety": "混種犬",
           "animal_sex": "M", "animal_bodytype": "MEDIUM", "animal_colour": "黑色", "animal_age": "ADULT",
           "animal_sterilization": "T", "animal_bacterin": "F", "animal_foundplace": "", "animal_title": "",
           "animal_status": "OPEN", "animal_remark": "", "animal_opendate": "2026-10-28",
           "animal_closeddate": "2999-12-31", "animal_update": "2026/11/16", "animal_createtime": "2026/10/28",
           "shelter_name": "臺北市動物之家", "album_file": "", "cDate": "2026/11/16",
           "shelter_address": "臺北市內湖區", "shelter_tel": "02-87913254"}
    row.update(over)
    return row


def wait_for_sync(db, sync_id):
    for _ in range(100):
        status = one(db, "SELECT status FROM sync_log WHERE sync_id = %s", (sync_id,))
        if status != "RUNNING":
            return status
        time.sleep(0.1)
    raise AssertionError("同步沒有在時間內結束")


def test_manual_sync_runs_in_background_and_is_logged(client, ctx, monkeypatch):
    from app.services import sync
    monkeypatch.setattr(sync.gov_sync, "fetch_all", lambda: [raw(1), raw(2, animal_kind="貓", animal_Variety=""), raw(3, animal_sex="X")])
    r = client.post("/api/admin/sync/run", headers=ctx["admin"])
    assert r.status_code == 202, r.text
    sync_id = r.json()["sync_id"]
    assert wait_for_sync(client.db, sync_id) == "PARTIAL"

    log = client.get("/api/admin/sync-logs", headers=ctx["admin"]).json()["items"][0]
    assert (log["sync_id"], log["rows_fetched"], log["rows_upserted"], log["error_count"], log["triggered_by_name"]) == (
        sync_id, 3, 2, 1, "root")
    assert "animal_id=3" in log["error_message"]
    assert client.get("/api/animals").json()["total"] == 2                 # 公開目錄立即看得到

    q = client.get("/api/admin/animals/quality", headers=ctx["admin"]).json()
    assert (q["summary"]["open_animals"], q["summary"]["missing_variety"], q["summary"]["missing_photo"]) == (2, 1, 2)
    assert q["shelters"][0]["shelter_name"] == "臺北市動物之家" and q["shelters"][0]["open_animals"] == 2


def test_second_sync_rejected_while_one_is_running(client, ctx, monkeypatch):
    """C6：同步進行中再按一次手動同步。"""
    import threading

    from app.services import sync
    release = threading.Event()

    def slow_fetch():
        release.wait(10)
        return [raw(1)]
    monkeypatch.setattr(sync.gov_sync, "fetch_all", slow_fetch)
    first = client.post("/api/admin/sync/run", headers=ctx["admin"])
    assert first.status_code == 202
    try:
        second = client.post("/api/admin/sync/run", headers=ctx["admin"])
        assert (second.status_code, code(second)) == (409, "SYNC_IN_PROGRESS")
    finally:
        release.set()
    assert wait_for_sync(client.db, first.json()["sync_id"]) == "SUCCESS"
    # 結束後可以再次執行
    monkeypatch.setattr(sync.gov_sync, "fetch_all", lambda: [raw(1)])
    again = client.post("/api/admin/sync/run", headers=ctx["admin"])
    assert again.status_code == 202 and wait_for_sync(client.db, again.json()["sync_id"]) == "SUCCESS"


def test_failed_sync_is_recorded(client, ctx, monkeypatch):
    from app.services import sync

    def boom():
        raise RuntimeError("政府 API 無回應")
    monkeypatch.setattr(sync.gov_sync, "fetch_all", boom)
    sync_id = client.post("/api/admin/sync/run", headers=ctx["admin"]).json()["sync_id"]
    assert wait_for_sync(client.db, sync_id) == "FAILED"
    log = client.get("/api/admin/sync-logs", headers=ctx["admin"]).json()["items"][0]
    assert log["error_message"] == "RuntimeError: 政府 API 無回應" and log["finished_at"]
