"""資料庫規則（trigger）：寵物建檔、成年體型、移轉與申請、推薦結果、飼料總結、v4 產品關聯。"""
import pytest
from psycopg import errors

from conftest import one
from test_schema import TRANSFER, violates

PET_SQL = (
    "INSERT INTO pet (breed_id, owner_id, shelter_id, source_animal_id, pet_name, sex, birth_date,"
    " neutered, activity_level, adult_size) VALUES (%s, %s, %s, %s, 'x', 'M', '2022-01-01', 'T', 'LOW', %s)"
    " RETURNING pet_id"
)


def add_animal(conn, seed, animal_id, shelter_id, kind="狗"):
    conn.execute(
        "INSERT INTO shelter_animal (animal_id, animal_subid, shelter_id, kind, sex, bodytype, sterilization,"
        " bacterin, status, source_updated_at, last_sync_id) VALUES (%s, %s, %s, %s, 'M', 'SMALL', 'T', 'T',"
        " 'OPEN', now(), %s)", (animal_id, f"X{animal_id}", shelter_id, kind, seed["sync"]))


# ---------------------------------------------------------------- 寵物建檔

def test_staff_can_only_file_animals_of_own_partner_shelter(conn, seed):
    add_animal(conn, seed, 2001, 50)               # 50 號收容所不是合作夥伴
    violates(conn, errors.CheckViolation, "trg_pet_insert_rules", PET_SQL, (seed["dog_breed"], None, 50, 2001, None))
    add_animal(conn, seed, 2002, 49)               # 動物在 49，卻建在 50
    violates(conn, errors.CheckViolation, "trg_pet_insert_rules", PET_SQL, (seed["dog_breed"], None, 50, 2002, None))
    assert one(conn, PET_SQL, (seed["dog_breed"], None, 49, 2002, None))


def test_user_import_only_from_non_partner_shelter(conn, seed):
    add_animal(conn, seed, 2003, 49)
    violates(conn, errors.CheckViolation, "trg_pet_insert_rules", PET_SQL, (seed["dog_breed"], seed["user"], None, 2003, None))
    add_animal(conn, seed, 2004, 50)
    assert one(conn, PET_SQL, (seed["dog_breed"], seed["user"], None, 2004, None))


def test_pet_breed_must_match_animal_kind(conn, seed):
    add_animal(conn, seed, 2005, 50, kind="狗")
    violates(conn, errors.CheckViolation, "trg_pet_insert_rules", PET_SQL, (seed["cat_breed"], seed["user"], None, 2005, None))


def test_adult_size_only_for_dogs(conn, seed):
    assert one(conn, PET_SQL, (seed["dog_breed"], seed["user"], None, None, "SMALL"))
    violates(conn, errors.CheckViolation, "trg_pet_adult_size", PET_SQL, (seed["cat_breed"], seed["user"], None, None, "SMALL"))
    cat = one(conn, PET_SQL, (seed["cat_breed"], seed["user"], None, None, None))
    violates(conn, errors.CheckViolation, "trg_pet_adult_size",
             "UPDATE pet SET adult_size = 'GIANT' WHERE pet_id = %s", (cat,))


# ---------------------------------------------------------------- 移轉與申請

def test_transfer_requires_pet_in_shelter_and_partner_shelter(conn, seed):
    violates(conn, errors.CheckViolation, "trg_transfer_rules",            # 寵物在飼主手上
             TRANSFER, (seed["owned_pet"], seed["staff"], seed["user"]))
    conn.execute("UPDATE shelter SET partner_status = 'SUSPENDED' WHERE shelter_id = 49")
    violates(conn, errors.CheckViolation, "trg_transfer_rules",
             TRANSFER, (seed["shelter_pet"], seed["staff"], seed["user"]))


def test_application_must_be_for_applicants_own_shelter(conn, seed):
    violates(conn, errors.CheckViolation, "trg_application_roles",
             "INSERT INTO shelter_application (shelter_id, applicant_id) VALUES (49, %s)", (seed["staff_other"],))


