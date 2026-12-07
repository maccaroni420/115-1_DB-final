"""GROUP_SUMMARY、GROUP_SUMMARY_PET 的 SQL（收容所與家戶飼料總結）。"""


def pets_in_scope(conn, scope, target_id):
    """總結的對象：收容所照顧中、或飼主名下，狀態為 ACTIVE 的寵物。"""
    column = "shelter_id" if scope == "SHELTER" else "owner_id"
    return conn.execute(
        f"""
        SELECT p.pet_id, p.pet_name, b.species
          FROM pet p JOIN breed b ON b.breed_id = p.breed_id
         WHERE p.{column} = %s AND p.status = 'ACTIVE'
         ORDER BY p.pet_id
        """,
        (target_id,),
    ).fetchall()


def items_for_recs(conn, rec_ids):
    """多筆推薦的推薦項目，附上產品名稱與目前最低每公克單價（沒有價格為 NULL）。"""
    return conn.execute(
        """
        SELECT i.rec_id, i.rank_no, i.product_id, p.product_name, p.species, i.daily_grams::float AS daily_grams,
               (SELECT min(k.list_price::float / k.net_weight_g)
                  FROM product_package k
                 WHERE k.product_id = i.product_id AND k.status = 'ON_SALE'
                   AND k.list_price IS NOT NULL) AS per_gram
          FROM recommendation_item i
          JOIN product p ON p.product_id = i.product_id
         WHERE i.rec_id = ANY (%s)
         ORDER BY i.rec_id, i.rank_no
        """,
        (rec_ids,),
    ).fetchall()


def recs_brief(conn, rec_ids):
    return conn.execute(
        "SELECT rec_id, pet_id, outcome, rec_time FROM recommendation WHERE rec_id = ANY (%s)", (rec_ids,)
    ).fetchall()


def insert_summary(conn, *, scope, target_id, requested_by, budget, summary_text, model_version):
    return conn.execute(
        """
        INSERT INTO group_summary (scope, shelter_id, owner_id, requested_by, budget, summary_text, model_version)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING summary_id
        """,
        (scope, target_id if scope == "SHELTER" else None, target_id if scope == "HOUSEHOLD" else None,
         requested_by, budget, summary_text, model_version),
    ).fetchone()["summary_id"]


def insert_summary_pets(conn, summary_id, rows):
    """rows: [(pet_id, rec_id 或 None, product_id 或 None)]。trigger 會檢查寵物屬於該範圍。"""
    conn.cursor().executemany(
        "INSERT INTO group_summary_pet (summary_id, pet_id, rec_id, product_id) VALUES (%s, %s, %s, %s)",
        [(summary_id, *row) for row in rows],
    )


def get(conn, summary_id):
    return conn.execute(
        """
        SELECT s.summary_id, s.scope, s.shelter_id, sh.shelter_name, s.owner_id, s.requested_by,
               a.name AS requested_by_name, s.created_at, s.budget, s.summary_text, s.model_version
          FROM group_summary s
          JOIN account a ON a.account_id = s.requested_by
          LEFT JOIN shelter sh ON sh.shelter_id = s.shelter_id
         WHERE s.summary_id = %s
        """,
        (summary_id,),
    ).fetchone()


def summary_pets(conn, summary_id):
    """總結當時涵蓋的寵物、採用的推薦與產品（寵物名稱取目前的）。"""
    return conn.execute(
        """
        SELECT g.pet_id, p.pet_name, b.species, g.rec_id, g.product_id, r.outcome, r.rec_time
          FROM group_summary_pet g
          JOIN pet p   ON p.pet_id = g.pet_id
          JOIN breed b ON b.breed_id = p.breed_id
          LEFT JOIN recommendation r ON r.rec_id = g.rec_id
         WHERE g.summary_id = %s
         ORDER BY g.pet_id
        """,
        (summary_id,),
    ).fetchall()


def list_for(conn, scope, target_id):
    """歷次總結（新到舊）。涵蓋寵物數與各結果數由 GROUP_SUMMARY_PET 彙算，不另存。"""
    column = "shelter_id" if scope == "SHELTER" else "owner_id"
    return conn.execute(
        f"""
        SELECT s.summary_id, s.scope, s.created_at, s.budget, s.model_version,
               a.name AS requested_by_name,
               count(g.pet_id)                                  AS pet_count,
               count(*) FILTER (WHERE r.outcome = 'OK')           AS ok_count,
               count(*) FILTER (WHERE r.outcome = 'VET_REFERRAL') AS vet_referral_count,
               count(*) FILTER (WHERE r.outcome = 'NO_MATCH')     AS no_match_count,
               count(*) FILTER (WHERE g.rec_id IS NULL)           AS pending_count,
               count(DISTINCT g.product_id)                       AS product_count
          FROM group_summary s
          JOIN account a ON a.account_id = s.requested_by
          LEFT JOIN group_summary_pet g ON g.summary_id = s.summary_id
          LEFT JOIN recommendation r ON r.rec_id = g.rec_id
         WHERE s.{column} = %s
         GROUP BY s.summary_id, a.name
         ORDER BY s.created_at DESC, s.summary_id DESC
        """,
        (target_id,),
    ).fetchall()
