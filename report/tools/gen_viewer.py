"""互動式資料庫檢視器產生器（WP-V，規格見 docs/DB_VIEWER_SPEC.md）。

讀 db/ddl（ddl.py）、Chen 模型（gen_er.py）與欄位說明（gen_datadict.py），
用 Graphviz neato 在建置時算好 ER 圖座標，輸出單一自足的 docs/db-viewer/index.html（無 CDN、無網路）。
用法：python report/tools/gen_viewer.py [--default-layout combined|panels] [--out PATH] [--tries N]
同樣的輸入產生位元組完全相同的 HTML（固定 seed、排序鍵、無時間戳；內嵌 DDL 雜湊）。
"""
import argparse
import hashlib
import json
import math
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gen_datadict as dd  # noqa: E402
import gen_er as er  # noqa: E402
from ddl import ROOT, parse  # noqa: E402

DEFAULT_OUT = ROOT / "docs/db-viewer/index.html"
DEFAULT_LAYOUT = "combined"
ASSETS = HERE / "viewer"
DDL_FILES = ["01_tables.sql", "02_constraints.sql", "03_triggers.sql", "04_indexes.sql"]


# --------------------------------------------------------------------------------------
# 1. LaTeX → 純文字（gen_datadict 的說明字串含 LaTeX）
# --------------------------------------------------------------------------------------
def latex_to_text(s):
    """把 gen_datadict 的 LaTeX 字串轉成純文字；結果不含反斜線與 $。"""
    s = re.sub(r"\$\^\{[a-z]\}\$", "", s)  # 報告也不顯示的註記上標
    s = (s.replace(r"\{", "\x01").replace(r"\}", "\x02").replace(r"\^{}", "^")
         .replace(r"\$", "＄").replace(r"\_", "_").replace(r"\%", "%"))
    s = re.sub(r"\\texttt\{([^{}]*)\}", r"\1", s)
    math_map = {r"\geq": "≥", r"\leq": "≤", r"\neq": "≠"}

    def _math(m):
        t = m.group(1)
        for k, v in math_map.items():
            t = t.replace(k, v)
        return t
    s = re.sub(r"\$([^$]*)\$", _math, s)
    s = s.replace("--", "–").replace("\x01", "{").replace("\x02", "}")
    s = re.sub(r"\s+", " ", s).strip()
    assert "\\" not in s and "$" not in s, s
    return s


# --------------------------------------------------------------------------------------
# 2. 關係 ↔ 外部鍵對應（Chen 模型的一部分；對照 DDL 驗證，缺漏或重複即失敗）
# --------------------------------------------------------------------------------------
# 每個關係擁有的 FK 槽：「子表.欄位」，複合 FK 以 + 連接欄位；空白分隔多個槽
REL_FK = {
    "LOCATED_IN": "shelter.area_id", "WORKS_AT": "account.shelter_id",
    "APPLIES_FOR": "shelter_application.shelter_id", "SUBMITS": "shelter_application.applicant_id",
    "REVIEWS": "shelter_application.reviewer_id", "RUNS": "sync_log.triggered_by",
    "HOUSES": "shelter_animal.shelter_id", "SYNCED_BY": "shelter_animal.last_sync_id",
    "OF_BREED": "pet.breed_id", "SOURCE_OF": "pet.source_animal_id", "CARES_FOR": "pet.shelter_id",
    "OWNS": "pet.owner_id", "TRANSFERS": "adoption_transfer.pet_id", "INITIATES": "adoption_transfer.staff_id",
    "ADOPTS": "adoption_transfer.adopter_id", "FROM_SHELTER": "adoption_transfer.shelter_id",
    "LOGS": "pet_record.pet_id", "RECORDS": "pet_record.recorded_by",
    "HAS_CONDITION": "pet_condition.pet_id pet_condition.condition_id",
    "DIET_OF": "diet_record.pet_id", "RECORDS_DIET": "diet_record.recorded_by", "FED_WITH": "diet_record.product_id",
    "PACKAGED_AS": "product_package.product_id", "GUIDES": "feeding_guide.product_id",
    "DESCRIBES": "product_benefit.product_id",
    "CONTAINS": "product_ingredient.product_id product_ingredient.ingredient_id",
    "SUITS": "product_condition.product_id product_condition.condition_id",
    "FOR_BREED": "product_breed.product_id product_breed.breed_id",
    "PAIRS_WITH": "product_pair.product_id product_pair.partner_product_id",
    "REQUESTS": "recommendation.requested_by", "RECEIVES": "recommendation.pet_id",
    "RECOMMENDS": "recommendation_item.rec_id recommendation_item.product_id",
    "CONSIDERS": "recommendation_condition.rec_id recommendation_condition.condition_id",
    "GIVES": "feedback.pet_id", "ABOUT": "feedback.product_id",
    "CREATES": "group_summary.requested_by", "FOR_SHELTER": "group_summary.shelter_id",
    "FOR_HOUSEHOLD": "group_summary.owner_id",
    "COVERS": "group_summary_pet.summary_id group_summary_pet.pet_id group_summary_pet.rec_id "
              "group_summary_pet.rec_id+product_id",
}


