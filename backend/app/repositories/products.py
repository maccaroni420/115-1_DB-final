"""PRODUCT 目錄查詢。"""

SORTS = {
    "name": "p.product_name",
    "price_asc": "pk.min_price ASC NULLS LAST, p.product_name",
    "price_desc": "pk.min_price DESC NULLS LAST, p.product_name",
    "protein_desc": "p.protein_pct DESC NULLS LAST, p.product_name",
}

# 報告功能 O1：產品多條件篩選。
# 每個條件都寫成「參數為 NULL 時不篩選」，整支查詢是固定的 SQL 文字。
# 年齡、體重範圍的上下限為 NULL 表示無限制。
SEARCH = """
SELECT p.product_id, p.rc_item_code, p.product_name, p.species, p.category,
       p.age_min_month, p.age_max_month, p.weight_min_kg, p.weight_max_kg,
       p.neutered_target, p.protein_pct, p.fat_pct, p.kcal_per_kg, p.image_url, p.status,
       pk.min_price, pk.package_count,
       EXISTS (SELECT 1 FROM product_breed pb WHERE pb.product_id = p.product_id) AS breed_specific,
       COALESCE((SELECT array_agg(c.condition_name ORDER BY c.condition_name)
                   FROM product_condition pc
                   JOIN condition c ON c.condition_id = pc.condition_id
                  WHERE pc.product_id = p.product_id), '{{}}') AS conditions,
       count(*) OVER () AS total
  FROM product p
  LEFT JOIN LATERAL (
         SELECT min(k.list_price) AS min_price, count(*) AS package_count
           FROM product_package k
          WHERE k.product_id = p.product_id AND k.status = 'ON_SALE'
       ) pk ON true
 WHERE (%(include_discontinued)s OR p.status = 'ON_SALE')
   AND (%(species)s::text  IS NULL OR p.species  = %(species)s)
   AND (%(category)s::text IS NULL OR p.category = %(category)s)
   AND (%(q)s::text IS NULL OR p.product_name ILIKE '%%' || %(q)s || '%%')
   AND (%(age_month)s::int IS NULL
        OR (p.age_min_month <= %(age_month)s
            AND (p.age_max_month IS NULL OR p.age_max_month >= %(age_month)s)))
   AND (%(weight_kg)s::numeric IS NULL
        OR ((p.weight_min_kg IS NULL OR p.weight_min_kg <= %(weight_kg)s)
            AND (p.weight_max_kg IS NULL OR p.weight_max_kg >= %(weight_kg)s)))
   -- 未絕育的寵物不顯示絕育專用產品
   AND (%(neutered)s::boolean IS NULL OR %(neutered)s OR p.neutered_target = 'ANY')
   -- 指定品種：顯示不限品種的產品，以及該品種的專用產品
   AND (%(breed_id)s::int IS NULL
        OR NOT EXISTS (SELECT 1 FROM product_breed pb WHERE pb.product_id = p.product_id)
        OR EXISTS (SELECT 1 FROM product_breed pb
                    WHERE pb.product_id = p.product_id AND pb.breed_id = %(breed_id)s))
   -- 指定多個特殊需求：產品必須全部符合
   AND (%(condition_ids)s::int[] IS NULL
        OR (SELECT count(*) FROM product_condition pc
             WHERE pc.product_id = p.product_id
               AND pc.condition_id = ANY (%(condition_ids)s)) = cardinality(%(condition_ids)s::int[]))
   AND (%(price_min)s::int IS NULL OR pk.min_price >= %(price_min)s)
   AND (%(price_max)s::int IS NULL OR pk.min_price <= %(price_max)s)
 ORDER BY {order_by}
 LIMIT %(limit)s OFFSET %(offset)s
"""


def search(conn, *, sort="name", limit, offset, **filters):
    params = {
        "species": None, "category": None, "q": None, "age_month": None, "weight_kg": None,
        "neutered": None, "breed_id": None, "condition_ids": None, "price_min": None,
        "price_max": None, "include_discontinued": False,
        **filters, "limit": limit, "offset": offset,
    }
    if not params["condition_ids"]:
        params["condition_ids"] = None
    rows = conn.execute(SEARCH.format(order_by=SORTS.get(sort, SORTS["name"])), params).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total


def get(conn, product_id):
    return conn.execute("SELECT * FROM product WHERE product_id = %s", (product_id,)).fetchone()


def list_packages(conn, product_id):
    return conn.execute(
        """
        SELECT package_id, sku, net_weight_g, list_price, status
          FROM product_package
         WHERE product_id = %s
         ORDER BY net_weight_g
        """,
        (product_id,),
    ).fetchall()


def list_ingredients(conn, product_id):
    return conn.execute(
        """
        SELECT pi.seq_no, i.ingredient_id, i.ingredient_name, i.allergen_group
          FROM product_ingredient pi
          JOIN ingredient i ON i.ingredient_id = pi.ingredient_id
         WHERE pi.product_id = %s
         ORDER BY pi.seq_no
        """,
        (product_id,),
    ).fetchall()


def list_conditions(conn, product_id):
    return conn.execute(
        """
        SELECT c.condition_id, c.condition_name, c.category, pc.basis
          FROM product_condition pc
          JOIN condition c ON c.condition_id = pc.condition_id
         WHERE pc.product_id = %s
         ORDER BY c.condition_name
        """,
        (product_id,),
    ).fetchall()


def list_breeds(conn, product_id):
    return conn.execute(
        """
        SELECT b.breed_id, b.species, b.breed_name
          FROM product_breed pb
          JOIN breed b ON b.breed_id = pb.breed_id
         WHERE pb.product_id = %s
         ORDER BY b.breed_name
        """,
        (product_id,),
    ).fetchall()


def list_feeding_guide(conn, product_id):
    return conn.execute(
        """
        SELECT guide_no, body_weight_kg, activity_level, age_month, daily_grams
          FROM feeding_guide
         WHERE product_id = %s
         ORDER BY age_month, body_weight_kg, activity_level
        """,
        (product_id,),
    ).fetchall()
