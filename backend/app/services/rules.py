"""讀取推薦規則表（app/rules/rules-v3.json）。

規則放在資料裡而不是寫死在程式：規則可版本管理、單元測試；每次推薦記錄所用的版本。
"""
import json
import re
from functools import lru_cache
from pathlib import Path

RULES_FILE = Path(__file__).resolve().parents[1] / "rules" / "rules-v3.json"


@lru_cache
def load() -> dict:
    data = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    data["rules"] = sorted(data["rules"], key=lambda r: (r["priority"], r["rule_code"]))
    return data


def version() -> str:
    return load()["version"]


def forbidden_words() -> list[str]:
    return load()["forbidden_words"]


def assistant() -> dict:
    """AI 助理的合規規則：diagnosis_cues、symptom_keywords、vet_hint（WP-AI §5.6）。"""
    return load()["assistant"]


def matching_rules(species: str, need_codes: set[str]) -> list[dict]:
    """依優先順序列出這隻寵物會觸發的規則（物種相同、需要的狀況全部具備）。"""
    return [r for r in load()["rules"]
            if r["when"]["species"] == species and set(r["when"].get("has_condition", [])) <= need_codes]


def rule_selects(rule: dict, product: dict) -> bool:
    """規則是否選中這項產品。"""
    if product["rc_item_code"] in rule.get("exclude_products", []):
        return False
    select = rule["select"]
    if select.get("generic"):
        return not product["need_codes"]
    return set(select.get("product_condition", [])) <= set(product["need_codes"])


def size_of_weight(kg: float) -> str:
    """成犬體重對應官網體型。"""
    for size, rng in load()["dog_size_kg"].items():
        if size.startswith("_"):
            continue
        if rng["max"] is None or kg <= rng["max"]:
            return size
    return "GIANT"


def size_range(size: str) -> dict:
    return load()["dog_size_kg"][size]


# ---------------------------------------------------------------- 官網產品特色（SPEC §10.3）

@lru_cache
def _benefit_deny():
    return [re.compile(p) for p in load()["benefit_filter"]["deny_patterns"]]


def benefit_allowed(label: str | None, description: str | None) -> bool:
    """產品特色可否顯示：標題與內容都不符合任何排除規則。只整筆保留或整筆不顯示，不改寫原文。"""
    text = f"{label or ''} {description or ''}"
    return not any(p.search(text) for p in _benefit_deny())


def filter_benefits(rows: list[dict]) -> list[dict]:
    return [r for r in rows if benefit_allowed(r.get("label"), r.get("description"))]
