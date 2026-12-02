"""統一的錯誤回應：{"error": {"code": "...", "message": "中文訊息"}}。

資料庫約束是最後一道防線：service 沒擋到的情況由這裡把 psycopg 錯誤轉成合適的
HTTP 狀態碼，而不是 500。
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import errors as pg


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        self.status, self.code, self.message, self.details = status, code, message, details
        super().__init__(message)


def not_found(what="資料"):
    return AppError(404, "NOT_FOUND", f"找不到{what}")


def conflict(code, message):
    return AppError(409, code, message)


def forbidden(message="沒有權限執行此操作", code="FORBIDDEN"):
    return AppError(403, code, message)


def invalid(message, code="INVALID"):
    return AppError(422, code, message)


# 約束名稱 -> 給使用者看的訊息（沒列到的用通用訊息）
UNIQUE_MESSAGES = {
    "uq_account_email": "此電子信箱已被註冊",
    "uq_pet_source_animal": "此動物已有平台寵物檔案",
    "uq_transfer_one_pending": "此寵物已有一筆待確認的移轉",
    "pet_record_pkey": "同一時間已有一筆紀錄，請稍後再試",
    "uq_product_rc_item_code": "此官網產品編號已存在",
    "uq_package_sku": "此商品條碼已存在",
    "uq_condition_name": "此狀況名稱已存在",
    "uq_ingredient_name": "此成分名稱已存在",
    "uq_breed_species_name": "此品種已存在",
}


def _body(code, message):
    return {"error": {"code": code, "message": message}}


def register(app: FastAPI):
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        body = _body(exc.code, exc.message)
        if exc.details:
            body["error"]["details"] = exc.details
        return JSONResponse(body, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = ".".join(str(p) for p in first["loc"] if p not in ("body", "query", "path"))
        return JSONResponse(_body("INVALID", f"欄位 {field} 不正確：{first['msg']}"), status_code=422)

    @app.exception_handler(pg.UniqueViolation)
    async def _unique(_: Request, exc: pg.UniqueViolation):
        name = exc.diag.constraint_name or ""
        return JSONResponse(_body("CONFLICT", UNIQUE_MESSAGES.get(name, "資料重複")), status_code=409)

    @app.exception_handler(pg.CheckViolation)
    async def _check(_: Request, exc: pg.CheckViolation):
        # trigger 以 23514 拋出並帶中文訊息；一般 CHECK 則回報約束名稱
        name = exc.diag.constraint_name or ""
        message = exc.diag.message_primary if name.startswith("trg_") else f"資料不符合規則（{name}）"
        return JSONResponse(_body("RULE_VIOLATION", message), status_code=422)

    @app.exception_handler(pg.NotNullViolation)
    async def _not_null(_: Request, exc: pg.NotNullViolation):
        return JSONResponse(_body("INVALID", f"欄位 {exc.diag.column_name} 不可為空"), status_code=422)

    @app.exception_handler(pg.ForeignKeyViolation)
    async def _fk(_: Request, exc: pg.ForeignKeyViolation):
        return JSONResponse(_body("REFERENCED", "參照的資料不存在，或此資料仍被其他紀錄使用"), status_code=409)

    @app.exception_handler(pg.LockNotAvailable)
    async def _lock(_: Request, exc: pg.LockNotAvailable):
        return JSONResponse(_body("BUSY", "資料正被其他人修改，請稍後再試"), status_code=409)

    @app.exception_handler(pg.SerializationFailure)
    async def _serialization(_: Request, exc: pg.SerializationFailure):
        return JSONResponse(_body("BUSY", "資料同時被修改，請重新操作"), status_code=409)
