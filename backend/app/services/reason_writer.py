"""解釋層：把規則引擎已經算好的結果寫成給人看的文字。

設計原則（見專案文件「AI 飼料推薦系統」章）：
  * 產品、排名、份量、費用全部由規則與程式決定；LLM 只負責把結構化事實改寫成通順的句子。
  * LLM 的輸出必須通過程式驗證：數字只能來自輸入、必須帶到我們算出的每日份量、不得出現
    禁用詞（診斷、治療、療效、保證…）。驗證失敗重新產生一次，仍失敗就改用固定模板，
    推薦不會因為說明失敗而中斷。
  * 有設定 ANTHROPIC_API_KEY 才會呼叫 LLM；沒有金鑰時系統照常運作（全部用模板）。
"""
import json
import logging
import re

from ..config import settings
from . import rules

log = logging.getLogger(__name__)

MAX_REASON = 200
LLM_MODEL = "claude-haiku-5-5"
SPECIES = {"DOG": "犬", "CAT": "貓"}
SOURCE = {"GUIDE": "依官網餵食表", "FORMULA": "依熱量公式估算，係數暫定"}
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _clean_numbers(text):
    return {n.lstrip("0") or "0" for n in NUMBER.findall(text.replace(",", ""))}


def passes_checks(text: str, allowed_text: str, must_include: list[str]) -> bool:
    """程式驗證：不含禁用詞、帶到必要數字、出現的數字都來自輸入。"""
    if not text or len(text) > MAX_REASON * 3:
        return False
    if any(word in text for word in rules.forbidden_words()):
        return False
    if not all(m in text.replace(",", "") for m in must_include):
        return False
    return _clean_numbers(text) <= _clean_numbers(allowed_text)


# ---------------------------------------------------------------- 單隻推薦的原因

def _grams(g) -> str:
    """公克數顯示：千分位、最多一位小數，整數不顯示 .0（daily_grams 為 decimal(6,1)）。"""
    return f"{g:,.1f}".rstrip("0").rstrip(".")


def template_reason(f: dict) -> str:
    parts = []
    if f["matched"]:
        parts.append("針對" + "、".join(f["matched"]) + "（" + f["basis"] + "）")
    else:
        parts.append(f"適合{f['age_text']}的{SPECIES[f['species']]}的一般營養配方")
    if f["breed_match"]:
        parts.append(f"{f['breed_name']}專用")
    if f["neutered_formula"]:
        parts.append("絕育專用")
    if f.get("indoor_formula"):
        parts.append("室內飼養專用")
    if f["excluded_allergens"]:
        parts.append("成分表未見" + "、".join(f["excluded_allergens"]) + "類來源")
    if f["is_current"]:
        parts.append("是目前正在吃的產品，可延續飲食")
    parts.append(f"每日約 {f['daily_grams']} 公克（{SOURCE[f['portion_basis']]}，以 {f['weight_kg']:g} 公斤計）")
    if f["monthly_cost"] is not None:
        parts.append(f"每月約 {f['monthly_cost']:,} 元")
    return ("；".join(parts) + "。")[:MAX_REASON]


ITEM_PROMPT = """你是寵物營養平台的文案助手。平台已經用規則選出並排序了飼料，你的工作只是把每項產品\
「為什麼適合這隻寵物」寫成一句給飼主看的繁體中文說明。

規則：
- 只能使用輸入 JSON 提供的事實，不可自行補充營養知識、功效、成分或任何數字。
- 每句不超過 110 個中文字，語氣平實，只使用「適合」「針對…敏感」「官網標示適用於…」這類描述。
- 不得使用「診斷」「治療」「治癒」「預防」「療效」「保證」等字眼，也不可暗示產品能處理疾病。
- 每句都要包含每日建議公克數；有每月費用時一併寫出。
- 提到過敏時只能說「成分表未見某某類來源」，不可說「不含」或「安全」。

輸出 JSON：{"reasons": ["第 1 項的說明", ...]}，順序與數量必須和輸入的 items 相同。"""

LIST_SCHEMA = {
    "type": "object",
    "properties": {"reasons": {"type": "array", "items": {"type": "string"}}},
    "required": ["reasons"],
    "additionalProperties": False,
}


