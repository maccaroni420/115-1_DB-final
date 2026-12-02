"""把 data/raw/royalcanin/*.json 載入產品相關的 7 張表（可重複執行）。

  PRODUCT            以 rc_item_code upsert
  PRODUCT_PACKAGE    以 sku upsert。官網的 price 為 0 代表未提供價格，依規格存為空值；
                     加上 --simulated-prices 才以 product_rules.json 的模型估算參考價（展示用）
  INGREDIENT         以名稱 upsert，並依規則標註 allergen_group
  PRODUCT_INGREDIENT / PRODUCT_BREED / PRODUCT_CONDITION / FEEDING_GUIDE
                     每次載入先刪除該產品的舊資料再重建

預設只載入零售產品；處方食品（isVetProduct）需獸醫師指示使用，加上
--include-vet 才會載入。

用法：python etl/rc_load.py [--include-vet] [--simulated-prices]
"""
import argparse
from collections import Counter

import seed_reference
from common import CURATED_DIR, RAW_DIR, connect, read_json
from rc_parse import allergen_group, parse_product

PRODUCT_COLUMNS = [
    "rc_item_code", "product_name", "species", "category", "age_min_month", "age_max_month",
    "weight_min_kg", "weight_max_kg", "neutered_target", "protein_pct", "fat_pct", "fiber_pct",
    "ash_pct", "moisture_pct", "kcal_per_kg", "description", "image_url",
]

UPSERT_PRODUCT = f"""
INSERT INTO product ({", ".join(PRODUCT_COLUMNS)})
VALUES ({", ".join(f"%({c})s" for c in PRODUCT_COLUMNS)})
ON CONFLICT (rc_item_code) DO UPDATE
   SET {", ".join(f"{c} = EXCLUDED.{c}" for c in PRODUCT_COLUMNS[1:])}
RETURNING product_id
"""

UPSERT_PACKAGE = """
INSERT INTO product_package (product_id, sku, net_weight_g, list_price)
VALUES (%(product_id)s, %(sku)s, %(net_weight_g)s, %(list_price)s)
ON CONFLICT (sku) DO UPDATE
   SET net_weight_g = EXCLUDED.net_weight_g, list_price = EXCLUDED.list_price
 WHERE product_package.product_id = EXCLUDED.product_id
"""

UPSERT_INGREDIENT = """
INSERT INTO ingredient (ingredient_name, allergen_group) VALUES (%s, %s)
ON CONFLICT (ingredient_name) DO UPDATE SET allergen_group = EXCLUDED.allergen_group
RETURNING ingredient_id
"""


def load(conn, *, include_vet=False, simulated_prices=False, raw_dir=None):
    rules = read_json(CURATED_DIR / "product_rules.json")
    seed_reference.seed(conn)
    breed_ids = seed_reference.breed_ids_by_rc_code(conn)
    conditions = seed_reference.conditions_by_code(conn)
    ingredient_ids = {}
    stats = Counter()
    unknown = Counter()

    files = sorted((raw_dir or RAW_DIR / "royalcanin").glob("*.json"))
    with conn.transaction():
        cur = conn.cursor()
        for path in files:
            stats["files"] += 1
            try:
                item = parse_product(read_json(path), rules)
            except Exception as exc:  # 單一檔案壞掉不影響其他產品
                stats["parse_error"] += 1
                unknown[f"解析失敗 {path.name}: {type(exc).__name__}"] += 1
                continue
            if item is None:
                stats["unsupported"] += 1
                continue
            if item["is_vet"] and not include_vet:
                stats["skipped_vet"] += 1
                continue

            pid = cur.execute(UPSERT_PRODUCT, item["product"]).fetchone()[0]
            stats["products"] += 1

            for pk in item["packages"]:
                if not simulated_prices:
                    pk = {**pk, "list_price": None}
                cur.execute(UPSERT_PACKAGE, {**pk, "product_id": pid})
                stats["packages"] += cur.rowcount

            for table in ("product_ingredient", "product_breed", "product_condition", "feeding_guide"):
                cur.execute(f"DELETE FROM {table} WHERE product_id = %s", (pid,))

            for seq, name in enumerate(item["ingredients"], start=1):
                if name not in ingredient_ids:
                    group = allergen_group(name, rules["allergen_rules"])
                    ingredient_ids[name] = cur.execute(UPSERT_INGREDIENT, (name, group)).fetchone()[0]
                cur.execute("INSERT INTO product_ingredient VALUES (%s, %s, %s)",
                            (pid, ingredient_ids[name], seq))
                stats["product_ingredients"] += 1

            for code in item["breed_codes"]:
                if code in breed_ids:
                    cur.execute("INSERT INTO product_breed VALUES (%s, %s) ON CONFLICT DO NOTHING",
                                (pid, breed_ids[code]))
                    stats["product_breeds"] += cur.rowcount
                else:
                    unknown[f"未對應的品種代碼 {code}"] += 1

            for code in item["need_codes"]:
                if code in conditions and conditions[code][2]:
                    # 需轉介獸醫的狀況不可作為產品適用需求（處方食品的標示，資料庫 trigger 也會擋）
                    unknown[f"略過轉介獸醫的需求代碼 {code}"] += 1
                elif code in conditions:
                    cid, name, _ = conditions[code]
                    cur.execute(
                        "INSERT INTO product_condition VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                        (pid, cid, "Royal Canin 官網產品頁標示"))
                    stats["product_conditions"] += cur.rowcount
                else:
                    unknown[f"未對應的特殊需求代碼 {code}"] += 1

            if item["guide"]:
                stats["products_with_guide"] += 1
            for no, (weight, activity, age, grams) in enumerate(item["guide"], start=1):
                cur.execute("INSERT INTO feeding_guide VALUES (%s, %s, %s, %s, %s, %s)",
                            (pid, no, weight, activity, age, grams))
                stats["feeding_guides"] += 1
    stats["ingredients"] = len(ingredient_ids)
    return stats, unknown


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--include-vet", action="store_true", help="一併載入獸醫處方食品")
    ap.add_argument("--simulated-prices", action="store_true",
                    help="官網未提供價格；以估算的參考價填入（展示用，非實際售價）")
    args = ap.parse_args()
    with connect(autocommit=True) as conn:
        stats, unknown = load(conn, include_vet=args.include_vet, simulated_prices=args.simulated_prices)
    for k, v in stats.items():
        print(f"{k:22} {v}")
    for k, v in unknown.most_common():
        print(f"  ! {k} ×{v}")


if __name__ == "__main__":
    main()
