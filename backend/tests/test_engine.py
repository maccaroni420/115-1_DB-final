"""WP3：推薦引擎 v4 的 golden tests（純函式，不需要資料庫與資料包）。

對應 SPEC §11 的 (a)–(l)。每個預期值都在註解寫出推導方式；產品與餵食表為自己編的小型目錄，
不是 Royal Canin 的資料。
"""
import json
import random

import pytest

from app.services import recommendation as engine
from app.services import rules

# ---------------------------------------------------------------- 小工具


def snap(**over):
    base = {"pet_id": 1, "species": "DOG", "breed_name": "米克斯犬", "age_months": 36, "weight_kg": 10.0,
            "bcs": "IDEAL", "activity_level": "MEDIUM", "neutered": "T", "adult_size": "MEDIUM",
            "expected_adult_weight_kg": None, "environment": "INDOOR", "size_used": "MEDIUM"}
    return base | over


def prod(pid, **over):
    base = {"product_id": pid, "rc_item_code": f"T{pid}", "product_name": f"產品{pid:02d}", "category": "DRY",
            "kcal_per_kg": 3800.0, "neutered_target": "ANY", "environment": "ANY", "sizes": [],
            "need_codes": [], "need_basis": {}, "allergen_groups": [], "has_ingredients": True,
            "has_unknown_source": False, "unit_weight_g": None, "breed_match": False, "is_current": False,
            "own_acceptance": None}
    return base | over


def row(pid=1, no=1, mode="DRY_ONLY", bc="NA", act="NA", bw=None, bw_max=None, exp=None, exp_max=None,
        age=None, age_max=None, dry=None, dry_max=None, wet=None):
    return {"product_id": pid, "guide_no": no, "feed_mode": mode, "body_condition": bc, "activity_level": act,
            "body_weight_kg_min": bw, "body_weight_kg_max": bw_max,
            "expected_adult_weight_kg_min": exp, "expected_adult_weight_kg_max": exp_max,
            "age_month_min": age, "age_month_max": age_max, "dry_g_min": dry, "dry_g_max": dry_max,
            "wet_pouch": wet}


# 成犬乾糧：中等活動量 5 kg → 100 g、10 kg → 155–165 g（取中間 160）、15 kg → 200 g；
# 另有低活動量表，用來確認不會混用
ADULT_DOG = [
    row(bw=5, act="MEDIUM", dry=100), row(bw=10, act="MEDIUM", dry=155, dry_max=165), row(bw=15, act="MEDIUM", dry=200),
    row(bw=5, act="LOW", dry=80), row(bw=10, act="LOW", dry=130), row(bw=15, act="LOW", dry=170),
]


def portion(rows, s, **p):
    return engine.daily_grams(rows, s, prod(1, **p))


# ---------------------------------------------------------------- (a)(b)(c) 成犬依體重


def test_a_interpolates_inside_weight_table():
    # 7.5 kg 介於 5 kg（100 g）與 10 kg（中點 160 g）之間：100 + (160 − 100) × 2.5 / 5 = 130
    assert portion(ADULT_DOG, snap(weight_kg=7.5)) == (130, "GUIDE")


def test_a_uses_pet_activity_table_then_fallbacks():
    # 低活動量：80 + (130 − 80) × 2.5 / 5 = 105；HIGH 沒有表 → NA 也沒有 → 退回 MEDIUM（130）
    assert portion(ADULT_DOG, snap(weight_kg=7.5, activity_level="LOW")) == (105, "GUIDE")
    assert portion(ADULT_DOG, snap(weight_kg=7.5, activity_level="HIGH")) == (130, "GUIDE")


def test_b_weight_exactly_on_cell_and_inside_range_cell():
    # 剛好 10 kg：取該格 155–165 的中間 160
    assert portion(ADULT_DOG, snap(weight_kg=10)) == (160, "GUIDE")
    # 區間格 [4, 6] kg → 90–110 g：落在區間內的 5.5 kg 取 100，不內插
    ranged = [row(bw=4, bw_max=6, dry=90, dry_max=110), row(bw=6.5, bw_max=9, dry=140)]
    assert portion(ranged, snap(weight_kg=5.5)) == (100, "GUIDE")
    # 介於兩格之間的 6.2 kg：以兩格中點（5 → 100、7.75 → 140）內插 = 100 + 40 × 1.2 / 2.75 = 117.45 → 117
    assert portion(ranged, snap(weight_kg=6.2)) == (117, "GUIDE")


