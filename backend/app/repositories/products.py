"""PRODUCT 目錄查詢。"""

SORTS = {
    "name": "p.product_name, p.product_id",
    "price_asc": "pk.min_price ASC NULLS LAST, p.product_name",
    "price_desc": "pk.min_price DESC NULLS LAST, p.product_name",
    "protein_desc": "p.protein_pct DESC NULLS LAST, p.product_name",
}

# 報告功能 O1：產品多條件篩選。
# 每個條件都寫成「參數為 NULL 時不篩選」，整支查詢是固定的 SQL 文字。
# 年齡上限為 NULL 表示無限制；犬的適用體型在 PRODUCT_SIZE，沒有資料表示不限體型。
SEARCH = """
SELECT p.product_id, p.rc_item_code, p.model_code, p.product_name, p.species, p.category,
       p.age_min_month, p.age_max_month, p.neutered_target, p.environment,
       p.protein_pct::float AS protein_pct, p.fat_pct::float AS fat_pct, p.kcal_per_kg::float AS kcal_per_kg,
       p.image_url, p.status, pk.min_price, pk.package_count,
       COALESCE((SELECT array_agg(s.adult_size ORDER BY array_position(
                          ARRAY['XSMALL','SMALL','MEDIUM','LARGE','GIANT']::varchar[], s.adult_size))
                   FROM product_size s WHERE s.product_id = p.product_id), '{{}}') AS sizes,
       EXISTS (SELECT 1 FROM product_breed pb WHERE pb.product_id = p.product_id) AS breed_specific,
       COALESCE((SELECT array_agg(c.condition_name ORDER BY c.condition_name)
                   FROM product_condition pc
                   JOIN condition c ON c.condition_id = pc.condition_id
                  WHERE pc.product_id = p.product_id), '{{}}') AS conditions,
       count(*) OVER () AS total
  FROM product p
  LEFT JOIN LATERAL (
         SELECT min(k.list_price)::float AS min_price, count(*) AS package_count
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
   -- 犬的成年後體型：顯示不限體型的產品，以及標示該體型的產品
   AND (%(size)s::text IS NULL
        OR NOT EXISTS (SELECT 1 FROM product_size s WHERE s.product_id = p.product_id)
        OR EXISTS (SELECT 1 FROM product_size s WHERE s.product_id = p.product_id AND s.adult_size = %(size)s))
   -- 生活環境：INDOOR 只看室內專用、ANY 只看一般產品
   AND (%(environment)s::text IS NULL OR p.environment = %(environment)s)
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
   -- 排除過敏原：有成分資料，且沒有任何成分屬於指定的過敏原類別（ingredient_allergen）
   AND (%(exclude_allergens)s::text[] IS NULL
        OR (EXISTS (SELECT 1 FROM product_ingredient pi WHERE pi.product_id = p.product_id)
            AND NOT EXISTS (SELECT 1 FROM product_ingredient pi
                              JOIN ingredient_allergen ia ON ia.ingredient_id = pi.ingredient_id
                             WHERE pi.product_id = p.product_id
                               AND ia.allergen_group = ANY (%(exclude_allergens)s))))
   AND (%(price_min)s::int IS NULL OR pk.min_price >= %(price_min)s)
   AND (%(price_max)s::int IS NULL OR pk.min_price <= %(price_max)s)
 ORDER BY {order_by}
 LIMIT %(limit)s OFFSET %(offset)s
"""


def search(conn, *, sort="name", limit, offset, **filters):
    params = {
        "species": None, "category": None, "q": None, "age_month": None, "size": None, "environment": None,
        "neutered": None, "breed_id": None, "condition_ids": None, "exclude_allergens": None,
        "price_min": None, "price_max": None, "include_discontinued": False,
        **filters, "limit": limit, "offset": offset,
    }
    for key in ("condition_ids", "exclude_allergens"):
        if not params[key]:
            params[key] = None
    rows = conn.execute(SEARCH.format(order_by=SORTS.get(sort, SORTS["name"])), params).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total


