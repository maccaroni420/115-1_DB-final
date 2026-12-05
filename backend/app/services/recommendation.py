"""單隻寵物的飼料推薦引擎（規則與程式決定，LLM 只負責說明）。

對應專案文件「AI 飼料推薦系統」的九個階段：
  ① 資料收集   讀取寵物快照（月齡、最新體重與體態、成年後體型、活動量、絕育、進行中的狀況）
  ② 驗證       沒有體重、或未滿一歲的犬沒有成年後體型 -> 回傳待補資料（422），不產生推薦紀錄
  ③ 安全檢查   有進行中且「僅轉介獸醫」的狀況 -> outcome = VET_REFERRAL，不推薦任何飼料
  ④ 規則引擎   硬性篩選（上架、物種、月齡、犬的體型、絕育、生活環境、品種專用、過敏原）+ 規則表 rules-v3
  ⑥ 份量計算   官網餵食表為主（portion_basis = GUIDE），不適用或超出表格範圍時改用熱量公式
              （FORMULA，係數暫定）；兩者差異過大記錄到日誌
  ⑦ 預算篩選   每月費用 = 每日份量 × 30 × 最低每公克單價；有預算時，超出或沒有價格的產品排除
  ⑤ 排序       規則優先順序 -> 符合需求數 -> 偏好種類 -> 目前正在吃 -> 過去不喜歡的往後 -> 費用低
              （先算份量與預算、再排序取前 3 名，才不會因為前 3 名剛好超出預算而少推薦）
  ⑧ 解釋       reason_writer：LLM 改寫 + 程式驗證，失敗改用模板
  ⑨ 寫入       RECOMMENDATION、RECOMMENDATION_CONDITION、RECOMMENDATION_ITEM 同一個交易

交易邊界刻意切開：讀取用 REPEATABLE READ（同一個時間點的快照）；計算與 LLM 呼叫在交易之外
（LLM 可能花上數秒，不能佔著連線）；寫入是另一個交易，三張表全有或全無。
"""
import logging
import math

from psycopg import IsolationLevel

from ..db import transaction
from ..errors import AppError, invalid, not_found
from ..repositories import recommendations as repo
from . import pets as pet_service
from . import reason_writer, rules
from .catalog import ATTRIBUTION

log = logging.getLogger(__name__)

DISCLAIMER = ("本作品提供之資訊僅供輔助參考，不能取代獸醫師之診斷、治療或專業建議。貓犬之健康與營養需求"
              "可能因個體狀況而異，如有健康疑慮或需要調整飲食與照護方式，請諮詢合格獸醫師。")
ALLERGEN_LABEL = {
    "POULTRY": "禽肉", "BEEF": "牛肉", "PORK": "豬肉", "FISH": "魚類", "DAIRY": "乳製品",
    "EGG": "蛋", "WHEAT": "小麥", "SOY": "大豆", "CORN": "玉米",
}
MISSING_LABEL = {"weight": "體重紀錄", "adult_size": "成年後體型（未滿一歲的犬需要）"}


class DataRequired(AppError):
    """階段 ②：必要資料不足，不產生推薦紀錄。"""

    def __init__(self, missing: list[str]):
        super().__init__(422, "DATA_REQUIRED", "請先補齊：" + "、".join(MISSING_LABEL[m] for m in missing))
        self.details = {"missing": missing}


# ---------------------------------------------------------------- 生命階段與份量

def _life_stage(species, age_months):
    cfg = rules.load()["life_stage"]
    if age_months < cfg["young_max_month"][species]:
        return "young"
    if age_months >= cfg["senior_min_month"][species]:
        return "senior"
    return "adult"


def _age_text(months):
    if months < 12:
        return f"{months} 個月大"
    years, rest = divmod(months, 12)
    return f"{years} 歲" if rest == 0 else f"{years} 歲 {rest} 個月"


def _round_half_up(value):
    return int(math.floor(value + 0.5))


