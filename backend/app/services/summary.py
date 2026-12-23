"""收容所與家戶飼料總結：把單隻推薦擴大到一個群體。

Staff 針對所屬收容所目前照顧中的所有動物；User 針對自己名下的所有寵物。它是建立在單隻推薦
之上的彙整流程，不是另一套推薦邏輯（見專案文件「收容所與家戶飼料總結」）：

  1 取得對象      只含 ACTIVE 的寵物
  2 逐隻準備推薦  沒有體重（或幼犬沒有成年後體型）-> 待補資料，不產生推薦；
                  24 小時內有條件相同、不帶預算的推薦就沿用，否則重新執行單隻推薦（不帶預算）
  3 彙整產品      貪婪式集合覆蓋：反覆選出能涵蓋最多尚未指派寵物的產品
                  （同分選每月費用低者，再同分選排名較前者），讓使用的產品種類盡量少
  4 合計用量花費  每個產品的寵物數、每日合計、30 天用量與參考花費；價格未知的不計入合計
  5 需注意清單    轉介獸醫、無符合產品、待補資料、各寵物推薦中的提示
  6 重點摘要      LLM 撰寫並驗證，失敗改用模板
  7 寫入          GROUP_SUMMARY 與每隻寵物一列 GROUP_SUMMARY_PET，同一個交易

涵蓋寵物數、合計份量與費用都不另存，查詢時由 GROUP_SUMMARY_PET 與推薦項目彙算（第 4 步的
aggregate() 在產生與查詢時共用）。
"""
import math
from collections import defaultdict

from ..db import transaction
from ..deps import require_active_staff
from ..errors import forbidden, invalid, not_found
from ..repositories import recommendations as rec_repo
from ..repositories import summaries as repo
from . import reason_writer, recommendation, rules

REUSE_HOURS = 24
DAYS = 30


def _scope_of(account):
    if account["role"] == "STAFF":
        require_active_staff(account)
        return "SHELTER", account["shelter_id"]
    if account["role"] == "USER":
        return "HOUSEHOLD", account["account_id"]
    raise forbidden("只有收容所員工或飼主可以產生飼料總結")


# ---------------------------------------------------------------- 2 逐隻準備推薦

def _same_conditions(account, pet_id):
    """回傳可沿用的推薦編號；沒有則回傳 None。比對當次使用的條件與目前是否完全相同。"""
    with transaction() as conn:
        latest = rec_repo.latest_reusable(conn, pet_id, REUSE_HOURS)
        if latest is None:
            return None
        snap = rec_repo.snapshot(conn, pet_id)
        current = sorted(c["condition_id"] for c in rec_repo.active_conditions(conn, pet_id))
    if snap["weight_kg"] is None:
        return None
    young = recommendation._life_stage(snap["species"], snap["age_months"]) == "young"
    size = None
    if snap["species"] == "DOG":
        size = snap["adult_size"] if young else rules.size_of_weight(float(snap["weight_kg"]))
    same = (float(latest["weight_kg_used"]) == float(snap["weight_kg"])
            and latest["age_month_used"] == snap["age_months"]
            and latest["activity_level_used"] == snap["activity_level"]
            and latest["neutered_used"] == snap["neutered"]
            and latest["bcs_used"] == snap["bcs"]
            and latest["adult_size_used"] == size
            and list(latest["condition_ids"]) == current)
    return latest["rec_id"] if same else None


def _prepare_pet(account, pet):
    """回傳 (rec_id 或 None, 缺少的資料 或 None, 是否沿用)。"""
    reused = _same_conditions(account, pet["pet_id"])
    if reused is not None:
        return reused, None, True
    try:
        # 總結中的單隻推薦不帶預算（預算在彙整時處理），說明用模板以免逐隻呼叫 LLM
        rec_id, _ = recommendation.create(account, pet["pet_id"], use_llm=False)
        return rec_id, None, False
    except recommendation.DataRequired as exc:
        return None, exc.details["missing"], False


# ---------------------------------------------------------------- 3 彙整產品

def assign_products(ok_items: dict[int, list[dict]]) -> dict[int, int]:
    """貪婪式集合覆蓋。ok_items：{pet_id: 該寵物的前 3 名推薦項目}。回傳 {pet_id: 採用的 product_id}。"""
    assigned, remaining = {}, set(ok_items)
    while remaining:
        cover = defaultdict(list)
        for pet_id in remaining:
            for item in ok_items[pet_id]:
                cover[item["product_id"]].append((pet_id, item))

        def key(product_id):
            entries = cover[product_id]
            per_gram = entries[0][1]["per_gram"]
            monthly = sum(i["daily_grams"] for _, i in entries) * DAYS * per_gram if per_gram is not None else math.inf
            return (-len(entries), monthly, sum(i["rank_no"] for _, i in entries) / len(entries), product_id)

        best = min(cover, key=key)
        for pet_id, _ in cover[best]:
            assigned[pet_id] = best
            remaining.discard(pet_id)
    return assigned


