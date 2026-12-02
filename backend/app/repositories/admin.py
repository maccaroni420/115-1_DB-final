"""管理者功能的 SQL：帳號、產品維護、分類、同步紀錄。"""

# ---------------------------------------------------------------- 帳號

def list_accounts(conn, *, role=None, status=None, q=None, limit, offset):
    rows = conn.execute(
        """
        SELECT a.account_id, a.name, a.email, a.phone, a.role, a.status, a.created_at,
               a.shelter_id, s.shelter_name, s.partner_status, count(*) OVER () AS total
          FROM account a
          LEFT JOIN shelter s ON s.shelter_id = a.shelter_id
         WHERE (%(role)s::text IS NULL OR a.role = %(role)s)
           AND (%(status)s::text IS NULL OR a.status = %(status)s)
           AND (%(q)s::text IS NULL OR a.name ILIKE '%%' || %(q)s || '%%'
                                   OR a.email ILIKE '%%' || %(q)s || '%%')
         ORDER BY a.created_at DESC, a.account_id DESC
         LIMIT %(limit)s OFFSET %(offset)s
        """,
        {"role": role, "status": status, "q": q, "limit": limit, "offset": offset},
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total


def lock_account(conn, account_id):
    return conn.execute(
        """
        SELECT a.account_id, a.role, a.status, a.shelter_id, s.partner_status
          FROM account a
          LEFT JOIN shelter s ON s.shelter_id = a.shelter_id
         WHERE a.account_id = %s
           FOR UPDATE OF a
        """,
        (account_id,),
    ).fetchone()


def set_account_status(conn, account_id, status):
    conn.execute("UPDATE account SET status = %s WHERE account_id = %s", (status, account_id))


# ---------------------------------------------------------------- 產品

PRODUCT_FIELDS = (
    "rc_item_code", "product_name", "species", "category", "age_min_month", "age_max_month",
    "weight_min_kg", "weight_max_kg", "neutered_target", "protein_pct", "fat_pct", "fiber_pct",
    "ash_pct", "moisture_pct", "kcal_per_kg", "description", "image_url", "status",
)


def insert_product(conn, fields: dict):
    cols = [c for c in PRODUCT_FIELDS if c in fields]
    return conn.execute(
        f"INSERT INTO product ({', '.join(cols)}) VALUES ({', '.join(f'%({c})s' for c in cols)})"
        " RETURNING product_id",
        fields,
    ).fetchone()["product_id"]


def update_product(conn, product_id, fields: dict):
    cols = [c for c in PRODUCT_FIELDS if c in fields]
    if not cols:
        return 1
    return conn.execute(
        f"UPDATE product SET {', '.join(f'{c} = %({c})s' for c in cols)} WHERE product_id = %(product_id)s",
        {**fields, "product_id": product_id},
    ).rowcount


def lock_product(conn, product_id):
    return conn.execute(
        "SELECT product_id, species, status FROM product WHERE product_id = %s FOR UPDATE", (product_id,)
    ).fetchone()


def insert_package(conn, product_id, *, sku, net_weight_g, list_price):
    return conn.execute(
        "INSERT INTO product_package (product_id, sku, net_weight_g, list_price) VALUES (%s, %s, %s, %s)"
        " RETURNING package_id",
        (product_id, sku, net_weight_g, list_price),
    ).fetchone()["package_id"]


def update_package(conn, product_id, package_id, fields: dict):
    cols = [c for c in ("net_weight_g", "list_price", "status") if c in fields]
    if not cols:
        return 1
    return conn.execute(
        f"UPDATE product_package SET {', '.join(f'{c} = %({c})s' for c in cols)}"
        " WHERE product_id = %(product_id)s AND package_id = %(package_id)s",
        {**fields, "product_id": product_id, "package_id": package_id},
    ).rowcount


def replace_product_conditions(conn, product_id, items):
    """整批取代產品的適用需求。ALLERGY 類別由 trigger 擋下。"""
    conn.execute("DELETE FROM product_condition WHERE product_id = %s", (product_id,))
    conn.cursor().executemany(
        "INSERT INTO product_condition (product_id, condition_id, basis) VALUES (%s, %s, %s)",
        [(product_id, i["condition_id"], i["basis"]) for i in items],
    )


def replace_product_breeds(conn, product_id, breed_ids):
    """整批取代適用品種。品種物種需與產品相同，由 trigger 檢查。"""
    conn.execute("DELETE FROM product_breed WHERE product_id = %s", (product_id,))
    conn.cursor().executemany(
        "INSERT INTO product_breed (product_id, breed_id) VALUES (%s, %s)",
        [(product_id, b) for b in breed_ids],
    )


def replace_feeding_guide(conn, product_id, rows):
    conn.execute("DELETE FROM feeding_guide WHERE product_id = %s", (product_id,))
    conn.cursor().executemany(
        "INSERT INTO feeding_guide (product_id, guide_no, body_weight_kg, activity_level, age_month, daily_grams)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        [(product_id, no, r["body_weight_kg"], r["activity_level"], r["age_month"], r["daily_grams"])
         for no, r in enumerate(rows, start=1)],
    )


# ---------------------------------------------------------------- 分類

CONDITION_RETURNING = "RETURNING condition_id, condition_code, condition_name, category, allergen_group, vet_referral"