def test_product_condition_rejects_vet_referral(conn, seed):
    kidney = one(conn, "INSERT INTO condition (condition_code, condition_name, category, vet_referral)"
                       " VALUES ('kidney_support', '腎臟疾病', 'HEALTH', true) RETURNING condition_id")
    violates(conn, errors.CheckViolation, "trg_product_condition_rules",
             "INSERT INTO product_condition VALUES (%s, %s, 'x')", (seed["product"], kidney))
    violates(conn, errors.CheckViolation, "trg_condition_locked",
             "UPDATE condition SET category = 'HEALTH', vet_referral = true WHERE condition_id = %s", (seed["cond_need"],))


# ---------------------------------------------------------------- 推薦

REC_SQL = (
    "INSERT INTO recommendation (pet_id, requested_by, weight_kg_used, age_month_used, activity_level_used,"
    " neutered_used, outcome, model_version) VALUES (%s, %s, 10, 24, 'LOW', 'T', %s, 'v') RETURNING rec_id"
)


def test_recommendation_requester_must_manage_pet(conn, seed):
    violates(conn, errors.CheckViolation, "trg_recommendation_requester", REC_SQL, (seed["owned_pet"], seed["user2"], "NO_MATCH"))
    violates(conn, errors.CheckViolation, "trg_recommendation_requester",   # 別間收容所的員工
             REC_SQL, (seed["shelter_pet"], seed["staff_other"], "NO_MATCH"))
    assert one(conn, REC_SQL, (seed["owned_pet"], seed["user"], "NO_MATCH"))


def test_recommendation_item_species_must_match(conn, seed):
    cat_product = one(conn, "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month,"
                            " kcal_per_kg) VALUES ('C1', '貓糧', 'CAT', 'DRY', 0, 3900) RETURNING product_id")
    violates(conn, errors.CheckViolation, "trg_rec_item_species",
             "INSERT INTO recommendation_item VALUES (%s, %s, 2, 50, 'GUIDE', 'x', 'R')", (seed["rec"], cat_product))


def deferred_violation(conn, sql, params=None):
    """outcome 與項目數的檢查延遲到 COMMIT；這裡在 savepoint 內強制立即檢查。"""
    with pytest.raises(errors.CheckViolation) as info:
        with conn.transaction():
            conn.execute(sql, params)
            conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert info.value.diag.constraint_name == "trg_rec_outcome_items"


def test_outcome_must_match_item_count(conn, seed):
    deferred_violation(conn, REC_SQL, (seed["owned_pet"], seed["user"], "OK"))          # OK 卻沒有項目
    deferred_violation(conn, "UPDATE recommendation SET outcome = 'NO_MATCH' WHERE rec_id = %s", (seed["rec"],))
    deferred_violation(conn, "DELETE FROM recommendation_item WHERE rec_id = %s", (seed["rec"],))
    # 同一個交易中先寫推薦、再寫項目：COMMIT 時才檢查，所以合法
    with conn.transaction():
        rec = one(conn, REC_SQL, (seed["owned_pet"], seed["user"], "OK"))
        conn.execute("INSERT INTO recommendation_item VALUES (%s, %s, 1, 80, 'GUIDE', 'x', 'R')", (rec, seed["product"]))
        conn.execute("SET CONSTRAINTS ALL IMMEDIATE")


# ---------------------------------------------------------------- 飼料總結

SUMMARY_SQL = (
    "INSERT INTO group_summary (scope, shelter_id, owner_id, requested_by, summary_text, model_version)"
    " VALUES (%s, %s, %s, %s, '摘要', 'v1') RETURNING summary_id"
)
GSP_SQL = "INSERT INTO group_summary_pet VALUES (%s, %s, %s, %s)"


def test_summary_requester_rules(conn, seed):
    violates(conn, errors.CheckViolation, "trg_summary_requester", SUMMARY_SQL, ("SHELTER", 49, None, seed["staff_other"]))
    violates(conn, errors.CheckViolation, "trg_summary_requester", SUMMARY_SQL, ("HOUSEHOLD", None, seed["user"], seed["user2"]))
    assert one(conn, SUMMARY_SQL, ("SHELTER", 49, None, seed["staff"]))
    assert one(conn, SUMMARY_SQL, ("HOUSEHOLD", None, seed["user"], seed["user"]))