def _slot(tables, spec):
    t, cols = spec.split(".", 1)
    cols = cols.split("+")
    hit = [f for f in tables[t]["fks"] if f[0] == cols]
    if len(hit) != 1:
        sys.exit(f"REL_FK：{spec} 在 DDL 中找不到唯一對應的外部鍵")
    f = hit[0]
    return dict(child_table=t, child_cols=cols, parent_table=f[1], parent_cols=f[2], on_delete=f[3])


# --------------------------------------------------------------------------------------
# 3. 模型（規格 §4）
# --------------------------------------------------------------------------------------
def parse_triggers():
    """03_triggers.sql → {表: [{name, when, desc}]}；desc 取 CREATE FUNCTION 上方的註解。"""
    text = (ROOT / "db/ddl/03_triggers.sql").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"CREATE (?:CONSTRAINT )?TRIGGER (\w+)\s+(BEFORE|AFTER)\s+(.*?)\s+ON\s+(\w+)", text, re.S):
        name, timing, events, table = m.groups()
        events = re.sub(r"\s+", " ", events)
        fn = re.search(r"EXECUTE FUNCTION (\w+)", text[m.end():]).group(1)
        head = text[:text.index(f"CREATE FUNCTION {fn}(")]
        block = []
        for line in reversed(head.rstrip().split("\n")):
            if not line.startswith("--"):
                break
            block.append(line)
        lines = [re.sub(r"^--\s?", "", ln).strip() for ln in reversed(block)]
        lines = [ln for ln in lines if ln and not set(ln) <= {"-", "="}]
        desc = " ".join(lines)
        desc = re.sub(r"^\d+\.\s*", "", desc)
        out.setdefault(table, []).append(dict(name=name, when=f"{timing} {events}", desc=desc))
    return out


