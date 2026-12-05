"""WP1：schema 的約束、trigger 與參考完整性動作測試。

每條規則至少一個反例；正例由 conftest.seed 涵蓋（seed 能成功即代表合法資料可寫入）。
"""
import psycopg
import pytest
from psycopg import errors

from conftest import one


def violates(conn, exc, constraint, sql, params=None):
    """在 savepoint 中執行 sql，斷言拋出指定錯誤與約束名稱，並保留外層交易。"""
    with pytest.raises(exc) as info:
        with conn.transaction():
            conn.execute(sql, params)
    assert info.value.diag.constraint_name == constraint


# ---------------------------------------------------------------- 基本結構

def test_has_30_tables(conn):
    n = one(
        conn,
        "SELECT count(*) FROM information_schema.tables"
        " WHERE table_schema = 'public' AND table_type = 'BASE TABLE'",
    )
    assert n == 30


def test_seed_is_valid(seed):
    assert seed["shelter_pet"] and seed["owned_pet"]


def test_every_fk_updates_cascade(conn):
    bad = conn.execute(
        "SELECT conname FROM pg_constraint WHERE contype = 'f' AND confupdtype <> 'c'"
    ).fetchall()
    assert bad == []


# ---------------------------------------------------------------- 單列 CHECK / UNIQUE

