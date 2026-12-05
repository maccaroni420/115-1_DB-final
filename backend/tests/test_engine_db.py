"""WP3：推薦引擎 v4 經過資料庫的部分（CANDIDATES SQL、寫入、轉介獸醫）與真實資料煙霧測試。"""
import sys
from pathlib import Path

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "etl"))

import load_clean  # noqa: E402
from common import CLEAN_DIR  # noqa: E402
from conftest import TEST_DATABASE_URL, one, truncate_all  # noqa: E402

from app.repositories import recommendations as repo  # noqa: E402
from app.services import recommendation as engine  # noqa: E402
from app.services import rules  # noqa: E402

HAS_PACK = (CLEAN_DIR / "product.csv").exists()


@pytest.fixture(scope="module")
def world(client):
    """小型目錄：一般成犬乾糧（有餵食表）、含家禽的乾糧、室內專用乾糧、沒有餵食表的濕糧。"""
    db = client.db
    q = lambda sql, *a: one(db, sql, a)
    db.execute("INSERT INTO area VALUES (2, '臺北市')")
    db.execute("INSERT INTO shelter (shelter_id, shelter_name, area_id) VALUES (49, '臺北市動物之家', 2)")
    w = {"user": q("INSERT INTO account (name, email, password_hash, role, status) VALUES"
                   " ('飼主', 'owner@example.com', 'x', 'USER', 'ACTIVE') RETURNING account_id")}
    w["breed"] = q("INSERT INTO breed (breed_code, species, breed_name) VALUES ('mixed_dog', 'DOG', '米克斯犬')"
                   " RETURNING breed_id")
    w["poultry"] = q("INSERT INTO condition (condition_code, condition_name, category, allergen_group) VALUES"
                     " ('allergy_poultry', '家禽過敏', 'ALLERGY', 'POULTRY') RETURNING condition_id")
    w["kidney"] = q("INSERT INTO condition (condition_code, condition_name, category, vet_referral) VALUES"
                    " ('kidney_disease', '腎臟疾病', 'HEALTH', true) RETURNING condition_id")
    chicken = q("INSERT INTO ingredient (ingredient_name) VALUES ('雞肉') RETURNING ingredient_id")
    rice = q("INSERT INTO ingredient (ingredient_name) VALUES ('米') RETURNING ingredient_id")
    fat = q("INSERT INTO ingredient (ingredient_name, origin_unspecified) VALUES ('動物脂肪', true)"
            " RETURNING ingredient_id")
    db.execute("INSERT INTO ingredient_allergen VALUES (%s, 'POULTRY')", (chicken,))

    def product(code, name, category="DRY", environment="ANY", kcal=3800, ingredients=()):
        pid = q("INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, environment,"
                " kcal_per_kg, source_url) VALUES (%s, %s, 'DOG', %s, 12, %s, %s, 'https://example.com/p')"
                " RETURNING product_id", code, name, category, environment, kcal)
        for seq, ing in enumerate(ingredients, start=1):
            db.execute("INSERT INTO product_ingredient VALUES (%s, %s, %s)", (pid, ing, seq))
        return pid

    w["plain"] = product("A1", "一般成犬乾糧", ingredients=(rice, fat))
    w["chicken"] = product("A2", "雞肉成犬乾糧", ingredients=(chicken, rice))
    w["indoor"] = product("A3", "室內成犬乾糧", environment="INDOOR", ingredients=(rice,))
    w["wet"] = product("A4", "成犬濕糧", category="WET", kcal=1000, ingredients=(rice,))
    for pid in (w["plain"], w["chicken"], w["indoor"]):
        db.execute("INSERT INTO feeding_guide (product_id, guide_no, feed_mode, activity_level, body_weight_kg_min,"
                   " dry_g_min) VALUES (%s, 1, 'DRY_ONLY', 'MEDIUM', 5, 100), (%s, 2, 'DRY_ONLY', 'MEDIUM', 15, 200)",
                   (pid, pid))
    db.execute("INSERT INTO product_package (product_id, sku, unit_weight_g, unit_count) VALUES (%s, 'W1', 85, 12)",
               (w["wet"],))
    db.execute("INSERT INTO product_package (product_id, sku, unit_weight_g, list_price, price_basis, price_source,"
               " price_observed_at) VALUES (%s, 'D1', 2000, 600, 'PACKAGE', 'PChome 24h', '2026-12-03')",
               (w["plain"],))

    def pet(name, conditions=(), environment=None):
        pid = q("INSERT INTO pet (breed_id, owner_id, pet_name, sex, birth_date, neutered, activity_level,"
                " adult_size, environment) VALUES (%s, %s, %s, 'M', current_date - interval '5 years', 'T',"
                " 'MEDIUM', 'MEDIUM', %s) RETURNING pet_id", w["breed"], w["user"], name, environment)
        db.execute("INSERT INTO pet_record (pet_id, recorded_by, weight_kg, bcs) VALUES (%s, %s, 10, 'IDEAL')",
                   (pid, w["user"]))
        for cid in conditions:
            db.execute("INSERT INTO pet_condition (pet_id, condition_id, since_date) VALUES (%s, %s, current_date)",
                       (pid, cid))
        return pid

    w["dog"] = pet("小黑")
    w["allergic"] = pet("皮皮", [w["poultry"]])
    w["indoor_dog"] = pet("室內犬", environment="INDOOR")
    w["kidney_dog"] = pet("橘子", [w["kidney"]])
    w["account"] = {"account_id": w["user"], "role": "USER"}
    return w


