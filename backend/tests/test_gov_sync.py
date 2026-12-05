"""WP2：政府資料同步（etl/gov_sync.py）的測試，使用假資料，不呼叫外部 API。

正規化規則與資料管線 pipeline/clean_shelter.py 一致（test_parity_with_pipeline 驗證）。
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "etl"))

import gov_sync  # noqa: E402
from conftest import TEST_DATABASE_URL, one  # noqa: E402


def raw(animal_id, **over):
    row = {
        "animal_id": animal_id, "animal_subid": f"S{animal_id}", "animal_area_pkid": 2,
        "animal_shelter_pkid": 49, "animal_place": "臺北市動物之家", "animal_kind": "狗",
        "animal_Variety": "混種犬      ", "animal_sex": "M", "animal_bodytype": "MEDIUM",
        "animal_colour": "黑色", "animal_age": "ADULT", "animal_sterilization": "T",
        "animal_bacterin": "F", "animal_foundplace": "", "animal_title": "",
        "animal_status": "OPEN", "animal_remark": "", "animal_caption": "",
        "animal_opendate": "2026-10-28", "animal_closeddate": "2999-12-31",
        "animal_update": "2026/11/16", "animal_createtime": "2026/10/28",
        "shelter_name": "臺北市動物之家", "album_file": "", "album_update": "",
        "cDate": "2026/11/16", "shelter_address": "臺北市內湖區潭美街852號",
        "shelter_tel": "02-87913254",
    }
    row.update(over)
    return row


@pytest.fixture
def db(_schema):
    """autocommit 連線；測試後清空同步相關資料表。"""
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        yield c
        c.execute("TRUNCATE shelter_animal, sync_log, shelter, area CASCADE")


# ---------------------------------------------------------------- normalize

def test_normalize_trims_and_maps_fields():
    area_id, shelter, animal = gov_sync.normalize(raw(1))
    assert area_id == 2 and shelter["shelter_id"] == 49
    assert animal["variety"] == "混種犬"            # 去除尾端空白
    assert animal["foundplace"] is None             # 空字串 -> NULL
    assert animal["open_date"].isoformat() == "2026-10-28"
    assert animal["closed_date"] is None             # 2999-12-31 表示尚未結案
    assert animal["source_updated_at"].isoformat() == "2026-11-16T00:00:00+08:00"   # 臺灣時間


def test_normalize_falls_back_when_update_time_missing():
    _, _, animal = gov_sync.normalize(raw(1, animal_update=""))
    assert animal["source_updated_at"].date().isoformat() == "2026-10-28"
    notes = gov_sync.Counter()
    _, _, animal = gov_sync.normalize(raw(1, animal_update="", animal_createtime="", animal_opendate="2026/10/01"),
                                      notes)
    assert animal["source_updated_at"].date().isoformat() == "2026-10-01"
    assert notes == {"animal_update 空白，改用 animal_opendate": 1}


def test_normalize_never_uses_export_date():
    """cDate 是匯出時間，不能當來源異動時間。"""
    with pytest.raises(gov_sync.RowError):
        gov_sync.normalize(raw(1, animal_update="", animal_createtime="", animal_opendate=""))


@pytest.mark.parametrize("field,value,col,expected", [
    ("animal_sex", "X", "sex", "N"), ("animal_sex", "", "sex", "N"),
    ("animal_sterilization", "?", "sterilization", "N"), ("animal_bacterin", "", "bacterin", "N"),
    ("animal_age", "OLD", "age", None),
])
def test_normalize_unknown_codes_become_unknown(field, value, col, expected):
    notes = gov_sync.Counter()
    assert gov_sync.normalize(raw(1, **{field: value}), notes)[2][col] == expected
    assert sum(notes.values()) == 1


def test_normalize_bad_date_is_null():
    assert gov_sync.normalize(raw(1, animal_opendate="115/10/28x"))[2]["open_date"] is None


def test_normalize_empty_age_is_null():
    assert gov_sync.normalize(raw(1, animal_age=""))[2]["age"] is None


@pytest.mark.parametrize("field,value", [
    ("animal_bodytype", "HUGE"), ("animal_status", "LOST"), ("animal_subid", ""),
    ("animal_kind", ""), ("animal_id", "abc"), ("animal_shelter_pkid", ""),
])
def test_normalize_rejects_bad_rows(field, value):
    with pytest.raises(gov_sync.RowError):
        gov_sync.normalize({**raw(1), field: value})


# ---------------------------------------------------------------- run_sync

def test_sync_inserts_and_logs(db):
    sync_id = gov_sync.run_sync(db, raw_rows=[raw(1), raw(2, animal_shelter_pkid=50,
                                                         animal_area_pkid=3,
                                                         shelter_name="板橋動物之家")])
    assert one(db, "SELECT count(*) FROM shelter_animal") == 2
    assert one(db, "SELECT count(*) FROM shelter") == 2
    assert one(db, "SELECT area_name FROM area WHERE area_id = 3") == "新北市"
    log = db.execute(
        "SELECT status, rows_fetched, rows_upserted, error_count, triggered_by, finished_at"
        " FROM sync_log WHERE sync_id = %s", (sync_id,)).fetchone()
    assert log[:5] == ("SUCCESS", 2, 2, 0, None) and log[5] is not None
    assert one(db, "SELECT DISTINCT last_sync_id FROM shelter_animal") == sync_id


def test_sync_is_idempotent_and_updates_changed_rows(db):
    gov_sync.run_sync(db, raw_rows=[raw(1)])
    second = gov_sync.run_sync(db, raw_rows=[raw(1, animal_colour="白色")])
    assert one(db, "SELECT count(*) FROM shelter_animal") == 1
    assert db.execute("SELECT colour, last_sync_id FROM shelter_animal").fetchone() == ("白色", second)


def test_sync_does_not_overwrite_with_older_source(db):
    gov_sync.run_sync(db, raw_rows=[raw(1)])
    gov_sync.run_sync(db, raw_rows=[raw(1, animal_colour="舊資料", animal_update="2026/11/01")])
    assert one(db, "SELECT colour FROM shelter_animal") == "黑色"


def test_sync_keeps_partner_status(db):
    gov_sync.run_sync(db, raw_rows=[raw(1)])
    db.execute("UPDATE shelter SET partner_status = 'APPROVED' WHERE shelter_id = 49")
    gov_sync.run_sync(db, raw_rows=[raw(1, shelter_tel="02-00000000")])
    assert db.execute("SELECT partner_status, tel FROM shelter").fetchone() == ("APPROVED", "02-00000000")


def test_sync_marks_delisted_animals(db):
    gov_sync.run_sync(db, raw_rows=[raw(1), raw(2)])
    gov_sync.run_sync(db, raw_rows=[raw(1)])
    assert one(db, "SELECT status FROM shelter_animal WHERE animal_id = 2") == "NONE"
    assert one(db, "SELECT status FROM shelter_animal WHERE animal_id = 1") == "OPEN"


def test_sync_skips_non_dog_cat_and_balances_counts(db):
    sync_id = gov_sync.run_sync(db, raw_rows=[raw(1), raw(2, animal_kind="貓"), raw(3, animal_kind="鳥"),
                                              raw(4, animal_kind="其他"), raw(5, animal_bodytype="HUGE")])
    assert db.execute("SELECT rows_fetched, rows_upserted, rows_skipped, error_count FROM sync_log"
                      " WHERE sync_id = %s", (sync_id,)).fetchone() == (5, 2, 2, 1)
    assert one(db, "SELECT count(*) FROM shelter_animal") == 2


def test_duplicate_animal_in_batch_is_an_error(db):
    """同一批出現兩次：保留來源時間較新者（相同時取後者），並記一筆錯誤。"""
    sync_id = gov_sync.run_sync(db, raw_rows=[raw(1), raw(1, animal_colour="白色")])
    assert db.execute("SELECT rows_fetched, rows_upserted, error_count FROM sync_log WHERE sync_id = %s",
                      (sync_id,)).fetchone() == (2, 1, 1)
    assert one(db, "SELECT colour FROM shelter_animal") == "白色"
    gov_sync.run_sync(db, raw_rows=[raw(2, animal_update="2026/11/20"), raw(2, animal_colour="舊", animal_update="2026/11/01")])
    assert one(db, "SELECT colour FROM shelter_animal WHERE animal_id = 2") == "黑色"


def test_unknown_sex_is_kept_and_noted(db):
    sync_id = gov_sync.run_sync(db, raw_rows=[raw(1, animal_sex="X")])
    log = db.execute("SELECT status, error_count, error_message FROM sync_log WHERE sync_id = %s",
                     (sync_id,)).fetchone()
    assert log[:2] == ("SUCCESS", 0) and "sex 不在值域，視為未知×1" in log[2]
    assert one(db, "SELECT sex FROM shelter_animal") == "N"


def test_sync_partial_when_some_rows_invalid(db):
    sync_id = gov_sync.run_sync(db, raw_rows=[raw(1), raw(2, animal_status="LOST")])
    log = db.execute("SELECT status, rows_fetched, rows_upserted, error_count, error_message"
                     " FROM sync_log WHERE sync_id = %s", (sync_id,)).fetchone()
    assert log[:4] == ("PARTIAL", 2, 1, 1) and "animal_id=2" in log[4]


def test_sync_records_shelter_in_multiple_areas(db):
    sync_id = gov_sync.run_sync(db, raw_rows=[raw(1), raw(2, animal_area_pkid=3)])
    assert "多個縣市" in one(db, "SELECT error_message FROM sync_log WHERE sync_id = %s", (sync_id,))
    assert one(db, "SELECT area_id FROM shelter WHERE shelter_id = 49") == 2


def test_sync_failure_is_logged(db, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("網路中斷")
    monkeypatch.setattr(gov_sync, "fetch_all", boom)
    with pytest.raises(RuntimeError):
        gov_sync.run_sync(db)
    assert db.execute("SELECT status, error_message FROM sync_log").fetchone() == (
        "FAILED", "RuntimeError: 網路中斷")


def test_concurrent_sync_is_rejected(db):
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as other:
        other.execute("SELECT pg_advisory_lock(%s)", (gov_sync.SYNC_LOCK_KEY,))
        with pytest.raises(gov_sync.SyncInProgress):
            gov_sync.run_sync(db, raw_rows=[raw(1)])
        other.execute("SELECT pg_advisory_unlock(%s)", (gov_sync.SYNC_LOCK_KEY,))
    # 鎖釋放後即可執行
    gov_sync.run_sync(db, raw_rows=[raw(1)])
    assert one(db, "SELECT count(*) FROM sync_log") == 1


# ---------------------------------------------------------------- 與資料管線一致

RAW_SHELTER = Path(__file__).resolve().parents[2] / "pipeline" / "data" / "raw" / "shelter"
CLEAN_ANIMALS = RAW_SHELTER.parents[1] / "clean" / "shelter_animal.csv"


@pytest.mark.skipif(not (RAW_SHELTER.is_dir() and CLEAN_ANIMALS.exists()),
                    reason="本機沒有資料包（pipeline/data/raw/shelter、pipeline/data/clean）")
def test_parity_with_pipeline():
    """用管線的同一份原始快照跑 prepare()，結果須與 clean/shelter_animal.csv 逐欄相同。"""
    files = sorted(RAW_SHELTER.glob("page_*.json"))
    rows = []
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        rows.extend(data)
    _, _, animals, errors, _, _, _ = gov_sync.prepare(rows)
    with open(CLEAN_ANIMALS, encoding="utf-8-sig", newline="") as f:
        expected = {int(r["animal_id"]): r for r in csv.DictReader(f)}
    assert not errors
    assert {a["animal_id"] for a in animals} == set(expected)

    def text(v):
        if v is None:
            return ""
        if hasattr(v, "hour"):
            return v.strftime("%Y-%m-%d %H:%M:%S")
        if hasattr(v, "isoformat"):
            return v.isoformat()
        return str(v)

    diffs = []
    for a in animals:
        e = expected[a["animal_id"]]
        for col in ("animal_subid", "shelter_id", "kind", "variety", "sex", "bodytype", "colour", "age",
                    "sterilization", "bacterin", "status", "source_updated_at"):
            want = e[col]
            got = text(a[col])
            if col == "source_updated_at":
                want = want[:19]
            if got != want:
                diffs.append((a["animal_id"], col, got, want))
    assert diffs[:5] == []
