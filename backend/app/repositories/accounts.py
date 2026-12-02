"""ACCOUNT 相關 SQL。"""

# 權限檢查每次請求都會用到：一併帶出收容所的合作狀態，省去第二次查詢
ACCOUNT_COLUMNS = """
    a.account_id, a.shelter_id, a.name, a.email, a.phone, a.role, a.status, a.created_at,
    s.shelter_name, s.partner_status
"""


def get_by_id(conn, account_id):
    return conn.execute(
        f"""
        SELECT {ACCOUNT_COLUMNS}
          FROM account a
          LEFT JOIN shelter s ON s.shelter_id = a.shelter_id
         WHERE a.account_id = %s
        """,
        (account_id,),
    ).fetchone()


def get_login_by_email(conn, email):
    """登入用：多帶出 password_hash。"""
    return conn.execute(
        "SELECT account_id, role, status, password_hash FROM account WHERE email = %s",
        (email,),
    ).fetchone()


def get_password_hash(conn, account_id):
    row = conn.execute(
        "SELECT password_hash FROM account WHERE account_id = %s", (account_id,)
    ).fetchone()
    return row["password_hash"] if row else None


def insert(conn, *, name, email, password_hash, phone, role, status, shelter_id):
    return conn.execute(
        """
        INSERT INTO account (shelter_id, name, email, password_hash, phone, role, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING account_id
        """,
        (shelter_id, name, email, password_hash, phone, role, status),
    ).fetchone()["account_id"]


def update_profile(conn, account_id, *, name, phone):
    conn.execute(
        "UPDATE account SET name = %s, phone = %s WHERE account_id = %s",
        (name, phone, account_id),
    )


def update_password(conn, account_id, password_hash):
    conn.execute(
        "UPDATE account SET password_hash = %s WHERE account_id = %s",
        (password_hash, account_id),
    )


def soft_delete(conn, account_id):
    """帳號不做 DELETE：改狀態，保留其寵物、紀錄、移轉等歷史資料。"""
    conn.execute("UPDATE account SET status = 'DELETED' WHERE account_id = %s", (account_id,))


def count_active_pets(conn, account_id):
    return conn.execute(
        "SELECT count(*) AS n FROM pet WHERE owner_id = %s AND status = 'ACTIVE'", (account_id,)
    ).fetchone()["n"]