CHECK_CASES = [
    # (約束名稱, 會違反它的 SQL；{…} 由 seed 代入)
    ("ck_shelter_partner_status",
     "UPDATE shelter SET partner_status = 'MAYBE' WHERE shelter_id = 49"),
    ("ck_account_role", "UPDATE account SET role = 'ROOT' WHERE account_id = {user}"),
    ("ck_account_status", "UPDATE account SET status = 'GONE' WHERE account_id = {user}"),
    ("ck_account_staff_shelter",  # USER 不可有收容所
     "UPDATE account SET shelter_id = 49 WHERE account_id = {user}"),
    ("ck_account_staff_shelter",  # STAFF 必須有收容所
     "UPDATE account SET shelter_id = NULL WHERE account_id = {staff}"),
    ("ck_application_review_fields",  # PENDING 卻有審核人
     "INSERT INTO shelter_application (shelter_id, applicant_id, reviewer_id, reviewed_at)"
     " VALUES (50, {staff_other}, {admin}, now())"),
    ("ck_application_review_fields",  # 已核准卻沒有審核人
     "INSERT INTO shelter_application (shelter_id, applicant_id, result)"
     " VALUES (50, {staff_other}, 'APPROVED')"),
    ("ck_application_review_time",
     "INSERT INTO shelter_application (shelter_id, applicant_id, reviewer_id, reviewed_at, result)"
     " VALUES (50, {staff_other}, {admin}, now() - interval '1 day', 'APPROVED')"),
    ("ck_sync_status", "UPDATE sync_log SET status = 'DONE' WHERE sync_id = {sync}"),
    ("ck_sync_finished",
     "UPDATE sync_log SET finished_at = started_at - interval '1 second' WHERE sync_id = {sync}"),
    ("ck_sync_counts", "UPDATE sync_log SET error_count = -1 WHERE sync_id = {sync}"),
    ("ck_animal_sex", "UPDATE shelter_animal SET sex = 'X' WHERE animal_id = 1001"),
    ("ck_animal_bodytype", "UPDATE shelter_animal SET bodytype = 'HUGE' WHERE animal_id = 1001"),
    ("ck_animal_age", "UPDATE shelter_animal SET age = 'OLD' WHERE animal_id = 1001"),
    ("ck_animal_sterilization",
     "UPDATE shelter_animal SET sterilization = 'Y' WHERE animal_id = 1001"),
    ("ck_animal_bacterin", "UPDATE shelter_animal SET bacterin = 'Y' WHERE animal_id = 1001"),
    ("ck_animal_status", "UPDATE shelter_animal SET status = 'LOST' WHERE animal_id = 1001"),
    ("ck_breed_species", "INSERT INTO breed (breed_code, species, breed_name) VALUES ('pig', 'PIG', '迷你豬')"),
    ("ck_breed_code", "INSERT INTO breed (breed_code, species, breed_name) VALUES ('Shiba Inu', 'DOG', '柴犬')"),
    ("ck_condition_category",
     "INSERT INTO condition (condition_code, condition_name, category) VALUES ('x', 'x', 'OTHER')"),
    ("ck_condition_allergen_group",
     "INSERT INTO condition (condition_code, condition_name, category, allergen_group)"
     " VALUES ('x', 'x', 'ALLERGY', 'PEANUT')"),
    ("ck_condition_allergy_has_group",  # 過敏沒有過敏原
     "INSERT INTO condition (condition_code, condition_name, category) VALUES ('a', '牛肉過敏', 'ALLERGY')"),
    ("ck_condition_allergy_has_group",  # 非過敏卻有過敏原
     "INSERT INTO condition (condition_code, condition_name, category, allergen_group)"
     " VALUES ('b', '體重管理', 'HEALTH', 'BEEF')"),
    ("ck_condition_vet_referral",
     "INSERT INTO condition (condition_code, condition_name, category, vet_referral)"
     " VALUES ('c', '挑食', 'SPECIAL_NEED', true)"),
    ("ck_condition_code",
     "INSERT INTO condition (condition_code, condition_name, category) VALUES ('Bad Code', 'x', 'HEALTH')"),
    ("ck_sync_rows_balance", "UPDATE sync_log SET rows_fetched = 5, rows_upserted = 3 WHERE sync_id = {sync}"),
    ("ck_animal_kind", "UPDATE shelter_animal SET kind = '其他' WHERE animal_id = 1001"),
    ("ck_pet_adult_size", "UPDATE pet SET adult_size = 'HUGE' WHERE pet_id = {owned_pet}"),
    ("ck_record_bcs", "UPDATE pet_record SET bcs = 'FAT'"),
    ("ck_rec_outcome", "UPDATE recommendation SET outcome = 'MAYBE'"),
    ("ck_rec_bcs", "UPDATE recommendation SET bcs_used = 'FAT'"),
    ("ck_rec_adult_size", "UPDATE recommendation SET adult_size_used = 'HUGE'"),
    ("ck_rec_item_rule", "UPDATE recommendation_item SET rule_code = ''"),
    ("ck_package_price", "UPDATE product_package SET list_price = 0"),
    ("ck_summary_scope",
     "INSERT INTO group_summary (scope, shelter_id, requested_by, summary_text, model_version)"
     " VALUES ('CITY', 49, {staff}, 'x', 'v1')"),
    ("ck_summary_scope_target",  # 收容所總結卻填了飼主
     "INSERT INTO group_summary (scope, shelter_id, owner_id, requested_by, summary_text, model_version)"
     " VALUES ('SHELTER', 49, {user}, {staff}, 'x', 'v1')"),
    ("ck_summary_budget",
     "INSERT INTO group_summary (scope, owner_id, requested_by, budget, summary_text, model_version)"
     " VALUES ('HOUSEHOLD', {user}, {user}, 0, 'x', 'v1')"),
    ("ck_ingallergen_group",
     "INSERT INTO ingredient_allergen VALUES ({ingredient}, 'PEANUT')"),
    ("ck_product_species",
     "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
     " VALUES ('8888', '迷你豬飼料', 'PIG', 'DRY', 0, 3500)"),
    ("ck_product_environment", "UPDATE product SET environment = 'BARN' WHERE product_id = {product}"),
    ("ck_product_size_value", "UPDATE product_size SET adult_size = 'HUGE'"),
    ("ck_benefit_seq", "UPDATE product_benefit SET seq_no = 0"),
    ("ck_pair_kind", "UPDATE product_pair SET kind = 'ALTERNATIVE'"),
    ("ck_product_category", "UPDATE product SET category = 'RAW' WHERE product_id = {product}"),
    ("ck_product_age", "UPDATE product SET age_max_month = 6 WHERE product_id = {product}"),
    ("ck_product_neutered_target",
     "UPDATE product SET neutered_target = 'INTACT' WHERE product_id = {product}"),
    ("ck_product_nutrition", "UPDATE product SET protein_pct = 120 WHERE product_id = {product}"),
    ("ck_product_nutrition", "UPDATE product SET kcal_per_kg = 0 WHERE product_id = {product}"),
    ("ck_product_status", "UPDATE product SET status = 'DELETED' WHERE product_id = {product}"),
    ("ck_product_ingredient_seq",
     "UPDATE product_ingredient SET seq_no = 0 WHERE product_id = {product}"),
    ("ck_package_unit", "UPDATE product_package SET unit_weight_g = 0"),
    ("ck_package_unit", "UPDATE product_package SET unit_count = 0"),
    ("ck_package_price", "UPDATE product_package SET list_price = -1"),
    ("ck_package_basis", "UPDATE product_package SET price_basis = 'GUESS'"),
    ("ck_package_price_fields", "UPDATE product_package SET price_source = NULL"),
    ("ck_package_status", "UPDATE product_package SET status = 'GONE'"),
    ("ck_guide_no", "UPDATE feeding_guide SET guide_no = 0"),
    ("ck_guide_mode", "UPDATE feeding_guide SET feed_mode = 'RAW'"),
    ("ck_guide_body_cond", "UPDATE feeding_guide SET body_condition = 'THIN'"),
    ("ck_guide_activity", "UPDATE feeding_guide SET activity_level = 'MAX'"),
    ("ck_guide_ranges", "UPDATE feeding_guide SET body_weight_kg_min = 0"),
    ("ck_guide_ranges", "UPDATE feeding_guide SET body_weight_kg_max = 5"),          # 上限小於下限
    ("ck_guide_ranges", "UPDATE feeding_guide SET dry_g_max = 100"),                 # 上限小於下限
    ("ck_guide_ranges", "UPDATE feeding_guide SET age_month_max = 3"),               # 有上限沒下限
    ("ck_guide_mode_portion", "UPDATE feeding_guide SET dry_g_min = NULL, dry_g_max = NULL"),
    ("ck_guide_mode_portion", "UPDATE feeding_guide SET wet_pouch = 1"),             # DRY_ONLY 卻有濕糧
    ("ck_guide_has_dimension", "UPDATE feeding_guide SET body_weight_kg_min = NULL"),
    ("ck_pet_sex", "UPDATE pet SET sex = 'X' WHERE pet_id = {owned_pet}"),
    ("ck_pet_neutered", "UPDATE pet SET neutered = 'Y' WHERE pet_id = {owned_pet}"),
    ("ck_pet_activity", "UPDATE pet SET activity_level = 'NA' WHERE pet_id = {owned_pet}"),
    ("ck_pet_status", "UPDATE pet SET status = 'GONE' WHERE pet_id = {owned_pet}"),
    ("ck_pet_owner_xor_shelter",  # 兩者皆有
     "UPDATE pet SET shelter_id = 49 WHERE pet_id = {owned_pet}"),
    ("ck_pet_owner_xor_shelter",  # 兩者皆空
     "UPDATE pet SET owner_id = NULL WHERE pet_id = {owned_pet}"),
    ("ck_transfer_status",
     "INSERT INTO adoption_transfer (pet_id, shelter_id, staff_id, adopter_id, status)"
     " VALUES ({shelter_pet}, 49, {staff}, {user}, 'DONE')"),
    ("ck_transfer_responded",
     "INSERT INTO adoption_transfer (pet_id, shelter_id, staff_id, adopter_id, status, responded_at)"
     " VALUES ({shelter_pet}, 49, {staff}, {user}, 'REJECTED', now() - interval '1 day')"),
    ("ck_record_weight", "UPDATE pet_record SET weight_kg = 0"),
    ("ck_record_appetite", "UPDATE pet_record SET appetite = 6"),
    ("ck_record_stool", "UPDATE pet_record SET stool = 0"),
    ("ck_record_activity", "UPDATE pet_record SET activity = 'NA'"),
    ("ck_pet_condition_status", "UPDATE pet_condition SET status = 'CURED'"),
    ("ck_diet_food", "UPDATE diet_record SET product_id = NULL"),
    ("ck_diet_dates", "UPDATE diet_record SET end_date = '2025-12-31'"),
    ("ck_diet_grams", "UPDATE diet_record SET daily_grams = 0"),
    ("ck_rec_budget", "UPDATE recommendation SET budget = 0"),
    ("ck_rec_category", "UPDATE recommendation SET preferred_category = 'RAW'"),
    ("ck_rec_weight", "UPDATE recommendation SET weight_kg_used = 0"),
    ("ck_rec_age", "UPDATE recommendation SET age_month_used = -1"),
    ("ck_rec_activity", "UPDATE recommendation SET activity_level_used = 'NA'"),
    ("ck_rec_neutered", "UPDATE recommendation SET neutered_used = 'Y'"),
    ("ck_rec_item_rank", "UPDATE recommendation_item SET rank_no = 0"),
    ("ck_rec_item_grams", "UPDATE recommendation_item SET daily_grams = 0"),
    ("ck_feedback_acceptance", "UPDATE feedback SET acceptance = 6"),
]


