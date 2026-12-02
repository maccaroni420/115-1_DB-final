from typing import Literal

from pydantic import BaseModel, Field


class EventIn(BaseModel):
    """前端主動上報的行為事件（瀏覽、點擊）。搜尋事件由後端自行記錄。"""

    type: Literal["product_view", "animal_view", "rec_item_click"]
    payload: dict = Field(default_factory=dict)
