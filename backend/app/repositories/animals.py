"""SHELTER_ANIMAL（政府資料鏡像）查詢。"""

# 報告功能 O6：待領養動物篩選。合併 SHELTER、AREA，並標出是否已建立平台寵物檔案。
SEARCH = """
SELECT a.animal_id, a.animal_subid, a.kind, a.variety, a.sex, a.bodytype, a.colour, a.age,
       a.sterilization, a.status, a.open_date, a.album_file,
       s.shelter_id, s.shelter_name, s.partner_status, ar.area_id, ar.area_name,
       EXISTS (SELECT 1 FROM pet p WHERE p.source_animal_id = a.animal_id) AS has_pet_profile,
       count(*) OVER () AS total
  FROM shelter_animal a
  JOIN shelter s ON s.shelter_id = a.shelter_id
  JOIN area ar   ON ar.area_id   = s.area_id
 WHERE a.status = %(status)s
   AND (%(kind)s::text IS NULL OR a.kind = %(kind)s)
   AND (%(variety)s::text IS NULL OR a.variety ILIKE '%%' || %(variety)s || '%%')
   AND (%(sex)s::text IS NULL OR a.sex = %(sex)s)
   AND (%(age)s::text IS NULL OR a.age = %(age)s)
   AND (%(bodytype)s::text IS NULL OR a.bodytype = %(bodytype)s)
   AND (%(sterilization)s::text IS NULL OR a.sterilization = %(sterilization)s)
   AND (%(shelter_id)s::int IS NULL OR a.shelter_id = %(shelter_id)s)
   AND (%(area_id)s::int IS NULL OR s.area_id = %(area_id)s)
   AND (NOT %(partner_only)s OR s.partner_status = 'APPROVED')
 ORDER BY a.open_date DESC NULLS LAST, a.animal_id DESC
 LIMIT %(limit)s OFFSET %(offset)s
"""


def search(conn, *, limit, offset, **filters):
    params = {
        "status": "OPEN", "kind": None, "variety": None, "sex": None, "age": None,
        "bodytype": None, "sterilization": None, "shelter_id": None, "area_id": None,
        "partner_only": False, **filters, "limit": limit, "offset": offset,
    }
    rows = conn.execute(SEARCH, params).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total


def get(conn, animal_id):
    """單一動物的完整資料，含收容所聯絡方式與資料同步時間。"""
    return conn.execute(
        """
        SELECT a.*, s.shelter_name, s.address AS shelter_address, s.tel AS shelter_tel,
               s.partner_status, ar.area_id, ar.area_name,
               l.finished_at AS synced_at,
               (SELECT p.pet_id FROM pet p WHERE p.source_animal_id = a.animal_id) AS pet_id
          FROM shelter_animal a
          JOIN shelter s  ON s.shelter_id = a.shelter_id
          JOIN area ar    ON ar.area_id   = s.area_id
          JOIN sync_log l ON l.sync_id    = a.last_sync_id
         WHERE a.animal_id = %s
        """,
        (animal_id,),
    ).fetchone()


def list_kinds(conn):
    return conn.execute(
        "SELECT kind, count(*) AS n FROM shelter_animal WHERE status = 'OPEN' GROUP BY kind ORDER BY n DESC, kind"
    ).fetchall()
