from fastapi import APIRouter, Depends

from ..deps import current_account
from ..schemas.assistant import ConfirmIn, MessageIn
from ..services import assistant

router = APIRouter(tags=["AI 助理"])


@router.get("/assistant/status")
def status(account=Depends(current_account)):
    """沒有 LLM 金鑰、MongoDB 沒開，或不是飼主／收容所員工時 enabled=false（前端不顯示氣泡）。"""
    return {"enabled": assistant.enabled_for(account)}


@router.post("/assistant/messages")
def send_message(data: MessageIn, account=Depends(current_account)):
    """理解使用者的話並產生提案（尚未寫入）。回應：reply、pet、proposals、pet_choices。"""
    return assistant.handle_message(account, data)


@router.post("/assistant/proposals/{proposal_id}/confirm")
def confirm(proposal_id: str, data: ConfirmIn | None = None, account=Depends(current_account)):
    """確認提案：只收提案編號與選擇題答案，伺服器套用存好的內容並重新驗證與授權。"""
    return assistant.confirm(account, proposal_id, data or ConfirmIn())


@router.post("/assistant/proposals/{proposal_id}/cancel")
def cancel(proposal_id: str, account=Depends(current_account)):
    return assistant.cancel(account, proposal_id)
