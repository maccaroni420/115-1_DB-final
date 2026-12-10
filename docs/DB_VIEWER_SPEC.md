# DB Viewer — build spec (WP-V)

> **Status (2026-12-10): built — see [worklog/WP-V.md](worklog/WP-V.md); pending human review (§11) and the TA question (§12).** Original note:  Written for a coding agent; everything needed is in this file and the files it names. Priority: **P0-optional** — it does not block submission, but if the TA agrees that the viewer replaces some report figures (§12), it frees report pages. Freeze target: **2026-12-12**.
> Language: this spec is English like `SPEC.md`; UI strings are Traditional Chinese (Taiwan); identifiers and code comments follow `AGENTS.md`.

## 1. Purpose

The report's ER diagrams are generated as five small Chen-notation sub-diagrams (`report/report_LaTex/figures/er_1..5.pdf`) and are hard to read at PDF size. The Data Dictionary takes ~4.5 of the 20 allowed pages. Build **one self-contained HTML page** that shows both interactively, linked to each other, and publish it from the repo (GitHub Pages, `docs/`). The report then prints the link and may drop or shrink figures (§12).

**Success =** a reader can (1) zoom into the ER diagram until every attribute is legible, (2) see a table's attributes neatly in the dictionary, (3) hover any ER shape and see exactly which dictionary rows it corresponds to, and the reverse.

**Non-goals:** dragging nodes or tables; editing the schema; a separate Relational Schema Diagram (the dictionary shows each FK with its ON DELETE rule); any backend, database connection or network access at view time; changing the existing PDF figures or `datadict.tex` output.

## 2. Deliverables and where they go

| Path | What | Notes |
|---|---|---|
| `report/tools/gen_viewer.py` | Generator. Reads `db/ddl`, writes the page | Python 3.11 stdlib only; calls Graphviz `neato` (already required by `report/tools/build.sh`) |
| `docs/db-viewer/index.html` | Generated page, **committed** | One file; all CSS/JS/data inline; no CDN, no network; served by GitHub Pages from `/docs` |
| `report/tools/tests/test_gen_viewer.py` | Tests (§10) | Pure-Python tests always run; browser tests use Playwright and **skip** if it is missing. Do **not** put them under `backend/tests/` (keeps `pytest backend/tests` at its current count) |
| `report/tools/build.sh` | add a `python3 gen_viewer.py` line | after `gen_er.py` |
| `docs/worklog/WP-V.md` | what was built, layout decision, test results | write when done (same style as other worklogs) |

Graders do not need Graphviz: the generated HTML is committed.

## 3. Inputs (reuse, do not re-implement)