def build_model(tables=None):
    tables = tables or parse()
    entity_tables = [t for _, ents, _ in er.FIGURES for t in ents if not t.startswith("@")]
    entities = [dict(id=f"e:{t}", table=t, weak=t in er.WEAK, label=t.upper()) for t in entity_tables]

    # ---- 屬性 ----
    attributes = []

    def add(**kw):
        kw.setdefault("column", None)
        kw.setdefault("parent_id", None)
        kw.setdefault("rows", [])
        kw.setdefault("junction_table", None)
        kw.setdefault("relation_id", None)
        kw.setdefault("entity_id", None)
        kw.setdefault("fk_slots", [])
        attributes.append(kw)

    for t in entity_tables:
        comp = er.COMPOSITE.get(t, {})
        in_comp = {c: g for g, cs in comp.items() for c in cs}
        eid = f"e:{t}"
        for n, kind in er.entity_attrs(tables, t):
            if n in in_comp:
                continue
            k = {"pk": "key", "partial": "partial_key", "plain": "normal"}[kind]
            add(id=f"a:{t}.{n}", dot=f"A_{t}_{n}", entity_id=eid, column=n, kind=k, rows=[n], label=n)
        for g, cs in comp.items():
            add(id=f"a:{t}.{g}", dot=f"A_{t}_{g}", entity_id=eid, kind="composite", rows=list(cs), label=g)
            for c in cs:
                add(id=f"a:{t}.{c}", dot=f"A_{t}_{c}", entity_id=eid, column=c, kind="component",
                    parent_id=f"a:{t}.{g}", rows=[c], label=c)
        for n in er.DERIVED.get(t, []):
            add(id=f"a:{t}.{n}", dot=f"A_{t}_{n}", entity_id=eid, kind="derived", label=n)
        for n, jt in er.MULTI.get(t, []):
            assert any(c["name"] == n for c in tables[jt]["cols"]), (t, n, jt)
            slot = [_slot_for_child(tables, jt, t)]
            add(id=f"a:{t}.{n}", dot=f"A_{t}_{n}", entity_id=eid, kind="multivalued", rows=[n],
                junction_table=jt, label=n, fk_slots=slot)

    # ---- 關係 ----
    relations, seen = [], set()
    for _, _, rels in er.FIGURES:
        for name, ends, attr_table, identifying in rels:
            assert name not in seen, name
            seen.add(name)
            parts = [dict(entity_id=f"e:{t}", card=c, total=bool(tot)) for t, c, tot in ends]
            slots = [_slot(tables, s) for s in REL_FK[name].split()]
            children = {s["child_table"] for s in slots}
            junction = None
            if len(children) == 1 and next(iter(children)) not in entity_tables:
                junction = next(iter(children))
            assert (attr_table or None) == (junction if attr_table else None), (name, attr_table, junction)
            if attr_table:
                fkcols = {c for cols, *_ in tables[attr_table]["fks"] for c in cols}
                attr_ids = []
                for c in tables[attr_table]["cols"]:
                    if c["name"] in fkcols:
                        continue
                    aid = f"a:{name}.{c['name']}"
                    add(id=aid, dot=f"A_{name}_{c['name']}", relation_id=f"r:{name}", column=c["name"],
                        kind="normal", rows=[c["name"]], junction_table=attr_table, label=c["name"])
                    attr_ids.append(aid)
            else:
                attr_ids = []
            relations.append(dict(id=f"r:{name}", name=name, participants=parts, identifying=bool(identifying),
                                  fk_slots=slots, attr_ids=attr_ids, junction_table=junction, dot=f"R_{name}"))

    # ---- 字典 ----
    trig = parse_triggers()
    dictionary = []
    module_of = {t: m for m, (_, names) in enumerate(dd.MODULES) for t in names}
    for t, d in tables.items():
        fkcols = {c for cols, *_ in d["fks"] for c in cols}
        cols = []
        for c in d["cols"]:
            if c["name"] not in dd.COL[t]:
                sys.exit(f"{t}.{c['name']} 缺欄位說明（gen_datadict.COL）")
            meaning, dom = dd.COL[t][c["name"]]
            uniq, rest = dd.split_domain(dom)
            domain = "；".join(x for x in [*uniq, rest] if x)
            default = next((x[len("Default "):] for x in c["extra"] if x.startswith("Default ")), None)
            cols.append(dict(name=c["name"], type=c["type"], pk=c["pk"], fk=c["name"] in fkcols,
                             nn=bool(c["notnull"] and not c["pk"]), uq=bool(uniq), default=default,
                             generated="Generated" in c["extra"], identity="Identity" in c["extra"],
                             meaning=latex_to_text(meaning), domain=latex_to_text(domain)))
        extra = [c for c in dd.COL[t] if c not in {x["name"] for x in d["cols"]}]
        if extra:
            sys.exit(f"{t} 的說明多出 DDL 沒有的欄位：{extra}")
        dictionary.append(dict(
            table=t, meaning=dd.TABLE_MEANING[t], module=module_of[t],
            columns=cols,
            fks=[dict(cols=a, ref_table=b, ref_cols=c, on_delete=e) for a, b, c, e in d["fks"]],
            triggers=trig.get(t, []),
            derived=[n for n in er.DERIVED.get(t, [])]))
    modules = [dict(title=title, tables=list(names)) for title, names in dd.MODULES]
    ddl_hash = hashlib.sha256(b"".join((ROOT / "db/ddl" / f).read_bytes() for f in DDL_FILES)).hexdigest()[:16]
    model = dict(
        meta=dict(generated_from="db/ddl", tables=len(tables), fks=sum(len(d["fks"]) for d in tables.values()),
                  ddl_sha256=ddl_hash),
        entities=entities, attributes=attributes, relations=relations, dictionary=dictionary, modules=modules)
    validate_model(model, tables)
    return model


