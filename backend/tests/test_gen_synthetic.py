"""WP5：合成資料產生器（etl/gen_synthetic.py，small profile）。

用一個固定的小型目錄（不需要資料包）跑產生器，檢查：業務規則、推薦確實由引擎產生、
飲食／回饋的合理性，以及同樣的種子與基準日產生同樣的內容。
"""
import datetime as dt
import sys
from pathlib import Path

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "etl"))

import gen_synthetic as gen  # noqa: E402
from conftest import TEST_DATABASE_URL, one, truncate_all  # noqa: E402

PROFILE = gen.PROFILES["small"]


def build_world(db):
    """起點資料庫：4 間收容所與政府資料動物、品種、需求、小型犬貓目錄、一位管理者。"""
    q = lambda sql, *a: one(db, sql, a)
    db.execute("INSERT INTO area VALUES (2, '臺北市'), (3, '新北市')")
    sync = q("INSERT INTO sync_log (status, finished_at) VALUES ('SUCCESS', now()) RETURNING sync_id")
    for sid, area in ((49, 2), (50, 2), (51, 3), (52, 3)):
        db.execute("INSERT INTO shelter (shelter_id, shelter_name, area_id) VALUES (%s, %s, %s)",
                   (sid, f"收容所{sid}", area))
        for k in range(12 - (sid - 49) * 2):   # 動物數不同，產生器依動物數挑合作收容所
            aid = sid * 1000 + k
            db.execute(
                "INSERT INTO shelter_animal (animal_id, animal_subid, shelter_id, kind, sex, bodytype, age,"
                " sterilization, bacterin, status, source_updated_at, last_sync_id) VALUES"
                " (%s, %s, %s, %s, %s, 'MEDIUM', %s, %s, 'T', 'OPEN', now(), %s)",
                (aid, f"A{aid}", sid, "狗" if k % 2 else "貓", "MF"[k % 2], ("CHILD", "ADULT")[k % 3 > 0],
                 "TFN"[k % 3], sync))
    for code, species, name in (("mixed_dog", "DOG", "米克斯犬"), ("poodle", "DOG", "貴賓犬"),
                                ("golden_retriever", "DOG", "黃金獵犬"), ("mixed_cat", "CAT", "米克斯貓"),
                                ("british_shorthair", "CAT", "英國短毛貓")):
        db.execute("INSERT INTO breed (breed_code, species, breed_name) VALUES (%s, %s, %s)", (code, species, name))
    cond = {}
    for code, name, category, allergen, vet in (
            ("weight_management", "體重管理", "SPECIAL_NEED", None, False),
            ("digestive_support", "消化系統敏感", "SPECIAL_NEED", None, False),
            ("skin_and_coat_support", "皮膚毛髮", "SPECIAL_NEED", None, False),
            ("urinary_support", "泌尿道保健", "SPECIAL_NEED", None, False),
            ("hairballs", "毛球", "SPECIAL_NEED", None, False),
            ("pregnant", "懷孕或哺乳", "SPECIAL_NEED", None, False),
            ("allergy_poultry", "禽肉過敏", "ALLERGY", "POULTRY", False),
            ("kidney_disease", "腎臟疾病", "HEALTH", None, True)):
        cond[code] = q("INSERT INTO condition (condition_code, condition_name, category, allergen_group, vet_referral)"
                       " VALUES (%s, %s, %s, %s, %s) RETURNING condition_id", code, name, category, allergen, vet)
    chicken = q("INSERT INTO ingredient (ingredient_name) VALUES ('雞肉') RETURNING ingredient_id")
    db.execute("INSERT INTO ingredient_allergen VALUES (%s, 'POULTRY')", (chicken,))
    rice = q("INSERT INTO ingredient (ingredient_name) VALUES ('米') RETURNING ingredient_id")

    def product(code, name, species, age=(12, None), kcal=3800, needs=(), sizes=(), env="ANY", ing=(rice,),
                guide=True):
        pid = q("INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, age_max_month,"
                " environment, kcal_per_kg) VALUES (%s, %s, %s, 'DRY', %s, %s, %s, %s) RETURNING product_id",
                code, name, species, age[0], age[1], env, kcal)
        for seq, i in enumerate(ing, 1):
            db.execute("INSERT INTO product_ingredient VALUES (%s, %s, %s)", (pid, i, seq))
        for n in needs:
            db.execute("INSERT INTO product_condition VALUES (%s, %s, '官網產品頁標示')", (pid, cond[n]))
        for s in sizes:
            db.execute("INSERT INTO product_size VALUES (%s, %s)", (pid, s))
        if guide and age[0] >= 12:
            db.execute("INSERT INTO feeding_guide (product_id, guide_no, feed_mode, activity_level, body_weight_kg_min,"
                       " dry_g_min) VALUES (%s, 1, 'DRY_ONLY', 'NA', 3, 60), (%s, 2, 'DRY_ONLY', 'NA', 30, 380)",
                       (pid, pid))
        db.execute("INSERT INTO product_package (product_id, sku, unit_weight_g, list_price, price_basis, price_source,"
                   " price_observed_at) VALUES (%s, %s, 2000, %s, 'PACKAGE', 'PChome 24h', '2026-12-01')",
                   (pid, f"9{pid:07d}", 600 + 37 * pid))

    product("D1", "成犬通用", "DOG", ing=(chicken, rice))
    product("D2", "成犬米配方", "DOG")
    product("D3", "幼犬", "DOG", age=(2, 12), sizes=())
    product("D4", "小型成犬", "DOG", sizes=("XSMALL", "SMALL"))
    product("D5", "腸胃保健犬", "DOG", needs=("digestive_support",))
    product("D6", "體重管理犬", "DOG", needs=("weight_management",))
    product("D7", "皮膚保健犬", "DOG", needs=("skin_and_coat_support",))
    product("C1", "成貓通用", "CAT", kcal=4000)
    product("C2", "幼貓", "CAT", age=(2, 12), kcal=4100)
    product("C3", "室內成貓", "CAT", env="INDOOR")
    product("C4", "化毛成貓", "CAT", needs=("hairballs",))
    product("C5", "泌尿道成貓", "CAT", needs=("urinary_support",))
    product("C6", "體重管理貓", "CAT", needs=("weight_management",))
    db.execute("INSERT INTO account (name, email, password_hash, role, status) VALUES"
               " ('管理者', 'admin@petfeed.test', 'x', 'ADMIN', 'ACTIVE')")


