// 資料庫代碼 -> 介面顯示文字

export const SPECIES: Record<string, string> = { DOG: "狗", CAT: "貓" };
export const CATEGORY: Record<string, string> = { DRY: "乾糧", WET: "濕糧", MILK: "奶粉" };
export const ACTIVITY: Record<string, string> = { LOW: "低", MEDIUM: "中", HIGH: "高", NA: "不分" };
export const SEX: Record<string, string> = { M: "公", F: "母", N: "未知" };
export const TFN: Record<string, string> = { T: "是", F: "否", N: "未知" };
export const BODYTYPE: Record<string, string> = { SMALL: "小型", MEDIUM: "中型", BIG: "大型" };
export const ANIMAL_AGE: Record<string, string> = { CHILD: "幼年", ADULT: "成年" };
export const ROLE: Record<string, string> = { USER: "一般使用者", STAFF: "收容所員工", ADMIN: "管理者" };
export const ACCOUNT_STATUS: Record<string, string> = {
  PENDING: "待審核", ACTIVE: "啟用", SUSPENDED: "停權", DELETED: "已刪除",
};
export const PARTNER_STATUS: Record<string, string> = {
  NONE: "尚未合作", PENDING: "審核中", APPROVED: "合作收容所", REJECTED: "申請未通過", SUSPENDED: "合作暫停",
};
export const CONDITION_CATEGORY: Record<string, string> = {
  HEALTH: "健康狀況", SPECIAL_NEED: "特殊需求", DIET_LIMIT: "飲食限制", ALLERGY: "食物過敏",
};
export const ADULT_SIZE: Record<string, string> = {
  XSMALL: "迷你（1–4 公斤）", SMALL: "小型（4–10 公斤）", MEDIUM: "中型（11–25 公斤）",
  LARGE: "大型（26–44 公斤）", GIANT: "超大型（45 公斤以上）",
};
export const ADULT_SIZE_SHORT: Record<string, string> = {
  XSMALL: "迷你", SMALL: "小型", MEDIUM: "中型", LARGE: "大型", GIANT: "超大型",
};
export const ENVIRONMENT: Record<string, string> = { INDOOR: "室內", OUTDOOR: "戶外／室內外皆有" };
export const PORTION_BASIS: Record<string, { text: string; color: string; tip: string }> = {
  GUIDE: { text: "依官網餵食表", color: "blue", tip: "份量取自 Royal Canin 官網的餵食表" },
  FORMULA: { text: "熱量公式估算（暫定）", color: "gold",
             tip: "官網餵食表不適用或超出表格範圍，改以熱量公式估算；係數為暫定值，建議向獸醫師確認" },
};
export const FEED_MODE: Record<string, string> = { DRY_ONLY: "只餵乾糧", MIXED: "乾濕混餵", WET_ONLY: "只餵濕糧" };
export const BODY_CONDITION: Record<string, string> = { IDEAL: "理想體重", OVERWEIGHT: "過重", NA: "—" };
export const BCS: Record<string, string> = { UNDER: "偏瘦", IDEAL: "理想", OVER: "偏胖" };
export const OUTCOME: Record<string, { text: string; color: string }> = {
  OK: { text: "有推薦", color: "green" },
  NO_MATCH: { text: "無符合產品", color: "orange" },
  VET_REFERRAL: { text: "轉介獸醫", color: "red" },
  PENDING: { text: "待補資料", color: "default" },
};
export const ATTRIBUTION =
  "本簡報/影片所使用之產品名稱與圖片，均引用自 Royal Canin 官方網站及電商平台公開資訊，僅作為學術/競賽開發與成果展示之用途。";
export const DISCLAIMER =
  "本作品提供之資訊僅供輔助參考，不能取代獸醫師之診斷、治療或專業建議。貓犬之健康與營養需求可能因個體狀況而異，" +
  "如有健康疑慮或需要調整飲食與照護方式，請諮詢合格獸醫師。";

export const ALLERGEN: Record<string, string> = {
  POULTRY: "禽肉", BEEF: "牛肉", PORK: "豬肉", FISH: "魚類", DAIRY: "乳製品",
  EGG: "蛋", WHEAT: "小麥", SOY: "大豆", CORN: "玉米",
};

export function formatAgeRange(min: number, max: number | null): string {
  const fmt = (m: number) => (m >= 12 && m % 12 === 0 ? `${m / 12} 歲` : `${m} 個月`);
  if (max === null) return min === 0 ? "全年齡" : `${fmt(min)}以上`;
  return `${fmt(min)}–${fmt(max)}`;
}

/** 犬產品適用體型；空陣列表示不限 */
export function formatSizes(sizes: string[]): string {
  return sizes.length ? sizes.map((x) => ADULT_SIZE_SHORT[x] ?? x).join("、") : "不限體型";
}

export function formatRange(min: number | null, max: number | null, unit: string): string {
  if (min === null) return "—";
  return max === null || max === min ? `${+min} ${unit}` : `${+min}–${+max} ${unit}`;
}

export function formatWeightRange(min: number | null, max: number | null): string | null {
  if (min === null && max === null) return null;
  if (min === null) return `${max} 公斤以下`;
  if (max === null) return `${min} 公斤以上`;
  return `${min}–${max} 公斤`;
}

export function formatPackWeight(grams: number): string {
  return grams >= 1000 ? `${+(grams / 1000).toFixed(2)} 公斤` : `${grams} 公克`;
}

export const formatPrice = (n: number | null | undefined) =>
  n === null || n === undefined ? "價格未提供" : `NT$ ${n.toLocaleString("zh-TW")}`;