def _slot_for_child(tables, jt, parent):
    hit = [f for f in tables[jt]["fks"] if f[1] == parent]
    assert len(hit) == 1, (jt, parent)
    f = hit[0]
    return dict(child_table=jt, child_cols=f[0], parent_table=f[1], parent_cols=f[2], on_delete=f[3])


def validate_model(model, tables):
    """規格 §9：每張表可由實體或關係到達；每個外部鍵恰好屬於一個關係（或多值屬性）。"""
    reach = {e["table"] for e in model["entities"]}
    reach |= {r["junction_table"] for r in model["relations"] if r["junction_table"]}
    reach |= {a["junction_table"] for a in model["attributes"] if a["kind"] == "multivalued"}
    if reach != set(tables):
        sys.exit(f"無法由 ER 模型到達的表：{set(tables) - reach}")
    count = {}
    for r in model["relations"]:
        for s in r["fk_slots"]:
            count[(s["child_table"], tuple(s["child_cols"]))] = count.get((s["child_table"], tuple(s["child_cols"])), 0) + 1
    for a in model["attributes"]:
        for s in a["fk_slots"]:
            k = (s["child_table"], tuple(s["child_cols"]))
            count[k] = count.get(k, 0) + 1
    want = {(t, tuple(f[0])) for t, d in tables.items() for f in d["fks"]}
    if set(count) != want or any(v != 1 for v in count.values()):
        sys.exit(f"外部鍵未恰好對應一次：缺 {want - set(count)}，重複 {[k for k, v in count.items() if v > 1]}")


# --------------------------------------------------------------------------------------
# 4. 抽象圖（與 gen_er.build 的節點命名一致）與 neato 版面
# --------------------------------------------------------------------------------------
CH = 7.2     # 等寬 12px 字元寬
LEN_ATTR_MIN = 1.0


def node_size(kind, sub, label):
    n = len(label)
    if kind == "entity":
        return n * 7.9 + 30, 34
    if kind == "rel":
        return max(n * 9.7 + 14, 70), 50
    w = n * CH * 1.18 + 10
    return max(w, 44), 26


