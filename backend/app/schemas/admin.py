import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

Species = Literal["DOG", "CAT"]
Category = Literal["DRY", "WET", "MILK"]
Allergen = Literal["POULTRY", "BEEF", "PORK", "FISH", "DAIRY", "EGG", "WHEAT", "SOY", "CORN"]


class ProductIn(BaseModel):
    """產品主檔（D10：成分、餵食表、產品特色、官方搭配等官網資料由資料包載入，介面上唯讀）。"""
    rc_item_code: str = Field(min_length=1, max_length=10)
    model_code: str | None = Field(None, max_length=12)
    product_name: str = Field(min_length=1, max_length=50)
    species: Species
    category: Category
    age_min_month: int = Field(ge=0, le=400)
    age_max_month: int | None = Field(None, ge=0, le=400)
    neutered_target: Literal["ANY", "NEUTERED"] = "ANY"
    environment: Literal["ANY", "INDOOR"] = "ANY"
    protein_pct: float | None = Field(None, ge=0, le=100)
    fat_pct: float | None = Field(None, ge=0, le=100)
    fiber_pct: float | None = Field(None, ge=0, le=100)
    ash_pct: float | None = Field(None, ge=0, le=100)
    moisture_pct: float | None = Field(None, ge=0, le=100)
    nfe_pct: float | None = Field(None, ge=0, le=100)
    kcal_per_kg: float = Field(gt=0, lt=100000, description="熱量（kcal/kg）；份量的熱量公式需要")
    description: str | None = None
    image_url: str | None = Field(None, max_length=255)
    source_url: str | None = Field(None, max_length=255, pattern=r"^https?://")


class ProductPatch(BaseModel):
    product_name: str | None = Field(None, min_length=1, max_length=50)
    species: Species | None = None
    category: Category | None = None
    age_min_month: int | None = Field(None, ge=0, le=400)
    age_max_month: int | None = Field(None, ge=0, le=400)
    model_code: str | None = Field(None, max_length=12)
    neutered_target: Literal["ANY", "NEUTERED"] | None = None
    environment: Literal["ANY", "INDOOR"] | None = None
    protein_pct: float | None = Field(None, ge=0, le=100)
    fat_pct: float | None = Field(None, ge=0, le=100)
    fiber_pct: float | None = Field(None, ge=0, le=100)
    ash_pct: float | None = Field(None, ge=0, le=100)
    moisture_pct: float | None = Field(None, ge=0, le=100)
    nfe_pct: float | None = Field(None, ge=0, le=100)
    kcal_per_kg: float | None = Field(None, gt=0, lt=100000)
    description: str | None = None
    image_url: str | None = Field(None, max_length=255)
    source_url: str | None = Field(None, max_length=255, pattern=r"^https?://")


class PackageIn(BaseModel):
    sku: str = Field(pattern=r"^\d{8,14}$", description="商品條碼（EAN-13／GTIN-14）")
    unit_weight_g: int = Field(gt=0, le=100000, description="單包（罐）重量")
    unit_count: int = Field(1, ge=1, le=100, description="入數；乾糧為 1")
    list_price: float | None = Field(None, gt=0, le=1_000_000, description="參考價格；空值表示未提供")
    price_source: str | None = Field(None, max_length=30, description="價格來源，如 PChome 24h")
    price_observed_at: dt.date | None = None


class PackagePatch(BaseModel):
    """包裝只開放調整參考價格與上下架（D10）。list_price 送 null 表示清除價格。"""
    list_price: float | None = Field(None, gt=0, le=1_000_000)
    price_source: str | None = Field(None, max_length=30)
    price_observed_at: dt.date | None = None
    status: Literal["ON_SALE", "OFF_SHELF"] | None = None


class ProductConditionIn(BaseModel):
    condition_id: int
    basis: str = Field(min_length=1, max_length=100, description="適用依據，如：官網產品頁標示")



class ConditionIn(BaseModel):
    condition_code: str = Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9_]*$",
                                description="英文代碼，與官網需求代碼對齊，如 digestive_support")
    condition_name: str = Field(min_length=1, max_length=30)
    category: Literal["HEALTH", "SPECIAL_NEED", "DIET_LIMIT", "ALLERGY"]
    allergen_group: Allergen | None = None
    vet_referral: bool = Field(False, description="寵物有此狀況時不推薦飼料、改為轉介獸醫（僅 HEALTH）")



class AccountStatusIn(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED"]


class PartnerStatusIn(BaseModel):
    status: Literal["SUSPENDED", "APPROVED"]


class ReviewIn(BaseModel):
    result: Literal["APPROVED", "REJECTED"]
    note: str | None = Field(None, max_length=200)


class ApplicationIn(BaseModel):
    proof_url: str | None = Field(None, max_length=255, pattern=r"^https?://")


class TransferIn(BaseModel):
    pet_id: int
    adopter_email: str = Field(max_length=100)