ANCHOR = dt.datetime.combine(dt.date.today(), dt.time(0, 0), tzinfo=gen.TZ)


def run(db, seed=7):
    truncate_all(db)
    build_world(db)
    with psycopg.connect(TEST_DATABASE_URL) as conn:
        g = gen.generate(conn, "small", seed, ANCHOR)
    return g


@pytest.fixture(scope="module")
def generated(client):
    return run(client.db)


def rows(db, sql, *args):
    return db.execute(sql, args or None).fetchall()


def test_accounts_and_partner_shelters(client, generated):
    db = client.db
    n_user, n_staff = rows(db, f"""SELECT count(*) FILTER (WHERE role = 'USER'), count(*) FILTER (WHERE role = 'STAFF')
                                    FROM account WHERE email LIKE '%@{gen.EMAIL_DOMAIN}'""")[0]
    assert (n_user, n_staff) == (PROFILE["users"], PROFILE["staff"] + PROFILE["pending_staff"])
    # 合作收容所：動物最多的 3 間；每間都有一筆已核准的申請，員工都屬於合作收容所
    partners = [r[0] for r in rows(db, "SELECT shelter_id FROM shelter WHERE partner_status = 'APPROVED' ORDER BY 1")]
    assert partners == [49, 50, 51]
    assert rows(db, "SELECT count(DISTINCT shelter_id) FROM shelter_application WHERE result = 'APPROVED'")[0][0] == 3
    assert rows(db, """SELECT count(*) FROM account a JOIN shelter s USING (shelter_id)
                        WHERE a.role = 'STAFF' AND a.status = 'ACTIVE' AND s.partner_status <> 'APPROVED'""")[0][0] == 0
    assert rows(db, "SELECT partner_status FROM shelter WHERE shelter_id = 52")[0][0] == "PENDING"


def test_pets_and_adoptions_follow_business_rules(client, generated):
    db = client.db
    assert rows(db, "SELECT count(*) FROM pet")[0][0] == PROFILE["shelter_pets"] + PROFILE["user_pets"]
    # 每隻被接受移轉的寵物，現在的飼主就是領養人；收容所寵物不會同時有兩筆待確認移轉（部分唯一索引）
    bad = rows(db, """SELECT count(*) FROM adoption_transfer t JOIN pet p USING (pet_id)
                       WHERE t.status = 'ACCEPTED' AND (p.owner_id IS DISTINCT FROM t.adopter_id OR p.shelter_id IS NOT NULL)""")
    assert bad[0][0] == 0
    statuses = {r[0] for r in rows(db, "SELECT DISTINCT status FROM adoption_transfer")}
    assert {"ACCEPTED", "PENDING"} <= statuses and statuses & {"REJECTED", "CANCELLED"}
    # 連到政府資料動物的寵物：物種與動物類型一致（trigger 也會擋）、仍在該收容所
    assert rows(db, """SELECT count(*) FROM pet p JOIN breed b USING (breed_id) JOIN shelter_animal a
                         ON a.animal_id = p.source_animal_id
                       WHERE (a.kind = '狗') <> (b.species = 'DOG') OR p.shelter_id IS DISTINCT FROM a.shelter_id""")[0][0] == 0
    # 犬才有體型；未滿一歲的犬都有體型
    assert rows(db, """SELECT count(*) FROM pet p JOIN breed b USING (breed_id)
                        WHERE (b.species = 'CAT' AND p.adult_size IS NOT NULL)
                           OR (b.species = 'DOG' AND p.birth_date > p.created_at::date - 365 AND p.adult_size IS NULL)""")[0][0] == 0


