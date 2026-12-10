"""頁面樹與可點擊地圖（WP-S 第 1 部分）驗收測試，規格 docs/SITEMAP_SPEC.md §4。

純 Python 測試一律執行；瀏覽器測試用 Playwright（headless Chromium），沒有安裝就略過。
用法：python -m pytest report/tools/tests -q
"""
import json
import pathlib
import re
import struct
import sys
import zlib

import pytest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import gen_sitemap as gs  # noqa: E402

ROOT = gs.ROOT
OUT = TOOLS / "out"
APP_TSX = (ROOT / "frontend/src/App.tsx").read_text(encoding="utf-8")
LAYOUT_TSX = (ROOT / "frontend/src/layouts/AppLayout.tsx").read_text(encoding="utf-8")
SPEC = (ROOT / "docs/SITEMAP_SPEC.md").read_text(encoding="utf-8").replace("\r\n", "\n")
PAGES = {p["id"]: p for p in gs.PAGES}

# 規格 §2 刻意不畫的路由（其餘 App.tsx 路由都必須有節點）
OMITTED = {"register", "account", "admin/accounts", "summaries/:id", "staff/summaries/:id", "*"}


@pytest.fixture(scope="session")
def built():
    return gs.build_all()


# ---------------------------------------------------------------- 路由（App.tsx）
def app_routes():
    """{路由（無開頭斜線，index 為 ''）: 角色}；角色 = 'public' | 'any' | 'USER' | 'STAFF' | 'ADMIN'"""
    out = {}
    for m in re.finditer(r'<Route\s+(?:index|path="([^"]*)")\s+element=\{(.*)\}\s*/>', APP_TSX):
        path, el = m.group(1) or "", m.group(2)
        if el.startswith("guard("):
            g = re.match(r"guard\((\[[^\]]*\]|undefined)", el).group(1)
            roles = re.findall(r'"(\w+)"', g)
            role = "any" if g == "undefined" else (roles[0] if len(roles) == 1 else "multi")
        else:
            role = "public"
        out[path] = role
    return out


def test_app_routes_parsed():
    r = app_routes()
    assert len(r) >= 25 and r[""] == "public" and r["pets/:id"] == "USER" and r["account"] == "any"


def test_every_page_route_exists_with_same_role():
    routes = app_routes()
    for p in gs.PAGES:
        if p["kind"] == "role":
            assert p["route"] is None
            continue
        key = p["route"].lstrip("/")
        assert key in routes, f"{p['id']}：App.tsx 沒有路由 {p['route']}"
        assert routes[key] == p["role"], f"{p['id']}：節點角色 {p['role']}，路由 guard 是 {routes[key]}"
    for nid, _f, route, acct, _s in gs.SHOTS:  # 截圖用路由（如 /summaries/:id）也要存在，且帳號對應角色
        assert route.lstrip("/") in routes, f"截圖 {nid}：{route}"
        want = {None: "public", "user": "USER", "staff": "STAFF", "admin": "ADMIN"}[acct]
        assert routes[route.lstrip("/")] == want


def test_every_app_route_is_a_node_or_declared_omitted():
    drawn = {p["route"].lstrip("/") for p in gs.PAGES if p["route"]}
    for path in app_routes():
        assert path in drawn or path in OMITTED, f"App.tsx 的路由 /{path} 既沒有節點也沒有列入省略清單"
    assert OMITTED - {"*"} <= set(app_routes())  # 省略清單沒有過期項目


def menu_labels():
    return set(re.findall(r'label: "([^"]+)"', LAYOUT_TSX)) | set(re.findall(r">\s*([^<>{}\s][^<>{}]*?)\s*<", LAYOUT_TSX))


def test_menu_labels_and_routes_match_layout():
    labels = menu_labels()
    for p in gs.PAGES:
        if p["kind"] == "page":
            assert p["label"] in labels, f"{p['label']} 不在 AppLayout.tsx 的選單／按鈕文字"
        else:
            assert p["kind"] in ("home", "detail", "tab", "role")
    # 反向：選單上每個 key 都有節點（/admin/accounts 是規格刻意省略的葉節點）
    keys = set(re.findall(r'key: "(/[^"]*)"', LAYOUT_TSX))
    drawn = {p["route"] for p in gs.PAGES if p["route"]}
    assert keys - drawn == {"/admin/accounts"}


