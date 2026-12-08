"""把資料管線的輸出（pipeline/data/clean/*.csv）載入 30 張表。

用法：
  python etl/load_clean.py                 # 資料庫須已套用 db/ddl 且沒有資料
  python etl/load_clean.py --reset         # 先清空並重新套用 db/ddl，再載入
  python etl/load_clean.py --clean-dir D   # 指定資料包目錄（預設 pipeline/data/clean）

規則（docs/SPEC.md §5.2–5.4）：
  - 整個載入是單一交易；任何對照失敗（例如產品代碼找不到）就整批 rollback 並以非 0 結束
  - 可重複執行：資料庫已是同一份資料時不做任何事；已有其他資料時拒絕執行（請加 --reset）
  - 自然鍵換成代理鍵：rc_item_code、ingredient_name、breed_code、condition_code
  - 已知的資料陷阱：
      product_mixfeed 指向不在產品清單中的夥伴產品 -> 略過並計數
      feeding_guide 只載入 parse_status = OK；份量欄位與 feed_mode 不一致者略過並計數；
      區間寫成由大到小者交換 min/max（原文留在 source_text）；內容完全重複的列略過並計數
      產品名稱尾端空白 -> 去除
  - 來源的日期時間視為臺灣時間
"""
import argparse
import sys
from collections import Counter, OrderedDict

from common import CLEAN_DIR, connect, read_csv

PACK_FILES = [  # Royal Canin 衍生資料，來自資料包，不在版控中
    "ingredient", "ingredient_allergen", "product", "product_size", "product_benefit",
    "product_mixfeed", "product_breed", "product_condition", "product_ingredient",
    "product_package", "feeding_guide",
]
BASE_FILES = ["area", "shelter", "sync_log", "shelter_animal", "breed", "condition"]

# 載入的資料表（依 FK 相依順序）；冪等檢查時用來判斷資料庫是否已有資料
TABLES = [
    "area", "shelter", "sync_log", "shelter_animal", "breed", "condition", "ingredient",
    "ingredient_allergen", "product", "product_size", "product_benefit", "product_pair",
    "product_breed", "product_condition", "product_ingredient", "product_package", "feeding_guide",
]


class LoadError(Exception):
    """資料包缺漏或內容無法對照；整批不寫入。"""


# ------------------------------------------------------------------ 欄位轉換

def nz(v):
    v = (v or "").strip()
    return v or None


def num(v):
    v = nz(v)
    return None if v is None else float(v)


def integer(v):
    v = nz(v)
    return None if v is None else int(float(v))


def boolean(v):
    return (v or "").strip().upper() in ("TRUE", "T", "Y", "1")


def day(v):
    """'2017-11-22 00:00:00' -> '2017-11-22'。"""
    v = nz(v)
    return None if v is None else v[:10]


def lookup(mapping, key, what):
    try:
        return mapping[key]
    except KeyError:
        raise LoadError(f"{what} 找不到：{key!r}") from None


# ------------------------------------------------------------------ 讀檔

def check_pack(clean_dir):
    missing = [f"{n}.csv" for n in BASE_FILES + PACK_FILES if not (clean_dir / f"{n}.csv").exists()]
    if missing:
        raise LoadError(
            f"找不到資料包檔案（{clean_dir}）：{', '.join(missing)}\n"
            "Royal Canin 衍生資料不在 GitHub 上。請從雲端資料夾下載 data 資料夾（連結見 README「取得資料包」），放到 pipeline/ "
            "讓檔案位於 pipeline/data/clean/（見 README「取得資料包」），或用 --clean-dir 指定位置。"
        )


def read_pack(clean_dir):
    check_pack(clean_dir)
    return {n: read_csv(clean_dir / f"{n}.csv") for n in BASE_FILES + PACK_FILES}


# ------------------------------------------------------------------ 餵食指南

# 資料包的體態標記 → 與 pet_record.bcs 相同的值域（評語：同義欄位應同值域）
BODY_CONDITION = {"OVERWEIGHT": "OVER", "IDEAL": "IDEAL", "NA": "NA"}

GUIDE_COLUMNS = [
    "product_id", "guide_no", "feed_mode", "body_condition", "activity_level",
    "body_weight_kg_min", "body_weight_kg_max", "expected_adult_weight_kg_min",
    "expected_adult_weight_kg_max", "age_month_min", "age_month_max",
    "dry_g_min", "dry_g_max", "wet_pouch", "source_text",
]


