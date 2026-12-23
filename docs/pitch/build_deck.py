"""產生初賽提案簡報的第一版：docs/pitch/糧伴_初賽提案.pptx。

以官方模板為底（模板只放本機 docs/pitch/_private/，不進 git，見 WP-CHECK C14）。
保留模板的封面，並沿用它的版型元素：章節編號、紅色標題、標題底線、左下角的標誌、配色與字型。
其餘頁面都用 PowerPoint 原生圖形畫，方便後續直接在 PowerPoint 修改。

設計想法、每頁的用意、資料來源與待補清單見 DECK_NOTES.md。
注意：第一版之後，若已經直接在 PowerPoint 裡改過 .pptx，就不要再執行本程式，否則會覆蓋手動修改。

用法（在 repo 根目錄）：
    python3 docs/pitch/build_deck.py      # 產生 .pptx，並印出文字溢出的估計警告（需要 pip install python-pptx）
需要：python-pptx、Pillow、pdftoppm（把報告的架構圖 PDF 轉成 PNG）。
"""
from __future__ import annotations

import copy
import os
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
PITCH = ROOT / "docs" / "pitch"
TEMPLATE = PITCH / "_private" / "2026法國皇家 AI for Pets 創新徵件計畫＿初賽提案模板.pptx"
OUT = PITCH / "糧伴_初賽提案.pptx"

# ── 模板的配色與字型（從模板 XML 讀出來的值） ─────────────────────────
RED = RGBColor(0xE2, 0x00, 0x1A)      # 標題、重點
INK = RGBColor(0x2D, 0x2D, 0x2D)      # 內文
GRAY = RGBColor(0x66, 0x66, 0x66)     # 註解、出處
LIGHT = RGBColor(0xF7, 0xF7, 0xF7)    # 灰底卡片
PINK = RGBColor(0xFF, 0xF1, 0xF3)     # 粉底卡片（重點、AI）
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LINE = RGBColor(0xE0, 0xE0, 0xE0)
FONT = "Noto Sans TC"

# 逐字文字：不可改寫（與 frontend/src/lib/labels.ts、docs/DISCLOSURE.md 相同）
ATTRIBUTION = ("本簡報/影片所使用之產品名稱與圖片，均引用自 Royal Canin 官方網站及電商平台公開資訊，"
               "僅作為學術/競賽開發與成果展示之用途。")
DISCLAIMER = ("本作品提供之資訊僅供輔助參考，不能取代獸醫師之診斷、治療或專業建議。貓犬之健康與營養需求可能因個體狀況而異，"
              "如有健康疑慮或需要調整飲食與照護方式，請諮詢合格獸醫師。")

WARNINGS: list[str] = []
CUR = {"page": ""}


# ── 文字工具 ────────────────────────────────────────────────────────
def _em(ch: str) -> float:
    """估計一個字的寬度（以字級為單位）：全形 1、半形約 0.55。"""
    return 1.0 if unicodedata.east_asian_width(ch) in "WF" else 0.55


