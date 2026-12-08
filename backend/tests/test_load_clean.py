"""WP2：資料包載入（etl/load_clean.py）。

大部分測試用自己產生的小型資料包（欄位與管線輸出相同），不需要 Royal Canin 資料；
test_real_pack_counts 只在本機有資料包（pipeline/data/clean）時執行，驗證 SPEC §5.2 的筆數。
"""
import csv
import sys
from pathlib import Path

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "etl"))

import load_clean  # noqa: E402
from common import CLEAN_DIR  # noqa: E402
from conftest import TEST_DATABASE_URL, one, truncate_all  # noqa: E402

HEADERS = {
    "area": "area_id,area_name",
    "shelter": "shelter_id,shelter_name,address,tel,area_id,partner_status",
    "sync_log": "sync_id,triggered_by,started_at,finished_at,status,rows_fetched,rows_upserted,rows_skipped,error_count,error_message",
    "shelter_animal": "animal_id,animal_subid,shelter_id,animal_place,kind,variety,sex,bodytype,colour,age,sterilization,bacterin,foundplace,title,status,remark,open_date,closed_date,album_file,source_updated_at",
    "breed": "breed_code,species,breed_name,aliases",
    "condition": "condition_code,condition_name,category,allergen_group,vet_referral,source",
    "ingredient": "ingredient_name,lang,origin_unspecified",
    "ingredient_allergen": "ingredient_name,allergen_group",
    "product": "rc_item_code,model_code,product_name,species,category,age_min_month,age_max_month,neutered_target,environment,kcal_per_kg,energy_basis,protein_pct,fat_pct,fiber_pct,ash_pct,moisture_pct,nfe_pct,additives_text,composition_raw,analysis_raw,description,image_url,lifestages,product_destination,pack_summary,status,detail_available,source_url,legal_heading,range_code,density,retailers",
    "product_size": "rc_item_code,size_code,adult_size",
    "product_benefit": "rc_item_code,seq_no,label,description",
    "product_mixfeed": "rc_item_code,partner_item_code,kind",
    "product_breed": "rc_item_code,breed_code",
    "product_condition": "rc_item_code,condition_code,basis",
    "product_ingredient": "rc_item_code,ingredient_name,seq_no",
    "product_package": "rc_item_code,sku,unit_weight_g,unit_count,net_weight_g,pack_format,pack_size_text,list_price,price_basis,price_source,price_observed_at",
    "feeding_guide": "rc_item_code,table_no,row_no,col_no,table_title,caption,row_key_raw,col_key_raw,body_weight_kg_min,body_weight_kg_max,expected_adult_weight_kg_min,expected_adult_weight_kg_max,age_month_min,age_month_max,activity_level,feed_mode,body_condition,dry_g_min,dry_g_max,wet_pouch,cup_text,cell_raw,parse_status",
}


def guide(code, kg_min, kg_max, dry_min, dry_max="", *, wet="", mode="DRY_ONLY", status="OK", raw="", cup=""):
    return {"rc_item_code": code, "body_weight_kg_min": kg_min, "body_weight_kg_max": kg_max,
            "activity_level": "MEDIUM", "feed_mode": mode, "body_condition": "IDEAL",
            "dry_g_min": dry_min, "dry_g_max": dry_max, "wet_pouch": wet, "cell_raw": raw,
            "cup_text": cup, "parse_status": status}