def graph_for(model, entities, rels):
    """與 gen_er.build 相同的節點／邊，但節點帶有模型 id。entities 可含 '@' 前綴（其他子圖的虛線複本）。"""
    ent = {e["table"]: e for e in model["entities"]}
    attrs_by_ent, attrs_by_rel = {}, {}
    for a in model["attributes"]:
        if a["entity_id"]:
            attrs_by_ent.setdefault(a["entity_id"][2:], []).append(a)
        else:
            attrs_by_rel.setdefault(a["relation_id"][2:], []).append(a)
    rel_by_name = {r["name"]: r for r in model["relations"]}
    nodes, edges, shown = {}, [], []
    for e in entities:
        ext = e.startswith("@")
        t = e.lstrip("@")
        shown.append(t)
        nodes[f"E_{t}"] = dict(dot=f"E_{t}", ref=f"e:{t}", kind="entity", label=t.upper(), weak=ent[t]["weak"], ext=ext)
        if ext:
            continue
        for a in attrs_by_ent.get(t, []):
            nodes[a["dot"]] = dict(dot=a["dot"], ref=a["id"], kind="attr", sub=a["kind"], label=a["label"])
            if a["kind"] == "component":
                edges.append(dict(a=a["parent_id"] and next(x["dot"] for x in model["attributes"] if x["id"] == a["parent_id"]),
                                  b=a["dot"], kind="comp", ref_a=a["parent_id"], ref_b=a["id"]))
            else:
                edges.append(dict(a=f"E_{t}", b=a["dot"], kind="attr", ref_a=f"e:{t}", ref_b=a["id"]))
    for name, ends, _attr_table, _ident in rels:
        r = rel_by_name[name]
        for t, *_ in ends:
            assert t in shown, (name, t)
        nodes[r["dot"]] = dict(dot=r["dot"], ref=r["id"], kind="rel", label=name, ident=r["identifying"])
        recursive = len({t for t, *_ in ends}) < len(ends)
        for i, (t, card, total) in enumerate(ends):
            edges.append(dict(a=r["dot"], b=f"E_{t}", kind="rel", card=card, total=bool(total),
                              ref_a=r["id"], ref_b=f"e:{t}", recursive=recursive, idx=i))
        for a in attrs_by_rel.get(name, []):
            nodes[a["dot"]] = dict(dot=a["dot"], ref=a["id"], kind="attr", sub="normal", label=a["label"])
            edges.append(dict(a=r["dot"], b=a["dot"], kind="attr", ref_a=r["id"], ref_b=a["id"]))
    return nodes, edges


def combined_dot(nodes, edges):
    n_attr = {}
    for e in edges:
        if e["kind"] == "attr" and e["a"].startswith("E_"):
            n_attr[e["a"]] = n_attr.get(e["a"], 0) + 1
    L = ['graph G {',
         '  graph [layout=neato, overlap=prism, overlap_scaling=3, sep="+4", splines=false, mode=KK, pad=0.2];',
         '  node [fixedsize=true, label="", shape=box, penwidth=0.8];', '  edge [penwidth=0.8];']
    for k, n in sorted(nodes.items()):
        w, h = node_size(n["kind"], n.get("sub"), n["label"])
        L.append(f'  {k} [width={(w + 26) / 72:.4f}, height={(h + 18) / 72:.4f}];')
    for e in edges:
        if e["kind"] == "attr" and e["a"].startswith("E_"):
            ln = max(LEN_ATTR_MIN, n_attr[e["a"]] * 98 / (2 * math.pi) / 72 * 1.0)
        elif e["kind"] == "attr":
            ln = 1.0
        elif e["kind"] == "comp":
            ln = 0.9
        else:
            ln = 2.0
        L.append(f'  {e["a"]} -- {e["b"]} [len={ln:.3f}];')
    L.append("}")
    return "\n".join(L)


def run_plain(dot_text, seed, work):
    work.mkdir(parents=True, exist_ok=True)
    p = work / f"s{seed}.dot"
    p.write_text(dot_text, encoding="utf-8")
    return subprocess.run(["neato", f"-Gstart={seed}", "-Tplain", str(p)], capture_output=True, text=True, check=True).stdout


def parse_plain(plain):
    """-Tplain → ({名稱: (cx, cy, w, h) 英吋}, (圖寬, 圖高))"""
    nodes, size = {}, (0, 0)
    for line in plain.splitlines():
        f = line.split()
        if f[0] == "graph":
            size = (float(f[2]), float(f[3]))
        elif f[0] == "node":
            nodes[f[1]] = tuple(map(float, f[2:6]))
    return nodes, size


def best_seed(dot_text, tries, work, label):
    best = None
    for seed in range(1, tries + 1):
        plain = run_plain(dot_text, seed, work)
        score = er.badness(plain)
        if best is None or score < best[0]:
            best = (score, seed, plain)
        print(f"  {label} seed {seed:>3}: {score}", file=sys.stderr)
    return best


