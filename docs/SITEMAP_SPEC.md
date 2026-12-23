# Site map and screenshots — build spec (WP-S)

> **Status (2026-12-11): done.** Part 1 (tree, clickable map, tests) was finished 2026-12-10; Part 2 (the 14 screenshots) was taken by hand on 2026-12-11 and wired in; see [worklog/WP-S.md](worklog/WP-S.md) for what differs from this spec (image width 1440 px instead of 2880, no Playwright script). Priority **P0-optional**; freeze target **2026-12-12**. The frontend is treated as **final**: screenshots are taken once, not kept in sync by a pipeline.
> The work is split in two parts so that each can be given to the right worker:
> - **Part 1** needs no running app: a page tree and a clickable map page with placeholders. Any worker with a shell can do it (web Claude is enough).
> - **Part 2** needs the app running: taking the screenshots and wiring them in. Needs an agent on the team's own computer, or a human following `docs/site-map/SHOTS.md` by hand.
> Language: English like `SPEC.md`; UI strings Traditional Chinese (Taiwan); identifiers and code comments follow `AGENTS.md`.

## 1. Purpose

Show the frontend statically but clearly: a **tree of pages** (what exists, per role) and, for the key pages, **real screenshots reachable by clicking the tree**. The report prints only the small tree (page budget is tight, see `report/報告要求與格式.md`); the clickable version is published from the repo next to the DB viewer (`docs/site-map/`, GitHub Pages `/docs`).

**Success =** a grader can open the page, see every role's pages as a tree, click a node and see that page's screenshot with a one-line description, and highlight each role's workflow from the report's §2.5.

**Non-goals:** automated regression screenshots; a design review; screenshots of every route; any backend change; changing any frontend source (if a page is hard to capture, fix the script, not the app).

## 2. The tree (plan; routes are in `frontend/src/App.tsx`, menus in `frontend/src/layouts/AppLayout.tsx`)

Rough structure. It is a **tree** (no cycles): cross-links such as animal → pet profile are not drawn. Pet detail is the same component for USER and STAFF, so it appears once under each role (two nodes, may share one screenshot).

```
首頁 /
├─ 飼料目錄 /products ─ 產品詳情 /products/:id
├─ 待領養動物 /animals ─ 動物詳情 /animals/:id
└─ 登入 /login
   ├─ 飼主 USER
   │  ├─ 我的寵物 /pets ─ 寵物詳情 /pets/:id（5 個分頁，合成一個節點）
   │  │                    ├─ 分頁：體重與觀察   ← screenshot
   │  │                    └─ 分頁：飼料推薦     ← screenshot (the key feature)
   │  ├─ 家戶總結 /summaries（截圖用詳情頁 /summaries/:id）
   │  └─ 領養移轉 /transfers
   ├─ 員工 STAFF
   │  ├─ 合作狀態 /staff/status
   │  ├─ 本所動物 /staff/animals
   │  ├─ 寵物檔案 /staff/pets ─ 寵物詳情 /staff/pets/:id
   │  ├─ 飼料總結 /staff/summaries
   │  └─ 送養移轉 /staff/transfers
   └─ 管理者 ADMIN
      ├─ 申請審核 /admin/applications
      ├─ 產品管理 /admin/products
      ├─ 資料同步 /admin/sync
      └─ 統計 /admin/stats
```

About 25 nodes including the three role nodes. **Omitted on purpose** (less important leaves): `/register`, `/account`, the 404 page, `/summaries/:id` as its own node, `/admin/accounts`. If the drawn tree needs to be smaller, drop in this order: 動物詳情, 飼料總結 (staff), 寵物詳情 (staff). Everything else stays: it is each role's main workflow.

Workflows to highlight (from the report §2.5; node order is the click path):
- **STAFF:** 合作狀態 → 本所動物 → 寵物檔案 → 寵物詳情 → 送養移轉
- **USER:** 領養移轉 → 我的寵物 → 寵物詳情（飼料推薦） → 家戶總結
- **ADMIN:** 申請審核 → 產品管理 → 資料同步 → 統計

