"""把 PChome 商品價格對應到官網的產品包裝（以 型號 + 包裝重量／入數 比對）。
輸入：data/raw/pchome/*.json、data/clean/product.csv、product_package.csv
輸出（data/clean/）：
  pchome_listing.csv    清洗後的 PChome 商品（只留皇家，含解析出的型號、重量、入數）
  price_match.csv       每筆商品的比對結果與原因
  unmatched_pchome.csv  沒對上的商品（供人工檢查）
  packages_without_price.csv  官網有、但沒找到價格的包裝
  product_package.csv   更新 list_price / price_source / price_observed_at（同一包裝多筆取中位數）
  price_qa.json
"""
import glob
import os
import re
import statistics
from datetime import datetime
from common import CLEAN, RAW, read_csv, read_json, save_json, write_csv

RC = re.compile(r"Royal\s*Canin|法國皇家", re.I)
WEIGHT = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|公斤|公克|g)(?![a-wyz])", re.I)
QTY = re.compile(r"[xX×*]\s*(\d+)")
DRY_KG_BAND = (80, 900)  # 乾糧每公斤價格的合理範圍（NT$），超出只標記，不剔除


def items_of(data):
    if isinstance(data, dict):
        for k in ("Prods", "prods", "products"):
            if isinstance(data.get(k), list):
                return data[k]
    return []


def parse_weight_qty(name):
    each_g = ""
    m = WEIGHT.search(name)
    if m:
        v = float(m.group(1))
        each_g = v * 1000 if m.group(2).lower() in ("kg", "公斤") else v
    q = QTY.search(name)
    return each_g, (int(q.group(1)) if q else "")


def find_model(name, codes):
    best = ""
    for c in codes:
        pat = r"(?<![A-Za-z0-9+])" + re.escape(c) + r"(?![A-Za-z0-9])(?!\+\d)"
        if re.search(pat, name) and len(c) > len(best):
            best = c
    return best


def species_of(name):
    dog, cat = bool(re.search(r"犬|狗", name)), bool(re.search(r"貓|猫", name))
    return "DOG" if dog and not cat else "CAT" if cat and not dog else ""


def load_listings():
    seen, rows = {}, []
    for path in sorted(glob.glob(str(RAW / "pchome" / "*.json"))):
        mtime = datetime.fromtimestamp(os.path.getmtime(path)).date().isoformat()
        for p in items_of(read_json(path)):
            pid = str(p.get("Id", ""))
            name = str(p.get("Name", "")).replace("\n", " ").strip()
            if not pid or not RC.search(name) or re.search(r"ROYAL\s*CAT|砂", name, re.I):
                continue
            if pid in seen:
                continue
            price = p.get("Price") or p.get("OriginPrice") or ""
            seen[pid] = {"pchome_id": pid, "name": name, "price": price,
                         "url": f"https://24h.pchome.com.tw/prod/{pid}", "observed_at": mtime,
                         "source_file": os.path.basename(path)}
            rows.append(seen[pid])
    return rows


