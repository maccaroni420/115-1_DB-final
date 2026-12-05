"""PET 與其附屬資料（體重觀察、健康狀況、飲食）的 SQL。"""

# 寵物清單／詳情共用的欄位。
# * 物種由 BREED 取得（PET 不重複存 species）
# * 月齡為衍生屬性，查詢時由 birth_date 計算
# * 目前體重不存在 PET 上，取 PET_RECORD 最新一筆有體重的紀錄（報告功能 O3 的後半）
PET_SELECT = """
SELECT p.pet_id, p.pet_name, p.breed_id, b.breed_name, b.species, p.sex, p.birth_date,
       p.birth_estimated, p.neutered, p.activity_level, p.adult_size, p.environment,
       p.expected_adult_weight_kg::float AS expected_adult_weight_kg, p.status, p.created_at,
       p.owner_id, p.shelter_id, s.shelter_name, p.source_animal_id,
       (extract(year FROM age(current_date, p.birth_date)) * 12
        + extract(month FROM age(current_date, p.birth_date)))::int AS age_months,
       w.weight_kg AS latest_weight_kg, w.recorded_at AS latest_weight_at,
       (SELECT r.bcs FROM pet_record r WHERE r.pet_id = p.pet_id AND r.bcs IS NOT NULL
         ORDER BY r.recorded_at DESC LIMIT 1) AS latest_bcs
  FROM pet p
  JOIN breed b ON b.breed_id = p.breed_id
  LEFT JOIN shelter s ON s.shelter_id = p.shelter_id
  LEFT JOIN LATERAL (
         SELECT r.weight_kg, r.recorded_at
           FROM pet_record r
          WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
          ORDER BY r.recorded_at DESC
          LIMIT 1
       ) w ON true
"""


def list_by_owner(conn, owner_id):
    return conn.execute(
        PET_SELECT + " WHERE p.owner_id = %s AND p.status <> 'DELETED' ORDER BY p.created_at DESC, p.pet_id DESC",
        (owner_id,),
    ).fetchall()