## 3. Shot list (14 key pages)

Viewport 1440 × 900, light theme, locale `zh-TW`. File names are the interface between the two parts: Part 1 defines them, Part 2 produces them. Demo accounts and password are in README ("示範帳號").

| # | File (`docs/site-map/img/`) | Node | Route | Account | Required state |
|---|---|---|---|---|---|
| 1 | `01-login.png` | 登入 | `/login` | — | logged out |
| 2 | `02-products.png` | 飼料目錄 | `/products` | — | filters set to 狗 + one 需求, results visible |
| 3 | `03-product-detail.png` | 產品詳情 | `/products/:id` | — | a product with 成分, 營養, 餵食表 and 官方搭配 |
| 4 | `04-animals.png` | 待領養動物 | `/animals` | — | list with real animals |
| 5 | `05-pet-records.png` | 分頁：體重與觀察 | `/pets/:id` | user | a pet with enough weights for the line chart |
| 6 | `06-pet-recommend.png` | 分頁：飼料推薦 | `/pets/:id` | user | recommendation already run: product cards, 份量 and 份量依據 label, disclaimer visible |
| 7 | `07-summaries.png` | 家戶總結 | `/summaries/:id` | user | household with ≥ 2 pets, summary generated |
| 8 | `08-user-transfers.png` | 領養移轉 | `/transfers` | user | one pending transfer from the shelter |
| 9 | `09-staff-status.png` | 合作狀態 | `/staff/status` | staff | approved partner shelter |
| 10 | `10-staff-animals.png` | 本所動物 | `/staff/animals` | staff | list with the one-click 建立寵物檔案 action visible |
| 11 | `11-staff-transfers.png` | 送養移轉 | `/staff/transfers` | staff | transfers in more than one status |
| 12 | `12-admin-applications.png` | 申請審核 | `/admin/applications` | admin | at least one pending application (`staff-pending`) |
| 13 | `13-admin-stats.png` | 統計 | `/admin/stats` | admin | **stress data** so charts are filled (see Part 2, pass B) |
| 14 | `14-admin-sync.png` | 資料同步 | `/admin/sync` | admin | sync log with at least one batch |
| 15 | `15-assistant-proposal.png` | AI 助理：提案 | `/pets/:id` | user | bubble open with one PENDING proposal card (weight + observation), disclaimer visible, steps at ② |
| 16 | `16-assistant-confirmed.png` | AI 助理：已寫入 | `/pets/:id` | user | the same card after 確認 shows 已寫入; the new record is visible in the list behind |

Nodes without a screenshot show their route and description only.

## 4. Part 1 — tree and clickable map (no running app)

**Deliverables**

| Path | What |
|---|---|
| `report/tools/gen_sitemap.py` | Generator. One data table `PAGES` (id, label, route, role, parent, optional `shot` file, one-line description) and `WORKFLOWS` feed everything below. Python stdlib + Graphviz `dot` (already needed by `report/tools/build.sh`) |
| `docs/site-map/index.html` | Generated page, **committed**. Single HTML file with the SVG tree inline; screenshots are **separate files** in `img/`, referenced relatively (works from `file://` and GitHub Pages) |
| `docs/site-map/shots.json` | Generated, committed: `[{id, file, route, account, state}]` for Part 2 to read |
| `docs/site-map/SHOTS.md` | Generated checklist of the table in §3 (for manual shooting) |
| `report/report_LaTex/figures/sitemap.pdf` | The tree as a small figure (Graphviz, role colors). **Do not insert it into `main.tex`**: the report is at its 20-page limit; add it only if pages are freed (see `report/報告要求與格式.md` and `DB_VIEWER_SPEC.md` §12) |
| `report/tools/tests/test_gen_sitemap.py` | Tests below; `python -m pytest report/tools/tests -q` |
| `report/tools/build.sh` | add a `python3 gen_sitemap.py` line |

