"""產生計畫書樣式的 ER Diagram（依模組拆成五張子圖，Chen 表示法、黑白）。

圖形意義（與計畫書相同）：
  矩形＝實體、雙框矩形＝弱實體、虛線矩形＝屬性畫在其他子圖的實體；
  菱形＝關係、雙框菱形＝識別關係；橢圓＝屬性（底線＝主鍵、虛線底線＝部分鍵）、
  虛線橢圓＝衍生屬性、雙框橢圓＝多值屬性、橢圓再接橢圓＝複合屬性；
  雙線＝全部參與（total participation），線旁的 1／N／M 為基數。
實體的屬性由 DDL 取得（不含外部鍵欄位）；關係、基數與參與方式在本檔定義。
用法：python report/tools/gen_er.py → report/report_LaTex/figures/er_<n>.pdf
"""
import subprocess

from ddl import ROOT, parse

OUT = ROOT / "report/report_LaTex/figures"

WEAK = {"pet_record": ("pet_id", "recorded_at"), "feeding_guide": ("product_id", "guide_no"),
        "product_benefit": ("product_id", "seq_no")}
DERIVED = {"pet": ["age"]}
MULTI = {"product": [("adult_size", "product_size")], "ingredient": [("allergen_group", "ingredient_allergen")]}
COMPOSITE = {
    "product": {"age_range": ["age_min_month", "age_max_month"],
                "nutrition": ["protein_pct", "fat_pct", "fiber_pct", "ash_pct", "moisture_pct", "nfe_pct", "kcal_per_kg"]},
    "product_package": {"reference_price": ["list_price", "price_basis", "price_source", "price_observed_at"]},
    "feeding_guide": {"body_weight_range": ["body_weight_kg_min", "body_weight_kg_max"],
                      "adult_weight_range": ["expected_adult_weight_kg_min", "expected_adult_weight_kg_max"],
                      "age_month_range": ["age_month_min", "age_month_max"],
                      "dry_g_range": ["dry_g_min", "dry_g_max"]},
    "recommendation": {"conditions_used": ["weight_kg_used", "age_month_used", "activity_level_used",
                                           "neutered_used", "bcs_used", "adult_size_used"]},
}

# 關係：(名稱, [(實體, 基數, 全部參與?)], 關係屬性所在的表, 識別關係?)
FIGURES = [
    ("er_1", ["area", "shelter", "account", "shelter_application", "sync_log", "shelter_animal"], [
        ("LOCATED_IN", [("shelter", "N", True), ("area", "1", False)], None, False),
        ("WORKS_AT", [("account", "N", False), ("shelter", "1", False)], None, False),
        ("APPLIES_FOR", [("shelter_application", "N", True), ("shelter", "1", False)], None, False),
        ("SUBMITS", [("shelter_application", "N", True), ("account", "1", False)], None, False),
        ("REVIEWS", [("shelter_application", "N", False), ("account", "1", False)], None, False),
        ("RUNS", [("sync_log", "N", False), ("account", "1", False)], None, False),
        ("HOUSES", [("shelter_animal", "N", True), ("shelter", "1", False)], None, False),
        ("SYNCED_BY", [("shelter_animal", "N", True), ("sync_log", "1", False)], None, False),
    ]),
    ("er_2", ["breed", "pet", "adoption_transfer", "@shelter_animal", "@shelter", "@account"], [
        ("OF_BREED", [("pet", "N", True), ("breed", "1", False)], None, False),
        ("SOURCE_OF", [("pet", "1", False), ("shelter_animal", "1", False)], None, False),
        ("CARES_FOR", [("pet", "N", False), ("shelter", "1", False)], None, False),
        ("OWNS", [("pet", "N", False), ("account", "1", False)], None, False),
        ("TRANSFERS", [("adoption_transfer", "N", True), ("pet", "1", False)], None, False),
        ("INITIATES", [("adoption_transfer", "N", True), ("account", "1", False)], None, False),
        ("ADOPTS", [("adoption_transfer", "N", True), ("account", "1", False)], None, False),
        ("FROM_SHELTER", [("adoption_transfer", "N", True), ("shelter", "1", False)], None, False),
    ]),
    ("er_3", ["pet_record", "condition", "diet_record", "@pet", "@account", "@product"], [
        ("LOGS", [("pet_record", "N", True), ("pet", "1", False)], None, True),
        ("RECORDS", [("pet_record", "N", True), ("account", "1", False)], None, False),
        ("HAS_CONDITION", [("pet", "M", False), ("condition", "N", False)], "pet_condition", False),
        ("DIET_OF", [("diet_record", "N", True), ("pet", "1", False)], None, False),
        ("RECORDS_DIET", [("diet_record", "N", True), ("account", "1", False)], None, False),
        ("FED_WITH", [("diet_record", "N", False), ("product", "1", False)], None, False),
    ]),
    ("er_4", ["product", "product_package", "feeding_guide", "product_benefit", "ingredient", "@condition", "@breed"], [
        ("PACKAGED_AS", [("product_package", "N", True), ("product", "1", False)], None, False),
        ("GUIDES", [("feeding_guide", "N", True), ("product", "1", False)], None, True),
        ("DESCRIBES", [("product_benefit", "N", True), ("product", "1", False)], None, True),
        ("CONTAINS", [("product", "M", False), ("ingredient", "N", False)], "product_ingredient", False),
        ("SUITS", [("product", "M", False), ("condition", "N", False)], "product_condition", False),
        ("FOR_BREED", [("product", "M", False), ("breed", "N", False)], None, False),
        ("PAIRS_WITH", [("product", "M", False), ("product", "N", False)], "product_pair", False),
    ]),
    ("er_5", ["recommendation", "feedback", "group_summary", "@account", "@pet", "@product", "@condition", "@shelter"], [
        ("REQUESTS", [("recommendation", "N", True), ("account", "1", False)], None, False),
        ("RECEIVES", [("recommendation", "N", True), ("pet", "1", False)], None, False),
        ("RECOMMENDS", [("recommendation", "M", False), ("product", "N", False)], "recommendation_item", False),
        ("CONSIDERS", [("recommendation", "M", False), ("condition", "N", False)], None, False),
        ("GIVES", [("feedback", "N", True), ("pet", "1", False)], None, False),
        ("ABOUT", [("feedback", "N", True), ("product", "1", False)], None, False),
        ("CREATES", [("group_summary", "N", True), ("account", "1", False)], None, False),
        ("FOR_SHELTER", [("group_summary", "N", False), ("shelter", "1", False)], None, False),
        ("FOR_HOUSEHOLD", [("group_summary", "N", False), ("account", "1", False)], None, False),
        ("COVERS", [("group_summary", "M", False), ("pet", "N", False), ("recommendation", "1", False)],
         "group_summary_pet", False),
    ]),
]


