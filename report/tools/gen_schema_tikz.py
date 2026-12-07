"""從 DDL 產生計畫書樣式的 Relational Database Schema Diagram（每個模組一張 PDF）。

樣式與計畫書相同：表名在上、每個欄位一格、主鍵加底線；外部鍵從欄位下方拉出，
經左側的直角通道，從下方以箭頭指進被參考的主鍵欄位。屬於其他子圖的表以灰色虛線框、
只列主鍵與「…」表示。欄位太多時換到下一行（縮排到最後一個鍵欄位之後）。
用法：python report/tools/gen_schema_tikz.py → report/report_LaTex/figures/schema_<n>.pdf
"""
import pathlib
import shutil
import subprocess
import tempfile

from ddl import ROOT, parse

OUT = ROOT / "report/report_LaTex/figures"

FIGURES = [  # (檔名, 其他子圖的表, 本圖的表)
    ("schema_1", [], ["area", "shelter", "account", "shelter_application", "sync_log", "shelter_animal"]),
    ("schema_2", ["account", "shelter", "shelter_animal"],
     ["breed", "pet", "adoption_transfer", "pet_record", "condition", "pet_condition", "diet_record", "@product"]),
    ("schema_3", ["breed", "condition"],
     ["ingredient", "ingredient_allergen", "product", "product_size", "product_benefit", "product_pair",
      "product_breed", "product_condition", "product_ingredient", "product_package", "feeding_guide"]),
    ("schema_4", ["account", "shelter", "product", "pet", "condition"],
     ["recommendation", "recommendation_item", "recommendation_condition", "feedback",
      "group_summary", "group_summary_pet"]),
]

CW = 0.525 * 9 / 72 * 2.54   # Latin Modern Mono 9pt 的字寬（cm）
PAD = 0.12                   # 格內左右留白
H = 0.46                     # 格高
ROW_GAP = 0.14               # 換行時兩行之間
LANE = 0.13                  # 箭頭水平線之間的距離
MAX_W = 13.0                 # 一行的最大寬度（輸出後縮放到版面寬）
MIN_CONT = 4.5               # 續行的最小寬度（避免一格一行）
TITLE = 0.42                 # 表名高度
TABLE_GAP = 0.35


def tex(s):
    return s.replace("_", r"\_")


def layout(tables, names, externals):
    """回傳每張表的格子位置與每個欄位格的座標。y 往下為負。"""
    order = [(n, True) for n in externals] + [
        (n.lstrip("@"), n.startswith("@")) for n in names]
    boxes, y = {}, 0.0
    arrows = []
    for name, ext in order:
        t = tables[name]
        cols = [c["name"] for c in t["cols"] if c["pk"]] + ["…"] if ext else [c["name"] for c in t["cols"]]
        fkcols = set() if ext else {c for cols_, *_ in t["fks"] for c in cols_}
        keycols = set(t["pk"]) | fkcols
        rows, x, row = [[]], 0.0, 0
        indent = None
        # 續行從最後一個鍵欄位之後開始（避免蓋住外部鍵箭頭）；續行至少留 MIN_CONT 寬，避免一格一行
        widths = [len(c) * CW + 2 * PAD for c in cols]
        key_end = max((sum(widths[:i + 1]) for i, c in enumerate(cols) if c in keycols), default=0)
        limit = max(MAX_W, key_end + MIN_CONT) if key_end < MAX_W else MAX_W
        for c in cols:
            w = len(c) * CW + 2 * PAD
            if x + w > limit and rows[row]:
                if indent is None:
                    indent = max((cx + cw for cn, cx, cw in rows[0] if cn in keycols), default=0)
                rows.append([])
                row += 1
                x = indent
            rows[row].append((c, x, w))
            x += w
        boxes[name] = dict(ext=ext, rows=rows, top=y - TITLE, pk=t["pk"])
        y = y - TITLE - len(rows) * H - (len(rows) - 1) * ROW_GAP
        boxes[name]["bottom"] = y
        boxes[name]["cells"] = {c: (cx, boxes[name]["top"] - i * (H + ROW_GAP), w)
                                for i, r in enumerate(rows) for c, cx, w in r}
        if not ext:
            for cols_, ref, refcols, _ in t["fks"]:
                for c, rc in zip(cols_, refcols):
                    arrows.append(dict(src=name, col=c, dst=ref, dcol=rc))
        boxes[name]["y_next"] = y  # 稍後加上箭頭水平線所需的空間
        boxes[name]["order"] = len(boxes)
    # 每張表下方：先是射入的箭頭（離表近），再是射出的箭頭
    shown = set(boxes)
    arrows = [a for a in arrows if a["dst"] in shown]
    incoming = {n: [a for a in arrows if a["dst"] == n] for n in boxes}
    outgoing = {n: [a for a in arrows if a["src"] == n] for n in boxes}
    # 依順序重新排 y（每張表下方預留 lanes）
    shift = 0.0
    for name, _ in order:
        b = boxes[name]
        for k in ("top", "bottom"):
            b[k] -= shift
        b["cells"] = {c: (cx, cy - shift, w) for c, (cx, cy, w) in b["cells"].items()}
        # 射入：依來源的距離由近到遠，離表越近
        inc = sorted(incoming[name], key=lambda a: abs(boxes[a["src"]]["order"] - b["order"]))
        for i, a in enumerate(inc):
            a["y_in"] = b["bottom"] - LANE * (i + 1)
        out = sorted(outgoing[name], key=lambda a: -boxes[a["dst"]]["order"])
        for j, a in enumerate(out):
            a["y_out"] = b["bottom"] - LANE * (len(inc) + j + 1)
        lanes = len(inc) + len(out)
        shift += LANE * lanes + (0.12 if lanes else 0) + TABLE_GAP
    # 射入箭頭在目標格中分散排列；同一格射出多條時也錯開
    for name in boxes:
        by_cell = {}
        for a in incoming[name]:
            by_cell.setdefault(a["dcol"], []).append(a)
        for c, lst in by_cell.items():
            cx, _, w = boxes[name]["cells"][c]
            lst.sort(key=lambda a: a["y_in"])   # 最下面的線指到最左邊，避免交叉
            for i, a in enumerate(lst):
                a["x_in"] = cx + w * (i + 1) / (len(lst) + 1)
        by_src = {}
        for a in outgoing[name]:
            by_src.setdefault(a["col"], []).append(a)
        for c, lst in by_src.items():
            cx, _, w = boxes[name]["cells"][c]
            for i, a in enumerate(lst):
                a["x_out"] = cx + w * (i + 1) / (len(lst) + 1)
    # 左側通道：長的箭頭放外側
    placed = []
    for a in sorted(arrows, key=lambda a: abs(a["y_out"] - a["y_in"])):
        lo, hi = sorted((a["y_out"], a["y_in"]))
        a["ch"] = 1 + max((p["ch"] for p in placed if not (p["hi"] < lo or p["lo"] > hi)), default=0)
        a["lo"], a["hi"] = lo, hi
        placed.append(a)
    return boxes, arrows


