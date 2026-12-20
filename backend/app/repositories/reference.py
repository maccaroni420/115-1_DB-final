"""下拉選單用的參考資料：品種、狀況、成分、縣市、收容所。"""


def list_breeds(conn, species=None):
    return conn.execute(
        """
        SELECT breed_id, breed_code, species, breed_name
          FROM breed
         WHERE %(species)s::text IS NULL OR species = %(species)s
         ORDER BY species, (breed_code LIKE 'mixed%%') DESC, breed_name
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


def list_product_names(conn, species):
    """AI 助理比對產品名稱用：同物種的所有產品（含已下架，因為飲食紀錄可能是以前吃的）。"""
    return conn.execute(
        "SELECT product_id, product_name, status FROM product WHERE species = %s ORDER BY product_name",
        (species,),
    ).fetchall()


def list_ingredients(conn):
    return conn.execute(
        """
        SELECT i.ingredient_id, i.ingredient_name, i.origin_unspecified,
               COALESCE((SELECT array_agg(ia.allergen_group ORDER BY ia.allergen_group)
                           FROM ingredient_allergen ia WHERE ia.ingredient_id = i.ingredient_id),
                        '{}') AS allergen_groups
          FROM ingredient i
         ORDER BY i.ingredient_name
        """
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