def html_label(name, kind):
    if kind == "pk":
        return f"<<U>{name}</U>>"
    if kind == "partial":
        return (f'<<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="0" CELLSPACING="0"><TR>'
                f'<TD BORDER="1" SIDES="B" STYLE="dashed">{name}</TD></TR></TABLE>>')
    return f'"{name}"'


def entity_attrs(tables, t):
    d = tables[t]
    fkcols = {c for cols, *_ in d["fks"] for c in cols}
    attrs = []
    owner_fk, partial = WEAK.get(t, (None, None))
    for c in d["cols"]:
        n = c["name"]
        if n in fkcols and n != partial:
            continue
        kind = "partial" if n == partial else ("pk" if c["pk"] else "plain")
        attrs.append((n, kind))
    return attrs


def build(tables, fname, entities, rels):
    L = ['graph G {',
         '  graph [layout=neato, overlap=false, sep="+14", esep="+6", splines=false, mode=KK, pad=0.2, fontname="Helvetica"];',
         '  node [fontname="Helvetica", fontsize=14, color=black, penwidth=0.8];',
         '  edge [color=black, penwidth=0.8, fontname="Helvetica", fontsize=14, labelfontsize=14, labeldistance=1.6, labelangle=25];']
    shown = []
    for e in entities:
        ext = e.startswith("@")
        t = e.lstrip("@")
        shown.append(t)
        attrs = {"shape": "box", "label": f'"{t.upper()}"', "fontsize": 15, "fontname": '"Helvetica-Bold"', "margin": '"0.12,0.05"'}
        if ext:
            attrs["style"] = "dashed"
        elif t in WEAK:
            attrs["peripheries"] = 2
        L.append(f'  E_{t} [{", ".join(f"{k}={v}" for k, v in attrs.items())}];')
        if ext:
            continue
        comp = COMPOSITE.get(t, {})
        in_comp = {c: g for g, cs in comp.items() for c in cs}
        for n, kind in entity_attrs(tables, t):
            if n in in_comp:
                continue
            L.append(f'  A_{t}_{n} [shape=ellipse, label={html_label(n, kind)}, margin="0.02,0.01", height=0.28];')
            L.append(f'  E_{t} -- A_{t}_{n} [len=0.9];')
        for g, cs in comp.items():
            L.append(f'  A_{t}_{g} [shape=ellipse, label="{g}", margin="0.02,0.01", height=0.28];')
            L.append(f'  E_{t} -- A_{t}_{g} [len=1.1];')
            for c in cs:
                L.append(f'  A_{t}_{c} [shape=ellipse, label="{c}", margin="0.02,0.01", height=0.3, fontsize=13];')
                L.append(f'  A_{t}_{g} -- A_{t}_{c} [len=0.8];')
        for n in DERIVED.get(t, []):
            L.append(f'  A_{t}_{n} [shape=ellipse, style=dashed, label="{n}", margin="0.02,0.01", height=0.28];')
            L.append(f'  E_{t} -- A_{t}_{n} [len=0.9];')
        for n, _src in MULTI.get(t, []):
            L.append(f'  A_{t}_{n} [shape=ellipse, peripheries=2, label="{n}", margin="0.02,0.01", height=0.28];')
            L.append(f'  E_{t} -- A_{t}_{n} [len=0.9];')
    for name, ends, attr_table, identifying in rels:
        for t, *_ in ends:
            assert t in shown, (fname, name, t)
        L.append(f'  R_{name} [shape=diamond, label="{name}", fontsize=12, fontname="Helvetica-Bold", margin="0.02,0.02"'
                 f'{", peripheries=2" if identifying else ""}];')
        recursive = len({t for t, *_ in ends}) < len(ends)
        for i, (t, card, total) in enumerate(ends):
            style = [f'headlabel="{card}"', "len=1.8"]
            if total:
                style.append('color="black:invis:black"')
            if recursive:
                style.append(f'headport={"s" if i == 0 else "e"}')
            L.append(f'  R_{name} -- E_{t} [{", ".join(style)}];')
        if attr_table:
            d = tables[attr_table]
            fkcols = {c for cols, *_ in d["fks"] for c in cols}
            for c in d["cols"]:
                if c["name"] in fkcols:
                    continue
                n = c["name"]
                L.append(f'  A_{name}_{n} [shape=ellipse, label="{n}", margin="0.02,0.01", height=0.28];')
                L.append(f'  R_{name} -- A_{name}_{n} [len=0.8];')
    L.append("}")
    return "\n".join(L)