def test_records_are_plausible_time_series(client, generated):
    db = client.db
    # 每隻寵物至少 4 筆，第一筆在建檔當下且有體重；全部在基準日之前
    stats = rows(db, """SELECT p.pet_id, count(r.*), min(r.recorded_at) = date_trunc('second', p.created_at),
                               max(r.recorded_at) < %s
                          FROM pet p JOIN pet_record r USING (pet_id) GROUP BY p.pet_id, p.created_at""", ANCHOR)
    assert len(stats) == PROFILE["shelter_pets"] + PROFILE["user_pets"]
    assert all(n >= 4 and first and before for _, n, first, before in stats)
    # 幼年寵物在成長：建檔時未滿 6 個月者，最後一筆體重大於第一筆
    growth = rows(db, """SELECT (array_agg(weight_kg ORDER BY recorded_at DESC))[1] > (array_agg(weight_kg ORDER BY recorded_at))[1]
                           FROM pet p JOIN pet_record r USING (pet_id)
                          WHERE r.weight_kg IS NOT NULL AND p.birth_date > p.created_at::date - 180
                          GROUP BY p.pet_id HAVING max(r.recorded_at) - min(r.recorded_at) > interval '60 days'""")
    assert growth and sum(g[0] for g in growth) / len(growth) > 0.9
    # 記錄者：寵物在收容所時是該所員工，之後是飼主
    assert rows(db, """SELECT count(*) FROM pet_record r JOIN account a ON a.account_id = r.recorded_by
                        WHERE a.role NOT IN ('USER', 'STAFF')""")[0][0] == 0


def test_recommendations_come_from_the_engine(client, generated):
    db = client.db
    history = rows(db, "SELECT count(*), count(DISTINCT model_version), min(model_version) FROM recommendation"
                       " WHERE rec_time < %s", ANCHOR)[0]
    assert history[0] >= PROFILE["recs"] * 0.5 and history[1:] == (1, "rules-v3")
    # 每項推薦都附份量依據與規則代碼（引擎產生的欄位），推薦產品的物種與寵物相同（trigger）
    assert rows(db, "SELECT count(*) FROM recommendation_item WHERE portion_basis NOT IN ('GUIDE', 'FORMULA')"
                    " OR rule_code NOT LIKE '%\\_%'")[0][0] == 0
    # 收容期間的推薦由該所員工發起，領養後由飼主發起
    roles = {r[0] for r in rows(db, """SELECT a.role FROM recommendation r JOIN account a ON a.account_id = r.requested_by""")}
    assert roles == {"USER", "STAFF"}
    # 有需轉介獸醫狀況（腎臟疾病）的推薦一律 VET_REFERRAL、沒有產品
    assert rows(db, """SELECT count(*) FROM recommendation r JOIN recommendation_condition rc USING (rec_id)
                         JOIN condition c USING (condition_id)
                        WHERE c.vet_referral AND r.outcome <> 'VET_REFERRAL'""")[0][0] == 0
    # 有禽肉過敏的推薦不含雞肉產品（D1）
    assert rows(db, """SELECT count(*) FROM recommendation_item i JOIN product p USING (product_id)
                         JOIN recommendation_condition rc USING (rec_id) JOIN condition c USING (condition_id)
                        WHERE c.allergen_group = 'POULTRY' AND p.rc_item_code = 'D1'""")[0][0] == 0
    assert rows(db, "SELECT count(*) FROM group_summary")[0][0] == \
        PROFILE["household_summaries"] + PROFILE["shelter_summaries"]