def insert_condition(conn, *, condition_code, condition_name, category, allergen_group, vet_referral):
    return conn.execute(
        "INSERT INTO condition (condition_code, condition_name, category, allergen_group, vet_referral)"
        " VALUES (%s, %s, %s, %s, %s) " + CONDITION_RETURNING,
        (condition_code, condition_name, category, allergen_group, vet_referral),
    ).fetchone()


def update_condition(conn, condition_id, *, condition_code, condition_name, category, allergen_group, vet_referral):
    return conn.execute(
        "UPDATE condition SET condition_code = %s, condition_name = %s, category = %s, allergen_group = %s,"
        " vet_referral = %s WHERE condition_id = %s " + CONDITION_RETURNING,
        (condition_code, condition_name, category, allergen_group, vet_referral, condition_id),
    ).fetchone()


def delete_condition(conn, condition_id):
    """分類是少數真的執行 DELETE 的資料：仍被寵物、產品或推薦紀錄參照時，
    由 ON DELETE RESTRICT 擋下（轉成 409）。"""
    return conn.execute("DELETE FROM condition WHERE condition_id = %s", (condition_id,)).rowcount


def condition_usage(conn):
    return conn.execute(
        """
        SELECT c.condition_id, c.condition_code, c.condition_name, c.category, c.allergen_group, c.vet_referral,
               (SELECT count(*) FROM pet_condition pc WHERE pc.condition_id = c.condition_id) AS pet_count,
               (SELECT count(*) FROM product_condition pc WHERE pc.condition_id = c.condition_id) AS product_count
          FROM condition c
         ORDER BY c.category, c.condition_name
        """
    ).fetchall()


def update_ingredient_allergen(conn, ingredient_id, allergen_group):
    return conn.execute(
        "UPDATE ingredient SET allergen_group = %s WHERE ingredient_id = %s"
        " RETURNING ingredient_id, ingredient_name, allergen_group",
        (allergen_group, ingredient_id),
    ).fetchone()


# ---------------------------------------------------------------- 政府資料同步

def list_sync_logs(conn, *, limit, offset):
    rows = conn.execute(
        """
        SELECT l.sync_id, l.started_at, l.finished_at, l.status, l.rows_fetched, l.rows_upserted, l.rows_skipped,
               l.error_count, l.error_message, l.triggered_by, a.name AS triggered_by_name,
               count(*) OVER () AS total
          FROM sync_log l
          LEFT JOIN account a ON a.account_id = l.triggered_by
         ORDER BY l.started_at DESC, l.sync_id DESC
         LIMIT %s OFFSET %s
        """,
        (limit, offset),
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total


def data_quality(conn):
    """公告中動物各欄位的缺漏筆數，供管理者檢查來源資料品質。"""
    return conn.execute(
        """
        SELECT count(*)                                           AS open_animals,
               count(*) FILTER (WHERE variety IS NULL)            AS missing_variety,
               count(*) FILTER (WHERE age IS NULL)                AS missing_age,
               count(*) FILTER (WHERE sex = 'N')                  AS unknown_sex,
               count(*) FILTER (WHERE sterilization = 'N')        AS unknown_sterilization,
               count(*) FILTER (WHERE open_date IS NULL)          AS missing_open_date,
               count(*) FILTER (WHERE album_file IS NULL)         AS missing_photo,
               count(*) FILTER (WHERE kind NOT IN ('狗', '貓'))   AS unsupported_kind
          FROM shelter_animal
         WHERE status = 'OPEN'
        """
    ).fetchone()


def shelter_animal_counts(conn):
    return conn.execute(
        """
        SELECT s.shelter_id, s.shelter_name, ar.area_name, s.partner_status,
               count(a.animal_id) FILTER (WHERE a.status = 'OPEN') AS open_animals,
               max(a.source_updated_at) AS latest_source_update
          FROM shelter s
          JOIN area ar ON ar.area_id = s.area_id
          LEFT JOIN shelter_animal a ON a.shelter_id = s.shelter_id
         GROUP BY s.shelter_id, s.shelter_name, ar.area_name, s.partner_status
         ORDER BY open_animals DESC, s.shelter_id
        """
    ).fetchall()


# ---------------------------------------------------------------- Staff：本所動物

def list_shelter_animals(conn, shelter_id, *, limit, offset, only_unfiled=False, q=None):
    rows = conn.execute(
        """
        SELECT a.animal_id, a.animal_subid, a.kind, a.variety, a.sex, a.bodytype, a.colour, a.age,
               a.sterilization, a.status, a.open_date, a.album_file, p.pet_id, p.pet_name,
               count(*) OVER () AS total
          FROM shelter_animal a
          LEFT JOIN pet p ON p.source_animal_id = a.animal_id
         WHERE a.shelter_id = %(shelter_id)s AND a.status = 'OPEN'
           AND (NOT %(only_unfiled)s OR p.pet_id IS NULL)
           AND (%(q)s::text IS NULL OR a.animal_subid ILIKE '%%' || %(q)s || '%%'
                                   OR a.variety ILIKE '%%' || %(q)s || '%%')
         ORDER BY a.open_date DESC NULLS LAST, a.animal_id DESC
         LIMIT %(limit)s OFFSET %(offset)s
        """,
        {"shelter_id": shelter_id, "only_unfiled": only_unfiled, "q": q, "limit": limit, "offset": offset},
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total