def _guide_rows(rows, snap, category):
    """依寵物狀態挑出可用的餵食表列（SPEC §7.4）。不符合寵物狀態的列一律不用。"""
    mode = "WET_ONLY" if category == "WET" else "DRY_ONLY"   # MIXED（乾濕混餵）v1 不使用
    rows = [r for r in rows if r["feed_mode"] == mode]
    if snap["bcs"] == "OVER":
        rows = [r for r in rows if r["body_condition"] == "OVERWEIGHT"]
    else:
        # 同一產品有「理想體重」表時只用它：資料包把「體重不足」表也標成 NA（例：2531），不能混用
        ideal = [r for r in rows if r["body_condition"] == "IDEAL"]
        rows = ideal or [r for r in rows if r["body_condition"] == "NA"]
    young = _life_stage(snap["species"], snap["age_months"]) == "young"
    rows = [r for r in rows if (r["age_month_min"] is not None) == young]
    for level in (snap["activity_level"], "NA", "MEDIUM"):
        chosen = [r for r in rows if r["activity_level"] == level]
        if chosen:
            return chosen
    return []


def _age_bucket(rows, age):
    """幼年：選月齡區間包含寵物月齡的那組列（多組時取最窄者），沒有則取距離最近者，同距離取較小月齡。"""
    buckets = {}
    for r in rows:
        lo = r["age_month_min"]
        hi = r["age_month_max"] if r["age_month_max"] is not None else lo
        buckets.setdefault((lo, hi), []).append(r)

    def key(b):
        lo, hi = b
        distance = lo - age if age < lo else max(0.0, age - hi)
        return (distance, hi - lo, lo)

    return buckets[min(buckets, key=key)] if buckets else []


def _portion_of_row(r, category, unit_weight_g):
    if category == "WET":
        return r["wet_pouch"] * unit_weight_g if r["wet_pouch"] and unit_weight_g else None
    if r["dry_g_min"] is None:
        return None
    return (r["dry_g_min"] + (r["dry_g_max"] if r["dry_g_max"] is not None else r["dry_g_min"])) / 2


def _interpolate(intervals, x):
    """intervals: [(lo, hi, y)]。x 落在某列區間內取該列；否則以相鄰兩列的中點線性內插；
    超出整張表的範圍回傳 None（交給熱量公式，不外插）。"""
    if not intervals or x < min(i[0] for i in intervals) or x > max(i[1] for i in intervals):
        return None
    inside = [i for i in intervals if i[0] <= x <= i[1]]
    if inside:
        best = min((hi - lo, lo) for lo, hi, _ in inside)
        ys = [y for lo, hi, y in inside if (hi - lo, lo) == best]
        return sum(ys) / len(ys)
    below_hi = max(hi for lo, hi, _ in intervals if hi < x)
    above_lo = min(lo for lo, hi, _ in intervals if lo > x)
    below = [((lo + hi) / 2, y) for lo, hi, y in intervals if hi == below_hi]
    above = [((lo + hi) / 2, y) for lo, hi, y in intervals if lo == above_lo]
    x0, y0 = below[0][0], sum(y for _, y in below) / len(below)
    x1, y1 = above[0][0], sum(y for _, y in above) / len(above)
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def grams_from_guide(rows, snap, product):
    """官網餵食表的每日份量（公克）；不適用或超出表格範圍回傳 None。"""
    category = product["category"]
    rows = _guide_rows(rows, snap, category)
    if not rows:
        return None
    if rows[0]["age_month_min"] is not None:
        rows = _age_bucket(rows, snap["age_months"])
    if any(r["expected_adult_weight_kg_min"] is not None for r in rows):
        dim = "expected_adult_weight_kg"
        x = snap.get("expected_adult_weight_kg")
        if x is None and snap["species"] == "DOG" and snap.get("adult_size"):
            x = rules.size_range(snap["adult_size"])["expected"]
        if x is None:
            return None
    elif any(r["body_weight_kg_min"] is not None for r in rows):
        dim, x = "body_weight_kg", float(snap["weight_kg"])
    else:  # 只依月齡的表：該月齡組的固定份量
        ys = [y for y in (_portion_of_row(r, category, product.get("unit_weight_g")) for r in rows) if y]
        return sum(ys) / len(ys) if ys else None
    intervals = []
    for r in rows:
        lo = r[f"{dim}_min"]
        y = _portion_of_row(r, category, product.get("unit_weight_g"))
        if lo is None or y is None:
            continue
        hi = r[f"{dim}_max"] if r[f"{dim}_max"] is not None else lo
        intervals.append((lo, hi, y))
    return _interpolate(intervals, float(x))