def test_diets_and_feedback_are_consistent(client, generated):
    db = client.db
    # 飲食產品與寵物同物種；同一隻寵物的飲食區間不重疊；回饋只給吃過的產品、在那段期間內
    assert rows(db, """SELECT count(*) FROM diet_record d JOIN pet p USING (pet_id) JOIN breed b USING (breed_id)
                         JOIN product pr ON pr.product_id = d.product_id WHERE pr.species <> b.species""")[0][0] == 0
    assert rows(db, """SELECT count(*) FROM diet_record a JOIN diet_record b
                         ON a.pet_id = b.pet_id AND a.diet_id < b.diet_id
                        WHERE daterange(a.start_date, a.end_date) && daterange(b.start_date, b.end_date)""")[0][0] == 0
    assert rows(db, """SELECT count(*) FROM feedback f
                        WHERE NOT EXISTS (SELECT 1 FROM diet_record d WHERE d.pet_id = f.pet_id
                                            AND d.product_id = f.product_id AND f.feedback_date >= d.start_date
                                            AND (d.end_date IS NULL OR f.feedback_date <= d.end_date))""")[0][0] == 0
    # 有些換糧採用了推薦（之後的分析要用）：推薦後 30 天內開始吃推薦的產品
    adopted = rows(db, """SELECT count(*) FROM recommendation r JOIN recommendation_item i USING (rec_id)
                           JOIN diet_record d ON d.pet_id = r.pet_id AND d.product_id = i.product_id
                          WHERE d.start_date > r.rec_time::date AND d.start_date <= r.rec_time::date + 30""")[0][0]
    assert adopted > 0


def fingerprint(db):
    """不含流水號的內容摘要：寵物、紀錄、推薦（以自然鍵與時間表示）。"""
    pets = rows(db, """SELECT p.pet_name, p.birth_date, p.sex, b.breed_code, p.created_at, count(r.*),
                              round(sum(r.weight_kg), 2)
                         FROM pet p JOIN breed b USING (breed_id) LEFT JOIN pet_record r USING (pet_id)
                        GROUP BY p.pet_id, b.breed_code ORDER BY p.created_at, p.pet_name""")
    recs = rows(db, """SELECT p.created_at, r.rec_time, r.outcome, i.rank_no, pr.rc_item_code, i.daily_grams
                         FROM recommendation r JOIN pet p USING (pet_id)
                         LEFT JOIN recommendation_item i USING (rec_id) LEFT JOIN product pr USING (product_id)
                        WHERE r.rec_time < %s ORDER BY 1, 2, 4""", ANCHOR)
    diets = rows(db, "SELECT count(*), sum(daily_grams), count(end_date) FROM diet_record")
    feedback = rows(db, "SELECT count(*), sum(acceptance) FROM feedback")
    return pets, recs, diets, feedback


def test_same_seed_same_content_and_refuses_second_run(client, generated):
    db = client.db
    first = fingerprint(db)
    with psycopg.connect(TEST_DATABASE_URL) as conn, pytest.raises(SystemExit, match="已經有合成資料"):
        gen.generate(conn, "small", 7, ANCHOR)
    run(db, seed=7)
    assert fingerprint(db) == first
    run(db, seed=8)
    assert fingerprint(db)[0] != first[0]


def test_engine_as_of_uses_records_up_to_that_time(client):
    """引擎的 as_of（產生器用）：體重、月齡取當時的值，rec_time 記為該時間點。"""
    from app.services import recommendation as engine
    db = client.db
    truncate_all(db)
    build_world(db)
    breed = one(db, "SELECT breed_id FROM breed WHERE breed_code = 'mixed_dog'")
    owner = one(db, "INSERT INTO account (name, email, password_hash, role, status) VALUES"
                    " ('飼主', 'o@example.com', 'x', 'USER', 'ACTIVE') RETURNING account_id")
    pet = one(db, "INSERT INTO pet (breed_id, owner_id, pet_name, sex, birth_date, neutered, activity_level)"
                  " VALUES (%s, %s, '小黑', 'M', current_date - 1000, 'T', 'MEDIUM') RETURNING pet_id", (breed, owner))
    db.execute("INSERT INTO pet_record (pet_id, recorded_at, recorded_by, weight_kg) VALUES"
               " (%s, now() - interval '200 days', %s, 8), (%s, now() - interval '10 days', %s, 12)",
               (pet, owner, pet, owner))
    as_of = dt.datetime.now(gen.TZ) - dt.timedelta(days=100)
    rec_id, _ = engine.create({"account_id": owner, "role": "USER"}, pet, use_llm=False, as_of=as_of)
    rec = db.execute("SELECT weight_kg_used::float, age_month_used, rec_time FROM recommendation WHERE rec_id = %s",
                     (rec_id,)).fetchone()
    assert rec[0] == 8 and rec[1] in (29, 30)      # 900 天大 ≈ 29 個月；體重取 100 天前已有的 8 kg
    assert abs((rec[2] - as_of).total_seconds()) < 1
    truncate_all(db)
