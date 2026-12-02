"""WP2：Royal Canin 原始資料解析（etl/rc_parse.py）。表格樣本取自官網實際出現的幾種格式。"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "etl"))

import rc_parse  # noqa: E402

RULES = json.loads((ROOT / "data" / "curated" / "product_rules.json").read_text(encoding="utf-8"))


def table(*rows):
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


# ---------------------------------------------------------------- 餵食指南

def test_guide_dog_weight_by_activity():
    html = table(["體重 ( 公斤 )", "狗狗活動量 輕度", "狗狗活動量 中度", "狗狗活動量 重度"],
                 ["1", "24 g", "27 g", "31 g&nbsp;"],
                 ["2.5", "47 g&nbsp;", "54 公克 (4/8 杯)", "62 g"])
    assert rc_parse.parse_feeding_guide(html) == [
        (1.0, "LOW", 0, 24), (1.0, "MEDIUM", 0, 27), (1.0, "HIGH", 0, 31),
        (2.5, "LOW", 0, 47), (2.5, "MEDIUM", 0, 54), (2.5, "HIGH", 0, 62)]


def test_guide_transposed_table():
    html = table(["成犬體重", "1 kg", "3 kg"],
                 ["狗狗活動量 輕度", "25g", "57g"], ["狗狗活動量 中度", "29 g", "66 g"])
    assert rc_parse.parse_feeding_guide(html) == [
        (1.0, "LOW", 0, 25), (3.0, "LOW", 0, 57), (1.0, "MEDIUM", 0, 29), (3.0, "MEDIUM", 0, 66)]


def test_guide_puppy_table_uses_age_and_expected_adult_weight():
    html = table(["月齡", "成犬體重 3 kg", "成犬體重 6 kg"],
                 ["2 m", "67 g (6/8 杯)", "108 g (1+2/8 杯)"], ["3 m", "75 g", "125 g"])
    assert rc_parse.parse_feeding_guide(html) == [
        (3.0, "NA", 2, 67), (6.0, "NA", 2, 108), (3.0, "NA", 3, 75), (6.0, "NA", 3, 125)]


def test_guide_cat_keeps_ideal_weight_and_skips_mixed_feeding_and_overweight():
    ideal = table(["成貓理想體重", "乾糧", "濕糧(包)+乾糧"], ["3kg", "45g", "1+26g"])
    overweight = table(["成貓體重過重", "乾糧", "濕糧(包)+乾糧"], ["3kg", "36g", "1+17g"])
    assert rc_parse.parse_feeding_guide(ideal + overweight) == [(3.0, "NA", 0, 45)]


def test_guide_cat_activity_from_table_title():
    low = table(["成貓體重 (活動量低/絕育貓)", "乾糧", "濕糧(包)+乾糧"], ["4kg", "42g", "1+20g"])
    medium = table(["成貓體重 (活動量中/未絕育)", "乾糧", "濕糧(包)+乾糧"], ["4kg", "52g", "1+30g"])
    assert rc_parse.parse_feeding_guide(low + medium) == [(4.0, "LOW", 0, 42), (4.0, "MEDIUM", 0, 52)]


def test_guide_body_condition_columns_keep_only_normal_grams():
    html = table(["貓的體重", "瘦", "-", "正常", "-", "過重", "-"],
                 ["-", "克數", "杯數", "克數", "杯數", "克數", "杯數"],
                 ["2 kg", "39 g", "4/8", "33 g", "3/8", "26 g", "2/8"])
    assert rc_parse.parse_feeding_guide(html) == [(2.0, "NA", 0, 33)]


def test_guide_wet_food_packs_converted_with_unit_weight():
    html = table(["成犬體重", "濕糧(包)", "濕糧(包)+乾糧 *"], ["5kg", "4+1/2", "1/2+37g"])
    assert rc_parse.parse_feeding_guide(html, unit_pack_g=85) == [(5.0, "NA", 0, 382)]
    assert rc_parse.parse_feeding_guide(html) == []  # 不知道每包重量就不換算


@pytest.mark.parametrize("html", [
    "", "<p>請依獸醫師指示餵食</p>",
    table(["幼貓體重", "幾個月", "乾糧 公克/每日"], ["0.4-1kg", "1-2", "29-49"]),
    table(["孕期 母貓 體重", "懷孕週數 3 公克/每日"], ["3kg", "51"]),
    table(["幼犬(幾週)", "濕糧(包)"], ["3-4", "1/4"]),
])
def test_guide_unsupported_formats_yield_nothing(html):
    assert rc_parse.parse_feeding_guide(html, unit_pack_g=85) == []


# ---------------------------------------------------------------- 營養分析

def test_nutrition_chinese_percent():
    n = rc_parse.parse_nutrition("水分5.5%、蛋白質30%、脂肪17%、纖維素2.9%、灰分6.1%")
    assert n == {"protein_pct": 30, "fat_pct": 17, "fiber_pct": 2.9, "ash_pct": 6.1, "moisture_pct": 5.5}


def test_nutrition_english():
    n = rc_parse.parse_nutrition(
        "ANALYTICAL CONSTITUENTS: Protein: 26.0% - Crude fibre: 1.5% - Fat content: 14.0% - Crude ash: 5.5%")
    assert (n["protein_pct"], n["fat_pct"], n["fiber_pct"], n["ash_pct"]) == (26, 14, 1.5, 5.5)
    assert n["moisture_pct"] is None  # 沒寫就是未知，不是 0


def test_nutrition_per_100g():
    n = rc_parse.parse_nutrition("營養成分分析 (每100克餵食量)： 蛋白質：27.00公克 - 脂肪含量：16.00公克 - 粗纖維：5.40公克")
    assert (n["protein_pct"], n["fat_pct"], n["fiber_pct"]) == (27, 16, 5.4)


def test_nutrition_ignores_protein_source_sentence():
    assert rc_parse.parse_nutrition("蛋白質來源：小麥麩質、玉米麩質")["protein_pct"] is None


# ---------------------------------------------------------------- 成分與過敏原

def test_ingredients_order_dedupe_and_noise_removed():
    text = ("成分: 玉米、小麥麩質**、脫水禽肉蛋白、魚 油、裂殖壺藻油(EPA+DHA來源)、玉米、"
            "水解軟骨(軟骨素來源0.001%)。蛋白質來源：小麥麩質**。 **L.I.P.：精選高消化性蛋白質。"
            "添加劑(每千克)：牛磺酸2.5g")
    assert rc_parse.parse_ingredients(text) == ["玉米", "小麥麩質", "脫水禽肉蛋白", "魚油", "裂殖壺藻油", "水解軟骨"]


def test_ingredients_english_lowercased():
    assert rc_parse.parse_ingredients("COMPOSITION: Maize, dehydrated poultry proteins, maize.") == [
        "maize", "dehydrated poultry proteins"]


@pytest.mark.parametrize("name,group", [
    ("脫水禽肉蛋白", "POULTRY"), ("水解動物蛋白", None), ("蛋粉", "EGG"), ("小麥麩質", "WHEAT"),
    ("玉米麩質", "CORN"), ("大豆油", "SOY"), ("魚油", "FISH"), ("乳清蛋白", "DAIRY"),
    ("脫水豬肉蛋白", "PORK"), ("肉及其相關產品", None), ("米", None),
    ("maize gluten", "CORN"), ("dehydrated poultry proteins", "POULTRY"), ("fish oil", "FISH"),
])
def test_allergen_group(name, group):
    assert rc_parse.allergen_group(name, RULES["allergen_rules"]) == group


# ---------------------------------------------------------------- 包裝與價格

@pytest.mark.parametrize("size,expected", [
    ("2 kg", (2000, 1, 2000)), ("12 x 85 g", (1020, 12, 85)), ("1 x 85 g", (85, 1, 85)),
    ("3 x 200 ml", (600, 3, 200)), ("400 g", (400, 1, 400)), ("1.5 kg", (1500, 1, 1500)),
    ("", None), ("一箱", None),
])
def test_pack_weight(size, expected):
    assert rc_parse.parse_pack_weight(size) == expected


def test_price_is_estimated_and_bigger_bags_are_cheaper_per_kg():
    kw = dict(breed_specific=False, vet=False, model=RULES["price_model"])
    small = rc_parse.estimate_price("DRY", "DOG", 2000, 1, **kw)
    big = rc_parse.estimate_price("DRY", "DOG", 10000, 1, **kw)
    assert small % 10 == 0 and big > small and big / 10 < small / 2


# ---------------------------------------------------------------- 整筆產品

def doc(**over):
    product = {
        "mainItem": 2561, "title": "FHN 皇家老貓11+歲齡 A30+11", "species": ["cat"],
        "subCategory": "dry_food", "isVetProduct": False, "breeds": ["any"], "specificNeeds": [],
        "images": [{"url": "https://example.com/a.png"}], "details": {"description": "說明"},
        "packs": [{"ean": "3182551066005", "size": "2 kg", "price": 0}],
        "nutritionalInfo": [
            {"title": "pa.nutritionalInformation.composition", "description": "玉米、脫水禽肉蛋白"},
            {"title": "pa.nutritionalInformation.analyticalConstituants", "description": "蛋白質30%、脂肪17%"},
        ],
        "original_product": {
            "feeding_period_minimum_age": {"amount": 12, "unit": "year"},
            "feeding_period_maximum_age": {"amount": 25, "unit": "year"},
            "reference_energy_value_per_weight": {"amount": 4031, "unit": "kcal/kg"},
            "sterilized": False, "pet_size": [],
        },
    }
    product.update(over)
    return {"source_url": "x", "product": product}


def test_parse_product_basic_fields():
    item = rc_parse.parse_product(doc(), RULES)
    p = item["product"]
    assert (p["rc_item_code"], p["species"], p["category"]) == ("2561", "CAT", "DRY")
    assert (p["age_min_month"], p["age_max_month"]) == (144, None)   # 25 歲視為無上限
    assert (p["weight_min_kg"], p["weight_max_kg"]) == (None, None)  # 貓沒有體型分級
    assert (p["protein_pct"], p["moisture_pct"], p["kcal_per_kg"]) == (30, None, 4031)
    assert item["ingredients"] == ["玉米", "脫水禽肉蛋白"] and item["breed_codes"] == []
    assert item["packages"][0]["sku"] == "3182551066005" and item["packages"][0]["list_price"] > 0


def test_parse_product_dog_size_breed_needs_and_sterilised():
    o = dict(doc()["product"]["original_product"],
             pet_size=[{"code": "mini"}, {"code": "medium"}], sterilized=True,
             feeding_period_minimum_age={"amount": 10, "unit": "month"},
             feeding_period_maximum_age={"amount": 8, "unit": "year"})
    item = rc_parse.parse_product(
        doc(species=["dog"], breeds=["poodle"], specificNeeds=["digestive_support"], original_product=o), RULES)
    p = item["product"]
    assert (p["weight_min_kg"], p["weight_max_kg"], p["neutered_target"]) == (4, 25, "NEUTERED")
    assert (p["age_min_month"], p["age_max_month"]) == (10, 96)
    assert item["breed_codes"] == ["poodle"] and item["need_codes"] == ["digestive_support"]


def test_parse_product_giant_size_has_no_upper_weight():
    o = dict(doc()["product"]["original_product"], pet_size=[{"code": "maxi"}, {"code": "giant"}])
    p = rc_parse.parse_product(doc(species=["dog"], original_product=o), RULES)["product"]
    assert (p["weight_min_kg"], p["weight_max_kg"]) == (26, None)


@pytest.mark.parametrize("over", [{"species": ["rabbit"]}, {"subCategory": "liquid_food"}, {"mainItem": None}])
def test_parse_product_unsupported_returns_none(over):
    assert rc_parse.parse_product(doc(**over), RULES) is None


def test_parse_product_skips_packs_without_valid_barcode_or_size():
    packs = [{"ean": "", "size": "2 kg"}, {"ean": "3182551066005", "size": "?"}]
    assert rc_parse.parse_product(doc(packs=packs), RULES)["packages"] == []