def grams_from_energy(snap, kcal_per_kg):
    """MER = 70 × 體重^0.75 × 生命階段 × 活動量 × 體態 係數（規則表中的暫定值）；份量 = MER ÷ 熱量密度。"""
    if not kcal_per_kg:
        return None
    energy = rules.load()["energy"]
    factors = energy["life_stage_factor"][snap["species"]]
    stage = _life_stage(snap["species"], snap["age_months"])
    if stage == "young":
        factor = factors["young_under_4m"] if snap["age_months"] < 4 else factors["young"]
    elif stage == "senior":
        factor = factors["senior"]
    else:
        factor = factors["adult_neutered"] if snap["neutered"] == "T" else factors["adult_intact"]
    factor *= energy["activity_factor"][snap["activity_level"]] * energy["bcs_factor"][snap["bcs"] or "IDEAL"]
    rer = 70 * float(snap["weight_kg"]) ** 0.75
    return rer * factor / float(kcal_per_kg) * 1000


def daily_grams(guide_rows, snap, product):
    """回傳（每日公克數, 'GUIDE' | 'FORMULA'）；兩種方法都算不出來回傳 (None, None)。"""
    guide = grams_from_guide(guide_rows, snap, product)
    energy = grams_from_energy(snap, product["kcal_per_kg"])
    tolerance = rules.load()["energy"]["cross_check_tolerance"]
    if guide and energy and abs(guide - energy) / energy > tolerance:
        log.warning("份量交叉檢查差異過大：產品 %s、寵物 %s，餵食表 %.0f g、公式 %.0f g",
                    product["rc_item_code"], snap["pet_id"], guide, energy)
    if guide and _round_half_up(guide) >= 1:
        return _round_half_up(guide), "GUIDE"
    if energy and _round_half_up(energy) >= 1:
        return _round_half_up(energy), "FORMULA"
    return None, None


# ---------------------------------------------------------------- 篩選、排序

