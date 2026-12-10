"""DB Viewer（WP-V）驗收測試，規格 docs/DB_VIEWER_SPEC.md §10。

純 Python 測試一律執行；瀏覽器測試用 Playwright（headless Chromium），沒有安裝就略過。
用法：python -m pytest report/tools/tests -q
"""
import hashlib
import pathlib
import sys

import pytest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import gen_datadict as dd  # noqa: E402
import gen_er as er  # noqa: E402
import gen_viewer as gv  # noqa: E402
from ddl import ROOT, parse  # noqa: E402

OUT = TOOLS / "out"
TABLES = parse()
WORK = ROOT / "report/tools/build/viewer_test"


@pytest.fixture(scope="session")
def built():
    """{'combined': (model, layout, stats, html), 'panels': ...}（一次建置，兩種版面都在同一個 HTML）"""
    model, layouts, stats, html = gv.build(work=WORK)
    return {m: (model, layouts[m], stats[m], html) for m in layouts}


# ---------------------------------------------------------------- 1. 決定性
def test_deterministic():
    a = gv.build(tries=3, work=WORK)[3]
    b = gv.build(tries=3, work=WORK)[3]
    assert a.encode() == b.encode()
    assert "ddl_sha256" in a


# ---------------------------------------------------------------- 2. 模型完整性
def test_every_table_and_fk_mapped(built):
    model = built["combined"][0]
    assert len(model["dictionary"]) == 30 and model["meta"]["fks"] == 51
    reach = {e["table"] for e in model["entities"]} | {r["junction_table"] for r in model["relations"] if r["junction_table"]} \
        | {a["junction_table"] for a in model["attributes"] if a["kind"] == "multivalued"}
    assert reach == set(TABLES)
    owners = {}
    for r in model["relations"]:
        for s in r["fk_slots"]:
            owners.setdefault((s["child_table"], tuple(s["child_cols"])), []).append(r["id"])
    for a in model["attributes"]:
        for s in a["fk_slots"]:
            owners.setdefault((s["child_table"], tuple(s["child_cols"])), []).append(a["id"])
    want = {(t, tuple(f[0])) for t, d in TABLES.items() for f in d["fks"]}
    assert set(owners) == want and all(len(v) == 1 for v in owners.values())


def test_every_column_has_meaning_and_er_counterpart(built):
    model = built["combined"][0]
    for t, d in TABLES.items():
        assert set(dd.COL[t]) == {c["name"] for c in d["cols"]}, t
    attr_rows = set()
    for a in model["attributes"]:
        tbl = a["junction_table"] or (a["entity_id"] or "")[2:]
        if a["kind"] not in ("composite", "derived"):
            attr_rows |= {(tbl, c) for c in a["rows"]}
    fk_rows = {(s["child_table"], c) for r in model["relations"] for s in r["fk_slots"] for c in s["child_cols"]}
    fk_rows |= {(s["child_table"], c) for a in model["attributes"] for s in a["fk_slots"] for c in s["child_cols"]}
    for t, d in TABLES.items():
        for c in d["cols"]:
            assert (t, c["name"]) in attr_rows | fk_rows, f"{t}.{c['name']} 在 ER 圖沒有對應"


# ---------------------------------------------------------------- 3. LaTeX → 純文字
def test_latex_to_text_clean(built):
    model = built["combined"][0]
    for d in model["dictionary"]:
        for c in d["columns"]:
            for s in (c["meaning"], c["domain"]):
                assert "\\" not in s and "$" not in s, (d["table"], c["name"], s)
    assert gv.latex_to_text(r"\{T, F, N\}") == "{T, F, N}"
    assert gv.latex_to_text(r"$\geq 0$；空值") == "≥ 0；空值"


# ---------------------------------------------------------------- 4. 版面
@pytest.mark.parametrize("mode", ["combined", "panels"])
def test_layout_no_overlap(built, mode):
    _, layout, stats, _ = built[mode]
    assert stats["overlaps"] == 0 and stats["outside_bbox"] == 0
    assert stats["nodes"] >= 244
    print(mode, stats)


