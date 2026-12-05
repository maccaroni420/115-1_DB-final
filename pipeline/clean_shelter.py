"""清洗政府動物認領養資料 → 符合資料庫設計的資料表。
輸入：data/raw/shelter/page_*.json、fetch_meta.json
輸出（data/clean/）：area.csv、shelter.csv、shelter_animal.csv、sync_log.csv、
        shelter_rejects.csv、shelter_qa.json、variety_map.csv（品種對應審核表）
"""
import glob
import re
from collections import Counter, defaultdict
from datetime import datetime
from common import CLEAN, RAW, SEED, read_csv, read_json, save_json, write_csv

KEEP_KINDS = {"狗": "DOG", "貓": "CAT"}
DOMAINS = {
    "sex": {"M", "F", "N"},
    "age": {"CHILD", "ADULT"},
    "bodytype": {"MINI", "SMALL", "MEDIUM", "BIG"},
    "sterilization": {"T", "F", "N"},
    "bacterin": {"T", "F", "N"},
    "status": {"NONE", "OPEN", "ADOPTED", "OTHER", "DEAD"},
}
FIELDS = ["animal_id", "animal_subid", "shelter_id", "animal_place", "kind", "variety", "sex", "bodytype",
          "colour", "age", "sterilization", "bacterin", "foundplace", "title", "status", "remark",
          "open_date", "closed_date", "album_file", "source_updated_at"]


def s(v):
    return ("" if v is None else str(v)).strip()


def norm_date(v):
    v = s(v)
    if not v:
        return ""
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(v[:19], fmt).isoformat(sep=" ")
        except ValueError:
            continue
    return ""


def norm_tw(text):
    return s(text).replace("台", "臺")


def breed_mapper():
    rows = read_csv(SEED / "breed.csv")
    by_species = defaultdict(list)
    for r in rows:
        for alias in [a for a in r["aliases"].split("|") if a]:
            by_species[r["species"]].append((alias, r))
    for sp in by_species:
        by_species[sp].sort(key=lambda x: -len(x[0]))
    fallback = {r["species"]: r for r in rows if r["breed_code"].startswith("other_")}
    return by_species, fallback


def map_breed(species, variety, mapper):
    by_species, fallback = mapper
    for alias, r in by_species[species]:
        if alias in variety:
            return r["breed_code"], "ALIAS"
    return fallback[species]["breed_code"], "FALLBACK"