def _evaluate(snap, conditions, candidates, guides, prices, budget, preferred_category):
    """純計算：硬篩選、規則表、份量、預算、排序。回傳（前 N 名, 排除統計）。"""
    allergens = {c["allergen_group"] for c in conditions if c["allergen_group"]}
    needs = {c["condition_code"] for c in conditions if not c["allergen_group"] and not c["vet_referral"]}
    names = {c["condition_code"]: c["condition_name"] for c in conditions}
    triggered = rules.matching_rules(snap["species"], needs)
    excluded = {"size": 0, "environment": 0, "allergy": 0, "rule": 0, "no_portion": 0, "no_price": 0,
                "over_budget": 0}
    guide_by_product = {}
    for g in guides:
        guide_by_product.setdefault(g["product_id"], []).append(g)

    results = []
    for p in candidates:
        if snap["species"] == "DOG" and p["sizes"] and snap["size_used"] not in p["sizes"]:
            excluded["size"] += 1
            continue
        if p["environment"] == "INDOOR" and snap.get("environment") != "INDOOR":
            excluded["environment"] += 1  # 生活環境未知時不推薦室內專用配方
            continue
        if allergens and (allergens & set(p["allergen_groups"]) or not p["has_ingredients"]):
            excluded["allergy"] += 1  # 含過敏原，或沒有成分資料無法確認
            continue
        selecting = [r for r in triggered if rules.rule_selects(r, p)]
        if not selecting:
            excluded["rule"] += 1  # 例如沒有特殊需求時，不推薦標示特定需求的配方
            continue
        rule = selecting[0]
        matched_codes = sorted({c for r in selecting for c in r["when"].get("has_condition", [])})
        grams, basis = daily_grams(guide_by_product.get(p["product_id"], []), snap, p)
        if grams is None:
            excluded["no_portion"] += 1
            continue
        per_gram = prices.get(p["product_id"])
        monthly = round(grams * 30 * per_gram) if per_gram is not None else None
        if budget is not None and monthly is None:
            excluded["no_price"] += 1
            continue
        if budget is not None and monthly > budget:
            excluded["over_budget"] += 1
            continue
        select_codes = rule["select"].get("product_condition", [])
        results.append({
            "product_id": p["product_id"], "product_name": p["product_name"], "category": p["category"],
            "rule_code": rule["rule_code"], "daily_grams": grams, "portion_basis": basis, "monthly_cost": monthly,
            "sort_key": (
                rule["priority"],
                -len(matched_codes),
                0 if preferred_category is None or p["category"] == preferred_category else 1,
                0 if p["is_current"] else 1,
                1 if p["own_acceptance"] is not None and p["own_acceptance"] <= 2 else 0,
                monthly if monthly is not None else math.inf,
                p["product_name"],
                p["product_id"],
            ),
            "fact": {
                "product_name": p["product_name"], "species": snap["species"],
                "age_text": _age_text(snap["age_months"]), "weight_kg": float(snap["weight_kg"]),
                "rule_code": rule["rule_code"], "matched": [names[c] for c in matched_codes if c in names],
                "basis": "、".join(sorted({p["need_basis"].get(c, "") for c in select_codes} - {""})) or "官網產品頁標示",
                "breed_match": p["breed_match"], "breed_name": snap["breed_name"],
                "neutered_formula": p["neutered_target"] == "NEUTERED",
                "indoor_formula": p["environment"] == "INDOOR",
                "excluded_allergens": [ALLERGEN_LABEL[a] for a in sorted(allergens)],
                "unknown_source_with_allergy": bool(allergens) and p["has_unknown_source"],
                "is_current": p["is_current"], "daily_grams": grams, "portion_basis": basis,
                "monthly_cost": monthly,
            },
        })
    results.sort(key=lambda r: r["sort_key"])
    top = results[: rules.load()["top_n"]]
    for rank, item in enumerate(top, start=1):
        item["rank_no"] = rank
    return top, excluded


# ---------------------------------------------------------------- 提示（安全護欄）