def _cross(p1, p2, p3, p4):
    def ccw(a, b, c):
        return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = ccw(p3, p4, p1), ccw(p3, p4, p2), ccw(p1, p2, p3), ccw(p1, p2, p4)
    return (d1 > 0) != (d2 > 0) and (d3 > 0) != (d4 > 0)


def _through(p, q, box):
    """線段 pq 是否穿過矩形 box（以四邊是否與線段相交判斷）。"""
    x, y, w, h = box
    cs = [(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]
    return any(_cross(p, q, cs[i], cs[(i + 1) % 4]) for i in range(4))


def badness(plain):
    """neato -Tplain 的結果：計算線段交叉數與線段穿過其他圖形的次數。"""
    nodes, edges = {}, []
    for line in plain.splitlines():
        f = line.split()
        if f[0] == "node":
            nodes[f[1]] = tuple(map(float, f[2:6]))
        elif f[0] == "edge":
            edges.append((f[1], f[2]))
    segs = [(nodes[a][:2], nodes[b][:2], a, b) for a, b in edges]
    score = 0
    for i in range(len(segs)):
        p, q, a, b = segs[i]
        for j in range(i + 1, len(segs)):
            r, s, c, d = segs[j]
            if {a, b} & {c, d}:
                continue
            score += 3 * _cross(p, q, r, s)
        for n, box in nodes.items():
            if n not in (a, b):
                shrunk = (box[0], box[1], box[2] * 0.85, box[3] * 0.85)
                score += 5 * _through(p, q, shrunk)
    return score


def main(tries=60):
    tables = parse()
    build_dir = ROOT / "report/tools/build"
    build_dir.mkdir(exist_ok=True)
    for fname, entities, rels in FIGURES:
        dot = build_dir / f"{fname}.dot"
        dot.write_text(build(tables, fname, entities, rels), encoding="utf-8")
        best = None
        for seed in range(1, tries + 1):
            plain = subprocess.run(["neato", f"-Gstart={seed}", "-Tplain", str(dot)],
                                   capture_output=True, text=True, check=True).stdout
            score = badness(plain)
            if best is None or score < best[0]:
                best = (score, seed)
        subprocess.run(["neato", f"-Gstart={best[1]}", "-Tpdf", str(dot), "-o", str(OUT / f"{fname}.pdf")], check=True)
        print("wrote", (OUT / f"{fname}.pdf").relative_to(ROOT), f"(seed {best[1]}, 交叉／穿越分數 {best[0]})")


if __name__ == "__main__":
    main()
