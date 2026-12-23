// 登入後才能使用的 API：寵物、健康紀錄、推薦、移轉、員工與管理者功能
import { api, cleanParams } from "./client";
import type {
  Account, Activity, AdultSize, Bcs, Category, Condition, Environment, Paged, ProductDetail, ProductSummary, Species, TFN,
} from "./types";

type Role = "USER" | "STAFF" | "ADMIN";

export interface Pet {
  pet_id: number;
  pet_name: string;
  breed_id: number;
  breed_name: string;
  species: Species;
  sex: "M" | "F" | "N";
  birth_date: string;
  birth_estimated: boolean;
  neutered: TFN;
  activity_level: Exclude<Activity, "NA">;
  adult_size: AdultSize | null;
  environment: Environment | null;
  expected_adult_weight_kg: number | null;
  status: "ACTIVE" | "DECEASED" | "DELETED";
  created_at: string;
  owner_id: number | null;
  shelter_id: number | null;
  shelter_name: string | null;
  source_animal_id: number | null;
  age_months: number;
  latest_weight_kg: number | null;
  latest_weight_at: string | null;
  latest_bcs: Bcs | null;
}

export interface PetInput {
  pet_name: string;
  breed_id: number;
  sex: "M" | "F" | "N";
  birth_date: string;
  birth_estimated: boolean;
  neutered: TFN;
  activity_level: Exclude<Activity, "NA">;
  adult_size: AdultSize | null;
  environment: Environment | null;
  expected_adult_weight_kg: number | null;
}

export interface PetRecord {
  recorded_at: string;
  weight_kg: number | null;
  bcs: Bcs | null;
  appetite: number | null;
  stool: number | null;
  activity: string | null;
  note: string | null;
  recorded_by_name: string;
  recorded_by_role: Role;
}

export interface PetCondition extends Condition {
  since_date: string;
  status: "ACTIVE" | "RESOLVED";
  note: string | null;
}

export interface Diet {
  diet_id: number;
  product_id: number | null;
  product_name: string | null;
  food_name: string | null;
  start_date: string;
  end_date: string | null;
  daily_grams: number;
  note: string | null;
  recorded_by_name: string;
  recorded_by_role: Role;
}

export interface Feedback {
  feedback_id: number;
  product_id: number;
  product_name: string;
  feedback_date: string;
  acceptance: number;
  comment: string | null;
}

export interface RecItem {
  rank_no: number;
  product_id: number;
  product_name: string;
  category: Category;
  image_url: string | null;
  status: string;
  daily_grams: number;
  /** GUIDE = 依官網餵食表；FORMULA = 熱量公式估算（係數暫定） */
  portion_basis: "GUIDE" | "FORMULA";
  reason: string;
  rule_code: string;
  monthly_cost: number | null;
  source_url: string | null;
}

export type Outcome = "OK" | "NO_MATCH" | "VET_REFERRAL";

export interface Recommendation {
  rec_id: number;
  pet_id: number;
  rec_time: string;
  budget: number | null;
  preferred_category: Category | null;
  weight_kg_used: number;
  age_month_used: number;
  activity_level_used: string;
  neutered_used: TFN;
  bcs_used: Bcs | null;
  adult_size_used: AdultSize | null;
  outcome: Outcome;
  model_version: string;
  requested_by_name: string;
  requested_by_role: Role;
  conditions: Condition[];
  items: RecItem[];
  warnings: string[];
  disclaimer: string;
  attribution: string;
  /** 只在剛產生的那次回應中：各原因被排除的產品數 */
  excluded?: Record<string, number>;
}

export interface RecSummary extends Omit<Recommendation, "conditions" | "items" | "pet_id" | "warnings" | "disclaimer"> {
  item_count: number;
  top_product: string | null;
}

export interface RecCompare {
  a: Recommendation;
  b: Recommendation;
  changed_fields: string[];
  conditions_added: string[];
  conditions_removed: string[];
  products: { product_id: number; product_name: string; rank_a: number | null; rank_b: number | null;
              daily_grams_a: number | null; daily_grams_b: number | null }[];
}

export interface SummaryPet {
  pet_id: number;
  pet_name: string;
  species: Species;
  status: Outcome | "PENDING";
  rec_id: number | null;
  rec_time: string | null;
  product_id: number | null;
  product_name: string | null;
  daily_grams: number | null;
  monthly_cost: number | null;
  cheaper_options: { product_id: number; product_name: string; daily_grams: number; monthly_cost: number; saving: number }[];
  warnings: string[];
}

export interface SummaryProduct {
  product_id: number;
  product_name: string;
  species: Species;
  pet_count: number;
  daily_grams: number;
  grams_30_days: number;
  monthly_cost: number | null;
}