# ---------------------------------------------------------------- 4–5 合計與需注意清單

def aggregate(entries: list[dict], budget: int | None) -> dict:
    """entries：每隻寵物一筆 {pet_id, pet_name, species, rec_id, outcome, rec_time, items, product_id,
    missing, warnings}。產生與查詢總結時共用。"""
    products, pets = {}, []
    for e in entries:
        chosen = next((i for i in e["items"] if i["product_id"] == e["product_id"]), None)
        monthly = round(chosen["daily_grams"] * DAYS * chosen["per_gram"]) if chosen and chosen["per_gram"] is not None else None
        cheaper = []
        if chosen:
            p = products.setdefault(chosen["product_id"], {
                "product_id": chosen["product_id"], "product_name": chosen["product_name"],
                "species": chosen["species"], "pet_count": 0, "daily_grams": 0,
                "price_known": chosen["per_gram"] is not None, "per_gram": chosen["per_gram"]})
            p["pet_count"] += 1
            p["daily_grams"] += chosen["daily_grams"]
            for alt in e["items"]:
                if alt["product_id"] != chosen["product_id"] and alt["per_gram"] is not None and monthly is not None:
                    alt_monthly = round(alt["daily_grams"] * DAYS * alt["per_gram"])
                    if alt_monthly < monthly:
                        cheaper.append({"product_id": alt["product_id"], "product_name": alt["product_name"],
                                        "daily_grams": alt["daily_grams"], "monthly_cost": alt_monthly,
                                        "saving": monthly - alt_monthly})
        status = "PENDING" if e["rec_id"] is None else e["outcome"]
        pets.append({
            "pet_id": e["pet_id"], "pet_name": e["pet_name"], "species": e["species"], "status": status,
            "rec_id": e["rec_id"], "rec_time": e["rec_time"], "missing": e.get("missing"),
            "product_id": chosen["product_id"] if chosen else None,
            "product_name": chosen["product_name"] if chosen else None,
            "daily_grams": chosen["daily_grams"] if chosen else None, "monthly_cost": monthly,
            "cheaper_options": sorted(cheaper, key=lambda c: c["monthly_cost"]),
            "warnings": e.get("warnings", []),
        })
    product_rows = []
    for p in products.values():
        cost = round(p["daily_grams"] * DAYS * p["per_gram"]) if p["price_known"] else None
        product_rows.append({**{k: v for k, v in p.items() if k not in ("per_gram", "price_known")},
                             "grams_30_days": p["daily_grams"] * DAYS, "monthly_cost": cost})
    product_rows.sort(key=lambda r: (-r["pet_count"], r["product_name"]))
    known = [r["monthly_cost"] for r in product_rows if r["monthly_cost"] is not None]
    total = sum(known) if known else None
    unknown = sum(1 for r in product_rows if r["monthly_cost"] is None)
    count = lambda status: sum(1 for p in pets if p["status"] == status)
    return {
        "pet_count": len(pets), "ok": count("OK"), "vet_referral": count("VET_REFERRAL"),
        "no_match": count("NO_MATCH"), "pending": count("PENDING"),
        "products": product_rows, "monthly_cost": total,
        "unknown_price_products": unknown,
        # SPEC §7.6：部分產品沒有參考價時，總額只是已知價格的部分合計
        "price_partial": unknown > 0 and total is not None,
        "price_note": "部分產品無參考價，總額僅供參考" if unknown and total is not None else None,
        "budget": budget,
        "over_budget": (total - budget) if budget is not None and total is not None and total > budget else 0,
        "pets": pets,
        "attention": {
            "vet_referral": [p["pet_name"] for p in pets if p["status"] == "VET_REFERRAL"],
            "no_match": [p["pet_name"] for p in pets if p["status"] == "NO_MATCH"],
            "pending": [p["pet_name"] for p in pets if p["status"] == "PENDING"],
        },
    }


def _llm_facts(agg):
    """交給摘要撰寫的結構化資料：只放總數與產品用量，不放個別寵物的健康紀錄。"""
    return {k: agg[k] for k in ("pet_count", "ok", "vet_referral", "no_match", "pending", "monthly_cost",
                                "unknown_price_products", "budget", "over_budget")} | {
        "products": [{k: p[k] for k in ("product_name", "pet_count", "daily_grams", "grams_30_days", "monthly_cost")}
                     for p in agg["products"][:8]]}