def _header_not_parsed(r):
    """表頭寫的是月齡或預期成犬體重，對應欄位卻是空的：資料包把維度放錯欄（例：3000 的「幼犬幾個月/公斤」表，
    月齡被當成體重、預期成犬體重沒有解析）。這種列若載入，引擎會把月齡當體重查表，所以不載入。
    源頭在 pipeline/clean_rc.py 的 parse_guides，說明見 docs/worklog/A6-fix.md；資料包修正後這些列會自動通過。"""
    header = f"{r['table_title']} {r['row_key_raw']} {r['col_key_raw']}"
    no_age = not nz(r["age_month_min"]) and not nz(r["age_month_max"])
    no_expected = not nz(r["expected_adult_weight_kg_min"]) and not nz(r["expected_adult_weight_kg_max"])
    return (("幾個月" in header or "月齡" in header) and no_age) or ("預期" in header and no_expected)


def guide_rows(rows, product_ids, skips):
    """篩選與整理餵食指南；回傳可直接寫入的資料列（guide_no 依 CSV 順序從 1 編號）。"""
    out, seen, seq = [], set(), Counter()
    for r in rows:
        if r["parse_status"] != "OK":
            skips[f"feeding_guide：{r['parse_status']}（未載入）"] += 1
            continue
        mode = r["feed_mode"]
        dry, dry_max, wet = num(r["dry_g_min"]), num(r["dry_g_max"]), num(r["wet_pouch"])
        portion_ok = {
            "DRY_ONLY": dry is not None and wet is None,
            "WET_ONLY": wet is not None and dry is None,
            "MIXED": dry is not None and wet is not None,
        }.get(mode, False)
        if not portion_ok:
            skips["feeding_guide：OK 但份量欄位與 feed_mode 不一致（未載入）"] += 1
            continue
        if _header_not_parsed(r):
            skips["feeding_guide：表頭是月齡或預期成犬體重，但沒有解析到對應欄位（未載入）"] += 1
            continue
        if dry is not None and dry_max is not None and dry_max < dry:
            dry, dry_max = dry_max, dry
            skips["feeding_guide：區間由大到小，已交換後載入"] += 1
        pid = lookup(product_ids, r["rc_item_code"], "feeding_guide 的產品代碼")
        dims = (
            pid, mode, BODY_CONDITION.get(r["body_condition"] or "NA", r["body_condition"]), r["activity_level"] or "NA",
            num(r["body_weight_kg_min"]), num(r["body_weight_kg_max"]),
            num(r["expected_adult_weight_kg_min"]), num(r["expected_adult_weight_kg_max"]),
            num(r["age_month_min"]), num(r["age_month_max"]), dry, dry_max, wet,
        )
        # 表格沒有 UNIQUE（NULL 代表「不適用」，UNIQUE 對 NULL 無效），重複由載入程式檢查
        if dims in seen:
            skips["feeding_guide：內容完全重複（未載入）"] += 1
            continue
        seen.add(dims)
        seq[pid] += 1
        source = (nz(r["cell_raw"]) or "") + (f" ({r['cup_text'].strip()})" if nz(r["cup_text"]) else "")
        out.append((pid, seq[pid], *dims[1:], source[:60] or None))
    return out


# ------------------------------------------------------------------ 寫入

def _copy(cur, table, cols, rows):
    with cur.copy(f"COPY {table} ({', '.join(cols)}) FROM STDIN") as cp:
        for row in rows:
            cp.write_row(row)
    return len(rows)


def _idmap(cur, table, key, idcol):
    return dict(cur.execute(f"SELECT {key}, {idcol} FROM {table}").fetchall())


def _counts(cur):
    return OrderedDict((t, cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0]) for t in TABLES)


