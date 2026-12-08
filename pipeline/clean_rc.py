"""清洗法國皇家官網的產品資料 → 資料庫可匯入的資料表（以 rc_item_code 作為暫時主鍵）。
輸入：data/raw/rc/list_*.json、detail_*.json
輸出（data/clean/）：product、product_package、ingredient、product_ingredient、feeding_guide、
        condition、product_condition、breed、product_breed、product_size、product_benefit、
        product_mixfeed、ingredient_review、rc_qa.json
原則：缺漏一律留空，不猜測；官方原文（成分、營養分析、特色）保留，之後顯示時不改寫。
"""
import glob
import json
import re
from collections import Counter, defaultdict
from html.parser import HTMLParser
from urllib.parse import quote
from common import CLEAN, RAW, SEED, read_csv, read_json, save_json, write_csv

CATEGORY = {"dry_food": "DRY", "wet_food": "WET", "milk_replacer": "MILK"}
SPECIES = {"dog": "DOG", "cat": "CAT"}
BRAND_TOKENS = {"AIRLIFT", "FHN"}
# 官網 pet_size 的成年體重範圍（公斤）；上限為空表示無上限
SIZE_RANGE = {"x-small": (0, 4), "mini": (4, 10), "medium": (11, 25), "maxi": (26, 44), "giant": (45, None)}
SIZE_ENUM = {"x-small": "XSMALL", "mini": "SMALL", "medium": "MEDIUM", "maxi": "LARGE", "giant": "GIANT"}
# ------------------------------------------------------------ 小工具
def clean_text(t):
    return re.sub(r"[ \t\u00a0]+", " ", str(t or "").replace("\r", "")).strip()


def model_code(title):
    toks = re.findall(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]*(?:\+\d+)?[A-Z0-9]*(?![A-Za-z0-9])", title or "")
    toks = [t for t in toks if t not in BRAND_TOKENS]
    return toks[0] if toks else ""


def page_url(species, title_url, pid):
    """官網產品頁網址（slug 規則已用 3 個產品驗證：mini-dermacomfort-2441、indoor-7%2b-2548、mini-light-weight-care-3018）。"""
    if not title_url or species not in ("DOG", "CAT"):
        return ""
    slug = re.sub(r"\s+", "-", title_url.strip().lower())
    slug = quote(slug, safe="-").lower()
    return f"https://www.royalcanin.com/tw/{'dogs' if species == 'DOG' else 'cats'}/products/retail-products/{slug}-{pid}"


def to_months(obj):
    try:
        amount = float(obj.get("amount"))
    except (TypeError, ValueError, AttributeError):
        return ""
    unit = str(obj.get("unit", "")).lower()
    if unit.startswith("year"):
        return round(amount * 12)
    if unit.startswith("month"):
        return round(amount)
    if unit.startswith("week"):
        return round(amount / 4.345)
    return ""


ALLERGEN_KEYWORDS = [
    ("POULTRY", ["家禽", "雞", "禽", "poultry", "chicken", "turkey", "duck"]),
    ("BEEF", ["牛肉", "牛", "beef", "bovine"]), ("PORK", ["豬", "pork", "swine"]),
    ("FISH", ["魚", "fish", "salmon", "tuna"]),
    ("DAIRY", ["乳製品", "脫脂乳", "乳粉", "乳清", "牛奶", "乳糖", "milk", "dairy", "whey", "casein", "lactose"]),
    ("EGG", ["雞蛋", "蛋粉", "蛋製品", "全蛋", "蛋黃", "egg"]),
    ("WHEAT", ["小麥", "wheat"]), ("SOY", ["大豆", "黃豆", "soy"]), ("CORN", ["玉米", "maize", "corn"]),
]
# 只說「動物」「肉類」卻不說來源的成分：無法判斷屬於哪個過敏原類別
UNSPECIFIED = re.compile(r"動物脂肪|動物蛋白|動物油|肉及|肉類|肉粉|植物分離蛋白|植物蛋白|animal fat|animal protein|meat and|vegetable protein", re.I)
NUTRIENT_LABELS = (("protein_pct", r"蛋白質|Crude protein|Protein"), ("fat_pct", r"脂肪|Fat content|Crude fat|Fat"),
                   ("fiber_pct", r"纖維素|粗纖維|Crude fib(?:re|er)"), ("ash_pct", r"灰分|Crude ash|Ash"),
                   ("moisture_pct", r"水分|Moisture"), ("nfe_pct", r"NFE|無氮浸出物"))
