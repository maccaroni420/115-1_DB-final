import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Sex = Literal["M", "F", "N"]
TFN = Literal["T", "F", "N"]
Activity = Literal["LOW", "MEDIUM", "HIGH"]
Size = Literal["XSMALL", "SMALL", "MEDIUM", "LARGE", "GIANT"]
Bcs = Literal["UNDER", "IDEAL", "OVER"]
Environment = Literal["INDOOR", "OUTDOOR"]


def _not_future(value: dt.date | None, label: str):
    if value is not None and value > dt.date.today():
        raise ValueError(f"{label}不可晚於今天")
    return value


class PetIn(BaseModel):
    pet_name: str = Field(min_length=1, max_length=30)
    breed_id: int
    sex: Sex
    birth_date: dt.date
    birth_estimated: bool = False
    neutered: TFN
    activity_level: Activity
    adult_size: Size | None = Field(None, description="成年後體型（僅犬；未滿一歲的犬推薦時必填）")
    environment: Environment | None = Field(None, description="生活環境；未知時不推薦室內專用配方")
    expected_adult_weight_kg: float | None = Field(None, gt=0, lt=100, description="預期成年體重（選填，犬貓皆可）")

    @model_validator(mode="after")
    def check(self):
        _not_future(self.birth_date, "出生日期")
        return self


class PetPatch(BaseModel):
    pet_name: str | None = Field(None, min_length=1, max_length=30)
    breed_id: int | None = None
    sex: Sex | None = None
    birth_date: dt.date | None = None
    birth_estimated: bool | None = None
    neutered: TFN | None = None
    activity_level: Activity | None = None
    adult_size: Size | None = None
    environment: Environment | None = None
    expected_adult_weight_kg: float | None = Field(None, gt=0, lt=100)
    status: Literal["ACTIVE", "DECEASED"] | None = None

    @model_validator(mode="after")
    def check(self):
        _not_future(self.birth_date, "出生日期")
        return self


class ImportIn(BaseModel):
    """從政府資料匯入：只需要動物編號，其餘可覆寫系統推測的值。"""

    animal_id: int
    pet_name: str | None = Field(None, min_length=1, max_length=30)
    breed_id: int | None = None
    birth_date: dt.date | None = None
    activity_level: Activity = "MEDIUM"
    adult_size: Size | None = None
    environment: Environment | None = None
    expected_adult_weight_kg: float | None = Field(None, gt=0, lt=100)

    @model_validator(mode="after")
    def check(self):
        _not_future(self.birth_date, "出生日期")
        return self


class RecordIn(BaseModel):
    weight_kg: float | None = Field(None, gt=0, lt=1000)
    bcs: Bcs | None = Field(None, description="體態評分：偏瘦、理想、偏胖")
    appetite: int | None = Field(None, ge=1, le=5)
    stool: int | None = Field(None, ge=1, le=5)
    activity: Activity | None = None
    note: str | None = Field(None, max_length=200)

    @model_validator(mode="after")
    def at_least_one(self):
        if all(v is None or v == "" for v in (self.weight_kg, self.bcs, self.appetite, self.stool, self.activity, self.note)):
            raise ValueError("至少要填寫體重、體態或一項觀察")
        return self


class ConditionIn(BaseModel):
    condition_id: int
    since_date: dt.date | None = None
    note: str | None = Field(None, max_length=200)

    @model_validator(mode="after")
    def check(self):
        _not_future(self.since_date, "開始日期")
        return self


class ConditionPatch(BaseModel):
    status: Literal["ACTIVE", "RESOLVED"] | None = None
    note: str | None = Field(None, max_length=200)


class DietIn(BaseModel):
    product_id: int | None = None
    food_name: str | None = Field(None, max_length=50)
    start_date: dt.date
    end_date: dt.date | None = None
    daily_grams: float = Field(gt=0, lt=100000)
    note: str | None = Field(None, max_length=200)

    @model_validator(mode="after")
    def check(self):
        self.food_name = (self.food_name or "").strip() or None
        if self.product_id is None and self.food_name is None:
            raise ValueError("請選擇平台產品，或填寫食物名稱")
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("停止日期不可早於開始日期")
        _not_future(self.start_date, "開始日期")
        return self


class DietPatch(BaseModel):
    end_date: dt.date | None = None
    daily_grams: float | None = Field(None, gt=0, lt=100000)
    note: str | None = Field(None, max_length=200)


class FeedbackIn(BaseModel):
    product_id: int
    acceptance: int = Field(ge=1, le=5)
    comment: str | None = Field(None, max_length=300)


class FeedbackPatch(BaseModel):
    acceptance: int | None = Field(None, ge=1, le=5)
    comment: str | None = Field(None, max_length=300)