def _write(cur, d, skips):
    n = OrderedDict()
    n["area"] = _copy(cur, "area", ["area_id", "area_name"],
                      [(int(r["area_id"]), r["area_name"]) for r in d["area"]])
    n["shelter"] = _copy(cur, "shelter", ["shelter_id", "shelter_name", "address", "tel", "area_id", "partner_status"], [
        (int(r["shelter_id"]), r["shelter_name"], nz(r["address"]), nz(r["tel"]), int(r["area_id"]),
         r["partner_status"] or "NONE") for r in d["shelter"]])
    n["sync_log"] = _copy(cur, "sync_log", [
        "sync_id", "triggered_by", "started_at", "finished_at", "status", "rows_fetched",
        "rows_upserted", "rows_skipped", "error_count", "error_message"], [
        (int(r["sync_id"]), integer(r["triggered_by"]), r["started_at"], nz(r["finished_at"]), r["status"],
         int(r["rows_fetched"]), int(r["rows_upserted"]), int(r["rows_skipped"]), int(r["error_count"]),
         nz(r["error_message"])) for r in d["sync_log"]])
    sync_id = int(d["sync_log"][-1]["sync_id"])
    n["shelter_animal"] = _copy(cur, "shelter_animal", [
        "animal_id", "animal_subid", "shelter_id", "animal_place", "kind", "variety", "sex", "bodytype",
        "colour", "age", "sterilization", "bacterin", "foundplace", "title", "status", "remark",
        "open_date", "closed_date", "album_file", "source_updated_at", "last_sync_id"], [
        (int(r["animal_id"]), r["animal_subid"], int(r["shelter_id"]), nz(r["animal_place"]), r["kind"],
         nz(r["variety"]), r["sex"], r["bodytype"], nz(r["colour"]), nz(r["age"]), r["sterilization"],
         r["bacterin"], nz(r["foundplace"]), nz(r["title"]), r["status"], nz(r["remark"]),
         day(r["open_date"]), day(r["closed_date"]), nz(r["album_file"]), r["source_updated_at"], sync_id)
        for r in d["shelter_animal"]])

    n["breed"] = _copy(cur, "breed", ["breed_code", "species", "breed_name"],
                       [(r["breed_code"], r["species"], r["breed_name"]) for r in d["breed"]])
    n["condition"] = _copy(cur, "condition", ["condition_code", "condition_name", "category", "allergen_group", "vet_referral"], [
        (r["condition_code"], r["condition_name"], r["category"], nz(r["allergen_group"]), boolean(r["vet_referral"]))
        for r in d["condition"]])
    n["ingredient"] = _copy(cur, "ingredient", ["ingredient_name", "origin_unspecified"],
                            [(r["ingredient_name"], boolean(r["origin_unspecified"])) for r in d["ingredient"]])
    ing = _idmap(cur, "ingredient", "ingredient_name", "ingredient_id")
    breeds = _idmap(cur, "breed", "breed_code", "breed_id")
    conds = _idmap(cur, "condition", "condition_code", "condition_id")
    n["ingredient_allergen"] = _copy(cur, "ingredient_allergen", ["ingredient_id", "allergen_group"], [
        (lookup(ing, r["ingredient_name"], "過敏原對照的成分"), r["allergen_group"]) for r in d["ingredient_allergen"]])

    n["product"] = _copy(cur, "product", [
        "rc_item_code", "model_code", "product_name", "species", "category", "age_min_month", "age_max_month",
        "neutered_target", "environment", "protein_pct", "fat_pct", "fiber_pct", "ash_pct", "moisture_pct",
        "nfe_pct", "kcal_per_kg", "composition_raw", "additives_text", "description", "image_url",
        "source_url", "status"], [
        (r["rc_item_code"], nz(r["model_code"]), r["product_name"].strip(), r["species"], r["category"],
         integer(r["age_min_month"]), integer(r["age_max_month"]), r["neutered_target"] or "ANY",
         r["environment"] or "ANY", num(r["protein_pct"]), num(r["fat_pct"]), num(r["fiber_pct"]),
         num(r["ash_pct"]), num(r["moisture_pct"]), num(r["nfe_pct"]), num(r["kcal_per_kg"]),
         nz(r["composition_raw"]), nz(r["additives_text"]), nz(r["description"]), nz(r["image_url"]),
         nz(r["source_url"]), r["status"]) for r in d["product"]])
    prd = _idmap(cur, "product", "rc_item_code", "product_id")

    def pid(r, what):
        return lookup(prd, r["rc_item_code"], f"{what}的產品代碼")

    n["product_size"] = _copy(cur, "product_size", ["product_id", "adult_size"],
                              [(pid(r, "product_size"), r["adult_size"]) for r in d["product_size"]])
    n["product_benefit"] = _copy(cur, "product_benefit", ["product_id", "seq_no", "label", "description"], [
        (pid(r, "product_benefit"), int(r["seq_no"]), r["label"], r["description"]) for r in d["product_benefit"]])
    pairs = []
    for r in d["product_mixfeed"]:
        if r["partner_item_code"] not in prd:
            skips["product_pair：搭配產品不在產品清單中（未載入）"] += 1
            continue
        pairs.append((pid(r, "product_pair"), prd[r["partner_item_code"]], r["kind"]))
    n["product_pair"] = _copy(cur, "product_pair", ["product_id", "partner_product_id", "kind"], pairs)
    n["product_breed"] = _copy(cur, "product_breed", ["product_id", "breed_id"], [
        (pid(r, "product_breed"), lookup(breeds, r["breed_code"], "product_breed 的品種代碼")) for r in d["product_breed"]])
    n["product_condition"] = _copy(cur, "product_condition", ["product_id", "condition_id", "basis"], [
        (pid(r, "product_condition"), lookup(conds, r["condition_code"], "product_condition 的狀況代碼"), r["basis"])
        for r in d["product_condition"]])
    n["product_ingredient"] = _copy(cur, "product_ingredient", ["product_id", "ingredient_id", "seq_no"], [
        (pid(r, "product_ingredient"), lookup(ing, r["ingredient_name"], "product_ingredient 的成分"), int(r["seq_no"]))
        for r in d["product_ingredient"]])
    # net_weight_g 是產生欄位（unit_weight_g × unit_count），不寫入
    n["product_package"] = _copy(cur, "product_package", [
        "product_id", "sku", "unit_weight_g", "unit_count", "list_price", "price_basis", "price_source",
        "price_observed_at"], [
        (pid(r, "product_package"), r["sku"], integer(r["unit_weight_g"]), integer(r["unit_count"]) or 1,
         num(r["list_price"]), nz(r["price_basis"]), nz(r["price_source"]), day(r["price_observed_at"]))
        for r in d["product_package"]])
    n["feeding_guide"] = _copy(cur, "feeding_guide", GUIDE_COLUMNS, guide_rows(d["feeding_guide"], prd, skips))

    # 讓所有 identity 序列接在目前最大值之後，之後由資料庫產生的 id 不會撞號
    for table, col in cur.execute(
        "SELECT table_name, column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND is_identity = 'YES'"
    ).fetchall():
        cur.execute(
            f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'),"
            f" coalesce((SELECT max({col}) FROM {table}), 1), (SELECT max({col}) FROM {table}) IS NOT NULL)"
        )
    return n