def test_recommendation_is_stored_with_portion_basis(world):
    rec = engine.recommend(world["account"], world["dog"])
    items = {i["product_id"]: i for i in rec["items"]}
    # 環境未知 → 室內專用不推薦；乾糧依餵食表（10 kg 介於 5 → 100、15 → 200 = 150 g），濕糧沒有表 → 公式
    assert set(items) == {world["plain"], world["chicken"], world["wet"]}
    assert (items[world["plain"]]["daily_grams"], items[world["plain"]]["portion_basis"]) == (150, "GUIDE")
    assert items[world["wet"]]["portion_basis"] == "FORMULA"
    assert items[world["plain"]]["monthly_cost"] == round(150 * 30 * 600 / 2000)   # 1350
    assert rec["excluded"]["environment"] == 1
    assert rec["outcome"] == "OK" and rec["model_version"] == "rules-v3"
    assert rec["disclaimer"] == engine.DISCLAIMER
    assert any("熱量公式" in w for w in rec["warnings"])
    stored = dict(client_rows(world, rec["rec_id"]))
    assert stored[world["wet"]] == "FORMULA"


def client_rows(world, rec_id):
    with psycopg.connect(TEST_DATABASE_URL) as c:
        return c.execute("SELECT product_id, portion_basis FROM recommendation_item WHERE rec_id = %s",
                         (rec_id,)).fetchall()


def test_allergic_pet_excludes_poultry_and_warns_on_unspecified_origin(world):
    rec = engine.recommend(world["account"], world["allergic"])
    ids = [i["product_id"] for i in rec["items"]]
    assert world["chicken"] not in ids and world["plain"] in ids
    assert rec["excluded"]["allergy"] == 1
    plain = next(i for i in rec["items"] if i["product_id"] == world["plain"])
    assert "來源未標示" in plain["reason"]
    assert any("來源未標示" in w for w in rec["warnings"])


def test_indoor_pet_gets_indoor_product(world):
    rec = engine.recommend(world["account"], world["indoor_dog"])
    assert world["indoor"] in [i["product_id"] for i in rec["items"]]


def test_i_vet_referral_gives_no_products(world):
    rec = engine.recommend(world["account"], world["kidney_dog"])
    assert rec["outcome"] == "VET_REFERRAL" and rec["items"] == []
    assert any("獸醫" in w for w in rec["warnings"]) and rec["disclaimer"] == engine.DISCLAIMER


# ---------------------------------------------------------------- 真實資料（沒有資料包時略過）

NO_PRODUCT_OK = {
    # 官網沒有標示這些需求的犬產品；觸發時寵物仍會拿到通用產品（DOG_GENERAL）
    "DOG_ORAL_01": "官網沒有口腔保健的犬產品",
    "DOG_APPETITE_01": "官網沒有刺激食慾的犬產品",
    "DOG_BEG_01": "官網沒有乞食傾向的犬產品",
}