def finish_layout(mode, nodes_px, edges, bbox, titles=None):
    """nodes_px: {id: dict(node fields + x,y,w,h)}（y 向下）。放置基數標籤並檢查重疊。"""
    boxes = {k: (v["x"], v["y"], v["w"], v["h"]) for k, v in nodes_px.items()}
    placed = []
    label_boxes = []
    pair_count = {}
    for e in edges:
        k = tuple(sorted((e["a"], e["b"])))
        pair_count[k] = pair_count.get(k, 0) + 1
    pair_seen = {}
    out_edges = []
    for e in edges:
        k = tuple(sorted((e["a"], e["b"])))
        bend = 0
        if pair_count[k] > 1:
            i = pair_seen.get(k, 0)
            pair_seen[k] = i + 1
            bend = (i - (pair_count[k] - 1) / 2) * 56
        ed = dict(a=e["a"], b=e["b"], kind=e["kind"], bend=bend)
        if e["kind"] == "rel":
            ed["card"] = e["card"]
            ed["total"] = e["total"]
            ent = nodes_px[e["b"]]
            rel = nodes_px[e["a"]]
            ed["lx"], ed["ly"] = _card_pos(ent, rel, bend, boxes, label_boxes, e["b"], e["a"])
            label_boxes.append((ed["lx"], ed["ly"], 14, 16))
        out_edges.append(ed)
    layout = dict(mode=mode, nodes=nodes_px, edges=out_edges, bbox=bbox)
    if titles:
        layout["titles"] = titles
    return layout


def _card_pos(ent, rel, bend, boxes, label_boxes, ent_id, rel_id):
    """基數標籤放在實體邊界外側沿線的位置；與其他節點或標籤重疊時沿線往外試幾個位置。"""
    dx, dy = rel["x"] - ent["x"], rel["y"] - ent["y"]
    d = math.hypot(dx, dy) or 1
    ux, uy = dx / d, dy / d
    t_edge = min((ent["w"] / 2) / abs(ux) if ux else 1e9, (ent["h"] / 2) / abs(uy) if uy else 1e9)
    px, py = -uy, ux
    cands = []
    for extra in range(12, int(max(d - t_edge - 10, 13)), 5):
        for off in (13, -13, 22, -22, 32, -32, 44, -44):
            cands.append((abs(off) * 0.6 + extra * 0.4, extra, off + (bend * 0.5 if bend else 0)))
    for _, extra, off in sorted(cands):
        lx = ent["x"] + ux * (t_edge + extra) + px * off
        ly = ent["y"] + uy * (t_edge + extra) + py * off
        if not _hits((lx, ly, 14, 16), boxes, label_boxes):
            return round(lx, 1), round(ly, 1)
    sys.exit(f"基數標籤 {ent_id}–{rel_id} 找不到不重疊的位置")


def _overlap(a, b, tol=2):
    return (abs(a[0] - b[0]) < (a[2] + b[2]) / 2 - tol) and (abs(a[1] - b[1]) < (a[3] + b[3]) / 2 - tol)


def _hits(lb, boxes, label_boxes, skip=()):
    return any(_overlap(lb, b) for k, b in boxes.items() if k not in skip) or any(_overlap(lb, o) for o in label_boxes)


def count_overlaps(layout):
    """節點／標籤框重疊數（容許 2px）。同時檢查所有節點都在 bbox 內。"""
    nodes = [(v["x"], v["y"], v["w"], v["h"]) for v in layout["nodes"].values()]
    labels = [(e["lx"], e["ly"], 14, 16) for e in layout["edges"] if "lx" in e]
    n = 0
    items = nodes + labels
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if _overlap(items[i], items[j]):
                n += 1
    W, H = layout["bbox"]["w"], layout["bbox"]["h"]
    outside = sum(1 for x, y, w, h in items if x - w / 2 < -0.5 or y - h / 2 < -0.5 or x + w / 2 > W + 0.5 or y + h / 2 > H + 0.5)
    return n, outside


def crossing_score(layout):
    """沿用 gen_er.badness 的計分（交叉×3＋線穿過其他節點×5），以像素座標的直線計算。"""
    lines = []
    for k, v in layout["nodes"].items():
        lines.append(f"node {k} {v['x']} {v['y']} {v['w']} {v['h']}")
    for e in layout["edges"]:
        lines.append(f"edge {e['a']} {e['b']}")
    return er.badness("\n".join(lines))


