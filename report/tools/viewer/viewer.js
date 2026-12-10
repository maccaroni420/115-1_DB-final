"use strict";
(() => {
const D = JSON.parse(document.getElementById("data").textContent);
const SVGNS = "http://www.w3.org/2000/svg";
const $ = (s, r = document) => r.querySelector(s);
const el = (tag, attrs = {}, parent) => {
  const e = document.createElementNS(SVGNS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
};
const h = (tag, cls, text, parent) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  if (parent) parent.appendChild(e);
  return e;
};

// ------------------------------------------------------------------ 索引
const ent = new Map(D.entities.map(e => [e.id, e]));
const attr = new Map(D.attributes.map(a => [a.id, a]));
const rel = new Map(D.relations.map(r => [r.id, r]));
const dict = new Map(D.dictionary.map(t => [t.table, t]));
const entOfTable = new Map(D.entities.map(e => [e.table, e]));
const attrsOfEnt = new Map();
D.attributes.forEach(a => { if (a.entity_id) (attrsOfEnt.get(a.entity_id) || attrsOfEnt.set(a.entity_id, []).get(a.entity_id)).push(a); });
const relsOfJunction = new Map();
D.relations.forEach(r => { if (r.junction_table) (relsOfJunction.get(r.junction_table) || relsOfJunction.set(r.junction_table, []).get(r.junction_table)).push(r); });
const attrTable = a => a.junction_table || ent.get(a.entity_id).table;
const rowKey = (t, c) => t + "." + c;
const attrByRow = new Map();   // 表.欄 → 屬性（非 FK）
D.attributes.forEach(a => { if (a.kind !== "composite" && a.kind !== "derived") a.rows.forEach(c => attrByRow.set(rowKey(attrTable(a), c), a)); });
const fkOwners = new Map();    // 表.欄 → [{owner, slot}]
function indexSlots(owner, slots) {
  slots.forEach(s => s.child_cols.forEach(c => {
    const k = rowKey(s.child_table, c);
    (fkOwners.get(k) || fkOwners.set(k, []).get(k)).push({ owner, slot: s });
  }));
}
D.relations.forEach(r => indexSlots(r, r.fk_slots));
D.attributes.forEach(a => indexSlots(a, a.fk_slots));
const partialRow = new Map();  // 實體 id → 部分鍵的列
D.attributes.forEach(a => { if (a.kind === "partial_key") partialRow.set(a.entity_id, rowKey(ent.get(a.entity_id).table, a.column)); });

// ------------------------------------------------------------------ 對應規則（規格 §8）
const mk = () => ({ er: new Set(), rows: new Set(), cards: new Set() });
function slotRows(H, s) {
  s.child_cols.forEach(c => H.rows.add(rowKey(s.child_table, c)));
  s.parent_cols.forEach(c => H.rows.add(rowKey(s.parent_table, c)));
}
function hoverShape(ref) {
  const H = mk();
  if (ref.startsWith("e:")) {
    const e = ent.get(ref);
    H.er.add(ref);
    (attrsOfEnt.get(ref) || []).forEach(a => H.er.add(a.id));
    H.cards.add(e.table);
    if (e.weak && partialRow.has(ref)) H.rows.add(partialRow.get(ref));
  } else if (ref.startsWith("a:")) {
    const a = attr.get(ref);
    H.er.add(ref);
    if (a.kind === "composite") D.attributes.filter(x => x.parent_id === ref).forEach(c => { H.er.add(c.id); H.rows.add(rowKey(attrTable(c), c.column)); });
    else if (a.kind === "derived") H.cards.add(ent.get(a.entity_id).table);
    else if (a.kind === "multivalued") { H.cards.add(a.junction_table); H.rows.add(rowKey(a.junction_table, a.column || a.rows[0])); }
    else a.rows.forEach(c => H.rows.add(rowKey(attrTable(a), c)));
  } else if (ref.startsWith("r:")) {
    const r = rel.get(ref);
    H.er.add(ref);
    r.participants.forEach(p => H.er.add(p.entity_id));
    r.attr_ids.forEach(id => { H.er.add(id); const a = attr.get(id); H.rows.add(rowKey(a.junction_table, a.column)); });
    r.fk_slots.forEach(s => slotRows(H, s));
    if (r.identifying) r.participants.forEach(p => { if (ent.get(p.entity_id).weak && partialRow.has(p.entity_id)) H.rows.add(partialRow.get(p.entity_id)); });
  }
  return H;
}
function fromRow(t, c) {
  const H = mk(), k = rowKey(t, c);
  H.rows.add(k);
  const owners = fkOwners.get(k);
  if (owners) {
    owners.forEach(({ owner, slot }) => {
      H.er.add(owner.id);
      if (owner.participants) owner.participants.forEach(p => H.er.add(p.entity_id));
      else H.er.add(owner.entity_id);
      slot.parent_cols.forEach(pc => H.rows.add(rowKey(slot.parent_table, pc)));
    });
  } else if (attrByRow.has(k)) H.er.add(attrByRow.get(k).id);
  return H;
}
function fromCard(t) {
  const H = mk();
  H.cards.add(t);
  const e = entOfTable.get(t);
  if (e) { H.er.add(e.id); (attrsOfEnt.get(e.id) || []).forEach(a => H.er.add(a.id)); }
  (relsOfJunction.get(t) || []).forEach(r => { H.er.add(r.id); r.attr_ids.forEach(i => H.er.add(i)); });
  D.attributes.forEach(a => { if (a.kind === "multivalued" && a.junction_table === t) H.er.add(a.id); });
  return H;
}
function edgeShape(a, b) { const H = mk(); H.er.add(a); H.er.add(b); return H; }

// ------------------------------------------------------------------ 平移縮放
class View {
  constructor(pane, stage, name) {
    Object.assign(this, { pane, stage, name, x: 0, y: 0, s: 1, ptrs: new Map(), drag: null, moved: false, ready: false });
    pane.addEventListener("wheel", e => { e.preventDefault(); const r = pane.getBoundingClientRect(); this.zoomAt(e.clientX - r.left, e.clientY - r.top, Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016))); }, { passive: false });
    pane.addEventListener("pointerdown", e => this.down(e));
    pane.addEventListener("pointermove", e => this.move(e));
    const up = e => this.up(e);
    pane.addEventListener("pointerup", up); pane.addEventListener("pointercancel", up);
    pane.addEventListener("pointerenter", () => { lastPane = this; });
    pane.addEventListener("click", e => { if (this.moved) { e.stopPropagation(); e.preventDefault(); this.moved = false; } }, true);
  }
  apply() { this.stage.style.transform = `translate(${this.x}px,${this.y}px) scale(${this.s})`; }
  size() { return { w: this.pane.clientWidth, h: this.pane.clientHeight }; }
  zoomAt(cx, cy, f) {
    const s = Math.min(8, Math.max(0.1, this.s * f)), k = s / this.s;
    this.x = cx - (cx - this.x) * k; this.y = cy - (cy - this.y) * k; this.s = s; this.apply();
  }
  zoomCenter(f) { const { w, h } = this.size(); this.zoomAt(w / 2, h / 2, f); }
  fit() {
    const { w, h } = this.size(); if (!w || !h) return;
    const cw = this.stage.offsetWidth, ch = this.stage.offsetHeight;
    const s = Math.min(8, Math.max(0.1, this.name === "dict" ? (w / cw) * 0.98 : Math.min(w / cw, h / ch) * 0.96));
    this.s = s; this.x = (w - cw * s) / 2; this.y = this.name === "dict" ? 0 : (h - ch * s) / 2; this.apply(); this.ready = true;
  }
  // 把內容座標 (cx, cy) 放到視窗中央；minS 為最小縮放
  centerOn(cx, cy, s) {
    const { w, h } = this.size();
    this.s = Math.min(8, Math.max(0.1, s || this.s)); this.x = w / 2 - cx * this.s; this.y = h / 2 - cy * this.s; this.apply();
  }
  down(e) {
    if (e.button > 0) return;
    this.ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    this.drag = { x: e.clientX, y: e.clientY, vx: this.x, vy: this.y, id: e.pointerId, started: false };
    this.moved = false;
    if (this.ptrs.size === 2) { const [a, b] = [...this.ptrs.values()]; this.pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) }; this.drag = null; }
  }
  move(e) {
    if (!this.ptrs.has(e.pointerId)) return;
    const prev = this.ptrs.get(e.pointerId);
    this.ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (this.ptrs.size === 2 && this.pinch) {
      const [a, b] = [...this.ptrs.values()], d = Math.hypot(a.x - b.x, a.y - b.y), r = this.pane.getBoundingClientRect();
      if (this.pinch.d > 0) this.zoomAt((a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top, d / this.pinch.d);
      this.pinch.d = d; this.moved = true; return;
    }
    if (!this.drag || e.pointerId !== this.drag.id) return;
    const dx = e.clientX - this.drag.x, dy = e.clientY - this.drag.y;
    if (!this.drag.started && Math.hypot(dx, dy) < 4) return;
    if (!this.drag.started) { this.drag.started = true; this.moved = true; this.pane.setPointerCapture(e.pointerId); this.pane.classList.add("panning"); hoverLock = true; setHover(null); }
    this.x = this.drag.vx + dx; this.y = this.drag.vy + dy; this.apply();
  }
  up(e) {
    this.ptrs.delete(e.pointerId);
    if (this.ptrs.size < 2) this.pinch = null;
    if (this.drag && e.pointerId === this.drag.id) { this.drag = null; this.pane.classList.remove("panning"); hoverLock = false; }
  }
  state() { return { x: this.x, y: this.y, s: this.s }; }
}

