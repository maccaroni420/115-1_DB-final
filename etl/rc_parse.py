"""把 Royal Canin 原始產品 JSON 轉成符合 schema 的資料（純函式，不碰資料庫）。

主要入口：parse_product(doc, rules) -> dict 或 None（不支援的產品）。
"""
import html
import re
from fractions import Fraction

# ------------------------------------------------------------------ 小工具

NUM = r"(\d+(?:\.\d+)?)"


def _months(age):
    """{'amount': 12, 'unit': 'year'} -> 月數（int）；無資料回傳 None。"""
    if not age or age.get("amount") is None:
        return None
    amount, unit = float(age["amount"]), (age.get("unit") or "").lower()
    if unit.startswith("year"):
        return round(amount * 12)
    if unit.startswith("week"):
        return round(amount / 4.345)
    return round(amount)


def _clean(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def _info(product):
    """nutritionalInfo 依標題尾碼整理成 dict。"""
    return {x["title"].split(".")[-1]: x for x in product.get("nutritionalInfo", [])}


# ------------------------------------------------------------------ 營養分析

NUTRIENTS = {
    "protein_pct": r"(?:粗?蛋白質?|(?:crude )?protein)",
    "fat_pct": r"(?:粗?脂肪(?:含量)?|fat content|crude fat)",
    "fiber_pct": r"(?:粗纖維|纖維素|crude fibre)",
    "ash_pct": r"(?:粗?灰[分份]|crude ash)",
    "moisture_pct": r"(?:水[分份]|moisture)",
}


def parse_nutrition(text):
    """抓出各項營養分析百分比；抓不到的項目為 None（未知，不是 0）。

    支援三種寫法：「蛋白質30%」、「Protein: 26.0%」，以及標明每 100 克時的
    「蛋白質：27.00公克」（每 100 克的公克數即百分比）。
    """
    text = text or ""
    unit = r"(?:[%％]|公克)" if re.search(r"每\s*100\s*克", text) else r"[%％]"
    out = {}
    for col, name in NUTRIENTS.items():
        m = re.search(name + r"\s*[:：]?\s*" + NUM + r"\s*" + unit, text, re.I)
        value = float(m.group(1)) if m else None
        out[col] = value if value is not None and 0 <= value <= 100 else None
    return out


# ------------------------------------------------------------------ 成分

def parse_ingredients(text):
    """成分表文字 -> 依序、去重的成分名稱清單（最長 30 字）。"""
    text = _clean(text)
    # 中文字之間的空白是官網排版造成的（「魚 油」「水解家禽 肝臟」）
    text = re.sub(r"(?<=[一-鿿）\)])\s+(?=[一-鿿（\(])", "", text)
    text = re.sub(r"^\s*(?:成[分份]|原料|組成|composition)\s*[:：]", "", text, flags=re.I)
    # 成分表之後常接著添加劑、「蛋白質來源：…」（重複列出部分成分）、L.I.P. 註解或營養分析
    tail = r"添加[劑物]|營養添加|(?:精選)?蛋白質來源|碳水化合物來源|\**\s*L\.I\.P|營養成分分析|\*+高度"
    body = re.split(tail, text)[0]
    if not body.strip(" 。.:："):
        body = re.sub(r"(?:精選)?蛋白質來源\s*[:：]|碳水化合物來源\s*[:：]", "、", text)
        body = re.split(r"添加[劑物]|營養添加|\**\s*L\.I\.P|營養成分分析", body)[0]
    # 括號內多半是來源說明或含量，例如「魚油(EPA+DHA來源)」
    prev = None
    while prev != body:
        prev, body = body, re.sub(r"[\(（][^\(\)（）]*[\)）]", "", body)
    names, seen = [], set()
    for token in re.split(r"[、,，;；。\n]|\.\s|\s和\s", body):
        name = re.sub(r"[\(（].*$", "", token).strip(" *＊.：:　")  # 去掉沒有成對的括號尾巴
        if name.isascii():
            name = name.lower()  # 英文成分統一小寫，避免 Maize / maize 重複
        if (not name or len(name) > 30 or name in seen
                or re.search(r"[:：%％]|\d\s*公克|特性|易消化|消化率|高消化性|batch|stored|dry place", name)):
            continue
        seen.add(name)
        names.append(name)
    return names


def allergen_group(name, rules):
    lowered = name.lower()
    for rule in rules["rules"]:
        if any(k in lowered for k in rule.get("any", ())):
            return rule["group"]
        if rule.get("regex") and re.search(rule["regex"], lowered):
            return rule["group"]
    return None


# ------------------------------------------------------------------ 包裝

def parse_pack_weight(size):
    """'2 kg' / '12 x 85 g' / '3 x 200 ml' -> (淨重公克, 件數, 單件公克)；無法解析回傳 None。"""
    m = re.match(rf"\s*(?:(\d+)\s*[xX×]\s*)?{NUM}\s*(kg|g|ml|公斤|公克)", size or "")
    if not m:
        return None
    count = int(m.group(1) or 1)
    unit_g = float(m.group(2)) * (1000 if m.group(3) in ("kg", "公斤") else 1)
    return round(count * unit_g), count, round(unit_g)


def estimate_price(category, species, net_g, count, *, breed_specific, vet, model):
    """官網沒有售價，依重量估算參考價（規則見 product_rules.json）。"""
    kg = net_g / 1000
    if category == "WET":
        price = net_g * model["wet"]["per_gram"]
        if count > 1:
            price *= model["wet"]["multipack_discount"]
    elif category == "MILK":
        price = model["milk"]["base"] * kg ** model["milk"]["exponent"]
    else:
        m = model["dry"][species]
        price = m["base"] * kg ** m["exponent"]
    if breed_specific:
        price *= model["breed_specific_multiplier"]
    if vet:
        price *= model["vet_multiplier"]
    return max(10, int(round(price / 10.0)) * 10)


# ------------------------------------------------------------------ 餵食指南

def _grid(table_html):
    """HTML table -> 展開 colspan / rowspan 的二維文字陣列。"""
    grid, pending = [], {}  # pending: col -> (剩餘列數, 文字)
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, re.S):
        row, col = [], 0
        cells = re.findall(r"<t[dh]([^>]*)>(.*?)</t[dh]>", tr, re.S)
        i = 0
        while i < len(cells) or col in pending:
            if col in pending:
                left, text = pending[col]
                row.append(text)
                if left > 1:
                    pending[col] = (left - 1, text)
                else:
                    del pending[col]
                col += 1
                continue
            attrs, inner = cells[i]
            i += 1
            text = _clean(inner)
            cs = int((re.search(r'colspan="?(\d+)', attrs) or [0, 1])[1])
            rs = int((re.search(r'rowspan="?(\d+)', attrs) or [0, 1])[1])
            for _ in range(cs):
                row.append(text)
                if rs > 1:
                    pending[col] = (rs - 1, text)
                col += 1
        if any(row):
            grid.append(row)
    return grid