def test_c_weight_outside_table_uses_formula():
    # 20 kg 超出表格（最大 15 kg），不外插。成犬已絕育係數 1.6、活動量 1.0、體態 1.0：
    # 70 × 20^0.75 × 1.6 ÷ 3800 × 1000 = 278.7 → 279
    assert portion(ADULT_DOG, snap(weight_kg=20)) == (279, "FORMULA")
    # 低於最小值也一樣
    assert portion(ADULT_DOG, snap(weight_kg=3))[1] == "FORMULA"


# ---------------------------------------------------------------- (d) 過重


CAT_TABLES = [
    row(bw=4, bc="IDEAL", dry=53), row(bw=6, bc="IDEAL", dry=70),
    row(bw=4, bc="NA", dry=63), row(bw=6, bc="NA", dry=84),            # 資料包把「體重不足」表標成 NA
    row(bw=4, bc="OVERWEIGHT", dry=42), row(bw=6, bc="OVERWEIGHT", dry=56),
]
CAT = {"species": "CAT", "breed_name": "米克斯貓", "adult_size": None, "size_used": None}


def test_d_overweight_pet_uses_overweight_table():
    # 5 kg：(42 + 56) / 2 = 49
    assert portion(CAT_TABLES, snap(**CAT, weight_kg=5, bcs="OVER")) == (49, "GUIDE")


def test_d_ideal_table_preferred_over_na():
    # 理想體重表 (53 + 70) / 2 = 61.5 → 62（四捨五入）；不可混入 NA 的「體重不足」表
    assert portion(CAT_TABLES, snap(**CAT, weight_kg=5)) == (62, "GUIDE")
    # 沒有 IDEAL 表時才用 NA
    na_only = [r for r in CAT_TABLES if r["body_condition"] != "IDEAL"]
    assert portion(na_only, snap(**CAT, weight_kg=5)) == (74, "GUIDE")   # (63 + 84) / 2 = 73.5 → 74


def test_d_overweight_without_overweight_table_uses_formula():
    # 成貓已絕育係數 1.2 × 過重體態 0.85：70 × 5^0.75 × 1.02 ÷ 3800 × 1000 = 62.8 → 63
    ideal_only = [r for r in CAT_TABLES if r["body_condition"] == "IDEAL"]
    assert portion(ideal_only, snap(**CAT, weight_kg=5, bcs="OVER")) == (63, "FORMULA")


# ---------------------------------------------------------------- (e) 幼犬、幼貓


PUPPY = [
    row(age=2, age_max=3, exp=10, dry=150), row(age=2, age_max=3, exp=20, dry=220),
    row(age=4, age_max=5, exp=10, dry=200), row(age=4, age_max=5, exp=20, dry=300),
    row(age=6, age_max=8, exp=10, dry=210), row(age=6, age_max=8, exp=20, dry=320),
    row(bw=10, dry=150),                                    # 成犬列：幼犬不可使用
]
YOUNG_DOG = {"age_months": 4, "weight_kg": 6.0}


def test_e_puppy_uses_size_expected_weight():
    # 4 月齡落在 [4, 5] 組；中型犬預期成年體重 18 kg（rules-v3 dog_size_kg.MEDIUM.expected）：
    # 200 + (300 − 200) × 8 / 10 = 280
    assert portion(PUPPY, snap(**YOUNG_DOG)) == (280, "GUIDE")


def test_e_puppy_prefers_entered_expected_weight():
    # 飼主填了預期成年體重 16 kg：200 + 100 × 6 / 10 = 260
    assert portion(PUPPY, snap(**YOUNG_DOG, expected_adult_weight_kg=16)) == (260, "GUIDE")


def test_e_age_bucket_nearest_when_no_bucket_contains_age():
    # 10 月齡沒有區間包含它；最近的是 [6, 8]（距離 2）：210 + 110 × 8 / 10 = 298
    assert portion(PUPPY, snap(age_months=10, weight_kg=12.0)) == (298, "GUIDE")
    # 1 月齡：最近的是 [2, 3]：150 + 70 × 8 / 10 = 206
    assert portion(PUPPY, snap(age_months=1, weight_kg=2.0)) == (206, "GUIDE")


