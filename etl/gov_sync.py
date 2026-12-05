"""政府「動物認領養」資料同步。

核心函式 run_sync() 同時給 CLI、後端排程與 Admin 手動同步使用。

流程：
  1. 取 advisory lock，避免兩個同步同時執行
  2. 寫入一筆 SYNC_LOG（RUNNING）並 commit，讓其他連線看得到進度
  3. 抓取（或讀取快照檔）-> 略過非犬貓 -> 逐筆驗證與正規化
     取得筆數 = 寫入 + 略過 + 異常（SYNC_LOG 的 CHECK 保證三者相加相等）
  4. 單一交易：upsert AREA -> SHELTER（不覆蓋 partner_status）-> SHELTER_ANIMAL
  5. 更新 SYNC_LOG（SUCCESS / PARTIAL / FAILED）

用法：
  python etl/gov_sync.py                      # 從政府 API 抓取，並存一份快照
  python etl/gov_sync.py --from-file X.json   # 從既有快照載入（可重現）
"""
import argparse
import datetime as dt
from collections import defaultdict

from common import RAW_DIR, SEED_DIR, connect, fetch, read_csv, read_json, write_json

API_URL = "https://data.moa.gov.tw/Service/OpenData/TransService.aspx?UnitId=QcbUEzN6E6DL"
PAGE_SIZE = 1000
SYNC_LOCK_KEY = 815001  # pg advisory lock 的固定鍵值

ANIMAL_COLUMNS = [
    "animal_id", "animal_subid", "shelter_id", "animal_place", "kind", "variety", "sex",
    "bodytype", "colour", "age", "sterilization", "bacterin", "foundplace", "title",
    "status", "remark", "open_date", "closed_date", "album_file", "source_updated_at",
]


class SyncInProgress(Exception):
    """已有另一個同步正在執行。"""


class RowError(ValueError):
    pass


# ------------------------------------------------------------------ 抓取

def fetch_all():
    """分頁抓取全部資料。"""
    rows, skip = [], 0
    while True:
        page = fetch(f"{API_URL}&$top={PAGE_SIZE}&$skip={skip}", timeout=120).json()
        rows += page
        if len(page) < PAGE_SIZE:
            return rows
        skip += PAGE_SIZE


# ------------------------------------------------------------------ 正規化

def _text(value, limit, *, required=False, field=""):
    s = (value or "").strip() if isinstance(value, str) else ("" if value is None else str(value))
    if not s:
        if required:
            raise RowError(f"缺少必要欄位 {field}")
        return None
    return s[:limit]


def _code(value, allowed, field, *, nullable=False):
    s = (value or "").strip().upper()
    if not s and nullable:
        return None
    if s not in allowed:
        raise RowError(f"{field} 值異常：{value!r}")
    return s


def _date(value, field):
    s = (value or "").strip().replace("/", "-")
    if not s:
        return None
    try:
        return dt.date.fromisoformat(s[:10])
    except ValueError:
        raise RowError(f"{field} 日期格式異常：{value!r}")


def normalize(raw):
    """把一筆 API 資料轉成 (area_id, shelter dict, animal dict)；不合格時拋 RowError。"""
    try:
        animal_id = int(raw["animal_id"])
        shelter_id = int(raw["animal_shelter_pkid"])
        area_id = int(raw["animal_area_pkid"])
    except (KeyError, TypeError, ValueError):
        raise RowError("animal_id / 收容所代碼 / 縣市代碼缺漏或非整數")

    # 來源異動時間：animal_update 常為空，依序退回建立時間與匯出日期
    updated = (
        _date(raw.get("animal_update"), "animal_update")
        or _date(raw.get("animal_createtime"), "animal_createtime")
        or _date(raw.get("cDate"), "cDate")
    )
    if updated is None:
        raise RowError("沒有任何可用的來源異動時間")

    album = (raw.get("album_file") or "").strip()
    animal = {
        "animal_id": animal_id,
        "animal_subid": _text(raw.get("animal_subid"), 30, required=True, field="animal_subid"),
        "shelter_id": shelter_id,
        "animal_place": _text(raw.get("animal_place"), 50),
        "kind": _text(raw.get("animal_kind"), 10, required=True, field="animal_kind"),
        "variety": _text(raw.get("animal_Variety"), 30),
        "sex": _code(raw.get("animal_sex"), {"M", "F", "N"}, "animal_sex"),
        "bodytype": _code(raw.get("animal_bodytype"), {"SMALL", "MEDIUM", "BIG"}, "animal_bodytype"),
        "colour": _text(raw.get("animal_colour"), 20),
        "age": _code(raw.get("animal_age"), {"CHILD", "ADULT"}, "animal_age", nullable=True),
        "sterilization": _code(raw.get("animal_sterilization"), {"T", "F", "N"}, "animal_sterilization"),
        "bacterin": _code(raw.get("animal_bacterin"), {"T", "F", "N"}, "animal_bacterin"),
        "foundplace": _text(raw.get("animal_foundplace"), 100),
        "title": _text(raw.get("animal_title"), 100),
        "status": _code(raw.get("animal_status"), {"NONE", "OPEN", "ADOPTED", "OTHER", "DEAD"}, "animal_status"),
        "remark": _text(raw.get("animal_remark"), 500),
        "open_date": _date(raw.get("animal_opendate"), "animal_opendate"),
        "closed_date": _date(raw.get("animal_closeddate"), "animal_closeddate"),
        "album_file": album if album and len(album) <= 255 else None,
        "source_updated_at": dt.datetime.combine(updated, dt.time(), dt.timezone(dt.timedelta(hours=8))),
    }
    shelter = {
        "shelter_id": shelter_id,
        "shelter_name": _text(raw.get("shelter_name"), 50, required=True, field="shelter_name"),
        "address": _text(raw.get("shelter_address"), 100),
        "tel": _text(raw.get("shelter_tel"), 30),
        "area_id": area_id,
    }
    return area_id, shelter, animal


