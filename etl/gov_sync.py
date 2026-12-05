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
from collections import Counter, defaultdict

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
#
# 規則與 pipeline/clean_shelter.py 一致（初次載入用管線的輸出，之後的同步用這裡），
# backend/tests/test_gov_sync.py::test_parity_with_pipeline 會用同一份原始資料比對兩者的結果。
#   - 只收犬貓；缺 animal_id／animal_subid／收容所代碼的資料列為異常
#   - 性別、絕育、疫苗：空白或不在值域 -> 'N'（未知）；年齡：空白或不在值域 -> NULL
#   - 體型、狀態：資料庫不允許未知值，不在值域時列為異常
#   - animal_closeddate 的 2999-12-31 是「沒有結束日」的占位值 -> NULL
#   - 來源異動時間：animal_update -> animal_createtime -> animal_opendate（不使用 cDate，它是匯出時間）
#   - 同一批資料中重複的 animal_id 保留來源異動時間較新者（相同時保留後出現者），其餘列為異常
#   - 收容所名稱／地址／電話／縣市取該收容所所有資料列中出現最多次的值

TAIPEI = dt.timezone(dt.timedelta(hours=8))
_UNKNOWN_AS_N = {"sex", "sterilization", "bacterin"}
_DOMAINS = {
    "sex": {"M", "F", "N"},
    "bodytype": {"SMALL", "MEDIUM", "BIG"},
    "age": {"CHILD", "ADULT"},
    "sterilization": {"T", "F", "N"},
    "bacterin": {"T", "F", "N"},
    "status": {"NONE", "OPEN", "ADOPTED", "OTHER", "DEAD"},
}
_DOMAIN_SOURCE = {
    "sex": "animal_sex", "bodytype": "animal_bodytype", "age": "animal_age",
    "sterilization": "animal_sterilization", "bacterin": "animal_bacterin", "status": "animal_status",
}
_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S")


def _s(value):
    return ("" if value is None else str(value)).strip()


def _text(value, limit, *, required=False, field=""):
    s = _s(value)
    if not s:
        if required:
            raise RowError(f"缺少必要欄位 {field}")
        return None
    return s[:limit]


def _datetime(value):
    """解析來源的日期時間（臺灣時間）；空白或無法解析時回傳 None。"""
    s = _s(value)
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(s[:19], fmt).replace(tzinfo=TAIPEI)
        except ValueError:
            continue
    return None


def normalize(raw, notes=None):
    """把一筆 API 資料轉成 (area_id, shelter dict, animal dict)；不合格時拋 RowError。

    area_id 可能是 None（該列沒有縣市代碼，改由同一收容所的其他資料列決定）。
    notes（Counter）收集不影響寫入的修正，例如「性別空白，視為未知」。
    """
    notes = notes if notes is not None else Counter()
    if not _s(raw.get("animal_id")) or not _s(raw.get("animal_subid")) or not _s(raw.get("animal_shelter_pkid")):
        raise RowError("缺少 animal_id／animal_subid／animal_shelter_pkid")
    try:
        animal_id = int(_s(raw.get("animal_id")))
        shelter_id = int(_s(raw.get("animal_shelter_pkid")))
        area_id = int(_s(raw.get("animal_area_pkid"))) if _s(raw.get("animal_area_pkid")) else None
    except ValueError:
        raise RowError("animal_id／收容所代碼／縣市代碼不是整數")

    codes = {}
    for col, key in _DOMAIN_SOURCE.items():
        v = _s(raw.get(key)).upper()
        if v not in _DOMAINS[col]:
            if col in ("bodytype", "status"):
                raise RowError(f"{key} 值異常：{raw.get(key)!r}")
            notes[f"{col} {'不在值域' if v else '空白'}，視為未知"] += 1
            v = "N" if col in _UNKNOWN_AS_N else None
        codes[col] = v

    open_dt, closed_dt = _datetime(raw.get("animal_opendate")), _datetime(raw.get("animal_closeddate"))
    if closed_dt and closed_dt.year == 2999:
        closed_dt = None
    updated = _datetime(raw.get("animal_update"))
    if updated is None:
        for key, value in (("animal_createtime", raw.get("animal_createtime")), ("animal_opendate", open_dt)):
            updated = value if isinstance(value, dt.datetime) else _datetime(value)
            if updated:
                notes[f"animal_update 空白，改用 {key}"] += 1
                break
    if updated is None:
        raise RowError("沒有任何可用的來源異動時間")

    album = _s(raw.get("album_file"))
    animal = {
        "animal_id": animal_id,
        "animal_subid": _text(raw.get("animal_subid"), 30, required=True, field="animal_subid"),
        "shelter_id": shelter_id,
        "animal_place": _text(raw.get("animal_place"), 50),
        "kind": _text(raw.get("animal_kind"), 10, required=True, field="animal_kind"),
        "variety": _text(raw.get("animal_Variety"), 30),
        "colour": _text(raw.get("animal_colour"), 20),
        "foundplace": _text(raw.get("animal_foundplace"), 100),
        "title": _text(raw.get("animal_title"), 100),
        "remark": _text(raw.get("animal_remark"), 500),
        "open_date": open_dt.date() if open_dt else None,
        "closed_date": closed_dt.date() if closed_dt else None,
        "album_file": album if album and len(album) <= 255 else None,
        "source_updated_at": updated,
        **codes,
    }
    shelter = {
        "shelter_id": shelter_id,
        "shelter_name": _text(raw.get("shelter_name"), 50),
        "address": _text(raw.get("shelter_address"), 100),
        "tel": _text(raw.get("shelter_tel"), 30),
        "area_id": area_id,
    }
    return area_id, shelter, animal