# ---------------------------------------------------------------- 5. 既有輸出不變
def test_existing_outputs_unchanged():
    assert dd.render(TABLES) == dd.OUT.read_text(encoding="utf-8")
    # 子圖版面使用 gen_er.build 的 dot：節點集合必須一致（layout_panels 內另有檢查）
    model = gv.build_model()
    for fname, ents, rels in er.FIGURES:
        nodes, _ = gv.graph_for(model, ents, rels)
        dot = er.build(TABLES, fname, ents, rels)
        for k in nodes:
            assert f"  {k} [" in dot, (fname, k)


# ================================================================ 瀏覽器測試
playwright_sync = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="session")
def browser():
    try:
        pw = playwright_sync.sync_playwright().start()
        b = pw.chromium.launch()
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"Chromium 無法啟動：{e}")
    yield b
    b.close()
    pw.stop()


@pytest.fixture(scope="session")
def pages(built, tmp_path_factory):
    d = tmp_path_factory.mktemp("viewer")
    p = d / "viewer.html"
    p.write_bytes(built["combined"][3].encode("utf-8"))
    return {"combined": p, "panels": p}  # 同一個檔案；以 #layout= 選版面


def open_page(browser, path, hash_="#mode=split", size=(1600, 900), layout=None):
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=1)
    pg = ctx.new_page()
    pg.errors, pg.requests = [], []
    pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("request", lambda r: pg.requests.append(r.url))
    pg.goto(path.as_uri() + hash_ + (f"&layout={layout}" if layout else ""))
    pg.wait_for_function("window.__viewer && Object.values(__viewer.views).some(v => v.ready)")
    return pg


# ---- 6
@pytest.mark.parametrize("mode", ["combined", "panels"])
def test_loads_clean_no_network(browser, pages, mode):
    pg = open_page(browser, pages[mode], layout=mode)
    assert pg.errors == []
    assert [u for u in pg.requests if not u.startswith(("file:", "data:"))] == []
    assert len(pg.requests) == 1  # 只有頁面本身
    pg.context.close()


# ---- 7
def test_pan_zoom_fit_keys(browser, pages):
    pg = open_page(browser, pages["combined"], "#mode=er")
    st = lambda: pg.evaluate("__viewer.state().er")  # noqa: E731
    box = pg.locator("#pane-er").bounding_box()
    cx, cy = box["x"] + 400, box["y"] + 300
    s0 = st()
    # 以游標為中心縮放：游標下的內容座標不變
    pt0 = ((400 - s0["x"]) / s0["s"], (300 - s0["y"]) / s0["s"])
    pg.mouse.move(cx, cy)
    pg.mouse.wheel(0, -300)
    pg.wait_for_timeout(100)
    s1 = st()
    assert s1["s"] > s0["s"]
    pt1 = ((400 - s1["x"]) / s1["s"], (300 - s1["y"]) / s1["s"])
    assert abs(pt0[0] - pt1[0]) < 2 and abs(pt0[1] - pt1[1]) < 2
    # 縮放上下限
    for _ in range(40):
        pg.mouse.wheel(0, -500)
    pg.wait_for_timeout(100)
    assert abs(st()["s"] - 8) < 1e-6
    for _ in range(80):
        pg.mouse.wheel(0, 500)
    pg.wait_for_timeout(100)
    assert abs(st()["s"] - 0.1) < 1e-6
    # 拖曳平移
    pg.keyboard.press("0")
    a = st()
    pg.mouse.move(cx, cy)
    pg.mouse.down()
    pg.mouse.move(cx + 120, cy + 70, steps=5)
    pg.mouse.up()
    b = st()
    assert abs(b["x"] - a["x"] - 120) < 1 and abs(b["y"] - a["y"] - 70) < 1 and b["s"] == a["s"]
    # 鍵盤與符合畫面
    pg.keyboard.press("+")
    assert abs(st()["s"] - a["s"] * 1.25) < 1e-6
    pg.keyboard.press("-")
    pg.keyboard.press("-")
    assert abs(st()["s"] - a["s"] * 0.8) < 1e-6
    pg.click("#fit")
    f = st()
    assert abs(f["s"] - a["s"]) < 1e-6 and abs(f["x"] - a["x"]) < 1e-3
    pg.keyboard.press("+")
    pg.keyboard.press("0")
    assert abs(st()["s"] - a["s"]) < 1e-6
    pg.context.close()


