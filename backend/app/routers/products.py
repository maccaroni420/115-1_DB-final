from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from .. import mongo
from ..deps import Page, optional_account, session_id
from ..services import catalog

router = APIRouter(tags=["飼料產品"])

Species = Literal["DOG", "CAT"]
Category = Literal["DRY", "WET", "MILK"]
Sort = Literal["name", "price_asc", "price_desc", "protein_desc"]


@router.get("/products")
def list_products(
    background: BackgroundTasks,
    page: Page = Depends(),
    species: Species | None = None,
    category: Category | None = None,
    q: str | None = Query(None, max_length=50, description="產品名稱關鍵字"),
    age_month: int | None = Query(None, ge=0, le=400),
    weight_kg: float | None = Query(None, gt=0, le=150),
    neutered: bool | None = Query(None, description="寵物是否已絕育"),
    breed_id: int | None = None,
    condition_ids: list[int] | None = Query(None, description="特殊需求，需全部符合"),
    price_min: int | None = Query(None, ge=0),
    price_max: int | None = Query(None, ge=0),
    sort: Sort = "name",
    account=Depends(optional_account),
    sid=Depends(session_id),
):
    filters = {
        "species": species, "category": category, "q": q.strip() if q and q.strip() else None,
        "age_month": age_month, "weight_kg": weight_kg, "neutered": neutered,
        "breed_id": breed_id, "condition_ids": condition_ids,
        "price_min": price_min, "price_max": price_max,
    }
    items, total = catalog.search_products(page, sort=sort, **filters)
    # 行為資料：記錄使用者用了哪些條件、找到幾筆（回應送出後才寫入 MongoDB）
    used = {k: v for k, v in filters.items() if v is not None}
    background.add_task(mongo.log_event, "product_search",
                        {"filters": used, "sort": sort, "page": page.page, "result_count": total},
                        account=account, session_id=sid)
    return page.wrap(items, total)


@router.get("/products/{product_id}")
def get_product(product_id: int):
    return catalog.get_product(product_id)
