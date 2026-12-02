"""建立展示用帳號（可重複執行）。帳號清單與測試密碼在 data/curated/demo_accounts.json。

依規格，每位員工註冊都會產生一筆 SHELTER_APPLICATION：
  * 啟用中的員工 -> 一筆已由第一位管理者核准的申請，收容所設為合作夥伴
  * 待審核的員工 -> 一筆審核中的申請，收容所（尚未合作者）設為 PENDING

用法：python etl/seed_demo.py
"""
from argon2 import PasswordHasher

from common import CURATED_DIR, connect, read_json


def seed(conn):
    cfg = read_json(CURATED_DIR / "demo_accounts.json")
    password_hash = PasswordHasher().hash(cfg["password"])
    created = 0
    with conn.transaction():
        conn.execute("UPDATE shelter SET partner_status = 'APPROVED' WHERE shelter_name = ANY(%s)",
                     (cfg["partner_shelters"],))
        ids = {}
        for a in cfg["accounts"]:
            shelter_id = None
            if a.get("shelter"):
                row = conn.execute("SELECT shelter_id FROM shelter WHERE shelter_name = %s", (a["shelter"],)).fetchone()
                if row is None:
                    print(f"  ! 找不到收容所「{a['shelter']}」，略過 {a['email']}（請先執行 gov_sync）")
                    continue
                shelter_id = row[0]
            cur = conn.execute(
                "INSERT INTO account (shelter_id, name, email, password_hash, role, status)"
                " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (email) DO NOTHING RETURNING account_id",
                (shelter_id, a["name"], a["email"], password_hash, a["role"], a.get("status", "ACTIVE")))
            row = cur.fetchone()
            if row:
                created += 1
                ids[a["email"]] = (row[0], shelter_id, a)

        admin_id = next((aid for aid, _, a in ids.values() if a["role"] == "ADMIN"), None)
        for account_id, shelter_id, a in ids.values():
            if a["role"] != "STAFF":
                continue
            if a.get("status", "ACTIVE") == "ACTIVE" and admin_id:
                conn.execute(
                    "INSERT INTO shelter_application (shelter_id, applicant_id, submitted_at, result,"
                    " reviewer_id, reviewed_at, review_note)"
                    " VALUES (%s, %s, now() - interval '7 days', 'APPROVED', %s, now() - interval '6 days',"
                    " '展示資料：身分已確認')", (shelter_id, account_id, admin_id))
            else:
                conn.execute("INSERT INTO shelter_application (shelter_id, applicant_id, proof_url)"
                             " VALUES (%s, %s, 'https://example.com/proof.pdf')", (shelter_id, account_id))
                conn.execute("UPDATE shelter SET partner_status = 'PENDING'"
                             " WHERE shelter_id = %s AND partner_status IN ('NONE', 'REJECTED')", (shelter_id,))
    return created, len(cfg["accounts"])


if __name__ == "__main__":
    with connect(autocommit=True) as conn:
        created, total = seed(conn)
        print(f"示範帳號：新建 {created} 個（共 {total} 個；已存在者略過）")
