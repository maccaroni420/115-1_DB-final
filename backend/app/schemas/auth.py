from typing import Literal

from pydantic import BaseModel, Field, field_validator

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    email: str = Field(max_length=100, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(None, max_length=20)
    # 管理者帳號不開放自行註冊
    role: Literal["USER", "STAFF"] = "USER"
    shelter_id: int | None = None
    proof_url: str | None = Field(None, max_length=255, pattern=r"^https?://",
                                  description="員工身分證明文件網址（員工註冊時附在申請中）")

    @field_validator("email")
    @classmethod
    def lower_email(cls, v):
        return v.strip().lower()


class LoginIn(BaseModel):
    email: str = Field(max_length=100)
    password: str = Field(max_length=128)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v):
        return v.strip().lower()


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    phone: str | None = Field(None, max_length=20)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
