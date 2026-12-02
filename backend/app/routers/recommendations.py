from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..deps import current_account
from ..services import recommendation

router = APIRouter(tags=["推薦"])


class RecommendIn(BaseModel):
    budget: int | None = Field(None, gt=0, le=1_000_000, description="每月預算（新台幣元）")
    preferred_category: Literal["DRY", "WET", "MILK"] | None = None


@router.post("/pets/{pet_id}/recommendations", status_code=201)
def create_recommendation(pet_id: int, data: RecommendIn, account=Depends(current_account)):
    return recommendation.recommend(account, pet_id, budget=data.budget,
                                    preferred_category=data.preferred_category)


@router.get("/pets/{pet_id}/recommendations")
def list_recommendations(pet_id: int, account=Depends(current_account)):
    return recommendation.list_for_pet(account, pet_id)


@router.get("/recommendations/compare")
def compare_recommendations(a: int, b: int, account=Depends(current_account)):
    return recommendation.compare(account, a, b)


@router.get("/recommendations/{rec_id}")
def get_recommendation(rec_id: int, account=Depends(current_account)):
    return recommendation.get(account, rec_id)