OPEN, CLOSE = "（(", "）)"


def allergens_of(label):
    t = label.replace("牛磺酸", "")
    found = []
    low = t.lower()
    for group, kws in ALLERGEN_KEYWORDS:
        if any((k in t) or (k.isascii() and k in low) for k in kws):
            found.append(group)
    return found


def split_top(text, seps="、,，;；"):
    """只在括號外面切開，避免『水解動物蛋白（家禽、魚肉）』被切成兩半。"""
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch in OPEN:
            depth += 1
        elif ch in CLOSE:
            depth = max(0, depth - 1)
        if ch in seps and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def num(m):
    return float(m.group(1)) if m else ""


def comp_parts(entries):
    """composition 是由多段組成的串列（composition / additives / analytical_constituants ...）。"""
    out = {}
    for e in entries or []:
        for k, v in (e or {}).items():
            if v and k not in out:
                out[k] = str(v).replace("\r", "").strip()
    return out


def parse_composition(comp, additives_raw="", analysis_raw=""):
    """回傳 (ingredients[(label, lang)], nutrition, additives_text, analysis_text)。"""
    comp = (comp or "").replace("\r", "")
    analysis = analysis_raw
    if not analysis and "營養成分分析" in comp:
        comp, analysis = comp.split("營養成分分析", 1)
        analysis = analysis.lstrip("：: ").strip()
    additives = additives_raw
    m = re.search(r"(?:營養)?添加劑[^：:\n]*[：:]\s*(.*?)(?:\n\n|\n營養成分分析|$)", comp, re.S)
    if m:
        if not additives:
            additives = m.group(1)
        comp = comp[:m.start()] + comp[m.end():]
    additives = clean_text(re.sub(r"^(?:營養)?添加劑[^：:\n]*[：:]\s*", "", additives)).rstrip("。")
    lang = "en" if re.match(r"\s*COMPOSITION", comp, re.I) or (comp and not re.search(r"[\u4e00-\u9fff]", comp)) else "zh"
    body = re.sub(r"^\s*(?:成分|COMPOSITION)\s*[:：]\s*", "", comp.strip(), flags=re.I)
    body = re.split(r"\n\s*\*", body)[0]          # 去掉 *L.I.P. 等註腳
    body = body.split("\n")[0] if lang == "en" else re.split(r"。|\n", body)[0]
    body = body.strip().rstrip(".。")
    ingredients = []
    for part in split_top(body):
        label = part.replace("*", "").replace("＊", "").strip(" .。")
        if label:
            ingredients.append((label, lang))
    nutr = {}
    for key, labels in NUTRIENT_LABELS:
        nutr[key] = num(re.search(rf"(?:{labels})\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%", analysis, re.I))
    return ingredients, nutr, additives, clean_text(analysis)


# ------------------------------------------------------------ 餵食指南表格
class TableParser(HTMLParser):
    """解析 HTML 表格並保留 rowspan/colspan；同時記下表格前面的說明文字（例如『1-4個月幼貓(只餵乾糧)』）。"""

    def __init__(self):
        super().__init__()
        self.tables, self.cur, self.row, self.cell, self.span = [], None, None, None, (1, 1)
        self.buf, self.caption = [], ""

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.cur = []
            self.caption = clean_text(" ".join(self.buf))
            self.buf = []
        elif tag == "tr" and self.cur is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            a = dict(attrs)
            to_int = lambda v: int(v) if str(v or "").isdigit() and int(v) > 0 else 1
            self.span = (to_int(a.get("rowspan")), to_int(a.get("colspan")))
            self.cell = []
        elif tag == "br":
            if self.cell is not None:
                self.cell.append(" ")
            elif self.cur is None:
                self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append((clean_text("".join(self.cell)), *self.span))
            self.cell = None
        elif tag == "tr" and self.row is not None and self.cur is not None:
            if self.row:
                self.cur.append(self.row)
            self.row = None
        elif tag == "table" and self.cur is not None:
            self.tables.append((self.caption, self.cur))
            self.cur = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        elif self.cur is None:
            self.buf.append(data)