**Tree drawing:** `dot`, **left-to-right** (the first draft said top-to-bottom, but the tree has 12 nodes on one level: top-to-bottom is ~1,700 units wide and shrinks the labels to ~8 px at "fit", while left-to-right is nearly square and readable at 1:1; set `RANKDIR = "TB"` in `gen_sitemap.py` to switch back, edges follow), one color per role (public grey, USER blue, STAFF gold, ADMIN red, matching the app's role tags in `AppLayout.tsx`). Use **fixed-size nodes** (`fixedsize=true`, generous width) so layout does not depend on which CJK font measured the text. Node `id` attributes equal the `PAGES` ids so the page JavaScript can find them. Nodes with a screenshot get a small marker.

**Page behaviour (vanilla JS, no libraries, no network)**
- Left: the tree with pan (drag background) and zoom (wheel, `+` `-` `0`, "符合畫面" button). Right: a side panel with title, role badge, route in code style, description, and the screenshot (`<img loading="lazy">`). If the image file is missing, show a placeholder box「截圖待補」with the file name it expects — the page must be fully usable with **no** images present.
- Click a node → panel updates; URL hash `#page=pet-recommend` is set and honoured on load (deep links from the report and README).
- **Role chips** 「全部／公開／飼主／員工／管理者」 dim the other roles' nodes.
- **Workflow buttons** 「員工流程／飼主流程／管理者流程」 highlight the path from §2 with step numbers 1, 2, 3…; the panel gets **上一步／下一步** buttons that follow the path.
- Keyboard: arrow keys move along the current workflow; `Esc` clears highlighting.
- Footer: the official Royal Canin attribution text **verbatim** from `docs/SPEC.md` §10.3 (screenshots 2, 3 and 6 show Royal Canin product names or images), plus the demo-data note「畫面為展示用假資料」.
- Light and dark theme via `prefers-color-scheme`, explicit page background, layout works at 390 px width (tree above, panel below). Page size without images ≤ 300 KB.

**Tests (pure Python always run; browser tests use Playwright and skip if unavailable)**
1. Every `PAGES` route exists in `frontend/src/App.tsx` (match `path="..."`, accounting for the `staff/`, `admin/` prefixes), and each node's role equals the role in that route's `guard([...])` (`undefined` = any logged-in role; no guard = public).
2. Every non-role node's label appears in `AppLayout.tsx` menu labels, or is a detail/tab node declared as such.
3. `PAGES` is a tree: one root, every other node has exactly one parent, no cycles, unique ids, unique `shot` file names; `shots.json` and `SHOTS.md` match §3.
4. Deterministic: two runs give byte-identical output.
5. Browser: page loads with no console errors and no network requests; with `img/` empty, clicking each node shows its panel and the placeholder; hash deep link works; role chip dims the right nodes; each workflow highlights exactly its nodes in order; 上一步／下一步 follow the path; zoom and pan work; the footer contains the attribution text from `SPEC.md` §10.3.
6. Screenshots of the page (tree, panel with placeholder, a highlighted workflow) saved to `report/tools/out/` for the human review.

**Human review after Part 1:** is the tree readable and the trimming acceptable? Are the descriptions right? (The role tags and labels come from the app; the one-line descriptions are written for the report and need a quick read.)

## 5. Part 2 — screenshots and wiring (needs the running app)

**Who:** an agent on the team's computer (e.g. Claude Code), or a human using `SHOTS.md`. The result is the same files, so the human route is a full substitute: with 16 shots it takes about 17 minutes (Chrome DevTools device toolbar at 1440 × 900, "Capture screenshot", file names from the table). The notes below are for the agent route.

**Environment:** Docker containers `petfeed-test-pg` (port 55432) and `petfeed-mongo` (57017) running; `.venv` with `backend/requirements.txt`; Node 20+. Backend on port 8000 and the Vite dev server on 5173 as in the README.

**Deliverables**

| Path | What |
|---|---|
| `scripts/take_screenshots.mjs` | Playwright (Node) script. Reads `docs/site-map/shots.json`. Options: `--only <id,id>` to retake some, `--base-url`. Add `playwright` as a dev dependency of `frontend/` only if it does not disturb `package-lock.json` for others; otherwise keep it in `scripts/package.json` |
| `docs/site-map/img/*.png` | The 14 images, committed |
| updated `docs/site-map/index.html` | regenerated by `python report/tools/gen_sitemap.py` |
| `docs/worklog/WP-S.md` | what was done, passes run, anything that differs from this spec |

**Script rules**
- Context: viewport 1440 × 900, `deviceScaleFactor: 2`, `locale: "zh-TW"`, `timezoneId: "Asia/Taipei"`, `colorScheme: "light"`. Total `img/` size ≤ 8 MB; if a file is above 700 KB, reduce its scale factor to 1.5.
- **One browser context per role**, logged in through the real login form (accounts in README), so no logout between roles.
- Locators: `getByRole` / `getByText` using the Traditional Chinese labels; **never** Ant Design class names. After navigation wait for network idle **and** a page-specific visible element (table row, chart, product card), not a fixed sleep.
- Close toasts and tooltips before capturing; scroll to top; capture the viewport unless the page is clipped, then use a full-page capture.
- **Every shot asserts its page before saving** (for example, the menu shows the role's items and the page heading matches), so a login page or an error page is never saved under a role's name. On failure save the failing state to `report/tools/out/` (git-ignored) and exit non-zero.
- Re-runnable: running twice must not fail because data already exists.

**State preparation (before the script; idempotent)**
1. Fresh demo DB: `etl/init_db.py --reset`, `etl/load_clean.py`, `etl/seed_demo.py` against `petfeed` (check `DATABASE_URL` and `MONGO_DB` are **not** set to the stress DB).
2. Through the real API or UI (script helper), create: a dog pet with several weight records; one recommendation run for it; a household summary covering ≥ 2 pets; one pending transfer from `staff@` to `user@`; the `staff-pending` application stays pending; one government sync run.
3. **Pass B (shot 13 only):** restart the backend with `DATABASE_URL` and `MONGO_DB` pointing to `petfeed_stress`, run `--only admin-stats`, then restart the backend on `petfeed` again. The stress DB must exist (it is built by `etl/gen_synthetic.py --profile stress`, see README).

**Acceptance**
1. All 14 files exist, each page-assert passed, total size ≤ 8 MB. *(As built: width 1440 px (DPR 1; 1.5× came to 9.5 MB, over the cap), heights 900–2,047 px, total 5.1 MB.)*
2. No real personal data in any image (demo accounts and generated data only); no API keys, tokens or file paths visible.
3. Screenshots 2, 3 and 6 are shown with the attribution footer on the site-map page (it is in the page from Part 1).
4. Regenerated page: with the images in place, the Part 1 browser tests pass again and every image has `naturalWidth > 0` when its node is clicked.
5. The script is not required to run in CI; no existing test (`pytest backend/tests`, 448 passed) changes.

## 6. Hosting and links

Same as the DB viewer: `docs/site-map/` is served by GitHub Pages from `/docs` once the repo is public (README top lines explain the Pages setting). Expected URL: `https://maccaroni420.github.io/115-1_DB-final/site-map/`. Add a link line to `README.md` next to the DB viewer link, and print the URL as visible text in the report where the frontend is described (section 2.5), as well as a hyperlink.

## 7. Order and handoff

1. **Part 1** (web Claude) — **done 2026-12-10**: generator, tree, page with placeholders, tests, `shots.json` and `SHOTS.md`. A human reviews the tree and descriptions.
2. **Part 2** (agent or human) — **done 2026-12-11 by hand**: state preparation, screenshots, `WP-S.md`.
3. Update `README.md`, `docs/TEAM_GUIDE.md` and `report/報告要求與格式.md` to say the site map is done, and decide with the TA whether the report may then shrink its frontend section (`DB_VIEWER_SPEC.md` §12 lists the questions).

Estimates (working time of the worker, not including review): Part 1 about 30–45 minutes; Part 2 about 45–90 minutes by agent including one or two fix rounds, or about 15 minutes by hand.