// ------------------------------------------------------------------ ER 畫布
const erStage = $("#stage-er"), dictStage = $("#stage-dict");
let layoutName = D.meta.default_layout, L, svg, nodeById, erEls, edgeEls;

function textFit(g, n, size, cw, extra) {
  const t = el("text", { x: n.x, y: n.y + (extra || 0), "text-anchor": "middle", "dominant-baseline": "central" }, g);
  t.textContent = n.label;
  t.setAttribute("textLength", Math.min(n.label.length * cw, n.w * 0.9));
  t.setAttribute("lengthAdjust", "spacingAndGlyphs");
  return t;
}
function buildEr(name) {
  layoutName = name; L = D.layouts[name];
  erStage.textContent = "";
  svg = el("svg", { width: L.bbox.w, height: L.bbox.h, viewBox: `0 0 ${L.bbox.w} ${L.bbox.h}` }, erStage);
  erStage.style.width = L.bbox.w + "px"; erStage.style.height = L.bbox.h + "px";
  nodeById = new Map(L.nodes.map(n => [n.id, n]));
  erEls = new Map(); edgeEls = [];
  const gEdges = el("g", {}, svg), gNodes = el("g", {}, svg);
  (L.titles || []).forEach(t => { const x = el("text", { x: t.x, y: t.y + 8, class: "title" }, svg); x.textContent = t.text; });
  L.nodes.forEach(n => {
    const cls = ["node", n.kind];
    if (n.ext) cls.push("ext");
    if (n.sub === "derived") cls.push("derived");
    const g = el("g", { class: cls.join(" "), "data-ref": n.ref, "data-id": n.id }, gNodes);
    const x0 = n.x - n.w / 2, y0 = n.y - n.h / 2;
    if (n.kind === "entity") {
      el("rect", { x: x0, y: y0, width: n.w, height: n.h }, g);
      if (n.weak) el("rect", { class: "inner", x: x0 + 4, y: y0 + 4, width: n.w - 8, height: n.h - 8 }, g);
      textFit(g, n, 13, 7.9);
    } else if (n.kind === "rel") {
      const pts = (k) => `${n.x},${n.y - n.h / 2 * k} ${n.x + n.w / 2 * k},${n.y} ${n.x},${n.y + n.h / 2 * k} ${n.x - n.w / 2 * k},${n.y}`;
      el("polygon", { points: pts(1) }, g);
      if (n.ident) el("polygon", { class: "inner", points: pts(0.84) }, g);
      textFit(g, n, 11, 6.8);
    } else {
      el("ellipse", { cx: n.x, cy: n.y, rx: n.w / 2, ry: n.h / 2 }, g);
      if (n.sub === "multivalued") el("ellipse", { class: "inner", cx: n.x, cy: n.y, rx: n.w / 2 - 3.5, ry: n.h / 2 - 3.5 }, g);
      const t = textFit(g, n, 12, 7.2);
      if (n.sub === "key" || n.sub === "partial_key") {
        const w = Math.min(n.label.length * 7.2, n.w * 0.9);
        el("line", { class: "ul" + (n.sub === "partial_key" ? " dash" : ""), x1: n.x - w / 2, x2: n.x + w / 2, y1: n.y + 7.5, y2: n.y + 7.5 }, g);
      }
    }
    (erEls.get(n.ref) || erEls.set(n.ref, []).get(n.ref)).push(g);
  });
  L.edges.forEach((e, i) => {
    const a = nodeById.get(e.a), b = nodeById.get(e.b);
    const g = el("g", { class: "edge", "data-a": a.ref, "data-b": b.ref, "data-i": i }, gEdges);
    let d = `M${a.x},${a.y} L${b.x},${b.y}`;
    if (e.bend) {
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, dx = b.x - a.x, dy = b.y - a.y, dl = Math.hypot(dx, dy) || 1;
      d = `M${a.x},${a.y} Q${mx - dy / dl * e.bend * 2},${my + dx / dl * e.bend * 2} ${b.x},${b.y}`;
    }
    if (e.total) { el("path", { class: "tot-o", d }, g); el("path", { class: "tot-i", d }, g); } else el("path", { d }, g);
    el("path", { class: "hit", d }, g);
    if (e.card) { const t = el("text", { x: e.lx, y: e.ly }, g); t.textContent = e.card; }
    edgeEls.push(g);
  });
}

