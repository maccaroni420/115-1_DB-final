from typing import Literal

from fastapi import APIRouter, Depends

from ..db import get_conn
from ..repositories import reference

router = APIRouter(tags=["參考資料"])


@router.get("/breeds")
def breeds(species: Literal["DOG", "CAT"] | None = None, conn=Depends(get_conn)):
    return reference.list_breeds(conn, species)


@router.get("/conditions")
def conditions(
    category: Literal["HEALTH", "SPECIAL_NEED", "DIET_LIMIT", "ALLERGY"] | None = None,
    conn=Depends(get_conn),
):
    return reference.list_conditions(conn, category)


@router.get("/ingredients")
def ingredients(conn=Depends(get_conn)):
    return reference.list_ingredients(conn)


@router.get("/areas")
def areas(conn=Depends(get_conn)):
    return reference.list_areas(conn)


@router.get("/shelters")
def shelters(area_id: int | None = None, partner_only: bool = False, conn=Depends(get_conn)):
    return reference.list_shelters(conn, area_id, partner_only)