def load(conn, clean_dir=CLEAN_DIR):
    """載入資料包。回傳 (各表筆數, 略過與修正的計數, 是否實際寫入)。conn 不可為 autocommit。"""
    data = read_pack(clean_dir)
    skips = Counter()
    with conn.transaction():
        cur = conn.cursor()
        cur.execute("SET LOCAL timezone = 'Asia/Taipei'")
        before = _counts(cur)
        if any(before.values()):
            if expected_counts(data) == before:  # 已是同一份資料包：不做任何事
                return before, Counter(), False
            filled = ", ".join(f"{t} {c}" for t, c in before.items() if c)
            raise LoadError(f"資料庫已有資料（{filled}），與資料包不一致。請加 --reset 重新建立。")
        counts = _write(cur, data, skips)
    return counts, skips, True


def expected_counts(data):
    """不碰資料庫，依同樣的篩選規則算出資料包載入後各表應有的筆數。"""
    codes = {r["rc_item_code"]: r["rc_item_code"] for r in data["product"]}
    n = OrderedDict((t, len(data[t])) for t in TABLES if t in data)
    n["product_pair"] = sum(1 for r in data["product_mixfeed"] if r["partner_item_code"] in codes)
    n["feeding_guide"] = len(guide_rows(data["feeding_guide"], codes, Counter()))
    return OrderedDict((t, n[t]) for t in TABLES)


def main():
    ap = argparse.ArgumentParser(description="把 pipeline/data/clean 的資料包載入資料庫")
    ap.add_argument("--clean-dir", default=str(CLEAN_DIR))
    ap.add_argument("--reset", action="store_true", help="先清空並重新套用 db/ddl")
    args = ap.parse_args()

    from pathlib import Path

    clean_dir = Path(args.clean_dir)
    try:
        check_pack(clean_dir)
        if args.reset:
            from init_db import apply_ddl

            with connect(autocommit=True) as conn:
                apply_ddl(conn, reset=True)
        with connect() as conn:
            counts, skips, wrote = load(conn, clean_dir)
    except LoadError as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        sys.exit(2)

    print("資料庫已是這份資料包的內容，未做任何變更。" if not wrote else "已載入：")
    for table, c in counts.items():
        print(f"  {table:22} {c:>6,}")
    for reason, c in skips.items():
        print(f"  ! {reason} ×{c}")


if __name__ == "__main__":
    main()