def build_grid(rows):
    grid, pending = [], {}
    for r, row in enumerate(rows):
        cur, c = [], 0
        for txt, rs, cs in row:
            while (r, c) in pending:
                cur.append(pending.pop((r, c)))
                c += 1
            for _ in range(cs):
                cur.append(txt)
                for rr in range(1, rs):
                    pending[(r + rr, c)] = txt
                c += 1
        while (r, c) in pending:
            cur.append(pending.pop((r, c)))
            c += 1
        grid.append(cur)
    return grid


NUM = r"\d+(?:\.\d+)?"
RANGE = rf"({NUM})(?:\s*[-~～–]\s*({NUM}))?"
KG = r"(?:kg|公斤)"
GRAM = r"(?:g|公克|克)"


def parse_kg(s):
    """回傳 (最小值, 最大值)；支援『5kg』『4 公斤』『0.4-1kg』；沒有單位回傳 ('','')。"""
    m = re.search(rf"{RANGE}\s*{KG}", s, re.I)
    if m:
        return float(m.group(1)), (float(m.group(2)) if m.group(2) else "")
    return "", ""


def parse_age(s):
    """回傳 (最小月齡, 最大月齡)；週齡換算成月（取一位小數）。"""
    m = re.search(rf"{RANGE}\s*(?:個)?(?:月|m\b)", s)
    if m:
        return round(float(m.group(1))), (round(float(m.group(2))) if m.group(2) else "")
    m = re.search(rf"{RANGE}\s*(?:週|周|wk)", s)
    if m:
        return round(float(m.group(1)) / 4.345, 1), (round(float(m.group(2)) / 4.345, 1) if m.group(2) else "")
    m = re.search(rf"{RANGE}\s*歲", s)
    if m:
        return round(float(m.group(1)) * 12), (round(float(m.group(2)) * 12) if m.group(2) else "")
    return "", ""


def feed_mode(text, category):
    if "濕" in text and "乾" in text:
        return "MIXED"
    if "濕" in text:
        return "WET_ONLY"
    if "乾" in text:
        return "DRY_ONLY"
    return "WET_ONLY" if category == "WET" else "DRY_ONLY"


def frac(txt):
    m = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", txt)
    if m:
        return int(m.group(1)) / int(m.group(2))
    m = re.fullmatch(rf"\s*({NUM})\s*", txt)
    return float(m.group(1)) if m else None


def header_wet(header):
    m = re.search(r"濕糧\s*([0-9]+(?:\s*/\s*[0-9]+|\.[0-9]+)?)\s*包", header)
    return frac(m.group(1)) if m else None


def parse_amount(cell, mode, plain_is_dry=False):
    """回傳 (dry_min, dry_max, wet_pouch, cup_text, status)。支援『24 g』『70 公克』『29-49』『1+12-20g』『5 + 1/2』。"""
    cup = " ".join(re.findall(r"[（(](.*?)[）)]", cell))
    txt = re.sub(r"[（(].*?[）)]", "", cell).replace("\u00a0", " ").strip()
    if not txt or txt in ("-", "–", "—"):
        return "", "", "", cup, "EMPTY"
    dmin = dmax = wet = 0.0
    ok = True
    for tok in [t.strip() for t in re.split(r"\+(?=\s*\d)", txt) if t.strip()]:
        m = re.fullmatch(rf"{RANGE}\s*({GRAM})?", tok, re.I)
        f = frac(tok)
        if m and m.group(3):                     # 有克的單位 → 乾糧克數
            dmin += float(m.group(1))
            dmax += float(m.group(2) or m.group(1))
        elif f is not None:
            if mode == "DRY_ONLY" or plain_is_dry:
                dmin += f
                dmax += f
            else:
                wet += f
        elif m:                                   # 沒有單位的範圍（例：29-49）
            if mode == "WET_ONLY":
                wet += float(m.group(1))
            else:
                dmin += float(m.group(1))
                dmax += float(m.group(2) or m.group(1))
        else:
            ok = False
    return (dmin or ""), (dmax if dmax and dmax != dmin else ""), (wet or ""), cup, ("OK" if ok else "PARTIAL")