@pytest.mark.parametrize("constraint,sql", CHECK_CASES, ids=[f"{i}-{c[0]}" for i, c in enumerate(CHECK_CASES)])
def test_check_constraints(conn, seed, constraint, sql):
    violates(conn, errors.CheckViolation, constraint, sql.format(**seed))


UNIQUE_CASES = [
    ("uq_area_name", "INSERT INTO area VALUES (99, '臺北市')"),
    ("uq_account_email",
     "INSERT INTO account (name, email, password_hash, role, status)"
     " VALUES ('dup', 'user1@example.com', 'x', 'USER', 'ACTIVE')"),
    ("uq_breed_species_name",
     "INSERT INTO breed (breed_code, species, breed_name) VALUES ('mixed_dog2', 'DOG', '米克斯犬')"),
    ("uq_breed_code", "INSERT INTO breed (breed_code, species, breed_name) VALUES ('mixed_dog', 'DOG', '混種狗')"),
    ("uq_condition_name",
     "INSERT INTO condition (condition_code, condition_name, category) VALUES ('new_code', '消化系統敏感', 'HEALTH')"),
    ("uq_condition_code",
     "INSERT INTO condition (condition_code, condition_name, category) VALUES ('digestive_support', '新名稱', 'HEALTH')"),
    ("uq_ingredient_name", "INSERT INTO ingredient (ingredient_name) VALUES ('脫水禽肉蛋白')"),
    ("uq_product_rc_item_code",
     "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
     " VALUES ('3001', '重複', 'DOG', 'DRY', 0, 3500)"),
    ("uq_package_sku",
     "INSERT INTO product_package (product_id, sku, unit_weight_g) VALUES ({product}, '3182550402125', 8000)"),
    ("feeding_guide_pkey",  # 內容重複不由 DB 檢查（見 02_constraints.sql），但 guide_no 不可重複
     "INSERT INTO feeding_guide (product_id, guide_no, feed_mode, body_weight_kg_min, dry_g_min)"
     " VALUES ({product}, 1, 'DRY_ONLY', 20, 260)"),
    ("uq_pet_source_animal",
     "INSERT INTO pet (breed_id, shelter_id, source_animal_id, pet_name, sex, birth_date,"
     " neutered, activity_level) VALUES ({dog_breed}, 49, 1001, '重複建檔', 'M',"
     " '2022-01-01', 'T', 'LOW')"),
    ("pet_record_pkey",
     "INSERT INTO pet_record (pet_id, recorded_at, recorded_by, weight_kg)"
     " SELECT pet_id, recorded_at, recorded_by, 13 FROM pet_record"),
]


