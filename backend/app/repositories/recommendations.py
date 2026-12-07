"""推薦引擎與推薦紀錄的 SQL（報告功能 O2）。"""

# 寵物快照：推薦當下的物種、品種、月齡、活動量、絕育、成年後體型、最新體重與最新體態。
# 最新體重與最新體態分開取：一筆紀錄可能只量體重或只評體態。
# as_of（選用，預設現在）：以該時間點的紀錄計算，供合成資料產生「過去某天」的推薦（etl/gen_synthetic.py）。
SNAPSHOT = """
SELECT p.pet_id, p.pet_name, p.breed_id, b.breed_name, b.species, p.activity_level, p.neutered,
       p.adult_size, p.environment, p.expected_adult_weight_kg::float AS expected_adult_weight_kg, p.status,
       (extract(year FROM age(COALESCE(%(as_of)s::date, current_date), p.birth_date)) * 12
        + extract(month FROM age(COALESCE(%(as_of)s::date, current_date), p.birth_date)))::int AS age_months,
       (SELECT r.weight_kg FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
           AND r.recorded_at <= COALESCE(%(as_of)s, now())
         ORDER BY r.recorded_at DESC LIMIT 1) AS weight_kg,
       (SELECT r.bcs FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.bcs IS NOT NULL
           AND r.recorded_at <= COALESCE(%(as_of)s, now())
         ORDER BY r.recorded_at DESC LIMIT 1) AS bcs
  FROM pet p
  JOIN breed b ON b.breed_id = p.breed_id
 WHERE p.pet_id = %(pet_id)s
"""


def snapshot(conn, pet_id, as_of=None):
    return conn.execute(SNAPSHOT, {"pet_id": pet_id, "as_of": as_of}).fetchone()


def active_conditions(conn, pet_id, as_of=None):
    return conn.execute(
        """
        SELECT c.condition_id, c.condition_code, c.condition_name, c.category, c.allergen_group,
               c.vet_referral
          FROM pet_condition pc
          JOIN condition c ON c.condition_id = pc.condition_id
         WHERE pc.pet_id = %(pet_id)s AND pc.status = 'ACTIVE'
           AND (%(as_of)s::date IS NULL OR pc.since_date <= %(as_of)s::date)
         ORDER BY c.condition_id
        """,
        {"pet_id": pet_id, "as_of": as_of},
    ).fetchall()


# 第一段硬篩選（只看產品本身）：上架、物種、月齡、絕育專用、品種專用。
# 體型、生活環境、過敏、規則表與預算在程式中處理，才能統計「因為什麼被排除」。
CANDIDATES = """
SELECT p.product_id, p.rc_item_code, p.product_name, p.category, p.kcal_per_kg::float AS kcal_per_kg,
       p.neutered_target, p.environment,
       COALESCE((SELECT array_agg(s.adult_size ORDER BY s.adult_size)
                   FROM product_size s WHERE s.product_id = p.product_id), '{}') AS sizes,
       COALESCE((SELECT array_agg(c.condition_code ORDER BY c.condition_code)
                   FROM product_condition pc JOIN condition c ON c.condition_id = pc.condition_id
                  WHERE pc.product_id = p.product_id), '{}') AS need_codes,
       COALESCE((SELECT jsonb_object_agg(c.condition_code, pc.basis)
                   FROM product_condition pc JOIN condition c ON c.condition_id = pc.condition_id
                  WHERE pc.product_id = p.product_id), '{}'::jsonb) AS need_basis,
       -- 成分對應的過敏原類別（一個成分可對應多個類別，見 ingredient_allergen）
       COALESCE((SELECT array_agg(DISTINCT ia.allergen_group ORDER BY ia.allergen_group)
                   FROM product_ingredient pi
                   JOIN ingredient_allergen ia ON ia.ingredient_id = pi.ingredient_id
                  WHERE pi.product_id = p.product_id), '{}') AS allergen_groups,
       EXISTS (SELECT 1 FROM product_ingredient pi WHERE pi.product_id = p.product_id) AS has_ingredients,
       -- 來源未標示的成分（如「動物脂肪」）：無法判斷是否含過敏原，只提示不排除
       EXISTS (SELECT 1 FROM product_ingredient pi JOIN ingredient i ON i.ingredient_id = pi.ingredient_id
                WHERE pi.product_id = p.product_id AND i.origin_unspecified) AS has_unknown_source,
       -- 濕糧每包（罐）重量：同一產品的包裝單位重量相同，取最小值以防萬一
       (SELECT min(k.unit_weight_g) FROM product_package k WHERE k.product_id = p.product_id) AS unit_weight_g,
       EXISTS (SELECT 1 FROM product_breed pb
                WHERE pb.product_id = p.product_id AND pb.breed_id = %(breed_id)s) AS breed_match,
       EXISTS (SELECT 1 FROM diet_record d
                WHERE d.pet_id = %(pet_id)s AND d.product_id = p.product_id
                  AND CASE WHEN %(as_of)s::date IS NULL THEN d.end_date IS NULL
                           ELSE d.start_date <= %(as_of)s::date
                                AND (d.end_date IS NULL OR d.end_date > %(as_of)s::date) END) AS is_current,
       (SELECT min(f.acceptance) FROM feedback f
         WHERE f.product_id = p.product_id AND f.pet_id = %(pet_id)s
           AND (%(as_of)s::date IS NULL OR f.feedback_date <= %(as_of)s::date)) AS own_acceptance
  FROM product p
 WHERE p.status = 'ON_SALE'
   AND p.species = %(species)s
   AND p.age_min_month <= %(age_months)s
   AND (p.age_max_month IS NULL OR p.age_max_month >= %(age_months)s)
   -- 「限已絕育」的產品只給已絕育（T）的寵物；絕育狀態未知（N）時只考慮不限的產品
   AND (p.neutered_target = 'ANY' OR %(neutered)s = 'T')
   AND (NOT EXISTS (SELECT 1 FROM product_breed pb WHERE pb.product_id = p.product_id)
        OR EXISTS (SELECT 1 FROM product_breed pb
                    WHERE pb.product_id = p.product_id AND pb.breed_id = %(breed_id)s))
 ORDER BY p.product_id
"""