def _entries(conn, pet_rows, rec_ids, assignment, missing=None):
    recs = {r["rec_id"]: r for r in repo.recs_brief(conn, rec_ids)} if rec_ids else {}
    items = defaultdict(list)
    for item in (repo.items_for_recs(conn, rec_ids) if rec_ids else []):
        items[item["rec_id"]].append(item)
    entries = []
    for pet in pet_rows:
        rec = recs.get(pet["rec_id"])
        warnings = []
        if rec:
            full = rec_repo.get(conn, rec["rec_id"])
            # 換糧提醒對每隻都相同，總結中不逐隻列出
            warnings = [w for w in recommendation.warnings_for(conn, full, rec_repo.list_conditions(conn, rec["rec_id"]))
                        if not w.startswith("若要更換飼料")]
        entries.append({
            "pet_id": pet["pet_id"], "pet_name": pet["pet_name"], "species": pet["species"],
            "rec_id": pet["rec_id"], "outcome": rec["outcome"] if rec else None,
            "rec_time": rec["rec_time"] if rec else None, "items": items.get(pet["rec_id"], []),
            "product_id": assignment.get(pet["pet_id"]), "missing": (missing or {}).get(pet["pet_id"]),
            "warnings": warnings,
        })
    return entries


# ---------------------------------------------------------------- 產生、查詢

def create(account, budget=None):
    scope, target_id = _scope_of(account)
    with transaction() as conn:
        pets = repo.pets_in_scope(conn, scope, target_id)
    if not pets:
        raise invalid("目前沒有照顧中的寵物，無法產生總結", "NO_PETS")

    # 2 逐隻準備推薦（每隻各自的交易；推薦本身也會留下紀錄）
    prepared, missing, reused = [], {}, 0
    for pet in pets:
        rec_id, lacks, was_reused = _prepare_pet(account, pet)
        prepared.append({**pet, "rec_id": rec_id})
        reused += was_reused
        if lacks:
            missing[pet["pet_id"]] = lacks

    # 3–5 彙整（讀取推薦項目），6 撰寫摘要（交易之外）
    rec_ids = [p["rec_id"] for p in prepared if p["rec_id"] is not None]
    with transaction() as conn:
        entries = _entries(conn, prepared, rec_ids, {}, missing)
    ok_items = {e["pet_id"]: e["items"] for e in entries if e["outcome"] == "OK" and e["items"]}
    assignment = assign_products(ok_items)
    for e in entries:
        e["product_id"] = assignment.get(e["pet_id"])
    agg = aggregate(entries, budget)
    text, version = reason_writer.write_summary(_llm_facts(agg))

    # 7 寫入：同一個交易；trigger 會再確認每隻寵物此刻仍屬於這個範圍
    with transaction() as conn:
        summary_id = repo.insert_summary(conn, scope=scope, target_id=target_id,
                                         requested_by=account["account_id"], budget=budget,
                                         summary_text=text, model_version=version)
        repo.insert_summary_pets(conn, summary_id, [(e["pet_id"], e["rec_id"], e["product_id"]) for e in entries])
    result = get(account, summary_id)
    result["reused_recommendations"] = reused
    return result


def _authorize(account, summary):
    """總結只有該收容所的員工或該飼主本人可以查看（Admin 也不行）。"""
    if summary["scope"] == "SHELTER" and account["role"] == "STAFF" and account["shelter_id"] == summary["shelter_id"]:
        require_active_staff(account)
        return
    if summary["scope"] == "HOUSEHOLD" and account["account_id"] == summary["owner_id"]:
        return
    raise not_found("飼料總結")


def get(account, summary_id):
    with transaction() as conn:
        summary = repo.get(conn, summary_id)
        if summary is None:
            raise not_found("飼料總結")
        _authorize(account, summary)
        rows = repo.summary_pets(conn, summary_id)
        rec_ids = [r["rec_id"] for r in rows if r["rec_id"] is not None]
        entries = _entries(conn, rows, rec_ids, {r["pet_id"]: r["product_id"] for r in rows if r["product_id"]})
    return {**summary, **aggregate(entries, summary["budget"]), "disclaimer": recommendation.DISCLAIMER,
            "attribution": recommendation.ATTRIBUTION}


def list_mine(account):
    scope, target_id = _scope_of(account)
    with transaction() as conn:
        return repo.list_for(conn, scope, target_id)
