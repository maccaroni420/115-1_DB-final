"""前端頁面樹與可點擊地圖產生器（WP-S 第 1 部分，規格見 docs/SITEMAP_SPEC.md）。

一份資料表 PAGES（節點）與 WORKFLOWS（各角色主要流程）產生：
  * docs/site-map/index.html   單一自足的 HTML（內嵌 SVG 頁面樹、無 CDN、無網路請求；截圖是 img/ 內的獨立檔案）
  * docs/site-map/shots.json   16 張截圖的清單（給第 2 部分的截圖腳本讀）
  * docs/site-map/SHOTS.md     手動拍攝用的檢查清單
  * report/report_LaTex/figures/sitemap.pdf   小型頁面樹（Graphviz；**尚未放進 main.tex**，報告已滿 20 頁）
版面用 Graphviz dot 算（節點大小固定，所以不受字型量測影響），SVG 由本程式自己畫。
用法：python report/tools/gen_sitemap.py [--no-pdf]
同樣的輸入產生位元組完全相同的輸出（沒有時間戳、固定順序）。
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ASSETS = HERE / "sitemap"
OUT_DIR = ROOT / "docs/site-map"
PDF_OUT = ROOT / "report/report_LaTex/figures/sitemap.pdf"
TREE_OUT = ROOT / "report/report_LaTex/sections/sitemap_tree.tex"   # 報告用：類似 Linux tree 指令的文字樹（比泡泡圖省版面）
SPEC_MD = ROOT / "docs/SPEC.md"

PDF_FONT = "Noto Sans CJK TC"  # 只影響 sitemap.pdf；網頁版不使用 Graphviz 的字型

ROLE_COLORS = {  # 與 frontend/src/layouts/AppLayout.tsx 的角色標籤一致（灰／藍／金／紅）
    "public": ("#eef0f3", "#6b7280"),
    "USER": ("#e6f1ff", "#1677ff"),
    "STAFF": ("#fff6df", "#d48806"),
    "ADMIN": ("#ffe9ea", "#cf1322"),
}
ROLE_LABEL = {"public": "公開", "USER": "飼主", "STAFF": "員工", "ADMIN": "管理者"}

# 版面方向：LR（左到右）。規格 §4 寫 top-to-bottom，但本樹有 12 個節點在同一層，由上到下會有 ~1700 單位寬、
# 縮到螢幕上字只剩 8px；左到右接近正方形，1:1 就能讀。要改回由上到下，把這個常數改成 "TB" 即可（邊會跟著換方向）。
RANKDIR = "LR"
NODE_W, NODE_H = 1.6, 0.62  # 英吋；dot 的 fixedsize
UNIT = 72  # 1 英吋 = 72 單位


def P(id, label, route, role, parent, kind, desc):
    return dict(id=id, label=label, route=route, role=role, parent=parent, kind=kind, desc=desc, shot=None)


# --------------------------------------------------------------------------------------
# 1. 節點（樹）。route 必須存在於 frontend/src/App.tsx，role 必須等於該路由的 guard（測試會檢查）
#    kind：home 首頁 / page 側邊選單上的頁面 / detail 詳情頁 / tab 詳情頁的分頁 / role 角色節點
# --------------------------------------------------------------------------------------
PAGES = [
    P("home", "首頁", "/", "public", None, "home",
      "平台介紹與三個入口（飼料目錄、待領養動物、個人化推薦）；未登入也能瀏覽。"),
    P("products", "飼料目錄", "/products", "public", "home", "page",
      "依物種、品種、月齡、體型、特殊需求等條件篩選官網飼料，列出各產品的參考價（第三方電商價格，非實際售價）。"),
    P("product-detail", "產品詳情", "/products/:id", "public", "products", "detail",
      "單一產品的成分、營養分析、官網餵食表、官方建議搭配與包裝規格；官網文字照原文呈現、不改寫。"),
    P("animals", "待領養動物", "/animals", "public", "home", "page",
      "整合農業部「動物認領養」開放資料（每日同步）的待領養動物，可依類型、縣市、收容所、體型篩選，也能只看合作收容所。"),
    P("animal-detail", "動物詳情", "/animals/:id", "public", "animals", "detail",
      "單隻動物的收容資訊；已領養的飼主可在此把動物匯入成自己的寵物檔案（合作收容所的動物則由收容所移轉）。"),
    P("login", "登入", "/login", "public", "home", "page",
      "以電子信箱與密碼登入；登入後導覽列依角色（飼主、員工、管理者）顯示不同功能。"),
    P("role-user", "飼主 USER", None, "USER", "login", "role",
      "一般飼主：管理自己的寵物檔案、取得飼料推薦與家戶總結、確認收容所發起的領養移轉。"),
    P("role-staff", "員工 STAFF", None, "STAFF", "login", "role",
      "收容所員工：為本所動物建立寵物檔案、記錄與推薦、發起送養移轉；收容所須先通過合作申請。"),
    P("role-admin", "管理者 ADMIN", None, "ADMIN", "login", "role",
      "系統管理者／飼料供應商：審核合作申請、管理產品與帳號、同步政府資料、查看去識別化的統計。"),
    # ---- USER
    P("pets", "我的寵物", "/pets", "USER", "role-user", "page",
      "自己名下的寵物清單，可依名字搜尋、新增寵物；列出品種、年齡、活動量與最新體重。"),
    P("pet-detail", "寵物詳情", "/pets/:id", "USER", "pets", "detail",
      "單隻寵物的基本資料與 5 個分頁（體重與觀察、健康狀況與過敏、飲食歷程、飼料推薦、使用回饋），與員工共用同一個元件。"),
    P("pet-records", "分頁：體重與觀察", "/pets/:id", "USER", "pet-detail", "tab",
      "體重折線圖，加上體態（BCS）、食慾、糞便等觀察；每一次記錄都保留，不覆蓋舊紀錄。"),
    P("pet-recommend", "分頁：飼料推薦", "/pets/:id", "USER", "pet-detail", "tab",
      "設定每月預算與偏好後取得前 3 名產品，各附每日份量、份量依據、每月參考花費與原因；畫面附免責聲明，可查歷史並比較兩次推薦。"),
    P("pet-assistant", "AI 助理：提案", "/pets/:id", "USER", "pet-detail", "tab",
      "右下角的 AI 助理氣泡（全域元件，員工在本所寵物頁也有）：說一句話就產生變更提案卡，按「確認」才寫入；沒有設定金鑰時不顯示。"),
    P("pet-assistant-done", "AI 助理：已寫入", "/pets/:id", "USER", "pet-detail", "tab",
      "確認後提案卡顯示「已寫入」，背景的紀錄清單同時出現新紀錄；同一張提案重複確認只有一次成功。"),
    P("summaries", "家戶總結", "/summaries", "USER", "role-user", "page",
      "彙整名下所有寵物的推薦，計算各產品合計用量與每月花費，並列出需轉介獸醫或待補資料的名單與歷次總結。"),
    P("user-transfers", "領養移轉", "/transfers", "USER", "role-user", "page",
      "收容所發起的領養移轉；接受後寵物檔案連同收容期間的健康與飲食紀錄轉到自己名下，也可以拒絕。"),
    # ---- STAFF
    P("staff-status", "合作狀態", "/staff/status", "STAFF", "role-staff", "page",
      "員工帳號與所屬收容所的合作申請狀態（審核中、已核准、已退件）；被退件時可補證明文件重新申請。"),
    P("staff-animals", "本所動物", "/staff/animals", "STAFF", "role-staff", "page",
      "政府資料中本所公告的動物；尚未建檔的可一鍵「建立檔案」，之後才能記錄體重與飲食、取得推薦。"),
    P("staff-pets", "寵物檔案", "/staff/pets", "STAFF", "role-staff", "page",
      "本所照顧中的寵物檔案清單（與飼主的「我的寵物」是同一個元件，後端依角色回應）。"),
    P("staff-pet-detail", "寵物詳情", "/staff/pets/:id", "STAFF", "staff-pets", "detail",
      "與飼主相同的分頁介面，另多「發起送養移轉」：輸入領養人的註冊電子信箱，等對方確認後檔案轉移。"),
    P("staff-summaries", "飼料總結", "/staff/summaries", "STAFF", "role-staff", "page",
      "為全所動物一次產生飼料總結（各產品合計用量與每月花費），作為採購參考。"),
    P("staff-transfers", "送養移轉", "/staff/transfers", "STAFF", "role-staff", "page",
      "本所發起的送養移轉與目前狀態（待確認、已接受、已拒絕、已取消）；待確認的可以取消。"),
    # ---- ADMIN
    P("admin-applications", "申請審核", "/admin/applications", "ADMIN", "role-admin", "page",
      "審核收容所合作申請：核准後收容所成為合作夥伴、申請人帳號一併啟用；也可退件並附審核意見。"),
    P("admin-products", "產品管理", "/admin/products", "ADMIN", "role-admin", "page",
      "維護產品主檔、包裝規格與參考價、適用需求與品種、上下架；官網的成分與餵食表是唯讀資料。"),
    P("admin-sync", "資料同步", "/admin/sync", "ADMIN", "role-admin", "page",
      "手動觸發政府動物資料同步，查看每次同步的筆數、異常與公告中動物的資料品質。"),
    P("admin-stats", "統計", "/admin/stats", "ADMIN", "role-admin", "page",
      "去識別化的統計（只顯示彙總數字，看不到個別寵物或飼主），每項附目的、用到的資料庫技巧與限制。"),
]

# --------------------------------------------------------------------------------------
# 2. 截圖清單（規格 §3；檔名是第 1、2 部分之間的介面）。state 與規格表格逐字相同（測試會對照）
# --------------------------------------------------------------------------------------
# 有截圖的節點由此決定（寫入 PAGES 的 shot 欄位）。(node id, file, 截圖用路由, 帳號, 需要的狀態)
SHOTS = [
    ("login", "01-login.png", "/login", None, "logged out"),
    ("products", "02-products.png", "/products", None, "filters set to 狗 + one 需求, results visible"),
    ("product-detail", "03-product-detail.png", "/products/:id", None,
     "a product with 成分, 營養, 餵食表 and 官方搭配"),
    ("animals", "04-animals.png", "/animals", None, "list with real animals"),
    ("pet-records", "05-pet-records.png", "/pets/:id", "user", "a pet with enough weights for the line chart"),
    ("pet-recommend", "06-pet-recommend.png", "/pets/:id", "user",
     "recommendation already run: product cards, 份量 and 份量依據 label, disclaimer visible"),
    ("summaries", "07-summaries.png", "/summaries/:id", "user", "household with ≥ 2 pets, summary generated"),
    ("user-transfers", "08-user-transfers.png", "/transfers", "user", "one pending transfer from the shelter"),
    ("staff-status", "09-staff-status.png", "/staff/status", "staff", "approved partner shelter"),
    ("staff-animals", "10-staff-animals.png", "/staff/animals", "staff",
     "list with the one-click 建立寵物檔案 action visible"),
    ("staff-transfers", "11-staff-transfers.png", "/staff/transfers", "staff", "transfers in more than one status"),
    ("admin-applications", "12-admin-applications.png", "/admin/applications", "admin",
     "at least one pending application (`staff-pending`)"),
    ("admin-stats", "13-admin-stats.png", "/admin/stats", "admin",
     "**stress data** so charts are filled (see Part 2, pass B)"),
    ("admin-sync", "14-admin-sync.png", "/admin/sync", "admin", "sync log with at least one batch"),
    ("pet-assistant", "15-assistant-proposal.png", "/pets/:id", "user",
     "bubble open with one PENDING proposal card (weight + observation), disclaimer visible, steps at ②"),
    ("pet-assistant-done", "16-assistant-confirmed.png", "/pets/:id", "user",
     "the same card after 確認 shows 已寫入; the new record is visible in the list behind"),
]
# 還沒拍的截圖（SHOTS.md 標 ☐）；拍好放進 docs/site-map/img/ 後從這裡移除並重新產生
PENDING_SHOTS = {"15-assistant-proposal.png", "16-assistant-confirmed.png"}
_by_id = {p["id"]: p for p in PAGES}
for _nid, _file, *_ in SHOTS:
    _by_id[_nid]["shot"] = _file

# --------------------------------------------------------------------------------------
# 3. 各角色的主要流程（規格 §2；節點順序就是點擊路徑）
# --------------------------------------------------------------------------------------
WORKFLOWS = [
    dict(key="staff", label="員工流程", role="STAFF",
         path=["staff-status", "staff-animals", "staff-pets", "staff-pet-detail", "staff-transfers"]),
    dict(key="user", label="飼主流程", role="USER",
         path=["user-transfers", "pets", "pet-recommend", "summaries"]),
    dict(key="admin", label="管理者流程", role="ADMIN",
         path=["admin-applications", "admin-products", "admin-sync", "admin-stats"]),
]


# --------------------------------------------------------------------------------------
# 4. 版面：Graphviz dot（固定大小節點）→ 座標
# --------------------------------------------------------------------------------------
def _dot_id(pid):
    return pid.replace("-", "_")


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def dot_source(pdf=False):
    """pdf=True 時加上標籤與顏色（給 sitemap.pdf）；版面（座標）與 pdf=False 相同，因為節點大小固定。"""
    L = ["digraph sitemap {",
         f'  graph [rankdir={RANKDIR}, ordering=out, nodesep=0.16, ranksep={0.4 if RANKDIR == "LR" else 0.5}, pad=0.15];',
         f'  node [shape=box, style="rounded,filled", fixedsize=true, width={NODE_W}, height={NODE_H}, '
         f'fontname="{PDF_FONT}", fontsize=11, penwidth=1.2];',
         '  edge [arrowhead=none, color="#8a93a3", penwidth=1];']
    for p in PAGES:
        fill, line = ROLE_COLORS[p["role"]]
        attrs = [f'fillcolor="{fill}"', f'color="{line}"']
        if pdf:
            mark = " ▣" if p["shot"] else ""
            if p["kind"] == "role":
                attrs = [f'fillcolor="{line}"', f'color="{line}"', 'fontcolor="#ffffff"']
                lbl = f"<<B>{_esc(p['label'])}</B>>"
            else:
                lbl = (f"<<B>{_esc(p['label'])}</B>{mark}<BR/>"
                       f"<FONT POINT-SIZE=\"7\" FACE=\"monospace\">{_esc(p['route'])}</FONT>>")
            attrs.append(f"label={lbl}")
        else:
            attrs.append('label=""')
        L.append(f"  {_dot_id(p['id'])} [{', '.join(attrs)}];")
    for p in PAGES:
        if p["parent"]:
            ports = ' [tailport=e, headport=w]' if RANKDIR == "LR" else ' [tailport=s, headport=n]'
            L.append(f"  {_dot_id(p['parent'])} -> {_dot_id(p['id'])}{ports};")
    if pdf:
        legend = "   ".join(f'<FONT COLOR="{ROLE_COLORS[r][1]}">■ {ROLE_LABEL[r]}</FONT>' for r in ROLE_COLORS)
        L.append(f'  label=<{legend}   ▣ 有截圖>; labelloc=b; fontname="{PDF_FONT}"; fontsize=10;')
    L.append("}")
    return "\n".join(L) + "\n"


def col_width(body):
    r"""估計一欄 forest 樹的寬度（pt）：節點文字放在零寬的 makebox 裡，minipage 要自己留出寬度。
    \small（10pt）下：每層縮排約 17pt（l=12pt 加上連線的位移）、等寬字 0.525em、中日文 1em、粗體英文約 0.65em。"""
    import re
    w = 0.0
    for line in body.splitlines():
        m = re.match(r"( *)\[\{\\makebox\[0pt\]\[l\]\{(.*)\}\}, text=", line)
        if not m:
            continue
        depth = len(m.group(1)) // 2 - 1
        txt = m.group(2)
        tt = sum(len(x) for x in re.findall(r"\\texttt\{([^}]*)\}", txt))
        rest = re.sub(r"\\texttt\{[^}]*\}|\\textbf|\\ |[{}\\]", "", txt).replace("_", "")
        cjk = sum(1 for ch in rest if ord(ch) > 0x2e80)
        latin = len(rest) - cjk
        w = max(w, depth * 17 + 2 + tt * 5.25 + (6.6 if tt else 0) + cjk * 10 + latin * 6.5)
    return w * 1.18 + 4      # 實測比上面的估計寬約 15%


def tree_tex():
    """報告用的頁面樹：仿 Linux `tree` 指令（只顯示路徑最後一段、省略上層目錄），用 LaTeX forest 畫；
    文字與連線的顏色代表可存取的角色（灰＝公開、藍＝飼主、金＝員工、紅＝管理者）。→ sections/sitemap_tree.tex"""
    kids = {}
    for p in PAGES:
        kids.setdefault(p["parent"], []).append(p)
    by_id = {p["id"]: p for p in PAGES}

    def seg(p):
        r = p["route"]
        return "" if r is None or p["kind"] == "tab" else ("/" if r == "/" else r.rstrip("/").split("/")[-1])

    def node(p, ind):
        col = "role" + p["role"].capitalize() if p["role"] != "public" else "rolePublic"
        mark = ""
        if p["kind"] == "role":
            txt = r"\textbf{" + _tex(p["label"]) + "}"
        elif seg(p):
            txt = r"\texttt{" + _tex(seg(p)) + r"}\ \ " + _tex(p["label"]) + mark
        else:
            txt = _tex(p["label"]) + mark
        pad = "  " * ind
        txt = r"\makebox[0pt][l]{" + txt + "}"
        head = f"{pad}[{{{txt}}}, text={col}, edge={{{col}}}"
        cs = kids.get(p["id"], [])
        if not cs:
            return head + "]\n"
        return head + "\n" + "".join(node(c, ind + 1) for c in cs) + pad + "]\n"

    def forest(body):
        return "\\begin{forest}\n  dir tree,\n" + body + "\\end{forest}\n"

    login = by_id["login"]
    roles = {c["role"]: c for c in kids["login"]}
    # 左欄：首頁、公開頁面、登入與飼主；右欄：員工與管理者（接在登入之後）
    # 以 login 的子樹只保留 USER，組成左欄
    def subtree(p, only=None, ind=1):
        cs = [c for c in kids.get(p["id"], []) if only is None or c["id"] in only]
        col = "rolePublic" if p["role"] == "public" else "role" + p["role"].capitalize()
        mark = ""
        txt = (r"\texttt{" + _tex(seg(p)) + r"}\ \ " + _tex(p["label"]) + mark) if seg(p) else _tex(p["label"])
        txt = r"\makebox[0pt][l]{" + txt + "}"
        head = "  " * ind + f"[{{{txt}}}, text={col}, edge={{{col}}}"
        return head + ("\n" + "".join(node(c, ind + 1) for c in cs) + "  " * ind + "]\n" if cs else "]\n")

    # 四欄並排（比兩欄扁）：公開頁面｜飼主｜員工｜管理者；後三欄都接在「登入」之後
    cols = ["  [{\\makebox[0pt][l]{\\texttt{/}\\ \\ 首頁}}, text=rolePublic\n"
            + "".join(node(c, 1) for c in kids["home"] if c["id"] != "login")
            + subtree(login, only=set())
            + "  ]\n"]
    for r in ("USER", "STAFF", "ADMIN"):
        cols.append("  [{\\makebox[0pt][l]{\\texttt{login}\\ \\ 登入（續）}}, text=rolePublic\n"
                    + node(roles[r], 1) + "  ]\n")
    legend = r"\quad".join(r"\textcolor{%s}{$\blacksquare$ %s}" % (("rolePublic" if r == "public" else "role" + r.capitalize()), ROLE_LABEL[r])
                           for r in ROLE_COLORS)
    colors = "".join(f"\\definecolor{{{('rolePublic' if r == 'public' else 'role' + r.capitalize())}}}{{HTML}}{{{c[1][1:].upper()}}}\n"
                     for r, c in ROLE_COLORS.items())
    return ("% 由 report/tools/gen_sitemap.py 自動產生，請勿手動編輯\n" + colors
            + "\\hspace{1.5em}\n".join("\\begin{minipage}[t]{%.1fpt}\\vspace{0pt}\n" % col_width(b) + forest(b)
                                       + "\\end{minipage}" for b in cols) + "\n"
            + "\\gdef\\sitemaplegend{" + legend + "}  % 圖例：放在樹的下方（見 main.tex）\n")


def _tex(s):
    return s.replace("\\", r"\textbackslash{}").replace("_", r"\_").replace("#", r"\#").replace("&", r"\&")


def run_dot(args, src, binary=False):
    env = dict(os.environ, LC_ALL="C", SOURCE_DATE_EPOCH="0")  # SOURCE_DATE_EPOCH：PDF 不含建立時間
    r = subprocess.run(["dot", *args], input=src.encode("utf-8"), capture_output=True, env=env)
    if r.returncode != 0:
        sys.exit(f"dot 失敗：{r.stderr.decode('utf-8', 'replace')}")
    return r.stdout if binary else r.stdout.decode("utf-8")


def layout():
    """→ ({id: (x, y, w, h)} 左上角座標與大小（SVG 單位，y 向下）, (寬, 高))"""
    plain = run_dot(["-Tplain"], dot_source())
    raw = {}
    for line in plain.splitlines():
        t = line.split()
        if t and t[0] == "node":
            raw[t[1]] = tuple(float(v) * UNIT for v in t[2:6])  # cx, cy(向上), w, h
    ids = {_dot_id(p["id"]): p["id"] for p in PAGES}
    assert set(raw) == set(ids), "dot 輸出的節點與 PAGES 不一致"
    top = max(cy + h / 2 for cx, cy, w, h in raw.values())
    left = min(cx - w / 2 for cx, cy, w, h in raw.values())
    right = max(cx + w / 2 for cx, cy, w, h in raw.values())
    bottom = min(cy - h / 2 for cx, cy, w, h in raw.values())
    margin = 28
    boxes = {}
    for d, (cx, cy, w, h) in raw.items():
        boxes[ids[d]] = (round(cx - w / 2 - left + margin, 1), round(top - (cy + h / 2) + margin, 1),
                         round(w, 1), round(h, 1))
    size = (round(right - left + 2 * margin, 1), round(top - bottom + 2 * margin, 1))
    return boxes, size


# --------------------------------------------------------------------------------------
# 5. SVG（本程式自己畫：節點 id 等於 PAGES 的 id）
# --------------------------------------------------------------------------------------
def _n(v):
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def build_svg(boxes, size):
    out = []
    out.append('<g id="ui-edges">')
    for p in PAGES:
        if not p["parent"]:
            continue
        px, py, pw, ph = boxes[p["parent"]]
        cx, cy, cw, ch = boxes[p["id"]]
        if RANKDIR == "LR":  # 父節點右側中點 → 子節點左側中點（折線）
            x1, y1, x2, y2 = px + pw, py + ph / 2, cx, cy + ch / 2
            mid = (x1 + x2) / 2
            d = f"M{_n(x1)} {_n(y1)}H{_n(mid)}V{_n(y2)}H{_n(x2)}" if abs(y1 - y2) > 0.05 else f"M{_n(x1)} {_n(y1)}H{_n(x2)}"
        else:  # 父節點下方中點 → 子節點上方中點
            x1, y1, x2, y2 = px + pw / 2, py + ph, cx + cw / 2, cy
            mid = (y1 + y2) / 2
            d = f"M{_n(x1)} {_n(y1)}V{_n(mid)}H{_n(x2)}V{_n(y2)}" if abs(x1 - x2) > 0.05 else f"M{_n(x1)} {_n(y1)}V{_n(y2)}"
        out.append(f'<path class="edge" data-from="{p["parent"]}" data-to="{p["id"]}" d="{d}"/>')
    out.append("</g>")
    out.append('<g id="ui-flow"></g>')
    out.append('<g id="ui-nodes">')
    for p in PAGES:
        x, y, w, h = boxes[p["id"]]
        cls = f'node r-{p["role"]} k-{p["kind"]}' + (" has-shot" if p["shot"] else "")
        out.append(f'<g id="{p["id"]}" class="{cls}" tabindex="0" role="button" aria-label="{p["label"]}">')
        out.append(f'<rect class="box" x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" rx="9"/>')
        if p["route"] is None:
            out.append(f'<text class="lbl" x="{_n(x + w / 2)}" y="{_n(y + h / 2 + 4.5)}">{p["label"]}</text>')
        else:
            out.append(f'<text class="lbl" x="{_n(x + w / 2)}" y="{_n(y + h / 2 - 3)}">{p["label"]}</text>')
            out.append(f'<text class="rt" x="{_n(x + w / 2)}" y="{_n(y + h / 2 + 13)}">{p["route"]}</text>')
        if p["shot"]:  # 相機小圖示（壓在外框右上角，不與文字重疊）：有截圖
            ix, iy = x + w - 17, y - 8
            out.append(f'<g class="cam" transform="translate({_n(ix)} {_n(iy)})"><title>有截圖</title>'
                       '<rect class="cbg" x="0" y="0" width="22" height="16" rx="5"/>'
                       '<g transform="translate(4 2)"><rect x="0" y="2" width="14" height="10" rx="2"/>'
                       '<rect x="4" y="0" width="6" height="3" rx="1"/><circle class="lens" cx="7" cy="7" r="2.6"/></g></g>')
        out.append("</g>")
    out.append("</g>")
    return "\n".join(out)


# --------------------------------------------------------------------------------------
# 6. 頁尾的官方出處聲明：逐字取自 docs/SPEC.md §10.3
# --------------------------------------------------------------------------------------
def attribution():
    text = SPEC_MD.read_text(encoding="utf-8").replace("\r\n", "\n")
    m = re.search(r"\*\*Attribution line\*\*[^\n]*\n+> ([^\n]+)\n", text)
    if not m:
        sys.exit("docs/SPEC.md §10.3 找不到 Attribution line")
    return m.group(1).strip()


# --------------------------------------------------------------------------------------
# 7. 輸出
# --------------------------------------------------------------------------------------
def shots_list():
    return [dict(id=nid, file=f, route=route, account=acct, state=state) for nid, f, route, acct, state in SHOTS]


def shots_json():
    return json.dumps(shots_list(), ensure_ascii=False, indent=2) + "\n"


def shots_md():
    names = {p["id"]: p["label"] for p in PAGES}
    L = ["# 截圖檢查清單（WP-S 第 2 部分，2026-12-11 已全部完成）", "",
         "> 由 `report/tools/gen_sitemap.py` 產生，請勿手改；要改請改產生器內的 `SHOTS` 再重新執行。", "",
         "要重拍時（約 15 分鐘）：先照 [docs/SITEMAP_SPEC.md](../SITEMAP_SPEC.md) §5 準備好示範資料、啟動後端與前端，"
         "帳號與密碼見 README「示範帳號」。", "",
         "1. Chrome 開 DevTools（F12）→ 裝置工具列 → 尺寸設 **1440 × 900**，DPR 1（DPR 2 會讓 16 張超過 8 MB），淺色主題，語言 `zh-TW`。",
         "2. 照下表登入對應角色、進入該頁並準備好「需要的狀態」；按 DevTools 選單 → *Capture screenshot*。",
         "3. 存成下表的檔名，放進 `docs/site-map/img/`（直接覆蓋）。整頁較長的圖可用 *Capture full size screenshot*，寬度維持 1440 px。不需要重新產生網頁，開啟網頁點節點就會看到。",
         "4. 畫面不可出現真實個資、API 金鑰、token 或檔案路徑（只能用示範帳號與產生的資料）。", "",
         "| 完成 | # | 檔案（`docs/site-map/img/`） | 節點 | 路由 | 帳號 | 需要的狀態 |",
         "|---|---|---|---|---|---|---|"]
    for i, (nid, f, route, acct, state) in enumerate(SHOTS, 1):
        L.append(f"| {'☐' if f in PENDING_SHOTS else '☑'} | {i} | `{f}` | {names[nid]} | `{route}` | {acct or '—'} | {state} |")
    L += ["", "圖 2、3、6 會出現 Royal Canin 產品名稱或圖片；網頁頁尾已放官方出處聲明，不需要在圖上另加。", ""]
    return "\n".join(L)


def build_html(boxes=None, size=None):
    if boxes is None:
        boxes, size = layout()
    pages = []
    for p in PAGES:
        q = dict(p)
        q["box"] = list(boxes[p["id"]])
        q["children"] = [c["id"] for c in PAGES if c["parent"] == p["id"]]
        pages.append(q)
    data = dict(pages=pages, workflows={w["key"]: w for w in WORKFLOWS}, size=list(size),
                roles=ROLE_LABEL, shots=shots_list())
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    tpl = (ASSETS / "template.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    css = (ASSETS / "sitemap.css").read_text(encoding="utf-8").replace("\r\n", "\n")
    js = (ASSETS / "sitemap.js").read_text(encoding="utf-8").replace("\r\n", "\n")
    html = (tpl.replace("/*CSS*/", css).replace("/*JS*/", js).replace("<!--SVG-->", build_svg(boxes, size))
            .replace("/*DATA*/", blob).replace("<!--ATTRIBUTION-->", attribution())
            .replace("__W__", _n(size[0])).replace("__H__", _n(size[1])))
    return html


def build_all():
    boxes, size = layout()
    return {"index.html": build_html(boxes, size), "shots.json": shots_json(), "SHOTS.md": shots_md()}


def build_pdf():
    return run_dot(["-Tpdf"], dot_source(pdf=True), binary=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-pdf", action="store_true", help="不產生 report/report_LaTex/figures/sitemap.pdf")
    ap.add_argument("--out-dir", type=pathlib.Path, default=OUT_DIR)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "img").mkdir(exist_ok=True)
    for name, text in build_all().items():
        (args.out_dir / name).write_bytes(text.encode("utf-8"))
        print(f"  {args.out_dir / name}  {len(text.encode('utf-8')) / 1024:.1f} KB")
    if not args.no_pdf:
        PDF_OUT.write_bytes(build_pdf())
        print(f"  {PDF_OUT}")
        TREE_OUT.write_text(tree_tex(), encoding="utf-8")
        print(f"  {TREE_OUT}")


if __name__ == "__main__":
    main()