def render(boxes, arrows):
    out = [r"\documentclass[tikz,border=3pt]{standalone}",
           r"\usetikzlibrary{arrows.meta}",
           r"\begin{document}\fontsize{9}{11}\selectfont\ttfamily",
           r"\begin{tikzpicture}[line width=0.4pt, cell/.style={draw, minimum height=%.2fcm, inner sep=0pt, anchor=north west}]" % H]
    for name, b in boxes.items():
        style = ", draw=black!40, dashed, text=black!50" if b["ext"] else ""
        out.append(r"\node[anchor=south west, inner sep=0pt%s] at (0,%.3f) {\textbf{%s}};"
                   % (", text=black!50" if b["ext"] else "", b["top"] + 0.08, tex(name.upper())))
        for c, (cx, cy, w) in b["cells"].items():
            label = tex(c) if c != "…" else r"\ldots"
            if c in b["pk"]:
                label = r"\underline{%s}" % label
            out.append(r"\node[cell, minimum width=%.3fcm%s] at (%.3f,%.3f) {%s};" % (w, style, cx, cy, label))
    for a in arrows:
        sx, sy, sw = boxes[a["src"]]["cells"][a["col"]]
        tx, ty, tw = boxes[a["dst"]]["cells"][a["dcol"]]
        ch = -0.25 - 0.16 * a["ch"]
        out.append(r"\draw[-{Latex[length=1.6mm,width=1.2mm]}] (%.3f,%.3f) -- (%.3f,%.3f) -- (%.3f,%.3f) -- (%.3f,%.3f)"
                   r" -- (%.3f,%.3f) -- (%.3f,%.3f);"
                   % (a["x_out"], sy - H, a["x_out"], a["y_out"], ch, a["y_out"], ch, a["y_in"],
                      a["x_in"], a["y_in"], a["x_in"], ty - H))
    out += [r"\end{tikzpicture}", r"\end{document}"]
    return "\n".join(out)


def main():
    tables = parse()
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for fname, externals, names in FIGURES:
            boxes, arrows = layout(tables, names, externals)
            src = pathlib.Path(tmp) / f"{fname}.tex"
            src.write_text(render(boxes, arrows), encoding="utf-8")
            (ROOT / "report/tools/build").mkdir(exist_ok=True)
            shutil.copy(src, ROOT / "report/tools/build" / src.name)   # 方便檢查 TikZ 原始碼
            subprocess.run(["tectonic", "--chatter", "minimal", src.name], cwd=tmp, check=True)
            shutil.copy(pathlib.Path(tmp) / f"{fname}.pdf", OUT / f"{fname}.pdf")
            print("wrote", (OUT / f"{fname}.pdf").relative_to(ROOT), f"({len(arrows)} 個外部鍵箭頭)")


if __name__ == "__main__":
    main()