def list_by_shelter(conn, shelter_id, *, limit, offset, q=None):
    rows = conn.execute(
        "SELECT x.*, count(*) OVER () AS total FROM (" + PET_SELECT + """
         WHERE p.shelter_id = %(shelter_id)s AND p.status <> 'DELETED'
           AND (%(q)s::text IS NULL OR p.pet_name ILIKE '%%' || %(q)s || '%%')
        ) x ORDER BY x.created_at DESC, x.pet_id DESC LIMIT %(limit)s OFFSET %(offset)s""",
        {"shelter_id": shelter_id, "q": q, "limit": limit, "offset": offset},
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total


def get(conn, pet_id):
    return conn.execute(PET_SELECT + " WHERE p.pet_id = %s", (pet_id,)).fetchone()


def get_for_update(conn, pet_id):
    """鎖住寵物列（移轉、匯入等需要確認擁有者不被同時改動的流程用）。"""
    return conn.execute(
        "SELECT pet_id, owner_id, shelter_id, status FROM pet WHERE pet_id = %s FOR UPDATE", (pet_id,)
    ).fetchone()


def insert(conn, *, breed_id, owner_id, shelter_id, source_animal_id, pet_name, sex, birth_date,
           birth_estimated, neutered, activity_level, adult_size=None, environment=None,
           expected_adult_weight_kg=None):
    return conn.execute(
        """
        INSERT INTO pet (breed_id, owner_id, shelter_id, source_animal_id, pet_name, sex,
                         birth_date, birth_estimated, neutered, activity_level, adult_size,
                         environment, expected_adult_weight_kg)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING pet_id
        """,
        (breed_id, owner_id, shelter_id, source_animal_id, pet_name, sex, birth_date,
         birth_estimated, neutered, activity_level, adult_size, environment, expected_adult_weight_kg),
    ).fetchone()["pet_id"]


UPDATABLE = ("breed_id", "pet_name", "sex", "birth_date", "birth_estimated", "neutered",
             "activity_level", "adult_size", "environment", "expected_adult_weight_kg", "status")


def update(conn, pet_id, fields: dict):
    """只更新有給的欄位；欄位名稱來自白名單，不是使用者輸入。"""
    cols = [c for c in UPDATABLE if c in fields]
    if not cols:
        return
    conn.execute(
        f"UPDATE pet SET {', '.join(f'{c} = %({c})s' for c in cols)} WHERE pet_id = %(pet_id)s",
        {**fields, "pet_id": pet_id},
    )


def soft_delete(conn, pet_id):
    conn.execute("UPDATE pet SET status = 'DELETED' WHERE pet_id = %s", (pet_id,))


def breed_species(conn, breed_id):
    row = conn.execute("SELECT species FROM breed WHERE breed_id = %s", (breed_id,)).fetchone()
    return row["species"] if row else None


def suggest_breed(conn, species, variety):
    """把政府資料的品種文字對應到 BREED：名稱互相包含者優先，否則歸到米克斯。"""
    row = conn.execute(
        """
        SELECT breed_id
          FROM breed
         WHERE species = %(species)s
           AND (breed_code LIKE 'mixed%%'
                OR (%(variety)s::text <> '' AND (%(variety)s LIKE '%%' || breed_name || '%%'
                                               OR breed_name LIKE '%%' || %(variety)s || '%%')))
         ORDER BY (breed_code LIKE 'mixed%%'), length(breed_name) DESC
         LIMIT 1
        """,
        {"species": species, "variety": variety or ""},
    ).fetchone()
    return row["breed_id"] if row else None


def has_pending_transfer(conn, pet_id):
    return conn.execute(
        "SELECT 1 FROM adoption_transfer WHERE pet_id = %s AND status = 'PENDING'", (pet_id,)
    ).fetchone() is not None


# ---------------------------------------------------------------- PET_RECORD

def insert_record(conn, pet_id, recorded_by, *, weight_kg, bcs, appetite, stool, activity, note):
    """報告功能 O3：新增一筆體重／體態／觀察紀錄。recorded_at 由資料庫時鐘產生。"""
    return conn.execute(
        """
        INSERT INTO pet_record (pet_id, recorded_at, recorded_by, weight_kg, bcs, appetite, stool, activity, note)
        VALUES (%s, clock_timestamp(), %s, %s, %s, %s, %s, %s, %s)
        RETURNING pet_id, recorded_at, recorded_by, weight_kg, bcs, appetite, stool, activity, note
        """,
        (pet_id, recorded_by, weight_kg, bcs, appetite, stool, activity, note),
    ).fetchone()


def list_records(conn, pet_id, *, date_from=None, date_to=None, limit=500):
    """歷次紀錄（新到舊），並帶出記錄者是收容所員工還是飼主。"""
    return conn.execute(
        """
        SELECT r.recorded_at, r.weight_kg, r.bcs, r.appetite, r.stool, r.activity, r.note,
               r.recorded_by, a.name AS recorded_by_name, a.role AS recorded_by_role
          FROM pet_record r
          JOIN account a ON a.account_id = r.recorded_by
         WHERE r.pet_id = %(pet_id)s
           AND (%(date_from)s::date IS NULL OR r.recorded_at >= %(date_from)s::date)
           AND (%(date_to)s::date IS NULL OR r.recorded_at < %(date_to)s::date + 1)
         ORDER BY r.recorded_at DESC
         LIMIT %(limit)s
        """,
        {"pet_id": pet_id, "date_from": date_from, "date_to": date_to, "limit": limit},
    ).fetchall()


# ---------------------------------------------------------------- PET_CONDITION

def list_conditions(conn, pet_id):
    return conn.execute(
        """
        SELECT pc.condition_id, c.condition_code, c.condition_name, c.category, c.allergen_group, c.vet_referral,
               pc.since_date, pc.status, pc.note
          FROM pet_condition pc
          JOIN condition c ON c.condition_id = pc.condition_id
         WHERE pc.pet_id = %s
         ORDER BY (pc.status = 'ACTIVE') DESC, c.category, c.condition_name
        """,
        (pet_id,),
    ).fetchall()


def upsert_condition(conn, pet_id, condition_id, *, since_date, note):
    """新增狀況；若以前記過（已改善），則重新設為持續中。"""
    conn.execute(
        """
        INSERT INTO pet_condition (pet_id, condition_id, since_date, status, note)
        VALUES (%s, %s, COALESCE(%s, current_date), 'ACTIVE', %s)
        ON CONFLICT (pet_id, condition_id) DO UPDATE
           SET status = 'ACTIVE', since_date = EXCLUDED.since_date, note = EXCLUDED.note
        """,
        (pet_id, condition_id, since_date, note),
    )


def update_condition(conn, pet_id, condition_id, *, status, note):
    return conn.execute(
        """
        UPDATE pet_condition
           SET status = COALESCE(%s, status), note = COALESCE(%s, note)
         WHERE pet_id = %s AND condition_id = %s
        """,
        (status, note, pet_id, condition_id),
    ).rowcount


def condition_exists(conn, condition_id):
    return conn.execute(
        "SELECT 1 FROM condition WHERE condition_id = %s", (condition_id,)
    ).fetchone() is not None


# ---------------------------------------------------------------- DIET_RECORD

def list_diets(conn, pet_id):
    return conn.execute(
        """
        SELECT d.diet_id, d.product_id, p.product_name, d.food_name, d.start_date, d.end_date,
               d.daily_grams, d.note, d.recorded_by, a.name AS recorded_by_name,
               a.role AS recorded_by_role
          FROM diet_record d
          LEFT JOIN product p ON p.product_id = d.product_id
          JOIN account a ON a.account_id = d.recorded_by
         WHERE d.pet_id = %s
         ORDER BY d.start_date DESC, d.diet_id DESC
        """,
        (pet_id,),
    ).fetchall()


def insert_diet(conn, pet_id, recorded_by, *, product_id, food_name, start_date, end_date,
                daily_grams, note):
    return conn.execute(
        """
        INSERT INTO diet_record (pet_id, product_id, recorded_by, food_name, start_date, end_date,
                                 daily_grams, note)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING diet_id
        """,
        (pet_id, product_id, recorded_by, food_name, start_date, end_date, daily_grams, note),
    ).fetchone()["diet_id"]


def update_diet(conn, pet_id, diet_id, fields: dict):
    cols = [c for c in ("end_date", "daily_grams", "note") if c in fields]
    if not cols:
        return 1
    return conn.execute(
        f"UPDATE diet_record SET {', '.join(f'{c} = %({c})s' for c in cols)}"
        " WHERE pet_id = %(pet_id)s AND diet_id = %(diet_id)s",
        {**fields, "pet_id": pet_id, "diet_id": diet_id},
    ).rowcount


def product_species(conn, product_id):
    row = conn.execute("SELECT species FROM product WHERE product_id = %s", (product_id,)).fetchone()
    return row["species"] if row else None


def has_eaten(conn, pet_id, product_id):
    return conn.execute(
        "SELECT 1 FROM diet_record WHERE pet_id = %s AND product_id = %s LIMIT 1", (pet_id, product_id)
    ).fetchone() is not None


# ---------------------------------------------------------------- FEEDBACK

def list_feedback(conn, pet_id):
    return conn.execute(
        """
        SELECT f.feedback_id, f.product_id, p.product_name, f.feedback_date, f.acceptance, f.comment
          FROM feedback f
          JOIN product p ON p.product_id = f.product_id
         WHERE f.pet_id = %s
         ORDER BY f.feedback_date DESC, f.feedback_id DESC
        """,
        (pet_id,),
    ).fetchall()


def insert_feedback(conn, pet_id, *, product_id, acceptance, comment):
    return conn.execute(
        "INSERT INTO feedback (pet_id, product_id, acceptance, comment) VALUES (%s, %s, %s, %s)"
        " RETURNING feedback_id",
        (pet_id, product_id, acceptance, comment),
    ).fetchone()["feedback_id"]


def get_feedback(conn, feedback_id):
    return conn.execute(
        "SELECT feedback_id, pet_id FROM feedback WHERE feedback_id = %s", (feedback_id,)
    ).fetchone()


def update_feedback(conn, feedback_id, *, acceptance, comment):
    conn.execute(
        "UPDATE feedback SET acceptance = COALESCE(%s, acceptance), comment = COALESCE(%s, comment)"
        " WHERE feedback_id = %s",
        (acceptance, comment, feedback_id),
    )