# ---------------------------------------------------------------- 樹
def test_pages_form_a_tree():
    ids = [p["id"] for p in gs.PAGES]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[a-z][a-z0-9-]*", i) for i in ids)
    roots = [p for p in gs.PAGES if p["parent"] is None]
    assert [r["id"] for r in roots] == ["home"]
    for p in gs.PAGES:
        seen, cur = set(), p
        while cur["parent"] is not None:
            assert cur["id"] not in seen, f"{p['id']} 有環"
            seen.add(cur["id"])
            assert cur["parent"] in PAGES, f"{cur['id']} 的父節點不存在"
            cur = PAGES[cur["parent"]]
        assert cur["id"] == "home"
    assert 24 <= len(gs.PAGES) <= 27
    shots = [p["shot"] for p in gs.PAGES if p["shot"]]
    assert len(shots) == len(set(shots)) == 14


def test_role_nodes_and_ancestry():
    assert {p["id"] for p in gs.PAGES if p["kind"] == "role"} == {"role-user", "role-staff", "role-admin"}
    for p in gs.PAGES:
        if p["role"] in ("USER", "STAFF", "ADMIN") and p["kind"] != "role":
            chain, cur = [], p
            while cur["parent"]:
                cur = PAGES[cur["parent"]]
                chain.append(cur)
            assert any(c["kind"] == "role" and c["role"] == p["role"] for c in chain), p["id"]
        if p["role"] == "public":
            assert PAGES[p["parent"]]["role"] == "public" if p["parent"] else True


def test_descriptions_are_one_line():
    for p in gs.PAGES:
        assert p["desc"] and "\n" not in p["desc"] and len(p["desc"]) <= 120, p["id"]


# ---------------------------------------------------------------- 流程
def test_workflows():
    want = {
        "staff": ["合作狀態", "本所動物", "寵物檔案", "寵物詳情", "送養移轉"],
        "user": ["領養移轉", "我的寵物", "分頁：飼料推薦", "家戶總結"],
        "admin": ["申請審核", "產品管理", "資料同步", "統計"],
    }
    assert {w["key"] for w in gs.WORKFLOWS} == set(want)
    for w in gs.WORKFLOWS:
        assert [PAGES[i]["label"] for i in w["path"]] == want[w["key"]]
        assert all(PAGES[i]["role"] == w["role"] for i in w["path"])
        assert len(set(w["path"])) == len(w["path"])


# ---------------------------------------------------------------- 截圖清單（規格 §3）
def spec_shot_rows():
    rows = []
    for line in SPEC.splitlines():
        m = re.match(r"\| (\d+) \| `([^`]+)` \| ([^|]+?) \| `([^`]+)` \| ([^|]+?) \| (.+) \|$", line)
        if m:
            rows.append(m.groups())
    return rows


def test_shots_match_spec_table(built):
    rows = spec_shot_rows()
    assert len(rows) == 14
    shots = json.loads(built["shots.json"])
    assert len(shots) == 14
    for (num, file, node, route, acct, state), s in zip(rows, shots):
        assert s["file"] == file and s["route"] == route and s["state"] == state
        assert gs.PAGES[[p["id"] for p in gs.PAGES].index(s["id"])]["label"] == node
        assert s["account"] == (None if acct == "—" else acct)
        assert file.startswith(f"{int(num):02d}-") and PAGES[s["id"]]["shot"] == file
    md = built["SHOTS.md"]
    for (_n, file, node, route, acct, state), _ in zip(rows, shots):
        assert f"`{file}`" in md and state in md and f"`{route}`" in md
    assert set(json.loads(built["shots.json"])[0]) == {"id", "file", "route", "account", "state"}


