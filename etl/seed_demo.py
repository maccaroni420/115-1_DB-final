"""建立展示用帳號與寵物（可重複執行）。

  * 帳號清單與測試密碼：data/curated/demo_accounts.json
  * 示範寵物（虛構）：data/curated/demo_pets.json
依規格，每位員工註冊都會產生一筆 SHELTER_APPLICATION：
  * 啟用中的員工 -> 一筆已由第一位管理者核准的申請，收容所設為合作夥伴
  * 待審核的員工 -> 一筆審核中的申請，收容所（尚未合作者）設為 PENDING
示範寵物只在示範帳號還沒有任何寵物時建立；收容所寵物連結到該合作收容所中尚未建檔的政府資料動物。

用法：python etl/seed_demo.py    （先執行 init_db.py 與 load_clean.py）
"""
import datetime as dt

from argon2 import PasswordHasher

from common import CURATED_DIR, connect, read_json

SIZE_BY_BODYTYPE = {"SMALL": "SMALL", "MEDIUM": "MEDIUM", "BIG": "LARGE"}


def seed_accounts(conn, cfg):
    password_hash = PasswordHasher().hash(cfg["password"])
    created = 0
    conn.execute("UPDATE shelter SET partner_status = 'APPROVED' WHERE shelter_name = ANY(%s)",
                 (cfg["partner_shelters"],))
    ids = {}
    for a in cfg["accounts"]:
        shelter_id = None
        if a.get("shelter"):
            row = conn.execute("SELECT shelter_id FROM shelter WHERE shelter_name = %s", (a["shelter"],)).fetchone()
            if row is None:
                print(f"  ! 找不到收容所「{a['shelter']}」，略過 {a['email']}（請先執行 load_clean.py）")
                continue
            shelter_id = row[0]
        row = conn.execute(
            "INSERT INTO account (shelter_id, name, email, password_hash, role, status)"
            " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (email) DO NOTHING RETURNING account_id",
            (shelter_id, a["name"], a["email"], password_hash, a["role"], a.get("status", "ACTIVE"))).fetchone()
        if row:
            created += 1
            ids[a["email"]] = (row[0], shelter_id, a)

    admin_id = conn.execute(
        "SELECT min(account_id) FROM account WHERE role = 'ADMIN' AND email = ANY(%s)",
        ([a["email"] for a in cfg["accounts"]],)).fetchone()[0]
    for account_id, shelter_id, a in ids.values():
        if a["role"] != "STAFF":
            continue
        if a.get("status", "ACTIVE") == "ACTIVE" and admin_id:
            conn.execute(
                "INSERT INTO shelter_application (shelter_id, applicant_id, submitted_at, result,"
                " reviewer_id, reviewed_at, review_note)"
                " VALUES (%s, %s, now() - interval '7 days', 'APPROVED', %s, now() - interval '6 days',"
                " '展示資料：身分已確認')", (shelter_id, account_id, admin_id))
        else:
            conn.execute("INSERT INTO shelter_application (shelter_id, applicant_id, proof_url)"
                         " VALUES (%s, %s, 'https://example.com/proof.pdf')", (shelter_id, account_id))
            conn.execute("UPDATE shelter SET partner_status = 'PENDING'"
                         " WHERE shelter_id = %s AND partner_status IN ('NONE', 'REJECTED')", (shelter_id,))
    return created


def _months_ago(today, months):
    """today 往前推 months 個月（日期超過該月天數時取月底）。"""
    y, m = divmod(today.year * 12 + today.month - 1 - months, 12)
    m += 1
    for d in (today.day, 30, 29, 28):
        try:
            return dt.date(y, m, d)
        except ValueError:
            continue