// ------------------------------------------------------------------ 字典畫布
const rowEls = new Map(), cardEls = new Map();
D.modules.forEach(m => {
  h("h2", "", m.title, dictStage);
  const grid = h("div", "grid", null, dictStage);
  m.tables.forEach(t => {
    const d = dict.get(t);
    const card = h("section", "card", null, grid);
    card.id = "card:" + t; card.dataset.table = t;
    const hd = h("header", "", null, card); hd.dataset.table = t;
    h("b", "", t.toUpperCase(), hd); h("span", "", d.meaning, hd);
    const tb = h("table", "cols", null, card);
    tb.innerHTML = "<thead><tr><th>Column</th><th>Type</th><th>Meaning / Domain</th></tr></thead>";
    const body = h("tbody", "", null, tb);
    d.columns.forEach(c => {
      const tr = h("tr", "", null, body);
      tr.id = "row:" + t + "." + c.name; tr.dataset.table = t; tr.dataset.col = c.name;
      h("td", "n", c.name, tr);
      const ty = h("td", "t", c.type, tr);
      [["pk", "PK"], ["fk", "FK"], ["nn", "NN"], ["uq", "UQ"]].forEach(([k, l]) => { if (c[k]) h("span", "b " + k, l, ty); });
      const md = h("td", "md", c.meaning, tr);
      const notes = [];
      if (c.domain) notes.push(c.domain);
      if (c.identity) notes.push("自動遞增");
      if (c.generated) notes.push("Generated column");
      if (c.default != null) notes.push("預設 " + c.default);
      if (notes.length) h("small", "", notes.join("；"), md);
      rowEls.set(rowKey(t, c.name), tr);
    });
    if (d.fks.length) {
      const s = h("div", "sub", null, card); h("h4", "", "FK（ON DELETE）", s);
      const ul = h("ul", "", null, s);
      d.fks.forEach(f => { const li = h("li", "", null, ul); h("code", "", `(${f.cols.join(", ")}) → ${f.ref_table.toUpperCase()}(${f.ref_cols.join(", ")})  ${f.on_delete}`, li); });
    }
    if (d.triggers.length) {
      const s = h("div", "sub", null, card); h("h4", "", "Referential triggers", s);
      const ul = h("ul", "", null, s);
      d.triggers.forEach(tg => { const li = h("li", "", null, ul); h("code", "", tg.name, li); li.append(` ${tg.when}　${tg.desc}`); });
    }
    if (d.derived.length) { const s = h("div", "sub note", null, card); s.textContent = "衍生屬性（不儲存）：" + d.derived.join(", "); s.id = "note:" + t; }
    cardEls.set(t, card);
  });
});