# ---------------------------------------------------------------- 版面與產生物
def test_layout_no_overlap_and_direction():
    boxes, (W, H) = gs.layout()
    assert set(boxes) == set(PAGES)
    ids = list(boxes)
    for i, a in enumerate(ids):
        ax, ay, aw, ah = boxes[a]
        assert ax >= 0 and ay >= 0 and ax + aw <= W and ay + ah <= H
        for b in ids[i + 1:]:
            bx, by, bw, bh = boxes[b]
            assert ax + aw <= bx + 0.01 or bx + bw <= ax + 0.01 or ay + ah <= by + 0.01 or by + bh <= ay + 0.01, (a, b)
    for p in gs.PAGES:
        if p["parent"]:
            px, py, pw, ph = boxes[p["parent"]]
            cx, cy, cw, ch = boxes[p["id"]]
            assert (cx >= px + pw) if gs.RANKDIR == "LR" else (cy >= py + ph), p["id"]
    assert len({(round(w, 1), round(h, 1)) for _x, _y, w, h in boxes.values()}) == 1  # 固定大小


def test_deterministic(built):
    again = gs.build_all()
    assert again == built
    assert all(isinstance(v, str) and "\r" not in v for v in built.values())
    assert gs.build_pdf() == gs.build_pdf()


def test_committed_outputs_are_up_to_date(built):
    """docs/site-map/ 內已提交的檔案必須等於現在產生的結果（改了 PAGES、模板或 App.tsx 之後要重新執行 gen_sitemap.py）。

    座標由 Graphviz 算，不同版本可能有些微差異，所以 index.html 用「已提交檔案裡的座標」重建後比對，
    只檢查模板、資料、說明文字與繪圖程式是否過期；座標本身另由 test_layout_* 檢查。
    """
    for name in ("shots.json", "SHOTS.md"):
        assert (gs.OUT_DIR / name).read_bytes() == built[name].encode("utf-8"), f"{name} 已過期：請執行 python report/tools/gen_sitemap.py"
    committed = (gs.OUT_DIR / "index.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="ui-data">(.*?)</script>', committed, re.S).group(1).replace("<\\/", "</"))
    boxes = {p["id"]: tuple(p["box"]) for p in data["pages"]}
    assert gs.build_html(boxes, tuple(data["size"])) == committed, "index.html 已過期：請執行 python report/tools/gen_sitemap.py"
    assert (gs.OUT_DIR / "img").is_dir()


def test_pdf_is_a_pdf():
    pdf = gs.build_pdf()
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000


def test_html_self_contained_and_small(built):
    html = built["index.html"]
    assert len(html.encode("utf-8")) <= 300 * 1024
    stripped = html.replace('xmlns="http://www.w3.org/2000/svg"', "")
    assert not re.search(r"(?:src|href)=\"(?:https?:)?//", stripped)
    assert "@import" not in html and "url(http" not in html and "<link" not in html
    assert "<script src" not in html
    for pid in PAGES:  # 節點 id 等於 PAGES id
        assert f'<g id="{pid}" class="node ' in html


def test_footer_has_attribution_verbatim(built):
    html = built["index.html"]
    line = gs.attribution()
    assert line.startswith("本簡報/影片所使用之產品名稱與圖片") and line.endswith("展示之用途。")
    spec_text = (ROOT / "docs/SPEC.md").read_text(encoding="utf-8")
    assert "> " + line in spec_text  # 逐字出自 SPEC §10.3
    assert f'<p id="ui-attr">{line}</p>' in html
    assert "畫面為展示用假資料" in html


# ================================================================ 瀏覽器測試
playwright_sync = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")  # module：測試結束就關閉，才不會和 test_gen_viewer.py 的 sync Playwright 衝突
def browser():
    try:
        pw = playwright_sync.sync_playwright().start()
        b = pw.chromium.launch()
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"Chromium 無法啟動：{e}")
    yield b
    b.close()
    pw.stop()


def _png(color):
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(color) * 16 for _ in range(10))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 10, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture(scope="session")
def site_empty(built, tmp_path_factory):
    d = tmp_path_factory.mktemp("site_empty")
    (d / "img").mkdir()
    (d / "index.html").write_bytes(built["index.html"].encode("utf-8"))
    return d / "index.html"


@pytest.fixture(scope="session")
def site_with_images(built, tmp_path_factory):
    d = tmp_path_factory.mktemp("site_img")
    (d / "img").mkdir()
    for s in gs.shots_list():
        (d / "img" / s["file"]).write_bytes(_png((60, 120, 200)))
    (d / "index.html").write_bytes(built["index.html"].encode("utf-8"))
    return d / "index.html"