def run():
    products = read_csv(CLEAN / "product.csv")
    packages = read_csv(CLEAN / "product_package.csv")
    codes = sorted({p["model_code"] for p in products if p["model_code"]}, key=len, reverse=True)
    by_code = {}
    for p in products:
        if p["model_code"]:
            by_code.setdefault(p["model_code"], []).append(p)
    pk_by_prod = {}
    for k in packages:
        pk_by_prod.setdefault(k["rc_item_code"], []).append(k)

    listings = load_listings()
    matches, per_sku = [], {}
    for L in listings:
        each_g, qty = parse_weight_qty(L["name"])
        code = find_model(L["name"], codes)
        sp = species_of(L["name"])
        L.update({"model_code": code, "each_g": each_g, "qty": qty, "species_guess": sp})
        res = {"pchome_id": L["pchome_id"], "name": L["name"], "price": L["price"], "model_code": code,
               "rc_item_code": "", "sku": "", "status": "", "reason": ""}
        cands = by_code.get(code, [])
        if not code:
            res.update(status="UNMATCHED", reason="名稱中找不到官網型號")
        elif not cands:
            res.update(status="UNMATCHED", reason="型號不在官網清單")
        elif L["price"] in ("", 0, "0", None):
            res.update(status="UNMATCHED", reason="沒有價格")
        elif each_g == "":
            res.update(status="MODEL_ONLY", rc_item_code="|".join(c["rc_item_code"] for c in cands),
                       reason="名稱解析不出重量")
        else:
            hit = None
            unit_hit = None
            for c in cands:
                if sp and c["species"] and sp != c["species"]:
                    continue
                for k in pk_by_prod.get(c["rc_item_code"], []):
                    try:
                        unit_g, cnt, net = float(k["unit_weight_g"]), int(k["unit_count"]), float(k["net_weight_g"])
                    except ValueError:
                        continue
                    if cnt > 1:  # 濕糧：單包重量與入數都要一致
                        ok = abs(unit_g - each_g) < 1 and (qty == cnt)
                    else:
                        ok = abs(net - each_g * (qty or 1)) <= net * 0.01
                    if ok:
                        hit = (c, k)
                        break
                    # 官網只列「單罐／單包」，PChome 賣整盒（例：85g×12）→ 以單價推算
                    if cnt == 1 and qty and qty > 1 and abs(unit_g - each_g) < 1 and unit_hit is None:
                        unit_hit = (c, k)
                if hit:
                    break
            if hit:
                c, k = hit
                res.update(status="MATCHED", rc_item_code=c["rc_item_code"], sku=k["sku"])
                per_sku.setdefault(k["sku"], []).append((float(L["price"]), L, c, k, "PACKAGE"))
            elif unit_hit:
                c, k = unit_hit
                res.update(status="MATCHED_UNIT", rc_item_code=c["rc_item_code"], sku=k["sku"],
                           reason=f"整盒 {qty} 入，以單價推算")
                per_sku.setdefault(k["sku"], []).append((round(float(L["price"]) / qty, 2), L, c, k, "DERIVED_PER_UNIT"))
            elif not any(pk_by_prod.get(c["rc_item_code"]) for c in cands):
                res.update(status="MODEL_ONLY", rc_item_code="|".join(c["rc_item_code"] for c in cands),
                           reason="官網包裝資料不存在（尚未抓取詳情）")
            else:
                res.update(status="MODEL_ONLY", rc_item_code="|".join(c["rc_item_code"] for c in cands),
                           reason=f"官網沒有這個包裝規格（{each_g:g}g×{qty or 1}）")
        matches.append(res)

    # 更新包裝價格（同一包裝多筆 → 中位數），並標記每公斤價格異常
    outliers = []
    for k in packages:
        k.setdefault("price_basis", "")
        hits = per_sku.get(k["sku"])
        if not hits:
            continue
        exact = [h for h in hits if h[4] == "PACKAGE"]
        use = exact or hits                      # 有同規格的直接價格就不用推算值
        prices = sorted(h[0] for h in use)
        k["list_price"] = statistics.median_low(prices)
        k["price_basis"] = use[0][4]
        k["price_source"] = "PChome 24h"
        k["price_observed_at"] = max(h[1]["observed_at"] for h in hits)
        prod = next(p for p in products if p["rc_item_code"] == k["rc_item_code"])
        if prod["category"] == "DRY" and k["net_weight_g"] and k["price_basis"] == "PACKAGE":
            per_kg = k["list_price"] / (float(k["net_weight_g"]) / 1000)
            if not DRY_KG_BAND[0] <= per_kg <= DRY_KG_BAND[1]:
                outliers.append({"sku": k["sku"], "rc_item_code": k["rc_item_code"], "price": k["list_price"], "per_kg": round(per_kg)})

    write_csv(CLEAN / "pchome_listing.csv", listings, ["pchome_id", "name", "price", "url", "model_code", "each_g",
              "qty", "species_guess", "observed_at", "source_file"])
    write_csv(CLEAN / "price_match.csv", matches, ["pchome_id", "name", "price", "model_code", "rc_item_code", "sku", "status", "reason"])
    write_csv(CLEAN / "unmatched_pchome.csv", [m for m in matches if m["status"] != "MATCHED"],
              ["pchome_id", "name", "price", "model_code", "rc_item_code", "status", "reason"])
    write_csv(CLEAN / "packages_without_price.csv", [k for k in packages if k["list_price"] == ""],
              ["rc_item_code", "sku", "pack_size_text", "net_weight_g"])
    write_csv(CLEAN / "product_package.csv", packages, ["rc_item_code", "sku", "unit_weight_g", "unit_count",
              "net_weight_g", "pack_format", "pack_size_text", "list_price", "price_basis", "price_source", "price_observed_at"])
    for k in packages:
        k.setdefault("price_basis", "")
    priced = [k for k in packages if k["list_price"] != ""]
    st = {}
    for m in matches:
        st[m["status"]] = st.get(m["status"], 0) + 1
    off_codes_found = {m["model_code"] for m in matches if m["model_code"]}
    save_json(CLEAN / "price_qa.json", {
        "pchome_listings": len(listings), "match_status": st, "packages_total": len(packages),
        "packages_priced": len(priced),
        "products_with_any_price": len({k["rc_item_code"] for k in priced}),
        "official_model_codes": len(codes), "model_codes_seen_in_pchome": len(off_codes_found & set(codes)),
        "model_codes_never_seen": sorted(set(codes) - off_codes_found),
        "dry_price_per_kg_outliers": outliers,
    })
    print(f"完成：PChome {len(listings)} 筆 → {st}；有價格的包裝 {len(priced)}/{len(packages)}")


if __name__ == "__main__":
    run()
