import datetime as dt

from fastapi import APIRouter, Depends, Query, Response

from ..deps import Page, current_account
from ..schemas.pets import (
    ConditionIn, ConditionPatch, DietIn, DietPatch, FeedbackIn, FeedbackPatch, ImportIn, PetIn,
    PetPatch, RecordIn,
)
from ..services import pets

router = APIRouter(tags=["寵物與健康"])


@router.get("/pets")
def list_pets(page: Page = Depends(), q: str | None = Query(None, max_length=30),
              account=Depends(current_account)):
    """USER：自己的寵物。STAFF：所屬收容所照顧中的寵物。"""
    items, total = pets.list_mine(account, page, q.strip() if q and q.strip() else None)
    return page.wrap(items, total)


@router.post("/pets", status_code=201)
def create_pet(data: PetIn, account=Depends(current_account)):
    return pets.create(account, data)


@router.post("/pets/import", status_code=201)
def import_pet(data: ImportIn, account=Depends(current_account)):
    return pets.import_from_animal(account, data)


@router.get("/pets/{pet_id}")
def get_pet(pet_id: int, account=Depends(current_account)):
    return pets.get(account, pet_id)


@router.patch("/pets/{pet_id}")
def update_pet(pet_id: int, data: PetPatch, account=Depends(current_account)):
    return pets.update(account, pet_id, data)


@router.delete("/pets/{pet_id}", status_code=204)
def delete_pet(pet_id: int, account=Depends(current_account)):
    pets.delete(account, pet_id)
    return Response(status_code=204)


@router.get("/pets/{pet_id}/records")
def list_records(pet_id: int, date_from: dt.date | None = None, date_to: dt.date | None = None,
                 account=Depends(current_account)):
    return pets.list_records(account, pet_id, date_from, date_to)


@router.post("/pets/{pet_id}/records", status_code=201)
def add_record(pet_id: int, data: RecordIn, account=Depends(current_account)):
    return pets.add_record(account, pet_id, data)


@router.get("/pets/{pet_id}/conditions")
def list_conditions(pet_id: int, account=Depends(current_account)):
    return pets.list_conditions(account, pet_id)


@router.post("/pets/{pet_id}/conditions", status_code=201)
def add_condition(pet_id: int, data: ConditionIn, account=Depends(current_account)):
    return pets.add_condition(account, pet_id, data)


@router.patch("/pets/{pet_id}/conditions/{condition_id}")
def update_condition(pet_id: int, condition_id: int, data: ConditionPatch,
                     account=Depends(current_account)):
    return pets.update_condition(account, pet_id, condition_id, data)


@router.get("/pets/{pet_id}/diets")
def list_diets(pet_id: int, account=Depends(current_account)):
    return pets.list_diets(account, pet_id)


@router.post("/pets/{pet_id}/diets", status_code=201)
def add_diet(pet_id: int, data: DietIn, account=Depends(current_account)):
    return pets.add_diet(account, pet_id, data)


@router.patch("/pets/{pet_id}/diets/{diet_id}")
def update_diet(pet_id: int, diet_id: int, data: DietPatch, account=Depends(current_account)):
    return pets.update_diet(account, pet_id, diet_id, data)


@router.get("/pets/{pet_id}/feedback")
def list_feedback(pet_id: int, account=Depends(current_account)):
    return pets.list_feedback(account, pet_id)


@router.post("/pets/{pet_id}/feedback", status_code=201)
def add_feedback(pet_id: int, data: FeedbackIn, account=Depends(current_account)):
    return pets.add_feedback(account, pet_id, data)


@router.patch("/feedback/{feedback_id}")
def update_feedback(feedback_id: int, data: FeedbackPatch, account=Depends(current_account)):
    return pets.update_feedback(account, feedback_id, data)