NUM_ONLY = re.compile(rf"\s*{RANGE}\s*$")


def _is_data_key(key):
    return parse_kg(key)[0] != "" or parse_age(key)[0] != "" or bool(NUM_ONLY.fullmatch(key))


def split_segments(grid):
    """同一個 <table> 可能疊著兩段以上的表（例：3000『只餵乾糧』＋『乾濕換餵…』）。
    判斷：已經出現過資料列之後，又連續出現 ≥2 列「第一欄不是資料」的表頭列 → 從第一個表頭列起另起一段。"""
    cuts, seen_data = [], False
    for i, r in enumerate(grid):
        key = r[0] if r else ""
        if _is_data_key(key):
            if i >= 1:
                seen_data = True
            continue
        nxt = grid[i + 1][0] if i + 1 < len(grid) and grid[i + 1] else ""
        prev = grid[i - 1][0] if i >= 1 and grid[i - 1] else ""
        if seen_data and _is_data_key(prev) and nxt and not _is_data_key(nxt):
            cuts.append(i)
            seen_data = False
    bounds = [0] + cuts + [len(grid)]
    return [grid[a:b] for a, b in zip(bounds, bounds[1:])]


def title_wet_pouch(title):
    """段落標題裡的每日濕糧包數，例：『乾濕換餵 每日1/2包皇家幼犬主食濕糧 85 g』→ 0.5。"""
    m = re.search(r"每日\s*([0-9]+(?:\s*/\s*[0-9]+|\.[0-9]+)?)\s*包", title)
    return frac(m.group(1)) if m else None


def parse_guides(pid, category, html):
    p = TableParser()
    p.feed(html or "")
    out = []
    for ti, (caption, rows) in enumerate(p.tables, 1):
        whole = build_grid(rows)
        if len(whole) < 2:
            continue
        w = max(len(r) for r in whole)
        whole = [r + [""] * (w - len(r)) for r in whole]
        segments = split_segments(whole)
        row_offset = 0
        for grid in segments:
            if len(grid) >= 2:
                out.extend(_parse_segment(pid, category, ti, caption, grid, len(segments) > 1, row_offset))
            row_offset += len(grid)
    return out