def _weight(text):
    """'3kg' / '2 公斤' / '2.5' -> 公斤；範圍或非數字回傳 None。"""
    m = re.fullmatch(rf"{NUM}\s*(?:kg|公斤)?", text.strip(), re.I)
    return float(m.group(1)) if m else None


def _grams(text):
    """'24 g' / '24 公克 (2/8 杯)' / '62' -> 公克；含「包／杯／+」的混合餵法回傳 None。"""
    text = re.sub(r"[\(（].*?[\)）]", "", text).strip(" *")
    m = re.fullmatch(rf"{NUM}\s*(?:g|公克|克)?", text, re.I)
    return float(m.group(1)) if m else None


def _packs(text):
    """'2+1/2' / '1 + 1/4' / '4' -> 包數（Fraction）；其他回傳 None。"""
    text = re.sub(r"[\(（].*?[\)）]", "", text).strip(" *")
    if not re.fullmatch(r"\d+(?:/\d+)?(?:\s*\+\s*\d+(?:/\d+)?)*", text):
        return None
    return sum(Fraction(part.strip()) for part in text.split("+"))


def _activity(header):
    """欄標題 -> LOW / MEDIUM / HIGH / NA；不採用的欄回傳 None。"""
    if re.search(r"輕度|輕量|活動量低", header):
        return "LOW"
    if re.search(r"中度|中量|活動量中", header):
        return "MEDIUM"
    if re.search(r"重度|重量|活動量高", header):
        return "HIGH"
    # 體態欄位（瘦／正常／過重）schema 沒有對應欄位，只採用「正常／理想」
    if re.search(r"瘦|過輕|不足|過重|體重管理|懷孕|孕期", header):
        return None
    return "NA"