def test_e_kitten_with_expected_adult_weight():
    kitten = [row(age=2, age_max=4, exp=3, dry=40), row(age=2, age_max=4, exp=5, dry=60)]
    k = snap(**CAT, age_months=3, weight_kg=1.5, expected_adult_weight_kg=4)
    assert portion(kitten, k) == (50, "GUIDE")                    # (40 + 60) / 2
    # 沒填預期成年體重的幼貓：幼貓表查不到 → 熱量公式
    assert portion(kitten, k | {"expected_adult_weight_kg": None})[1] == "FORMULA"


def test_e_young_table_keyed_on_current_weight():
    # 依目前體重的幼貓表（如官網 K36）：3 月齡在 [3, 4] 組，1.6 kg 落在 [1.3, 2.0] → (61 + 67) / 2 = 64
    k36 = [row(age=1, age_max=2, bw=0.4, bw_max=1.0, dry=29, dry_max=49),
           row(age=3, age_max=4, bw=1.3, bw_max=2.0, dry=61, dry_max=67)]
    assert portion(k36, snap(**CAT, age_months=3, weight_kg=1.6)) == (64, "GUIDE")


# ---------------------------------------------------------------- (f) 濕糧


def test_f_wet_food_pouches_times_unit_weight():
    wet = [row(mode="WET_ONLY", bw=4, wet=2.5), row(mode="WET_ONLY", bw=6, wet=3.5),
           row(mode="DRY_ONLY", bw=5, dry=999), row(mode="MIXED", bw=5, dry=50, wet=1)]
    # 2.5 × 85 = 212.5、3.5 × 85 = 297.5，5 kg 取中間 = 255；乾糧列與混餵列不使用
    assert portion(wet, snap(**CAT, weight_kg=5), category="WET", unit_weight_g=85) == (255, "GUIDE")


def test_f_dry_product_ignores_mixed_rows():
    mixed_only = [row(mode="MIXED", bw=5, dry=50, wet=1)]
    assert portion(mixed_only, snap(weight_kg=5))[1] == "FORMULA"


# ---------------------------------------------------------------- _evaluate：篩選與排序


def evaluate(candidates, s=None, conditions=(), guides=(), prices=None, budget=None, category=None):
    s = s or snap()
    guides = list(guides) or [{**r, "product_id": c["product_id"]} for c in candidates for r in ADULT_DOG]
    return engine._evaluate(s, list(conditions), candidates, guides, prices or {}, budget, category)


POULTRY = {"condition_id": 9, "condition_code": "allergy_poultry", "condition_name": "家禽過敏",
           "category": "ALLERGY", "allergen_group": "POULTRY", "vet_referral": False}


def test_g_allergy_filters():
    cands = [prod(1, allergen_groups=["POULTRY"]),           # 含家禽 → 排除
             prod(2, has_ingredients=False),                   # 沒有成分資料 → 無法確認 → 排除
             prod(3, has_unknown_source=True),                 # 來源未標示 → 只提示
             prod(4, allergen_groups=["FISH"])]
    top, excluded = evaluate(cands, conditions=[POULTRY])
    assert [i["product_id"] for i in top] == [3, 4]
    assert excluded["allergy"] == 2
    assert top[0]["fact"]["unknown_source_with_allergy"] is True
    assert top[1]["fact"]["unknown_source_with_allergy"] is False


def test_g_no_allergy_keeps_products_without_ingredients():
    top, excluded = evaluate([prod(2, has_ingredients=False)])
    assert [i["product_id"] for i in top] == [2] and excluded["allergy"] == 0


def test_h_indoor_product_needs_indoor_pet():
    cands = [prod(1, environment="INDOOR"), prod(2)]
    for env in (None, "OUTDOOR"):
        top, excluded = evaluate(cands, s=snap(environment=env))
        assert [i["product_id"] for i in top] == [2] and excluded["environment"] == 1
    top, _ = evaluate(cands, s=snap(environment="INDOOR"))
    assert [i["product_id"] for i in top] == [1, 2]