// ------------------------------------------------------------------ 高亮
let hovered = null, pinned = null, pinInfo = null, hoverLock = false, lastPane = null;
let lit = { rows: [], cards: [], nodes: [], edges: [] };
function render() {
  const H = hovered || pinned;
  lit.rows.forEach(e => e.classList.remove("hl")); lit.cards.forEach(e => e.classList.remove("hl"));
  lit.nodes.forEach(e => e.classList.remove("hl")); lit.edges.forEach(e => e.classList.remove("hl"));
  document.querySelectorAll(".node.pin").forEach(e => e.classList.remove("pin"));
  lit = { rows: [], cards: [], nodes: [], edges: [] };
  if (svg) svg.classList.toggle("dimming", !!H);
  if (!H) return;
  H.er.forEach(id => (erEls.get(id) || []).forEach(g => { g.classList.add("hl"); lit.nodes.push(g); }));
  edgeEls.forEach(g => { if (H.er.has(g.dataset.a) && H.er.has(g.dataset.b)) { g.classList.add("hl"); lit.edges.push(g); } });
  const cards = new Set(H.cards);
  H.rows.forEach(k => { const r = rowEls.get(k); if (r) { r.classList.add("hl"); lit.rows.push(r); cards.add(r.dataset.table); } });
  cards.forEach(t => { const c = cardEls.get(t); if (c) { c.classList.add("hl"); lit.cards.push(c); } });
  if (!hovered && pinInfo && pinInfo.ref) (erEls.get(pinInfo.ref) || []).forEach(g => g.classList.add("pin"));
}
function setHover(H) { if (hoverLock && H) return; hovered = H; render(); }

