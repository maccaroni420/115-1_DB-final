from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..deps import current_account
from ..services import summary

router = APIRouter(prefix="/summaries", tags=["飼料總結"])


class SummaryIn(BaseModel):
    budget: int | None = Field(None, gt=0, le=10_000_000, description="整體每月預算（新台幣元），超出時只提示")


@router.post("", status_code=201)
def create_summary(data: SummaryIn, account=Depends(current_account)):
    """員工：所屬收容所照顧中的所有動物；飼主：名下所有寵物。"""
    return summary.create(account, data.budget)


@router.get("")
def list_summaries(account=Depends(current_account)):
    return summary.list_mine(account)


@router.get("/{summary_id}")
def get_summary(summary_id: int, account=Depends(current_account)):
    return summary.get(account, summary_id)
