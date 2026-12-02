"""SHELTER_APPLICATION 與收容所合作狀態的 SQL。"""

APPLICATION_SELECT = """
SELECT a.app_id, a.shelter_id, s.shelter_name, ar.area_name, s.partner_status,
       a.applicant_id, ap.name AS applicant_name, ap.email AS applicant_email,
       a.submitted_at, a.proof_url, a.result, a.review_note, a.reviewed_at,
       a.reviewer_id, rv.name AS reviewer_name
  FROM shelter_application a
  JOIN shelter s  ON s.shelter_id = a.shelter_id
  JOIN area ar    ON ar.area_id = s.area_id
  JOIN account ap ON ap.account_id = a.applicant_id
  LEFT JOIN account rv ON rv.account_id = a.reviewer_id
"""


def lock_shelter(conn, shelter_id):
    return conn.execute(
        "SELECT shelter_id, partner_status FROM shelter WHERE shelter_id = %s FOR UPDATE", (shelter_id,)
    ).fetchone()


def set_partner_status(conn, shelter_id, status):
    conn.execute("UPDATE shelter SET partner_status = %s WHERE shelter_id = %s", (status, shelter_id))


def insert(conn, *, shelter_id, applicant_id, proof_url):
    return conn.execute(
        "INSERT INTO shelter_application (shelter_id, applicant_id, proof_url) VALUES (%s, %s, %s)"
        " RETURNING app_id",
        (shelter_id, applicant_id, proof_url),
    ).fetchone()["app_id"]


def get(conn, app_id):
    return conn.execute(APPLICATION_SELECT + " WHERE a.app_id = %s", (app_id,)).fetchone()


def lock(conn, app_id):
    """鎖住申請列；審核時先鎖再檢查是否仍為 PENDING（報告功能 O5）。"""
    return conn.execute(
        "SELECT app_id, shelter_id, applicant_id, result FROM shelter_application"
        " WHERE app_id = %s FOR UPDATE",
        (app_id,),
    ).fetchone()


def set_result(conn, app_id, *, result, reviewer_id, note):
    conn.execute(
        "UPDATE shelter_application SET result = %s, reviewer_id = %s, reviewed_at = now(),"
        " review_note = %s WHERE app_id = %s",
        (result, reviewer_id, note, app_id),
    )


def has_pending_by_applicant(conn, applicant_id):
    return conn.execute(
        "SELECT 1 FROM shelter_application WHERE applicant_id = %s AND result = 'PENDING'", (applicant_id,)
    ).fetchone() is not None


def other_pending_for_shelter(conn, shelter_id, app_id):
    return conn.execute(
        "SELECT 1 FROM shelter_application WHERE shelter_id = %s AND result = 'PENDING' AND app_id <> %s",
        (shelter_id, app_id),
    ).fetchone() is not None


def activate_account_if_pending(conn, account_id):
    conn.execute(
        "UPDATE account SET status = 'ACTIVE' WHERE account_id = %s AND status = 'PENDING'", (account_id,)
    )


def list_by_shelter(conn, shelter_id):
    return conn.execute(
        APPLICATION_SELECT + " WHERE a.shelter_id = %s ORDER BY a.submitted_at DESC, a.app_id DESC",
        (shelter_id,),
    ).fetchall()


def list_all(conn, *, result=None, limit, offset):
    rows = conn.execute(
        "SELECT x.*, count(*) OVER () AS total FROM (" + APPLICATION_SELECT + """
         WHERE %(result)s::text IS NULL OR a.result = %(result)s
        ) x ORDER BY (x.result = 'PENDING') DESC, x.submitted_at DESC, x.app_id DESC
          LIMIT %(limit)s OFFSET %(offset)s""",
        {"result": result, "limit": limit, "offset": offset},
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total
