"""AI 助理（WP-AI）：用對話修改寵物檔案，流程是「提案 → 確認 → 寫入」。

1. 理解（assistant_llm）：LLM 把一句話轉成結構化的變更，只輸出文字層級的值。
2. 驗證與解析（本檔，程式）：寵物、品種、產品、狀況的比對；數值落地檢查（LLM 不能編數字）；
   既有 Pydantic 模型；合規過濾（轉介獸醫類狀況、備註必須是原文、禁用詞）。
3. 提案：存進 MongoDB（assistant_proposals，狀態 PENDING），前端顯示「舊值 → 新值」的卡片。
4. 寫入：使用者按確認後，原子領取提案，再呼叫既有的 services/pets.py（權限、約束、trigger 全部沿用）。

LLM 沒有任何寫入權限；逾時、沒有金鑰、輸出不合格一律降級成固定訊息，不會寫入任何東西。
驗證層都是純函式（輸入 Context），評測腳本不需要連資料庫。
"""
import datetime as dt
import logging
import re
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from ..config import settings
from ..db import transaction
from ..errors import AppError, forbidden, invalid
from ..repositories import pets as pet_repo
from ..repositories import reference
from ..schemas.pets import ConditionIn, ConditionPatch, DietIn, DietPatch, PetPatch, RecordIn
from . import assistant_llm, assistant_store, llm, rules
from . import pets as pet_service

log = logging.getLogger(__name__)

UNAVAILABLE = AppError(503, "ASSISTANT_UNAVAILABLE", "AI 助理目前無法使用，請改用頁面上的表單")

# ---------------------------------------------------------------- 固定模板（後端常數）

MSG_UNSUPPORTED = "我目前只能協助修改寵物資料、新增體重與觀察、健康狀況和飲食紀錄。"
MSG_FAILED = "我現在沒辦法處理這句話，請改用頁面上的表單。"
MSG_READY = "我整理了 {n} 項變更，請確認後才會寫入。"
MSG_CLARIFY = "可以再說清楚一點嗎？例如今天幾公斤、從哪天開始、每天餵幾公克。"
MSG_STAFF_NEED_PET = "請先打開該動物的檔案頁，再告訴我要記錄什麼。"
MSG_NO_PET = "你還沒有寵物檔案，請先到「我的寵物」新增。"
MSG_PICK_PET = "請問是哪一隻寵物？"
MSG_DONE = "已寫入。"
MSG_JIN = "請問是幾公斤？（「斤」請先換算成公斤）"
MSG_WEIGHT = "請問現在體重是幾公斤？"
MSG_GRAMS = "請問每天大約餵幾公克？"
MSG_FOOD = "請問是開始吃哪一種食物？"
MSG_TOO_MANY_PRODUCTS = "符合的產品太多，請說出完整的產品名稱。"
MSG_BREED = "我找不到這個品種，請改用頁面上的品種選單。"
MSG_CONDITION = "我不確定是哪一種健康狀況，請改用頁面上的健康狀況表單。"
MSG_NO_ACTIVE_DIET = "目前沒有進行中的飲食紀錄。"
MSG_DIET_NOT_FOUND = "找不到這項進行中的飲食，請確認名稱。"
MSG_END_BEFORE_START = "停止日期不可早於開始日期。"
MSG_SAME = "這些資料和目前的紀錄相同，不需要修改。"
MSG_ADULT_SIZE_DOG = "只有犬需要填寫成年後體型。"

WARN_DEFAULT_START = "開始日期預設為今天"
WARN_DEFAULT_SINCE = "開始日期預設為今天"
WARN_DEFAULT_END = "停止日期預設為今天"
WARN_FOOD_NAME = "平台產品中找不到，將以自填食物名稱記錄"
WARN_VET_REFERRAL = "記錄後，系統不會為這隻寵物產生飼料推薦（需由獸醫處理）"
WARN_ALREADY_ACTIVE = "這項狀況已在紀錄中，確認後會更新開始日期與備註"
NOTICE_VET = "已寫入。這項狀況需由獸醫決定飲食，系統不會為這隻寵物產生飼料推薦。"

TITLES = {
    "add_record": "新增體重與觀察紀錄", "update_pet": "修改寵物資料", "add_condition": "新增健康狀況",
    "resolve_condition": "標記狀況已改善", "add_diet": "新增飲食紀錄", "end_diet": "停止飲食",
}

