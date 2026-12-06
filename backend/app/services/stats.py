"""管理者統計（去識別化的彙總分析）與報告用分析的執行。

SQL 與 MongoDB pipeline 在 db/analysis/（見 repositories/stats.py）。這裡負責：
  * 哪些分析可以給管理者統計頁（只有彙總數字，不含個別寵物或飼主）
  * 在唯讀交易中執行、計時
  * 跨資料庫的合併（M2：MongoDB 點擊 ÷ PostgreSQL 曝光）與結果整理（M1 條件轉文字、M3 轉成 24 × 7 表）
"""
import datetime as dt
import time

from ..db import transaction
from ..errors import AppError, not_found
from ..repositories import stats as repo

# 管理者統計頁可看的分析（彙總、去識別化）
PUBLIC = [
    "a2_acceptance_by_condition", "a3_outcome_by_shelter", "a4_need_coverage_gap",
    "a5_adoption_throughput", "a6_portion_basis_by_product",
    "m1_zero_result_searches", "m2_ctr_by_rank", "m3_usage_by_hour",
]
# 含個別寵物，只在本機分析與報告使用
PRIVATE = ["a1_weight_anomalies"]
ALL = PRIVATE + PUBLIC

COLUMN_TITLES = {
    "pet_id": "寵物編號", "species": "物種", "caretaker": "照顧者", "age_month": "月齡",
    "kg_30d_ago": "約 30 天前體重（公斤）", "latest_kg": "最新體重（公斤）", "change_pct": "變化（%）",
    "level": "等級", "latest_date": "最新紀錄日", "flagged_pets": "符合條件寵物數",
    "condition_name": "健康狀況", "rank_no": "名次", "product_name": "產品", "feedbacks": "回饋數",
    "avg_acceptance": "平均接受度", "avg_all_pets": "同物種全體平均", "lift": "差異",
    "requester_group": "發起者", "recommendations": "推薦次數", "ok": "可推薦", "vet_referral": "轉介獸醫",
    "no_match": "無合適產品", "vet_referral_pct": "轉介獸醫（%）", "no_match_pct": "無合適產品（%）",
    "category": "類別", "pets": "寵物數", "usable_products": "可用產品數", "pets_per_product": "每項產品對應寵物數",
    "shelter_name": "收容所", "transfers": "移轉數", "accepted": "接受", "rejected": "拒絕",
    "cancelled": "取消", "pending": "待確認", "accept_rate_pct": "接受率（%）",
    "median_days_to_accept": "接受天數中位數", "accepted_last_90d": "最近 90 天接受",
    "has_feeding_guide": "有可用的官網餵食表", "recommended_items": "被推薦次數", "formula_items": "公式估算次數",
    "formula_pct": "公式估算比例（%）",
    "filters": "篩選條件", "searches": "搜尋次數", "distinct_accounts": "帳號數", "last_seen": "最近一次",
    "exposures": "曝光數（PostgreSQL）", "clicks": "點擊數（MongoDB）", "ctr_pct": "點擊率（%）",
    "hour": "時段",
}
WEEKDAYS = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]

FILTER_LABELS = {
    "q": "關鍵字", "species": "物種", "category": "類別", "age_month": "月齡", "size": "體型",
    "environment": "環境", "neutered": "絕育", "price_min": "最低價", "price_max": "最高價",
    "condition_ids": "需求", "exclude_allergens": "排除過敏原", "breed_id": "品種",
}
VALUE_LABELS = {
    "DOG": "狗", "CAT": "貓", "DRY": "乾糧", "WET": "濕糧", "MILK": "奶粉", "INDOOR": "室內", "ANY": "一般",
    "SMALL": "小型", "MEDIUM": "中型", "LARGE": "大型", "GIANT": "巨型", "T": "是", "F": "否",
}

MONGO_UNAVAILABLE = AppError(503, "MONGO_UNAVAILABLE", "行為資料庫（MongoDB）目前無法連線，請稍後再試")


def _meta(name):
    if name.startswith("m"):
        spec = repo.mongo_file(name)
        meta = {k: spec.get(k) for k in ("title", "purpose", "decision", "technique", "limits")}
        meta["source"] = "MongoDB＋PostgreSQL" if name == "m2_ctr_by_rank" else "MongoDB"
    else:
        _, header = repo.sql_file(name)
        meta = {k: header.get(k) for k in ("title", "purpose", "decision", "technique", "limits")}
        meta["source"] = "PostgreSQL"
    return {"name": name, **meta}