# ---- 8
def test_modes(browser, pages):
    pg = open_page(browser, pages["combined"])
    vis = lambda: (pg.locator("#pane-er").is_visible(), pg.locator("#pane-dict").is_visible())  # noqa: E731
    assert vis() == (True, True)
    pg.click("#tabs [data-mode=er]")
    assert vis() == (True, False)
    pg.click("#tabs [data-mode=dict]")
    assert vis() == (False, True)
    assert pg.evaluate("__viewer.state().dict.s") > 0
    pg.click("#tabs [data-mode=split]")
    assert vis() == (True, True)
    pg.set_viewport_size({"width": 700, "height": 900})
    a, b = pg.locator("#pane-er").bounding_box(), pg.locator("#pane-dict").bounding_box()
    assert b["y"] >= a["y"] + a["height"] - 1  # 窄螢幕上下疊放
    pg.context.close()


# ---- 9 oracle：全部由 ddl.py ＋ gen_er 常數獨立重算，不使用檢視器自己的對應
AMBIG = {"SUBMITS": "applicant_id", "REVIEWS": "reviewer_id", "INITIATES": "staff_id", "ADOPTS": "adopter_id",
         "FOR_HOUSEHOLD": "owner_id", "CREATES": "requested_by"}
JUNCTION_NO_ATTR = {"FOR_BREED": "product_breed", "CONSIDERS": "recommendation_condition"}
REL = {name: (ends, attr_table, ident) for _, _, rels in er.FIGURES for name, ends, attr_table, ident in rels}
ENT_TABLES = [t for _, ents, _ in er.FIGURES for t in ents if not t.startswith("@")]


def oracle_slots(name):
    """關係擁有的外部鍵：[(子表, 子欄們, 父表, 父欄們)]"""
    ends, attr_table, _ = REL[name]
    parts = {t for t, *_ in ends}
    jt = attr_table or JUNCTION_NO_ATTR.get(name)
    if jt:
        return [(jt, f[0], f[1], f[2]) for f in TABLES[jt]["fks"]]
    out = []
    for a in parts:
        for f in TABLES[a]["fks"]:
            if f[1] in parts and f[1] != a and (name not in AMBIG or f[0] == [AMBIG[name]]):
                out.append((a, f[0], f[1], f[2]))
    if name in AMBIG:
        assert len(out) >= 1
    return out


def oracle_rel_rows(name):
    rows = set()
    for c, cc, p, pc in oracle_slots(name):
        rows |= {f"{c}.{x}" for x in cc} | {f"{p}.{x}" for x in pc}
    ends, attr_table, ident = REL[name]
    if attr_table:
        fkc = {c for cols, *_ in TABLES[attr_table]["fks"] for c in cols}
        rows |= {f"{attr_table}.{c['name']}" for c in TABLES[attr_table]["cols"] if c["name"] not in fkc}
    if ident:
        for t, *_ in ends:
            if t in er.WEAK:
                rows.add(f"{t}.{er.WEAK[t][1]}")
    return rows


def oracle_oracle_sanity():
    covered = {(c, tuple(cc)) for n in REL for c, cc, _, _ in oracle_slots(n)}
    want = {(t, tuple(f[0])) for t, d in TABLES.items() for f in d["fks"]}
    mv = {(jt, tuple(f[0])) for t, lst in er.MULTI.items() for _, jt in lst for f in TABLES[jt]["fks"]}
    return covered | mv == want and not covered & mv


def test_oracle_itself_covers_all_fks():
    assert oracle_oracle_sanity()


HOVER_JS = """(refs) => {
  const out = {};
  for (const r of refs) {
    const g = document.querySelector(`[data-ref="${r}"]`);
    g.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
    out[r] = __viewer.highlighted();
  }
  document.querySelector('#stage-er svg').dispatchEvent(new MouseEvent('mouseleave'));
  return out;
}"""
ROW_JS = """(keys) => {
  const out = {};
  for (const k of keys) {
    const tr = document.getElementById('row:' + k);
    tr.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
    out[k] = __viewer.highlighted();
  }
  return out;
}"""


def expected_for_ref(ref):
    """(rows, cards) 的獨立期望值。"""
    kind, rest = ref.split(":", 1)
    if kind == "e":
        t = rest
        return ({f"{t}.{er.WEAK[t][1]}"} if t in er.WEAK else set()), {t}
    if kind == "r":
        return oracle_rel_rows(rest), set()
    owner, col = rest.split(".", 1)
    if owner in REL:  # 關係屬性 → 交接表的列
        return {f"{REL[owner][1]}.{col}"}, set()
    for t, groups in er.COMPOSITE.items():
        if t == owner and col in groups:
            return {f"{t}.{c}" for c in groups[col]}, set()
    if col in er.DERIVED.get(owner, []):
        return set(), {owner}
    for n, jt in er.MULTI.get(owner, []):
        if n == col:
            return {f"{jt}.{n}"}, {jt}
    return {f"{owner}.{col}"}, set()