def open_page(browser, path, hash_="", size=(1440, 900), scheme="light"):
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=1, color_scheme=scheme)
    pg = ctx.new_page()
    pg.errors, pg.requests = [], []
    pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("request", lambda r: pg.requests.append(r.url))
    pg.goto(path.as_uri() + hash_)
    pg.wait_for_function("window.__sitemap && document.querySelectorAll('#ui-nodes .node').length > 0")
    return pg


def non_image_errors(pg):
    """img/ 是空的時候，點到有截圖的節點會有「找不到檔案」的資源錯誤（預期中、由頁面轉成占位框）；其他錯誤都不允許。"""
    return [e for e in pg.errors if "Failed to load resource" not in e]


def title(pg):
    return pg.locator("#ui-title").inner_text()


def wf_ids(pg):
    return pg.evaluate("[...document.querySelectorAll('.node.wf')].sort((a,b)=>a.dataset.step-b.dataset.step).map(n=>n.id)")


def dim_ids(pg):
    return set(pg.evaluate("[...document.querySelectorAll('.node.dim')].map(n=>n.id)"))


# ---- 5.1 載入乾淨、沒有網路請求
def test_loads_clean_no_network(browser, site_empty):
    pg = open_page(browser, site_empty)
    assert pg.errors == []
    assert [u for u in pg.requests if not u.startswith(("file:", "data:"))] == []
    assert len(pg.requests) == 1  # 只有頁面本身
    assert pg.locator("#ui-empty").is_visible() and not pg.locator("#ui-detail").is_visible()
    pg.context.close()


# ---- 5.2 沒有任何截圖時每個節點都能點、面板與占位框正確
def test_every_node_clickable_without_images(browser, site_empty):
    pg = open_page(browser, site_empty)
    for p in gs.PAGES:
        pg.locator(f"#{p['id']}").click()
        assert title(pg) == p["label"]
        assert pg.evaluate("location.hash") == f"#page={p['id']}"
        assert pg.locator("#ui-desc").inner_text() == p["desc"]
        assert pg.locator("#ui-route").inner_text() == (p["route"] or "登入後依角色顯示")
        assert pg.locator("#ui-role").inner_text() == gs.ROLE_LABEL[p["role"]]
        if p["shot"]:
            pg.wait_for_selector("#ui-ph", state="visible")
            assert pg.locator("#ui-phfile").inner_text() == "img/" + p["shot"]
            assert pg.locator("#ui-shotbox").is_visible() and not pg.locator("#ui-img").is_visible()
        else:
            assert not pg.locator("#ui-shotbox").is_visible()
        assert pg.evaluate("__sitemap.state().sel") == p["id"]
    assert non_image_errors(pg) == []
    assert [u for u in pg.requests if not u.startswith(("file:", "data:"))] == []
    pg.context.close()


# ---- 5.3 網址 hash 深連結
def test_hash_deep_link(browser, site_empty):
    pg = open_page(browser, site_empty, "#page=pet-recommend")
    assert title(pg) == "分頁：飼料推薦" and pg.locator("#ui-detail").is_visible()
    assert pg.evaluate("document.querySelector('#pet-recommend').classList.contains('sel')")
    pg.evaluate("location.hash = '#page=admin-stats&flow=admin'")
    pg.wait_for_function("document.querySelector('#ui-title').textContent === '統計'")
    assert wf_ids(pg) == ["admin-applications", "admin-products", "admin-sync", "admin-stats"]
    assert "第 4／4 步" in pg.locator("#ui-flowlabel").inner_text()
    pg.evaluate("location.hash = '#page=nope&flow=nope'")
    pg.wait_for_function("document.querySelector('#ui-detail').hidden")
    assert wf_ids(pg) == []
    assert pg.locator("#ui-empty").is_visible()
    pg.context.close()


