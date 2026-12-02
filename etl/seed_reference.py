"""載入人工整理的參考資料：BREED、CONDITION（可重複執行）。

用法：python etl/seed_reference.py
"""
from common import CURATED_DIR, connect, read_json


def seed(conn):
    breeds = read_json(CURATED_DIR / "breeds.json")["breeds"]
    conditions = read_json(CURATED_DIR / "conditions.json")["conditions"]
    with conn.transaction():
        cur = conn.cursor()
        cur.executemany(
            "INSERT INTO breed (species, breed_name) VALUES (%s, %s)"
            " ON CONFLICT (species, breed_name) DO NOTHING",
            [(b["species"], b["name"]) for b in breeds],
        )
        cur.executemany(
            "INSERT INTO condition (condition_code, condition_name, category, allergen_group, vet_referral)"
            " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (condition_code) DO NOTHING",
            [(c["code"], c["name"], c["category"], c.get("allergen_group"), c.get("vet_referral", False))
             for c in conditions],
        )
    return len(breeds), len(conditions)


def breed_ids_by_rc_code(conn):
    """{rc_code: breed_id}，給產品載入建立 PRODUCT_BREED。"""
    ids = {(s, n): i for i, s, n in conn.execute("SELECT breed_id, species, breed_name FROM breed")}
    return {
        b["rc_code"]: ids[(b["species"], b["name"])]
        for b in read_json(CURATED_DIR / "breeds.json")["breeds"]
        if b.get("rc_code")
    }


def conditions_by_code(conn):
    """{condition_code: (condition_id, condition_name, vet_referral)}，給產品載入建立 PRODUCT_CONDITION。
    官網的 specific_needs 代碼與 condition_code 相同。"""
    return {code: (cid, name, referral) for cid, code, name, referral in conn.execute(
        "SELECT condition_id, condition_code, condition_name, vet_referral FROM condition")}


if __name__ == "__main__":
    with connect(autocommit=True) as conn:
        n_breeds, n_conditions = seed(conn)
        print(f"品種 {n_breeds}、狀況 {n_conditions}（已存在者略過）")
