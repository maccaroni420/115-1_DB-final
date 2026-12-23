"""交付前檢查簡報（SPEC_PITCH §8）。

用法（在 repo 根目錄）：
    python3 docs/pitch/check_deck.py                  # 檢查 docs/pitch/糧伴_初賽提案.pptx
    python3 docs/pitch/check_deck.py --final          # 定稿模式：不允許任何【待補】
    python3 docs/pitch/check_deck.py --pdf 檔案.pdf    # 另外檢查 PDF 的頁數、比例與連結（需要 pypdf）

硬性錯誤（結束碼 1）：不是 16:9、正文超過 15 頁、殘留模板提示文字、
含產品資訊的頁面缺少逐字出處聲明、（定稿模式）還有【待補】。
需要人工判斷的項目（只列出）：禁用詞、連結清單。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[2]
DECK = ROOT / "docs" / "pitch" / "糧伴_初賽提案.pptx"

ATTRIBUTION = ("本簡報/影片所使用之產品名稱與圖片，均引用自 Royal Canin 官方網站及電商平台公開資訊，"
               "僅作為學術/競賽開發與成果展示之用途。")
DISCLAIMER = ("本作品提供之資訊僅供輔助參考，不能取代獸醫師之診斷、治療或專業建議。貓犬之健康與營養需求可能因個體狀況而異，"
              "如有健康疑慮或需要調整飲食與照護方式，請諮詢合格獸醫師。")
# 官方模板的提示文字（「完成內容後請刪除」）
TEMPLATE_HINTS = ["模板提示文字僅供引導", "請描述目前限制", "建議包含：", "展示形式不限", "依提案需求增刪",
                  "初賽提案模板", "以簡短內容協助評審", "創新特色與核心優勢", "效益與應用價值"]
FORBIDDEN = re.compile(r"診斷|治療|治癒|預防|療效|保證|取代獸醫")
# 會出現 Royal Canin 產品名稱或圖片的頁面：文字提到 Royal Canin，或放了推薦畫面截圖
PRODUCT_PICTURES = {"推薦畫面截圖"}
EXPECTED_LINKS = {
    "https://github.com/maccaroni420/115-1_DB-final",
    "https://maccaroni420.github.io/115-1_DB-final/db-viewer/",
    "https://maccaroni420.github.io/115-1_DB-final/site-map/",
    "https://github.com/maccaroni420/115-1_DB-final/blob/main/docs/DISCLOSURE.md",
}


def slide_text(slide) -> str:
    out = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            out.append(sh.text_frame.text)
        if sh.has_table:
            for row in sh.table.rows:
                out.extend(c.text for c in row.cells)
    return "\n".join(out)


def links(slide) -> list[str]:
    found = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    if r.hyperlink.address:
                        found.append(r.hyperlink.address)
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("deck", nargs="?", default=str(DECK))
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--pdf")
    a = ap.parse_args()
    prs = Presentation(a.deck)
    errors, notes = [], []

    ratio = prs.slide_width / prs.slide_height
    if abs(ratio - 16 / 9) > 0.01:
        errors.append(f"頁面比例不是 16:9（{ratio:.3f}）")

    body, appendix, todo, all_links = [], [], [], []
    for i, s in enumerate(prs.slides, 1):
        t = slide_text(s)
        num = next((sh.text_frame.text for sh in s.shapes if sh.name == "章節編號"), None)
        title = next((sh.text_frame.text for sh in s.shapes if sh.name == "標題"), t.split("\n")[0])
        if num and num != "08":
            body.append(i)
        elif num == "08":
            appendix.append(i)
        for hint in TEMPLATE_HINTS:
            if hint in t:
                errors.append(f"第 {i} 頁殘留模板提示文字：{hint}")
        n = t.count("【待補")
        if n:
            todo.append(f"第 {i} 頁（{title[:16]}）：{n} 處")
        has_product = "Royal Canin" in t or any(sh.name in PRODUCT_PICTURES for sh in s.shapes)
        if has_product and ATTRIBUTION not in t:
            errors.append(f"第 {i} 頁有 Royal Canin 產品資訊，但缺少逐字出處聲明")
        scan = t.replace(DISCLAIMER, "")
        for m in sorted(set(FORBIDDEN.findall(scan))):
            ctx = scan[max(0, scan.find(m) - 12): scan.find(m) + 12].replace("\n", " ")
            notes.append(f"第 {i} 頁出現「{m}」，請人工確認語意：…{ctx}…")
        all_links += links(s)

    if len(body) > 15:
        errors.append(f"正文 {len(body)} 頁，超過 15 頁")
    if a.final and todo:
        errors.append("定稿模式不允許【待補】")
    missing = EXPECTED_LINKS - set(all_links)
    if missing:
        errors.append(f"附錄連結缺少：{sorted(missing)}")

    if a.pdf:
        from pypdf import PdfReader
        r = PdfReader(a.pdf)
        if len(r.pages) != len(prs.slides):
            errors.append(f"PDF 有 {len(r.pages)} 頁，簡報有 {len(prs.slides)} 頁")
        for k, pg in enumerate(r.pages, 1):
            w, h = float(pg.mediabox.width), float(pg.mediabox.height)
            if abs(w / h - 16 / 9) > 0.01:
                errors.append(f"PDF 第 {k} 頁不是 16:9")
        uris = {an.get_object()["/A"].get("/URI") for pg in r.pages for an in (pg.get("/Annots") or [])
                if an.get_object().get("/A")}
        if EXPECTED_LINKS - uris:
            errors.append(f"PDF 缺少可點的連結：{sorted(EXPECTED_LINKS - uris)}")

    print(f"簡報共 {len(prs.slides)} 頁：正文 {len(body)} 頁（上限 15），附錄 {len(appendix)} 頁，另有封面與封底。")
    print(f"連結 {len(set(all_links))} 個：" + "、".join(sorted(set(all_links))))
    print(f"【待補】共 {sum(int(x.split('：')[-1].split()[0]) for x in todo)} 處：")
    for x in todo:
        print("  -", x)
    for x in notes:
        print("人工確認：", x)
    for x in errors:
        print("錯誤：", x)
    print("結果：", "不通過" if errors else "通過")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
