import { api, cleanParams } from "./client";
import type {
  Account, AdultSize, AllergenGroup, AnimalDetail, AnimalSummary, Area, AuthResult, Breed, Category, Condition, Paged,
  ProductDetail, ProductSummary, Shelter, Species,
} from "./types";

// ---------------------------------------------------------------- 帳號

export interface RegisterInput {
  name: string;
  email: string;
  password: string;
  phone?: string;
  role: "USER" | "STAFF";
  shelter_id?: number;
  proof_url?: string;
}

export const authApi = {
  register: (data: RegisterInput) => api.post<AuthResult>("/auth/register", data).then((r) => r.data),
  login: (email: string, password: string) =>
    api.post<AuthResult>("/auth/login", { email, password }).then((r) => r.data),
  me: () => api.get<Account>("/me").then((r) => r.data),
  updateProfile: (data: { name: string; phone: string | null }) =>
    api.patch<Account>("/me", data).then((r) => r.data),
  changePassword: (data: { current_password: string; new_password: string }) =>
    api.post("/me/password", data).then(() => undefined),
  deleteAccount: () => api.delete("/me").then(() => undefined),
};

// ---------------------------------------------------------------- 產品

export interface ProductFilters {
  species?: Species;
  category?: Category;
  q?: string;
  age_month?: number;
  size?: AdultSize;
  environment?: "INDOOR" | "ANY";
  exclude_allergens?: AllergenGroup[];
  neutered?: boolean;
  breed_id?: number;
  condition_ids?: number[];
  price_min?: number;
  price_max?: number;
  sort?: "name" | "price_asc" | "price_desc" | "protein_desc";
  page?: number;
  page_size?: number;
}

export const productApi = {
  list: (filters: ProductFilters) =>
    api.get<Paged<ProductSummary>>("/products", { params: cleanParams({ ...filters }) }).then((r) => r.data),
  get: (id: number) => api.get<ProductDetail>(`/products/${id}`).then((r) => r.data),
};

// ---------------------------------------------------------------- 待領養動物

export interface AnimalFilters {
  kind?: string;
  variety?: string;
  sex?: "M" | "F" | "N";
  age?: "CHILD" | "ADULT";
  bodytype?: "SMALL" | "MEDIUM" | "BIG";
  sterilization?: "T" | "F" | "N";
  area_id?: number;
  shelter_id?: number;
  partner_only?: boolean;
  page?: number;
  page_size?: number;
}

export const animalApi = {
  list: (filters: AnimalFilters) =>
    api
      .get<Paged<AnimalSummary>>("/animals", {
        params: cleanParams({ ...filters, partner_only: filters.partner_only || undefined }),
      })
      .then((r) => r.data),
  get: (id: number) => api.get<AnimalDetail>(`/animals/${id}`).then((r) => r.data),
  kinds: () => api.get<{ kind: string; n: number }[]>("/animals/kinds").then((r) => r.data),
};

// ---------------------------------------------------------------- 參考資料

export const referenceApi = {
  breeds: (species?: Species) =>
    api.get<Breed[]>("/breeds", { params: cleanParams({ species }) }).then((r) => r.data),
  conditions: (category?: Condition["category"]) =>
    api.get<Condition[]>("/conditions", { params: cleanParams({ category }) }).then((r) => r.data),
  areas: () => api.get<Area[]>("/areas").then((r) => r.data),
  shelters: (area_id?: number) =>
    api.get<Shelter[]>("/shelters", { params: cleanParams({ area_id }) }).then((r) => r.data),
};