# ---- 5.4 角色篩選：只標示該角色的節點
def test_role_chips_dim_other_roles(browser, site_empty):
    pg = open_page(browser, site_empty)
    assert dim_ids(pg) == set()
    for chip in ("public", "USER", "STAFF", "ADMIN"):
        pg.click(f"[data-chip={chip}]")
        assert dim_ids(pg) == {p["id"] for p in gs.PAGES if p["role"] != chip}, chip
        assert pg.evaluate(f"document.querySelector('[data-chip={chip}]').getAttribute('aria-pressed')") == "true"
        # 連到變暗節點的邊也變暗
        n_dim_edges = pg.evaluate("document.querySelectorAll('.edge.dim').length")
        assert n_dim_edges > 0
    pg.click("[data-chip=all]")
    assert dim_ids(pg) == set() and pg.evaluate("document.querySelectorAll('.edge.dim').length") == 0
    pg.context.close()


# ---- 5.5 流程：恰好標示該流程的節點、依序編號；上一步／下一步與方向鍵；Esc 清除
@pytest.mark.parametrize("key", [w["key"] for w in gs.WORKFLOWS])
def test_workflow_highlight_and_steps(browser, site_empty, key):
    w = next(w for w in gs.WORKFLOWS if w["key"] == key)
    pg = open_page(browser, site_empty)
    pg.click(f"[data-flow={key}]")
    assert wf_ids(pg) == w["path"]
    assert pg.evaluate("[...document.querySelectorAll('.node.wf')].map(n=>+n.dataset.step).sort((a,b)=>a-b)") == list(range(1, len(w["path"]) + 1))
    assert pg.evaluate("document.querySelectorAll('.badge').length") == len(w["path"])
    assert dim_ids(pg) == set(PAGES) - set(w["path"])
    assert title(pg) == PAGES[w["path"][0]]["label"]
    assert pg.locator("#ui-prev").is_disabled() and pg.locator("#ui-next").is_enabled()
    for lab in [PAGES[i]["label"] for i in w["path"][1:]]:  # 下一步
        pg.click("#ui-next")
        assert title(pg) == lab
    assert pg.locator("#ui-next").is_disabled()
    for lab in [PAGES[i]["label"] for i in reversed(w["path"][:-1])]:  # 上一步
        pg.click("#ui-prev")
        assert title(pg) == lab
    assert pg.locator("#ui-prev").is_disabled()
    pg.keyboard.press("ArrowRight")  # 方向鍵
    assert title(pg) == PAGES[w["path"][1]]["label"]
    pg.keyboard.press("ArrowDown")
    assert title(pg) == PAGES[w["path"][2]]["label"] if len(w["path"]) > 2 else True
    pg.keyboard.press("ArrowLeft")
    pg.keyboard.press("ArrowUp")
    assert title(pg) == PAGES[w["path"][0]]["label"]
    assert f"flow={key}" in pg.evaluate("location.hash")
    pg.keyboard.press("Escape")  # Esc 清除標示
    assert wf_ids(pg) == [] and dim_ids(pg) == set() and not pg.locator("#ui-flowbar").is_visible()
    assert "flow=" not in pg.evaluate("location.hash")
    pg.click(f"[data-flow={key}]")  # 再按一次同一個按鈕也會取消
    pg.click(f"[data-flow={key}]")
    assert wf_ids(pg) == []
    assert non_image_errors(pg) == []
    pg.context.close()


def test_workflow_and_chip_are_exclusive(browser, site_empty):
    pg = open_page(browser, site_empty)
    pg.click("[data-chip=STAFF]")
    pg.click("[data-flow=user]")
    assert dim_ids(pg) == set(PAGES) - set(gs.WORKFLOWS[1]["path"])
    pg.click("[data-chip=ADMIN]")
    assert wf_ids(pg) == [] and dim_ids(pg) == {p["id"] for p in gs.PAGES if p["role"] != "ADMIN"}
    pg.context.close()