def seed_pets(conn, cfg, pets):
    emails = [a["email"] for a in cfg["accounts"]]
    accounts = dict(conn.execute("SELECT email, account_id FROM account WHERE email = ANY(%s)", (emails,)).fetchall())
    staff_by_shelter = dict(conn.execute(
        "SELECT shelter_id, min(account_id) FROM account"
        " WHERE role = 'STAFF' AND status = 'ACTIVE' AND email = ANY(%s) GROUP BY shelter_id", (emails,)).fetchall())
    shelter_ids = [s for s in staff_by_shelter]
    has_pets = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM pet WHERE owner_id = ANY(%s) OR shelter_id = ANY(%s))",
        (list(accounts.values()), shelter_ids)).fetchone()[0]
    if has_pets:
        return 0
    breeds = dict(conn.execute("SELECT breed_code, breed_id FROM breed").fetchall())
    conditions = dict(conn.execute("SELECT condition_code, condition_id FROM condition").fetchall())
    products = dict(conn.execute("SELECT rc_item_code, product_id FROM product").fetchall())
    today = dt.date.today()
    now = dt.datetime.now(dt.timezone.utc)
    created = 0

    for p in pets:
        if "shelter" in p:
            shelter_id = conn.execute("SELECT shelter_id FROM shelter WHERE shelter_name = %s",
                                      (p["shelter"],)).fetchone()
            shelter_id = shelter_id[0] if shelter_id else None
            recorder = staff_by_shelter.get(shelter_id)
            if recorder is None:
                print(f"  ! 「{p['shelter']}」沒有啟用中的示範員工，略過 {p['name']}")
                continue
            animal = conn.execute(
                "SELECT a.animal_id, a.sex, a.bodytype FROM shelter_animal a"
                " WHERE a.shelter_id = %s AND a.kind = %s AND a.status = 'OPEN' AND a.age IS NOT DISTINCT FROM %s"
                "   AND NOT EXISTS (SELECT 1 FROM pet WHERE pet.source_animal_id = a.animal_id)"
                " ORDER BY a.animal_id LIMIT 1", (shelter_id, p["kind"], p.get("age"))).fetchone()
            if animal is None:
                print(f"  ! 找不到可建檔的動物，略過 {p['name']}")
                continue
            owner_id, source_id, sex = None, animal[0], animal[1]
            adult_size = p.get("adult_size") or (SIZE_BY_BODYTYPE[animal[2]] if p["kind"] == "狗" else None)
            estimated = True  # 政府資料只有幼年／成年，出生日期為估計值
        else:
            owner_id = accounts.get(p["owner"])
            if owner_id is None:
                continue
            recorder, shelter_id, source_id, sex = owner_id, None, None, p.get("sex", "N")
            adult_size, estimated = p.get("adult_size"), False

        pet_id = conn.execute(
            "INSERT INTO pet (breed_id, owner_id, shelter_id, source_animal_id, pet_name, sex, birth_date,"
            " birth_estimated, neutered, activity_level, adult_size, expected_adult_weight_kg, environment)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING pet_id",
            (breeds[p["breed"]], owner_id, shelter_id, source_id, p["name"], sex,
             _months_ago(today, p["age_months"]), estimated, p["neutered"], p["activity"], adult_size,
             p.get("expected_adult_weight_kg"), p.get("environment"))).fetchone()[0]
        for days, kg, bcs in p.get("records", []):
            conn.execute(
                "INSERT INTO pet_record (pet_id, recorded_at, recorded_by, weight_kg, bcs, appetite, stool)"
                " VALUES (%s, %s, %s, %s, %s, 4, 4)",
                (pet_id, now - dt.timedelta(days=days, hours=1), recorder, kg, bcs))
        for code in p.get("conditions", []):
            conn.execute("INSERT INTO pet_condition (pet_id, condition_id, since_date) VALUES (%s, %s, %s)",
                         (pet_id, conditions[code], today - dt.timedelta(days=60)))
        for d in p.get("diets", []):
            product_id = products.get(d.get("product"))
            conn.execute(
                "INSERT INTO diet_record (pet_id, product_id, recorded_by, food_name, start_date, daily_grams)"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                (pet_id, product_id, recorder, None if product_id else d.get("food_name", "其他飼料"),
                 today - dt.timedelta(days=d["days_ago"]), d["grams"]))
        created += 1
    return created


def seed(conn):
    """回傳 (新建帳號數, 示範帳號總數, 新建寵物數)。conn 必須是 autocommit 連線。"""
    cfg = read_json(CURATED_DIR / "demo_accounts.json")
    pets = read_json(CURATED_DIR / "demo_pets.json")["pets"]
    with conn.transaction():
        created = seed_accounts(conn, cfg)
        pets_created = seed_pets(conn, cfg, pets)
    return created, len(cfg["accounts"]), pets_created


if __name__ == "__main__":
    with connect(autocommit=True) as conn:
        created, total, pets = seed(conn)
        print(f"示範帳號：新建 {created} 個（共 {total} 個；已存在者略過）")
        print(f"示範寵物：新建 {pets} 隻" if pets else "示範寵物：已存在，略過")
