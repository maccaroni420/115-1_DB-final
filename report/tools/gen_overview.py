"""產生報告用的兩張總覽圖：精簡版 ER Diagram（er_overview.pdf）與 Relational Schema 總覽（schema_overview.pdf）。

ER 總覽：20 個實體與 33 個關係（gen_er.FIGURES 的 39 個去掉 6 個稽核關係），Chen notation、形狀意義同計畫書（HackMD）：
  矩形＝實體、雙框矩形＝弱實體、菱形＝關係、雙框菱形＝識別關係、雙線＝全部參與、線旁 1／N／M＝基數；不畫屬性。
  實體位置在本檔指定（POS：產品群在左、寵物在中、收容所與帳號在右），以 neato -n2 輸出。
Schema 總覽：見 gen_schema_overview.py（計畫書格式、三欄、直角走線；需要 numpy 與 tectonic）。
用法：python report/tools/gen_overview.py → report/report_LaTex/figures/er_overview.pdf、schema_overview.pdf
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import gen_er as er
from ddl import ROOT, parse

OUT = ROOT / "report/report_LaTex/figures"
BUILD = Path(tempfile.mkdtemp(prefix="overview_"))   # 中間的 .dot 檔放暫存資料夾，不進 repo


# ---------------------------------------------------------------- ER 總覽
def collect():
    ents, rels, seen = [], [], set()
    for _fname, entities, rs in er.FIGURES:
        for e in entities:
            if not e.startswith("@") and e not in ents:
                ents.append(e)
        for r in rs:
            assert r[0] not in seen, r[0]
            seen.add(r[0])
            rels.append(r)
    assert len(ents) == 20 and len(rels) == 39, (len(ents), len(rels))
    return ents, rels


# 總覽省略的關係：只是「由哪個帳號建立」的稽核關係（外部鍵仍列在 Data Dictionary），否則 ACCOUNT 一個實體就連出十多條線
OMIT = {"RECORDS", "RECORDS_DIET", "REQUESTS", "CREATES", "FOR_HOUSEHOLD", "RUNS"}

# 實體的位置（格子座標，x 往右、y 往下）：產品群在左、寵物在中、收容所與帳號在右；
# 同時連到 PET 與 PRODUCT 的五個實體排成中間一欄，讓這些關係都是短直線
POS = {
    "ingredient": (1.4, 0.2), "product_benefit": (-0.1, 1.5), "product": (2.2, 3.0),
    "feeding_guide": (-0.2, 4.5), "product_package": (1.6, 5.95),
    "breed": (4.9, 0.2), "feedback": (4.6, 1.65), "diet_record": (4.7, 3.0),
    "condition": (4.6, 4.4), "recommendation": (4.8, 5.95),
    "pet_record": (7.3, 0.2), "pet": (7.3, 3.0), "group_summary": (8.3, 5.95),
    "shelter_animal": (9.0, 0.6), "sync_log": (13.6, 0.6), "area": (14.2, 1.7), "shelter": (11.8, 3.0),
    "adoption_transfer": (10.6, 5.95), "account": (13.6, 5.95), "shelter_application": (14.8, 4.5),
}
UNIT_X, UNIT_Y = 150, 180         # ER 總覽一格的大小（pt）
DIAMOND_SHIFT = {                 # 微調菱形位置（格子座標）；同一對實體之間有兩個關係時往兩側錯開
    "INITIATES": (-0.2, -0.3), "ADOPTS": (0.0, 0.4), "DESCRIBES": (-0.25, -0.15),
    "HAS_CONDITION": (-0.3, 0.1), "SOURCE_OF": (0.2, 0.0), "PACKAGED_AS": (-0.2, 0.15), "CONSIDERS": (-0.25, 0.0), "SUBMITS": (-0.3, -0.3), "REVIEWS": (0.3, 0.3),
    "CONTAINS": (-0.1, -0.4), "OF_BREED": (-0.25, -0.35), "LOGS": (0.0, -0.25), "OWNS": (-0.4, -0.7), "RECOMMENDS": (-0.5, 0.4),
    "FOR_BREED": (0.54, -0.56),
}
DIAMOND_AT = {                    # 直接指定菱形位置（格子座標）：避開 OWNS 那條長線、COVERS 放在 PET 正下方
    "FOR_SHELTER": (10.58, 4.03), "FROM_SHELTER": (10.96, 5.07), "COVERS": (7.1, 5.1), "OWNS": (9.0, 3.65),
}
PAIRS_AT = (0.55, 3.0)            # 遞迴關係 PAIRS_WITH 的菱形位置，兩條線接到 PRODUCT 的左上角與左下角


def wrap(name):
    """長的關係名稱在底線後換行，菱形才不會太寬。"""
    if (len(name) <= 9 and name not in ("FED_WITH", "DIET_OF")) or "_" not in name:   # 這兩個在窄的空隙裡
        return name
    i = name.index("_") + 1
    return name[:i] + "\\n" + name[i:]


def er_overview_dot(sizes=None):
    """計畫書（HackMD）的 Chen notation：矩形＝實體、雙框矩形＝弱實體、菱形＝關係、雙框菱形＝識別關係、
    雙線＝全部參與、線旁 1／N／M＝基數（貼近實體）。總覽不畫屬性（屬性見 Data Dictionary）。
    位置全部指定（neato -n2）；sizes 為第一次輸出的實體大小，用來把基數放在實體框外側。"""
    import math
    ents, rels = collect()
    xy = lambda gx, gy: (gx * UNIT_X, -gy * UNIT_Y)
    L = ['graph G {',
         '  graph [splines=false, pad=0.1, outputorder=edgesfirst];',
         '  node [fontname="Helvetica-Bold", color=black, penwidth=1.2, style=filled, fillcolor=white];',
         '  edge [color=black, penwidth=1.1];']
    for t in ents:
        x, y = xy(*POS[t])
        L.append(f'  E_{t} [shape=box, label="{t.upper()}", fontsize=31, margin="0.07,0.05", pos="{x},{y}!"'
                 f'{", peripheries=2" if t in er.WEAK else ""}];')
    cards, pending, boxes, segs = [], [], [], []
    for name, ends, _attr, identifying in rels:
        if name in omit_set():
            continue
        pts = [POS[t] for t, *_ in ends]
        gx = sum(p[0] for p in pts) / len(pts)
        gy = sum(p[1] for p in pts) / len(pts)
        if sizes and len(pts) == 2 and pts[0] != pts[1]:
            # 二元關係：菱形放在兩個實體框邊緣之間的中點，兩邊的線一樣長
            border = []
            for (t, *_), (ox, oy) in zip(ends, reversed(pts)):
                cx, cy = POS[t]
                vx, vy = (ox - cx) * UNIT_X, (oy - cy) * UNIT_Y
                w, h = sizes[t]
                k = min(w / 2 / abs(vx) if vx else 1e9, h / 2 / abs(vy) if vy else 1e9)
                border.append((cx + vx * k / UNIT_X, cy + vy * k / UNIT_Y))
            gx, gy = (border[0][0] + border[1][0]) / 2, (border[0][1] + border[1][1]) / 2
        if name == "PAIRS_WITH":
            gx, gy = PAIRS_AT
        if name in DIAMOND_AT:
            gx, gy = DIAMOND_AT[name]
        dx, dy = DIAMOND_SHIFT.get(name, (0, 0)) if name not in DIAMOND_AT else (0, 0)
        rx, ry = xy(gx + dx, gy + dy)
        L.append(f'  R_{name} [shape=diamond, label="{wrap(name)}", fontsize=22, margin="0.0,0.0", '
                 f'pos="{rx},{ry}!"{", peripheries=2" if identifying else ""}];')
        for i, (t, card, total) in enumerate(ends):
            style = []
            if total:
                style.append('color="black:invis:black"')
            if name == "PAIRS_WITH":
                style.append(f'headport={"nw" if i == 0 else "sw"}')
            L.append(f'  R_{name} -- E_{t} [{", ".join(style)}];')
            segs.append(((name, i), (rx, ry), xy(*POS[t])))
            if sizes:
                ex, ey = xy(*POS[t])
                if name == "PAIRS_WITH":
                    w, h = sizes[t]
                    ex, ey = (ex - w / 2, ey + h / 2) if i == 0 else (ex - w / 2, ey - h / 2)
                    vx, vy = rx - ex, ry - ey
                    d = math.hypot(vx, vy)
                    ux, uy = vx / d, vy / d
                    bx, by = ex, ey
                else:
                    vx, vy = rx - ex, ry - ey
                    d = math.hypot(vx, vy)
                    ux, uy = vx / d, vy / d
                    w, h = sizes[t]
                    k = min(w / 2 / abs(ux) if ux else 1e9, h / 2 / abs(uy) if uy else 1e9)
                    bx, by = ex + ux * k, ey + uy * k          # 線離開實體框的位置
                # 線進入菱形的位置（菱形半寬 a、半高 b）
                a, b = (v / 2 for v in sizes["R:" + name])
                ux2, uy2 = (bx - rx), (by - ry)
                d2 = math.hypot(ux2, uy2)
                ux2, uy2 = ux2 / d2, uy2 / d2
                k2 = 1 / (abs(ux2) / a + abs(uy2) / b)
                dx2, dy2 = rx + ux2 * k2, ry + uy2 * k2
                px, py = -uy, ux                               # 垂直方向：基數放在線段旁邊
                if py < 0 or (abs(py) < 1e-9 and px < 0):      # 優先放在線的上方（或右方）
                    px, py = -px, -py
                pending.append((name, i, card, (bx, by), (dx2, dy2), (px, py)))
        if sizes:
            boxes.append((rx, ry, *(v * 0.95 for v in sizes["R:" + name])))   # 菱形以縮小的外框近似
    if sizes:
        for t in ents:
            x, y = xy(*POS[t])
            boxes.append((x, y, *sizes[t]))
        placed = []
        for name, i, card, (bx, by), (dx2, dy2), (px, py) in pending:
            # 由線段中點開始，試沿線的幾個位置、兩側，取第一個不壓到圖形與其他基數的位置
            for f, side in [(f, sd) for off in (13, 18, 26) for f in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8)
                            for sd in (off, -off)]:
                cx = bx + (dx2 - bx) * f + px * side
                cy = by + (dy2 - by) * f + py * side
                lab = (cx, cy, 16, 22)
                if not any(overlap(lab, o) for o in boxes + placed) and \
                        not any(seg_dist((cx, cy), p, q) < 15 for n2, p, q in segs if n2 != (name, i)):
                    break
            else:
                print("基數放不下、與其他圖形重疊：", name, card)
                cx = (bx + dx2) / 2 + px * 13
                cy = (by + dy2) / 2 + py * 13
            placed.append((cx, cy, 16, 22))
            cards.append(f'  C_{name}_{i} [shape=plaintext, style="", label="{card}", fontsize=28, '
                         f'width=0.1, height=0.1, margin=0, pos="{cx:.1f},{cy:.1f}!"];')
    L += cards
    L.append("}")
    return "\n".join(L)


def seg_dist(p, a, b):
    """點 p 到線段 ab 的距離。"""
    (px, py), (ax, ay), (bx, by) = p, a, b
    vx, vy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy or 1)))
    return ((px - ax - t * vx) ** 2 + (py - ay - t * vy) ** 2) ** 0.5


def overlap(a, b):
    """兩個以中心與寬高表示的矩形是否重疊。"""
    return abs(a[0] - b[0]) * 2 < a[2] + b[2] and abs(a[1] - b[1]) * 2 < a[3] + b[3]


def omit_set():
    return OMIT


def entity_sizes(dot_text):
    """neato -n2 -Tplain：取得每個實體框的寬高（pt）。"""
    plain = subprocess.run(["neato", "-n2", "-Tplain"], input=dot_text, capture_output=True, text=True,
                           check=True).stdout
    out = {}
    for line in plain.splitlines():
        f = line.split()
        if f[0] == "node" and f[1].startswith("E_"):
            out[f[1][2:]] = (float(f[4]) * 72, float(f[5]) * 72)
        elif f[0] == "node" and f[1].startswith("R_"):
            out["R:" + f[1][2:]] = (float(f[4]) * 72, float(f[5]) * 72)
    return out, plain


def make_er():
    sizes, _ = entity_sizes(er_overview_dot())
    dot_text = er_overview_dot(sizes)
    dot = BUILD / "er_overview.dot"
    dot.write_text(dot_text, encoding="utf-8")
    _, plain = entity_sizes(dot_text)
    w, h = map(float, plain.splitlines()[0].split()[2:4])
    pdf = OUT / "er_overview.pdf"
    subprocess.run(["neato", "-n2", "-Tpdf", str(dot), "-o", str(pdf)], check=True)
    print("wrote", pdf.relative_to(ROOT), f"(寬高比 {w / h:.2f})")
    for a, b, n in passes_through(plain):
        print(f"  注意：{a}—{b} 的線穿過或貼近 {n}，看起來會像多一條線")


def passes_through(plain):
    """找出穿過（或 8pt 內貼近）其他菱形、實體框的線段；基數標籤不算。"""
    nodes, edges, out = {}, [], []
    for line in plain.splitlines():
        f = line.split()
        if f[0] == "node" and not f[1].startswith("C_"):
            nodes[f[1]] = tuple(float(v) * 72 for v in f[2:6])
        elif f[0] == "edge":
            edges.append((f[1], f[2]))
    for a, b in edges:
        (ax, ay), (bx, by) = nodes[a][:2], nodes[b][:2]
        for n, (x, y, w, h) in nodes.items():
            if n in (a, b):
                continue
            for k in range(1, 200):
                px, py = ax + (bx - ax) * k / 200, ay + (by - ay) * k / 200
                hit = (abs(px - x) / (w / 2 + 8) + abs(py - y) / (h / 2 + 8) < 1) if n.startswith("R_") else \
                      (abs(px - x) < w / 2 + 2 and abs(py - y) < h / 2 + 2)
                if hit:
                    out.append((a[2:], b[2:], n[2:]))
                    break
    return out


# ---------------------------------------------------------------- Schema 總覽
def make_schema():
    import gen_schema_overview as so     # 需要 numpy 與 tectonic，只在產生 Schema 總覽時才載入
    pdf = OUT / "schema_overview.pdf"
    n, cross, w, h = so.make(pdf, BUILD)
    print("wrote", pdf.relative_to(ROOT), f"({n} 條箭頭、交叉 {cross} 處、寬高比 {w / h:.2f})")


if __name__ == "__main__":
    which = sys.argv[1:] or ["er", "schema"]
    if "er" in which:
        make_er()
    if "schema" in which:
        make_schema()