def _check_fit(text_runs: list[tuple[str, float]], w: float, h: float, spacing: float, inset: float) -> None:
    """粗估段落行數，超過文字框高度就記一筆警告（每段是 (文字, 字級)）。"""
    usable_w = (w - 2 * inset) * 72
    total = 0.0
    for text, size in text_runs:
        for line in text.split("\n"):
            width = sum(_em(c) for c in line) * size
            n = max(1, -(-int(width) // int(usable_w))) if usable_w > 0 else 99
            total += n * size * 1.2 * spacing
    if total > (h - 2 * inset) * 72 + 1:
        WARNINGS.append(f"{CUR['page']}: 文字可能溢出（約需 {total / 72:.2f} 吋，框高 {h - 2 * inset:.2f} 吋）："
                        f"{text_runs[0][0][:18]}…")


def _font(run, size: float, color: RGBColor, bold: bool = False) -> None:
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.color.rgb = color
    f.name = FONT
    rpr = run._r.get_or_add_rPr()
    latin = rpr.find(qn("a:latin"))
    for tag in ("a:ea", "a:cs"):
        el = rpr.makeelement(qn(tag), {"typeface": FONT})
        latin.addnext(el)
        latin = el


def text(slide, x, y, w, h, paras, size=12, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=1.1, inset=0.06, name=None, check=True):
    """加一個文字框。paras 是字串或清單；清單的每一項是一段，可以是字串或 (字串, {size,color,bold,link}) 的片段清單。"""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        box.name = name
    fill_text(box.text_frame, paras, size, color, bold, align, anchor, spacing, inset,
              w if check else None, h if check else None)
    return box


def fill_text(tf, paras, size=12, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
              spacing=1.1, inset=0.06, w=None, h=None):
    tf.word_wrap = True
    tf.auto_size = None
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(inset))
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    fit = []
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        pieces = para if isinstance(para, list) else [(para, {})]
        line = ""
        psize = size
        for piece in pieces:
            s, opt = (piece, {}) if isinstance(piece, str) else piece
            r = p.add_run()
            r.text = s
            psize = opt.get("size", size)
            _font(r, psize, opt.get("color", color), opt.get("bold", bold))
            if opt.get("link"):
                r.hyperlink.address = opt["link"]
            line += s
        if para_space := (pieces[0][1].get("space") if isinstance(pieces[0], tuple) else None):
            p.space_before = Pt(para_space)
        fit.append((line, psize))
    if w is not None and h is not None:
        _check_fit(fit, w, h, spacing, inset)


def rect(slide, x, y, w, h, fill=LIGHT, line=None, shape=MSO_SHAPE.RECTANGLE, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    if name:
        s.name = name
    return s


def shape_text(s, paras, size=12, color=INK, bold=False, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
               spacing=1.0, inset=0.04, w=None, h=None):
    fill_text(s.text_frame, paras, size, color, bold, align, anchor, spacing, inset, w, h)


def badge(slide, x, y, d, label, fill=RED, color=WHITE, size=12):
    """紅色圓形編號：整份簡報共用的視覺元素（沿用模板目錄頁的紅點）。"""
    c = rect(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    shape_text(c, label, size=size, color=color, bold=True, inset=0)
    return c


def chip(slide, x, y, w, label, fill=RED, color=WHITE, size=9, h=0.24):
    c = rect(slide, x, y, w, h, fill=fill)
    shape_text(c, label, size=size, color=color, bold=True, inset=0.02, w=w, h=h)
    return c


def arrow(slide, x, y, w, h, fill=RED):
    return rect(slide, x, y, w, h, fill=fill, shape=MSO_SHAPE.RIGHT_ARROW)


def notes(slide, body: str) -> None:
    slide.notes_slide.notes_text_frame.text = body.strip()


# ── 版型 ────────────────────────────────────────────────────────────
class Deck:
    def __init__(self, template: Path):
        self.prs = Presentation(str(template))
        # 從模板第 3 頁取得角落標誌（模板要求保留）
        pic = next(s for s in self.prs.slides[2].shapes if s.shape_type == 13)
        self.logo_blob = pic.image.blob
        self.logo_box = (pic.left, pic.top, pic.width, pic.height)
        self.blank = next(l for l in self.prs.slide_layouts if l.name == "BLANK")
        self.tmp = Path(tempfile.mkdtemp())
        self.count = 0

    def drop_template_pages(self):
        """只留模板封面；模板說明頁與 8 個章節示意頁都刪掉（提示文字完成後必須刪除）。"""
        lst = self.prs.slides._sldIdLst
        for sld in list(lst)[1:]:
            self.prs.part.drop_rel(sld.rId)
            lst.remove(sld)

    def logo(self, slide):
        path = self.tmp / "logo.png"
        if not path.exists():
            path.write_bytes(self.logo_blob)
        x, y, w, h = self.logo_box
        pic = slide.shapes.add_picture(str(path), x, y, w, h)
        pic.name = "模板標誌"

    def page(self, num: str, title: str, tag: str | None = None):
        """內容頁：章節編號、紅色標題、標題底線、左下角標誌，位置與字級和模板相同。"""
        s = self.prs.slides.add_slide(self.blank)
        for ph in list(s.placeholders):
            ph._element.getparent().remove(ph._element)
        self.count += 1
        CUR["page"] = f"第 {self.count + 1} 頁（{title[:10]}）"
        if sum(_em(c) for c in title) * 24 > (8.33 - 0.2) * 72 * (0.78 if tag else 1):
            WARNINGS.append(f"{CUR['page']}: 標題超過一行，請縮短：{title}")
        text(s, 0.50, 0.347, 0.42, 0.25, num, size=11, color=RED, bold=True, inset=0.1, name="章節編號", check=False)
        text(s, 1.00, 0.25, 8.33, 0.47, title, size=24, color=RED, bold=True, inset=0.1, spacing=1.0,
             name="標題", check=False)
        rect(s, 0.50, 0.889, 9.00, 0.028, fill=RED, name="標題底線")
        if tag:
            text(s, 7.3, 0.55, 2.2, 0.3, tag, size=9, color=GRAY, align=PP_ALIGN.RIGHT, inset=0.02)
        self.logo(s)
        return s

    def foot(self, slide, lines: list[str], size=8):
        """頁底小字（標誌右側）：出處、免責聲明、資料來源。"""
        text(slide, 1.62, 4.93, 7.9, 0.6, lines, size=size, color=GRAY, anchor=MSO_ANCHOR.BOTTOM,
             spacing=1.0, inset=0.02, name="頁底註記")

    def image(self, slide, src: Path, x, y, w=None, h=None, crop=None, name=None):
        im = Image.open(src)
        if crop:
            im = im.crop(crop)
        out = self.tmp / f"img{len(os.listdir(self.tmp))}.png"
        im.save(out)
        iw, ih = im.size
        if w and not h:
            h = w * ih / iw
        elif h and not w:
            w = h * iw / ih
        pic = slide.shapes.add_picture(str(out), Inches(x), Inches(y), Inches(w), Inches(h))
        pic.line.color.rgb = LINE
        pic.line.width = Pt(0.75)
        if name:
            pic.name = name
        return pic, w, h

    def placeholder_shot(self, slide, x, y, w, h, label):
        r = rect(slide, x, y, w, h, fill=WHITE, line=RED)
        r.line.dash_style = 4  # 虛線：表示待補的畫面
        shape_text(r, label.split("\n"), size=10, color=RED, bold=True, w=w, h=h)
        return r


def card(slide, x, y, w, h, heading, body, fill=LIGHT, hsize=14, bsize=11, hcolor=INK, tag=None):
    rect(slide, x, y, w, h, fill=fill)
    text(slide, x + 0.12, y + 0.1, w - 0.24, 0.4, heading, size=hsize, color=hcolor, bold=True, spacing=1.0)
    text(slide, x + 0.12, y + 0.52, w - 0.24, h - 0.6, body, size=bsize, spacing=1.15)
    if tag:
        chip(slide, x + w - 0.62, y + 0.12, 0.5, tag, fill=WHITE, color=RED, size=8, h=0.22)


def table(slide, x, y, widths, rows, size=10, head_size=10, row_h=0.3, highlight_col=None, name=None):
    nrows, ncols = len(rows), len(widths)
    gf = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y), Inches(sum(widths)), Inches(row_h * nrows))
    if name:
        gf.name = name
    tbl = gf.table
    tblpr = tbl._tbl.tblPr
    tblpr.set("firstRow", "1")
    tblpr.set("bandRow", "0")
    for j, wd in enumerate(widths):
        tbl.columns[j].width = Inches(wd)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.fill.solid()
            if i == 0:
                c.fill.fore_color.rgb = RED
            elif highlight_col is not None and j == highlight_col:
                c.fill.fore_color.rgb = PINK
            else:
                c.fill.fore_color.rgb = LIGHT if i % 2 == 0 else WHITE
            c.margin_left = c.margin_right = Inches(0.06)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            bold = i == 0 or j == 0
            fill_text(c.text_frame, val, size=head_size if i == 0 else size, color=WHITE if i == 0 else INK,
                      bold=bold, spacing=1.0, inset=0.04)
    # 估計表格總高度：每列取最多行的那一格
    total = 0.0
    for i, row in enumerate(rows):
        lines = 1
        for j, val in enumerate(row):
            s = head_size if i == 0 else size
            width = sum(_em(ch) for ch in (val if isinstance(val, str) else "".join(
                p if isinstance(p, str) else "".join(q if isinstance(q, str) else q[0] for q in p) for p in val)))
            usable = (widths[j] - 0.3) * 72
            lines = max(lines, -(-int(width * s) // int(usable)))
        total += max(row_h, lines * (head_size if i == 0 else size) * 1.35 / 72 + 0.12)
    return gf, total


# ── 頁面內容 ────────────────────────────────────────────────────────
def cover(d: Deck):
    s = d.prs.slides[0]
    vals = {
        54: "2026 法國皇家 AI for Pets 創新徵件計畫｜初賽提案",
        55: "糧伴",
        57: "收容所到新家，一份不中斷的 AI 照護檔案",
        60: "投稿主題｜收容：流浪動物福利（Stray Animal Welfare）",
    }
    for sh in s.shapes:
        if sh.shape_id in vals:
            p = sh.text_frame.paragraphs[0]
            p.runs[0].text = vals[sh.shape_id]
            for r in p.runs[1:]:
                r._r.getparent().remove(r._r)
            for extra in sh.text_frame.paragraphs[1:]:
                extra._p.getparent().remove(extra._p)
    text(s, 0.67, 3.62, 8.0, 0.45, "【待補：團隊名稱】｜【待補：團隊成員】", size=14, color=WHITE, inset=0.1, check=False)
    notes(s, """
用意：沿用模板封面，只換文字。作品名稱只用中文「糧伴」，不放英文作品名（專案沒有正式英文名）。
副標與報告、Demo 影片一致：「收容所到新家，一份不中斷的 AI 照護檔案」。
右下角原本是模板的繳交說明，改成投稿主題。
待補：團隊名稱與成員（使用者提供；課程組員是第 11 組，競賽隊伍是否相同要確認）。
""")


def p1(d: Deck):
    s = d.page("01", "讓照護檔案跟著動物，從收容所走到新家")
    cols = [
        ("問題", "收容期間的體重、飲食與健康紀錄，領養時沒有交接；新飼主只能從頭摸索該餵什麼、餵多少。"),
        ("方案", "同一份寵物檔案從收容所移轉到新家；依最新紀錄推薦前 3 名飼料與每日份量。"),
        ("AI 的角色", "把一句話整理成變更提案，再把推薦結果寫成說明。產品與份量由規則決定，AI 不直接寫入。"),
        ("預期價值", "新飼主接得上照護，收容所少填表、採購有數字。這是設計目標，待試點驗證。"),
    ]
    for i, (h, b) in enumerate(cols):
        x = 0.5 + i * 2.28
        fill = PINK if h == "AI 的角色" else LIGHT
        rect(s, x, 1.12, 2.1, 2.12, fill=fill)
        badge(s, x + 0.12, 1.24, 0.34, str(i + 1), size=11)
        text(s, x + 0.52, 1.22, 1.5, 0.38, h, size=14, color=RED if h == "AI 的角色" else INK, bold=True)
        text(s, x + 0.12, 1.66, 1.88, 1.55, b, size=12, spacing=1.15)
    stats = [
        ("15,682 隻", "2026 年 1–11 月，全國公立收容所犬貓認領養數"),
        ("8,726 隻", "目前開放認養的犬貓，分布在 33 個收容所"),
        ("106 項", "飼料產品資料，取自 Royal Canin 臺灣官網公開資訊"),
        ("先提案，後寫入", "AI 沒有寫入權限，使用者確認後才更新檔案"),
    ]
    for i, (n, label) in enumerate(stats):
        x = 0.5 + i * 2.28
        text(s, x, 3.38, 2.1, 0.5, n, size=20, color=RED, bold=True, anchor=MSO_ANCHOR.BOTTOM)
        text(s, x, 3.9, 2.1, 0.62, label, size=10.5, color=INK, spacing=1.15)
    d.foot(s, ["資料來源：農業部全國動物收容管理系統（2026-12-23 查詢）；農業部「動物認領養」開放資料（2026-12-03 快照）。",
               ATTRIBUTION])
    notes(s, """
用意：模板第 1 章「提案摘要」。評審第一頁就能看完四件事：問題、方案、AI 的角色、預期價值。
寫法：AI 那一格用粉底強調；價值寫明「設計目標，待試點驗證」，不寫成成果。
下排四個數字都來自 docs/facts.md（§2、§2.1），沒有自創數字。第三格提到 Royal Canin，所以頁底附逐字出處聲明。
這頁依規格要「最後寫」：其他頁改過後，回來核對四格的用詞是否一致。
""")


def p2(d: Deck):
    s = d.page("02", "換了新家，過去的紀錄卻消失")
    rect(s, 0.5, 1.12, 3.7, 1.85, fill=LIGHT)
    text(s, 0.65, 1.2, 3.4, 0.4, "在收容所", size=15, bold=True)
    text(s, 0.65, 1.65, 3.4, 1.5, ["員工記錄每天吃什麼、吃多少", "體重與體態的變化", "健康狀況與過敏"], size=12, spacing=1.45)
    arrow(s, 4.38, 1.7, 1.25, 0.55)
    text(s, 4.2, 2.27, 1.6, 0.35, "被領養", size=12, color=RED, bold=True, align=PP_ALIGN.CENTER)
    rect(s, 5.8, 1.12, 3.7, 1.85, fill=PINK)
    text(s, 5.95, 1.2, 3.4, 0.4, "到了新家", size=15, color=RED, bold=True)
    text(s, 5.95, 1.65, 3.4, 1.5, ["該餵哪一種飼料？", "一天要餵多少？", "會不會過敏？"], size=12, spacing=1.45)
    text(s, 0.5, 3.15, 3.0, 0.72, "15,682 隻", size=32, color=RED, bold=True, anchor=MSO_ANCHOR.BOTTOM)
    text(s, 0.5, 3.9, 3.2, 0.7, "2026 年 1–11 月，全國公立收容所被認領養的犬貓（同期入所 38,005 隻）", size=10, spacing=1.1)
    text(s, 3.9, 3.3, 5.6, 1.3,
         ["每一次領養，都是一次照護交接。",
          "現況多半靠口頭交代；收容所人手有限，很難替每隻動物整理好紀錄再交出去。新飼主容易一次換掉原本的飼料。"],
         size=12, spacing=1.25)
    d.foot(s, ["資料來源：農業部全國動物收容管理系統〈全國公立動物收容所犬貓收容處理情形統計表〉，統計區間 2026 年 1–11 月，2026-12-23 查詢。"])
    notes(s, """
用意：模板第 2 章「問題定義與目標對象」。沿用課程簡報第 2 頁「在收容所 vs 到新家」的對比概念，用模板配色重畫。
問題規模只用一個有出處的數字（15,682，facts §2.1），同期入所數 38,005 當作補充。不寫市場規模或節省工時等無法查證的數字。
右下段落對應報告第 2.1 節的三個斷點（收容期間、領養當下、領養之後），這裡濃縮成兩句。
""")


def p3(d: Deck):
    s = d.page("02", "四方共贏：每一方都有使用的理由", tag="價值為設計目標，待試點驗證")
    parties = [
        ("收容所", "人力有限，紀錄難整理；採購缺少全所用量依據", "一鍵建檔、推薦與每日份量、全所飼料總結", "少填表、採購有數字、送養能完整交接"),
        ("飼主", "不知道之前吃什麼、吃多少", "接收整份檔案；推薦前 3 名與份量；一句話補登", "免去摸索期，換糧有依據"),
        ("飼料供應端", "看不到收容與領養端的需求", "只含彙總、去識別化的需求統計", "需求洞察（目前沒有與任何品牌合作）"),
        ("寵物", "換了環境又換飼料；特殊需求在交接時遺失", "跟著牠走的檔案；過敏與健康狀況納入推薦", "領養初期的照護較連續"),
    ]
    for i, (who, pain, give, value) in enumerate(parties):
        x = 0.5 + i * 2.28
        rect(s, x, 1.12, 2.1, 3.35, fill=LIGHT)
        text(s, x + 0.1, 1.18, 1.4, 0.4, who, size=14, color=RED, bold=True)
        chip(s, x + 1.5, 1.24, 0.5, "假設", fill=WHITE, color=RED, size=8, h=0.22)
        y = 1.62
        for label, body, hgt in (("痛點", pain, 0.86), ("平台提供（已實作）", give, 0.86), ("價值", value, 0.86)):
            text(s, x + 0.1, y, 1.9, 0.25, label, size=9, color=GRAY, bold=True, inset=0.02)
            text(s, x + 0.1, y + 0.24, 1.9, hgt - 0.24, body, size=10.5, spacing=1.15, inset=0.02)
            y += hgt
    text(s, 0.5, 4.52, 9.0, 0.3, "系統角色：收容所員工、飼主、管理者。採購與優惠在平台外進行，系統不處理訂購與交易。", size=10, color=INK)
    d.foot(s, ["資料來源：競賽報告第 2 章（四方共贏、價值與資料如何流動）。"])
    notes(s, """
用意：簡報重點之一「商業分析：四方共贏」。每一方一張卡，固定三段：痛點 → 平台提供（已實作）→ 價值（假設）。
每張卡右上角標「假設」，頁首右側再寫一次「價值為設計目標，待試點驗證」。
飼料供應端用泛稱，並寫明「目前沒有與任何品牌合作」，避免暗示 Royal Canin 合作或背書（WP-CHECK）。
內容與報告表 tab:fourparty 一致；若報告改了，這頁要同步。
""")


def p4(d: Deck):
    s = d.page("03", "一份檔案，從收容所帶到新家")
    steps = [
        ("建立檔案", "員工把政府公告的待領養動物，一鍵建成寵物檔案", "員工"),
        ("對話補登（AI）", "說一句話，AI 整理成提案卡，確認後才寫入", "員工、飼主"),
        ("推薦飼料", "前 3 名、每日份量與依據，附免責聲明", "員工、飼主"),
        ("飼料總結", "全所或全家的合計用量與每月參考花費", "員工、飼主"),
        ("領養移轉", "整份檔案連同所有紀錄，交給新飼主", "員工 → 飼主"),
    ]
    w = 1.66
    for i, (h, b, who) in enumerate(steps):
        x = 0.5 + i * (w + 0.175)
        ai = "AI" in h
        rect(s, x, 1.15, w, 2.6, fill=PINK if ai else LIGHT)
        badge(s, x + w / 2 - 0.22, 1.3, 0.44, str(i + 1), size=14)
        text(s, x + 0.06, 1.85, w - 0.12, 0.4, h, size=13, color=RED if ai else INK, bold=True, align=PP_ALIGN.CENTER)
        text(s, x + 0.1, 2.3, w - 0.2, 1.0, b, size=10.5, spacing=1.2, align=PP_ALIGN.CENTER)
        chip(s, x + 0.2, 3.38, w - 0.4, who, fill=WHITE, color=INK, size=9)
        if i < 4:
            arrow(s, x + w + 0.01, 2.35, 0.16, 0.22)
    rect(s, 0.5, 3.95, 9.0, 0.72, fill=WHITE, line=LINE)
    text(s, 0.65, 4.0, 8.7, 0.62,
         [[("可追溯：", {"bold": True, "color": RED}), ("每筆推薦都保存當時的體重、健康狀況與規則版本，日後可以比較。", {})],
          [("權限：", {"bold": True, "color": RED}), ("一隻寵物同一時間只屬於一個收容所或一位飼主，誰能看、能改由此決定。", {})]],
         size=11, spacing=1.2, anchor=MSO_ANCHOR.MIDDLE)
    d.foot(s, ["資料來源：競賽報告第 3 章（功能總覽與使用情境）。"])
    notes(s, """
用意：模板第 3 章「解決方案設計與使用情境」。沿用課程簡報第 4 頁的流程，再加上 AI 一步（第 2 步，用粉底與紅字標出）。
每一步用「使用者要完成什麼」描述，下方標出誰會用。
下方兩行把資料庫的價值換成評審聽得懂的話：可追溯、權限清楚。資料庫細節不在簡報展開，留給報告。
待補：拿到課程簡報後，對照第 4 頁的用詞（目前參考的是 Google 簡報版本的文字）。
""")


def p5(d: Deck):
    s = d.page("03", "使用情境：小黑從收容所到新家")
    rows = [
        ("員工", "在臺北市動物之家替小黑建檔，記錄體重 15.4 公斤", "從政府公告帶入基本資料"),
        ("員工", "替小黑取得飼料推薦", "規則挑出前 3 名、算出每日份量；AI 寫說明"),
        ("員工 → 飼主", "發起領養移轉，新飼主按下接受", "檔案與所有紀錄一起移轉"),
        ("飼主", "對 AI 助理說「小黑今天 15.6 公斤，食慾有點差」", "產生提案卡；按確認才寫入"),
        ("飼主", "用新紀錄重新取得推薦", "讀取最新體重，重新計算份量"),
    ]
    text(s, 2.15, 1.0, 4.2, 0.3, "誰在做什麼", size=10, color=GRAY, bold=True)
    text(s, 6.55, 1.0, 2.9, 0.3, "系統做什麼", size=10, color=GRAY, bold=True)
    for i, (who, act, sys_) in enumerate(rows):
        y = 1.3 + i * 0.68
        ai = "AI 助理" in act
        badge(s, 0.5, y + 0.08, 0.42, str(i + 1), size=13)
        chip(s, 1.05, y + 0.17, 0.95, who, fill=WHITE, color=RED, size=9)
        rect(s, 2.1, y, 4.3, 0.58, fill=PINK if ai else LIGHT)
        text(s, 2.18, y, 4.15, 0.58, act, size=11.5, bold=ai, anchor=MSO_ANCHOR.MIDDLE)
        arrow(s, 6.43, y + 0.2, 0.18, 0.18, fill=GRAY)
        text(s, 6.65, y, 2.85, 0.58, sys_, size=10.5, color=INK, anchor=MSO_ANCHOR.MIDDLE)
    d.foot(s, ["小黑是示範資料中的狗（data/curated/demo_pets.json），與競賽報告第 3 章、Demo 影片用同一個故事。"])
    notes(s, """
用意：一個連貫的小故事，讓評審看到「誰在做什麼、系統做什麼」。故事與報告第 3.3 節、Demo 影片（demo_script.md）完全相同。
小黑：臺北市動物之家的成犬，示範資料最新一筆體重 15.4 公斤；第 4 步那句話是 Demo 要說的原句。
第 4 步是 AI，用粉底與粗體標出。
待補：那句話要先用真的 LLM 跑過，確認會產生預期的提案卡（SPEC_PITCH §7）；跑不出來就改句子，三處（報告、影片、本頁）一起改。
""")


def p6(d: Deck):
    s = d.page("04", "AI 負責理解與解釋，規則負責決定")
    cols = [
        ("第 1 層　理解（AI）", True, [("輸入", "使用者的一句話"), ("做什麼", "自然語言 → 結構化的變更提案"),
                                      ("程式驗證", "數值須出自原話；品種與產品由程式比對"), ("輸出", "提案卡，人按「確認」才寫入")]),
        ("第 2 層　決策（規則，非 AI）", False, [("輸入", "檔案中的最新體重、健康狀況"), ("做什麼", "規則表 19 條＋官網餵食表內插"),
                                           ("程式把關", "沒有成分資料或符合產品，就不推薦"), ("輸出", "前 3 名、每日份量、份量依據")]),
        ("第 3 層　解釋（AI）", True, [("輸入", "已算好的結構化事實"), ("做什麼", "把結果寫成看得懂的說明"),
                                      ("程式驗證", "禁用詞、數字須來自輸入；不合格改用模板"), ("輸出", "推薦說明＋逐字免責聲明")]),
    ]
    w = 2.8
    for i, (h, ai, items) in enumerate(cols):
        x = 0.5 + i * (w + 0.3)
        rect(s, x, 1.1, w, 2.95, fill=PINK if ai else LIGHT)
        text(s, x + 0.05, 1.13, w - 0.1, 0.5, h, size=13, color=RED if ai else INK, bold=True, align=PP_ALIGN.CENTER)
        y = 1.6
        for label, body in items:
            text(s, x + 0.12, y, 0.8, 0.55, label, size=9, color=GRAY, bold=True, inset=0.02)
            text(s, x + 0.9, y, w - 1.0, 0.6, body, size=10.5, spacing=1.15, inset=0.02)
            y += 0.6
        if i < 2:
            arrow(s, x + w + 0.04, 2.45, 0.22, 0.28)
    rect(s, 0.5, 4.17, 9.0, 0.55, fill=WHITE, line=LINE)
    text(s, 0.6, 4.17, 8.8, 0.55,
         [[("使用的 AI：", {"bold": True, "color": RED}),
           ("相容 OpenAI 介面的大型語言模型（預設 OpenAI gpt-5-mini，可改用 Anthropic Claude）。", {})],
          [("沒有金鑰時：", {"bold": True, "color": RED}), ("系統照常運作，說明改用固定模板，AI 助理不顯示。", {})]],
         size=10.5, spacing=1.15, anchor=MSO_ANCHOR.MIDDLE)
    d.foot(s, ["資料來源：競賽報告第 4 章（AI 三層架構）；docs/DISCLOSURE.md 第 1 節。"])
    notes(s, """
用意：模板第 4 章「AI 應用方法」。評分項目「AI 應用深度」（25%）要看到：用什麼 AI、輸入、推論方式、輸出、價值。
內容來自 report/tools/ai_layers.dot（報告圖 4.1），這裡用模板配色改畫成三欄：AI 的兩層用粉底，規則那一層用灰底，強調「決定不是 AI 做的」。
規格原本寫用 dot 重繪成圖片；第一版改用 PowerPoint 原生圖形，內容相同，好處是後續可以直接在 PowerPoint 修改。若報告的圖改了，這頁要同步。
模型名稱以程式為準（backend/app/services/llm.py 的 DEFAULT_MODELS），不是規格早期寫的 Anthropic。
""")


def p7(d: Deck):
    s = d.page("04", "AI 只能提案，按下確認才寫入")
    steps = [
        ("人", "使用者說一句話"),
        ("AI", "理解：只輸出操作、欄位與原話引文，拿不到資料庫"),
        ("程式", "驗證：白名單操作與欄位；數值須出自原話"),
        ("程式", "提案卡：顯示舊值 → 新值，15 分鐘後過期"),
        ("人", "使用者確認無誤，按下「確認」"),
        ("程式", "寫入：重新檢查權限與資料，同一張提案只寫一次"),
    ]
    for i, (who, body) in enumerate(steps):
        y = 1.08 + i * 0.6
        fill = {"人": WHITE, "AI": RED, "程式": INK}[who]
        color = RED if who == "人" else WHITE
        c = rect(s, 0.5, y + 0.08, 0.72, 0.36, fill=fill, line=RED if who == "人" else None)
        shape_text(c, who, size=10, color=color, bold=True)
        rect(s, 1.32, y, 4.6, 0.52, fill=PINK if who == "AI" else LIGHT)
        text(s, 1.4, y, 4.45, 0.52, body, size=11, anchor=MSO_ANCHOR.MIDDLE, bold=who == "人")
    d.placeholder_shot(s, 6.2, 1.08, 3.3, 2.0, "【待補：提案卡截圖】\nSHOTS.md 第 15 張\n（需要 LLM 金鑰才能拍）")
    rect(s, 6.2, 3.2, 3.3, 0.62, fill=RED)
    text(s, 6.2, 3.2, 3.3, 0.62, "AI 沒有寫入權限", size=18, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, 6.2, 3.9, 3.3, 0.85,
         ["逾時、沒有金鑰或輸出不合格：顯示固定訊息，什麼都不寫入。",
          "同一張提案按兩次確認：第二次被拒絕，不會重複寫入。"], size=9.5, spacing=1.15)
    d.foot(s, ["資料來源：競賽報告第 4 章（提案 → 確認 → 寫入）；report/tools/propose_confirm.dot。"])
    notes(s, """
用意：AI 頁的重點頁，也是本作品和一般聊天機器人最大的不同。重點句「AI 沒有寫入權限」用紅底放大。
左邊六步依 report/tools/propose_confirm.dot，每一步用色塊標出負責者：人（白底紅框）、AI（紅底）、程式（深灰底）。
右下兩行是失敗時的行為（降級、重複確認回 409），對應報告第 5 章的安全表。
待補：右上的提案卡截圖（docs/site-map/SHOTS.md 第 15 張），要有 LLM 金鑰才能拍。拍好後用截圖取代紅色虛線框。
""")


def p8(d: Deck):
    s = d.page("04", "不確定就不推薦，有疑慮就轉介獸醫")
    cards = [
        ("AI 不做決定", "不選產品、不算份量、不診斷；產品與份量由規則決定。"),
        ("程式檢查 AI 的輸出", "數字必須出自原話或輸入；品種與產品由程式比對。"),
        ("文字護欄", "9 個禁用詞；每個建議畫面都附逐字免責聲明。"),
        ("不確定就不推薦", "沒有成分資料的產品直接排除；沒有符合的產品就不硬湊。"),
        ("有疑慮就轉介獸醫", "8 種健康狀況只轉介獸醫，不推薦任何飼料。"),
        ("資料最小化", "送給 AI 的內容不含身分資料；管理者只看得到去識別化統計。"),
    ]
    w, h = 2.9, 1.42
    for i, (head, body) in enumerate(cards):
        x = 0.5 + (i % 3) * (w + 0.15)
        y = 1.1 + (i // 3) * (h + 0.15)
        rect(s, x, y, w, h, fill=PINK if i in (3, 4) else LIGHT)
        badge(s, x + 0.12, y + 0.14, 0.36, str(i + 1), size=11)
        text(s, x + 0.55, y + 0.1, w - 0.62, 0.42, head, size=13, bold=True, color=RED if i in (3, 4) else INK)
        text(s, x + 0.12, y + 0.58, w - 0.24, h - 0.62, body, size=11, spacing=1.2)
    text(s, 0.5, 4.25, 9.0, 0.52,
         [[("評測：", {"bold": True, "color": RED}),
           ("18 句測試語句、每句 3 次，檢查提案是否正確、是否拒絕不該寫入的內容。【待補：需要 LLM 金鑰才能執行；沒有結果就刪掉這一行】", {})]],
         size=10, spacing=1.1)
    d.foot(s, ["資料來源：競賽報告第 4、5 章（安全設計表）；docs/facts.md（規則、禁用詞、轉介狀況的數量）。"])
    notes(s, """
用意：安全設計是簡報重點之二。標題直接說出兩個原則；六張卡各講一個護欄，粉底的兩張是標題那兩句。
數字：9 個禁用詞、8 種只轉介獸醫的健康狀況，來自 docs/facts.md §1。
評測那一行是留給 AI-5 的位置：docs/assistant_eval/results.md 有真實結果後，改成小表（通過率、拒絕率）；若最後沒有結果，整行刪掉，不要留空或寫估計值。
""")


def p9(d: Deck):
    s = d.page("05", "Demo ①：一句話更新小黑的檔案")
    shots = [
        ("1", "打開寵物頁右下角的 AI 助理"),
        ("2", "說「小黑今天 15.6 公斤，食慾有點差」"),
        ("3", "出現提案卡：AI 提案．尚未寫入"),
        ("4", "按「確認」後顯示已寫入，體重紀錄更新"),
    ]
    w = 2.1
    for i, (n, cap) in enumerate(shots):
        x = 0.5 + i * (w + 0.2)
        d.placeholder_shot(s, x, 1.1, w, 2.25, f"【待補：第 {n} 步畫面】")
        badge(s, x + 0.08, 3.46, 0.34, n, size=11)
        text(s, x + 0.45, 3.42, w - 0.45, 0.62, cap, size=10.5, spacing=1.15)
    rect(s, 0.5, 4.12, 9.0, 0.58, fill=PINK)
    text(s, 0.62, 4.12, 8.8, 0.58,
         [[("3 分鐘 Demo 影片：", {"bold": True, "color": RED}), ("【待補：競賽 Demo 影片網址】", {})],
          [("這段在影片的 0:55–1:45；影片也示範「他一直吐，好像腎臟有問題」不會被寫成疾病，只提醒諮詢獸醫。", {})]],
         size=10.5, spacing=1.15, anchor=MSO_ANCHOR.MIDDLE)
    d.foot(s, [DISCLAIMER])
    notes(s, """
用意：模板第 5 章「Demo／Prototype 展示」。四格畫面與 Demo 影片同順序，讓只看 PDF 的評審也能理解流程。
待補：四張截圖（第 3、4 張即 SHOTS.md 的 15、16）與影片網址；全部要在設定 LLM 金鑰後，錄影片時一起截。
影片秒數依 demo_script.md，影片腳本改了這裡要同步。
助理畫面屬於個別化建議的畫面，所以頁底放逐字免責聲明。
""")


def p10(d: Deck):
    s = d.page("05", "Demo ②：排名、份量與依據，一次看懂")
    src = ROOT / "docs" / "site-map" / "img" / "06-pet-recommend.png"
    _, w, h = d.image(s, src, 0.5, 1.1, w=5.5, crop=(108, 515, 1332, 1032), name="推薦畫面截圖")
    text(s, 0.5, 1.12 + h, 5.5, 0.5, "【待補：目前是另一隻示範狗的畫面，只有 1 項推薦；錄影時改拍小黑取得 3 項推薦的畫面】",
         size=9, color=RED, spacing=1.05)
    items = [
        ("前 3 名", "排名是可以互相替換的選項，不是搭配比例"),
        ("每日份量", "用官網餵食表內插；沒有餵食表時改用熱量公式並標示「暫定」"),
        ("可追溯", "畫面上列出當時的條件與規則代碼，歷史推薦可以比較"),
        ("每月參考花費", "依參考價估算；系統不提供訂購"),
    ]
    for i, (head, body) in enumerate(items):
        y = 1.1 + i * 0.82
        badge(s, 6.25, y + 0.04, 0.32, str(i + 1), size=10)
        text(s, 6.65, y - 0.02, 2.85, 0.38, head, size=12, bold=True, color=RED)
        text(s, 6.65, y + 0.3, 2.85, 0.5, body, size=10, spacing=1.15)
    d.foot(s, [DISCLAIMER, ATTRIBUTION])
    notes(s, """
用意：展示規則引擎的成果，對應「推薦」這個核心功能。右邊四點用使用者的話說明畫面上看得到什麼。
截圖來自 docs/site-map/img/06-pet-recommend.png，只裁出推薦結果的區塊。畫面本身就有逐字免責聲明與出處聲明；頁底再放一次，確保縮小後仍看得清楚。
待補：現在的截圖是 Momo，只有 1 項推薦，和「前 3 名」與小黑的故事對不上。錄 Demo 時改拍小黑取得 3 項推薦的畫面，再替換。
""")


def p11(d: Deck):
    s = d.page("06", "差異：檔案連續、AI 只提案、建議可追溯")
    rows = [
        ["功能", "品牌官網的產品與餵食資訊", "一般用途的聊天機器人", "糧伴"],
        ["連動寵物的健康與體重紀錄", "未確認", "一般沒有持久的寵物檔案", "有：推薦時讀取最新體重、體態與健康狀況"],
        ["收容所到飼主的紀錄移轉", "未確認", "無", "有：檔案隨寵物移轉"],
        ["份量的依據", "官網餵食表", "由模型生成，難以追溯", "官網餵食表內插；缺表時用熱量公式並標示「暫定」"],
        ["建議能否追溯", "未確認", "難以追溯", "每筆推薦記錄規則版本、規則代碼與當時條件"],
        ["AI 能否直接改資料", "不適用", "不適用", "不能：只產生提案，確認後才寫入"],
        ["全所或全家的用量彙總", "未確認", "無", "有：收容所與家戶飼料總結"],
    ]
    _, total = table(s, 0.5, 1.08, [1.95, 1.9, 1.95, 3.0], rows, size=10, row_h=0.43, highlight_col=3, name="差異比較表")
    text(s, 0.5, 1.12 + total, 9.0, 0.4,
         "只比較可查證的功能事實，不評價其他做法。「未確認」表示還沒查證。【待補：品牌官網的功能查證後再填】",
         size=9.5, color=GRAY)
    d.foot(s, ["資料來源：競賽報告第 2 章（差異化，表「與現有做法的功能比較」）。"])
    notes(s, """
用意：模板第 6 章「獨特性」。評分項目「創新與差異化」（25%）。內容與報告表 tab:diff 完全相同。
規則：只寫可查證的事實，不批評其他做法或主辦單位；查不到的格子寫「未確認」。
待補：品牌官網那一欄有四格「未確認」。若團隊查證後能填，要附出處；查不到就維持「未確認」並刪掉紅字待補。
""")


def p12(d: Deck):
    s = d.page("06", "系統已能運作，資料與測試都有依據")
    tiles = [
        ("8,726 隻", "待領養犬貓、33 個收容所", "政府開放資料，2026-12-03 快照"),
        ("106 項", "飼料產品（犬 59、貓 47）", "Royal Canin 臺灣官網公開資訊"),
        ("79 個", "後端 API 端點", "含 AI 助理 4 個"),
        ("548 個", "自動化測試", "【待補：換新資料包後重跑，確認全數通過】"),
    ]
    for i, (n, label, src) in enumerate(tiles):
        x = 0.5 + i * 2.28
        rect(s, x, 1.1, 2.1, 1.55, fill=LIGHT)
        text(s, x + 0.1, 1.15, 1.9, 0.6, n, size=24, color=RED, bold=True)
        text(s, x + 0.1, 1.72, 1.9, 0.4, label, size=10, bold=True)
        text(s, x + 0.1, 2.08, 1.9, 0.55, src, size=9, color=GRAY if "待補" not in src else RED, spacing=1.05)
    rows = [
        ("資料庫", "PostgreSQL 30 張表、16 個 trigger；每隻寵物只會屬於一個收容所或一位飼主，由資料庫約束。"),
        ("併行防護", "6 種同時操作的情境（例如接受與取消移轉同時送出），都只會有一個成功。"),
        ("去識別化", "管理者與飼料供應端只看得到彙總統計，看不到個別寵物或飼主。"),
    ]
    for i, (head, body) in enumerate(rows):
        y = 2.85 + i * 0.5
        badge(s, 0.5, y + 0.06, 0.32, str(i + 1), size=10)
        text(s, 0.9, y, 1.2, 0.44, head, size=12, bold=True, color=RED, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 2.05, y, 7.45, 0.44, body, size=11, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.5, 4.38, 9.0, 0.35, "技術細節見競賽報告第 3–7 章（連結見附錄 A6）。", size=10.5, color=INK, bold=True)
    d.foot(s, ["資料來源：docs/facts.md §1、§2。", ATTRIBUTION])
    notes(s, """
用意：模板第 6 章「可行性」。評分項目「可行性」（20%）。評審不是資料庫老師，所以資料庫只用一行帶過，另外各用一行強調併行防護與去識別化（規格 §2 的要求）。
四個數字都來自 docs/facts.md。548 個測試目前 547 個通過、1 個因本機資料包過舊而失敗（facts 備註 1）；換新資料包重跑全數通過後，刪掉紅字待補。
提到 Royal Canin，所以頁底附逐字出處聲明。
""")


def p13(d: Deck):
    s = d.page("06", "效益要靠試點驗證，限制先說清楚")
    rect(s, 0.5, 1.1, 4.3, 3.6, fill=LIGHT)
    text(s, 0.62, 1.15, 3.0, 0.4, "待驗證的指標", size=14, bold=True)
    chip(s, 3.6, 1.22, 1.08, "不是已有成果", fill=WHITE, color=RED, size=8, h=0.24)
    groups = [
        ("收容所端", "建檔完成率、紀錄更新頻率、全所總結的使用次數"),
        ("飼主端", "移轉接受率、領養後補登的次數與速度、推薦被採用的比例"),
        ("資料品質", "「沒有合適產品」與「份量只能用公式估算」的比例"),
    ]
    for i, (head, body) in enumerate(groups):
        y = 1.65 + i * 0.98
        text(s, 0.62, y, 4.0, 0.34, head, size=11, bold=True, color=RED)
        text(s, 0.62, y + 0.3, 4.05, 0.62, body, size=11, spacing=1.15)
    text(s, 5.1, 1.1, 4.4, 0.4, "限制與因應", size=14, bold=True)
    lims = [
        ("規則還沒經過獸醫審閱", "標示「暫定」；試點前請獸醫營養專業審閱"),
        ("價格只有單一來源", "標示「參考價」；系統不提供訂購"),
        ("AI 的輸出可能出錯", "只產生提案，人確認才寫入；說明不合格就改用模板"),
        ("帳號與寵物資料是合成的", "只用來展示；試點時以真實使用資料重新驗證"),
    ]
    for i, (lim, act) in enumerate(lims):
        y = 1.55 + i * 0.79
        rect(s, 5.1, y, 4.4, 0.7, fill=WHITE, line=LINE)
        text(s, 5.18, y + 0.02, 4.25, 0.32, lim, size=11, bold=True)
        text(s, 5.18, y + 0.32, 4.25, 0.36, [[("→ ", {"color": RED, "bold": True}), (act, {})]], size=10.5)
    d.foot(s, ["資料來源：競賽報告第 2 章（落地路徑）、第 5 章（已知限制）、第 8 章。"])
    notes(s, """
用意：模板第 6 章「預期效益」與「限制與因應方式」。誠實是這頁的重點：效益全部寫成「待驗證的指標」，並標「不是已有成果」。
指標與報告第 2 章落地路徑相同；限制與報告第 5、8 章相同。
不要加入任何估算數字（節省工時、轉換率等），除非寫明假設與算式並標「估算」（SPEC_PITCH §5）。
""")


def p14(d: Deck):
    s = d.page("07", "下一步：先在收容所試點，再擴充 AI 助理")
    steps = [
        ("收容所試點", "找一到兩間收容所，替新入所與待領養的動物建檔"),
        ("獸醫專業審閱", "請獸醫營養專業審閱規則與轉介清單"),
        ("助理擴充", "新增寵物、唯讀問答、語音輸入"),
        ("換糧過渡計畫", "依新舊飼料產生逐日混合的建議"),
        ("每日自動同步", "每天同步政府的待領養資料"),
    ]
    rect(s, 0.85, 1.72, 8.3, 0.05, fill=RED)
    w = 1.7
    for i, (h, b) in enumerate(steps):
        x = 0.5 + i * (w + 0.125)
        badge(s, x + w / 2 - 0.3, 1.45, 0.6, str(i + 1), size=16)
        text(s, x, 2.18, w, 0.4, h, size=13, bold=True, color=RED, align=PP_ALIGN.CENTER)
        text(s, x + 0.05, 2.6, w - 0.1, 1.0, b, size=10.5, spacing=1.2, align=PP_ALIGN.CENTER)
    rect(s, 0.5, 3.8, 9.0, 0.85, fill=LIGHT)
    text(s, 0.62, 3.8, 8.8, 0.85,
         ["順序依重要性排列，還沒有排定日期。",
          "目前沒有與任何收容所或飼料品牌簽約；試點對象要另外接洽。"],
         size=11, spacing=1.25, anchor=MSO_ANCHOR.MIDDLE)
    d.foot(s, ["資料來源：競賽報告第 8 章（限制與後續發展）。"])
    notes(s, """
用意：模板第 7 章「後續發展潛力」。路線圖五步，第 1 步是試點（接到下一頁的落地路徑）。
不寫日期與承諾；明確寫出目前沒有簽約，避免被誤解為已有合作。
待補：拿到課程簡報後，對照第 12 頁「未來展望」，確認沒有漏掉課程時承諾過的項目。
""")


def p15(d: Deck):
    s = d.page("07", "落地路徑：試點、驗證、擴展", tag="誰付費與成本都是假設")
    steps = [
        ("試點", "一到兩間收容所試用建檔、推薦與全所總結"),
        ("驗證", "追蹤前一頁的指標；系統已能產出各所的轉介比例、移轉接受率與等待天數"),
        ("擴展", "依試點結果調整規則與介面，再擴大到更多收容所"),
    ]
    for i, (h, b) in enumerate(steps):
        x = 0.5 + i * 3.05
        c = rect(s, x, 1.1, 2.95, 0.55, fill=RED if i == 0 else INK, shape=MSO_SHAPE.CHEVRON)
        shape_text(c, h, size=14, color=WHITE, bold=True)
        text(s, x + 0.12, 1.75, 2.7, 0.9, b, size=10.5, spacing=1.2)
    boxes = [
        ("誰付費（假設）", "可能由飼料供應端以去識別化的需求洞察與公益合作支持維運，或由地方政府、動保團體支持。收容所與飼主不收費。"),
        ("成本（假設）", "主要是主機、資料庫與 AI 呼叫費用。AI 只在理解對話與撰寫說明時呼叫；尚未實測，所以不寫成本數字。"),
        ("邊界", "不處理訂購與交易；不代表任何品牌、獸醫或機構背書；不取代獸醫。"),
    ]
    for i, (h, b) in enumerate(boxes):
        x = 0.5 + i * 3.05
        rect(s, x, 2.7, 2.95, 1.75, fill=PINK if i == 2 else LIGHT)
        text(s, x + 0.12, 2.77, 2.7, 0.38, h, size=13, bold=True, color=RED if i == 2 else INK)
        text(s, x + 0.12, 3.17, 2.7, 1.25, b, size=11, spacing=1.2)
    d.foot(s, ["資料來源：競賽報告第 2 章（落地路徑、永續與成本的假設、邊界與倫理）。"])
    notes(s, """
用意：商業分析的收尾：怎麼落地、誰付費、邊界在哪。
誰付費與成本只寫假設與選項，標題列右側寫明「都是假設」，不寫承諾與成本數字（報告第 2.6 節）。
「驗證」那一格提到的分析是報告第 2.5 節的 A3、A5；合成資料上的數字（例如接受率 79.2%）不放在簡報，避免被誤解為真實成效。
""")


# ── 附錄 ────────────────────────────────────────────────────────────
APPX = "附錄｜不計入正文頁數"


def a1(d: Deck):
    s = d.page("08", "附錄 A1｜團隊與開發背景", tag=APPX)
    d.placeholder_shot(s, 0.5, 1.1, 3.4, 3.55, "【待補：團隊資料】\n團隊名稱、成員與分工\n隊長、指導老師（若有）")
    text(s, 4.1, 1.05, 5.4, 0.75,
         "本專案在 2026-10-14 競賽徵件公布之後才開始開發（第一個 commit 是 2026-12-02），同時是資料庫管理課程的期末專案。",
         size=11, spacing=1.2)
    for i, (h, items) in enumerate((
        ("課程階段", ["資料庫（30 張表、16 個 trigger）", "推薦引擎與每日份量", "前後端與資料管線", "分析與效能實驗"]),
        ("競賽階段（新增）", ["AI 助理：提案 → 確認 → 寫入", "小型評測", "揭露文件與合規測試", "競賽版報告、簡報與 Demo 影片"]),
    )):
        x = 4.1 + i * 2.75
        rect(s, x, 1.9, 2.65, 2.75, fill=PINK if i else LIGHT)
        text(s, x + 0.12, 1.97, 2.4, 0.38, h, size=13, bold=True, color=RED if i else INK)
        text(s, x + 0.12, 2.4, 2.45, 2.2, items, size=10.5, spacing=1.35)
    d.foot(s, ["資料來源：docs/DISCLOSURE.md 第 4 節（開發背景聲明）。"])
    notes(s, """
用意：模板第 8 章「團隊與補充資料」，附錄不計頁數。開發背景是必須揭露的事項（專案在競賽公布後才開始、同時是課程專案）。
課程階段與競賽階段兩欄並列，不寫百分比（SPEC_PITCH §4）。
待補：左邊的團隊資料（使用者提供）。
""")


def a2(d: Deck):
    s = d.page("08", "附錄 A2｜AI 使用範圍聲明", tag=APPX)
    rows = [
        ["功能", "輸入", "輸出", "人為把關", "AI 不做的事"],
        ["用一句話更新寵物檔案（AI 助理）", "使用者的一句話、最多 6 則對話紀錄、該寵物的檔案摘要",
         "結構化的變更提案（操作、欄位、原話引文）", "程式逐項驗證；使用者按「確認」才寫入", "不直接寫入、不選產品、不算份量、不診斷"],
        ["推薦原因說明", "規則引擎已算好的事實", "每項推薦一句說明", "禁用詞、數字須來自輸入；不合格改用模板", "不選產品、不算份量"],
        ["飼料總結的重點摘要", "彙總數字（不含個別寵物的健康紀錄）", "3–5 點摘要", "同上", "同上"],
    ]
    _, total = table(s, 0.5, 1.05, [1.6, 2.0, 1.75, 1.8, 1.65], rows, size=9, head_size=9.5, row_h=0.3, name="AI 使用範圍表")
    y = 1.12 + total
    text(s, 0.5, y, 9.0, 1.6, [
        [("模型：", {"bold": True, "color": RED}), ("相容 OpenAI 介面的 LLM，預設 OpenAI gpt-5-mini，可改用 Anthropic Claude。", {})],
        [("不是 AI 的部分：", {"bold": True, "color": RED}), ("產品挑選（規則表 19 條）、每日份量（官網餵食表內插或熱量公式）、費用試算、轉介獸醫。", {})],
        [("資料流向：", {"bold": True, "color": RED}), ("只送出上表「輸入」欄的內容；不送帳號、信箱、姓名、電話與寵物內部編號（有自動化測試檢查）。", {})],
        [("開發過程使用的 AI 工具：", {"bold": True, "color": RED}), ("Anthropic Claude 協助撰寫程式與文件，由團隊審閱、測試後採用。【待補：其他工具由團隊確認】", {})],
        [("沒有金鑰時：", {"bold": True, "color": RED}), ("系統照常運作，說明改用固定模板。", {})],
    ], size=9.5, spacing=1.15)
    d.foot(s, ["資料來源：docs/DISCLOSURE.md 第 1 節（AI 使用範圍聲明）。"])
    notes(s, """
用意：必備頁（SPEC_PITCH §6）。內容逐項來自 docs/DISCLOSURE.md §1，P6–P8 與這頁必須一致。
資料流向以實作為準：預設送到 OpenAI（規格早期寫 Anthropic）。
待補：開發過程用過的其他 AI 工具（資料管線、簡報、影片若用了其他工具都要列）。DISCLOSURE.md 補上後，這頁同步。
""")


def a3(d: Deck):
    s = d.page("08", "附錄 A3｜資料來源、授權與第三方資源", tag=APPX)
    rows = [
        ["資料", "來源", "授權依據", "筆數與日期"],
        ["待領養動物與收容所", "農業部「動物認領養」開放資料", "政府資料開放授權條款第 1 版", "8,726 隻犬貓、33 個收容所（2026-12-03）"],
        ["問題規模統計", "農業部全國動物收容管理系統", "政府公開統計，註明出處", "2026 年 1–11 月（2026-12-23 查詢）"],
        ["產品資料", "Royal Canin 臺灣官網公開頁面", "Royal Canin 台灣客服書面回覆同意；須附出處聲明", "106 項產品、1,151 列餵食表"],
        ["參考價", "PChome 24h 公開搜尋結果", "【待補：使用條款尚未核對】", "180 個包裝中 144 個有價格（2026-12-03）"],
        ["品種與健康狀況分類", "團隊依公開資料整理", "團隊自行整理；標示暫定", "品種 36、健康狀況 26"],
        ["帳號、寵物與紀錄", "程式產生的合成資料", "團隊自行產生", "全部虛構，只用於展示"],
    ]
    _, total = table(s, 0.5, 1.05, [1.6, 2.3, 2.5, 2.4], rows, size=9, head_size=9.5, row_h=0.36, name="資料來源表")
    text(s, 0.5, 1.12 + total, 9.0, 0.5,
         "第三方軟體：FastAPI、React、Ant Design、PostgreSQL、MongoDB 等，版本與授權見 docs/DISCLOSURE.md 第 3 節。"
         "【待補：簡報與影片使用的字型、圖示、音樂來源】", size=9.5, spacing=1.15)
    d.foot(s, ["資料來源：docs/DISCLOSURE.md 第 2、3 節。", ATTRIBUTION])
    notes(s, """
用意：揭露資料來源與授權（競賽規定）。內容來自 docs/DISCLOSURE.md §2、§3。
待補：PChome 參考價的授權依據（CHECKLIST C04 仍是 OPEN）；簡報與影片用到的字型、圖示、音樂來源。
本頁提到 Royal Canin 產品資料，頁底附逐字出處聲明。
""")


def a4(d: Deck):
    s = d.page("08", "附錄 A4｜負責任 AI 與規定對照", tag=APPX)
    rows = [
        ["要求", "我們的做法", "如何確認"],
        ["不宣稱診斷或治療，不取代獸醫", "每個建議畫面附逐字免責聲明；8 種健康狀況只轉介獸醫", "合規測試、畫面檢查"],
        ["產品名稱與圖片附出處", "出現產品名稱或圖片的畫面、簡報、影片都附逐字出處聲明", "合規測試、簡報檢查"],
        ["不暗示品牌背書", "不寫合作、認證或推薦；飼料供應端用泛稱", "文案檢查"],
        ["AI 輸出可控", "AI 只產生提案；數字須出自原話或輸入；9 個禁用詞", "自動化測試"],
        ["資料最小化與去識別化", "送給 AI 的內容不含身分資料；統計頁只放彙總", "自動化測試"],
        ["動物福利", "沒有感測、影像、定位或追蹤功能，紀錄由人輸入", "功能清單"],
        ["同時操作的正確性", "6 種併行情境都只會有一個成功", "自動化測試"],
    ]
    table(s, 0.5, 1.05, [2.5, 4.5, 1.8], rows, size=9.5, head_size=10, row_h=0.42, name="規定對照表")
    d.foot(s, ["資料來源：docs/compliance/CHECKLIST.md；競賽報告第 5 章（安全設計表）。"])
    notes(s, """
用意：把 WP-CHECK 的檢核表與報告第 5 章的安全表，濃縮成評審看得懂的一張表。
每一列都對應 CHECKLIST 的項目；測試名稱與細節留在報告，不放在簡報。
若 WP-CHECK 第 2 階段稽核改了任何做法，這頁要同步。
""")


def a5(d: Deck):
    s = d.page("08", "附錄 A5｜系統架構與資料庫總覽", tag=APPX)
    pdf = ROOT / "report" / "report_LaTex" / "figures" / "architecture.pdf"
    png = d.tmp / "architecture"
    subprocess.run(["pdftoppm", "-png", "-r", "200", "-singlefile", str(pdf), str(png)], check=True)
    pic, w, h = d.image(s, Path(str(png) + ".png"), 0.5, 1.05, h=3.7, name="架構圖")
    if w > 6.3:
        pic.width, pic.height = Inches(6.3), Inches(6.3 * h / w)
    x = 7.0
    for i, (n, label) in enumerate((("30 張表", "PostgreSQL，16 個 trigger"), ("79 個", "後端 API 端點"),
                                   ("2 個", "MongoDB 集合：行為紀錄、AI 提案"))):
        y = 1.1 + i * 1.05
        text(s, x, y, 2.5, 0.5, n, size=20, color=RED, bold=True)
        text(s, x, y + 0.48, 2.5, 0.45, label, size=10.5)
    text(s, x, 4.25, 2.5, 0.5, "完整技術說明見競賽報告第 3–7 章。", size=10, bold=True, spacing=1.1)
    d.foot(s, ["架構圖：report/report_LaTex/figures/architecture.pdf（由 report/tools/architecture.dot 產生）；數字見 docs/facts.md §1。"])
    notes(s, """
用意：給想看技術的評審一張總圖，其餘交給報告。架構圖直接用報告的同一張圖（build_deck.py 執行時把 PDF 轉成 PNG），報告的圖更新後重新產生即可。
規格提到可加 ER 總覽縮圖；第一版沒有放，避免一頁太擠。需要時可放 report/report_LaTex/figures/er_overview.pdf。
""")


def a6(d: Deck):
    s = d.page("08", "附錄 A6｜連結", tag=APPX)
    links = [
        ("GitHub 原始碼", "https://github.com/maccaroni420/115-1_DB-final", "程式、資料庫 DDL、測試與文件【待補：確認已公開】"),
        ("競賽版報告", None, "商業分析、AI 設計、安全機制、資料庫設計【待補：公開網址】"),
        ("互動式資料庫檢視器", "https://maccaroni420.github.io/115-1_DB-final/db-viewer/", "30 張表的關聯與欄位說明"),
        ("前端頁面地圖", "https://maccaroni420.github.io/115-1_DB-final/site-map/", "所有頁面、角色與截圖"),
        ("揭露聲明", "https://github.com/maccaroni420/115-1_DB-final/blob/main/docs/DISCLOSURE.md",
         "AI 使用範圍、資料來源與授權、開發背景"),
        ("競賽 Demo 影片（3 分鐘）", None, "核心概念與 AI 助理的實際操作【待補：影片網址】"),
    ]
    for i, (name, url, what) in enumerate(links):
        y = 1.05 + i * 0.6
        badge(s, 0.5, y + 0.08, 0.34, str(i + 1), size=10)
        text(s, 0.95, y, 2.4, 0.55, name, size=12, bold=True, color=RED, anchor=MSO_ANCHOR.MIDDLE)
        body = [[(url, {"link": url, "color": INK, "size": 10})] if url else [("【待補：網址】", {"color": RED, "size": 10})],
                [(what, {"color": GRAY, "size": 9})]]
        text(s, 3.35, y, 6.15, 0.58, body, size=10, spacing=1.05, anchor=MSO_ANCHOR.MIDDLE)
    d.foot(s, ["連結文字直接印出網址，紙本也看得到。分支切換（12/30 之後）完成後要逐一實測，確認打開的是競賽版內容。"])
    notes(s, """
用意：評審從這頁連到所有技術細節（規格 §2：技術細節放報告與影片，簡報用連結帶過去）。
網址都是真實存在的格式，沒有自創；連結到 main 分支的檔案，要等使用者在 12/30 之後完成分支切換才會是競賽版內容。
只放競賽 Demo 影片，不放課程展示影片（兩支不可混用）。
待補：repo 是否公開、競賽版報告的公開網址、Demo 影片網址。匯出 PDF 後，用 check_deck.py 檢查連結註解。
""")


def closing(d: Deck):
    s = d.prs.slides.add_slide(d.blank)
    for ph in list(s.placeholders):
        ph._element.getparent().remove(ph._element)
    CUR["page"] = "封底"
    rect(s, 0, 0, 10, 4.51, fill=RED)
    text(s, 0.67, 1.45, 8.6, 1.0, "謝謝", size=38, color=WHITE, bold=True, inset=0.1)
    rect(s, 0.67, 2.5, 1.28, 0.06, fill=WHITE)
    text(s, 0.67, 2.8, 8.6, 0.9, ["糧伴｜收容所到新家，一份不中斷的 AI 照護檔案",
                                   "【待補：團隊名稱、聯絡方式】"], size=15, color=WHITE, inset=0.1, spacing=1.3)
    x, y, w, h = d.logo_box
    path = d.tmp / "logo.png"
    s.shapes.add_picture(str(path), Emu(int(0.53 * 914400)), Emu(int(4.64 * 914400)), Emu(int(1.44 * 914400)),
                         Emu(int(0.87 * 914400)))
    notes(s, """
用意：封底，沿用封面的紅色版面。封底沒有產品名稱，所以不需要出處聲明；如果之後加了產品圖或名稱，要補上。
待補：團隊名稱與聯絡方式。
""")


def main() -> int:
    if not TEMPLATE.exists():
        print(f"找不到官方模板：{TEMPLATE}\n請把模板放進 docs/pitch/_private/（不進 git）。", file=sys.stderr)
        return 1
    d = Deck(TEMPLATE)
    d.drop_template_pages()
    cover(d)
    for fn in (p1, p2, p3, p4, p5, p6, p7, p8, p9, p10, p11, p12, p13, p14, p15, a1, a2, a3, a4, a5, a6):
        fn(d)
    closing(d)
    d.prs.save(str(OUT))
    print(f"已產生 {OUT.relative_to(ROOT)}（{len(d.prs.slides)} 頁）")
    for w in WARNINGS:
        print("警告：", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