def _fill(row):
    """標題列中的空白或 '-' 沿用左邊的文字（官網有些表格不用 colspan）。"""
    out, last = [], ""
    for cell in row:
        if cell in ("", "-"):
            out.append(last)
        else:
            out.append(cell)
            last = cell
    return out


def _parse_table(grid, unit_pack_g):
    """單一表格 -> [(weight_kg, activity, age_month, grams)]。認不得的格式回傳 []。"""
    rows = []
    # 轉置的表格：第一列是體重、之後每列是一種活動量（例如 1261）
    head = grid[0]
    if len(grid) > 1 and all(_weight(c) is not None for c in head[1:]) and _activity(grid[1][0]) in ("LOW", "MEDIUM", "HIGH"):
        for r in grid[1:]:
            act = _activity(r[0])
            if act in ("LOW", "MEDIUM", "HIGH"):
                for w, cell in zip(head[1:], r[1:]):
                    g = _grams(cell)
                    if g:
                        rows.append((_weight(w), act, 0, g))
        return rows

    # 標題列：第一欄不是體重／月齡數字的前幾列
    n_head = 0
    for r in grid:
        if _weight(r[0]) is not None or re.fullmatch(rf"{NUM}\s*(?:m|個月)?", r[0].strip()):
            break
        n_head += 1
    if n_head == 0 or n_head == len(grid):
        return []
    headers = [_fill(r) for r in grid[:n_head]]
    width = max(len(r) for r in grid)
    col_head = [" ".join(h[c] for h in headers if c < len(h)) for c in range(width)]
    first = col_head[0]
    body = grid[n_head:]

    # 幼犬／幼貓表：列是月齡、欄是預期成年體重
    if re.search(r"月齡|幾個月", first) and not re.search(r"體重", first.replace("成犬預期體重", "")):
        targets = [(c, re.search(rf"{NUM}\s*(?:kg|公斤)", col_head[c], re.I)) for c in range(1, width)]
        for r in body:
            m = re.match(NUM, r[0])
            if not m:
                continue
            for c, t in targets:
                if t and c < len(r) and not re.search(r"杯數|包數|罐數|濕糧", col_head[c]):
                    g = _grams(r[c])
                    if g:
                        rows.append((float(t.group(1)), "NA", round(float(m.group(1))), g))
        return rows

    # 一般表：列是體重、欄是活動量或餵法
    if re.search(r"週|周|懷孕|孕期|母犬|母貓|幼貓|幼犬|KITTEN", first, re.I):
        return []
    table_act = _activity(first)  # 例如「成貓體重過重」整張表不採用
    if table_act is None:
        return []
    for r in body:
        w = _weight(r[0])
        if w is None:
            continue
        for c in range(1, min(width, len(r))):
            h = col_head[c]
            act = _activity(h)
            if act is None:
                continue
            if act == "NA":
                act = table_act
            if re.search(r"\+|搭配", h) or re.search(r"杯", h):
                continue  # 乾濕混餵或杯數欄
            if re.search(r"包|罐", h):
                packs = _packs(r[c])
                g = float(packs * unit_pack_g) if packs and unit_pack_g and "克" not in h else None
            else:
                g = _grams(r[c])
            if g:
                rows.append((w, act, 0, g))
    return rows