def _parse_segment(pid, category, ti, caption, grid, split, row_offset):
    out = []
    # 橫向表：表頭是一排重量、左欄是活動量 → 轉置成「列＝重量、欄＝活動量」
    if (all(parse_kg(c)[0] != "" for c in grid[0][1:] if c)
            and any(re.search("輕度|中度|重度|活動", r[0]) for r in grid[1:])):
        grid = [list(col) for col in zip(*grid)]
    ncols = max(len(r) for r in grid)
    # 找出第一個資料列：第一欄是「重量／月齡」；純數字時，需要表頭說明單位（公斤／體重／月）
    first_data, unit_hint = None, ""
    for i, r in enumerate(grid):
        if not r:
            continue
        key = r[0]
        head_txt = " ".join(g[0] for g in grid[:i] if g)
        if parse_kg(key)[0] != "" or parse_age(key)[0] != "":
            first_data = i
            break
        if i >= 1 and NUM_ONLY.fullmatch(key) and re.search(r"公斤|kg|體重|月|週|周", head_txt, re.I):
            first_data = i
            unit_hint = ("week" if re.search(r"週|周", head_txt) else
                         "age" if (re.search(r"幾個月|月齡", head_txt)
                                   or (re.search(r"月", head_txt) and not re.search(r"公斤|kg|體重", head_txt, re.I))) else "kg")
            break
    if first_data is None:
        return out
    heads = []
    for r in grid[:first_data]:
        r = [""] * (ncols - len(r)) + r
        fixed, last = [], ""
        for x in r:
            if x in ("-", "–", "—"):
                x = last
            elif x:
                last = x
            fixed.append(x)
        heads.append(fixed)
    col_head = []
    for ci in range(ncols):
        parts = []
        for h in heads:
            if h[ci] and h[ci] not in parts:
                parts.append(h[ci])
        col_head.append(" ".join(parts))
    title = col_head[0]
    cond = "OVERWEIGHT" if "過重" in title else "IDEAL" if "理想" in title else "NA"
    cap_age = parse_age(caption)
    age_cols = [ci for ci in range(1, ncols) if re.search(r"幾個月|月齡", col_head[ci])]
    for ri, row in enumerate(grid[first_data:], 1):
        key = row[0] if row else ""
        if not row or not (parse_kg(key)[0] != "" or parse_age(key)[0] != "" or NUM_ONLY.fullmatch(key)):
            continue
        w_lo, w_hi = parse_kg(key)
        a_lo, a_hi = parse_age(key)
        if w_lo == "" and a_lo == "":
            m = NUM_ONLY.fullmatch(key)
            v, v2 = float(m.group(1)), (float(m.group(2)) if m.group(2) else "")
            if unit_hint == "week":
                a_lo, a_hi = round(v / 4.345, 1), (round(v2 / 4.345, 1) if v2 != "" else "")
            elif unit_hint == "age":
                a_lo, a_hi = round(v), (round(v2) if v2 != "" else "")
            else:
                w_lo, w_hi = v, v2
        row_age = None                       # 『幾個月』欄：把月齡套用到同一列的其他欄
        for ci in age_cols:
            if ci < len(row):
                row_age = parse_age(row[ci] + "月") if re.fullmatch(rf"\s*{RANGE}\s*", row[ci]) else None
        for ci in range(1, len(row)):
            hdr = col_head[ci]
            if ci in age_cols:
                continue
            mode = feed_mode(hdr + " " + (caption if "只餵" in caption else ""), category)
            hw = header_wet(hdr)
            if split:                            # 同一個 <table> 疊了多段表：模式與濕糧包數看該段的標題
                if re.search(r"乾|濕", title):
                    mode = feed_mode(title, category)
                if hw is None:
                    hw = title_wet_pouch(title)
            ww_lo, ww_hi = (w_lo, w_hi) if w_lo != "" else parse_kg(hdr)
            aa_lo, aa_hi = (a_lo, a_hi) if a_lo != "" else (row_age or parse_age(hdr))
            if aa_lo == "" and cap_age[0] != "":
                aa_lo, aa_hi = cap_age
            # 幼犬／幼貓表：列是月齡，表頭的重量是「預期成年體重」，不是目前體重
            exp_lo = exp_hi = ""
            if w_lo == "" and ww_lo != "" and (aa_lo != "" or "預期" in hdr or "預期" in title):
                exp_lo, exp_hi, ww_lo, ww_hi = ww_lo, ww_hi, "", ""
            act = "LOW" if "輕度" in hdr else "MEDIUM" if "中度" in hdr else "HIGH" if "重度" in hdr else "NA"
            dmin, dmax, wet, cup, status = parse_amount(row[ci], mode, plain_is_dry=hw is not None)
            if hw is not None and dmin != "":
                wet = hw
            out.append({"rc_item_code": pid, "table_no": ti, "row_no": row_offset + ri, "col_no": ci,
                        "table_title": title, "caption": caption, "row_key_raw": key, "col_key_raw": hdr,
                        "body_weight_kg_min": ww_lo, "body_weight_kg_max": ww_hi,
                        "expected_adult_weight_kg_min": exp_lo, "expected_adult_weight_kg_max": exp_hi,
                        "age_month_min": aa_lo, "age_month_max": aa_hi, "activity_level": act, "feed_mode": mode,
                        "body_condition": cond, "dry_g_min": dmin, "dry_g_max": dmax, "wet_pouch": wet,
                        "cup_text": cup, "cell_raw": row[ci], "parse_status": status})
    return out


# ------------------------------------------------------------ 主流程
def codes(lst):
    return [x.get("code") for x in (lst or []) if isinstance(x, dict) and x.get("code")]