# ---------------------------------------------------------------- 給人看的欄位與值（卡片的舊值 → 新值）

FIELD_LABELS = {
    "pet_name": "名字", "breed_id": "品種", "neutered": "絕育", "activity_level": "平常活動量",
    "environment": "生活環境", "birth_date": "出生日期", "expected_adult_weight_kg": "預期成年體重",
    "adult_size": "成年體型", "weight_kg": "體重", "bcs": "體態", "appetite": "食慾", "stool": "便便",
    "activity": "今天活動量", "note": "備註", "condition": "健康狀況", "since_date": "開始日期",
    "food": "食物", "product_id": "產品", "daily_grams": "每日份量", "start_date": "開始日期",
    "diet_id": "飲食", "end_date": "停止日期",
}
_ACTIVITY = {"LOW": "低", "MEDIUM": "中", "HIGH": "高"}
ENUM_LABELS = {
    "neutered": {"T": "已絕育", "F": "未絕育", "N": "不確定"},
    "activity_level": _ACTIVITY,
    "activity": _ACTIVITY,
    "environment": {"INDOOR": "室內", "OUTDOOR": "戶外"},
    "adult_size": {"XSMALL": "迷你型", "SMALL": "小型", "MEDIUM": "中型", "LARGE": "大型", "GIANT": "巨型"},
    "bcs": {"UNDER": "偏瘦", "IDEAL": "理想", "OVER": "偏胖"},
}
SCORE_WORDS = {1: "很差", 2: "偏差", 3: "普通", 4: "不錯", 5: "很好"}
INFERRED_FIELDS = {"bcs", "appetite", "stool", "activity"}  # 口語推估的欄位，卡片標「AI 推估」


def _show(field: str, value) -> str | None:
    if value is None:
        return None
    if field in ENUM_LABELS:
        return ENUM_LABELS[field].get(value, str(value))
    if field in ("appetite", "stool"):
        return f"{value}／5（{SCORE_WORDS.get(value, '')}）"
    if field in ("weight_kg", "expected_adult_weight_kg"):
        return f"{float(value):g} 公斤"
    if field == "daily_grams":
        return f"{float(value):g} 公克"
    return str(value)


def _change(field, before, after, inferred=False) -> dict:
    return {"field": field, "label": FIELD_LABELS.get(field, field), "before": before, "after": after,
            "inferred": inferred}


# ---------------------------------------------------------------- 數字落地檢查

_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
              "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000}
_CN = "零〇一二兩三四五六七八九十百千"
_ARABIC = r"\d+(?:\.\d+)?"
_CN_NUMBER = rf"[{_CN}]+(?:點[零〇一二三四五六七八九]+)?"
_NUMBER = re.compile(rf"{_ARABIC}|{_CN_NUMBER}")
_HALF = re.compile(rf"({_ARABIC}|{_CN_NUMBER})\s*(?:公斤|kg|KG|斤|公克|克|g)?\s*半")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3})")
_JIN = re.compile(r"(?<!公)斤")


def _cn_int(s: str) -> int:
    if not any(ch in _CN_UNITS for ch in s):          # 二〇二四 → 2024
        return int("".join(str(_CN_DIGITS[ch]) for ch in s)) if s else 0
    total = current = 0
    for ch in s:
        if ch in _CN_DIGITS:
            current = _CN_DIGITS[ch]
        else:
            total += (current or 1) * _CN_UNITS[ch]
            current = 0
    return total + current


def _to_number(token: str) -> float | None:
    try:
        if token[0].isdigit():
            return float(token)
        if "點" in token:
            whole, frac = token.split("點", 1)
            return float(f"{_cn_int(whole)}.{''.join(str(_CN_DIGITS[ch]) for ch in frac)}")
        return float(_cn_int(token))
    except (ValueError, KeyError, IndexError):
        return None


def mentioned_numbers(texts: list[str]) -> set[float]:
    """使用者原文中出現的數字：阿拉伯數字、中文數字（五點二、十二）、「X 公斤半」與「半公斤」。"""
    found: set[float] = set()
    for raw in texts:
        text = _THOUSANDS.sub("", raw or "")
        for token in _NUMBER.findall(text):
            if (n := _to_number(token)) is not None:
                found.add(n)
        for token in _HALF.findall(text):
            if (n := _to_number(token)) is not None:
                found.add(n + 0.5)
        if re.search(r"半(?:公斤|kg|KG)", text):
            found.add(0.5)
    return found


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-6 * max(1.0, abs(b))


