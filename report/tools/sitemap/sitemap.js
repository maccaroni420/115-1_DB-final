(() => {
  "use strict";
  const DATA = JSON.parse(document.getElementById("ui-data").textContent);
  const $ = (id) => document.getElementById(id);
  const pages = new Map(DATA.pages.map((p) => [p.id, p]));
  const KIND_LABEL = { home: "首頁", page: "頁面", detail: "詳情頁", tab: "詳情頁的分頁", role: "角色" };
  const ROLE_LABEL = DATA.roles;
  const pane = $("ui-tree"), svg = $("ui-svg"), vp = $("ui-viewport");
  const nodeEl = new Map([...document.querySelectorAll("#ui-nodes .node")].map((n) => [n.id, n]));
  const edgeEls = [...document.querySelectorAll("#ui-edges .edge")];
  const flowLayer = $("ui-flow");
  const MIN_S = 0.1, MAX_S = 8;

  const view = { x: 0, y: 0, s: 1, fitted: true };
  const st = { sel: null, flow: null, chip: "all" };
  const clamp = (v) => Math.min(MAX_S, Math.max(MIN_S, v));

  /* ---------------- 平移／縮放 ---------------- */
  function apply() {
    vp.setAttribute("transform", `translate(${view.x} ${view.y}) scale(${view.s})`);
  }
  function fit() {
    const r = pane.getBoundingClientRect();
    const [W, H] = DATA.size;
    const pad = 12;
    const s = clamp(Math.min((r.width - 2 * pad) / W, (r.height - 2 * pad) / H, 1.5));
    view.s = s;
    view.x = (r.width - W * s) / 2;
    view.y = (r.height - H * s) / 2;
    view.fitted = true;
    apply();
  }
  function zoomAt(factor, cx, cy) {
    const s2 = clamp(view.s * factor);
    const k = s2 / view.s;
    view.x = cx - (cx - view.x) * k;
    view.y = cy - (cy - view.y) * k;
    view.s = s2;
    view.fitted = false;
    apply();
  }
  const paneCenter = () => { const r = pane.getBoundingClientRect(); return [r.width / 2, r.height / 2]; };

  pane.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = pane.getBoundingClientRect();
    zoomAt(Math.exp(-e.deltaY * 0.002), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });

  let drag = null, dragMoved = false;
  pane.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest("button")) return;
    drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y };
    dragMoved = false;
  });
  window.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!dragMoved && Math.hypot(dx, dy) < 4) return;
    dragMoved = true;
    pane.classList.add("grabbing");
    view.x = drag.vx + dx;
    view.y = drag.vy + dy;
    view.fitted = false;
    apply();
  });
  window.addEventListener("pointerup", () => { drag = null; pane.classList.remove("grabbing"); });
  pane.addEventListener("click", (e) => {
    if (dragMoved) { dragMoved = false; e.stopPropagation(); return; }
    const n = e.target.closest(".node");
    if (n) select(n.id);
  }, true);
  window.addEventListener("resize", () => { if (view.fitted) fit(); });

  /* ---------------- 中間分隔線：左右拖曳調整面板寬度 ---------------- */
  const main = document.querySelector("main"), split = $("ui-split");
  const PANEL_DEFAULT = 380, PANEL_MIN = 280, TREE_MIN = 240, SPLIT_W = 8, KEY = "sitemap.panelW";
  let panelW = PANEL_DEFAULT;
  const panelMax = () => Math.max(PANEL_MIN, main.getBoundingClientRect().width - SPLIT_W - TREE_MIN);
  function setPanelW(w, save) {
    panelW = Math.round(Math.min(panelMax(), Math.max(PANEL_MIN, w)));
    main.style.setProperty("--panel-w", panelW + "px");
    split.setAttribute("aria-valuemin", String(PANEL_MIN));
    split.setAttribute("aria-valuemax", String(Math.round(panelMax())));
    split.setAttribute("aria-valuenow", String(panelW));
    if (view.fitted) fit();
    if (save) { try { localStorage.setItem(KEY, String(panelW)); } catch (_) { /* 無痕模式等：不記住也沒關係 */ } }
  }
  let splitDrag = null;
  split.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    splitDrag = { x: e.clientX, w: panelW };
    split.setPointerCapture(e.pointerId);
    split.classList.add("dragging");
    document.body.classList.add("resizing");
    e.preventDefault();
  });
  split.addEventListener("pointermove", (e) => {
    if (splitDrag) setPanelW(splitDrag.w - (e.clientX - splitDrag.x), false); // 往左拖＝面板變寬
  });
  const endSplit = () => {
    if (!splitDrag) return;
    splitDrag = null;
    split.classList.remove("dragging");
    document.body.classList.remove("resizing");
    setPanelW(panelW, true);
  };
  split.addEventListener("pointerup", endSplit);
  split.addEventListener("pointercancel", endSplit);
  split.addEventListener("dblclick", () => setPanelW(PANEL_DEFAULT, true));
  split.addEventListener("keydown", (e) => {
    const big = e.shiftKey ? 80 : 20;
    let w = null;
    if (e.key === "ArrowLeft") w = panelW + big;
    else if (e.key === "ArrowRight") w = panelW - big;
    else if (e.key === "Home") w = PANEL_DEFAULT;
    if (w === null) return;
    e.preventDefault();
    e.stopPropagation(); // 不要觸發流程的方向鍵換頁
    setPanelW(w, true);
  });
  window.addEventListener("resize", () => setPanelW(panelW, false)); // 視窗縮小時把面板寬度限制在允許範圍內
  try { const saved = Number(localStorage.getItem(KEY)); if (saved) panelW = saved; } catch (_) { /* 同上 */ }

  $("ui-fit").addEventListener("click", fit);
  $("ui-zoomin").addEventListener("click", () => zoomAt(1.25, ...paneCenter()));
  $("ui-zoomout").addEventListener("click", () => zoomAt(0.8, ...paneCenter()));

  /* ---------------- 狀態 → 畫面 ---------------- */
  function pathOf(key) { return key ? DATA.workflows[key].path : null; }

  function drawFlow() {
    flowLayer.replaceChildren();
    document.querySelectorAll(".badge").forEach((b) => b.remove());
    const path = pathOf(st.flow);
    if (!path) return;
    const NS = "http://www.w3.org/2000/svg";
    const clip = (p, q) => { // 從 p 的中心朝 q 的方向，在 p 的外框上的交點
      const [x, y, w, h] = p.box, cx = x + w / 2, cy = y + h / 2;
      const [qx, qy, qw, qh] = q.box, dx = qx + qw / 2 - cx, dy = qy + qh / 2 - cy;
      const t = Math.min(dx ? (w / 2) / Math.abs(dx) : Infinity, dy ? (h / 2) / Math.abs(dy) : Infinity);
      return [cx + dx * t, cy + dy * t];
    };
    for (let i = 0; i < path.length - 1; i++) {
      const a = pages.get(path[i]), b = pages.get(path[i + 1]);
      const [x1, y1] = clip(a, b), [x2, y2] = clip(b, a);
      const l = document.createElementNS(NS, "path");
      l.setAttribute("class", "flowline");
      l.setAttribute("d", `M${x1} ${y1}L${x2} ${y2}`);
      flowLayer.appendChild(l);
    }
    path.forEach((id, i) => {
      const p = pages.get(id), g = document.createElementNS(NS, "g");
      g.setAttribute("class", "badge");
      g.innerHTML = `<circle cx="${p.box[0] + 3}" cy="${p.box[1] + 3}" r="11"/><text x="${p.box[0] + 3}" y="${p.box[1] + 7.5}">${i + 1}</text>`;
      nodeEl.get(id).appendChild(g);
      nodeEl.get(id).dataset.step = String(i + 1);
    });
  }

  function render() {
    const path = pathOf(st.flow), onPath = path ? new Set(path) : null;
    const dim = new Set();
    nodeEl.forEach((el, id) => {
      const p = pages.get(id);
      const d = (st.chip !== "all" && p.role !== st.chip) || (onPath && !onPath.has(id));
      if (d) dim.add(id);
      el.classList.toggle("dim", !!d);
      el.classList.toggle("wf", !!(onPath && onPath.has(id)));
      el.classList.toggle("sel", id === st.sel);
      el.setAttribute("aria-pressed", id === st.sel ? "true" : "false");
      if (!(onPath && onPath.has(id))) delete el.dataset.step;
    });
    edgeEls.forEach((e) => e.classList.toggle("dim", dim.has(e.dataset.from) || dim.has(e.dataset.to)));
    drawFlow();
    document.querySelectorAll("[data-chip]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.chip === st.chip)));
    document.querySelectorAll("[data-flow]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.flow === st.flow)));
    renderFlowBar();
    renderPanel();
    writeHash();
  }

  function renderFlowBar() {
    const bar = $("ui-flowbar");
    const path = pathOf(st.flow);
    bar.hidden = !path;
    if (!path) return;
    const i = path.indexOf(st.sel);
    $("ui-flowlabel").textContent = `${DATA.workflows[st.flow].label}・` + (i < 0 ? `共 ${path.length} 步` : `第 ${i + 1}／${path.length} 步`);
    $("ui-prev").disabled = i <= 0;
    $("ui-next").disabled = i >= path.length - 1;
  }

  function renderPanel() {
    const p = pages.get(st.sel);
    $("ui-empty").hidden = !!p;
    $("ui-detail").hidden = !p;
    if (!p) return;
    const tag = $("ui-role");
    tag.textContent = ROLE_LABEL[p.role];
    tag.className = "role-tag r-" + p.role;
    $("ui-kind").textContent = KIND_LABEL[p.kind];
    $("ui-title").textContent = p.label;
    $("ui-route").textContent = p.route || "登入後依角色顯示";
    $("ui-desc").textContent = p.desc;
    const box = $("ui-shotbox"), img = $("ui-img"), ph = $("ui-ph");
    box.hidden = !p.shot;
    if (!p.shot) { img.removeAttribute("src"); return; }
    $("ui-phfile").textContent = "img/" + p.shot;
    ph.hidden = true;
    img.hidden = false;
    img.alt = p.label + " 的畫面";
    img.onerror = () => { img.hidden = true; ph.hidden = false; };
    img.onload = () => { img.hidden = false; ph.hidden = true; };
    $("ui-shotlink").href = "img/" + p.shot;
    if (img.getAttribute("src") !== "img/" + p.shot) img.src = "img/" + p.shot;
    else if (img.complete && !img.naturalWidth) img.onerror();
  }

  /* ---------------- 動作 ---------------- */
  function select(id) {
    if (!pages.has(id)) return;
    st.sel = id;
    render();
  }
  function setChip(c) { st.chip = c; st.flow = null; render(); }
  function setFlow(key) {
    if (st.flow === key) { st.flow = null; render(); return; }
    st.flow = key; st.chip = "all";
    st.sel = DATA.workflows[key].path[0];
    render();
  }
  function step(d) {
    const path = pathOf(st.flow);
    if (!path) return;
    const i = path.indexOf(st.sel);
    const j = i < 0 ? 0 : i + d;
    if (j < 0 || j >= path.length) return;
    select(path[j]);
  }
  function clearAll() { st.flow = null; st.chip = "all"; render(); }

  document.querySelectorAll("[data-chip]").forEach((b) => b.addEventListener("click", () => setChip(b.dataset.chip)));
  document.querySelectorAll("[data-flow]").forEach((b) => b.addEventListener("click", () => setFlow(b.dataset.flow)));
  $("ui-prev").addEventListener("click", () => step(-1));
  $("ui-next").addEventListener("click", () => step(1));

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Escape") { clearAll(); return; }
    if (e.key === "+" || e.key === "=") { zoomAt(1.25, ...paneCenter()); return; }
    if (e.key === "-" || e.key === "_") { zoomAt(0.8, ...paneCenter()); return; }
    if (e.key === "0") { fit(); return; }
    if (st.flow && (e.key === "ArrowRight" || e.key === "ArrowDown")) { e.preventDefault(); step(1); }
    else if (st.flow && (e.key === "ArrowLeft" || e.key === "ArrowUp")) { e.preventDefault(); step(-1); }
    else if (e.key === "Enter" && e.target.classList && e.target.classList.contains("node")) select(e.target.id);
  });

  /* ---------------- 網址 hash：#page=pet-recommend&flow=user ---------------- */
  function writeHash() {
    const q = [];
    if (st.sel) q.push("page=" + st.sel);
    if (st.flow) q.push("flow=" + st.flow);
    const h = q.length ? "#" + q.join("&") : "";
    if (location.hash !== h && !(h === "" && location.hash === "")) {
      history.replaceState(null, "", location.pathname + location.search + h);
    }
  }
  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    const pg = q.get("page"), fl = q.get("flow");
    st.sel = pg && pages.has(pg) ? pg : null;
    st.flow = fl && DATA.workflows[fl] ? fl : null;
    st.chip = "all";
    render();
  }
  window.addEventListener("hashchange", readHash);

  window.__sitemap = { state: () => ({ x: view.x, y: view.y, s: view.s, fitted: view.fitted, panelW, ...st }), pages: DATA.pages };
  setPanelW(panelW, false);
  fit();
  readHash();
})();