def _call_llm(system: str, payload: dict, schema: dict, key: str):
    """呼叫一次 Claude 並取出 JSON 中的 key；任何問題都回傳 None。"""
    try:
        import anthropic
    except ImportError:
        return None
    try:
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=8.0, max_retries=0)
        response = client.messages.create(
            model=LLM_MODEL,
            max_tokens=2000,
            system=system,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        if response.stop_reason != "end_turn":
            log.warning("LLM 未正常結束：%s", response.stop_reason)
            return None
        text = next(b.text for b in response.content if b.type == "text")
        return json.loads(text)[key]
    except anthropic.APIError as exc:
        log.warning("LLM 呼叫失敗：%s", exc)
    except (StopIteration, KeyError, TypeError, ValueError) as exc:
        log.warning("LLM 回應格式不符：%s", exc)
    return None


def _llm_reasons(facts: list[dict]) -> list[str] | None:
    payload = {"items": [{**f, "species": SPECIES[f["species"]], "portion_basis": SOURCE[f["portion_basis"]]}
                         for f in facts]}
    allowed = json.dumps(payload, ensure_ascii=False)
    for _ in range(2):  # 驗證失敗重新產生一次
        reasons = _call_llm(ITEM_PROMPT, payload, LIST_SCHEMA, "reasons")
        if (isinstance(reasons, list) and len(reasons) == len(facts)
                and all(isinstance(r, str) and passes_checks(r, allowed, [str(f["daily_grams"])])
                        for r, f in zip(reasons, facts))):
            return [r.strip()[:MAX_REASON] for r in reasons]
    return None


def write_reasons(facts: list[dict], *, use_llm=True) -> tuple[list[str], str]:
    """回傳（每項產品的原因, model_version）。必須在資料庫交易之外呼叫。"""
    version = rules.version()
    if not facts:
        return [], version
    if use_llm and settings.anthropic_api_key:
        reasons = _llm_reasons(facts)
        if reasons is not None:
            return reasons, version + "+llm"
    return [template_reason(f) for f in facts], version


# ---------------------------------------------------------------- 飼料總結的重點摘要

def template_summary(s: dict) -> str:
    """固定模板：最多五點，需要行動的事項（轉介獸醫、補資料）排在前面。"""
    lines = [f"本次共 {s['pet_count']} 隻寵物：{s['ok']} 隻有推薦、{s['vet_referral']} 隻需轉介獸醫、"
             f"{s['no_match']} 隻沒有符合條件的產品、{s['pending']} 隻待補資料。"]
    if s["vet_referral"]:
        lines.append(f"有 {s['vet_referral']} 隻寵物的健康狀況需由獸醫決定飲食，請安排諮詢。")
    if s["pending"]:
        lines.append(f"建議先為 {s['pending']} 隻待補資料的寵物記錄體重（未滿一歲的犬需填成年後體型）。")
    if s["products"]:
        top = s["products"][0]
        lines.append(f"採用 {len(s['products'])} 種產品，其中「{top['product_name']}」涵蓋最多（{top['pet_count']} 隻），"
                     f"每日合計約 {_grams(top['daily_grams'])} 公克。")
    if s["monthly_cost"] is not None:
        cost = f"已知價格的產品每月參考花費約 {s['monthly_cost']:,} 元"
        if s["unknown_price_products"]:
            cost += f"（{s['unknown_price_products']} 種產品價格未知，未計入）"
        if s["over_budget"]:
            cost += f"，超出整體預算約 {s['over_budget']:,} 元，可參考各寵物的較低價選項"
        lines.append(cost + "。")
    return "\n".join("・" + line for line in lines[:5])


SUMMARY_PROMPT = """你是寵物營養平台的助手。以下是一份收容所或家戶的飼料總結（已由程式計算完成）。\
請用繁體中文寫出三到五點重點摘要與建議的後續動作（例如補資料、轉介獸醫、統一採買）。

規則：
- 只能引用輸入 JSON 中的數字與產品名稱，不可自行計算或補充新的數字。
- 不得使用「診斷」「治療」「治癒」「預防」「療效」「保證」等字眼。
- 每點一句，不超過 60 個中文字。

輸出 JSON：{"points": ["第一點", "第二點", ...]}"""

POINTS_SCHEMA = {
    "type": "object",
    "properties": {"points": {"type": "array", "items": {"type": "string"}}},
    "required": ["points"],
    "additionalProperties": False,
}


def write_summary(facts: dict, *, use_llm=True) -> tuple[str, str]:
    """回傳（重點摘要文字, model_version）。必須在資料庫交易之外呼叫。"""
    version = "summary-" + rules.version()
    if use_llm and settings.anthropic_api_key:
        allowed = json.dumps(facts, ensure_ascii=False)
        for _ in range(2):
            points = _call_llm(SUMMARY_PROMPT, facts, POINTS_SCHEMA, "points")
            if (isinstance(points, list) and 3 <= len(points) <= 5
                    and all(isinstance(p, str) and passes_checks(p, allowed, []) for p in points)):
                return "\n".join("・" + p.strip().lstrip("・") for p in points), version + "+llm"
    return template_summary(facts), version