def grounded(value, texts: list[str]) -> bool:
    """LLM 給的數值是否能在使用者原文找到（容許公斤與公克 ×1000／÷1000 的換算）。"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return False
    return any(_close(n, v) or _close(n, v * 1000) or _close(n * 1000, v) for n in mentioned_numbers(texts))


# ---------------------------------------------------------------- 名稱比對（由程式做，LLM 只給文字）

def _norm(s: str | None) -> str:
    return re.sub(r"[\s\-_/·．.()（）「」『』,，、:：]+", "", s or "").lower()


def match_names(query: str | None, rows: list[dict], key: str) -> list[dict]:
    """完全相同 > 名稱包含查詢字 > 查詢字包含名稱（長的優先）。"""
    q = _norm(query)
    if not q:
        return []
    exact = [r for r in rows if _norm(r[key]) == q]
    if exact:
        return exact
    contains = [r for r in rows if q in _norm(r[key])]
    if contains:
        return contains
    inside = [r for r in rows if _norm(r[key]) and _norm(r[key]) in q]
    return sorted(inside, key=lambda r: -len(_norm(r[key])))


def pets_named_in(text: str, pets: list[dict]) -> list[dict]:
    t = _norm(text)
    return [p for p in pets if _norm(p["pet_name"]) and _norm(p["pet_name"]) in t]


# ---------------------------------------------------------------- 驗證

@dataclass
class Context:
    today: dt.date
    pet: dict                       # repositories.pets.PET_SELECT 的一列
    conditions: list[dict]          # 這隻寵物的健康狀況（含已改善）
    diets: list[dict]               # 這隻寵物的飲食紀錄
    catalog_conditions: list[dict]  # condition 表（封閉清單）
    breeds: list[dict]              # 同物種品種
    products: list[dict]            # 同物種產品


@dataclass
class Outcome:
    drafts: list[dict]
    questions: list[str]
    hints: list[str]


def _date(value, today: dt.date) -> dt.date | None:
    try:
        d = dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return d if d <= today else None


def _verbatim(value, texts: list[str], limit=200) -> str | None:
    """備註、名字等文字必須逐字取自使用者原文。"""
    if not isinstance(value, str) or not value.strip():
        return None
    v = value.strip()
    return v[:limit] if any(v in t for t in texts) else None


def _draft(op, payload, changes, quote, warnings=None, choices=None) -> dict:
    return {"op": op, "payload": payload, "title": TITLES[op], "quote": quote, "changes": changes,
            "warnings": warnings or [], "choices": choices}


def _choice(field: str, rows: list[dict], id_key: str, label_key: str) -> dict:
    return {"field": field, "label": FIELD_LABELS[field],
            "options": [{"id": r[id_key], "label": r[label_key]} for r in rows[:5]]}


def _has_diagnosis_cue(texts: list[str]) -> bool:
    return any(cue in t for t in texts for cue in rules.assistant()["diagnosis_cues"])


def _record_draft(rec: dict, ctx: Context, texts: list[str], quote: str) -> dict | None:
    try:
        RecordIn(**rec)
    except ValidationError:
        return None
    pet = ctx.pet
    changes = []
    for field, value in rec.items():
        before = None
        if field == "weight_kg" and pet.get("latest_weight_kg") is not None:
            before = f"{float(pet['latest_weight_kg']):g} 公斤（上次紀錄）"
        inferred = field in INFERRED_FIELDS and not (field in ("appetite", "stool") and grounded(value, texts))
        changes.append(_change(field, before, _show(field, value), inferred))
    return _draft("add_record", rec, changes, quote)


def _v_add_record(f, ctx, texts, quote):
    rec, question = {}, None
    if f.get("weight_kg") is not None:
        if any(_JIN.search(t) for t in texts):
            question = MSG_JIN
        elif grounded(f["weight_kg"], texts):
            rec["weight_kg"] = float(f["weight_kg"])
        else:
            question = MSG_WEIGHT
    for field in ("bcs", "activity"):
        if f.get(field) in ENUM_LABELS[field]:
            rec[field] = f[field]
    for field in ("appetite", "stool"):
        if isinstance(f.get(field), int) and 1 <= f[field] <= 5:
            rec[field] = f[field]
    if note := _verbatim(f.get("note"), texts):
        rec["note"] = note
    if not rec:
        return None, question, None
    return _record_draft(rec, ctx, texts, quote), question, None


def _v_update_pet(f, ctx, texts, quote):
    pet, patch, changes, choices, warnings, question = ctx.pet, {}, [], None, [], None

    def put(field, value):
        if value is None or value == pet.get(field):
            return
        patch[field] = value.isoformat() if isinstance(value, dt.date) else value
        changes.append(_change(field, _show(field, pet.get(field)), _show(field, value)))

    if name := _verbatim(f.get("pet_name"), texts, limit=30):
        put("pet_name", name)
    if f.get("breed"):
        found = match_names(f["breed"], ctx.breeds, "breed_name")
        if len(found) == 1:
            if found[0]["breed_id"] != pet["breed_id"]:
                patch["breed_id"] = found[0]["breed_id"]
                changes.append(_change("breed_id", pet.get("breed_name"), found[0]["breed_name"]))
        elif 1 < len(found) <= 5:
            patch["breed_id"] = None
            choices = [_choice("breed_id", found, "breed_id", "breed_name")]
            changes.append(_change("breed_id", pet.get("breed_name"), "（請選擇）"))
        else:
            question = MSG_BREED
    for field in ("neutered", "activity_level", "environment"):
        if f.get(field) in ENUM_LABELS[field] and (field != "neutered" or f[field] in ("T", "F")):
            put(field, f[field])
    if f.get("adult_size") in ENUM_LABELS["adult_size"]:
        if pet["species"] == "DOG":
            put("adult_size", f["adult_size"])
        else:
            question = question or MSG_ADULT_SIZE_DOG
    if f.get("birth_date") is not None:
        put("birth_date", _date(f["birth_date"], ctx.today))
    if f.get("expected_adult_weight_kg") is not None and grounded(f["expected_adult_weight_kg"], texts):
        kg = float(f["expected_adult_weight_kg"])
        if 0 < kg < 100:
            put("expected_adult_weight_kg", kg)
    if not changes:
        has_input = any(f.get(k) is not None for k in ("pet_name", "neutered", "activity_level", "environment",
                                                         "birth_date", "adult_size"))
        return None, question or (MSG_SAME if has_input else None), None
    try:
        PetPatch(**patch)
    except ValidationError:
        return None, question, None
    return _draft("update_pet", patch, changes, quote, warnings, choices), question, None


def _v_add_condition(f, ctx, texts, quote):
    cond = next((c for c in ctx.catalog_conditions if c["condition_code"] == f.get("condition_code")), None)
    if cond is None:
        return None, MSG_CONDITION, None
    hint = None
    if cond["vet_referral"] and not _has_diagnosis_cue(texts):
        # 轉介獸醫類狀況沒有診斷依據：不新增狀況，降級成觀察備註（原文），並提醒諮詢獸醫
        note = (quote or texts[0])[:200]
        return _record_draft({"note": note}, ctx, texts, quote), None, rules.assistant()["vet_hint"]
    warnings = []
    since = _date(f.get("since_date"), ctx.today) if f.get("since_date") else None
    if since is None:
        since = ctx.today
        warnings.append(WARN_DEFAULT_SINCE)
    if cond["vet_referral"]:
        warnings.append(WARN_VET_REFERRAL)
    current = next((c for c in ctx.conditions if c["condition_id"] == cond["condition_id"]), None)
    if current is not None and current["status"] == "ACTIVE":
        warnings.append(WARN_ALREADY_ACTIVE)
    payload = {"condition_id": cond["condition_id"], "since_date": since.isoformat(),
               "note": _verbatim(f.get("note"), texts)}
    try:
        ConditionIn(**payload)
    except ValidationError:
        return None, MSG_CONDITION, None
    before = {"ACTIVE": "持續中", "RESOLVED": "已改善"}.get(current["status"]) if current else None
    changes = [_change("condition", before, cond["condition_name"]), _change("since_date", None, since.isoformat())]
    if payload["note"]:
        changes.append(_change("note", None, payload["note"]))
    return _draft("add_condition", payload, changes, quote, warnings), None, hint


def _v_resolve_condition(f, ctx, texts, quote):
    cond = next((c for c in ctx.catalog_conditions if c["condition_code"] == f.get("condition_code")), None)
    if cond is None:
        return None, MSG_CONDITION, None
    current = next((c for c in ctx.conditions if c["condition_id"] == cond["condition_id"]), None)
    if current is None or current["status"] != "ACTIVE":
        return None, f"目前沒有進行中的「{cond['condition_name']}」紀錄。", None
    payload = {"condition_id": cond["condition_id"]}
    changes = [_change("condition", f"{cond['condition_name']}（持續中）", f"{cond['condition_name']}（已改善）")]
    return _draft("resolve_condition", payload, changes, quote), None, None


def _v_add_diet(f, ctx, texts, quote):
    grams = f.get("daily_grams")
    if grams is None or not grounded(grams, texts):
        return None, MSG_GRAMS, None
    payload: dict[str, Any] = {"product_id": None, "food_name": None, "end_date": None,
                               "daily_grams": float(grams), "note": _verbatim(f.get("note"), texts)}
    warnings, choices = [], None
    if f.get("product"):
        found = match_names(f["product"], ctx.products, "product_name")
        if len(found) == 1:
            payload["product_id"] = found[0]["product_id"]
            food = found[0]["product_name"]
        elif 1 < len(found) <= 5:
            choices = [_choice("product_id", found, "product_id", "product_name")]
            food = "（請選擇）"
        elif not found:
            payload["food_name"] = str(f["product"]).strip()[:50]
            food = payload["food_name"]
            warnings.append(WARN_FOOD_NAME)
        else:
            return None, MSG_TOO_MANY_PRODUCTS, None
    elif food_name := _verbatim(f.get("food_name"), texts, limit=50):
        payload["food_name"] = food_name
        food = food_name
    else:
        return None, MSG_FOOD, None
    start = _date(f.get("start_date"), ctx.today) if f.get("start_date") else None
    if start is None:
        start = ctx.today
        warnings.append(WARN_DEFAULT_START)
    payload["start_date"] = start.isoformat()
    try:
        DietIn(**{**payload, "product_id": payload["product_id"] or (0 if choices else None)})
    except ValidationError:
        return None, MSG_FOOD, None
    changes = [_change("food", None, food), _change("daily_grams", None, _show("daily_grams", grams)),
               _change("start_date", None, payload["start_date"])]
    return _draft("add_diet", payload, changes, quote, warnings, choices), None, None


def _diet_label(d: dict) -> str:
    return f"{d['product_name'] or d['food_name']}（{d['start_date']} 起）"


def _v_end_diet(f, ctx, texts, quote):
    active = [{**d, "label": _diet_label(d), "name": d["product_name"] or d["food_name"]}
              for d in ctx.diets if d["end_date"] is None]
    if not active:
        return None, MSG_NO_ACTIVE_DIET, None
    query = f.get("product") or f.get("food_name")
    found = match_names(query, active, "name") if query else active
    if not found:
        return None, MSG_DIET_NOT_FOUND, None
    if len(found) > 5:
        return None, MSG_DIET_NOT_FOUND, None
    warnings = []
    end = _date(f.get("end_date"), ctx.today) if f.get("end_date") else None
    if end is None:
        end = ctx.today
        warnings.append(WARN_DEFAULT_END)
    choices = None
    if len(found) == 1:
        if end < found[0]["start_date"]:
            return None, MSG_END_BEFORE_START, None
        payload = {"diet_id": found[0]["diet_id"], "end_date": end.isoformat()}
        before = found[0]["label"]
    else:
        payload = {"diet_id": None, "end_date": end.isoformat()}
        choices = [_choice("diet_id", found, "diet_id", "label")]
        before = "（請選擇）"
    changes = [_change("diet_id", before, f"停止於 {end.isoformat()}")]
    return _draft("end_diet", payload, changes, quote, warnings, choices), None, None


VALIDATORS = {"add_record": _v_add_record, "update_pet": _v_update_pet, "add_condition": _v_add_condition,
              "resolve_condition": _v_resolve_condition, "add_diet": _v_add_diet, "end_diet": _v_end_diet}


def validate(result: dict, ctx: Context, texts: list[str]) -> Outcome:
    """把 LLM 的理解轉成提案草稿。texts[0] 是這次的訊息，其後是對話中先前的使用者訊息。"""
    out = Outcome([], [], [])
    for action in result.get("actions") or []:
        op = action.get("op") if isinstance(action, dict) else None
        fields = action.get("fields") if isinstance(action, dict) else None
        if op not in VALIDATORS or not isinstance(fields, dict):
            continue                                        # 不在白名單的操作一律丟棄
        fields = {k: v for k, v in fields.items() if k in assistant_llm.FIELDS}
        quote = action.get("quote")
        quote = quote.strip()[:200] if isinstance(quote, str) and quote.strip() and quote.strip() in texts[0] \
            else texts[0][:200]
        draft, question, hint = VALIDATORS[op](fields, ctx, texts, quote)
        if draft is not None:
            out.drafts.append(draft)
        if question and question not in out.questions:
            out.questions.append(question)
        if hint and hint not in out.hints:
            out.hints.append(hint)
    if any(word in texts[0] for word in rules.assistant()["symptom_keywords"]):
        hint = rules.assistant()["vet_hint"]
        if hint not in out.hints:
            out.hints.append(hint)
    return out


def clarification_ok(text) -> bool:
    return isinstance(text, str) and 0 < len(text.strip()) <= 80 \
        and not any(word in text for word in rules.forbidden_words())


def compose_reply(result: dict, out: Outcome) -> str:
    if out.drafts:
        parts = [MSG_READY.format(n=len(out.drafts))] + out.questions[:1]
        if result.get("unsupported"):
            parts.append(MSG_UNSUPPORTED)
    elif result.get("unsupported") and not result.get("actions"):
        parts = [MSG_UNSUPPORTED]
    elif out.questions:
        parts = out.questions[:1]
    elif clarification_ok(result.get("clarification")):
        parts = [result["clarification"].strip()]
    else:
        parts = [MSG_CLARIFY]
    return "\n".join(parts + out.hints)


# ---------------------------------------------------------------- 對外流程

def store_or_unavailable():
    store = assistant_store.current()
    if store is None or not llm.enabled():
        raise UNAVAILABLE
    return store


def enabled_for(account) -> bool:
    return account["role"] in ("USER", "STAFF") and llm.enabled() and assistant_store.current() is not None


def _require_role(account):
    if account["role"] not in ("USER", "STAFF"):
        raise forbidden()


def load_context(conn, account, pet_id: int) -> Context:
    pet = pet_service._authorize(conn, account, pet_id)   # 與一般 API 相同的權限規則
    return Context(
        today=dt.date.today(), pet=pet, conditions=pet_repo.list_conditions(conn, pet_id),
        diets=pet_repo.list_diets(conn, pet_id), catalog_conditions=reference.list_conditions(conn),
        breeds=reference.list_breeds(conn, pet["species"]),
        products=reference.list_product_names(conn, pet["species"]),
    )


def llm_payload(ctx: Context, text: str, history: list[dict]) -> dict:
    pet = ctx.pet
    weight = pet.get("latest_weight_kg")
    return {
        "today": ctx.today.isoformat(),
        "pet": {
            "name": pet["pet_name"], "species": {"DOG": "犬", "CAT": "貓"}[pet["species"]],
            "breed": pet["breed_name"], "age_months": pet["age_months"], "neutered": pet["neutered"],
            "activity_level": pet["activity_level"], "environment": pet["environment"],
            "adult_size": pet["adult_size"], "latest_weight_kg": float(weight) if weight is not None else None,
            "active_conditions": [c["condition_name"] for c in ctx.conditions if c["status"] == "ACTIVE"],
            "active_diets": [d["product_name"] or d["food_name"] for d in ctx.diets if d["end_date"] is None],
        },
        "conditions": [{"condition_code": c["condition_code"], "condition_name": c["condition_name"]}
                       for c in ctx.catalog_conditions],
        "history": history,
        "text": text,
    }


def _reply(reply, pet=None, proposals=None, pet_choices=None) -> dict:
    return {"reply": reply, "pet": pet, "proposals": proposals or [], "pet_choices": pet_choices}


def handle_message(account, data) -> dict:
    _require_role(account)
    store = store_or_unavailable()
    text = data.text.strip()
    history = [h.model_dump() for h in data.history]
    texts = [text] + [h["text"] for h in history if h["role"] == "user"]

    # 1. 對象寵物（程式解析）與參考資料：讀完就結束交易，LLM 呼叫不佔用資料庫連線
    with transaction() as conn:
        pet_id = data.pet_id
        if pet_id is None:
            if account["role"] == "STAFF":
                return _reply(MSG_STAFF_NEED_PET)
            mine = pet_repo.list_by_owner(conn, account["account_id"])
            if not mine:
                return _reply(MSG_NO_PET)
            named = pets_named_in(text, mine)
            if len(named) == 1:
                pet_id = named[0]["pet_id"]
            elif not named and len(mine) == 1:
                pet_id = mine[0]["pet_id"]
            else:
                choices = named if len(named) > 1 else mine
                return _reply(MSG_PICK_PET, pet_choices=[{"pet_id": p["pet_id"], "pet_name": p["pet_name"]}
                                                         for p in choices])
        ctx = load_context(conn, account, pet_id)
    pet_ref = {"pet_id": ctx.pet["pet_id"], "pet_name": ctx.pet["pet_name"]}

    # 2. 理解（LLM，交易之外）
    result = assistant_llm.understand(llm_payload(ctx, text, history), timeout=settings.assistant_timeout)
    if result is None:
        return _reply(MSG_FAILED, pet=pet_ref)

    # 3. 驗證與解析（程式）
    out = validate(result, ctx, texts)
    reply = compose_reply(result, out)

    # 4. 提案：新的提案取代同一寵物尚未處理的舊提案
    proposals = []
    if out.drafts:
        store.cancel_pending_for_pet(account["account_id"], pet_id)
        for draft in out.drafts:
            doc = assistant_store.new_document(account_id=account["account_id"], pet_id=pet_id,
                                               pet_name=ctx.pet["pet_name"], draft=draft, source_text=text,
                                               model=llm.model())
            store.create(doc)
            proposals.append(assistant_store.public_view(doc))
    return _reply(reply, pet=pet_ref, proposals=proposals)


def _apply_choices(doc: dict, chosen: dict | None) -> dict:
    payload = dict(doc["payload"])
    for spec in doc.get("choices") or []:
        value = (chosen or {}).get(spec["field"])
        if value is None:
            raise invalid(f"請先選擇{spec['label']}", "CHOICE_REQUIRED")
        if value not in {o["id"] for o in spec["options"]}:
            raise invalid("所選的項目不在候選清單中", "CHOICE_INVALID")
        payload[spec["field"]] = value
    return payload


def _execute(account, pet_id: int, op: str, payload: dict):
    """寫入一律走既有的 services/pets.py：權限、約束、trigger 都在確認的這一刻重新檢查。"""
    match op:
        case "update_pet":
            return pet_service.update(account, pet_id, PetPatch(**payload))
        case "add_record":
            return pet_service.add_record(account, pet_id, RecordIn(**payload))
        case "add_condition":
            return pet_service.add_condition(account, pet_id, ConditionIn(**payload))
        case "resolve_condition":
            return pet_service.update_condition(account, pet_id, payload["condition_id"],
                                                ConditionPatch(status="RESOLVED"))
        case "add_diet":
            return pet_service.add_diet(account, pet_id, DietIn(**payload))
        case "end_diet":
            return pet_service.update_diet(account, pet_id, payload["diet_id"],
                                           DietPatch(end_date=payload["end_date"]))
    raise invalid("不支援的操作", "UNSUPPORTED_OP")


def confirm(account, proposal_id: str, data) -> dict:
    _require_role(account)
    store = store_or_unavailable()
    doc = store.get(proposal_id, account["account_id"])
    payload = _apply_choices(doc, data.choices) if doc["status"] == "PENDING" else doc["payload"]
    doc = store.claim(proposal_id, account["account_id"])      # 原子領取：同時確認只有一個成功
    try:
        _execute(account, doc["pet_id"], doc["op"], payload)
    except AppError as exc:
        store.finish(proposal_id, "FAILED", exc.code)
        raise
    except ValidationError as exc:
        store.finish(proposal_id, "FAILED", "INVALID")
        raise invalid("提案內容已不符合目前的規則，請重新說一次") from exc
    except Exception as exc:
        store.finish(proposal_id, "FAILED", type(exc).__name__)
        raise
    store.finish(proposal_id, "CONFIRMED")
    doc["status"] = "CONFIRMED"
    notice = NOTICE_VET if WARN_VET_REFERRAL in doc["warnings"] else MSG_DONE
    return {"proposal": assistant_store.public_view(doc), "pet": pet_service.get(account, doc["pet_id"]),
            "notice": notice}


def cancel(account, proposal_id: str) -> dict:
    _require_role(account)
    store = store_or_unavailable()
    return {"proposal": assistant_store.public_view(store.cancel(proposal_id, account["account_id"]))}