PAD = 24


def layout_combined(model, tries, work):
    entities = [e["table"] for e in model["entities"]]
    rels = [r for _, _, rs in er.FIGURES for r in rs]
    nodes, edges = graph_for(model, entities, rels)
    dot = combined_dot(nodes, edges)
    score, seed, plain = best_seed(dot, tries, work, "combined")
    pos, (gw, gh) = parse_plain(plain)
    xs = [(x - w / 2) for x, _, w, _ in ((p[0] * 72, p[1] * 72, p[2] * 72, p[3] * 72) for p in pos.values())]
    ys = [(gh - y - h / 2) * 72 for _, y, _, h in pos.values()]
    minx = min(xs)
    miny = min(ys)
    px = {}
    for k, (x, y, w, h) in pos.items():
        n = nodes[k]
        px[k] = dict(n, x=round(x * 72 - minx + PAD, 1), y=round((gh - y) * 72 - miny + PAD, 1),
                     w=round(w * 72, 1) - 26, h=round(h * 72, 1) - 18)
    W = max(v["x"] + v["w"] / 2 for v in px.values()) + PAD
    H = max(v["y"] + v["h"] / 2 for v in px.values()) + PAD
    layout = finish_layout("combined", px, edges, dict(w=round(W), h=round(H)))
    layout["info"] = dict(seed=seed, seed_score=score)
    return layout


def layout_panels(model, tries, work):
    """gen_er.FIGURES 的五張子圖：與報告相同的 dot（gen_er.build）與 seed 搜尋，排在同一張畫布。"""
    tables = parse()
    panels = []
    for fname, entities, rels in er.FIGURES:
        dot = er.build(tables, fname, entities, rels)
        best = None
        for seed in range(1, tries + 1):
            plain = run_plain(dot, seed, work)
            score = er.badness(plain)
            if best is None or score < best[0]:
                best = (score, seed, plain)
        score, seed, plain = best
        print(f"  {fname}: seed {seed}, score {score}", file=sys.stderr)
        pos, (gw, gh) = parse_plain(plain)
        nodes, edges = graph_for(model, entities, rels)
        if set(nodes) != set(pos):
            sys.exit(f"{fname}：節點與 gen_er.build 不一致 {set(nodes) ^ set(pos)}")
        panels.append((fname, nodes, edges, pos, gw * 72, gh * 72, seed, score))
    # 兩欄格狀排列
    TITLE = 44
    gap = 60
    cols = 2
    cellw = [0] * cols
    rowh = []
    for i in range(0, len(panels), cols):
        row = panels[i:i + cols]
        rowh.append(max(p[5] for p in row) + TITLE)
        for j, p in enumerate(row):
            cellw[j] = max(cellw[j], p[4])
    px, all_edges, titles = {}, [], []
    y0 = PAD
    for ri, i in enumerate(range(0, len(panels), cols)):
        x0 = PAD
        for j, (fname, nodes, edges, pos, w, h, seed, score) in enumerate(panels[i:i + cols]):
            titles.append(dict(text=f"{fname.replace('_', ' ').upper()}　" + "、".join(
                e.upper() for e in next(f[1] for f in er.FIGURES if f[0] == fname) if not e.startswith("@")),
                x=x0, y=y0 + 16, panel=fname))
            for k, (x, y, nw, nh) in pos.items():
                nid = f"{fname}:{k}"
                px[nid] = dict(nodes[k], id=nid, x=round(x0 + x * 72, 1), y=round(y0 + TITLE + h - y * 72, 1),
                               w=round(nw * 72, 1), h=round(nh * 72, 1), panel=fname)
            for e in edges:
                all_edges.append(dict(e, a=f"{fname}:{e['a']}", b=f"{fname}:{e['b']}"))
            x0 += cellw[j] + gap
        y0 += rowh[ri] + gap
    for k, v in px.items():
        v.pop("dot", None)
    W = max(v["x"] + v["w"] / 2 for v in px.values()) + PAD
    H = max(v["y"] + v["h"] / 2 for v in px.values()) + PAD
    layout = finish_layout("panels", px, all_edges, dict(w=round(W), h=round(H)), titles)
    layout["info"] = dict(seeds={p[0]: p[6] for p in panels}, seed_scores={p[0]: p[7] for p in panels})
    return layout