@pytest.mark.parametrize("constraint,sql", UNIQUE_CASES, ids=[c[0] for c in UNIQUE_CASES])
def test_unique_constraints(conn, seed, constraint, sql):
    violates(conn, errors.UniqueViolation, constraint, sql.format(**seed))


def test_ingredient_seq_unique_per_product(conn, seed):
    ing = one(conn, "INSERT INTO ingredient (ingredient_name) VALUES ('米') RETURNING ingredient_id")
    violates(conn, errors.UniqueViolation, "uq_product_ingredient_seq",
             "INSERT INTO product_ingredient VALUES (%s, %s, 1)", (seed["product"], ing))
    conn.execute("INSERT INTO product_ingredient VALUES (%s, %s, 2)", (seed["product"], ing))


def test_rec_item_rank_unique_per_recommendation(conn, seed):
    p2 = one(
        conn,
        "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
        " VALUES ('3002', '大型成犬', 'DOG', 'DRY', 15, 3700) RETURNING product_id",
    )
    violates(conn, errors.UniqueViolation, "uq_rec_item_rank",
             "INSERT INTO recommendation_item VALUES (%s, %s, 1, 200, 'GUIDE', 'x', 'R')", (seed["rec"], p2))
    conn.execute("INSERT INTO recommendation_item VALUES (%s, %s, 2, 200, 'FORMULA', 'x', 'R')", (seed["rec"], p2))


# ---------------------------------------------------------------- 部分唯一索引