def parse_feeding_guide(guide_html, unit_pack_g=None):
    """餵食指南 HTML -> 去重後的 [(weight_kg, activity_level, age_month, daily_grams)]。"""
    tables = re.findall(r"<table.*?</table>", guide_html or "", re.S) or [guide_html or ""]
    seen, out = set(), []
    for t in tables:
        grid = _grid(t)
        if len(grid) < 2:
            continue
        try:
            parsed = _parse_table(grid, unit_pack_g)
        except (IndexError, ValueError, ZeroDivisionError):
            parsed = []
        for w, act, age, g in parsed:
            key = (round(w, 2), act, age)
            grams = int(round(g))
            if w and 0 < w < 1000 and grams > 0 and key not in seen:
                seen.add(key)
                out.append((key[0], act, age, grams))
    return out


# ------------------------------------------------------------------ 產品

def parse_product(doc, rules):
    """原始文件 -> {'product': {...}, 'packages': [...], 'ingredients': [...],
    'breed_codes': [...], 'need_codes': [...], 'guide': [...], 'is_vet': bool}。
    物種或種類不在平台支援範圍時回傳 None。"""
    p = doc["product"]
    o = p.get("original_product") or {}
    species = {"dog": "DOG", "cat": "CAT"}.get((p.get("species") or [None])[0])
    category = rules["category_by_subcategory"].get(p.get("subCategory"))
    if not species or not category or not p.get("mainItem"):
        return None

    info = _info(p)
    comp_text = (info.get("composition") or {}).get("description") or ""
    anal_text = (info.get("analyticalConstituants") or {}).get("description") or comp_text

    age_min = _months(o.get("feeding_period_minimum_age")) or 0
    age_max = _months(o.get("feeding_period_maximum_age"))
    if age_max is not None and (age_max >= rules["no_upper_age_from_years"] * 12 or age_max < age_min):
        age_max = None  # 「20 歲」這類上限等同無上限

    sizes = [rules["pet_size_kg"].get(s.get("code")) for s in o.get("pet_size", [])]
    sizes = [s for s in sizes if s]
    w_min = min(s[0] for s in sizes) if sizes else None
    w_max = None if not sizes or any(s[1] is None for s in sizes) else max(s[1] for s in sizes)
    if w_min == 0:
        w_min = None

    energy = (o.get("reference_energy_value_per_weight") or {}).get("amount")
    image = ((p.get("images") or [{}])[0].get("url") or "").strip()
    breed_codes = [b for b in p.get("breeds", []) if b and b != "any"]
    is_vet = bool(p.get("isVetProduct"))

    product = {
        "rc_item_code": str(p["mainItem"])[:10],
        "product_name": _clean(p.get("title"))[:50],
        "species": species,
        "category": category,
        "age_min_month": age_min,
        "age_max_month": age_max,
        "weight_min_kg": w_min,
        "weight_max_kg": w_max,
        "neutered_target": "NEUTERED" if o.get("sterilized") else "ANY",
        **parse_nutrition(anal_text),
        "kcal_per_kg": float(energy) if energy and 0 < float(energy) < 100000 else None,
        "description": _clean((p.get("details") or {}).get("description") or p.get("description")) or None,
        "image_url": image if image and len(image) <= 255 else None,
    }

    packages, unit_pack_g = [], None
    for pk in p.get("packs", []):
        ean = (pk.get("ean") or "").strip()
        parsed = parse_pack_weight(pk.get("size"))
        if not re.fullmatch(r"\d{8,13}", ean) or not parsed:
            continue
        net_g, count, unit_g = parsed
        if unit_pack_g is None or unit_g < unit_pack_g:
            unit_pack_g = unit_g
        packages.append({
            "sku": ean, "net_weight_g": net_g,
            "list_price": estimate_price(category, species, net_g, count,
                                         breed_specific=bool(breed_codes), vet=is_vet,
                                         model=rules["price_model"]),
        })

    guide_html = (info.get("nutritionalInformationFeedingGuide") or {}).get("html")
    return {
        "product": product,
        "packages": packages,
        "ingredients": parse_ingredients(comp_text),
        "breed_codes": breed_codes,
        "need_codes": [n for n in p.get("specificNeeds", []) if isinstance(n, str)],
        "guide": parse_feeding_guide(guide_html, unit_pack_g if category == "WET" else None),
        "is_vet": is_vet,
    }