def run():
    raw_rows = []
    for p in sorted(glob.glob(str(RAW / "shelter" / "page_*.json"))):
        raw_rows.extend(read_json(p))
    meta = read_json(RAW / "shelter" / "fetch_meta.json")
    areas = {r["area_id"]: r["area_name"] for r in read_csv(SEED / "area.csv")}
    mapper = breed_mapper()

    clean, rejects, skipped = {}, [], 0
    kinds = Counter()
    warn = Counter()
    for r in raw_rows:
        kind = s(r.get("animal_kind"))
        kinds[kind] += 1
        if kind not in KEEP_KINDS:
            skipped += 1
            continue
        aid, shelter = s(r.get("animal_id")), s(r.get("animal_shelter_pkid"))
        if not aid or not shelter or not s(r.get("animal_subid")):
            rejects.append({"animal_id": aid, "reason": "缺少 animal_id／animal_subid／animal_shelter_pkid"})
            continue
        row = {
            "animal_id": aid, "animal_subid": s(r.get("animal_subid")), "shelter_id": shelter,
            "animal_place": s(r.get("animal_place")), "kind": kind, "variety": s(r.get("animal_Variety")),
            "colour": s(r.get("animal_colour")), "foundplace": s(r.get("animal_foundplace")),
            "title": s(r.get("animal_title")), "remark": s(r.get("animal_remark")),
            "open_date": norm_date(r.get("animal_opendate")), "closed_date": norm_date(r.get("animal_closeddate")),
            "album_file": s(r.get("album_file")), "source_updated_at": norm_date(r.get("animal_update")),
        }
        # 2999-12-31 是「沒有結束日」的占位值，不是真的日期 → 留空
        if row["closed_date"].startswith("2999"):
            row["closed_date"] = ""
        # animal_update 有約 1/4 的資料是空白 → 依序退而使用 animal_createtime、animal_opendate
        if not row["source_updated_at"]:
            for fb_key, fb_val in (("animal_createtime", r.get("animal_createtime")), ("open_date", row["open_date"])):
                v = norm_date(fb_val)
                if v:
                    row["source_updated_at"] = v
                    warn[f"animal_update 空白，改用 {fb_key}"] += 1
                    break
        for col, key in (("sex", "animal_sex"), ("bodytype", "animal_bodytype"), ("age", "animal_age"),
                         ("sterilization", "animal_sterilization"), ("bacterin", "animal_bacterin"),
                         ("status", "animal_status")):
            v = s(r.get(key)).upper()
            if v not in DOMAINS[col]:
                if v:
                    warn[f"{col} 值不在值域：{v}"] += 1
                else:
                    warn[f"{col} 空白（保留為空，代表未知）"] += 1
                v = "N" if col in ("sex", "sterilization", "bacterin") else ""
            row[col] = v
        if not row["source_updated_at"]:
            warn["animal_update 與備援欄位都無法解析"] += 1
        prev = clean.get(aid)
        if prev is None or row["source_updated_at"] >= prev["source_updated_at"]:
            if prev is not None:
                warn["重複 animal_id（保留較新者）"] += 1
            clean[aid] = row

    # shelter / area
    cnt = defaultdict(lambda: defaultdict(Counter))
    for r in raw_rows:
        if s(r.get("animal_kind")) not in KEEP_KINDS:
            continue
        sid = s(r.get("animal_shelter_pkid"))
        if not sid:
            continue
        for f_raw, f in (("shelter_name", "name"), ("shelter_address", "address"), ("shelter_tel", "tel"),
                         ("animal_area_pkid", "area")):
            if s(r.get(f_raw)):
                cnt[sid][f][s(r.get(f_raw))] += 1
    shelters, area_conflicts, area_prefix_mismatch = [], [], []
    for sid, d in sorted(cnt.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0):
        top = lambda k: d[k].most_common(1)[0][0] if d[k] else ""
        if len(d["area"]) > 1:
            area_conflicts.append({"shelter_id": sid, "area_ids": dict(d["area"])})
        aid_area = top("area")
        name = top("name")
        if aid_area in areas and not norm_tw(name).startswith(areas[aid_area]):
            area_prefix_mismatch.append({"shelter_id": sid, "shelter_name": name,
                                         "area_id": aid_area, "area_name_seed": areas[aid_area]})
        shelters.append({"shelter_id": sid, "shelter_name": name, "address": top("address"), "tel": top("tel"),
                         "area_id": aid_area, "partner_status": "NONE"})
    unknown_area = sorted({x["area_id"] for x in shelters if x["area_id"] not in areas})

    animals = sorted(clean.values(), key=lambda x: int(x["animal_id"]) if x["animal_id"].isdigit() else 0)
    # 品種對應審核表
    vm = Counter((a["kind"], a["variety"]) for a in animals)
    vrows = []
    for (kind, variety), n in vm.most_common():
        code, how = map_breed(KEEP_KINDS[kind], variety, mapper)
        vrows.append({"kind": kind, "variety": variety, "count": n, "breed_code": code, "match": how})

    sync_log = [{
        "sync_id": 1, "triggered_by": "", "started_at": meta["started_at"], "finished_at": meta["finished_at"],
        "status": meta["status"], "rows_fetched": len(raw_rows), "rows_upserted": len(animals),
        "rows_skipped": skipped, "error_count": len(rejects) + (len(clean) - len(animals)),
        "error_message": meta.get("error_message") or "; ".join(f"{k}×{v}" for k, v in warn.items()),
    }]
    # 檢查 CHECK：fetched = upserted + skipped + error（重複 id 也算被合併掉的筆數）
    dup = warn.get("重複 animal_id（保留較新者）", 0)
    sync_log[0]["error_count"] = len(rejects) + dup
    ok = len(raw_rows) == len(animals) + skipped + len(rejects) + dup

    write_csv(CLEAN / "area.csv", [{"area_id": k, "area_name": v} for k, v in areas.items()], ["area_id", "area_name"])
    write_csv(CLEAN / "shelter.csv", shelters, ["shelter_id", "shelter_name", "address", "tel", "area_id", "partner_status"])
    write_csv(CLEAN / "shelter_animal.csv", animals, FIELDS)
    write_csv(CLEAN / "sync_log.csv", sync_log, list(sync_log[0].keys()))
    write_csv(CLEAN / "shelter_rejects.csv", rejects, ["animal_id", "reason"])
    write_csv(CLEAN / "variety_map.csv", vrows, ["kind", "variety", "count", "breed_code", "match"])
    qa = {
        "rows_fetched": len(raw_rows), "kinds": dict(kinds), "rows_kept": len(animals), "rows_skipped": skipped,
        "rejects": len(rejects), "duplicates_merged": dup, "sync_log_check_ok": ok,
        "shelters": len(shelters), "area_conflicts": area_conflicts,
        "area_id_not_in_seed": unknown_area, "area_name_prefix_mismatch": area_prefix_mismatch,
        "domain_warnings": dict(warn),
        "variety_fallback_count": sum(r["count"] for r in vrows if r["match"] == "FALLBACK"),
        "variety_fallback_top": [r for r in vrows if r["match"] == "FALLBACK"][:15],
    }
    save_json(CLEAN / "shelter_qa.json", qa)
    print(f"完成：保留 {len(animals)} 筆，略過 {skipped}，拒絕 {len(rejects)}；CHECK 通過：{ok}")
    if area_prefix_mismatch or unknown_area:
        print("[注意] 縣市代碼種子表與收容所名稱對不上，請對照資料集的縣市代碼表修正 seed/area.csv：", area_prefix_mismatch[:3], unknown_area)


if __name__ == "__main__":
    run()