@pytest.fixture(scope="module")
def real(client):
    if not HAS_PACK:
        pytest.skip("本機沒有資料包（pipeline/data/clean）")
    truncate_all(client.db)
    with psycopg.connect(TEST_DATABASE_URL) as conn:
        load_clean.load(conn, CLEAN_DIR)
    yield
    truncate_all(client.db)


def test_real_rules_reference_existing_codes_and_select_products(real):
    with psycopg.connect(TEST_DATABASE_URL) as c:
        codes = {r[0] for r in c.execute("SELECT condition_code FROM condition")}
        for r in rules.load()["rules"]:
            used = set(r["when"].get("has_condition", [])) | set(r["select"].get("product_condition", []))
            assert used <= codes, r["rule_code"]
            if r["select"].get("generic"):
                continue
            n = one(c, """SELECT count(*) FROM product p WHERE p.species = %s AND p.status = 'ON_SALE'
                            AND (SELECT count(*) FROM product_condition pc JOIN condition k USING (condition_id)
                                  WHERE pc.product_id = p.product_id AND k.condition_code = ANY(%s)) = %s""",
                    (r["when"]["species"], r["select"]["product_condition"], len(r["select"]["product_condition"])))
            assert n > 0 or r["rule_code"] in NO_PRODUCT_OK, r["rule_code"]


SMOKE = [
    # (說明, 物種, 品種代碼, 月齡, 體重, 體態, 活動量, 成年後體型, 預期成年體重, 環境)
    ("成犬", "DOG", "mixed_dog", 48, 12.0, "IDEAL", "MEDIUM", "MEDIUM", None, "OUTDOOR"),
    ("幼犬", "DOG", "mixed_dog", 4, 6.0, "IDEAL", "HIGH", "MEDIUM", None, None),
    ("過重小型犬", "DOG", "mixed_dog", 96, 8.5, "OVER", "LOW", "SMALL", None, "INDOOR"),
    ("成貓", "CAT", "mixed_cat", 36, 4.2, "IDEAL", "MEDIUM", None, None, "INDOOR"),
    ("過重成貓", "CAT", "mixed_cat", 60, 6.5, "OVER", "LOW", None, None, "INDOOR"),
    ("幼貓", "CAT", "mixed_cat", 5, 2.4, "IDEAL", "HIGH", None, 4.0, "INDOOR"),   # 3 月齡只有離乳／母貓配方（pregnant）
    ("老貓", "CAT", "mixed_cat", 160, 3.8, "IDEAL", "LOW", None, None, None),
]


@pytest.mark.parametrize("case", SMOKE, ids=[c[0] for c in SMOKE])
def test_real_data_smoke(real, case):
    _, species, breed, age, kg, bcs, activity, size, expected, env = case
    with psycopg.connect(TEST_DATABASE_URL, row_factory=psycopg.rows.dict_row) as c:
        breed_id = c.execute("SELECT breed_id FROM breed WHERE breed_code = %s", (breed,)).fetchone()["breed_id"]
        s = {"pet_id": 0, "species": species, "breed_name": breed, "age_months": age, "weight_kg": kg, "bcs": bcs,
             "activity_level": activity, "neutered": "T", "adult_size": size, "expected_adult_weight_kg": expected,
             "environment": env}
        young = engine._life_stage(species, age) == "young"
        s["size_used"] = (size if young else rules.size_of_weight(kg)) if species == "DOG" else None
        cands = repo.candidates(c, {"pet_id": 0, "species": species, "breed_id": breed_id, "age_months": age,
                                    "neutered": "T"})
        ids = [p["product_id"] for p in cands]
        top, _ = engine._evaluate(s, [], cands, repo.feeding_guides(c, ids), repo.cheapest_price_per_gram(c, ids),
                                  None, None)
    assert top, "應有至少一項推薦（SPEC §11：outcome OK）"
    for item in top:
        assert 5 <= item["daily_grams"] <= 2000, item
