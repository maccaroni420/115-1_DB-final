"""註冊、登入與帳號自助管理。"""
from .. import security
from ..db import transaction
from ..errors import AppError, conflict, forbidden, invalid
from ..repositories import accounts, reference
from . import application

BAD_CREDENTIALS = AppError(401, "BAD_CREDENTIALS", "電子信箱或密碼錯誤")


def register(data):
    """USER 註冊後立即可用。STAFF 帳號為 PENDING，並在同一個交易中送出一筆申請：
    收容所尚未合作時，這筆申請同時是收容所的合作申請；已合作時則是員工的加入申請。"""
    if data.role == "STAFF" and data.shelter_id is None:
        raise invalid("收容所員工註冊時必須選擇所屬收容所", "SHELTER_REQUIRED")
    shelter_id = data.shelter_id if data.role == "STAFF" else None
    status = "PENDING" if data.role == "STAFF" else "ACTIVE"

    with transaction() as conn:
        if shelter_id is not None and not reference.shelter_exists(conn, shelter_id):
            raise invalid("找不到所選的收容所", "SHELTER_NOT_FOUND")
        # email 重複由 UNIQUE 約束擋下（轉成 409），不先查再插以避免競爭條件
        account_id = accounts.insert(
            conn, name=data.name.strip(), email=data.email,
            password_hash=security.hash_password(data.password),
            phone=data.phone, role=data.role, status=status, shelter_id=shelter_id,
        )
        if data.role == "STAFF":
            application.insert_application(conn, shelter_id=shelter_id, applicant_id=account_id,
                                           proof_url=data.proof_url)
        account = accounts.get_by_id(conn, account_id)
    return {"token": security.create_token(account_id, data.role), "account": account}


def login(data):
    with transaction() as conn:
        row = accounts.get_login_by_email(conn, data.email)
        # 帳號不存在與密碼錯誤回同一個訊息，不洩漏信箱是否已註冊
        if row is None or not security.verify_password(data.password, row["password_hash"]):
            raise BAD_CREDENTIALS
        if row["status"] == "DELETED":
            raise BAD_CREDENTIALS
        if row["status"] == "SUSPENDED":
            raise forbidden("帳號已被停權", "SUSPENDED")
        account = accounts.get_by_id(conn, row["account_id"])
    return {"token": security.create_token(row["account_id"], row["role"]), "account": account}


def update_profile(account, data):
    with transaction() as conn:
        accounts.update_profile(conn, account["account_id"], name=data.name.strip(), phone=data.phone)
        return accounts.get_by_id(conn, account["account_id"])


def change_password(account, data):
    with transaction() as conn:
        current = accounts.get_password_hash(conn, account["account_id"])
        if not security.verify_password(data.current_password, current):
            raise AppError(401, "BAD_CREDENTIALS", "目前的密碼不正確")
        accounts.update_password(conn, account["account_id"], security.hash_password(data.new_password))


def delete_account(account):
    """軟刪除。仍擁有寵物檔案時不可刪除，避免寵物變成無人管理。"""
    with transaction() as conn:
        if accounts.count_active_pets(conn, account["account_id"]) > 0:
            raise conflict("HAS_PETS", "請先處理名下的寵物檔案後再刪除帳號")
        accounts.soft_delete(conn, account["account_id"])