TRANSFER = (
    "INSERT INTO adoption_transfer (pet_id, shelter_id, staff_id, adopter_id)"
    " VALUES (%s, 49, %s, %s) RETURNING transfer_id"
)


def test_only_one_pending_transfer_per_pet(conn, seed):
    first = one(conn, TRANSFER, (seed["shelter_pet"], seed["staff"], seed["user"]))
    violates(conn, errors.UniqueViolation, "uq_transfer_one_pending",
             TRANSFER, (seed["shelter_pet"], seed["staff"], seed["user2"]))
    # 第一筆取消後即可再發起；歷史上的非 PENDING 紀錄不受限制
    conn.execute(
        "UPDATE adoption_transfer SET status = 'CANCELLED', responded_at = now()"
        " WHERE transfer_id = %s", (first,))
    assert one(conn, TRANSFER, (seed["shelter_pet"], seed["staff"], seed["user2"]))


# ---------------------------------------------------------------- trigger

def test_transfer_staff_must_be_staff(conn, seed):
    violates(conn, errors.CheckViolation, "trg_transfer_rules",
             TRANSFER, (seed["shelter_pet"], seed["admin"], seed["user"]))


def test_transfer_staff_must_belong_to_shelter(conn, seed):
    violates(conn, errors.CheckViolation, "trg_transfer_rules",
             TRANSFER, (seed["shelter_pet"], seed["staff_other"], seed["user"]))


def test_transfer_adopter_must_be_user(conn, seed):
    violates(conn, errors.CheckViolation, "trg_transfer_rules",
             TRANSFER, (seed["shelter_pet"], seed["staff"], seed["staff_other"]))


def test_transfer_survives_staff_relocation(conn, seed):
    """員工調職後，舊移轉仍保留原收容所，且狀態仍可更新。"""
    t = one(conn, TRANSFER, (seed["shelter_pet"], seed["staff"], seed["user"]))
    conn.execute("UPDATE account SET shelter_id = 50 WHERE account_id = %s", (seed["staff"],))
    conn.execute(
        "UPDATE adoption_transfer SET status = 'ACCEPTED', responded_at = now()"
        " WHERE transfer_id = %s", (t,))
    assert one(conn, "SELECT shelter_id FROM adoption_transfer WHERE transfer_id = %s", (t,)) == 49


APPLICATION = (
    "INSERT INTO shelter_application (shelter_id, applicant_id) VALUES (50, %s) RETURNING app_id"
)


def test_application_applicant_must_be_staff(conn, seed):
    violates(conn, errors.CheckViolation, "trg_application_roles", APPLICATION, (seed["user"],))


def test_application_reviewer_must_be_admin(conn, seed):
    app = one(conn, APPLICATION, (seed["staff_other"],))
    review = (
        "UPDATE shelter_application SET result = 'APPROVED', reviewer_id = %s, reviewed_at = now()"
        " WHERE app_id = %s"
    )
    violates(conn, errors.CheckViolation, "trg_application_roles", review, (seed["staff"], app))
    conn.execute(review, (seed["admin"], app))
    assert one(conn, "SELECT result FROM shelter_application WHERE app_id = %s", (app,)) == "APPROVED"


def test_product_breed_species_must_match(conn, seed):
    violates(conn, errors.CheckViolation, "trg_product_breed_species",
             "INSERT INTO product_breed VALUES (%s, %s)", (seed["product"], seed["cat_breed"]))


def test_product_species_locked_when_breeds_linked(conn, seed):
    violates(conn, errors.CheckViolation, "trg_product_species_locked",
             "UPDATE product SET species = 'CAT' WHERE product_id = %s", (seed["product"],))
    # 其他欄位的更新不受影響
    conn.execute("UPDATE product SET status = 'DISCONTINUED' WHERE product_id = %s", (seed["product"],))


def test_product_condition_rejects_allergy(conn, seed):
    violates(conn, errors.CheckViolation, "trg_product_condition_rules",
             "INSERT INTO product_condition VALUES (%s, %s, 'x')",
             (seed["product"], seed["cond_allergy"]))


def test_condition_cannot_become_allergy_when_used_by_product(conn, seed):
    violates(conn, errors.CheckViolation, "trg_condition_locked",
             "UPDATE condition SET category = 'ALLERGY', allergen_group = 'BEEF'"
             " WHERE condition_id = %s", (seed["cond_need"],))


# ---------------------------------------------------------------- ON DELETE 行為

