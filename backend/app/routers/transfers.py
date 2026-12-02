from fastapi import APIRouter, Depends

from ..deps import current_account
from ..services import transfer

router = APIRouter(prefix="/transfers", tags=["領養移轉"])


@router.get("/incoming")
def incoming(account=Depends(current_account)):
    """收到的移轉（待確認的排在前面）。"""
    return transfer.list_incoming(account)


@router.post("/{transfer_id}/accept")
def accept(transfer_id: int, account=Depends(current_account)):
    return transfer.accept(account, transfer_id)


@router.post("/{transfer_id}/reject")
def reject(transfer_id: int, account=Depends(current_account)):
    return transfer.reject(account, transfer_id)