SUPPORTED_KINDS = {"狗", "貓"}


def prepare(raw_rows):
    """驗證整批資料。

    回傳 (areas, shelters, animals, errors, skipped, warnings)：
      errors   每一筆缺漏或格式異常的資料（不寫入）
      skipped  非犬貓的筆數（本平台只收錄犬貓，不寫入）
      warnings 不影響寫入、但需要管理者注意的情況（例如收容所出現在多個縣市）
    """
    area_names = {r["area_id"]: r["area_name"] for r in read_csv(SEED_DIR / "area.csv")}
    areas, shelters, animals, errors, warnings = {}, {}, {}, [], []
    skipped = 0
    shelter_areas = defaultdict(set)

    for raw in raw_rows:
        if (raw.get("animal_kind") or "").strip() not in SUPPORTED_KINDS:
            skipped += 1
            continue
        try:
            area_id, shelter, animal = normalize(raw)
            if animal["animal_id"] in animals:
                raise RowError("animal_id 在同一批資料中重複出現")
        except RowError as exc:
            errors.append(f"animal_id={raw.get('animal_id')}: {exc}")
            continue
        shelter_areas[shelter["shelter_id"]].add(area_id)
        areas[area_id] = area_names.get(str(area_id), f"未知縣市{area_id}")[:10]
        shelters.setdefault(shelter["shelter_id"], shelter)
        animals[animal["animal_id"]] = animal

    # 計劃書的假設：每個收容所只屬於一個縣市（GROUP BY 收容所 HAVING count(DISTINCT 縣市) > 1）
    for shelter_id, ids in shelter_areas.items():
        if len(ids) > 1:
            warnings.append(f"shelter_id={shelter_id} 出現在多個縣市 {sorted(ids)}，採用第一筆")
    return areas, shelters, list(animals.values()), errors, skipped, warnings


# ------------------------------------------------------------------ 寫入

UPSERT_AREA = """
INSERT INTO area (area_id, area_name) VALUES (%s, %s)
ON CONFLICT (area_id) DO UPDATE SET area_name = EXCLUDED.area_name
"""

# 只更新來自政府資料的欄位；partner_status 屬於本平台，不可被同步覆蓋
UPSERT_SHELTER = """
INSERT INTO shelter (shelter_id, shelter_name, address, tel, area_id)
VALUES (%(shelter_id)s, %(shelter_name)s, %(address)s, %(tel)s, %(area_id)s)
ON CONFLICT (shelter_id) DO UPDATE
   SET shelter_name = EXCLUDED.shelter_name,
       address      = EXCLUDED.address,
       tel          = EXCLUDED.tel,
       area_id      = EXCLUDED.area_id
"""

CREATE_STAGE = """
CREATE TEMP TABLE stg_animal (LIKE shelter_animal INCLUDING DEFAULTS) ON COMMIT DROP
"""

# 來源資料較新（或同一天）才覆蓋，並記錄是哪一次同步寫入
UPSERT_ANIMAL = """
INSERT INTO shelter_animal
SELECT * FROM stg_animal
ON CONFLICT (animal_id) DO UPDATE
   SET animal_subid = EXCLUDED.animal_subid,   shelter_id   = EXCLUDED.shelter_id,
       animal_place = EXCLUDED.animal_place,   kind         = EXCLUDED.kind,
       variety      = EXCLUDED.variety,        sex          = EXCLUDED.sex,
       bodytype     = EXCLUDED.bodytype,       colour       = EXCLUDED.colour,
       age          = EXCLUDED.age,            sterilization = EXCLUDED.sterilization,
       bacterin     = EXCLUDED.bacterin,       foundplace   = EXCLUDED.foundplace,
       title        = EXCLUDED.title,          status       = EXCLUDED.status,
       remark       = EXCLUDED.remark,         open_date    = EXCLUDED.open_date,
       closed_date  = EXCLUDED.closed_date,    album_file   = EXCLUDED.album_file,
       source_updated_at = EXCLUDED.source_updated_at,
       last_sync_id      = EXCLUDED.last_sync_id
 WHERE EXCLUDED.source_updated_at >= shelter_animal.source_updated_at
"""