| Need | Source | Required change |
|---|---|---|
| Tables, columns, types, PK, NOT NULL, defaults, generated columns, FKs with ON DELETE | `report/tools/ddl.py` `parse()` | none (it asserts 30 tables) |
| Chen model: entities, weak entities, derived / multivalued / composite attributes, relationships (name, participants, cardinality, total participation, identifying, relationship-attribute table), figure grouping | constants and `FIGURES` in `report/tools/gen_er.py` | Make them importable without side effects (move behind `if __name__ == "__main__"` guards; keep `gen_er.py` output **byte-identical**: re-run it and diff the PDFs' `-Tplain` output or compare seeds/scores) |
| Dot construction and crossing score | `build()`, `badness()`, seed search in `gen_er.py` | import and reuse |
| Table meaning, module grouping, **column meaning and domain** | `TABLE_MEANING`, `MODULES`, `COL` dictionaries in `report/tools/gen_datadict.py` | These strings contain LaTeX (`\%`, `--`, `$> 0$`, `\texttt{}`, `\_`). Add `latex_to_text()` (in a shared module or in `gen_viewer.py`) and a test that no `\` or `$` remains. `gen_datadict.py` must still produce an identical `datadict.tex` |
| Referential triggers per table | whatever `gen_datadict.py` / `db/ddl/03_triggers.sql` already expose for the report's dictionary | show them in the card the same way the report does |

Single source of truth for schema facts stays `db/ddl/01_tables.sql`. Never hard-code a table or column list in the viewer.

## 4. Embedded data model (JSON inside the HTML)

```
meta:      { generated_from: "db/ddl", tables: 30, fks: 51 }
entities:  [{ id, table, weak, label }]
attributes:[{ id, entity_id, column | null, kind: normal|key|partial_key|derived|multivalued|composite|component, parent_id | null,
              rows: [column names it maps to], junction_table | null }]
relations: [{ id, name, participants: [{entity_id, card: "1"|"N"|"M", total: bool}], identifying: bool,
              fk_slots: [{ child_table, child_cols, parent_table, parent_cols }],
              attr_ids: [...], junction_table | null }]
dictionary:[{ table, meaning, module, columns: [{name, type, pk, fk, nn, uq, default, generated, meaning, domain}],
              fks: [{cols, ref_table, ref_cols, on_delete}], triggers: [...] }]
layout:    { mode, nodes: {id: {x, y, w, h}}, edges: [...], bbox }
```

Every one of the 30 tables must be reachable from an entity, or from a relationship (junction tables such as `pet_condition`, `product_size`, `recommendation_item` are drawn as relationships with attributes; `gen_er.py` already records the "relationship attribute table"). Each of the 51 FKs must be attached to exactly one relationship (a composite FK is one slot). Test both (§10).

## 5. ER canvas: shapes and layout

**Shapes (same as the report, Chen notation, black on white):** entity = rectangle; weak entity = double rectangle; entity whose attributes are drawn elsewhere = dashed rectangle (only in the panel layout); relationship = diamond; identifying relationship = double diamond; attribute = oval; key attribute = underlined; partial key = dashed underline; derived = dashed oval; multivalued = double oval; composite = oval joined to its component ovals; total participation = double line; cardinality labels 1 / N / M on the lines. Dark mode inverts strokes and fills via CSS variables.

**Layout is computed at build time by Graphviz `neato`** (no simulation in the browser). Positions are embedded; the page never re-lays out.

Produce **two layouts**, selectable with `gen_viewer.py --layout combined|panels` (default `combined`); the agent builds and reports both, a human picks (§11).
1. `combined` — one graph with all 30 entities, all relationships and all attribute ovals (about 245 nodes: 30 entities, ~176 attribute ovals, 39 diamonds). Use `neato` with overlap removal (`overlap=prism` or scaled), node sizes taken from label text (ASCII identifiers, fixed font, generous padding), and the same seed search as `gen_er.py` (try seeds, keep the lowest `badness`).
2. `panels` — the five sub-diagrams of `gen_er.py` `FIGURES` laid out exactly as the report does, placed on one canvas in a grid with a title above each panel; shared entities appear as dashed copies, as in the report.

Report for each layout (print and save in `docs/worklog/WP-V.md`): node count, edge-crossing score, number of node/label overlaps (must be 0), canvas width×height.

## 6. Dictionary canvas

One card per table (30), grouped under the five `MODULES` headings (Chinese titles from `gen_datadict.py`), arranged in a tidy fixed grid (cards of equal width, wrapped into rows by module; positions computed at build time). Card content mirrors the report's dictionary: table name and meaning; one row per column — `Column`, `Type`, `Key` badges (PK / FK / NN / UQ), `Meaning / Domain` (plain text, converted from LaTeX), defaults and generated-column notes; below it the FK list with ON DELETE, and the referential triggers. Rendered as HTML inside a CSS-transformed container so text stays sharp at any zoom. Every column row has a stable DOM id `row:<table>.<column>` and every card `card:<table>`.

## 7. Page layout and controls

- Top bar: tabs **「ER 圖」「資料字典」「並排」** (ER, Dictionary, Split), a **search** box (matches table, column or relationship name; Enter centers the first match and highlights it), a **「符合畫面」** (fit) button. Split shows the two canvases side by side (stacked below 900 px width); each has its own pan/zoom.
- Pan: drag the background (pointer events; `touch-action: none`). Zoom: mouse wheel toward the cursor, pinch on touch, `+` `-` `0` keys; scale limits 0.1× – 8×. No dragging of nodes or cards.
- Deep link: hash state `#mode=split&focus=pet` so the report can link straight to a table.
- Click a node or row: pin its highlight and pan the **other** canvas to the counterpart (if visible). Click the background to unpin. **Hover alone never moves a view.**
- Text: system font stack including Noto Sans TC / PingFang TC / Microsoft JhengHei. Light and dark via `prefers-color-scheme`; the page must set an explicit background colour.
- Works from `file://` and from GitHub Pages; latest Chrome, Edge, Firefox, Safari. Vanilla JS (ES2020), no frameworks, no `eval`, no `localStorage` dependence. Single file ≤ 1.5 MB.

## 8. Hover rules (both directions)

Highlight style: highlighted elements get an accent stroke or background; unrelated ER elements dim to 25 % opacity; in the dictionary, matching rows get a background and matching cards a border. If the counterpart pane is not visible, only the pane in view highlights. Hover highlight is temporary; click pins (§7).

**ER → ER and dictionary**
| Hover | Highlights |
|---|---|
| Entity (also weak entity; every dashed copy in `panels`) | the entity, its attribute ovals; dictionary card of its table (weak: also the partial-key row) |
| Attribute oval (key, partial key, normal) | the oval; its dictionary row |
| Composite attribute | the oval and its component ovals; all component rows. A component oval → its own row |
| Multivalued attribute (e.g. `product.adult_size`) | the oval; the junction table's card (`product_size`, `ingredient_allergen`) and its value row |
| Derived attribute (e.g. `pet.age`) | the oval; the table's card, which shows a "derived, not stored" note (no row exists) |
| Relationship diamond (also identifying) | the diamond, both entities, and the FK slots: the FK column row(s) in the child table and the referenced key row(s) in the parent table. For a relationship backed by a junction table: the junction's FK rows plus both parents' key rows, and relationship attribute ovals ↔ junction rows. Identifying: also the weak entity's partial-key row |
| Line | both endpoint shapes |

**Dictionary → ER**
| Hover | Highlights |
|---|---|
| Column row (normal / PK) | the attribute oval (or the entity for pure-FK rows: see next line) |
| FK row | the relationship diamond, both entities, and the referenced key row in the parent card |
| Card header | the entity; for a junction table without an entity: its diamond and attribute ovals |
| Constraint / trigger text | nothing |

Mapping is derived from the model in §4, not from naming heuristics.

## 9. Generator behaviour

- Deterministic: same inputs ⇒ byte-identical `index.html` (fixed seeds, sorted keys, no timestamps; embed the DDL file hash instead).
- Fails loudly (non-zero exit) if a column has no meaning in `COL`, a table is unmapped, an FK is unattached, or layout produces overlaps.
- Do not modify existing outputs: after refactoring `gen_er.py` and `gen_datadict.py`, re-run them and confirm their outputs are unchanged.
- Line endings: follow the directory's existing convention for source files; the generated HTML may use LF.

## 10. Acceptance tests

Pure Python (always run):
1. Generator twice ⇒ identical bytes.
2. All 30 tables map to an entity or relationship; all 51 FKs attach to exactly one relationship; every `COL` meaning present.
3. `latex_to_text()` leaves no `\` or `$` in any meaning/domain string.
4. Layout: no overlapping node or label boxes (tolerance 2 px), all nodes inside `bbox`; both layouts.
5. `gen_er.py` and `gen_datadict.py` outputs unchanged by the refactor.

Browser (Playwright, headless Chromium; skip if unavailable):
6. Page loads with no console errors and **no network requests**.
7. Pan, wheel zoom about the cursor, scale limits, fit button, keyboard zoom.
8. Modes: ER only, Dictionary only, Split (both visible).
9. **Hover oracle:** for every entity, attribute and relationship, hover and compare the highlighted dictionary rows with the expected set recomputed independently from `ddl.py` (not from the viewer's own mapping); for every FK row, hover and check the diamond and both entities. Cover each shape type in §8.
10. Click pins and pans the other canvas; hover does not move any view.
11. Search finds a table, a column and a relationship name; hash deep link focuses the table.
12. Save screenshots to `report/tools/out/` (git-ignored): full ER, ER at 300 % around the `pet` hub, dictionary, Split.

## 11. Human review (after the agent finishes)

The agent does not judge visual quality. A human checks, in this order: (1) is the `combined` ER layout readable — if not, switch the default to `panels`; (2) do hover highlights look right; (3) is the dictionary text legible at 100 %. Record the choice in `docs/worklog/WP-V.md`.

## 12. Report impact (decide with the TA)

Ask the TA whether, with the viewer linked in the report, these may be removed or shrunk. Frees pages only if answered yes; keep everything if no:

| Candidate | Pages (approx.) | Keep in PDF if yes |
|---|---|---|
| Data Dictionary | 3–4 | compact version (core tables, or all tables with name, type, key only) |
| ER sub-diagrams `er_2`–`er_5` | 1–1.5 | overview `er_1` + link |
| Schema diagrams `schema_2`–`schema_4` | ~1 | one overview with FK and RESTRICT/CASCADE marks |
| Long EXPLAIN / concurrency listings | 0.5–1 | key queries and conclusions (full text already in `db/perf/results.md`) |

Print each external link as visible text as well as a hyperlink. Never move the normalization/trade-off discussion or the key SQL out of the PDF.

Suggested message to the TA (Chinese): 「報告有 20 頁上限。我們另外做了一個放在 GitHub 的互動式資料庫檢視器（可縮放的 ER 圖與 Data Dictionary，兩者互相連動），連結會印在報告中。請問報告內的 Data Dictionary 可以改放精簡版（完整版看連結）、ER 圖只放總覽圖嗎？」

## 13. Order of work

1. Refactor `gen_er.py` and `gen_datadict.py` to be importable; confirm identical outputs (tests 5).
2. Build the model (§4) and tests 2–3.
3. `neato` layouts, both modes, tests 4.
4. HTML/JS: canvases, pan/zoom, dictionary cards.
5. Hover/click logic (§8) and browser tests 6–12.
6. `build.sh`, `docs/worklog/WP-V.md`, update the docs that mention the viewer (README, TEAM_GUIDE).
7. Hand over screenshots for the human review (§11).