def test_summary_pet_rules_and_cascade(conn, seed):
    summary = one(conn, SUMMARY_SQL, ("SHELTER", 49, None, seed["staff"]))
    # 飼主的寵物不屬於收容所總結
    violates(conn, errors.CheckViolation, "trg_summary_pet_rules", GSP_SQL, (summary, seed["owned_pet"], None, None))
    # 推薦必須是這隻寵物的
    other_rec = one(conn, REC_SQL, (seed["owned_pet"], seed["user"], "NO_MATCH"))
    violates(conn, errors.CheckViolation, "trg_summary_pet_rules", GSP_SQL, (summary, seed["shelter_pet"], other_rec, None))
    # 採用的產品必須是該推薦的項目（複合外部鍵）
    other = one(conn, "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month,"
                      " kcal_per_kg) VALUES ('X9', '未被推薦', 'DOG', 'DRY', 0, 3500) RETURNING product_id")
    violates(conn, errors.ForeignKeyViolation, "fk_gsp_rec_item", GSP_SQL, (summary, seed["shelter_pet"], seed["rec"], other))
    violates(conn, errors.CheckViolation, "ck_gsp_product_needs_rec", GSP_SQL, (summary, seed["shelter_pet"], None, seed["product"]))
    conn.execute(GSP_SQL, (summary, seed["shelter_pet"], seed["rec"], seed["product"]))
    # 被總結採用的推薦不可刪除；刪除總結會一併刪除其明細
    with pytest.raises(errors.ForeignKeyViolation):
        with conn.transaction():
            conn.execute("DELETE FROM recommendation WHERE rec_id = %s", (seed["rec"],))
    conn.execute("DELETE FROM group_summary WHERE summary_id = %s", (summary,))
    assert one(conn, "SELECT count(*) FROM group_summary_pet") == 0


# ---------------------------------------------------------------- v4 產品關聯

def _cat_product(conn, code="C7", category="WET"):
    return one(conn, "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month,"
                     " kcal_per_kg) VALUES (%s, '貓產品', 'CAT', %s, 0, 1000) RETURNING product_id", (code, category))


def test_product_size_only_for_dog_products(conn, seed):
    cat = _cat_product(conn)
    violates(conn, errors.CheckViolation, "trg_product_size_species",
             "INSERT INTO product_size (product_id, adult_size) VALUES (%s, 'SMALL')", (cat,))


def test_product_pair_same_species_different_category(conn, seed):
    cat = _cat_product(conn)
    violates(conn, errors.CheckViolation, "trg_product_pair_rules",       # 物種不同
             "INSERT INTO product_pair VALUES (%s, %s, 'BEST_MATCH')", (seed["product"], cat))
    dry = one(conn, "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month,"
                    " kcal_per_kg) VALUES ('3003', '另一款乾糧', 'DOG', 'DRY', 12, 3700) RETURNING product_id")
    violates(conn, errors.CheckViolation, "trg_product_pair_rules",       # 同為乾糧
             "INSERT INTO product_pair VALUES (%s, %s, 'BEST_MATCH')", (seed["product"], dry))
    violates(conn, errors.CheckViolation, "trg_product_pair_rules",       # 自己搭配自己（同種類）
             "INSERT INTO product_pair VALUES (%s, %s, 'BEST_MATCH')", (dry, dry))


def test_product_breed_species_must_match(conn, seed):
    violates(conn, errors.CheckViolation, "trg_product_breed_species",
             "INSERT INTO product_breed VALUES (%s, %s)", (seed["product"], seed["cat_breed"]))


def test_product_species_locked_once_linked(conn, seed):
    violates(conn, errors.CheckViolation, "trg_product_species_locked",
             "UPDATE product SET species = 'CAT' WHERE product_id = %s", (seed["product"],))
    lone = _cat_product(conn, "C8", "DRY")                                  # 沒有任何關聯 -> 可以改
    conn.execute("UPDATE product SET species = 'DOG' WHERE product_id = %s", (lone,))