export interface GroupSummary {
  summary_id: number;
  scope: "SHELTER" | "HOUSEHOLD";
  shelter_name: string | null;
  created_at: string;
  requested_by_name: string;
  budget: number | null;
  summary_text: string;
  model_version: string;
  pet_count: number;
  ok: number;
  vet_referral: number;
  no_match: number;
  pending: number;
  products: SummaryProduct[];
  monthly_cost: number | null;
  unknown_price_products: number;
  /** 部分產品沒有參考價時，總額只是部分加總 */
  price_partial: boolean;
  price_note: string | null;
  over_budget: number;
  pets: SummaryPet[];
  attention: { vet_referral: string[]; no_match: string[]; pending: string[] };
  disclaimer: string;
  attribution?: string;
  reused_recommendations?: number;
}

export interface SummaryListItem {
  summary_id: number;
  scope: "SHELTER" | "HOUSEHOLD";
  created_at: string;
  budget: number | null;
  requested_by_name: string;
  pet_count: number;
  ok_count: number;
  vet_referral_count: number;
  no_match_count: number;
  pending_count: number;
  product_count: number;
}

export interface Transfer {
  transfer_id: number;
  pet_id: number;
  pet_name: string;
  breed_name: string;
  species: Species;
  shelter_id: number;
  shelter_name: string;
  staff_name: string;
  adopter_name: string;
  adopter_email: string;
  created_at: string;
  status: "PENDING" | "ACCEPTED" | "REJECTED" | "CANCELLED";
  responded_at: string | null;
}

export interface Application {
  app_id: number;
  shelter_id: number;
  shelter_name: string;
  area_name: string;
  partner_status: string;
  applicant_name: string;
  applicant_email: string;
  submitted_at: string;
  proof_url: string | null;
  result: "PENDING" | "APPROVED" | "REJECTED";
  review_note: string | null;
  reviewed_at: string | null;
  reviewer_name: string | null;
}

export interface ShelterAnimal {
  animal_id: number;
  animal_subid: string;
  kind: string;
  variety: string | null;
  sex: string;
  bodytype: string;
  age: string | null;
  sterilization: string;
  open_date: string | null;
  album_file: string | null;
  pet_id: number | null;
  pet_name: string | null;
}

export interface SyncLog {
  sync_id: number;
  started_at: string;
  finished_at: string | null;
  status: "RUNNING" | "SUCCESS" | "PARTIAL" | "FAILED";
  rows_fetched: number;
  rows_upserted: number;
  rows_skipped: number;
  error_count: number;
  error_message: string | null;
  triggered_by_name: string | null;
}

export interface DataQuality {
  summary: Record<string, number>;
  shelters: { shelter_id: number; shelter_name: string; area_name: string; partner_status: string;
              open_animals: number; latest_source_update: string | null }[];
}

const data = <T>(p: Promise<{ data: T }>) => p.then((r) => r.data);

export const petApi = {
  list: (params: { page?: number; page_size?: number; q?: string } = {}) =>
    data(api.get<Paged<Pet>>("/pets", { params: cleanParams(params) })),
  get: (id: number) => data(api.get<Pet>(`/pets/${id}`)),
  create: (body: PetInput) => data(api.post<Pet>("/pets", body)),
  update: (id: number, body: Partial<PetInput> & { status?: "ACTIVE" | "DECEASED" }) =>
    data(api.patch<Pet>(`/pets/${id}`, body)),
  remove: (id: number) => api.delete(`/pets/${id}`).then(() => undefined),
  importAnimal: (body: { animal_id: number; pet_name?: string }) => data(api.post<Pet>("/pets/import", body)),

  records: (id: number) => data(api.get<PetRecord[]>(`/pets/${id}/records`)),
  addRecord: (id: number, body: Record<string, unknown>) => data(api.post<PetRecord>(`/pets/${id}/records`, body)),

  conditions: (id: number) => data(api.get<PetCondition[]>(`/pets/${id}/conditions`)),
  addCondition: (id: number, body: { condition_id: number; since_date?: string; note?: string }) =>
    data(api.post<PetCondition[]>(`/pets/${id}/conditions`, body)),
  setConditionStatus: (id: number, conditionId: number, status: "ACTIVE" | "RESOLVED") =>
    data(api.patch<PetCondition[]>(`/pets/${id}/conditions/${conditionId}`, { status })),

  diets: (id: number) => data(api.get<Diet[]>(`/pets/${id}/diets`)),
  addDiet: (id: number, body: Record<string, unknown>) => data(api.post<Diet[]>(`/pets/${id}/diets`, body)),
  endDiet: (id: number, dietId: number, end_date: string) =>
    data(api.patch<Diet[]>(`/pets/${id}/diets/${dietId}`, { end_date })),

  feedback: (id: number) => data(api.get<Feedback[]>(`/pets/${id}/feedback`)),
  addFeedback: (id: number, body: { product_id: number; acceptance: number; comment?: string }) =>
    data(api.post<Feedback[]>(`/pets/${id}/feedback`, body)),

  recommend: (id: number, body: { budget?: number; preferred_category?: Category }) =>
    data(api.post<Recommendation>(`/pets/${id}/recommendations`, body)),
  recommendations: (id: number) => data(api.get<RecSummary[]>(`/pets/${id}/recommendations`)),
};

