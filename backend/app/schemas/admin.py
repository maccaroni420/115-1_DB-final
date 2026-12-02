from typing import Literal

from pydantic import BaseModel, Field

Species = Literal["DOG", "CAT"]
Category = Literal["DRY", "WET", "MILK"]
Allergen = Literal["POULTRY", "BEEF", "PORK", "FISH", "DAIRY", "EGG", "WHEAT", "SOY", "CORN"]


class ProductIn(BaseModel):
    rc_item_code: str = Field(min_length=1, max_length=10)
    product_name: str = Field(min_length=1, max_length=50)
    species: Species
    category: Category
    age_min_month: int = Field(ge=0, le=400)
    age_max_month: int | None = Field(None, ge=0, le=400)
    weight_min_kg: float | None = Field(None, ge=0, lt=1000)
    weight_max_kg: float | None = Field(None, gt=0, lt=1000)
    neutered_target: Literal["ANY", "NEUTERED"] = "ANY"
    protein_pct: float | None = Field(None, ge=0, le=100)
    fat_pct: float | None = Field(None, ge=0, le=100)
    fiber_pct: float | None = Field(None, ge=0, le=100)
    ash_pct: float | None = Field(None, ge=0, le=100)
    moisture_pct: float | None = Field(None, ge=0, le=100)
    kcal_per_kg: float | None = Field(None, gt=0, lt=100000)
    description: str | None = None
    image_url: str | None = Field(None, max_length=255)


class ProductPatch(BaseModel):
    product_name: str | None = Field(None, min_length=1, max_length=50)
    species: Species | None = None
    category: Category | None = None
    age_min_month: int | None = Field(None, ge=0, le=400)
    age_max_month: int | None = Field(None, ge=0, le=400)
    weight_min_kg: float | None = Field(None, ge=0, lt=1000)
    weight_max_kg: float | None = Field(None, gt=0, lt=1000)
    neutered_target: Literal["ANY", "NEUTERED"] | None = None
    protein_pct: float | None = Field(None, ge=0, le=100)
    fat_pct: float | None = Field(None, ge=0, le=100)
    fiber_pct: float | None = Field(None, ge=0, le=100)
    ash_pct: float | None = Field(None, ge=0, le=100)
    moisture_pct: float | None = Field(None, ge=0, le=100)
    kcal_per_kg: float | None = Field(None, gt=0, lt=100000)
    description: str | None = None
    image_url: str | None = Field(None, max_length=255)


class PackageIn(BaseModel):
    sku: str = Field(pattern=r"^\d{8,13}$", description="商品條碼（EAN）")
    net_weight_g: int = Field(gt=0, le=100000)
    list_price: int | None = Field(None, gt=0, le=1_000_000, description="參考價格；空值表示未提供")


class PackagePatch(BaseModel):
    net_weight_g: int | None = Field(None, gt=0, le=100000)
    list_price: int | None = Field(None, gt=0, le=1_000_000)
    status: Literal["ON_SALE", "OFF_SHELF"] | None = None


class ProductConditionIn(BaseModel):
    condition_id: int
    basis: str = Field(min_length=1, max_length=100, description="適用依據，如：官網產品頁標示")


class GuideRowIn(BaseModel):
    body_weight_kg: float = Field(gt=0, lt=1000)
    activity_level: Literal["LOW", "MEDIUM", "HIGH", "NA"] = "NA"
    age_month: int = Field(0, ge=0, le=400)
    daily_grams: int = Field(gt=0, le=100000)


class ConditionIn(BaseModel):
    condition_code: str = Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9_]*$",
                                description="英文代碼，與官網需求代碼對齊，如 digestive_support")
    condition_name: str = Field(min_length=1, max_length=30)
    category: Literal["HEALTH", "SPECIAL_NEED", "DIET_LIMIT", "ALLERGY"]
    allergen_group: Allergen | None = None
    vet_referral: bool = Field(False, description="寵物有此狀況時不推薦飼料、改為轉介獸醫（僅 HEALTH）")


class IngredientPatch(BaseModel):
    allergen_group: Allergen | None = None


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