# ---- 5.6 縮放與平移
def test_pan_zoom_fit_keys(browser, site_empty):
    pg = open_page(browser, site_empty)
    st = lambda: pg.evaluate("__sitemap.state()")  # noqa: E731
    box = pg.locator("#ui-tree").bounding_box()
    s0 = st()
    assert s0["fitted"] and 0.1 <= s0["s"] <= 1.5
    # 全部節點在 fit 之後都在視窗內
    tree = box
    for p in gs.PAGES:
        nb = pg.locator(f"#{p['id']} .box").bounding_box()
        assert nb["x"] >= tree["x"] - 1 and nb["x"] + nb["width"] <= tree["x"] + tree["width"] + 1
        assert nb["y"] >= tree["y"] - 1 and nb["y"] + nb["height"] <= tree["y"] + tree["height"] + 1
    cx, cy = box["x"] + 400, box["y"] + 300
    pt0 = ((400 - s0["x"]) / s0["s"], (300 - s0["y"]) / s0["s"])
    pg.mouse.move(cx, cy)
    pg.mouse.wheel(0, -300)  # 以游標為中心縮放
    pg.wait_for_timeout(100)
    s1 = st()
    assert s1["s"] > s0["s"] and not s1["fitted"]
    pt1 = ((400 - s1["x"]) / s1["s"], (300 - s1["y"]) / s1["s"])
    assert abs(pt0[0] - pt1[0]) < 2 and abs(pt0[1] - pt1[1]) < 2
    for _ in range(40):
        pg.mouse.wheel(0, -500)
    pg.wait_for_timeout(100)
    assert abs(st()["s"] - 8) < 1e-6
    for _ in range(80):
        pg.mouse.wheel(0, 500)
    pg.wait_for_timeout(100)
    assert abs(st()["s"] - 0.1) < 1e-6
    pg.keyboard.press("0")
    a = st()
    assert a["fitted"] and abs(a["s"] - s0["s"]) < 1e-6
    # 拖曳背景平移
    sx, sy = box["x"] + 30, box["y"] + box["height"] - 150
    pg.mouse.move(sx, sy)
    pg.mouse.down()
    pg.mouse.move(sx + 120, sy - 70, steps=5)
    pg.mouse.up()
    b = st()
    assert abs(b["x"] - a["x"] - 120) < 1 and abs(b["y"] - a["y"] + 70) < 1 and b["s"] == a["s"]
    assert pg.evaluate("__sitemap.state().sel") is None  # 拖曳不會選到節點
    # 鍵盤與按鈕
    pg.keyboard.press("+")
    assert abs(st()["s"] - a["s"] * 1.25) < 1e-6
    pg.keyboard.press("-")
    pg.keyboard.press("-")
    assert abs(st()["s"] - a["s"] * 0.8) < 1e-6
    pg.click("#ui-zoomin")
    assert abs(st()["s"] - a["s"] * 0.8 * 1.25) < 1e-6
    pg.click("#ui-zoomout")
    assert abs(st()["s"] - a["s"] * 0.8) < 1e-6
    pg.click("#ui-fit")
    f = st()
    assert f["fitted"] and abs(f["s"] - a["s"]) < 1e-6 and abs(f["x"] - a["x"]) < 1e-3
    # 拖曳起點在節點上：只平移、不選取
    nb = pg.locator("#home .box").bounding_box()
    pg.mouse.move(nb["x"] + 20, nb["y"] + 20)
    pg.mouse.down()
    pg.mouse.move(nb["x"] + 80, nb["y"] + 60, steps=4)
    pg.mouse.up()
    assert pg.evaluate("__sitemap.state().sel") is None
    pg.context.close()


# ---- 固定大小節點的前提：文字放得進方框（不論哪種 CJK 字型）
def test_node_text_fits_boxes(browser, site_empty):
    pg = open_page(browser, site_empty)
    bad = pg.evaluate("""() => [...document.querySelectorAll('#ui-nodes .node')].flatMap(n => {
        const r = n.querySelector('.box').getBBox();
        return [...n.querySelectorAll('text.lbl,text.rt')].map(t => [n.id, t.getBBox()]).filter(([id, b]) =>
          b.x < r.x + 3 || b.x + b.width > r.x + r.width - 3).map(([id, b]) => id + ':' + Math.round(b.width) + '/' + Math.round(r.width));
    })""")
    assert bad == []
    pg.context.close()


# ---- 頁尾
def test_footer_text_in_page(browser, site_empty):
    pg = open_page(browser, site_empty)
    foot = pg.locator("#ui-foot").inner_text()
    assert gs.attribution() in foot and "畫面為展示用假資料" in foot
    assert pg.locator("#ui-foot").is_visible()
    pg.context.close()


