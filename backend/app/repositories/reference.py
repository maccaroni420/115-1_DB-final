"""下拉選單用的參考資料：品種、狀況、成分、縣市、收容所。"""


def list_breeds(conn, species=None):
    return conn.execute(
        """
        SELECT breed_id, species, breed_name
          FROM breed
         WHERE %(species)s::text IS NULL OR species = %(species)s
         ORDER BY species, (breed_name LIKE '米克斯%%') DESC, breed_name
        """,
        {"species": species},
    ).fetchall()


def list_conditions(conn, category=None):
    return conn.execute(
        """
        SELECT condition_id, condition_code, condition_name, category, allergen_group, vet_referral
          FROM condition
         WHERE %(category)s::text IS NULL OR category = %(category)s
         ORDER BY category, condition_name
        """,
        {"category": category},
    ).fetchall()


def list_ingredients(conn):
    return conn.execute(
        "SELECT ingredient_id, ingredient_name, allergen_group FROM ingredient ORDER BY ingredient_name"
    ).fetchall()


def list_areas(conn):
    return conn.execute("SELECT area_id, area_name FROM area ORDER BY area_id").fetchall()


def list_shelters(conn, area_id=None, partner_only=False):
    return conn.execute(
        """
        SELECT s.shelter_id, s.shelter_name, s.address, s.tel, s.partner_status,
               s.area_id, a.area_name
          FROM shelter s
          JOIN area a ON a.area_id = s.area_id
         WHERE (%(area_id)s::int IS NULL OR s.area_id = %(area_id)s)
           AND (NOT %(partner_only)s OR s.partner_status = 'APPROVED')
         ORDER BY s.area_id, s.shelter_name
        """,
        {"area_id": area_id, "partner_only": partner_only},
    ).fetchall()


def shelter_exists(conn, shelter_id):
    return conn.execute(
        "SELECT 1 FROM shelter WHERE shelter_id = %s", (shelter_id,)
    ).fetchone() is not None
