"""FastAPI dependencies：目前登入的帳號與權限檢查。

每次請求都重新從資料庫讀取帳號（而不是相信 JWT 內的 role），帳號被停權、
角色或合作狀態改變都會立即生效。
"""
from fastapi import Depends, Header, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import security
from .db import transaction
from .errors import AppError, forbidden
from .repositories import accounts

_bearer = HTTPBearer(auto_error=False)

UNAUTHENTICATED = AppError(401, "UNAUTHENTICATED", "請先登入")


def _load(creds: HTTPAuthorizationCredentials | None):
    if creds is None:
        return None
    account_id = security.decode_token(creds.credentials)
    if account_id is None:
        return None
    with transaction() as conn:
        account = accounts.get_by_id(conn, account_id)
    if account is None or account["status"] in ("DELETED", "SUSPENDED"):
        return None
    return account


def optional_account(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)):
    """公開端點用：有登入就帶出帳號（供行為紀錄），沒有也不擋。"""
    return _load(creds)


def current_account(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)):
    account = _load(creds)
    if account is None:
        raise UNAUTHENTICATED
    return account


def require_role(*roles: str):
    def checker(account=Depends(current_account)):
        if account["role"] not in roles:
            raise forbidden()
        return account
    return checker


def require_active_staff(account=Depends(current_account)):
    """Staff 專屬功能：帳號已啟用，且所屬收容所為合作狀態。"""
    if account["role"] != "STAFF":
        raise forbidden()
    if account["status"] != "ACTIVE":
        raise forbidden("帳號尚未通過審核", "STAFF_PENDING")
    if account["partner_status"] != "APPROVED":
        raise forbidden("所屬收容所尚未成為合作夥伴", "SHELTER_NOT_PARTNER")
    return account


require_admin = require_role("ADMIN")


class Page:
    """列表端點共用的分頁參數。"""

    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
        self.page, self.page_size = page, page_size
        self.limit, self.offset = page_size, (page - 1) * page_size

    def wrap(self, items, total):
        return {"items": items, "total": total, "page": self.page, "page_size": self.page_size}


def session_id(x_session_id: str | None = Header(None, max_length=64)):
    """前端每個分頁產生一個 session id，行為紀錄用。"""
    return x_session_id