def warnings_for(conn, rec, conditions):
    """依推薦當下的快照產生提示。只依賴存下來的資料，所以查詢舊推薦時結果不變。"""
    out = []
    referral = [c["condition_name"] for c in conditions if c["vet_referral"]]
    health = [c["condition_name"] for c in conditions if c["category"] == "HEALTH" and not c["vet_referral"]]
    if referral:
        out.append(f"有需獸醫處理的狀況（{'、'.join(referral)}），系統不推薦飼料，請諮詢獸醫師。")
    if health:
        out.append(f"有健康狀況（{'、'.join(health)}），系統只推薦一般營養配方，請諮詢獸醫師。")
    stage = _life_stage(rec["species"], rec["age_month_used"])
    if stage == "young":
        out.append("幼年期的營養需求變化快，建議向獸醫師確認飲食安排。")
    if stage == "senior":
        out.append("老年期的營養需求可能改變，建議向獸醫師確認飲食安排。")
    if any(c["condition_code"] == "pregnant" for c in conditions):
        out.append("孕期或哺乳期的營養需求特殊，建議向獸醫師確認飲食安排。")
    items = rec.get("items") or []
    if any(i.get("portion_basis") == "FORMULA" for i in items):
        out.append("份量由熱量公式估算（係數暫定），建議向獸醫師確認。")
    if any(c["allergen_group"] for c in conditions) and items:
        unknown = repo.products_with_unknown_source(conn, [i["product_id"] for i in items])
        if unknown:
            out.append("部分推薦產品含來源未標示的成分（如「動物脂肪」），過敏寵物請留意並向獸醫師確認。")
    if rec["bcs_used"] in ("UNDER", "OVER"):
        out.append(f"體態評分為{'偏瘦' if rec['bcs_used'] == 'UNDER' else '偏胖'}，建議向獸醫師確認理想體重與份量。")
    cfg = rules.load()["warnings"]
    history = repo.weight_history(conn, rec["pet_id"], cfg["weight_change_days"], rec.get("rec_time"))
    if len(history) >= 2:
        first, last = history[0]["weight_kg"], history[-1]["weight_kg"]
        if first and abs(last - first) / first > cfg["weight_change_ratio"]:
            out.append(f"近 {cfg['weight_change_days']} 天體重由 {first:g} 公斤變為 {last:g} 公斤，"
                       "變化較大，建議向獸醫師確認。")
    if rec["neutered_used"] == "N":
        out.append("絕育狀態未知，未納入絕育專用配方；補上資料後可重新推薦。")
    if rec["outcome"] == "OK":
        out.append("若要更換飼料，建議以 7–10 天逐步混合新舊飼料替換，觀察食慾與糞便。")
    return out


# ---------------------------------------------------------------- 推薦流程

def _prepare(account, pet_id, as_of=None):
    """① 資料收集與 ② 驗證：回傳（快照, 進行中的狀況）。"""
    with transaction(IsolationLevel.REPEATABLE_READ) as conn:
        pet_service._authorize(conn, account, pet_id)
        snap = repo.snapshot(conn, pet_id, as_of)
        conditions = repo.active_conditions(conn, pet_id, as_of)
        missing = []
        if snap["weight_kg"] is None:
            missing.append("weight")
        young = _life_stage(snap["species"], snap["age_months"]) == "young"
        if snap["species"] == "DOG" and young and not snap["adult_size"]:
            missing.append("adult_size")
        if missing:
            raise DataRequired(missing)
        if snap["species"] == "DOG":
            snap["size_used"] = snap["adult_size"] if young else rules.size_of_weight(float(snap["weight_kg"]))
        else:
            snap["size_used"] = None
        if any(c["vet_referral"] for c in conditions):
            return snap, conditions, None
        candidates = repo.candidates(conn, {
            "pet_id": pet_id, "species": snap["species"], "breed_id": snap["breed_id"],
            "age_months": snap["age_months"], "neutered": snap["neutered"], "as_of": as_of,
        })
        ids = [c["product_id"] for c in candidates]
        guides = repo.feeding_guides(conn, ids) if ids else []
        prices = repo.cheapest_price_per_gram(conn, ids) if ids else {}
        return snap, conditions, (candidates, guides, prices)


