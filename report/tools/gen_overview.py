"""產生報告用的兩張總覽圖：精簡版 ER Diagram（er_overview.pdf）與 Relational Schema 總覽（schema_overview.pdf）。

ER 總覽：20 個實體與 39 個關係（沿用 gen_er.FIGURES 的定義），只畫實體、關係與基數，不畫屬性（屬性見 Data Dictionary）。
Schema 總覽：30 個關聯，每個框是「表名＋主鍵」，箭頭由外部鍵指向被參考的表；實線＝ON DELETE RESTRICT、虛線＝CASCADE。
兩張圖都只需要 Graphviz（不需要 tectonic）。
用法：python report/tools/gen_overview.py → report/report_LaTex/figures/er_overview.pdf、schema_overview.pdf
"""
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


def er_overview_dot(rankdir="LR"):
    """二元關係畫成「帶名稱的連線」（兩端標基數、雙線＝全部參與）；三元關係 COVERS 保留菱形。"""
    ents, rels = collect()
    L = ['digraph G {',
         '  graph [layout=neato, overlap=false, sep="+8", esep="+4", splines=true, mode=KK, pad=0.1, fontname="Helvetica"];',
         '  node [fontname="Helvetica", fontsize=34, color=black, penwidth=1.4];',
         '  edge [dir=none, color=black, penwidth=0.9, fontname="Helvetica", fontsize=24, labelfontsize=26, labeldistance=0.9, len=2.0];']
    for t in ents:
        extra = ", peripheries=2" if t in er.WEAK else ""
        L.append(f'  E_{t} [shape=box, label="{t.upper()}", fontname="Helvetica-Bold", margin="0.14,0.08"{extra}];')
    pairs = {}   # 同一對實體之間的多個關係（例如 INITIATES／ADOPTS）合併成一條線，名稱以「／」並列
    for name, ends, _attr, identifying in rels:
        if name in OMIT:
            continue
        if len(ends) == 3:   # 三元關係
            L.append(f'  R_{name} [shape=diamond, label="{name}", fontsize=22, fontname="Helvetica-Bold", margin="0.02,0.02"];')
            for i, (t, card, _total) in enumerate(ends):
                L.append(f'  T_{name}{i} [shape=box, style=filled, fillcolor=white, color=white, fontsize=28, '
                         f'margin="0.03,0.01", height=0.2, label="{card}"];')
                L.append(f'  E_{t} -> T_{name}{i} [len=1.0];')
                L.append(f'  T_{name}{i} -> R_{name} [len=0.9];')
            continue
        (a, ca, _), (b, cb, _) = ends
        # 箭頭方向：由 N（或 M）端指向 1 端，使分層由「明細」到「主檔」
        if ca == "1" and cb != "1":
            a, ca, b, cb = b, cb, a, ca
        pairs.setdefault((a, b, ca, cb), []).append((name, identifying))
    for k, ((a, b, ca, cb), names) in enumerate(pairs.items()):
        label = "／".join(n for n, _ in names)
        thick = ", penwidth=2.6" if any(i for _, i in names) else ""   # 識別關係（弱實體）以粗線表示
        # 關係名稱與兩端的基數都做成壓在線上的白底小節點：基數離開實體框，擠在同一個實體旁邊的線也不會互相重疊
        small = 'shape=box, style=filled, fillcolor=white, color=white, fontsize=28, margin="0.03,0.01", height=0.2'
        L.append(f'  L_{k} [shape=box, style=filled, fillcolor=white, color=white, label="{label}", '
                 f'fontsize=24, margin="0.03,0.01", height=0.2];')
        L.append(f'  CA_{k} [{small}, label="{ca}"];')
        L.append(f'  CB_{k} [{small}, label="{cb}"];')
        L.append(f'  E_{a} -> CA_{k} [len=1.0{thick}];')
        L.append(f'  CA_{k} -> L_{k} [len=0.6{thick}];')
        L.append(f'  L_{k} -> CB_{k} [len=0.6{thick}];')
        L.append(f'  CB_{k} -> E_{b} [len=1.0{thick}];')
    L.append("}")
    return "\n".join(L)


def best_seed(dot_path, tries, max_ratio=1.1):
    """交叉／穿越分數最低的 seed；寬高比高於 max_ratio（放進直式頁面會縮得太小）的版面加罰分。"""
    best = None
    for seed in range(1, tries + 1):
        plain = subprocess.run(["neato", f"-Gstart={seed}", "-Tplain", str(dot_path)],
                               capture_output=True, text=True, check=True).stdout
        w, h = map(float, plain.splitlines()[0].split()[2:4])
        score = er.badness(plain) + round(150 * max(0.0, w / h - max_ratio))
        if best is None or score < best[0]:
            best = (score, seed)
    return best


def make_er(tries=80):
    dot = BUILD / "er_overview.dot"
    dot.write_text(er_overview_dot(), encoding="utf-8")
    score, seed = best_seed(dot, tries)
    pdf = OUT / "er_overview.pdf"
    subprocess.run(["neato", f"-Gstart={seed}", "-Tpdf", str(dot), "-o", str(pdf)], check=True)
    print("wrote", pdf.relative_to(ROOT), f"(seed {seed}, 交叉／穿越分數 {score})")


# ---------------------------------------------------------------- Schema 總覽
def schema_overview_dot(tables):
    """30 個關聯各一個框（表名＋主鍵），外部鍵由子表指向被參考的表；實線 RESTRICT、虛線 CASCADE。"""
    L = ['digraph G {',
         '  graph [rankdir=LR, nodesep=0.12, ranksep=0.4, pad=0.1, splines=true, fontname="Helvetica"];',
         '  node [shape=plain, fontname="Helvetica"];',
         '  edge [arrowsize=0.7, penwidth=1.0, color="#222222"];']
    for name, t in tables.items():
        pk = ", ".join(t["pk"])
        title = name.upper()
        if len(title) > 13 and "_" in title:   # 長名稱在最後一個底線後換行，縮小整張圖的寬度
            i = title.rindex("_") + 1
            title = title[:i] + "<BR/>" + title[i:]
        L.append(f'  {name} [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3">'
                 f'<TR><TD><B><FONT POINT-SIZE="26">{title}</FONT></B></TD></TR>'
                 f'<TR><TD><FONT POINT-SIZE="20"><U>{pk}</U></FONT></TD></TR></TABLE>>];')
    n = 0
    for name, t in tables.items():
        for _cols, ref, _refcols, on_delete in t["fks"]:
            style = "dashed" if on_delete == "CASCADE" else "solid"
            L.append(f'  {name} -> {ref} [style={style}];')
            n += 1
    assert n == 51, n
    L.append("}")
    return "\n".join(L)


def make_schema():
    dot = BUILD / "schema_overview.dot"
    dot.write_text(schema_overview_dot(parse()), encoding="utf-8")
    pdf = OUT / "schema_overview.pdf"
    subprocess.run(["dot", "-Tpdf", str(dot), "-o", str(pdf)], check=True)
    print("wrote", pdf.relative_to(ROOT))


if __name__ == "__main__":
    which = sys.argv[1:] or ["er", "schema"]
    if "er" in which:
        make_er()
    if "schema" in which:
        make_schema()
