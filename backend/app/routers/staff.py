from typing import Literal

from fastapi import APIRouter, Depends, Query

from ..db import transaction
from ..deps import Page, current_account, require_active_staff
from ..repositories import admin as admin_repo
from ..schemas.admin import ApplicationIn, TransferIn
from ..schemas.pets import ImportIn
from ..services import application, pets, transfer

router = APIRouter(prefix="/staff", tags=["收容所員工"])


@router.get("/animals")
def shelter_animals(page: Page = Depends(), only_unfiled: bool = False,
                    q: str | None = Query(None, max_length=30), account=Depends(require_active_staff)):
    """所屬收容所公告中的政府資料動物，並標示是否已建立平台寵物檔案。"""
    with transaction() as conn:
        items, total = admin_repo.list_shelter_animals(
            conn, account["shelter_id"], limit=page.limit, offset=page.offset,
            only_unfiled=only_unfiled, q=q.strip() if q and q.strip() else None)
    return page.wrap(items, total)


@router.post("/animals/pet", status_code=201)
def create_pet_from_animal(data: ImportIn, account=Depends(require_active_staff)):
    return pets.create_from_shelter_animal(account, data)


@router.post("/applications", status_code=201)
def submit_application(data: ApplicationIn, account=Depends(current_account)):
    return application.submit(account, data.proof_url)


@router.get("/applications")
def my_applications(account=Depends(current_account)):
    return application.list_mine(account)


@router.post("/transfers", status_code=201)
def create_transfer(data: TransferIn, account=Depends(require_active_staff)):
    return transfer.create(account, data.pet_id, data.adopter_email)


@router.get("/transfers")
def shelter_transfers(page: Page = Depends(),
                      status: Literal["PENDING", "ACCEPTED", "REJECTED", "CANCELLED"] | None = None,
                      account=Depends(require_active_staff)):
    items, total = transfer.list_for_shelter(account, page, status)
    return page.wrap(items, total)


@router.post("/transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: int, account=Depends(require_active_staff)):
    return transfer.cancel(account, transfer_id)