def test_hover_oracle_er_to_dictionary(browser, pages):
    pg = open_page(browser, pages["combined"])
    refs = pg.evaluate("[...new Set([...document.querySelectorAll('#stage-er [data-ref]')].map(g => g.dataset.ref))]")
    assert len(refs) == 20 + 185 + 39
    res = pg.evaluate(HOVER_JS, refs)
    for ref in refs:
        rows, cards = expected_for_ref(ref)
        got = res[ref]
        assert set(got["rows"]) == rows, (ref, sorted(got["rows"]), sorted(rows))
        assert set(got["cards"]) == cards | {r.split(".")[0] for r in rows}, (ref, got["cards"])
        assert ref in got["er"]
    # 實體：所有屬性橢圓一併亮起；關係：兩端實體亮起
    assert {"e:pet", "a:pet.pet_name", "a:pet.age"} <= set(res["e:pet"]["er"])
    for name, (ends, *_r) in REL.items():
        assert {f"e:{t}" for t, *_ in ends} <= set(res[f"r:{name}"]["er"]), name
    # 識別關係含弱實體部分鍵
    assert "pet_record.recorded_at" in res["r:LOGS"]["rows"] and "feeding_guide.guide_no" in res["r:GUIDES"]["rows"]
    pg.context.close()


def test_hover_oracle_dictionary_to_er(browser, pages):
    pg = open_page(browser, pages["combined"])
    keys = [f"{t}.{c['name']}" for t, d in TABLES.items() for c in d["cols"]]
    res = pg.evaluate(ROW_JS, keys)
    slots = {(c, tuple(cc)): (n, p, tuple(pc)) for n in REL for c, cc, p, pc in oracle_slots(n)}
    mv = {}
    for t, lst in er.MULTI.items():
        for n, jt in lst:
            for f in TABLES[jt]["fks"]:
                mv[(jt, tuple(f[0]))] = (t, n, f[1], tuple(f[2]))
    for k in keys:
        t, c = k.split(".")
        got = res[k]
        exp_er, exp_rows = set(), {k}
        hit = False
        for (ct, cc), (name, p, pc) in slots.items():
            if ct == t and c in cc:
                hit = True
                exp_er |= {f"r:{name}"} | {f"e:{x}" for x, *_ in REL[name][0]}
                exp_rows |= {f"{p}.{x}" for x in pc}
        for (ct, cc), (ent_t, n, p, pc) in mv.items():
            if ct == t and c in cc:
                hit = True
                exp_er |= {f"a:{ent_t}.{n}", f"e:{ent_t}"}
                exp_rows |= {f"{p}.{x}" for x in pc}
        if not hit:
            fkc = {x for cols, *_ in TABLES[t]["fks"] for x in cols}
            assert c not in fkc
            owner = next((n for n in REL if REL[n][1] == t), None)
            if owner is None:
                owner = next((e for e, lst in er.MULTI.items() for _n, jt in lst if jt == t), t)
            exp_er = {f"a:{owner}.{c}"}
        assert set(got["er"]) == exp_er, (k, got["er"], exp_er)
        assert set(got["rows"]) == exp_rows, (k, got["rows"], exp_rows)
    # 卡片標頭：實體 → 實體；沒有實體的交接表 → 菱形與屬性橢圓
    pg.evaluate("document.querySelector('#card\\\\:pet > header').dispatchEvent(new MouseEvent('mouseover', {bubbles: true}))")
    assert "e:pet" in pg.evaluate("__viewer.highlighted().er") and pg.evaluate("__viewer.highlighted().rows") == []
    pg.evaluate("document.querySelector('#card\\\\:recommendation_item > header').dispatchEvent(new MouseEvent('mouseover', {bubbles: true}))")
    h = pg.evaluate("__viewer.highlighted().er")
    assert "r:RECOMMENDS" in h and "a:RECOMMENDS.daily_grams" in h
    # 限制式／trigger 文字：不亮
    pg.evaluate("document.querySelector('.sub').dispatchEvent(new MouseEvent('mouseover', {bubbles: true}))")
    assert pg.evaluate("__viewer.highlighted()") == {"rows": [], "cards": [], "er": []}
    pg.context.close()