RESTRICT_CASES = [
    ("帳號有寵物", "DELETE FROM account WHERE account_id = {user}"),
    ("帳號寫過紀錄", "DELETE FROM account WHERE account_id = {staff}"),
    ("收容所有動物", "DELETE FROM shelter WHERE shelter_id = 49"),
    ("縣市有收容所", "DELETE FROM area WHERE area_id = 2"),
    ("同步批次被動物參考", "DELETE FROM sync_log WHERE sync_id = {sync}"),
    ("政府動物已建檔", "DELETE FROM shelter_animal WHERE animal_id = 1001"),
    ("品種被寵物使用", "DELETE FROM breed WHERE breed_id = {dog_breed}"),
    ("狀況被使用", "DELETE FROM condition WHERE condition_id = {cond_allergy}"),
    ("成分被產品使用", "DELETE FROM ingredient WHERE ingredient_id = {ingredient}"),
    ("產品有包裝與紀錄", "DELETE FROM product WHERE product_id = {product}"),
    ("寵物有推薦與回饋", "DELETE FROM pet WHERE pet_id = {shelter_pet}"),
]


@pytest.mark.parametrize("label,sql", RESTRICT_CASES, ids=[c[0] for c in RESTRICT_CASES])
def test_delete_restricted(conn, seed, label, sql):
    with pytest.raises(errors.ForeignKeyViolation):
        with conn.transaction():
            conn.execute(sql.format(**seed))


def test_delete_pet_cascades_owned_data(conn, seed):
    pet = seed["owned_pet"]
    conn.execute("INSERT INTO pet_record (pet_id, recorded_by, weight_kg) VALUES (%s, %s, 8)",
                 (pet, seed["user"]))
    conn.execute("INSERT INTO pet_condition (pet_id, condition_id, since_date)"
                 " VALUES (%s, %s, '2026-01-01')", (pet, seed["cond_need"]))
    conn.execute("INSERT INTO diet_record (pet_id, recorded_by, food_name, start_date, daily_grams)"
                 " VALUES (%s, %s, '他牌飼料', '2026-01-01', 90)", (pet, seed["user"]))
    conn.execute("DELETE FROM pet WHERE pet_id = %s", (pet,))
    for table in ("pet_record", "pet_condition", "diet_record"):
        assert one(conn, f"SELECT count(*) FROM {table} WHERE pet_id = %s", (pet,)) == 0


def test_delete_recommendation_cascades_items_and_conditions(conn, seed):
    conn.execute("DELETE FROM recommendation WHERE rec_id = %s", (seed["rec"],))
    assert one(conn, "SELECT count(*) FROM recommendation_item") == 0
    assert one(conn, "SELECT count(*) FROM recommendation_condition") == 0


def test_delete_product_cascades_only_dependent_tables(conn, seed):
    p = one(
        conn,
        "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
        " VALUES ('9999', '測試產品', 'DOG', 'WET', 0, 900) RETURNING product_id",
    )
    conn.execute("INSERT INTO product_size (product_id, adult_size) VALUES (%s, 'SMALL')", (p,))
    conn.execute("INSERT INTO product_benefit VALUES (%s, 1, 'x', 'y')", (p,))
    conn.execute("INSERT INTO product_pair (product_id, partner_product_id, kind) VALUES (%s, %s, 'BEST_MATCH')",
                 (seed["product"], p))
    conn.execute("INSERT INTO product_breed VALUES (%s, %s)", (p, seed["dog_breed"]))
    conn.execute("INSERT INTO product_condition VALUES (%s, %s, 'x')", (p, seed["cond_need"]))
    conn.execute("INSERT INTO product_ingredient VALUES (%s, %s, 1)", (p, seed["ingredient"]))
    conn.execute("INSERT INTO feeding_guide (product_id, guide_no, feed_mode, body_weight_kg_min, wet_pouch)"
                 " VALUES (%s, 1, 'WET_ONLY', 5, 1.5)", (p,))
    conn.execute("DELETE FROM product WHERE product_id = %s", (p,))
    assert one(conn, "SELECT count(*) FROM product_pair WHERE partner_product_id = %s", (p,)) == 0
    for table in ("product_breed", "product_condition", "product_ingredient", "feeding_guide",
                  "product_size", "product_benefit"):
        assert one(conn, f"SELECT count(*) FROM {table} WHERE product_id = %s", (p,)) == 0
