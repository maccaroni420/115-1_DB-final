from typing import Literal

from fastapi import APIRouter, Depends, Query, Response

from ..deps import Page, require_admin
from ..schemas.admin import (
    AccountStatusIn, ConditionIn, GuideRowIn, IngredientPatch, PackageIn, PackagePatch, PartnerStatusIn,
    ProductConditionIn, ProductIn, ProductPatch, ReviewIn,
)
from ..services import admin, application, catalog, sync

# 整個 router 都需要 ADMIN；需要用到管理者身分的端點另外再取一次 account
router = APIRouter(prefix="/admin", tags=["管理者"], dependencies=[Depends(require_admin)])


# ---------------------------------------------------------------- 帳號與審核

@router.get("/accounts")
def list_accounts(page: Page = Depends(),
                  role: Literal["USER", "STAFF", "ADMIN"] | None = None,
                  status: Literal["PENDING", "ACTIVE", "SUSPENDED", "DELETED"] | None = None,
                  q: str | None = Query(None, max_length=50)):
    items, total = admin.list_accounts(page, role=role, status=status, q=q.strip() if q and q.strip() else None)
    return page.wrap(items, total)


@router.patch("/accounts/{account_id}", status_code=204)
def set_account_status(account_id: int, data: AccountStatusIn, me=Depends(require_admin)):
    admin.set_account_status(me, account_id, data.status)
    return Response(status_code=204)


@router.patch("/shelters/{shelter_id}/partner")
def set_partner_status(shelter_id: int, data: PartnerStatusIn):
    """停用（SUSPENDED）合作收容所，或恢復（APPROVED）被停用的收容所。"""
    return application.set_partner_status(shelter_id, data.status)


@router.get("/applications")
def list_applications(page: Page = Depends(),
                      result: Literal["PENDING", "APPROVED", "REJECTED"] | None = None):
    items, total = application.list_all(page, result)
    return page.wrap(items, total)


@router.post("/applications/{app_id}/review")
def review_application(app_id: int, data: ReviewIn, me=Depends(require_admin)):
    return application.review(me, app_id, data.result, data.note)


# ---------------------------------------------------------------- 產品

@router.get("/products")
def list_products(page: Page = Depends(), q: str | None = Query(None, max_length=50),
                  species: Literal["DOG", "CAT"] | None = None):
    """含已下架產品的完整清單。"""
    items, total = catalog.search_products(page, q=q.strip() if q and q.strip() else None,
                                           species=species, include_discontinued=True)
    return page.wrap(items, total)


@router.get("/products/{product_id}")
def get_product(product_id: int):
    return catalog.get_product(product_id, include_discontinued=True)


@router.post("/products", status_code=201)
def create_product(data: ProductIn):
    return admin.create_product(data)


@router.patch("/products/{product_id}")
def update_product(product_id: int, data: ProductPatch):
    return admin.update_product(product_id, data)


@router.post("/products/{product_id}/discontinue")
def discontinue_product(product_id: int):
    return admin.set_product_status(product_id, "DISCONTINUED")


@router.post("/products/{product_id}/relist")
def relist_product(product_id: int):
    return admin.set_product_status(product_id, "ON_SALE")


@router.post("/products/{product_id}/packages", status_code=201)
def add_package(product_id: int, data: PackageIn):
    return admin.add_package(product_id, data)


@router.patch("/products/{product_id}/packages/{package_id}")
def update_package(product_id: int, package_id: int, data: PackagePatch):
    return admin.update_package(product_id, package_id, data)


@router.put("/products/{product_id}/conditions")
def set_product_conditions(product_id: int, items: list[ProductConditionIn]):
    return admin.set_product_conditions(product_id, items)


@router.put("/products/{product_id}/breeds")
def set_product_breeds(product_id: int, breed_ids: list[int]):
    return admin.set_product_breeds(product_id, breed_ids)


@router.put("/products/{product_id}/feeding-guide")
def set_feeding_guide(product_id: int, rows: list[GuideRowIn]):
    return admin.set_feeding_guide(product_id, rows)


# ---------------------------------------------------------------- 分類

@router.get("/conditions")
def list_conditions():
    """所有狀況分類與被寵物、產品使用的次數。"""
    return admin.list_conditions()


@router.post("/conditions", status_code=201)
def create_condition(data: ConditionIn):
    return admin.create_condition(data)


@router.put("/conditions/{condition_id}")
def update_condition(condition_id: int, data: ConditionIn):
    return admin.update_condition(condition_id, data)


@router.delete("/conditions/{condition_id}", status_code=204)
def delete_condition(condition_id: int):
    admin.delete_condition(condition_id)
    return Response(status_code=204)


@router.patch("/ingredients/{ingredient_id}")
def set_ingredient_allergen(ingredient_id: int, data: IngredientPatch):
    return admin.set_ingredient_allergen(ingredient_id, data.allergen_group)


# ---------------------------------------------------------------- 政府資料同步

@router.get("/sync-logs")
def sync_logs(page: Page = Depends()):
    items, total = admin.sync_overview(page)
    return page.wrap(items, total)


@router.post("/sync/run", status_code=202)
def run_sync(me=Depends(require_admin)):
    """手動同步：立即回應 sync_id，同步在背景進行；已有同步在執行時回 409。"""
    return {"sync_id": sync.start(triggered_by=me["account_id"])}


@router.get("/animals/quality")
def data_quality():
    return admin.data_quality()
