"""管理者（系統管理者與飼料供應商）功能：帳號、產品維護、分類。

D10：官網產品資料（成分、餵食表、產品特色、官方搭配、成分原文）由資料包載入，介面上唯讀；
管理者只維護產品主檔、包裝的價格與上下架、適用需求、適用品種與上下架狀態。
"""
import datetime as dt

from ..db import transaction
from ..errors import conflict, invalid, not_found
from ..repositories import admin as repo
from . import catalog


# ---------------------------------------------------------------- 帳號

def list_accounts(page, **filters):
    with transaction() as conn:
        return repo.list_accounts(conn, limit=page.limit, offset=page.offset, **filters)


def set_account_status(admin, account_id, status):
    """停權或恢復帳號。停權後該帳號的登入憑證立即失效（每次請求都重新檢查狀態）。"""
    if account_id == admin["account_id"]:
        raise conflict("SELF", "不能變更自己的帳號狀態")
    with transaction() as conn:
        target = repo.lock_account(conn, account_id)
        if target is None:
            raise not_found("帳號")
        if target["status"] == "DELETED":
            raise conflict("DELETED", "已刪除的帳號無法變更狀態")
        if target["status"] == "PENDING" and status == "ACTIVE":
            raise conflict("USE_APPLICATION", "待審核的員工帳號請在「申請審核」中核准其申請")
        repo.set_account_status(conn, account_id, status)


# ---------------------------------------------------------------- 產品

def _validate_ranges(fields):
    age_min, age_max = fields.get("age_min_month"), fields.get("age_max_month")
    if age_min is not None and age_max is not None and age_max < age_min:
        raise invalid("適用最高月齡不可小於最低月齡")


def create_product(data):
    fields = data.model_dump()
    _validate_ranges(fields)
    with transaction() as conn:
        product_id = repo.insert_product(conn, fields)
    return catalog.get_product(product_id, include_discontinued=True)


def update_product(product_id, data):
    fields = data.model_dump(exclude_unset=True)
    with transaction() as conn:
        if repo.lock_product(conn, product_id) is None:
            raise not_found("產品")
        # 上下限交叉檢查交給資料庫 CHECK（ck_product_age）
        repo.update_product(conn, product_id, fields)
    return catalog.get_product(product_id, include_discontinued=True)


def set_product_status(product_id, status):
    """下架不是刪除：推薦、飲食、回饋等歷史紀錄仍參照得到這項產品，只是不再被推薦。"""
    with transaction() as conn:
        if repo.update_product(conn, product_id, {"status": status}) == 0:
            raise not_found("產品")
    return catalog.get_product(product_id, include_discontinued=True)


def _price_fields(list_price, source, observed):
    """價格四個欄位同有同無：有價格時補上依據（PACKAGE）、來源與日期（預設今天），沒價格時全部清空。"""
    if list_price is None:
        return {"list_price": None, "price_basis": None, "price_source": None, "price_observed_at": None}
    return {"list_price": list_price, "price_basis": "PACKAGE", "price_source": source or "管理者輸入",
            "price_observed_at": observed or dt.date.today()}


def add_package(product_id, data):
    fields = data.model_dump()
    fields.update(_price_fields(fields.pop("list_price"), fields.pop("price_source"),
                                fields.pop("price_observed_at")))
    with transaction() as conn:
        if repo.lock_product(conn, product_id) is None:
            raise not_found("產品")
        repo.insert_package(conn, product_id, **fields)
    return catalog.get_product(product_id, include_discontinued=True)


def update_package(product_id, package_id, data):
    given = data.model_dump(exclude_unset=True)
    fields = {k: v for k, v in given.items() if k == "status" and v is not None}
    if "list_price" in given:
        fields.update(_price_fields(given["list_price"], given.get("price_source"), given.get("price_observed_at")))
    with transaction() as conn:
        if repo.update_package(conn, product_id, package_id, fields) == 0:
            raise not_found("包裝")
    return catalog.get_product(product_id, include_discontinued=True)


def set_product_conditions(product_id, items):
    with transaction() as conn:
        if repo.lock_product(conn, product_id) is None:
            raise not_found("產品")
        if len({i.condition_id for i in items}) != len(items):
            raise invalid("同一項需求不可重複")
        repo.replace_product_conditions(conn, product_id, [i.model_dump() for i in items])
    return catalog.get_product(product_id, include_discontinued=True)


def set_product_breeds(product_id, breed_ids):
    with transaction() as conn:
        if repo.lock_product(conn, product_id) is None:
            raise not_found("產品")
        repo.replace_product_breeds(conn, product_id, list(dict.fromkeys(breed_ids)))
    return catalog.get_product(product_id, include_discontinued=True)



# ---------------------------------------------------------------- 分類

def _check_condition(data):
    if (data.category == "ALLERGY") != (data.allergen_group is not None):
        raise invalid("只有「食物過敏」類別需要（也必須）指定過敏原類別", "ALLERGEN_GROUP")
    if data.vet_referral and data.category != "HEALTH":
        raise invalid("只有健康狀況類別可以設為「僅轉介獸醫」", "VET_REFERRAL_HEALTH_ONLY")


def list_conditions():
    with transaction() as conn:
        return repo.condition_usage(conn)


def create_condition(data):
    _check_condition(data)
    with transaction() as conn:
        return repo.insert_condition(conn, **data.model_dump())


def update_condition(condition_id, data):
    _check_condition(data)
    with transaction() as conn:
        row = repo.update_condition(conn, condition_id, **data.model_dump())
    if row is None:
        raise not_found("狀況")
    return row


def delete_condition(condition_id):
    with transaction() as conn:
        if repo.delete_condition(conn, condition_id) == 0:
            raise not_found("狀況")



# ---------------------------------------------------------------- 政府資料

def sync_overview(page):
    with transaction() as conn:
        logs, total = repo.list_sync_logs(conn, limit=page.limit, offset=page.offset)
        return logs, total


def data_quality():
    with transaction() as conn:
        return {"summary": repo.data_quality(conn), "shelters": repo.shelter_animal_counts(conn)}