def layout_stats(layout):
    ov, outside = count_overlaps(layout)
    return dict(nodes=len(layout["nodes"]), edges=len(layout["edges"]), crossing_score=crossing_score(layout),
                overlaps=ov, outside_bbox=outside, width=layout["bbox"]["w"], height=layout["bbox"]["h"])


# --------------------------------------------------------------------------------------
# 5. HTML
# --------------------------------------------------------------------------------------
def _page_layout(layout):
    """只把前端需要的欄位送進頁面。"""
    nodes = []
    for k in sorted(layout["nodes"]):
        v = dict(layout["nodes"][k], id=k)
        nodes.append({kk: v[kk] for kk in ("id", "ref", "kind", "label", "x", "y", "w", "h") if kk in v}
                     | {kk: v[kk] for kk in ("sub", "weak", "ext", "ident", "panel") if v.get(kk)})
    return dict(mode=layout["mode"], nodes=nodes, edges=layout["edges"], bbox=layout["bbox"],
                titles=layout.get("titles", []))


def render_html(model, layouts, default=DEFAULT_LAYOUT):
    """layouts：{'combined': ..., 'panels': ...}，兩種版面都內嵌，頁面上可切換。"""
    attrs = [{k: v for k, v in a.items() if k != "dot"} for a in model["attributes"]]
    data = dict(meta=model["meta"] | dict(default_layout=default), entities=model["entities"], attributes=attrs,
                relations=[{k: v for k, v in r.items() if k != "dot"} for r in model["relations"]],
                dictionary=model["dictionary"], modules=model["modules"],
                layouts={m: _page_layout(l) for m, l in layouts.items()})
    blob = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace("</", "<\\/")
    tpl = (ASSETS / "template.html").read_text(encoding="utf-8")
    css = (ASSETS / "viewer.css").read_text(encoding="utf-8")
    js = (ASSETS / "viewer.js").read_text(encoding="utf-8")
    html = tpl.replace("/*__CSS__*/", css).replace("/*__JS__*/", js).replace("__DATA__", blob)
    return html.replace("\r\n", "\n")


def build(tries=None, work=None, default=DEFAULT_LAYOUT):
    """兩種版面都建置並檢查；tries = {'combined': n, 'panels': n} 或單一整數。回傳 (model, layouts, stats, html)。"""
    work = work or (ROOT / "report/tools/build/viewer")
    model = build_model()
    layouts, stats = {}, {}
    for mode, fn, n in (("combined", layout_combined, 12), ("panels", layout_panels, 60)):
        t = tries.get(mode, n) if isinstance(tries, dict) else (tries or n)
        layouts[mode] = fn(model, t, work)
        stats[mode] = layout_stats(layouts[mode])
        if stats[mode]["overlaps"] or stats[mode]["outside_bbox"]:
            sys.exit(f"{mode} 版面有重疊或超出邊界：{stats[mode]}")
    return model, layouts, stats, render_html(model, layouts, default)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--default-layout", choices=["combined", "panels"], default=DEFAULT_LAYOUT,
                    help="頁面開啟時的 ER 版面（頁面上仍可切換；兩種版面都內嵌）")
    ap.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    ap.add_argument("--tries", type=int, default=None, help="seed 搜尋次數（預設 combined 12、panels 60；同時套用到兩種版面）")
    args = ap.parse_args()
    _model, _layouts, stats, html = build(args.tries, default=args.default_layout)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(html.encode("utf-8"))
    print("wrote", args.out, f"({len(html.encode('utf-8')) / 1024:.0f} KB)", json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