def mini_pack():
    return {
        "area": [{"area_id": 2, "area_name": "臺北市"}],
        "shelter": [{"shelter_id": 49, "shelter_name": "臺北市動物之家", "address": "內湖區", "tel": "", "area_id": 2,
                     "partner_status": "NONE"}],
        "sync_log": [{"sync_id": 1, "triggered_by": "", "started_at": "2026-12-03 10:00:00",
                      "finished_at": "2026-12-03 10:05:00", "status": "SUCCESS", "rows_fetched": 3,
                      "rows_upserted": 2, "rows_skipped": 1, "error_count": 0, "error_message": ""}],
        "shelter_animal": [
            {"animal_id": 1, "animal_subid": "S1", "shelter_id": 49, "kind": "狗", "sex": "M", "bodytype": "MEDIUM",
             "age": "ADULT", "sterilization": "T", "bacterin": "F", "status": "OPEN",
             "open_date": "2026-10-01 00:00:00", "closed_date": "", "source_updated_at": "2026-12-03 00:00:00"},
            {"animal_id": 2, "animal_subid": "S2", "shelter_id": 49, "kind": "貓", "sex": "F", "bodytype": "SMALL",
             "age": "", "sterilization": "N", "bacterin": "N", "status": "OPEN",
             "open_date": "", "closed_date": "", "source_updated_at": "2026-11-30 00:00:00"},
        ],
        "breed": [{"breed_code": "mixed_dog", "species": "DOG", "breed_name": "米克斯犬", "aliases": "混種"},
                  {"breed_code": "poodle", "species": "DOG", "breed_name": "貴賓犬", "aliases": "貴賓"}],
        "condition": [
            {"condition_code": "allergy_poultry", "condition_name": "家禽過敏", "category": "ALLERGY",
             "allergen_group": "POULTRY", "vet_referral": "FALSE"},
            {"condition_code": "weight_management", "condition_name": "體重管理", "category": "SPECIAL_NEED",
             "allergen_group": "", "vet_referral": "FALSE"},
            {"condition_code": "kidney_disease", "condition_name": "腎臟疾病", "category": "HEALTH",
             "allergen_group": "", "vet_referral": "TRUE"},
        ],
        "ingredient": [{"ingredient_name": "脫水禽肉蛋白", "lang": "zh", "origin_unspecified": "FALSE"},
                       {"ingredient_name": "動物脂肪", "lang": "zh", "origin_unspecified": "TRUE"}],
        "ingredient_allergen": [{"ingredient_name": "脫水禽肉蛋白", "allergen_group": "POULTRY"}],
        "product": [
            {"rc_item_code": "A1", "product_name": "測試成犬乾糧 ", "species": "DOG", "category": "DRY",
             "age_min_month": 10, "age_max_month": "", "neutered_target": "", "environment": "",
             "kcal_per_kg": 3800, "protein_pct": 25, "status": "ON_SALE", "source_url": "https://example.com/a1"},
            {"rc_item_code": "A2", "product_name": "測試成犬濕糧", "species": "DOG", "category": "WET",
             "age_min_month": 10, "age_max_month": 144, "neutered_target": "ANY", "environment": "INDOOR",
             "kcal_per_kg": 900, "status": "ON_SALE"},
        ],
        "product_size": [{"rc_item_code": "A1", "size_code": "s", "adult_size": "SMALL"}],
        "product_benefit": [{"rc_item_code": "A1", "seq_no": 1, "label": "標籤", "description": "說明原文"}],
        "product_mixfeed": [{"rc_item_code": "A1", "partner_item_code": "A2", "kind": "BEST_MATCH"},
                            {"rc_item_code": "A1", "partner_item_code": "9999", "kind": "BEST_MATCH"}],
        "product_breed": [{"rc_item_code": "A1", "breed_code": "poodle"}],
        "product_condition": [{"rc_item_code": "A1", "condition_code": "weight_management", "basis": "官網標示"}],
        "product_ingredient": [{"rc_item_code": "A1", "ingredient_name": "脫水禽肉蛋白", "seq_no": 1},
                               {"rc_item_code": "A1", "ingredient_name": "動物脂肪", "seq_no": 2}],
        "product_package": [
            {"rc_item_code": "A1", "sku": "4710000000001", "unit_weight_g": 2000, "unit_count": 1, "net_weight_g": 2000,
             "list_price": 899, "price_basis": "PACKAGE", "price_source": "PChome 24h",
             "price_observed_at": "2026-12-03"},
            {"rc_item_code": "A2", "sku": "4710000000002", "unit_weight_g": 85, "unit_count": 12, "net_weight_g": 1020,
             "list_price": "", "price_basis": "", "price_source": "", "price_observed_at": ""},
        ],
        "feeding_guide": [
            guide("A1", 2, "", 40, raw="40 g", cup="3/8 杯"),
            guide("A1", 4, "", 70, 67, raw="70-67 g"),          # 區間由大到小 -> 交換後載入
            guide("A1", 4, "", 67, 70, raw="67-70 g"),          # 交換後與上一列完全相同 -> 略過
            guide("A1", 6, "", "", raw="—"),                    # OK 但沒有克數 -> 略過
            guide("A1", 8, "", 100, status="PARTIAL"),          # 非 OK -> 略過
            guide("A2", 4, "", "", wet=2.5, mode="WET_ONLY", raw="2+1/2 包"),
            # 表頭是月齡／預期成犬體重，但月齡被放進體重欄、預期體重沒解析（2026-12-07 前資料包 3000 的情況；管線已修正，保護機制保留）-> 略過
            {**guide("A1", 2, "", 49, raw="49 g"), "table_title": "只餵乾糧 幼犬幾個月/公斤",
             "row_key_raw": "2", "col_key_raw": "成犬預期體重 2 kg"},
        ],
    }