def run():
    details = {}
    for p in glob.glob(str(RAW / "rc" / "detail_*.json")):
        d = read_json(p)
        details[str(d.get("world_wide_main_item"))] = d
    listed = {}
    for p in sorted(glob.glob(str(RAW / "rc" / "list_*_*.json"))):
        for it in read_json(p).get("products", []):
            listed[str(it["analyticsData"]["mainItemCode"])] = it
    ids = sorted(set(listed) | set(details), key=lambda x: int(x) if x.isdigit() else 0)

    products, packages, ingr_rows, pi_rows, guides = [], [], [], [], []
    pc_rows, pb_rows, ps_rows, benefits, mix = [], [], [], [], []
    ingredient_ids, specific_needs = {}, {}
    qa = defaultdict(list)

    for pid in ids:
        d, it = details.get(pid), listed.get(pid)
        if not d and not it:
            continue
        ana = (it or {}).get("analyticsData", {})
        species = SPECIES.get(((d or {}).get("species") or [{}])[0].get("code") if d else ana.get("specie"), "")
        title = (d or {}).get("product_title") or ana.get("title") or ""
        sub = ((d or {}).get("digital_sub_category") or {}).get("code") or ana.get("subCategory")
        category = CATEGORY.get(sub, "")
        row = {"rc_item_code": pid, "model_code": model_code(title), "product_name": title, "species": species,
               "category": category, "detail_available": "Y" if d else "N",
               "source_url": page_url(species, ana.get("titleUrl"), pid)}
        if not d:
            row["status"] = "UNKNOWN"
            products.append(row)
            qa["no_detail"].append(pid)
            for b in (it or {}).get("breeds", []):
                if b != "any":
                    pb_rows.append({"rc_item_code": pid, "breed_code": b})
            continue

        amin = to_months(d.get("feeding_period_minimum_age"))
        amax = to_months(d.get("feeding_period_maximum_age"))
        sizes = codes(d.get("pet_size"))
        lows = [SIZE_RANGE[s][0] for s in sizes if s in SIZE_RANGE]
        highs = [SIZE_RANGE[s][1] for s in sizes if s in SIZE_RANGE]
        wmin = min(lows) if lows else ""
        wmax = "" if (not highs or None in highs) else max(highs)
        parts = comp_parts(d.get("composition"))
        comp_raw = parts.get("composition", "")
        ingredients, nutr, additives, analysis = parse_composition(
            comp_raw, parts.get("additives", ""), parts.get("analytical_constituants", ""))
        energy = d.get("reference_energy_value_per_weight") or {}
        kcal = energy.get("amount", "") if str(energy.get("unit", "")).lower() == "kcal/kg" else ""
        env = codes(d.get("environment"))
        pub = d.get("workflow_status") == "published" and d.get("enabled") and d.get("active")
        row.update({
            "age_min_month": amin, "age_max_month": amax, "weight_min_kg": wmin, "weight_max_kg": wmax,
            "neutered_target": "NEUTERED" if d.get("sterilized") else "ANY",
            "environment": "INDOOR" if "indoor" in env else "ANY",
            "kcal_per_kg": kcal, "energy_basis": energy and d.get("reference_energy_name", ""), **nutr,
            "additives_text": additives, "composition_raw": clean_text(comp_raw), "analysis_raw": analysis,
            "legal_heading": clean_text(parts.get("legal_text_heading", "")),
            "range_code": (d.get("range") or {}).get("code", ""), "density": d.get("density", ""),
            "retailers": "|".join(codes(d.get("retailer_list"))),
            "description": clean_text(d.get("product_description_short_audience_pet_owner")),
            "image_url": (d.get("thumbnail") or {}).get("url", ""),
            "lifestages": "|".join(codes(d.get("lifestage"))),
            "product_destination": d.get("product_destination", ""),
            "pack_summary": clean_text((d.get("legal_text_heading") or "")).replace("\n", " / "),
            "status": "ON_SALE" if pub else "DISCONTINUED",
        })
        products.append(row)
        for field in ("age_min_month", "kcal_per_kg", "protein_pct", "fat_pct"):
            if row[field] == "":
                qa[f"missing_{field}"].append(pid)
        if not ingredients:
            qa["no_ingredients"].append(pid)
        if not sizes and species == "DOG" and category != "MILK":
            qa["dog_no_pet_size"].append(pid)

        # 包裝
        for pk in d.get("packs") or []:
            ean = str(pk.get("ean") or "").strip()
            if not ean:
                continue
            unit_g = pk.get("weight_in_grams") or ""
            cnt = pk.get("number_of_unit") or 1
            packages.append({"rc_item_code": pid, "sku": ean, "unit_weight_g": unit_g, "unit_count": cnt,
                             "net_weight_g": unit_g * cnt if unit_g != "" else "",
                             "pack_format": pk.get("format", ""), "pack_size_text": pk.get("base_pack_size", ""),
                             "list_price": "", "price_basis": "", "price_source": "", "price_observed_at": ""})
        if not d.get("packs"):
            qa["no_packs"].append(pid)

        # 成分（名稱沿用官網印刷的完整寫法，含括號；過敏原類別另成一張關聯表，因為一個成分可能涉及多個類別）
        for seq, (label, lang) in enumerate(ingredients, 1):
            if label not in ingredient_ids:
                al = allergens_of(label)
                ingredient_ids[label] = {"ingredient_name": label, "lang": lang, "allergens": al,
                                         "origin_unspecified": "TRUE" if (not al and UNSPECIFIED.search(label)) else "FALSE",
                                         "used_by": 0}
            ingredient_ids[label]["used_by"] += 1
            pi_rows.append({"rc_item_code": pid, "ingredient_name": label, "seq_no": seq})

        # 特殊需求、品種、體型、特色、搭配
        for sn in d.get("specific_needs") or []:
            specific_needs[sn["code"]] = sn.get("label", "")
            pc_rows.append({"rc_item_code": pid, "condition_code": sn["code"],
                            "basis": "官網產品頁標示之特殊需求（specific_needs）"})
        for b in codes(d.get("breed")):
            if b != "any":
                pb_rows.append({"rc_item_code": pid, "breed_code": b})
        for s in sizes:
            if s in SIZE_ENUM:
                ps_rows.append({"rc_item_code": pid, "size_code": s, "adult_size": SIZE_ENUM[s]})
        for i, b in enumerate(d.get("local_benefits") or [], 1):
            if b.get("label") or b.get("benefit_description"):
                benefits.append({"rc_item_code": pid, "seq_no": i, "label": clean_text(b.get("label")),
                                 "description": clean_text(b.get("benefit_description"))})
        assoc = d.get("associations") or {}
        for kind, key in (("BEST_MATCH", "mix_feeding_best_match_association"),
                          ("ALTERNATIVE", "mix_feeding_alternative_association")):
            for a in assoc.get(key) or []:
                if isinstance(a, dict) and a.get("world_wide_main_item"):
                    mix.append({"rc_item_code": pid, "partner_item_code": str(a["world_wide_main_item"]), "kind": kind})

        # 餵食指南
        g = parse_guides(pid, category, d.get("feeding_guideline_html"))
        guides.extend(g)
        if not g and category != "MILK":
            qa["no_feeding_guide"].append(pid)
        if any(x["parse_status"] != "OK" for x in g):
            qa["guide_parse_issues"].append(pid)

    # 條件（官網需求 + 手動種子）
    cond = {}
    for r in read_csv(SEED / "condition_manual.csv"):
        cond[r["condition_code"]] = {**r, "source": "manual"}
    for code, label in specific_needs.items():
        cond.setdefault(code, {"condition_code": code, "condition_name": label, "category": "SPECIAL_NEED",
                               "allergen_group": "", "vet_referral": "FALSE", "source": "rc_specific_needs"})
    # 品種
    breeds = {r["breed_code"]: r for r in read_csv(SEED / "breed.csv")}
    unknown_breed = sorted({r["breed_code"] for r in pb_rows if r["breed_code"] not in breeds})
    for code in unknown_breed:
        sp = next((p["species"] for p in products if p["rc_item_code"] == next(
            r["rc_item_code"] for r in pb_rows if r["breed_code"] == code)), "")
        breeds[code] = {"breed_code": code, "species": sp, "breed_name": code, "aliases": "NEEDS_NAME"}

    ing_review = sorted(ingredient_ids.values(), key=lambda x: -x["used_by"])
    pfields = ["rc_item_code", "model_code", "product_name", "species", "category", "age_min_month", "age_max_month",
               "neutered_target", "environment", "kcal_per_kg", "energy_basis",
               "protein_pct", "fat_pct", "fiber_pct", "ash_pct", "moisture_pct", "nfe_pct", "additives_text",
               "composition_raw", "analysis_raw", "description", "image_url", "lifestages", "product_destination",
               "pack_summary", "status", "detail_available", "source_url", "legal_heading", "range_code", "density",
               "retailers"]
    write_csv(CLEAN / "product.csv", products, pfields)
    write_csv(CLEAN / "product_package.csv", packages, ["rc_item_code", "sku", "unit_weight_g", "unit_count",
              "net_weight_g", "pack_format", "pack_size_text", "list_price", "price_basis", "price_source",
              "price_observed_at"])
    write_csv(CLEAN / "ingredient.csv", [{"ingredient_name": r["ingredient_name"], "lang": r["lang"],
              "origin_unspecified": r["origin_unspecified"]} for r in ing_review],
              ["ingredient_name", "lang", "origin_unspecified"])
    write_csv(CLEAN / "ingredient_allergen.csv", [{"ingredient_name": r["ingredient_name"], "allergen_group": g}
              for r in ing_review for g in r["allergens"]], ["ingredient_name", "allergen_group"])
    write_csv(CLEAN / "product_ingredient.csv", pi_rows, ["rc_item_code", "ingredient_name", "seq_no"])
    write_csv(CLEAN / "feeding_guide.csv", guides, ["rc_item_code", "table_no", "row_no", "col_no", "table_title", "caption",
              "row_key_raw", "col_key_raw", "body_weight_kg_min", "body_weight_kg_max", "expected_adult_weight_kg_min",
              "expected_adult_weight_kg_max", "age_month_min", "age_month_max",
              "activity_level", "feed_mode", "body_condition", "dry_g_min", "dry_g_max", "wet_pouch", "cup_text",
              "cell_raw", "parse_status"])
    write_csv(CLEAN / "condition.csv", list(cond.values()), ["condition_code", "condition_name", "category",
              "allergen_group", "vet_referral", "source"])
    write_csv(CLEAN / "product_condition.csv", pc_rows, ["rc_item_code", "condition_code", "basis"])
    write_csv(CLEAN / "breed.csv", list(breeds.values()), ["breed_code", "species", "breed_name", "aliases"])
    write_csv(CLEAN / "product_breed.csv", pb_rows, ["rc_item_code", "breed_code"])
    write_csv(CLEAN / "product_size.csv", ps_rows, ["rc_item_code", "size_code", "adult_size"])
    write_csv(CLEAN / "product_benefit.csv", benefits, ["rc_item_code", "seq_no", "label", "description"])
    write_csv(CLEAN / "product_mixfeed.csv", mix, ["rc_item_code", "partner_item_code", "kind"])
    write_csv(CLEAN / "ingredient_review.csv", [{**r, "allergens": "|".join(r["allergens"])} for r in ing_review],
              ["ingredient_name", "lang", "allergens", "origin_unspecified", "used_by"])

    gs = Counter(x["parse_status"] for x in guides)
    report = {
        "products": len(products), "with_detail": sum(1 for p in products if p["detail_available"] == "Y"),
        "by_species_category": dict(Counter(f"{p['species']}/{p['category']}" for p in products)),
        "packages": len(packages), "ingredients_distinct": len(ing_review),
        "ingredients_with_allergen": sum(1 for r in ing_review if r["allergens"]),
        "ingredients_origin_unspecified": sum(1 for r in ing_review if r["origin_unspecified"] == "TRUE"),
        "ingredients_english": sum(1 for r in ing_review if r["lang"] == "en"),
        "guide_cells": dict(gs), "unknown_breed_codes": unknown_breed,
        "conditions_from_rc": sorted(specific_needs), "mixfeed_pairs": len(mix),
        "issues": {k: v for k, v in qa.items()},
    }
    save_json(CLEAN / "rc_qa.json", report)
    print(f"完成：{len(products)} 項產品（有詳情 {report['with_detail']}），{len(packages)} 個包裝，"
          f"{len(pi_rows)} 筆成分，{len(guides)} 格餵食指南（{dict(gs)}）")


if __name__ == "__main__":
    run()