def candidates(conn, params):
    return conn.execute(CANDIDATES, {"as_of": None, **params}).fetchall()


def feeding_guides(conn, product_ids):
    return conn.execute(
        """
        SELECT product_id, guide_no, feed_mode, body_condition, activity_level,
               body_weight_kg_min::float AS body_weight_kg_min, body_weight_kg_max::float AS body_weight_kg_max,
               expected_adult_weight_kg_min::float AS expected_adult_weight_kg_min,
               expected_adult_weight_kg_max::float AS expected_adult_weight_kg_max,
               age_month_min::float AS age_month_min, age_month_max::float AS age_month_max,
               dry_g_min::float AS dry_g_min, dry_g_max::float AS dry_g_max, wet_pouch::float AS wet_pouch
          FROM feeding_guide
         WHERE product_id = ANY (%s)
         ORDER BY product_id, guide_no
        """,
        (product_ids,),
    ).fetchall()


def cheapest_price_per_gram(conn, product_ids):
    """每項產品「上架中且有參考價格」的包裝裡，最低的每公克單價。沒有價格的產品不在結果中。
    DERIVED_PER_UNIT 的包裝已是單件價格（unit_count = 1），公式相同。"""
    rows = conn.execute(
        """
        SELECT product_id, min(list_price::float / net_weight_g) AS per_gram
          FROM product_package
         WHERE product_id = ANY (%s) AND status = 'ON_SALE' AND list_price IS NOT NULL
         GROUP BY product_id
        """,
        (product_ids,),
    ).fetchall()
    return {r["product_id"]: r["per_gram"] for r in rows}


def products_with_unknown_source(conn, product_ids):
    """含來源未標示成分（ingredient.origin_unspecified）的產品編號。"""
    rows = conn.execute(
        """
        SELECT DISTINCT pi.product_id
          FROM product_ingredient pi JOIN ingredient i ON i.ingredient_id = pi.ingredient_id
         WHERE pi.product_id = ANY (%s) AND i.origin_unspecified
        """,
        (product_ids,),
    ).fetchall()
    return {r["product_id"] for r in rows}


def weight_history(conn, pet_id, since_days, until=None):
    """until（預設現在）之前 since_days 天內有體重的紀錄，舊到新。"""
    return conn.execute(
        """
        SELECT recorded_at, weight_kg::float AS weight_kg
          FROM pet_record
         WHERE pet_id = %(pet_id)s AND weight_kg IS NOT NULL
           AND recorded_at <= COALESCE(%(until)s, now())
           AND recorded_at >= COALESCE(%(until)s, now()) - make_interval(days => %(days)s)
         ORDER BY recorded_at
        """,
        {"pet_id": pet_id, "until": until, "days": since_days},
    ).fetchall()


# ---------------------------------------------------------------- 寫入與查詢紀錄

def insert(conn, *, pet_id, requested_by, budget, preferred_category, snap, outcome, model_version, as_of=None):
    return conn.execute(
        """
        INSERT INTO recommendation (pet_id, requested_by, rec_time, budget, preferred_category, weight_kg_used,
                                    age_month_used, activity_level_used, neutered_used, bcs_used,
                                    adult_size_used, outcome, model_version)
        VALUES (%s, %s, COALESCE(%s, now()), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING rec_id
        """,
        (pet_id, requested_by, as_of, budget, preferred_category, snap["weight_kg"], snap["age_months"],
         snap["activity_level"], snap["neutered"], snap["bcs"], snap["size_used"], outcome, model_version),
    ).fetchone()["rec_id"]


