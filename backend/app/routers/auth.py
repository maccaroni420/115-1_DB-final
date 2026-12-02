from fastapi import APIRouter, Depends, Response

from ..deps import current_account
from ..schemas.auth import LoginIn, PasswordIn, ProfileIn, RegisterIn
from ..services import auth

router = APIRouter(tags=["帳號"])


@router.post("/auth/register", status_code=201)
def register(data: RegisterIn):
    return auth.register(data)


@router.post("/auth/login")
def login(data: LoginIn):
    return auth.login(data)


@router.get("/me")
def me(account=Depends(current_account)):
    return account


@router.patch("/me")
def update_me(data: ProfileIn, account=Depends(current_account)):
    return auth.update_profile(account, data)


@router.post("/me/password", status_code=204)
def change_password(data: PasswordIn, account=Depends(current_account)):
    auth.change_password(account, data)
    return Response(status_code=204)


@router.delete("/me", status_code=204)
def delete_me(account=Depends(current_account)):
    auth.delete_account(account)
    return Response(status_code=204)
