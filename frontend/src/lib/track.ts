import { api } from "../api/client";

type EventType = "product_view" | "animal_view" | "rec_item_click";

/** 上報行為事件（寫入 MongoDB）。失敗一律忽略，不影響使用者操作。 */
export function track(type: EventType, payload: Record<string, number>) {
  api.post("/events", { type, payload }).catch(() => undefined);
}
