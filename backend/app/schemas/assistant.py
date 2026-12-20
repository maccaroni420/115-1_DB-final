"""AI 助理（WP-AI）的請求格式。回應是給前端顯示的 dict，形狀見 docs/SPEC_AI.md §3。"""
from typing import Literal

from pydantic import BaseModel, Field


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=500)


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    pet_id: int | None = None
    history: list[HistoryItem] = Field(default_factory=list, max_length=6)


class ConfirmIn(BaseModel):
    """只收提案編號（在網址）與選擇題的答案；欄位內容一律用伺服器存好的版本。"""

    choices: dict[str, int] | None = None