def write_pack(directory, pack):
    for name, header in HEADERS.items():
        cols = header.split(",")
        with open(directory / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for row in pack.get(name, []):
                w.writerow({c: row.get(c, "") for c in cols})
    return directory


@pytest.fixture
def db(_schema):
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as admin:
        truncate_all(admin)
        with psycopg.connect(TEST_DATABASE_URL) as conn:
            yield conn
        truncate_all(admin)


@pytest.fixture
def pack(tmp_path):
    return write_pack(tmp_path, mini_pack())


def test_mini_pack_loads_and_handles_known_traps(db, pack):
    counts, skips, wrote = load_clean.load(db, pack)
    assert wrote
    assert counts["shelter_animal"] == 2 and counts["product"] == 2
    assert counts["product_pair"] == 1 and counts["feeding_guide"] == 3
    assert skips == {
        "product_pair：搭配產品不在產品清單中（未載入）": 1,
        "feeding_guide：區間由大到小，已交換後載入": 1,
        "feeding_guide：內容完全重複（未載入）": 1,
        "feeding_guide：OK 但份量欄位與 feed_mode 不一致（未載入）": 1,
        "feeding_guide：PARTIAL（未載入）": 1,
        "feeding_guide：表頭是月齡或預期成犬體重，但沒有解析到對應欄位（未載入）": 1,
    }
    # 名稱尾端空白去除、空白欄位 -> 預設值或 NULL
    assert db.execute("SELECT product_name, neutered_target, environment, age_max_month FROM product"
                      " WHERE rc_item_code = 'A1'").fetchone() == ("測試成犬乾糧", "ANY", "ANY", None)
    # 交換後的區間、原文與杯數、guide_no 依產品從 1 編號
    rows = db.execute("SELECT p.rc_item_code, g.guide_no, g.dry_g_min, g.dry_g_max, g.wet_pouch, g.source_text"
                      " FROM feeding_guide g JOIN product p USING (product_id) ORDER BY 1, 2").fetchall()
    assert [(r[0], r[1]) for r in rows] == [("A1", 1), ("A1", 2), ("A2", 1)]
    assert (float(rows[1][2]), float(rows[1][3]), rows[1][5]) == (67, 70, "70-67 g")
    assert rows[0][5] == "40 g (3/8 杯)" and float(rows[2][4]) == 2.5
    # 產生欄位 net_weight_g 由資料庫計算；沒有價格的包裝四個價格欄位皆為 NULL
    assert db.execute("SELECT net_weight_g, list_price FROM product_package WHERE sku = '4710000000002'"
                      ).fetchone() == (1020, None)
    # 來源時間視為臺灣時間；空白的日期為 NULL
    assert one(db, "SELECT to_char(source_updated_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI')"
                   " FROM shelter_animal WHERE animal_id = 1") == "2026-12-03 00:00"
    assert db.execute("SELECT age, open_date, closed_date FROM shelter_animal WHERE animal_id = 2"
                      ).fetchone() == (None, None, None)
    assert one(db, "SELECT DISTINCT last_sync_id FROM shelter_animal") == 1
    assert one(db, "SELECT vet_referral FROM condition WHERE condition_code = 'kidney_disease'") is True
    assert one(db, "SELECT origin_unspecified FROM ingredient WHERE ingredient_name = '動物脂肪'") is True


def test_identity_sequences_continue_after_load(db, pack):
    load_clean.load(db, pack)
    new_id = one(db, "INSERT INTO breed (breed_code, species, breed_name) VALUES ('x', 'CAT', '測試貓')"
                     " RETURNING breed_id")
    assert new_id == 3
    assert one(db, "INSERT INTO sync_log DEFAULT VALUES RETURNING sync_id") == 2
    db.rollback()


def test_rerun_with_same_pack_is_a_noop(db, pack):
    first, _, _ = load_clean.load(db, pack)
    again, skips, wrote = load_clean.load(db, pack)
    assert not wrote and not skips and again == first


def test_rerun_with_different_data_is_refused(db, pack, tmp_path_factory):
    load_clean.load(db, pack)
    changed = mini_pack()
    changed["breed"].append({"breed_code": "shiba", "species": "DOG", "breed_name": "柴犬"})
    other = write_pack(tmp_path_factory.mktemp("other"), changed)
    with pytest.raises(load_clean.LoadError, match="--reset"):
        load_clean.load(db, other)


def test_unknown_reference_rolls_back_everything(db, tmp_path):
    bad = mini_pack()
    bad["product_breed"] = [{"rc_item_code": "A1", "breed_code": "no_such_breed"}]
    with pytest.raises(load_clean.LoadError, match="no_such_breed"):
        load_clean.load(db, write_pack(tmp_path, bad))
    assert one(db, "SELECT count(*) FROM product") == 0
    assert one(db, "SELECT count(*) FROM area") == 0


def test_overweight_guide_maps_to_pet_bcs_domain(db, tmp_path):
    # 資料包標成 OVERWEIGHT，資料庫與 pet_record.bcs 同為 OVER
    p = mini_pack()
    p["feeding_guide"].append({**guide("A1", 5, "", 60, raw="60 g"), "body_condition": "OVERWEIGHT"})
    load_clean.load(db, write_pack(tmp_path, p))
    assert db.execute("SELECT DISTINCT body_condition FROM feeding_guide ORDER BY 1").fetchall() == [
        ("IDEAL",), ("OVER",)]


def test_missing_pack_gives_clear_instructions(db, tmp_path):
    with pytest.raises(load_clean.LoadError) as exc:
        load_clean.load(db, tmp_path)
    assert "pipeline/data/clean" in str(exc.value) and "product.csv" in str(exc.value)


@pytest.mark.skipif(not (CLEAN_DIR / "product.csv").exists(), reason="本機沒有資料包（pipeline/data/clean）")
def test_real_pack_counts(db):
    """SPEC §5.2 的預期筆數（用真實資料包）。"""
    counts, skips, _ = load_clean.load(db, CLEAN_DIR)
    assert dict(counts) == {
        "area": 22, "shelter": 33, "sync_log": 1, "shelter_animal": 8726, "breed": 36, "condition": 26,
        "ingredient": 170, "ingredient_allergen": 42, "product": 106, "product_size": 95,
        "product_benefit": 360, "product_pair": 108, "product_breed": 29, "product_condition": 33,
        "product_ingredient": 1481, "product_package": 180, "feeding_guide": 1151,
    }
    assert skips["product_pair：搭配產品不在產品清單中（未載入）"] == 1
    assert skips["feeding_guide：區間由大到小，已交換後載入"] == 4
    # 2026-12-07 修正 pipeline/clean_rc.py 之後，3000 的月齡／預期成犬體重都解析到了：保護機制不再觸發
    # （修正前的資料包是 1,117 列、略過 34 列；見 docs/worklog/A6-fix.md）
    assert skips.get("feeding_guide：表頭是月齡或預期成犬體重，但沒有解析到對應欄位（未載入）", 0) == 0