# ---- 有截圖時：圖會顯示（naturalWidth > 0）、占位框消失
def test_images_load_when_present(browser, site_with_images):
    pg = open_page(browser, site_with_images)
    for s in gs.shots_list():
        pg.locator(f"#{s['id']}").click()
        pg.wait_for_function("document.querySelector('#ui-img').complete && document.querySelector('#ui-img').naturalWidth > 0")
        assert pg.locator("#ui-img").is_visible() and not pg.locator("#ui-ph").is_visible()
        assert pg.evaluate("document.querySelector('#ui-img').getAttribute('src')") == "img/" + s["file"]
    assert pg.errors == []
    pg.context.close()


# ---- 版面：深色主題、窄螢幕
def test_dark_theme(browser, site_empty):
    light = open_page(browser, site_empty, scheme="light")
    dark = open_page(browser, site_empty, scheme="dark")
    bg = lambda pg: pg.evaluate("getComputedStyle(document.body).backgroundColor")  # noqa: E731
    assert bg(light) == "rgb(244, 245, 248)" and bg(dark) == "rgb(17, 21, 28)"
    fg = lambda pg: pg.evaluate("getComputedStyle(document.querySelector('#home .lbl')).fill")  # noqa: E731
    assert fg(light) != fg(dark)
    light.context.close()
    dark.context.close()


def test_narrow_layout(browser, site_empty):
    pg = open_page(browser, site_empty, "#page=pets", size=(390, 800))
    tree, panel = pg.locator("#ui-tree").bounding_box(), pg.locator("#ui-panel").bounding_box()
    assert panel["y"] >= tree["y"] + tree["height"] - 1  # 上面是樹、下面是面板
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    assert title(pg) == "我的寵物"
    pg.locator("#ui-detail").scroll_into_view_if_needed()
    assert pg.locator("#ui-detail").is_visible()
    pg.context.close()


# ---- 中間分隔線：可左右拖曳，調整右側截圖面板寬度
def test_splitter_resizes_panel(browser, site_empty):
    pg = open_page(browser, site_empty)
    width = lambda sel: pg.locator(sel).bounding_box()["width"]  # noqa: E731
    w0 = width("#ui-panel")
    assert abs(w0 - 380) < 2
    sp = pg.locator("#ui-split").bounding_box()
    x, y = sp["x"] + sp["width"] / 2, sp["y"] + sp["height"] / 2
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.mouse.move(x - 200, y, steps=5)  # 往左拖：面板變寬
    pg.mouse.up()
    assert abs(width("#ui-panel") - (w0 + 200)) < 3
    assert pg.evaluate("__sitemap.state().fitted")  # 樹仍維持「符合畫面」
    pg.locator("#ui-split").focus()
    pg.keyboard.press("ArrowRight")  # 往右：面板變窄 20px；且不能觸發流程換頁
    assert abs(width("#ui-panel") - (w0 + 180)) < 3
    pg.locator("#ui-split").dblclick()  # 雙擊還原
    assert abs(width("#ui-panel") - 380) < 2
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.mouse.move(5, y, steps=5)  # 拖過頭：左邊的樹至少保留 240px
    pg.mouse.up()
    assert width("#ui-tree") >= 239
    assert non_image_errors(pg) == []
    pg.context.close()


# ---- 6. 給人工檢查的截圖
def test_save_review_screenshots(browser, site_empty):
    OUT.mkdir(parents=True, exist_ok=True)
    pg = open_page(browser, site_empty)
    pg.screenshot(path=str(OUT / "sitemap_tree.png"))
    pg.locator("#pet-recommend").click()
    pg.wait_for_selector("#ui-ph", state="visible")
    pg.screenshot(path=str(OUT / "sitemap_panel_placeholder.png"))
    pg.click("[data-flow=staff]")
    pg.click("#ui-next")
    pg.screenshot(path=str(OUT / "sitemap_workflow_staff.png"))
    pg.context.close()
    pg = open_page(browser, site_empty, "#page=admin-stats&flow=admin", size=(390, 844))
    pg.screenshot(path=str(OUT / "sitemap_mobile.png"), full_page=True)
    pg.context.close()
    for n in ("sitemap_tree", "sitemap_panel_placeholder", "sitemap_workflow_staff", "sitemap_mobile"):
        assert (OUT / f"{n}.png").stat().st_size > 5000
