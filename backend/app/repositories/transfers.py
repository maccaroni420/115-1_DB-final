"""ADOPTION_TRANSFER 的 SQL。"""

TRANSFER_SELECT = """
SELECT t.transfer_id, t.pet_id, p.pet_name, b.breed_name, b.species, t.shelter_id, s.shelter_name,
       t.staff_id, st.name AS staff_name, t.adopter_id, ad.name AS adopter_name,
       ad.email AS adopter_email, t.created_at, t.status, t.responded_at
  FROM adoption_transfer t
  JOIN pet p      ON p.pet_id = t.pet_id
  JOIN breed b    ON b.breed_id = p.breed_id
  JOIN shelter s  ON s.shelter_id = t.shelter_id
  JOIN account st ON st.account_id = t.staff_id
  JOIN account ad ON ad.account_id = t.adopter_id
"""


def find_adopter(conn, email):
    return conn.execute(
        "SELECT account_id, role, status FROM account WHERE email = %s", (email,)
    ).fetchone()


def insert(conn, *, pet_id, shelter_id, staff_id, adopter_id):
    """同一隻寵物已有 PENDING 移轉時，由部分唯一索引 uq_transfer_one_pending 擋下。"""
    return conn.execute(
        """
        INSERT INTO adoption_transfer (pet_id, shelter_id, staff_id, adopter_id)
        VALUES (%s, %s, %s, %s)
        RETURNING transfer_id
        """,
        (pet_id, shelter_id, staff_id, adopter_id),
    ).fetchone()["transfer_id"]


def get(conn, transfer_id):
    return conn.execute(TRANSFER_SELECT + " WHERE t.transfer_id = %s", (transfer_id,)).fetchone()


def lock(conn, transfer_id):
    """鎖住移轉列。接受、拒絕、取消都先取得這把鎖，再檢查狀態是否仍為 PENDING，
    因此同時進行的兩個操作只有一個會成功（報告功能 O4）。"""
    return conn.execute(
        "SELECT transfer_id, pet_id, shelter_id, adopter_id, status FROM adoption_transfer"
        " WHERE transfer_id = %s FOR UPDATE",
        (transfer_id,),
    ).fetchone()


def set_status(conn, transfer_id, status):
    conn.execute(
        "UPDATE adoption_transfer SET status = %s, responded_at = now() WHERE transfer_id = %s",
        (status, transfer_id),
    )


def hand_over_pet(conn, pet_id, adopter_id):
    """把寵物從收容所交給領養人：同一個 UPDATE 同時改兩個欄位，滿足
    「owner_id 與 shelter_id 恰好一個非空」的 CHECK。健康與飲食紀錄跟著 pet_id，不需搬移。"""
    conn.execute(
        "UPDATE pet SET shelter_id = NULL, owner_id = %s WHERE pet_id = %s", (adopter_id, pet_id)
    )


def list_incoming(conn, adopter_id):
    return conn.execute(
        TRANSFER_SELECT + " WHERE t.adopter_id = %s ORDER BY (t.status = 'PENDING') DESC, t.created_at DESC",
        (adopter_id,),
    ).fetchall()


def list_by_shelter(conn, shelter_id, *, limit, offset, status=None):
    rows = conn.execute(
        "SELECT x.*, count(*) OVER () AS total FROM (" + TRANSFER_SELECT + """
         WHERE t.shelter_id = %(shelter_id)s
           AND (%(status)s::text IS NULL OR t.status = %(status)s)
        ) x ORDER BY x.created_at DESC, x.transfer_id DESC LIMIT %(limit)s OFFSET %(offset)s""",
        {"shelter_id": shelter_id, "status": status, "limit": limit, "offset": offset},
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    for r in rows:
        del r["total"]
    return rows, total