def insert_conditions(conn, rec_id, condition_ids):
    """當下所有持續中狀況的快照；之後寵物的狀況改變不影響這份紀錄。"""
    conn.cursor().executemany(
        "INSERT INTO recommendation_condition (rec_id, condition_id) VALUES (%s, %s)",
        [(rec_id, cid) for cid in condition_ids],
    )


def insert_items(conn, rec_id, items):
    conn.cursor().executemany(
        "INSERT INTO recommendation_item (rec_id, product_id, rank_no, daily_grams, portion_basis, reason,"
        " rule_code) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        [(rec_id, i["product_id"], i["rank_no"], i["daily_grams"], i["portion_basis"], i["reason"],
          i["rule_code"]) for i in items],
    )


REC_COLUMNS = """
       r.rec_id, r.pet_id, r.rec_time, r.budget, r.preferred_category, r.weight_kg_used::float AS weight_kg_used,
       r.age_month_used, r.activity_level_used, r.neutered_used, r.bcs_used, r.adult_size_used,
       r.outcome, r.model_version
"""


def get(conn, rec_id):
    return conn.execute(
        f"""
        SELECT {REC_COLUMNS}, b.species, r.requested_by, a.name AS requested_by_name,
               a.role AS requested_by_role
          FROM recommendation r
          JOIN account a ON a.account_id = r.requested_by
          JOIN pet p ON p.pet_id = r.pet_id
          JOIN breed b ON b.breed_id = p.breed_id
         WHERE r.rec_id = %s
        """,
        (rec_id,),
    ).fetchone()


def list_items(conn, rec_id):
    return conn.execute(
        """
        SELECT i.rank_no, i.product_id, p.product_name, p.category, p.image_url, p.status,
               i.daily_grams::float AS daily_grams, i.portion_basis, i.reason, i.rule_code, p.source_url,
               (SELECT min(k.list_price::float / k.net_weight_g)
                  FROM product_package k
                 WHERE k.product_id = i.product_id AND k.status = 'ON_SALE'
                   AND k.list_price IS NOT NULL) AS price_per_gram
          FROM recommendation_item i
          JOIN product p ON p.product_id = i.product_id
         WHERE i.rec_id = %s
         ORDER BY i.rank_no
        """,
        (rec_id,),
    ).fetchall()


def list_conditions(conn, rec_id):
    return conn.execute(
        """
        SELECT c.condition_id, c.condition_code, c.condition_name, c.category, c.allergen_group, c.vet_referral
          FROM recommendation_condition rc
          JOIN condition c ON c.condition_id = rc.condition_id
         WHERE rc.rec_id = %s
         ORDER BY c.category, c.condition_name
        """,
        (rec_id,),
    ).fetchall()


def list_for_pet(conn, pet_id):
    """歷史推薦（新到舊），附上第一名與結果數，供列表顯示。"""
    return conn.execute(
        f"""
        SELECT {REC_COLUMNS}, a.name AS requested_by_name, a.role AS requested_by_role,
               (SELECT count(*) FROM recommendation_item i WHERE i.rec_id = r.rec_id) AS item_count,
               (SELECT p.product_name FROM recommendation_item i
                  JOIN product p ON p.product_id = i.product_id
                 WHERE i.rec_id = r.rec_id AND i.rank_no = 1) AS top_product
          FROM recommendation r
          JOIN account a ON a.account_id = r.requested_by
         WHERE r.pet_id = %s
         ORDER BY r.rec_time DESC, r.rec_id DESC
        """,
        (pet_id,),
    ).fetchall()


def latest_reusable(conn, pet_id, within_hours):
    """飼料總結用：within_hours 內、不帶預算與種類偏好的最新一筆推薦，以及當時的狀況代號。"""
    return conn.execute(
        f"""
        SELECT {REC_COLUMNS},
               COALESCE((SELECT array_agg(rc.condition_id ORDER BY rc.condition_id)
                           FROM recommendation_condition rc WHERE rc.rec_id = r.rec_id), '{{}}') AS condition_ids
          FROM recommendation r
         WHERE r.pet_id = %s AND r.budget IS NULL AND r.preferred_category IS NULL
           AND r.rec_time >= now() - make_interval(hours => %s)
         ORDER BY r.rec_time DESC, r.rec_id DESC
         LIMIT 1
        """,
        (pet_id, within_hours),
    ).fetchone()
