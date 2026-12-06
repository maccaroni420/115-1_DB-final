"""收容所員工申請與審核、收容所合作狀態。

依規格，每位員工註冊時都會送出一筆 SHELTER_APPLICATION：
  * 收容所尚未合作（NONE／REJECTED）：這筆申請同時是收容所的合作申請，收容所改為 PENDING
  * 收容所已是合作夥伴（APPROVED）：只是新員工的加入申請
審核通過 -> 申請人帳號 ACTIVE；收容所尚非 APPROVED 時改為 APPROVED。
審核駁回 -> 申請人帳號維持 PENDING，可重新申請；收容所若仍在 PENDING 且沒有其他待審申請，改為 REJECTED。
已合作的收容所可由 Admin 停用（SUSPENDED）與恢復。SHELTER.partner_status 只代表目前狀態，
歷次申請、審核人、時間與意見都留在 SHELTER_APPLICATION。

併行控制：
  * 審核先以 FOR UPDATE 鎖住申請列再檢查是否仍為 PENDING，兩位管理者同時審核同一筆時只有一位成功。
  * 送出申請與審核都會鎖住收容所列再改它的狀態。上鎖順序固定為 申請 → 收容所 → 帳號。
"""
from ..db import demo_pause, transaction
from ..errors import conflict, forbidden, invalid, not_found
from ..repositories import applications as repo


def insert_application(conn, *, shelter_id, applicant_id, proof_url):
    """在呼叫端的交易中送出申請（註冊與重新申請共用）。"""
    shelter = repo.lock_shelter(conn, shelter_id)
    app_id = repo.insert(conn, shelter_id=shelter_id, applicant_id=applicant_id, proof_url=proof_url)
    if shelter["partner_status"] in ("NONE", "REJECTED"):
        repo.set_partner_status(conn, shelter_id, "PENDING")
    return app_id


def submit(account, proof_url):
    """被駁回的員工重新申請。帳號已啟用的員工不需要申請。"""
    if account["role"] != "STAFF":
        raise forbidden()
    if account["status"] != "PENDING":
        raise conflict("NOT_PENDING", "你的帳號已通過審核，不需要再申請")
    with transaction() as conn:
        if repo.has_pending_by_applicant(conn, account["account_id"]):
            raise conflict("APPLICATION_PENDING", "你已經有一筆審核中的申請")
        app_id = insert_application(conn, shelter_id=account["shelter_id"],
                                    applicant_id=account["account_id"], proof_url=proof_url)
        return repo.get(conn, app_id)


def list_mine(account):
    if account["role"] != "STAFF":
        raise forbidden()
    with transaction() as conn:
        return repo.list_by_shelter(conn, account["shelter_id"])


def list_all(page, result=None):
    with transaction() as conn:
        return repo.list_all(conn, result=result, limit=page.limit, offset=page.offset)


def review(admin, app_id, result, note):
    with transaction() as conn:
        app = repo.lock(conn, app_id)
        if app is None:
            raise not_found("申請")
        if app["result"] != "PENDING":
            raise conflict("ALREADY_REVIEWED", "這筆申請已經被審核過了")
        repo.set_result(conn, app_id, result=result, reviewer_id=admin["account_id"],
                        note=(note or "").strip() or None)
        shelter = repo.lock_shelter(conn, app["shelter_id"])
        if result == "APPROVED":
            if shelter["partner_status"] != "APPROVED":
                repo.set_partner_status(conn, app["shelter_id"], "APPROVED")
            repo.activate_account_if_pending(conn, app["applicant_id"])
        elif shelter["partner_status"] == "PENDING" and not repo.other_pending_for_shelter(
                conn, app["shelter_id"], app_id):
            repo.set_partner_status(conn, app["shelter_id"], "REJECTED")
        demo_pause(f"審核申請 {app_id}")
        return repo.get(conn, app_id)


def set_partner_status(shelter_id, status):
    """Admin 停用（SUSPENDED）合作收容所，或恢復（APPROVED）被停用的收容所。
    停用期間該所員工無法使用員工功能、不能發起移轉（require_active_staff 與 trigger 都會檢查）。"""
    with transaction() as conn:
        shelter = repo.lock_shelter(conn, shelter_id)
        if shelter is None:
            raise not_found("收容所")
        allowed_from = {"SUSPENDED": "APPROVED", "APPROVED": "SUSPENDED"}[status]
        if shelter["partner_status"] != allowed_from:
            raise invalid("只能停用合作中的收容所，或恢復被停用的收容所", "INVALID_PARTNER_TRANSITION")
        repo.set_partner_status(conn, shelter_id, status)
        return conn.execute(
            "SELECT shelter_id, shelter_name, partner_status FROM shelter WHERE shelter_id = %s", (shelter_id,)
        ).fetchone()
