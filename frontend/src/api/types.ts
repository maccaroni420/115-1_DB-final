export type Role = "USER" | "STAFF" | "ADMIN";
export type AccountStatus = "PENDING" | "ACTIVE" | "SUSPENDED" | "DELETED";
export type PartnerStatus = "NONE" | "PENDING" | "APPROVED" | "REJECTED" | "SUSPENDED";
export type Species = "DOG" | "CAT";
export type Category = "DRY" | "WET" | "MILK";
export type Activity = "LOW" | "MEDIUM" | "HIGH" | "NA";
export type TFN = "T" | "F" | "N";

export interface Account {
  account_id: number;
  shelter_id: number | null;
  name: string;
  email: string;
  phone: string | null;
  role: Role;
  status: AccountStatus;
  created_at: string;
  shelter_name: string | null;
  partner_status: PartnerStatus | null;
}

export interface AuthResult {
  token: string;
  account: Account;
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export type Environment = "INDOOR" | "OUTDOOR";
export type AllergenGroup = "POULTRY" | "BEEF" | "PORK" | "FISH" | "DAIRY" | "EGG" | "WHEAT" | "SOY" | "CORN";

export interface ProductSummary {
  product_id: number;
  rc_item_code: string;
  model_code: string | null;
  product_name: string;
  species: Species;
  category: Category;
  age_min_month: number;
  age_max_month: number | null;
  neutered_target: "ANY" | "NEUTERED";
  /** INDOOR = 官網標示室內專用 */
  environment: "ANY" | "INDOOR";
  protein_pct: number | null;
  fat_pct: number | null;
  kcal_per_kg: number;
  image_url: string | null;
  status: "ON_SALE" | "DISCONTINUED";
  min_price: number | null;
  package_count: number;
  /** 犬產品適用的成犬體型；空陣列 = 不限體型 */
  sizes: AdultSize[];
  breed_specific: boolean;
  conditions: string[];
}

export interface ProductPackage {
  package_id: number;
  sku: string;
  unit_weight_g: number;
  unit_count: number;
  net_weight_g: number;
  list_price: number | null;
  price_basis: "PACKAGE" | "DERIVED_PER_UNIT" | null;
  price_source: string | null;
  price_observed_at: string | null;
  status: "ON_SALE" | "OFF_SHELF";
}

export interface FeedingGuideRow {
  guide_no: number;
  feed_mode: "DRY_ONLY" | "MIXED" | "WET_ONLY";
  body_condition: "IDEAL" | "OVERWEIGHT" | "NA";
  activity_level: Activity;
  body_weight_kg_min: number | null;
  body_weight_kg_max: number | null;
  expected_adult_weight_kg_min: number | null;
  expected_adult_weight_kg_max: number | null;
  age_month_min: number | null;
  age_month_max: number | null;
  dry_g_min: number | null;
  dry_g_max: number | null;
  wet_pouch: number | null;
  source_text: string | null;
}

export interface ProductDetail extends Omit<ProductSummary, "min_price" | "package_count" | "breed_specific" | "conditions"> {
  fiber_pct: number | null;
  ash_pct: number | null;
  moisture_pct: number | null;
  nfe_pct: number | null;
  /** 官網成分與添加劑原文（不改寫） */
  composition_raw: string | null;
  additives_text: string | null;
  description: string | null;
  source_url: string | null;
  packages: ProductPackage[];
  ingredients: { seq_no: number; ingredient_id: number; ingredient_name: string; origin_unspecified: boolean;
                 allergen_groups: AllergenGroup[] }[];
  /** 官網「產品特色」原文（已依規則表排除療效、統計等內容） */
  benefits: { seq_no: number; label: string; description: string }[];
  /** 官方建議搭配（乾濕糧） */
  official_pairs: { product_id: number; product_name: string; category: Category; status: string }[];
  conditions: { condition_id: number; condition_code: string; condition_name: string; category: string; basis: string }[];
  breeds: Breed[];
  feeding_guide: FeedingGuideRow[];
  /** Royal Canin 要求的出處標示 */
  attribution: string;
}

export interface AnimalSummary {
  animal_id: number;
  animal_subid: string;
  kind: string;
  variety: string | null;
  sex: "M" | "F" | "N";
  bodytype: "SMALL" | "MEDIUM" | "BIG";
  colour: string | null;
  age: "CHILD" | "ADULT" | null;
  sterilization: TFN;
  status: string;
  open_date: string | null;
  album_file: string | null;
  shelter_id: number;
  shelter_name: string;
  partner_status: PartnerStatus;
  area_id: number;
  area_name: string;
  has_pet_profile: boolean;
}

export interface AnimalDetail extends Omit<AnimalSummary, "has_pet_profile"> {
  animal_place: string | null;
  bacterin: TFN;
  foundplace: string | null;
  title: string | null;
  remark: string | null;
  closed_date: string | null;
  source_updated_at: string;
  shelter_address: string | null;
  shelter_tel: string | null;
  synced_at: string | null;
  pet_id: number | null;
  supported_species: Species | null;
}

export interface Breed {
  breed_id: number;
  breed_code: string;
  species: Species;
  breed_name: string;
}

export interface Condition {
  condition_id: number;
  condition_code: string;
  condition_name: string;
  category: "HEALTH" | "SPECIAL_NEED" | "DIET_LIMIT" | "ALLERGY";
  allergen_group: string | null;
  /** 有此狀況時不推薦飼料、改為轉介獸醫 */
  vet_referral: boolean;
}

export type AdultSize = "XSMALL" | "SMALL" | "MEDIUM" | "LARGE" | "GIANT";
export type Bcs = "UNDER" | "IDEAL" | "OVER";

export interface Area {
  area_id: number;
  area_name: string;
}

export interface Shelter {
  shelter_id: number;
  shelter_name: string;
  address: string | null;
  tel: string | null;
  partner_status: PartnerStatus;
  area_id: number;
  area_name: string;
}
