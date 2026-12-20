"""Schema 測試共用設定。

需要一個可以隨意清空的 PostgreSQL 資料庫，連線字串由環境變數
TEST_DATABASE_URL 指定（預設見下）。每個 session 會重建 public schema 並套用
db/ddl/*.sql；每個測試在自己的交易中執行，結束後 rollback。
"""
import os
from pathlib import Path

import psycopg
import pytest

DDL_DIR = Path(__file__).resolve().parents[2] / "db" / "ddl"
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://postgres:postgres@localhost:55432/petfeed_test",
)

# 後端 app 在 import 時讀取設定：一律指向測試資料庫，並停用 MongoDB 行為紀錄
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["MONGO_URL"] = ""
# 測試一律走模板原因，不呼叫外部 API（就算開發者的 .env 有金鑰也一樣）
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["LLM_API_KEY"] = ""
os.environ["LLM_PROVIDER"] = "openai"
os.environ["LLM_MODEL"] = ""
os.environ["LLM_BASE_URL"] = ""
os.environ["JWT_SECRET"] = "test-secret-at-least-32-bytes-long-000"

ALL_TABLES = (
    "group_summary_pet, group_summary, feedback, recommendation_condition, recommendation_item,"
    " recommendation, diet_record, pet_condition, pet_record, adoption_transfer, pet, feeding_guide,"
    " product_package, product_ingredient, product_condition, product_breed, product_pair,"
    " product_benefit, product_size, product, ingredient_allergen, ingredient, condition, breed,"
    " shelter_animal, sync_log, shelter_application, account, shelter, area"
)


def truncate_all(conn):
    conn.execute(f"TRUNCATE {ALL_TABLES} RESTART IDENTITY CASCADE")


@pytest.fixture(scope="session")
def _test_client(_schema):
    """整個測試 session 只啟動一次 app（連線池關閉後不能重開）。"""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def client(_test_client):
    """API 測試用：乾淨的資料庫 + TestClient。資料會真的 commit，模組結束後清空。"""
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as admin:
        truncate_all(admin)
        _test_client.db = admin  # 讓測試可以直接準備或檢查資料
        yield _test_client
        truncate_all(admin)


@pytest.fixture(scope="session")
def _schema():
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        for path in sorted(DDL_DIR.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))


@pytest.fixture
def conn(_schema):
    with psycopg.connect(TEST_DATABASE_URL) as c:
        yield c
        c.rollback()


KNOWN_BREED_CODES = {"米克斯犬": "mixed_dog", "米克斯貓": "mixed_cat", "柴犬": "shiba", "貴賓犬": "poodle",
                     "波斯貓": "persian", "黃金獵犬": "golden_retriever"}


def add_breed(conn, species, name):
    """測試用：新增品種（v4 需要 breed_code；常見品種用官網代碼，其餘自動產生）。"""
    code = KNOWN_BREED_CODES.get(name)
    return one(conn, "INSERT INTO breed (breed_code, species, breed_name)"
                     " VALUES (COALESCE(%s, 'b_' || substr(md5(%s), 1, 12)), %s, %s) RETURNING breed_id",
               (code, name, species, name))


def one(conn, sql, params=None):
    """執行並回傳第一列第一欄。"""
    row = conn.execute(sql, params).fetchone()
    return row[0] if row else None