def create(account, pet_id, *, budget=None, preferred_category=None, use_llm=True, as_of=None):
    """執行一次推薦並寫入紀錄。回傳 (rec_id, 排除統計)。

    as_of 只給合成資料產生器（etl/gen_synthetic.py）使用：以過去某個時間點的紀錄推薦，
    rec_time 記為該時間點。API 一律不帶（= 現在）。"""
    snap, conditions, data = _prepare(account, pet_id, as_of)

    # ③ 安全檢查：轉介獸醫時不推薦任何飼料
    if data is None:
        outcome, top, excluded, version = "VET_REFERRAL", [], {}, rules.version()
    else:
        top, excluded = _evaluate(snap, conditions, *data, budget, preferred_category)
        outcome = "OK" if top else "NO_MATCH"
        facts = [item["fact"] for item in top]
        reasons, version = reason_writer.write_reasons(facts, use_llm=use_llm)
        for item, reason, fact in zip(top, reasons, facts):
            note = "；含來源未標示的成分，過敏寵物請留意" if fact["unknown_source_with_allergy"] else ""
            item["reason"] = (reason.rstrip("。") + note + "。")[: reason_writer.MAX_REASON] if note else reason

    # ⑨ 寫入：三張表同一個交易；outcome 與項目數的一致性由延遲檢查的 trigger 把關
    with transaction() as conn:
        pet_service._authorize(conn, account, pet_id)  # 計算期間寵物可能已被移轉或刪除
        rec_id = repo.insert(conn, pet_id=pet_id, requested_by=account["account_id"], budget=budget,
                             preferred_category=preferred_category, snap=snap, outcome=outcome,
                             model_version=version, as_of=as_of)
        repo.insert_conditions(conn, rec_id, [c["condition_id"] for c in conditions])
        repo.insert_items(conn, rec_id, top)
    return rec_id, excluded


def recommend(account, pet_id, *, budget=None, preferred_category=None):
    rec_id, excluded = create(account, pet_id, budget=budget, preferred_category=preferred_category)
    with transaction() as conn:
        rec = _load(conn, rec_id)
    rec["excluded"] = excluded  # 「為何排除其他產品」只在當次顯示，不另外儲存
    return rec


def _load(conn, rec_id):
    rec = repo.get(conn, rec_id)
    if rec is None:
        raise not_found("推薦紀錄")
    rec["conditions"] = repo.list_conditions(conn, rec_id)
    rec["items"] = repo.list_items(conn, rec_id)
    for item in rec["items"]:
        per_gram = item.pop("price_per_gram")
        item["monthly_cost"] = round(item["daily_grams"] * 30 * per_gram) if per_gram is not None else None
    rec["warnings"] = warnings_for(conn, rec, rec["conditions"])
    rec["disclaimer"] = DISCLAIMER
    rec["attribution"] = ATTRIBUTION
    return rec


def get(account, rec_id):
    with transaction() as conn:
        rec = repo.get(conn, rec_id)
        if rec is None:
            raise not_found("推薦紀錄")
        pet_service._authorize(conn, account, rec["pet_id"])
        return _load(conn, rec_id)


def list_for_pet(account, pet_id):
    with transaction() as conn:
        pet_service._authorize(conn, account, pet_id)
        return repo.list_for_pet(conn, pet_id)


COMPARE_FIELDS = ["weight_kg_used", "age_month_used", "activity_level_used", "neutered_used", "bcs_used",
                  "adult_size_used", "budget", "preferred_category", "outcome"]


def compare(account, rec_a, rec_b):
    """並排比較兩次推薦：條件的差異，以及各產品在兩次中的名次。"""
    a, b = get(account, rec_a), get(account, rec_b)
    if a["pet_id"] != b["pet_id"]:
        raise invalid("只能比較同一隻寵物的兩次推薦", "DIFFERENT_PET")
    names = lambda rec: sorted(c["condition_name"] for c in rec["conditions"])
    rank = lambda rec: {i["product_id"]: i for i in rec["items"]}
    ra, rb = rank(a), rank(b)
    products = [{
        "product_id": pid,
        "product_name": (ra.get(pid) or rb[pid])["product_name"],
        "rank_a": ra[pid]["rank_no"] if pid in ra else None,
        "rank_b": rb[pid]["rank_no"] if pid in rb else None,
        "daily_grams_a": ra[pid]["daily_grams"] if pid in ra else None,
        "daily_grams_b": rb[pid]["daily_grams"] if pid in rb else None,
    } for pid in dict.fromkeys([*ra, *rb])]
    return {
        "a": a, "b": b,
        "changed_fields": [f for f in COMPARE_FIELDS if a[f] != b[f]],
        "conditions_added": sorted(set(names(b)) - set(names(a))),
        "conditions_removed": sorted(set(names(a)) - set(names(b))),
        "products": products,
    }