def test_real_mouse_hover(browser, pages):
    """真的把滑鼠移到圖形上（非 dispatch）。"""
    pg = open_page(browser, pages["combined"], "#mode=split")
    pg.evaluate("__viewer.views.er.centerOn(__viewer.layout.nodes.find(n => n.ref === 'e:pet').x, __viewer.layout.nodes.find(n => n.ref === 'e:pet').y, 1.5)")
    pg.mouse.move(2, 2)
    box = pg.locator("#pane-er").bounding_box()
    sx, sy = pg.evaluate("[innerWidth, innerHeight]")
    n = pg.evaluate("__viewer.layout.nodes.find(n => n.ref === 'e:pet')")
    s = pg.evaluate("__viewer.state().er")
    pg.mouse.move(box["x"] + s["x"] + n["x"] * s["s"], box["y"] + s["y"] + n["y"] * s["s"])
    assert pg.evaluate("__viewer.highlighted().cards") == ["pet"]
    pg.mouse.move(box["x"] + 5, box["y"] + 5)
    assert pg.evaluate("__viewer.highlighted().cards") == []
    pg.context.close()


# ---- 10
def test_click_pins_and_pans_other_canvas_hover_does_not(browser, pages):
    pg = open_page(browser, pages["combined"])
    box = pg.locator("#pane-er").bounding_box()
    before = pg.evaluate("__viewer.state()")
    pg.evaluate(HOVER_JS, ["e:product", "r:OWNS"])
    pg.evaluate(ROW_JS, ["pet.owner_id"])
    assert pg.evaluate("__viewer.state()") == before | {"pinned": False} or pg.evaluate("__viewer.state()")["er"] == before["er"]
    st = pg.evaluate("__viewer.state()")
    assert st["er"] == before["er"] and st["dict"] == before["dict"]
    # 在 ER 點實體 → 字典移動並釘選
    pg.evaluate("__viewer.views.er.fit()")
    n = pg.evaluate("__viewer.layout.nodes.find(n => n.ref === 'e:pet')")
    s = pg.evaluate("__viewer.state().er")
    d0 = pg.evaluate("__viewer.state().dict")
    pg.mouse.click(box["x"] + s["x"] + n["x"] * s["s"], box["y"] + s["y"] + n["y"] * s["s"])
    after = pg.evaluate("__viewer.state()")
    assert after["pinned"] and after["dict"] != d0 and after["er"] == s
    assert pg.evaluate("__viewer.highlighted().cards") == ["pet"]
    pg.mouse.move(box["x"] + 3, box["y"] + 3)  # 移開後仍釘選
    assert pg.evaluate("__viewer.highlighted().cards") == ["pet"]
    # 點背景解除
    pg.mouse.click(box["x"] + 3, box["y"] + 3)
    assert not pg.evaluate("__viewer.state().pinned") and pg.evaluate("__viewer.highlighted().cards") == []
    # 在字典點 FK 列 → ER 移動
    pg.evaluate("__viewer.views.er.fit()")
    e0 = pg.evaluate("__viewer.state().er")
    pg.evaluate("document.getElementById('row:pet.owner_id').scrollIntoView()")
    r = pg.evaluate("(() => { const b = document.getElementById('row:pet.owner_id').getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; })()")
    pg.mouse.click(*r)
    assert pg.evaluate("__viewer.state().er") != e0
    assert "r:OWNS" in pg.evaluate("__viewer.highlighted().er")
    pg.context.close()