@pytest.fixture
def seed(conn):
    """建立一組合法的基礎資料，回傳各 id。這本身就是所有約束的正例。"""
    s = {}
    conn.execute("INSERT INTO area VALUES (2, '臺北市'), (3, '新北市')")
    conn.execute(
        "INSERT INTO shelter (shelter_id, shelter_name, area_id, partner_status) VALUES "
        "(49, '臺北市動物之家', 2, 'APPROVED'), (50, '新北市板橋區公立動物之家', 3, 'NONE')"
    )

    def account(name, role, shelter_id=None, status="ACTIVE"):
        return one(
            conn,
            "INSERT INTO account (shelter_id, name, email, password_hash, role, status) "
            "VALUES (%s, %s, %s, 'x', %s, %s) RETURNING account_id",
            (shelter_id, name, f"{name}@example.com", role, status),
        )

    s["user"] = account("user1", "USER")
    s["user2"] = account("user2", "USER")
    s["staff"] = account("staff49", "STAFF", 49)
    s["staff_other"] = account("staff50", "STAFF", 50)
    s["admin"] = account("admin1", "ADMIN")

    s["sync"] = one(
        conn,
        "INSERT INTO sync_log (status, finished_at) VALUES ('SUCCESS', now()) RETURNING sync_id",
    )
    conn.execute(
        "INSERT INTO shelter_animal (animal_id, animal_subid, shelter_id, kind, sex, bodytype,"
        " sterilization, bacterin, status, source_updated_at, last_sync_id) VALUES "
        "(1001, 'A-1001', 49, '狗', 'M', 'MEDIUM', 'T', 'T', 'OPEN', now(), %s)",
        (s["sync"],),
    )

    s["dog_breed"] = one(
        conn, "INSERT INTO breed (breed_code, species, breed_name) VALUES ('mixed_dog', 'DOG', '米克斯犬')"
        " RETURNING breed_id"
    )
    s["cat_breed"] = one(
        conn, "INSERT INTO breed (breed_code, species, breed_name) VALUES ('mixed_cat', 'CAT', '米克斯貓')"
        " RETURNING breed_id"
    )
    s["cond_need"] = one(
        conn,
        "INSERT INTO condition (condition_code, condition_name, category) VALUES ('digestive_support', '消化系統敏感', 'SPECIAL_NEED')"
        " RETURNING condition_id",
    )
    s["cond_allergy"] = one(
        conn,
        "INSERT INTO condition (condition_code, condition_name, category, allergen_group) VALUES"
        " ('allergy_poultry', '禽肉過敏', 'ALLERGY', 'POULTRY') RETURNING condition_id",
    )
    s["ingredient"] = one(
        conn,
        "INSERT INTO ingredient (ingredient_name) VALUES ('脫水禽肉蛋白') RETURNING ingredient_id",
    )
    conn.execute("INSERT INTO ingredient_allergen VALUES (%s, 'POULTRY')", (s["ingredient"],))
    s["product"] = one(
        conn,
        "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
        " VALUES ('3001', '中型成犬', 'DOG', 'DRY', 12, 3800) RETURNING product_id",
    )
    s["wet_product"] = one(
        conn,
        "INSERT INTO product (rc_item_code, product_name, species, category, age_min_month, kcal_per_kg)"
        " VALUES ('4001', '中型成犬濕糧', 'DOG', 'WET', 12, 900) RETURNING product_id",
    )
    conn.execute("INSERT INTO product_size (product_id, adult_size) VALUES (%s, 'MEDIUM')", (s["product"],))
    conn.execute("INSERT INTO product_benefit (product_id, seq_no, label, description)"
                 " VALUES (%s, 1, '消化健康', '官網原文')", (s["product"],))
    conn.execute("INSERT INTO product_pair (product_id, partner_product_id, kind) VALUES (%s, %s, 'BEST_MATCH')",
                 (s["product"], s["wet_product"]))
    conn.execute(
        "INSERT INTO product_package (product_id, sku, unit_weight_g, list_price, price_basis,"
        " price_source, price_observed_at) VALUES (%s, '3182550402125', 4000, 1280, 'PACKAGE',"
        " 'PChome 24h', '2026-12-03')",
        (s["product"],),
    )
    conn.execute(
        "INSERT INTO feeding_guide (product_id, guide_no, feed_mode, activity_level, body_weight_kg_min,"
        " dry_g_min, dry_g_max, source_text) VALUES (%s, 1, 'DRY_ONLY', 'MEDIUM', 10, 145, 155, '145-155 g')",
        (s["product"],),
    )
    conn.execute("INSERT INTO product_breed VALUES (%s, %s)", (s["product"], s["dog_breed"]))
    conn.execute(
        "INSERT INTO product_condition VALUES (%s, %s, '官網產品頁標示')",
        (s["product"], s["cond_need"]),
    )
    conn.execute(
        "INSERT INTO product_ingredient VALUES (%s, %s, 1)", (s["product"], s["ingredient"])
    )

    pet_sql = (
        "INSERT INTO pet (breed_id, owner_id, shelter_id, source_animal_id, pet_name, sex,"
        " birth_date, neutered, activity_level) VALUES (%s, %s, %s, %s, %s, 'M', '2022-05-01',"
        " 'T', 'MEDIUM') RETURNING pet_id"
    )
    s["shelter_pet"] = one(conn, pet_sql, (s["dog_breed"], None, 49, 1001, "小黑"))
    s["owned_pet"] = one(conn, pet_sql, (s["dog_breed"], s["user"], None, None, "阿福"))

    conn.execute(
        "INSERT INTO pet_record (pet_id, recorded_by, weight_kg, appetite, stool, activity)"
        " VALUES (%s, %s, 12.5, 4, 3, 'MEDIUM')",
        (s["shelter_pet"], s["staff"]),
    )
    conn.execute(
        "INSERT INTO pet_condition (pet_id, condition_id, since_date) VALUES (%s, %s, '2026-01-01')",
        (s["shelter_pet"], s["cond_allergy"]),
    )
    conn.execute(
        "INSERT INTO diet_record (pet_id, product_id, recorded_by, start_date, daily_grams)"
        " VALUES (%s, %s, %s, '2026-01-01', 150)",
        (s["shelter_pet"], s["product"], s["staff"]),
    )
    s["rec"] = one(
        conn,
        "INSERT INTO recommendation (pet_id, requested_by, weight_kg_used, age_month_used,"
        " activity_level_used, neutered_used, outcome, model_version) VALUES (%s, %s, 12.5, 54, 'MEDIUM',"
        " 'T', 'OK', 'rule-v1') RETURNING rec_id",
        (s["shelter_pet"], s["staff"]),
    )
    conn.execute(
        "INSERT INTO recommendation_item VALUES (%s, %s, 1, 150, 'GUIDE', '符合體型與年齡', 'DOG_GENERAL')",
        (s["rec"], s["product"]),
    )
    conn.execute(
        "INSERT INTO recommendation_condition VALUES (%s, %s)", (s["rec"], s["cond_allergy"])
    )
    conn.execute(
        "INSERT INTO feedback (pet_id, product_id, acceptance) VALUES (%s, %s, 5)",
        (s["shelter_pet"], s["product"]),
    )
    return s