export const recApi = {
  get: (id: number) => data(api.get<Recommendation>(`/recommendations/${id}`)),
  compare: (a: number, b: number) => data(api.get<RecCompare>("/recommendations/compare", { params: { a, b } })),
};

export const summaryApi = {
  list: () => data(api.get<SummaryListItem[]>("/summaries")),
  get: (id: number) => data(api.get<GroupSummary>(`/summaries/${id}`)),
  // 收容所動物多時需要一段時間（逐隻推薦），放寬逾時
  create: (budget?: number) => data(api.post<GroupSummary>("/summaries", cleanParams({ budget }), { timeout: 180_000 })),
};

export const transferApi = {
  incoming: () => data(api.get<Transfer[]>("/transfers/incoming")),
  accept: (id: number) => data(api.post<Transfer>(`/transfers/${id}/accept`)),
  reject: (id: number) => data(api.post<Transfer>(`/transfers/${id}/reject`)),
};

export const staffApi = {
  animals: (params: { page?: number; page_size?: number; only_unfiled?: boolean; q?: string }) =>
    data(api.get<Paged<ShelterAnimal>>("/staff/animals", { params: cleanParams(params) })),
  fileAnimal: (body: { animal_id: number; pet_name?: string }) => data(api.post<Pet>("/staff/animals/pet", body)),
  applications: () => data(api.get<Application[]>("/staff/applications")),
  submitApplication: (proof_url?: string) =>
    data(api.post<Application>("/staff/applications", cleanParams({ proof_url }))),
  transfers: (params: { page?: number; page_size?: number; status?: string }) =>
    data(api.get<Paged<Transfer>>("/staff/transfers", { params: cleanParams(params) })),
  createTransfer: (body: { pet_id: number; adopter_email: string }) => data(api.post<Transfer>("/staff/transfers", body)),
  cancelTransfer: (id: number) => data(api.post<Transfer>(`/staff/transfers/${id}/cancel`)),
};

export const adminApi = {
  applications: (params: { page?: number; page_size?: number; result?: string }) =>
    data(api.get<Paged<Application>>("/admin/applications", { params: cleanParams(params) })),
  review: (id: number, body: { result: "APPROVED" | "REJECTED"; note?: string }) =>
    data(api.post<Application>(`/admin/applications/${id}/review`, body)),
  accounts: (params: { page?: number; page_size?: number; role?: string; status?: string; q?: string }) =>
    data(api.get<Paged<Account>>("/admin/accounts", { params: cleanParams(params) })),
  setAccountStatus: (id: number, status: "ACTIVE" | "SUSPENDED") =>
    api.patch(`/admin/accounts/${id}`, { status }).then(() => undefined),
  setPartnerStatus: (shelterId: number, status: "SUSPENDED" | "APPROVED") =>
    data(api.patch(`/admin/shelters/${shelterId}/partner`, { status })),
  products: (params: { page?: number; page_size?: number; q?: string; species?: Species }) =>
    data(api.get<Paged<ProductSummary>>("/admin/products", { params: cleanParams(params) })),
  product: (id: number) => data(api.get<ProductDetail>(`/admin/products/${id}`)),
  createProduct: (body: Record<string, unknown>) => data(api.post<ProductDetail>("/admin/products", body)),
  updateProduct: (id: number, body: Record<string, unknown>) => data(api.patch<ProductDetail>(`/admin/products/${id}`, body)),
  discontinue: (id: number) => data(api.post<ProductDetail>(`/admin/products/${id}/discontinue`)),
  relist: (id: number) => data(api.post<ProductDetail>(`/admin/products/${id}/relist`)),
  addPackage: (id: number, body: { sku: string; unit_weight_g: number; unit_count: number; list_price?: number | null;
                                   price_source?: string; price_observed_at?: string }) =>
    data(api.post<ProductDetail>(`/admin/products/${id}/packages`, body)),
  updatePackage: (id: number, packageId: number, body: Record<string, unknown>) =>
    data(api.patch<ProductDetail>(`/admin/products/${id}/packages/${packageId}`, body)),
  syncLogs: (params: { page?: number; page_size?: number }) =>
    data(api.get<Paged<SyncLog>>("/admin/sync-logs", { params })),
  runSync: () => data(api.post<{ sync_id: number }>("/admin/sync/run")),
  quality: () => data(api.get<DataQuality>("/admin/animals/quality")),
};