# ---- 11
def test_search_and_deeplink(browser, pages):
    pg = open_page(browser, pages["combined"])
    for q, card, er_ref in [("product_size", "product_size", "a:product.adult_size"), ("adult_size", None, None),
                            ("PAIRS_WITH", None, "r:PAIRS_WITH"), ("pet", "pet", "e:pet"), ("owner_id", None, "r:OWNS")]:
        pg.fill("#search", q)
        pg.press("#search", "Enter")
        h = pg.evaluate("__viewer.highlighted()")
        assert h["cards"] or h["er"], q
        if card:
            assert card in h["cards"], (q, h)
        if er_ref:
            assert er_ref in h["er"], (q, h)
    pg.fill("#search", "zzzz_none")
    pg.press("#search", "Enter")
    assert "nomatch" in pg.get_attribute("#search", "class")
    pg.context.close()
    pg = open_page(browser, pages["combined"], "#mode=split&focus=pet")
    h = pg.evaluate("__viewer.highlighted()")
    assert "pet" in h["cards"] and "e:pet" in h["er"]
    pg.context.close()
    pg = open_page(browser, pages["combined"], "#mode=dict&focus=pet.owner_id")
    assert pg.evaluate("__viewer.state().mode") == "dict" and "pet.owner_id" in pg.evaluate("__viewer.highlighted().rows")
    pg.context.close()


# ---- 12
def test_screenshots(browser, pages):
    OUT.mkdir(exist_ok=True)
    for mode in ("combined", "panels"):
        sfx = "" if mode == "combined" else "_panels"
        pg = open_page(browser, pages[mode], "#mode=er", size=(1800, 1100), layout=mode)
        pg.screenshot(path=str(OUT / f"er_full{sfx}.png"))
        n = pg.evaluate("__viewer.layout.nodes.find(n => n.ref === 'e:pet' && !n.ext)")
        pg.evaluate("(n) => __viewer.views.er.centerOn(n.x, n.y, 3)", n)
        pg.screenshot(path=str(OUT / f"er_pet_300{sfx}.png"))
        pg.context.close()
    pg = open_page(browser, pages["combined"], "#mode=dict", size=(1800, 1100))
    pg.evaluate("__viewer.views.dict.fit()")
    pg.screenshot(path=str(OUT / "dictionary.png"))
    pg.context.close()
    pg = open_page(browser, pages["combined"], "#mode=split&focus=pet", size=(1800, 1000))
    pg.screenshot(path=str(OUT / "split.png"))
    pg.context.close()
    assert (OUT / "split.png").stat().st_size > 5000


# ---- 分隔線
def test_divider_drag(browser, pages):
    pg = open_page(browser, pages["combined"])
    w0 = pg.locator("#pane-er").bounding_box()["width"]
    d = pg.locator("#divider").bounding_box()
    x, y = d["x"] + d["width"] / 2, d["y"] + 200
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.mouse.move(x + 300, y, steps=6)
    pg.mouse.up()
    w1 = pg.locator("#pane-er").bounding_box()["width"]
    assert w1 > w0 + 250
    pg.mouse.move(2000, 5)
    pg.mouse.move(x + 300, y)
    pg.mouse.dblclick(x + 300, y)
    assert abs(pg.locator("#pane-er").bounding_box()["width"] - w0) < 2
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.mouse.move(5, y, steps=6)
    pg.mouse.up()
    assert pg.locator("#pane-er").bounding_box()["width"] >= 0.14 * 1600  # 下限 15%
    pg.click("#tabs [data-mode=er]")
    assert abs(pg.locator("#pane-er").bounding_box()["width"] - 1600) < 3 and not pg.locator("#divider").is_visible()
    pg.context.close()


# ---- 版面切換（合併圖／分組圖）
def test_layout_switch(browser, pages):
    pg = open_page(browser, pages["combined"], "#mode=split&focus=pet")
    n = lambda: pg.evaluate("__viewer.layout.nodes.length")  # noqa: E731
    assert n() == 244 and pg.evaluate("__viewer.layout.mode") == "combined"
    pg.click("#layouts [data-layout=panels]")
    assert n() == 257 and pg.evaluate("__viewer.layout.mode") == "panels"
    assert "layout=panels" in pg.evaluate("location.hash")
    # 切換後釘選保留，分組圖中的虛線複本一起亮
    h = pg.evaluate("__viewer.highlighted()")
    assert "pet" in h["cards"] and pg.evaluate("document.querySelectorAll('.node.hl[data-ref=\"e:pet\"]').length") >= 2
    pg.click("#layouts [data-layout=combined]")
    assert n() == 244 and pg.errors == []
    pg.click("#tabs [data-mode=dict]")
    assert not pg.locator("#layouts").is_visible()
    pg.context.close()
    pg = open_page(browser, pages["panels"], "#mode=er", layout="panels")
    assert pg.evaluate("__viewer.layout.mode") == "panels"
    pg.context.close()
