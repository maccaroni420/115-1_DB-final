from fastapi import APIRouter, BackgroundTasks, Depends, Response

from .. import mongo
from ..deps import optional_account, session_id
from ..schemas.events import EventIn

router = APIRouter(tags=["行為紀錄"])

# 每種事件只收這些欄位，且必須是整數，避免前端塞入任意內容
PAYLOAD_KEYS = {
    "product_view": ("product_id",),
    "animal_view": ("animal_id",),
    "rec_item_click": ("rec_id", "product_id", "rank_no", "pet_id"),
}


@router.post("/events", status_code=202)
def record_event(event: EventIn, background: BackgroundTasks,
                 account=Depends(optional_account), sid=Depends(session_id)):
    payload = {k: event.payload[k] for k in PAYLOAD_KEYS[event.type]
               if isinstance(event.payload.get(k), int) and not isinstance(event.payload.get(k), bool)}
    if payload:
        background.add_task(mongo.log_event, event.type, payload, account=account, session_id=sid)
    return Response(status_code=202)