# 政府 API 只列出目前公告中的動物；這次完整抓取中已消失、原本仍為 OPEN 的
# 動物改為 NONE（未公告），避免前台繼續顯示為可認養
MARK_UNLISTED = """
UPDATE shelter_animal a
   SET status = 'NONE', last_sync_id = %(sync_id)s
 WHERE a.status = 'OPEN'
   AND NOT EXISTS (SELECT 1 FROM stg_animal s WHERE s.animal_id = a.animal_id)
"""


def _write(conn, sync_id, areas, shelters, animals, *, mark_unlisted):
    with conn.transaction():
        cur = conn.cursor()
        cur.executemany(UPSERT_AREA, sorted(areas.items()))
        cur.executemany(UPSERT_SHELTER, list(shelters.values()))
        cur.execute(CREATE_STAGE)
        cols = ANIMAL_COLUMNS + ["last_sync_id"]
        with cur.copy(f"COPY stg_animal ({', '.join(cols)}) FROM STDIN") as copy:
            for a in animals:
                copy.write_row([a[c] for c in ANIMAL_COLUMNS] + [sync_id])
        cur.execute(UPSERT_ANIMAL)
        if mark_unlisted:
            cur.execute(MARK_UNLISTED, {"sync_id": sync_id})


def run_sync(conn, *, triggered_by=None, raw_rows=None, mark_unlisted=True, on_started=None):
    """執行一次同步並回傳 sync_id。conn 必須是 autocommit 連線。

    raw_rows 為 None 時從政府 API 抓取；給定時（例如快照檔）直接使用。
    on_started(sync_id)：取得鎖並寫入 RUNNING 紀錄後呼叫，讓呼叫端不必等整個同步結束。
    """
    assert conn.autocommit, "run_sync 需要 autocommit 連線，交易邊界由本函式控制"
    if not conn.execute("SELECT pg_try_advisory_lock(%s)", (SYNC_LOCK_KEY,)).fetchone()[0]:
        raise SyncInProgress("已有同步正在執行")
    try:
        sync_id = conn.execute(
            "INSERT INTO sync_log (triggered_by, status) VALUES (%s, 'RUNNING') RETURNING sync_id",
            (triggered_by,),
        ).fetchone()[0]
        if on_started:
            on_started(sync_id)
        try:
            if raw_rows is None:
                raw_rows = fetch_all()
            areas, shelters, animals, errors, skipped, warnings = prepare(raw_rows)
            _write(conn, sync_id, areas, shelters, animals, mark_unlisted=mark_unlisted and bool(animals))
            status = "PARTIAL" if errors or warnings else "SUCCESS"
            lines = warnings + errors[:50]
            if len(errors) > 50:
                lines.append(f"…另有 {len(errors) - 50} 筆異常")
            conn.execute(
                "UPDATE sync_log SET finished_at = now(), status = %s, rows_fetched = %s,"
                " rows_upserted = %s, rows_skipped = %s, error_count = %s, error_message = %s"
                " WHERE sync_id = %s",
                (status, len(raw_rows), len(animals), skipped, len(errors), "\n".join(lines) or None, sync_id),
            )
        except Exception as exc:
            # 整批失敗：沒有任何資料寫入，筆數維持 0（取得 = 寫入 + 略過 + 異常 仍成立）
            conn.execute(
                "UPDATE sync_log SET finished_at = now(), status = 'FAILED',"
                " error_message = %s WHERE sync_id = %s",
                (f"{type(exc).__name__}: {exc}"[:2000], sync_id),
            )
            raise
        return sync_id
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (SYNC_LOCK_KEY,))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-file", help="從快照 JSON 載入，不呼叫 API")
    ap.add_argument("--no-snapshot", action="store_true", help="抓取後不另存快照")
    args = ap.parse_args()

    if args.from_file:
        raw_rows = read_json(args.from_file)
    else:
        raw_rows = fetch_all()
        if not args.no_snapshot:
            path = RAW_DIR / "gov" / f"animals_{dt.date.today():%Y%m%d}.json"
            write_json(path, raw_rows)
            print(f"快照已存：{path}")

    with connect(autocommit=True) as conn:
        sync_id = run_sync(conn, raw_rows=raw_rows)
        row = conn.execute(
            "SELECT status, rows_fetched, rows_upserted, rows_skipped, error_count FROM sync_log WHERE sync_id = %s",
            (sync_id,),
        ).fetchone()
        print(f"sync_id={sync_id} status={row[0]} fetched={row[1]} upserted={row[2]} skipped={row[3]} errors={row[4]}")


if __name__ == "__main__":
    main()