// ------------------------------------------------------------------ 事件
const views = { er: new View($("#pane-er"), erStage, "er"), dict: new View($("#pane-dict"), dictStage, "dict") };
erStage.addEventListener("mouseover", e => {
  const n = e.target.closest("[data-ref]"), ed = e.target.closest(".edge");
  if (n) setHover(hoverShape(n.dataset.ref)); else if (ed) setHover(edgeShape(ed.dataset.a, ed.dataset.b)); else setHover(null);
});
erStage.addEventListener("mouseleave", () => setHover(null));
dictStage.addEventListener("mouseover", e => {
  const tr = e.target.closest("tr[data-col]"), hd = e.target.closest(".card > header");
  if (tr) setHover(fromRow(tr.dataset.table, tr.dataset.col)); else if (hd) setHover(fromCard(hd.dataset.table)); else setHover(null);
});
dictStage.addEventListener("mouseleave", () => setHover(null));

function visible(name) { return $("#pane-" + name).offsetParent !== null; }
function boundsOf(ids) {
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  ids.forEach(id => (erEls.get(id) || []).forEach(g => { const n = nodeById.get(g.dataset.id); x0 = Math.min(x0, n.x - n.w / 2); x1 = Math.max(x1, n.x + n.w / 2); y0 = Math.min(y0, n.y - n.h / 2); y1 = Math.max(y1, n.y + n.h / 2); }));
  return x1 < x0 ? null : { x0, y0, x1, y1 };
}
function centerEr(H, ref) {
  const v = views.er; if (!visible("er")) return;
  const b = boundsOf(ref ? [ref] : H.er); if (!b) return;
  const { w, h: ph } = v.size();
  const s = Math.max(0.6, Math.min(1.6, Math.min(w / (b.x1 - b.x0 + 240), ph / (b.y1 - b.y0 + 240))));
  v.centerOn((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, s);
}
function centerDict(H) {
  const v = views.dict; if (!visible("dict")) return;
  const first = [...H.rows][0], e = first ? rowEls.get(first) : cardEls.get([...H.cards][0]);
  if (!e) return;
  const r = e.getBoundingClientRect(), sr = dictStage.getBoundingClientRect();
  v.centerOn((r.left - sr.left + r.width / 2) / v.s, (r.top - sr.top + r.height / 2) / v.s, Math.max(v.s, 0.6));
}
function pin(H, info, centerBoth) {
  pinned = H; pinInfo = info; hovered = null; render();
  setHash(info && info.focus);
  if (!H || !centerBoth) return;
  centerEr(H); centerDict(H);
}
$("#pane-er").addEventListener("click", e => {
  const n = e.target.closest("[data-ref]"), ed = e.target.closest(".edge");
  if (n) {
    const H = hoverShape(n.dataset.ref);
    pin(H, { ref: n.dataset.ref, focus: focusOfRef(n.dataset.ref) });
    centerDict(H);
  } else if (ed) { pin(edgeShape(ed.dataset.a, ed.dataset.b), null); } else pin(null, null);
});
$("#pane-dict").addEventListener("click", e => {
  const tr = e.target.closest("tr[data-col]"), hd = e.target.closest(".card > header");
  if (tr) { const H = fromRow(tr.dataset.table, tr.dataset.col); pin(H, { focus: tr.dataset.table + "." + tr.dataset.col }); centerEr(H); }
  else if (hd) { const H = fromCard(hd.dataset.table); pin(H, { focus: hd.dataset.table }); centerEr(H); }
  else pin(null, null);
});
function focusOfRef(ref) {
  if (ref.startsWith("e:")) return ent.get(ref).table;
  if (ref.startsWith("r:")) return rel.get(ref).name;
  const a = attr.get(ref); return a.column ? rowKey(attrTable(a), a.column) : null;
}

// ------------------------------------------------------------------ 模式、搜尋、雜湊
let mode = "split";
function setLayout(name, noHash) {
  if (!D.layouts[name]) return;
  hovered = null; lit = { rows: lit.rows, cards: lit.cards, nodes: [], edges: [] };
  buildEr(name);
  document.querySelectorAll("#layouts button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.layout === name)));
  render();
  if (visible("er")) views.er.fit(); else views.er.ready = false;
  if (!noHash) setHash(pinInfo && pinInfo.focus);
}
document.querySelectorAll("#layouts button").forEach(b => b.addEventListener("click", () => setLayout(b.dataset.layout)));
function setMode(m, noHash) {
  mode = m; document.body.dataset.mode = m;
  document.querySelectorAll("#tabs button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.mode === m)));
  applySplit();
  Object.values(views).forEach(v => { if (visible(v.name) && !v.ready) v.fit(); });
  if (!noHash) setHash(pinInfo && pinInfo.focus);
}
function setHash(focus) {
  try { history.replaceState(null, "", "#mode=" + mode + "&layout=" + layoutName + (focus ? "&focus=" + encodeURIComponent(focus) : "")); } catch (e) { /* file:// 可能不允許 */ }
}
document.querySelectorAll("#tabs button").forEach(b => b.addEventListener("click", () => setMode(b.dataset.mode)));
$("#fit").addEventListener("click", () => Object.values(views).forEach(v => visible(v.name) && v.fit()));
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT" || e.ctrlKey || e.metaKey) return;
  const v = lastPane && visible(lastPane.name) ? lastPane : (visible("er") ? views.er : views.dict);
  if (e.key === "+" || e.key === "=") v.zoomCenter(1.25); else if (e.key === "-" || e.key === "_") v.zoomCenter(0.8); else if (e.key === "0") v.fit();
});

// 中間分隔線：拖曳（或方向鍵）調整兩個畫布的比例，雙擊還原
const panesEl = $("#panes"), divider = $("#divider"), stackedMq = window.matchMedia("(max-width:900px)");
let splitFrac = 0.5;
function applySplit() {
  const t = `${splitFrac}fr 6px ${1 - splitFrac}fr`;
  panesEl.style.gridTemplateColumns = stackedMq.matches ? "" : t;
  panesEl.style.gridTemplateRows = stackedMq.matches ? t : "";
  if (mode !== "split") { panesEl.style.gridTemplateColumns = ""; panesEl.style.gridTemplateRows = ""; }
}
function dragTo(e) {
  const r = panesEl.getBoundingClientRect();
  splitFrac = Math.min(0.85, Math.max(0.15, stackedMq.matches ? (e.clientY - r.top) / r.height : (e.clientX - r.left) / r.width));
  applySplit();
}
divider.addEventListener("pointerdown", e => { divider.setPointerCapture(e.pointerId); divider.classList.add("drag"); e.preventDefault(); });
divider.addEventListener("pointermove", e => { if (divider.hasPointerCapture(e.pointerId)) dragTo(e); });
const endDrag = e => { divider.classList.remove("drag"); if (divider.hasPointerCapture(e.pointerId)) divider.releasePointerCapture(e.pointerId); };
divider.addEventListener("pointerup", endDrag); divider.addEventListener("pointercancel", endDrag);
divider.addEventListener("dblclick", () => { splitFrac = 0.5; applySplit(); });
divider.addEventListener("keydown", e => {
  const k = stackedMq.matches ? ["ArrowUp", "ArrowDown"] : ["ArrowLeft", "ArrowRight"];
  if (!k.includes(e.key)) return;
  splitFrac = Math.min(0.85, Math.max(0.15, splitFrac + (e.key === k[0] ? -0.03 : 0.03))); applySplit(); e.preventDefault();
});
stackedMq.addEventListener("change", applySplit);

const items = [];
D.relations.forEach(r => items.push({ kind: 0, label: r.name, key: r.name.toLowerCase(), focus: r.name }));
D.dictionary.forEach(t => items.push({ kind: 1, label: t.table, key: t.table, focus: t.table }));
D.dictionary.forEach(t => t.columns.forEach(c => items.push({ kind: 2, label: t.table + "." + c.name, key: c.name, focus: t.table + "." + c.name })));
function find(q) {
  q = q.trim().toLowerCase().replace(/^.*\./, m => m); if (!q) return null;
  let best = null;
  items.forEach(it => {
    const k = it.key, full = it.label.toLowerCase();
    const sc = (full === q || k === q) ? 0 : (k.startsWith(q) || full.startsWith(q)) ? 1 : (full.includes(q) ? 2 : 9);
    if (sc < 9 && (!best || sc < best.sc || (sc === best.sc && it.kind < best.it.kind))) best = { sc, it };
  });
  return best && best.it;
}
function focusOn(focus) {
  let H, info = { focus };
  const r = D.relations.find(x => x.name === focus);
  if (r) { H = hoverShape(r.id); info.ref = r.id; }
  else if (dict.has(focus)) {
    const e = entOfTable.get(focus);
    H = fromCard(focus);
    if (e) { const h2 = hoverShape(e.id); h2.er.forEach(x => H.er.add(x)); h2.rows.forEach(x => H.rows.add(x)); info.ref = e.id; }
  } else if (focus.includes(".")) {
    const [t, c] = focus.split("."); if (!dict.has(t)) return false;
    H = fromRow(t, c);
    const a = attrByRow.get(focus); if (a) info.ref = a.id;
  } else return false;
  pin(H, info, true);
  return true;
}
$("#search").addEventListener("keydown", e => {
  if (e.key !== "Enter") return;
  const it = find(e.target.value);
  e.target.classList.toggle("nomatch", !it);
  if (it) focusOn(it.focus);
});
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  return { mode: ["er", "dict", "split"].includes(p.get("mode")) ? p.get("mode") : "split", focus: p.get("focus"), layout: D.layouts[p.get("layout")] ? p.get("layout") : D.meta.default_layout };
}

window.__viewer = {
  model: D, views, setMode, setLayout, get layout() { return L; }, focusOn, find,
  state: () => ({ mode, er: views.er.state(), dict: views.dict.state(), pinned: !!pinned }),
  highlighted: () => ({
    rows: [...document.querySelectorAll("tr.hl")].map(r => r.id.slice(4)).sort(),
    cards: [...document.querySelectorAll(".card.hl")].map(c => c.dataset.table).sort(),
    er: [...new Set([...document.querySelectorAll(".node.hl")].map(g => g.dataset.ref))].sort(),
  }),
  hoverShape, fromRow, fromCard,
};
const hs = readHash();
buildEr(hs.layout);
document.querySelectorAll("#layouts button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.layout === hs.layout)));
setMode(hs.mode, true);
requestAnimationFrame(() => { Object.values(views).forEach(v => visible(v.name) && v.fit()); if (hs.focus) focusOn(hs.focus); });
})();