SUPPORTED_KINDS = {"狗", "貓"}


def _most_common(counter):
    return counter.most_common(1)[0][0] if counter else None


def prepare(raw_rows):
    """驗證整批資料。

    回傳 (areas, shelters, animals, errors, skipped, warnings, notes)：
      errors   每一筆缺漏或格式異常的資料（不寫入；重複的 animal_id 也算一筆）
      skipped  非犬貓的筆數（本平台只收錄犬貓，不寫入）
      warnings 不影響寫入、但需要管理者注意的情況（例如收容所出現在多個縣市）
      notes    依規則自動修正的筆數（例如來源異動時間空白），只做紀錄
    """
    area_names = {int(r["area_id"]): r["area_name"] for r in read_csv(SEED_DIR / "area.csv")}
    animals, errors, warnings, notes = {}, [], [], Counter()
    skipped = 0
    fields = defaultdict(lambda: defaultdict(Counter))  # shelter_id -> 欄位 -> 值出現次數

    for raw in raw_rows:
        if _s(raw.get("animal_kind")) not in SUPPORTED_KINDS:
            skipped += 1
            continue
        try:
            _, shelter, animal = normalize(raw, notes)
        except RowError as exc:
            errors.append(f"animal_id={raw.get('animal_id')}: {exc}")
            continue
        for key in ("shelter_name", "address", "tel", "area_id"):
            if shelter[key] is not None:
                fields[shelter["shelter_id"]][key][shelter[key]] += 1
        prev = animals.get(animal["animal_id"])
        if prev is not None:
            errors.append(f"animal_id={animal['animal_id']}: 同一批資料中重複出現，保留來源異動時間較新者")
            if animal["source_updated_at"] < prev["source_updated_at"]:
                continue
        animals[animal["animal_id"]] = animal

    shelters, areas = {}, {}
    for shelter_id, d in fields.items():
        if len(d["area_id"]) > 1:
            warnings.append(f"shelter_id={shelter_id} 出現在多個縣市 {sorted(d['area_id'])}，採用出現最多次者")
        shelters[shelter_id] = {"shelter_id": shelter_id, **{k: _most_common(d[k]) for k in
                                ("shelter_name", "address", "tel", "area_id")}}
    # 收容所必須有名稱與縣市，否則其動物無法寫入
    for shelter_id, sh in list(shelters.items()):
        if sh["shelter_name"] is None or sh["area_id"] is None:
            del shelters[shelter_id]
            for aid in [a for a, x in animals.items() if x["shelter_id"] == shelter_id]:
                del animals[aid]
                errors.append(f"animal_id={aid}: 收容所 {shelter_id} 缺少名稱或縣市代碼")
        else:
            areas[sh["area_id"]] = area_names.get(sh["area_id"], f"未知縣市{sh['area_id']}")[:10]
    return areas, shelters, list(animals.values()), errors, skipped, warnings, notes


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
            areas, shelters, animals, errors, skipped, warnings, notes = prepare(raw_rows)
            _write(conn, sync_id, areas, shelters, animals, mark_unlisted=mark_unlisted and bool(animals))
            status = "PARTIAL" if errors or warnings else "SUCCESS"
            lines = warnings + errors[:50]
            if len(errors) > 50:
                lines.append(f"…另有 {len(errors) - 50} 筆異常")
            lines += [f"{k}×{v}" for k, v in notes.items()]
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