def catalog():
    return [_meta(n) for n in PUBLIC]


def _columns(keys):
    return [{"key": k, "title": COLUMN_TITLES.get(k, k)} for k in keys]


def _readable_filters(filters: dict, conditions: dict, allergens: dict) -> str:
    parts = []
    for key, value in (filters or {}).items():
        if key == "condition_ids":
            value = "、".join(conditions.get(c, str(c)) for c in value)
        elif key == "exclude_allergens":
            value = "、".join(allergens.get(a, a) for a in value)
        elif isinstance(value, list):
            value = "、".join(VALUE_LABELS.get(v, str(v)) for v in value)
        else:
            value = VALUE_LABELS.get(value, value)
        parts.append(f"{FILTER_LABELS.get(key, key)}：{value}")
    return "；".join(parts) or "（無條件）"


def _aggregate(name):
    try:
        docs = repo.aggregate(name)
    except Exception as exc:  # MongoDB 沒開或逾時
        raise MONGO_UNAVAILABLE from exc
    if docs is None:
        raise MONGO_UNAVAILABLE
    return docs


def _run_m1(conn):
    docs = _aggregate("m1_zero_result_searches")
    conditions, allergens = repo.condition_names(conn)
    rows = [{"filters": _readable_filters(d["filters"], conditions, allergens), "searches": d["searches"],
             "distinct_accounts": d["distinct_accounts"], "last_seen": d["last_seen"]} for d in docs]
    return ["filters", "searches", "distinct_accounts", "last_seen"], rows


def _run_m2(conn):
    docs = _aggregate("m2_ctr_by_rank")
    if not docs:
        return ["rank_no", "exposures", "clicks", "ctr_pct"], []
    since = min(d["first_ts"] for d in docs)
    until = max(d["last_ts"] for d in docs)
    _, exposure_rows = repo.run_sql(conn, "m2_ctr_by_rank_exposure", {"since": since, "until": until})
    exposures = {r["rank_no"]: r["exposures"] for r in exposure_rows}
    clicks = {d["rank_no"]: d["clicks"] for d in docs}
    rows = []
    for rank in sorted(set(exposures) | set(clicks)):
        shown, clicked = exposures.get(rank, 0), clicks.get(rank, 0)
        rows.append({"rank_no": rank, "exposures": shown, "clicks": clicked,
                     "ctr_pct": round(100 * clicked / shown, 1) if shown else None})
    return ["rank_no", "exposures", "clicks", "ctr_pct"], rows


def _run_m3(conn):
    docs = _aggregate("m3_usage_by_hour")
    grid = {(d["weekday"], d["hour"]): d["events"] for d in docs}
    rows = [{"hour": f"{h:02d}:00", **{WEEKDAYS[w - 1]: grid.get((w, h), 0) for w in range(1, 8)}}
            for h in range(24)]
    return ["hour", *WEEKDAYS], rows


SPECIAL = {"m1_zero_result_searches": _run_m1, "m2_ctr_by_rank": _run_m2, "m3_usage_by_hour": _run_m3}


def run(name, *, include_private=False):
    """執行一個分析，回傳 {中繼資料, columns, rows, elapsed_ms}。管理者 API 只能執行 PUBLIC。"""
    allowed = ALL if include_private else PUBLIC
    if name not in allowed:
        raise not_found("統計項目")
    start = time.perf_counter()
    with transaction() as conn:
        conn.execute("SET LOCAL transaction_read_only = on")
        conn.execute("SET LOCAL statement_timeout = '30s'")
        if name in SPECIAL:
            keys, rows = SPECIAL[name](conn)
        else:
            keys, rows = repo.run_sql(conn, name)
        synthetic = repo.has_synthetic_data(conn)
    return {**_meta(name), "columns": _columns(keys), "rows": rows, "synthetic_data": synthetic,
            "elapsed_ms": round((time.perf_counter() - start) * 1000),
            "generated_at": dt.datetime.now(dt.timezone.utc)}
