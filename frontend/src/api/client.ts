import axios, { AxiosError } from "axios";

const TOKEN_KEY = "petfeed.token";
const SESSION_KEY = "petfeed.session";

// 登入狀態存在 sessionStorage：每個瀏覽器分頁各自獨立，
// 同一個瀏覽器開兩個分頁就能登入不同帳號（展示併行控制時需要）。
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};

/** 每個分頁一個隨機 id，後端寫行為紀錄時用來串起同一次瀏覽。 */
export function sessionId(): string {
  let id = sessionStorage.getItem(SESSION_KEY);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(SESSION_KEY, id);
  }
  return id;
}

export const api = axios.create({
  baseURL: "/api",
  timeout: 20000,
  // 陣列參數送成 condition_ids=1&condition_ids=2（FastAPI 的格式）
  paramsSerializer: { indexes: null },
});

api.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  config.headers["X-Session-Id"] = sessionId();
  return config;
});

/** 後端統一的錯誤格式：{ error: { code, message } } */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

let onUnauthenticated: (() => void) | null = null;
export function setUnauthenticatedHandler(handler: () => void) {
  onUnauthenticated = handler;
}

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ error?: { code: string; message: string } }>) => {
    const status = error.response?.status ?? 0;
    const body = error.response?.data?.error;
    // 登入逾時或帳號被停權：清掉登入狀態（登入請求本身的 401 不算）
    if (status === 401 && tokenStore.get() && !error.config?.url?.startsWith("/auth/")) {
      onUnauthenticated?.();
    }
    const message =
      body?.message ?? (status === 0 ? "無法連線到伺服器" : `伺服器發生錯誤（${status}）`);
    return Promise.reject(new ApiError(status, body?.code ?? "UNKNOWN", message));
  },
);

/** 去掉空值，避免把 undefined / 空字串送成查詢參數。 */
export function cleanParams<T extends Record<string, unknown>>(params: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(params).filter(
      ([, v]) => v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0),
    ),
  ) as Partial<T>;
}