def get(conn, product_id):
    return conn.execute(
        """
        SELECT product_id, rc_item_code, model_code, product_name, species, category, age_min_month,
               age_max_month, neutered_target, environment, protein_pct::float AS protein_pct,
               fat_pct::float AS fat_pct, fiber_pct::float AS fiber_pct, ash_pct::float AS ash_pct,
               moisture_pct::float AS moisture_pct, nfe_pct::float AS nfe_pct, kcal_per_kg::float AS kcal_per_kg,
               composition_raw, additives_text, description, image_url, source_url, status
          FROM product WHERE product_id = %s
        """,
        (product_id,),
    ).fetchone()


def list_sizes(conn, product_id):
    rows = conn.execute(
        """
        SELECT adult_size FROM product_size WHERE product_id = %s
         ORDER BY array_position(ARRAY['XSMALL','SMALL','MEDIUM','LARGE','GIANT']::varchar[], adult_size)
        """,
        (product_id,),
    ).fetchall()
    return [r["adult_size"] for r in rows]


def list_packages(conn, product_id):
    return conn.execute(
        """
        SELECT package_id, sku, unit_weight_g, unit_count, net_weight_g, list_price::float AS list_price,
               price_basis, price_source, price_observed_at, status
          FROM product_package
         WHERE product_id = %s
         ORDER BY net_weight_g, package_id
        """,
        (product_id,),
    ).fetchall()


def list_ingredients(conn, product_id):
    return conn.execute(
        """
        SELECT pi.seq_no, i.ingredient_id, i.ingredient_name, i.origin_unspecified,
               COALESCE((SELECT array_agg(ia.allergen_group ORDER BY ia.allergen_group)
                           FROM ingredient_allergen ia WHERE ia.ingredient_id = i.ingredient_id),
                        '{}') AS allergen_groups
          FROM product_ingredient pi
          JOIN ingredient i ON i.ingredient_id = pi.ingredient_id
         WHERE pi.product_id = %s
         ORDER BY pi.seq_no
        """,
        (product_id,),
    ).fetchall()


def list_benefits(conn, product_id):
    """官網「產品特色」原文（未過濾；由 service 依規則表過濾）。"""
    return conn.execute(
        "SELECT seq_no, label, description FROM product_benefit WHERE product_id = %s ORDER BY seq_no",
        (product_id,),
    ).fetchall()


def list_pairs(conn, product_id):
    """官方建議搭配（乾濕糧）。兩個方向都算：A 建議搭 B，B 的頁面也顯示 A。"""
    return conn.execute(
        """
        SELECT q.product_id, q.product_name, q.category, q.status
          FROM product_pair pp
          JOIN product q ON q.product_id = CASE WHEN pp.product_id = %(id)s
                                                THEN pp.partner_product_id ELSE pp.product_id END
         WHERE %(id)s IN (pp.product_id, pp.partner_product_id)
         GROUP BY q.product_id, q.product_name, q.category, q.status
         ORDER BY q.category, q.product_name
        """,
        {"id": product_id},
    ).fetchall()


def list_conditions(conn, product_id):
    return conn.execute(
        """
        SELECT c.condition_id, c.condition_code, c.condition_name, c.category, pc.basis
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
        SELECT b.breed_id, b.breed_code, b.species, b.breed_name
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
        SELECT guide_no, feed_mode, body_condition, activity_level,
               body_weight_kg_min::float AS body_weight_kg_min, body_weight_kg_max::float AS body_weight_kg_max,
               expected_adult_weight_kg_min::float AS expected_adult_weight_kg_min,
               expected_adult_weight_kg_max::float AS expected_adult_weight_kg_max,
               age_month_min::float AS age_month_min, age_month_max::float AS age_month_max,
               dry_g_min::float AS dry_g_min, dry_g_max::float AS dry_g_max, wet_pouch::float AS wet_pouch,
               source_text
          FROM feeding_guide
         WHERE product_id = %s
         ORDER BY guide_no
        """,
        (product_id,),
    ).fetchall()