def test_dog_size_filter_uses_product_sizes():
    cands = [prod(1, sizes=["SMALL"]), prod(2, sizes=["MEDIUM", "LARGE"]), prod(3)]   # 3：不限體型
    top, excluded = evaluate(cands)
    assert [i["product_id"] for i in top] == [2, 3] and excluded["size"] == 1


def test_j_budget_with_unpriced_product():
    cands = [prod(1), prod(2), prod(3)]
    prices = {1: 0.5, 2: 0.2}               # 產品 3 沒有參考價
    # 10 kg → 160 g/日；產品 1：160 × 30 × 0.5 = 2400 元、產品 2：960 元
    top, excluded = evaluate(cands, prices=prices, budget=1000)
    assert [(i["product_id"], i["monthly_cost"]) for i in top] == [(2, 960)]
    assert excluded["no_price"] == 1 and excluded["over_budget"] == 1
    # 沒有預算：沒價格的產品照樣推薦，排在最後
    top, _ = evaluate(cands, prices=prices)
    assert [(i["product_id"], i["monthly_cost"]) for i in top] == [(2, 960), (1, 2400), (3, None)]


def test_needs_rank_specialised_first_then_generic():
    need = {"condition_id": 1, "condition_code": "weight_management", "condition_name": "體重管理",
            "category": "SPECIAL_NEED", "allergen_group": None, "vet_referral": False}
    cands = [prod(1), prod(2, need_codes=["weight_management"]), prod(3, need_codes=["urinary_support"])]
    top, excluded = evaluate(cands, conditions=[need])
    assert [(i["product_id"], i["rule_code"]) for i in top] == [(2, "DOG_WEIGHT_01"), (1, "DOG_GENERAL")]
    assert excluded["rule"] == 1                                     # 產品 3：標示的需求與寵物無關
    # 沒有特殊需求的寵物只拿到通用產品
    top, _ = evaluate(cands)
    assert [i["product_id"] for i in top] == [1]


def test_k_deterministic_regardless_of_candidate_order():
    cands = [prod(i, need_codes=[]) for i in range(1, 9)]
    prices = {i: 0.1 * (i % 3 + 1) for i in range(1, 9)}
    first, _ = evaluate(cands, prices=prices)
    for seed in range(5):
        shuffled = cands[:]
        random.Random(seed).shuffle(shuffled)
        again, _ = evaluate(shuffled, prices=prices)
        assert json.dumps([(i["product_id"], i["daily_grams"], i["portion_basis"]) for i in again]) == \
            json.dumps([(i["product_id"], i["daily_grams"], i["portion_basis"]) for i in first])
    assert len(first) == rules.load()["top_n"] == 3


def test_items_carry_portion_basis_for_storage():
    top, _ = evaluate([prod(1)], guides=[row(pid=1, bw=50, dry=500)])   # 10 kg 不在表內 → 公式
    assert top[0]["portion_basis"] == "FORMULA" and top[0]["fact"]["portion_basis"] == "FORMULA"


# ---------------------------------------------------------------- (l) rules-v3


SPECIAL_NEEDS = {"weight_management", "digestive_support", "skin_and_coat_support", "urinary_support",
                 "tendency_to_beg_for_food", "appetite_stimulation", "oral_dental_hygiene", "hairballs",
                 "pregnant"}   # SPEC §7.3：資料包中實際存在的 9 個特殊需求代碼


def test_l_rules_v3_only_reference_existing_codes():
    data = rules.load()
    assert data["version"] == "rules-v3" and "unknown_source_keywords" not in data["warnings"]
    used = {c for r in data["rules"] for c in r["when"].get("has_condition", []) + r["select"].get("product_condition", [])}
    assert used <= SPECIAL_NEEDS
    assert len(data["rules"]) == 19
    for species in ("DOG", "CAT"):
        generic = [r for r in data["rules"] if r["when"]["species"] == species and r["select"].get("generic")]
        assert len(generic) == 1 and generic[0]["priority"] == 999


@pytest.mark.parametrize("label,description,allowed", [
    ("消化健康", "幫助維持消化道健康", True),
    ("適口性", "98% 的貓咪喜愛", False),
    ("研究證實", "經臨床研究", False),
    ("泌尿道", "降低結石形成的風險", False),
    ("泌尿道健康", "幫助維持泌尿道健康", True),
])
def test_benefit_deny_list(label, description, allowed):
    assert rules.benefit_allowed(label, description) is allowed
