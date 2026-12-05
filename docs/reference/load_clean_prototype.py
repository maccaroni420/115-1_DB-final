"""
THROWAWAY PROTOTYPE — 用來驗證 db/ddl (v4) 能完整載入 pipeline/data/clean/*.csv。
它不是正式的 ETL：正式版請依 docs/SPEC.md §6 寫成 etl/load_clean.py（含 CLI、冪等、測試、錯誤處理）。
可直接參考這裡的「欄位對照」與「資料陷阱處理」。

用法：  python load_clean_prototype.py <DATABASE_URL> <clean_dir>
前置：  資料庫已套用 db/ddl/01–04（空的）。
"""
import csv, sys, collections
import psycopg

url, clean = sys.argv[1], sys.argv[2].rstrip("/")

def rd(name):
    with open(f"{clean}/{name}.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def nz(v):           # '' -> None
    v = (v or "").strip()
    return v if v != "" else None
def num(v):
    v = nz(v);  return None if v is None else float(v)
def integer(v):
    v = nz(v);  return None if v is None else int(float(v))
def boolean(v):
    return (v or "").strip().upper() in ("TRUE", "T", "Y", "1")

stats = collections.OrderedDict()
with psycopg.connect(url, autocommit=False) as conn, conn.cursor() as cur:
    def ins(table, cols, rows):
        if rows:
            cur.executemany(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(['%s']*len(cols))})", rows)
        stats[table] = len(rows)

    # ---- 政府資料 / 地區 ----
    ins("area", ["area_id", "area_name"], [(int(r["area_id"]), r["area_name"]) for r in rd("area")])
    ins("shelter", ["shelter_id","shelter_name","address","tel","area_id","partner_status"],
        [(int(r["shelter_id"]), r["shelter_name"], nz(r["address"]), nz(r["tel"]), int(r["area_id"]), r["partner_status"] or "NONE") for r in rd("shelter")])
    ins("sync_log", ["sync_id","triggered_by","started_at","finished_at","status","rows_fetched","rows_upserted","rows_skipped","error_count","error_message"],
        [(int(r["sync_id"]), integer(r["triggered_by"]), r["started_at"], nz(r["finished_at"]), r["status"], int(r["rows_fetched"]), int(r["rows_upserted"]), int(r["rows_skipped"]), int(r["error_count"]), nz(r["error_message"])) for r in rd("sync_log")])
    sync_id = int(rd("sync_log")[-1]["sync_id"])
    ins("shelter_animal",
        ["animal_id","animal_subid","shelter_id","animal_place","kind","variety","sex","bodytype","colour","age","sterilization","bacterin","foundplace","title","status","remark","open_date","closed_date","album_file","source_updated_at","last_sync_id"],
        [(int(r["animal_id"]), r["animal_subid"], int(r["shelter_id"]), nz(r["animal_place"]), r["kind"], nz(r["variety"]), r["sex"], r["bodytype"], nz(r["colour"]), nz(r["age"]), r["sterilization"], r["bacterin"], nz(r["foundplace"]), nz(r["title"]), r["status"], nz(r["remark"]), nz(r["open_date"]), nz(r["closed_date"]), nz(r["album_file"]), r["source_updated_at"], sync_id) for r in rd("shelter_animal")])

    # ---- 參考資料 ----
    ins("breed", ["breed_code","species","breed_name"], [(r["breed_code"], r["species"], r["breed_name"]) for r in rd("breed")])
    ins("condition", ["condition_code","condition_name","category","allergen_group","vet_referral"],
        [(r["condition_code"], r["condition_name"], r["category"], nz(r["allergen_group"]), boolean(r["vet_referral"])) for r in rd("condition")])
    ins("ingredient", ["ingredient_name","origin_unspecified"], [(r["ingredient_name"], boolean(r["origin_unspecified"])) for r in rd("ingredient")])

    def idmap(table, keycol, idcol):
        cur.execute(f"SELECT {keycol}, {idcol} FROM {table}"); return dict(cur.fetchall())
    ing = idmap("ingredient","ingredient_name","ingredient_id")
    ins("ingredient_allergen", ["ingredient_id","allergen_group"], [(ing[r["ingredient_name"]], r["allergen_group"]) for r in rd("ingredient_allergen")])
    brd = idmap("breed","breed_code","breed_id")
    cnd = idmap("condition","condition_code","condition_id")

    # ---- 產品 ----
    pcols = ["rc_item_code","model_code","product_name","species","category","age_min_month","age_max_month","neutered_target","environment","protein_pct","fat_pct","fiber_pct","ash_pct","moisture_pct","nfe_pct","kcal_per_kg","composition_raw","additives_text","description","image_url","source_url","status"]
    ins("product", pcols, [(r["rc_item_code"], nz(r["model_code"]), r["product_name"].strip(), r["species"], r["category"], integer(r["age_min_month"]), integer(r["age_max_month"]), r["neutered_target"] or "ANY", r["environment"] or "ANY", num(r["protein_pct"]), num(r["fat_pct"]), num(r["fiber_pct"]), num(r["ash_pct"]), num(r["moisture_pct"]), num(r["nfe_pct"]), num(r["kcal_per_kg"]), nz(r["composition_raw"]), nz(r["additives_text"]), nz(r["description"]), nz(r["image_url"]), nz(r["source_url"]), r["status"]) for r in rd("product")])
    prd = idmap("product","rc_item_code","product_id")

    ins("product_size", ["product_id","adult_size"], [(prd[r["rc_item_code"]], r["adult_size"]) for r in rd("product_size")])
    ins("product_benefit", ["product_id","seq_no","label","description"], [(prd[r["rc_item_code"]], int(r["seq_no"]), r["label"], r["description"]) for r in rd("product_benefit")])
    # 陷阱：1 組官方配對指向不在 106 項裡的產品（partner 2444）→ 略過並計數
    pairs = [r for r in rd("product_mixfeed")]
    good = [r for r in pairs if r["rc_item_code"] in prd and r["partner_item_code"] in prd]
    ins("product_pair", ["product_id","partner_product_id","kind"], [(prd[r["rc_item_code"]], prd[r["partner_item_code"]], r["kind"]) for r in good])
    stats["(product_pair dangling skipped)"] = len(pairs) - len(good)
    ins("product_breed", ["product_id","breed_id"], [(prd[r["rc_item_code"]], brd[r["breed_code"]]) for r in rd("product_breed")])
    ins("product_condition", ["product_id","condition_id","basis"], [(prd[r["rc_item_code"]], cnd[r["condition_code"]], r["basis"]) for r in rd("product_condition")])
    ins("product_ingredient", ["product_id","ingredient_id","seq_no"], [(prd[r["rc_item_code"]], ing[r["ingredient_name"]], int(r["seq_no"])) for r in rd("product_ingredient")])
    ins("product_package", ["product_id","sku","unit_weight_g","unit_count","list_price","price_basis","price_source","price_observed_at"],
        [(prd[r["rc_item_code"]], r["sku"], integer(r["unit_weight_g"]), integer(r["unit_count"]) or 1, num(r["list_price"]), nz(r["price_basis"]), nz(r["price_source"]), nz(r["price_observed_at"])) for r in rd("product_package")])

    # ---- 餵食指南：只載入 parse_status = OK；沒有份量的格子略過並計數 ----
    skipped = collections.Counter(); rows = []; seq = collections.Counter()
    for r in rd("feeding_guide"):
        if r["parse_status"] != "OK": skipped["not_ok:"+r["parse_status"]] += 1; continue
        dry, wet = num(r["dry_g_min"]), num(r["wet_pouch"])
        mode = r["feed_mode"]
        if (mode=="DRY_ONLY" and (dry is None or wet is not None)) or (mode=="WET_ONLY" and (wet is None or dry is not None)) or (mode=="MIXED" and (dry is None or wet is None)):
            skipped["inconsistent_portion"] += 1; continue
        # 陷阱：官網有 4 格把區間寫成由大到小（如「70-67」，產品 2522）→ 交換 min/max，原文留在 source_text，並計數
        dry_max = num(r["dry_g_max"])
        if dry is not None and dry_max is not None and dry_max < dry:
            dry, dry_max = dry_max, dry; skipped["range_reversed_swapped(loaded)"] += 1
        pid = prd[r["rc_item_code"]]; seq[pid] += 1
        src = (nz(r["cell_raw"]) or "") + (f" ({r['cup_text']})" if nz(r["cup_text"]) else "")
        rows.append((pid, seq[pid], mode, r["body_condition"] or "NA", r["activity_level"] or "NA", num(r["body_weight_kg_min"]), num(r["body_weight_kg_max"]), num(r["expected_adult_weight_kg_min"]), num(r["expected_adult_weight_kg_max"]), num(r["age_month_min"]), num(r["age_month_max"]), dry, dry_max, wet, src or None))
    ins("feeding_guide", ["product_id","guide_no","feed_mode","body_condition","activity_level","body_weight_kg_min","body_weight_kg_max","expected_adult_weight_kg_min","expected_adult_weight_kg_max","age_month_min","age_month_max","dry_g_min","dry_g_max","wet_pouch","source_text"], rows)

    # 讓 identity 序列接在載入的最大值之後
    for t, c in [("breed","breed_id"),("condition","condition_id"),("ingredient","ingredient_id"),("product","product_id"),("product_package","package_id"),("sync_log","sync_id")]:
        cur.execute(f"SELECT setval(pg_get_serial_sequence('{t}','{c}'), (SELECT max({c}) FROM {t}))")
    conn.commit()

print("loaded rows per table:")
for k, v in stats.items(): print(f"  {k:22s} {v:>6}")
print("feeding_guide rows skipped:", dict(skipped))
