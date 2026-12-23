"""檢查競賽版報告（main.tex 與 sections/*.tex）的殘留內容與合規項目（WP-RPT §5）。

用法：
  python report/tools/check_report.py            # 列出檢查結果；只有硬性錯誤才以非零結束
  python report/tools/check_report.py --final    # 交付前：還有 \\TODO 也以非零結束

硬性錯誤（一定失敗）：英文專案名、專案心得章節、引入 datadict、課程殘留字串、雲端資料夾連結、
缺少逐字出處聲明。其餘（禁用詞、含產品畫面的圖、外部網址）只列出，由人工判斷。
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
REPORT = ROOT / "report/report_LaTex"
CATALOG = ROOT / "backend/app/services/catalog.py"

FORBIDDEN_WORDS = re.compile(r"診斷|治療|治癒|預防|療效|保證|根治|取代獸醫|處方")
COURSE_LEFTOVERS = ["期末專案報告", "第 11 組", "資料庫管理（115-1）", "20 頁"]
# 含 Royal Canin 產品名稱或畫面的圖：檔名含這些字的圖，旁邊（圖說）要有出處聲明
PRODUCT_FIGURES = re.compile(r"screenshot|shot|assistant-|rec_", re.I)


def attribution() -> str:
    """從 catalog.py 讀取 ATTRIBUTION 常數（不 import 後端，避免需要資料庫設定）。"""
    tree = ast.parse(CATALOG.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "ATTRIBUTION" for t in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("catalog.py 找不到 ATTRIBUTION")


def report_files(report: pathlib.Path) -> list[pathlib.Path]:
    return [report / "main.tex", *sorted((report / "sections").glob("*.tex"))]


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def todos(text: str) -> list[str]:
    """取出 \\TODO{...} 的內容（處理巢狀大括號）。"""
    out, i = [], 0
    while (i := text.find("\\TODO{", i)) != -1:
        j, depth = i + len("\\TODO{"), 1
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        out.append(text[i + 6:j - 1].strip())
        i = j
    return out


def check(files: list[pathlib.Path], attribution_text: str) -> dict:
    errors, todo_items, words, figures, urls = [], [], [], [], []
    found_attribution = False
    for f in files:
        name = f.relative_to(f.parents[1]) if f.parent.name == "sections" else f.name
        raw = f.read_text(encoding="utf-8")
        text = strip_comments(raw)
        if re.search("gongban", text, re.I):
            errors.append(f"{name}：出現英文專案名 Gongban")
        if re.search(r"\\(sub)*section\*?\{[^}]*心得", text):
            errors.append(f"{name}：仍有專案心得章節")
        if re.search(r"\\input\{[^}]*datadict", text):
            errors.append(f"{name}：仍引入 Data Dictionary")
        for s in COURSE_LEFTOVERS:
            if s in text:
                errors.append(f"{name}：課程殘留字串「{s}」")
        if "drive.google.com" in text:
            errors.append(f"{name}：出現雲端資料夾連結 drive.google.com")
        if attribution_text in text:
            found_attribution = True
        todo_items += [f"{name}：{t}" for t in todos(text)]
        for n, line in enumerate(text.splitlines(), 1):
            for m in FORBIDDEN_WORDS.finditer(line):
                words.append(f"{name}:{n}「{m.group()}」 {line.strip()[:80]}")
        for m in re.finditer(r"\\includegraphics(?:\[[^]]*\])?\{([^}]+)\}", text):
            if PRODUCT_FIGURES.search(m.group(1)):
                figures.append(f"{name}：{m.group(1)}")
        urls += [u for u in re.findall(r"https?://[^\s}{\\]+", text) if u not in urls]
    if not found_attribution:
        errors.append("報告中沒有出現逐字的出處聲明（catalog.py 的 ATTRIBUTION）")
    return {"errors": errors, "todos": todo_items, "words": words, "figures": figures, "urls": urls}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--final", action="store_true", help="還有 \\TODO 也視為失敗")
    args = ap.parse_args(argv)
    r = check(report_files(REPORT), attribution())
    sections = [("錯誤", r["errors"]), (f"\\TODO（{len(r['todos'])} 個）", r["todos"]),
                ("禁用詞（人工判斷是否為否定句或引用）", r["words"]),
                ("含產品畫面的圖（確認圖旁有出處聲明）", r["figures"]), ("外部網址（請實測）", r["urls"])]
    for title, items in sections:
        print(f"== {title}")
        for it in items:
            print(f"  {it}")
    failed = bool(r["errors"]) or (args.final and bool(r["todos"]))
    print("結果：", "失敗" if failed else "通過")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
