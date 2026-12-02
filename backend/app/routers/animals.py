from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from .. import mongo
from ..db import get_conn
from ..deps import Page, optional_account, session_id
from ..repositories import animals as animals_repo
from ..services import catalog

router = APIRouter(tags=["待領養動物"])


@router.get("/animals")
def list_animals(
    background: BackgroundTasks,
    page: Page = Depends(),
    kind: str | None = Query(None, max_length=10, description="動物類型原始文字，如：狗、貓"),
    variety: str | None = Query(None, max_length=30, description="品種關鍵字"),
    sex: Literal["M", "F", "N"] | None = None,
    age: Literal["CHILD", "ADULT"] | None = None,
    bodytype: Literal["SMALL", "MEDIUM", "BIG"] | None = None,
    sterilization: Literal["T", "F", "N"] | None = None,
    area_id: int | None = None,
    shelter_id: int | None = None,
    partner_only: bool = Query(False, description="只看合作收容所"),
    account=Depends(optional_account),
    sid=Depends(session_id),
):
    filters = {
        "kind": kind, "variety": variety.strip() if variety and variety.strip() else None,
        "sex": sex, "age": age, "bodytype": bodytype, "sterilization": sterilization,
        "area_id": area_id, "shelter_id": shelter_id,
    }
    items, total = catalog.search_animals(page, partner_only=partner_only, **filters)
    used = {k: v for k, v in filters.items() if v is not None}
    if partner_only:
        used["partner_only"] = True
    background.add_task(mongo.log_event, "animal_search",
                        {"filters": used, "page": page.page, "result_count": total},
                        account=account, session_id=sid)
    return page.wrap(items, total)


@router.get("/animals/kinds")
def list_kinds(conn=Depends(get_conn)):
    """目前公告中的動物類型與數量（篩選選單用）。"""
    return animals_repo.list_kinds(conn)


@router.get("/animals/{animal_id}")
def get_animal(animal_id: int):
    return catalog.get_animal(animal_id)
