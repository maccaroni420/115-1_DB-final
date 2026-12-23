# 糧伴 — Build Spec for the Implementing Agent

> **Status:** v1.0, 2026-12-05. Written by the data/DB owner (with an AI assistant) for a stronger coding agent.
> **Language:** English prose; Chinese product terms, UI strings and quoted text are kept exactly as they must appear.
> **Read first:** [`AGENTS.md`](../AGENTS.md). **Schema:** [`db/ddl/01–04_*.sql`](../db/ddl/) (DB v4, 30 tables) is the source of truth.
>
> **Implementation status (2026-12-07):** WP1–WP9 are done — how each was built and verified is in [`docs/worklog/`](worklog/); the current state of the code is described in `docs/TEAM_GUIDE.md`. Sections written in the future tense (§0, §4 "Delete when migrated", §11 work-package table, Appendix A) are the original plan and are kept as the record of intent; §5–§10 remain the **design reference** (data contract, trade-off register, engine rules, compliance) and were updated where the build changed them (e.g. §5.3 for the 2026-12-07 data-pack fix). Open items are in §12.
>
> **Competition phase (2026-12-13):** the course deliverables are done. Work for the Royal Canin competition is split into five work packages with their own specs — **[WP-AI](SPEC_AI.md)** (chat bubble that edits pet files, propose → confirm → commit), **[WP-CHECK](SPEC_CHECK.md)** (rule compliance audit + disclosure), **[WP-SYNC](SPEC_SYNC.md)** (fact register, figures, docs alignment), **[WP-RPT](SPEC_RPT.md)** (competition-version report: business, AI and database in balance, plus a security chapter) and **[WP-PITCH](SPEC_PITCH.md)** (proposal deck + 3-minute demo video, distinct from the course video). WP10 below is superseded by them.
>
> **Status (2026-12-23):** WP-AI is implemented (6 operations, propose → confirm → commit; the small evaluation still needs an API key). WP-CHECK stage 1 and WP-RPT R2 are done. Current numbers live in [`facts.md`](facts.md).

---

## 0. TL;DR

The repo already contains a working (26-table) system: FastAPI + raw-SQL repositories + PostgreSQL + MongoDB + React/antd, with 387 passing tests. The data owner has since finished the real-data pipeline (`pipeline/`) and redesigned the schema (**v4, 30 tables**). Your job, in priority order:

1. **Migrate the existing code in place to DB v4 and to the pipeline's data** (WP1–WP4). Delete what v4 makes obsolete.
2. **Deliver the database-course must-haves by 2026-12-14 23:59** (WP5–WP9): bulk synthetic data, ≥10 documented SQL/NoSQL features, index/perf experiments, concurrency demo, DB backup, README that works from a clean clone.
3. **Keep the project compliant** with the Royal Canin competition rules (§10) — these are acceptance criteria, not polish.
4. After 12/14: competition phase — WP-AI, WP-CHECK, WP-SYNC, WP-RPT, WP-PITCH (see the note at the top; WP10 is split among them).

**Design principle (do not break):** *rules and code decide; the LLM only communicates.* The LLM never picks products or computes portions.

---

## 1. Two audiences, one codebase

| | **Course** (資料庫管理 115-1) | **Contest** (Royal Canin "AI for Pets", track 收容) |
|---|---|---|
| Deadline | **Report + system + video: 2026-12-14 23:59:59**; live demo 12-16. Late: ≤6 h ×0.9, 6–24 h ×0.5, >24 h ×0 | **Preliminary: proposal deck (PDF, official template, ≤15 body pages) + link to a ≤3-min demo video, due 2027-01-06 17:00.** Written review 01-07…01-27. Finals (Demo Day 2027-02-17): live pitch + demo; GitHub link on request |
| What it constrains | *Structure* (below) | *Topic & compliance* (§10) |
| Graded on | Scope/data realism 15 · DB design incl. NoSQL 15 · **performance & implementation 15** · UI & architecture 10 · video/demo 5 | Innovation, feasibility, responsible AI |

**Course structural requirements this spec is built around** (from the course brief):
- Client–server; frontend ↔ backend only via API; **≥2 frontend instances against one backend** showing correct data sync and **concurrency control**.
- Relational DB: **≥10 tables, ≥1 table with >10 000 rows**, real data where possible, realistic generated data otherwise; normalization analysis; indexes; transactions; **status columns / avoid DELETE and blanket CASCADE**.
- **Second DB: NoSQL** with a genuinely NoSQL-shaped workload and ≥1 analysis using it.
- Report (≤20 A4 pages) must contain: data dictionary, ER + relational diagram, normalization discussion, data provenance with row counts, **≥10 features with their SQL/NoSQL (≥5 operational, ≥5 analytical, ≥1 NoSQL)**, index + query-optimization analysis (they suggest millions of rows), transaction & concurrency handling.
- Submission: GitHub code + **DB backup file** + README with install steps (**TA install failure costs up to 10 points**).
- The grader's example report stresses *discussion of trade-offs* (e.g. a deliberate 2NF violation justified by a query, delete policy, lock strategy, measured before/after timings). **§6.3 lists the trade-offs to record; keep them accurate as you implement.**

---

## 2. Priorities

| Tier | Meaning | Items |
|---|---|---|
| **P0** | Must be done and green by **12-12** (freeze), submit **12-14** | WP1–WP9, compliance (§10), README from clean clone |
| **P1** | Competition preliminary, due 2027-01-06 | WP-AI, WP-CHECK, WP-SYNC, WP-RPT, WP-PITCH (specs: `SPEC_AI.md`, `SPEC_CHECK.md`, `SPEC_SYNC.md`, `SPEC_RPT.md`, `SPEC_PITCH.md`). Replaces the old WP10 |
| **P2** | Stretch / finals only | Daily scheduled sync, Docker Compose, demo-day rehearsal |

**Out of scope (do not build):** ordering/checkout/stock, diagnosis or treatment advice, food-transition plans, wet+dry *mixing* recommendations (data is loaded, logic is not), price history, owner-consent tables, editing of official product data in the UI.

---

## 3. Decisions already made

| # | Decision | Source |
|---|---|---|
| D1 | Aim for the **course deadline first**; contest second. | owner |
| D2 | **Migrate in place.** The code is days old — if a module is wrong for v4, rewrite or delete it rather than patching around it. Keep the layering (router → service → repository), the test style and the frontend skeleton. | owner |
| D3 | **Use the `pipeline/` output as the data source.** `etl/rc_scrape.py`, `rc_parse.py`, `rc_load.py`, `seed_reference.py`, `tests/test_rc_parse.py`, `data/curated/{areas,breeds,conditions,product_rules}.json` and **all simulated prices** are removed. | owner |
| D4 | **No Royal Canin–derived data in git.** Share it as a zip "data pack" (§5.5). Government data and our seed tables may be committed. | owner |
| D5 | Rule thresholds/coefficients are shown as **"provisional, pending review"** in UI and docs until a qualified reviewer signs off. | owner |
| D6 | **Two data profiles:** `demo` (real data only + a few demo accounts/pets) and `stress` (demo + bulk synthetic rows). *Interpretation made by the assistant:* the course requires a >10 000-row table and a backup file, and the real data alone has none (largest real table: `shelter_animal`, 8 726 rows) — so **the course DB backup is a `stress` dump**; the contest demo uses `demo`. | owner + assistant |
| D7 | If `FEEDING_GUIDE` / `PRODUCT_PAIR` are easy to use, use them: feeding guide is core (§7); official pairing is displayed on the product page (P1, cheap). | owner |
| D8 | LLM conversational intake was a **stretch goal** (P2) — **now implemented as WP-AI** ([SPEC_AI.md](SPEC_AI.md)). LLM remains optional: no API key ⇒ template text, identical recommendations. | owner |
| D9 | `PRODUCT_BENEFIT` text is shown **verbatim, filtered by a deny-list, with source attribution** (§10.3). | assistant (delegated) |
| D10 | **Official product data is read-only in the UI** (feeding guide, ingredients, benefits, pairs, composition). Admin keeps: product core fields, packages (status/price), product↔condition, product↔breed, status toggles, conditions, accounts, applications, sync. *Rationale:* competition forbids altering official info; loaded from the pipeline, not typed by hand. | assistant |
| D11 | The **government sync** (Admin button, `etl/gov_sync.py`, advisory-locked, `mark_unlisted`) is kept — it is good concurrency material — but its normalization **must match `pipeline/clean_shelter.py`** (§5.4 traps). Initial load comes from the pipeline CSVs, not from `gov_sync`. | assistant |
| D12 | `PET.expected_adult_weight_kg` is allowed for **cats too** (deviation from the v4 doc; the DDL already reflects it) because two kitten wet foods key their tables on it. Only `adult_size` stays dog-only. | assistant, verified on data |
| D13 | **Rules file is bumped to `rules-v3`**: 16 of 35 rules in `rules-v2.json` reference condition codes that do not exist in the v4 seed (§7.3). | assistant, verified on data |

---

## 4. Target architecture & repo layout

Unchanged stack: React 18 + Vite + TS + antd + TanStack Query · FastAPI + psycopg 3 (**hand-written SQL, no ORM**) · PostgreSQL 16 · MongoDB 7 · Claude API (optional, model `claude-haiku-5-5` already configured).

Layering rules (keep): `routers/` = HTTP only, no SQL · `services/` = business rules **and transaction boundaries** · `repositories/` = all SQL, one statement per function, no commit. Errors: CHECK/trigger violation → 422, unique/concurrency conflict → 409, otherwise `AppError`; body `{"error":{"code","message"}}` with Chinese `message`.

```
pipeline/                 (data owner's; do not change output formats)
  fetch_*.py clean_*.py match_prices.py run_all.py seed/
  data/clean/             gov + seed files committed; Royal Canin–derived files ignored (data pack)
db/
  ddl/01–04_*.sql         DB v4 — DONE, validated
  analysis/               (WP7) *.sql / mongo scripts, one file per feature, header comment = purpose
  perf/                   (WP8) benchmark scripts + results.md
  backup/                 (WP9) dumps — git-ignored
etl/
  common.py init_db.py    keep (applies db/ddl; --reset, --no-indexes); data loading is load_clean.py, bulk data is gen_synthetic.py
  load_clean.py           NEW (WP2) pipeline CSV → 30 tables
  gov_sync.py             KEEP, align normalization with pipeline (WP2)
  seed_demo.py            KEEP, adapt (demo accounts, one partner shelter, a few demo pets)
  gen_synthetic.py        NEW (WP5) --profile stress
backend/app/              keep structure; see Appendix A for per-file actions
  rules/rules-v3.json     NEW (replaces rules-v2.json)
frontend/src/             keep structure; see Appendix A
docs/
  SPEC.md                 this file
  DB_VIEWER_SPEC.md       WP-V: interactive ER / Data Dictionary viewer (spec)
  db-viewer/              (WP-V) generated viewer page, served by GitHub Pages
  SITEMAP_SPEC.md         WP-S: page tree, clickable map and screenshots (spec)
  site-map/               (WP-S) generated site-map page + img/ screenshots, served by GitHub Pages
  context/                background (data insights, v4 change log, competition rules, RC reply)
  reference/load_clean_prototype.py   throwaway loader that proved the DDL (WP2 may reuse its mapping)
```

Delete when migrated: `etl/rc_scrape.py rc_parse.py rc_load.py seed_reference.py`, `backend/tests/test_rc_parse.py`, `backend/app/rules/rules-v2.json`, `data/curated/{areas,breeds,conditions,product_rules}.json`. Keep `data/curated/demo_accounts.json`. `data/raw/gov/animals_20261116.json` (8 747 rows) stays as the `gov_sync --from-file` test snapshot.

---

## 5. Data

### 5.1 Sources & provenance (needed verbatim in the report)

| Data | Source | Rows (real) |
|---|---|---|
| area, shelter, shelter_animal (dogs/cats only) | 政府資料開放平臺「動物認領養」 via `pipeline/fetch_shelter.py` (snapshot 2026-12-03: fetched 8 741, kept 8 726 = 5 978 dogs + 2 748 cats, skipped 15, rejected 0) | 22 / 33 / 8 726 |
| product, package, size, ingredient(+allergen), feeding guide, benefit, pair, product↔condition/breed | Royal Canin Taiwan public site via `pipeline/fetch_rc.py` + `clean_rc.py` | 106 / 180 / 95 / 170 (+42) / 1 151 loaded of 1 215 (the pre-2026-12-07 pack loaded 1 117, see §5.3) / 360 / 108 / 33 / 29 |
| package prices | PChome 24h search API via `fetch_pchome.py` + `match_prices.py` (single source, median, reference only) | 144 of 180 packages priced; 93 of 106 products have ≥1 price |
| breed, condition | **our seed tables** (`pipeline/seed/`), condition vet-referral list is *unreviewed* | 36 / 26 |
| accounts, pets, records, recommendations, … | **generated** (demo fixtures or `stress` profile) — never presented as real | — |

### 5.2 `etl/load_clean.py` contract (WP2)

CLI: `python etl/load_clean.py [--clean-dir pipeline/data/clean] [--reset]`. Requires empty or `--reset` DB with `db/ddl/01–04` applied (use `etl/init_db.py --reset`). One transaction; **idempotent** (re-running on a loaded DB must either no-op or fail clearly); prints a count table; non-zero exit on any unexpected skip. Natural keys → surrogate ids via dict lookups: `rc_item_code→product_id`, `ingredient_name→ingredient_id`, `breed_code→breed_id`, `condition_code→condition_id`. After loading, `setval` all identity sequences. A working throwaway implementation of the full mapping is in `docs/reference/load_clean_prototype.py` (already executed against the real files — counts below are its output); **rewrite it properly**, don't ship it.

| CSV | → table | Notes |
|---|---|---|
| area, shelter | `area`, `shelter` | `partner_status` is `NONE` for all 33 |
| sync_log | `sync_log` | 1 row (id 1). Animals get `last_sync_id = 1` |
| shelter_animal | `shelter_animal` | 8 726; blanks → NULL |
| breed | `breed` | drop `aliases` (used only by the pipeline) |
| condition | `condition` | `vet_referral` TRUE/FALSE strings |
| ingredient, ingredient_allergen | `ingredient`, `ingredient_allergen` | drop `lang`; 170 / 42 |
| product | `product` | `.strip()` names; drop `lifestages, density, retailers, legal_heading, range_code, energy_basis, analysis_raw, product_destination, pack_summary, detail_available` |
| product_size / benefit / breed / condition / ingredient | `product_size / product_benefit / product_breed / product_condition / product_ingredient` | 95 / 360 / 29 / 33 / 1 481 |
| product_mixfeed | `product_pair` | **108 of 109** — one pair points to partner `2444` (not among the 106); skip, count, report |
| product_package | `product_package` | 180; `net_weight_g` is a generated column — do not insert it |
| feeding_guide | `feeding_guide` | **only `parse_status = OK`**; see §5.3 |

**Expected load result** (acceptance test `test_load_clean_counts`): area 22 · shelter 33 · sync_log 1 · shelter_animal 8 726 · breed 36 · condition 26 · ingredient 170 · ingredient_allergen 42 · product 106 · product_size 95 · product_benefit 360 · product_pair 108 · product_breed 29 · product_condition 33 · product_ingredient 1 481 · product_package 180 · **feeding_guide 1 117**.

### 5.3 Feeding-guide loading rules

`guide_no` = 1..n per product in CSV order. `source_text` = `cell_raw` plus ` (cup_text)` when present. Of 1 215 cells: 1 152 `OK`, 37 `EMPTY`, 26 `PARTIAL`. Loaded **1 151** (data pack since 2026-12-07; the earlier pack loaded 1 117 — see the product-3000 note below): 1 `OK` cell is `DRY_ONLY` with no gram value (violates `ck_guide_mode_portion`) → skip and count; 4 `OK` cells (product 2522, e.g. raw `70-67`) have the range written high→low → **swap min/max**, keep raw text in `source_text`, count. Content-duplicate detection is the loader's job (no UNIQUE, by design — §6.3 #3). **Product 3000 (MNP) history (A6):** its page holds two sub-tables in one `<table>` (「只餵乾糧」, then 「乾濕換餵 每日1/2包…濕糧 85 g」); rows are puppy age in months, columns are expected adult weight, header 「幼犬幾個月/公斤」. The pre-2026-12-07 pack mislabelled 34 `OK` cells (age in `body_weight_kg_min`, expected weight missing, second block marked `DRY_ONLY`) because `parse_guides` (1) read a header with both 月 and 公斤 as kg and (2) ignored a second header row; the loader's guard `_header_not_parsed` skipped those 34 rows, so MNP had no feeding table and every puppy got the same formula value (78 g). **Fixed in `pipeline/clean_rc.py` on 2026-12-07** (see `pipeline/README.md`; regression test `backend/tests/test_pipeline_parse_guides.py`) and the data pack was switched the same day: product 3000 now has 17 `DRY_ONLY` + 17 `MIXED` (`wet_pouch` 0.5) `OK` cells with age and expected weight filled, plus 6 `PARTIAL`; **only these 40 rows of `feeding_guide.csv` changed**. The guard stays as a safety net (0 rows skipped with the current pack). Engine check on the loaded data: 4 months / expected 5 kg → 110 g `GUIDE` (was 78 g `FORMULA`); 4 months / 2 kg → 55 g; 6 months / 7 kg → 141 g — equal to the official table.
Coverage after load: **86 products have ≥1 guide row; 20 have none** (→ formula fallback); 26 `PARTIAL` cells are excluded (8 products affected; they fall back to the formula for pet states those cells would have covered). Loaded rows by mode: `DRY_ONLY` 841 · `WET_ONLY` 102 · `MIXED` 208 (MIXED is ignored by the v1 engine).

### 5.4 Known data traps (handle in code; report to data owner if they change)

| Trap | Where | Handling |
|---|---|---|
| `animal_update` blank in 2 009 rows | gov data | `source_updated_at` ← `animal_createtime` ← `animal_opendate` |
| `animal_closeddate` = `2999-12-31` everywhere | gov data | → NULL |
| `cDate` differs per row | gov data | do **not** use as sync time |
| breed is free text, 76 spellings; 46 animals (~0.5 %) unmapped | gov data | map via `breed.aliases` / `variety_map.csv`; fallback `other_dog`/`other_cat` |
| `age` blank 246 rows | gov data | keep NULL = unknown |
| no body weight / birth date in gov data | gov data | staff must supply when filing a PET |
| product name has trailing space | `product.csv` | strip |
| pair → missing partner `2444` | `product_mixfeed.csv` | skip + count |
| 1 `OK` DRY_ONLY cell without grams; 4 reversed ranges; (old pack only) 34 `OK` cells of 3000 with age/expected-weight in the wrong columns | `feeding_guide.csv` | §5.3 |
| 1099 (MNPW, wet) has only a `MIXED` table | `feeding_guide.csv` | MIXED ignored in v1 (§7.4) → formula, by design |
| ~25 English-only ingredient names; 15 `origin_unspecified`; **4 products with no ingredients** | ingredient data | §7.2 allergy rules |
| `animal_closeddate`/status: dataset only contains `OPEN` | gov data | `gov_sync` marks animals that vanish from a full fetch (`mark_unlisted`) |

**Suggested pipeline fixes (owner's call, not yours):** normalize reversed ranges in `clean_rc.py`; drop dangling `product_mixfeed` rows; mark the grams-less OK cell `PARTIAL`. (Done 2026-12-07: the product-3000 parsing fix, §5.3.)

### 5.5 Data pack & git policy (D4)

`pipeline/data/clean/*` is git-ignored **except** government/seed files (see `.gitignore`); `pipeline/data/raw/` is ignored entirely. Everyone else obtains **the whole `pipeline/data/` folder** (shared as a cloud folder) (`clean/` including the Royal Canin–derived files such as `product*.csv, ingredient*.csv, feeding_guide.csv, price_*.csv, pchome_listing.csv, unmatched_pchome.csv, packages_without_price.csv, rc_qa.json, price_qa.json, ingredient_review.csv`, plus `raw/`) from the cloud link in the README and places it under `pipeline/`. With `raw/` present the `test_gov_sync` parity test also runs. **README must describe this step and `etl/load_clean.py` must fail with a clear message if the pack is missing.** Never `git add -f` those files; never commit `pipeline/.env` (holds a Royal Canin front-end key).

### 5.6 Profiles

* **`demo`** — what `README` quick-start produces: `init_db --reset` → `load_clean` → `seed_demo`. Real reference data + 33 shelters + 8 726 real animals + demo accounts (`data/curated/demo_accounts.json`; password `petfeed-demo-2026`) + **≤ 20 hand-made demo pets** with weights/conditions/diet so every screen has content. Partner shelter for the demo: 臺北市動物之家 (find its `shelter_id` by name, don't hard-code).
* **`stress`** — `python etl/gen_synthetic.py --profile stress --seed 115` on top of `demo`. Deterministic (fixed seed), uses `COPY`, finishes in minutes. All synthetic accounts use e-mail `…@synthetic.petfeed.test` so they are identifiable and removable. Targets (adjust if infeasible, but keep ≥ the course minimums and say so in the report):

| Table / collection | Target | Realism rules |
|---|---|---|
| account | ~5 000 USER, ~200 STAFF over partner shelters | STAFF.shelter_id valid; partner shelters set APPROVED with matching `shelter_application` |
| pet | ~50 000 | birth dates/sexes/neutering consistent with species; breed→species consistent; owner XOR shelter |
| **pet_record** | **≥ 1 500 000** | weight follows species/size growth curves + noise, monotone-ish for puppies; BCS correlated with weight drift |
| pet_condition / diet_record / feedback | ~60k / ~80k / ~100k | conditions only from seeded codes; diet products respect species |
| adoption_transfer | ~20 000 | status mix incl. PENDING/ACCEPTED/REJECTED/CANCELLED; at most one PENDING per pet |
| **recommendation(+item, condition)** | ≥ 20 000 | **must be produced by calling the real engine code path** (in-process, not HTTP); never random product assignment |
| group_summary(+pet) | ~2 000 | via the real summary service |
| MongoDB `events` | ≥ 300 000 | long-tail popularity; evening peak; exam-season bumps |

Synthetic data is *always disclosed* as synthetic in the report; analysis conclusions on it are stated as illustrative (the example report does this honestly — copy that tone).

---

## 6. Database (v4)

### 6.1 State

`db/ddl/01–04` **are done and validated** (applied to PostgreSQL 16.15; all 30 tables created; the real data loaded through them; negative tests for the new CHECKs/triggers fail as intended). Do not re-derive; extend only with a reason recorded in §6.3.

Tables (30): `area shelter account shelter_application sync_log shelter_animal | breed condition ingredient ingredient_allergen | product product_size product_benefit product_pair product_breed product_condition product_ingredient product_package feeding_guide | pet adoption_transfer pet_record pet_condition diet_record | recommendation recommendation_item recommendation_condition feedback group_summary group_summary_pet`.

### 6.2 What changed vs the 26-table code (the migration surface)

`product` (−weight range, +model_code/environment/nfe/composition_raw/additives_text/source_url, `kcal_per_kg NOT NULL`) · `product_package` (+unit_weight_g/unit_count, generated `net_weight_g`, `list_price decimal(8,2)`, price_basis/source/observed_at, sku 14) · `feeding_guide` (rewritten: ranges, feed_mode, body_condition, wet_pouch) · `ingredient` (+origin_unspecified, −allergen_group) · `breed` (+breed_code) · `pet` (+expected_adult_weight_kg, +environment) · `recommendation_item` (+`portion_basis` GUIDE|FORMULA; `daily_grams` int → `decimal(6,1)` to match `diet_record.daily_grams`, TA feedback (1); the engine still rounds to whole grams) · new `product_size`, `ingredient_allergen`, `product_benefit`, `product_pair`. Trigger changes: new `trg_product_size_species`, `trg_product_pair_rules`; `trg_product_species_locked` also covers size/pair; `trg_pet_adult_size` now dog-only for `adult_size` only. Constraint change: `ck_package_price_fields` (all four price columns present or all absent), `ck_guide_*` (§5.3).

### 6.3 Trade-off register — **record these accurately in the report** (course grades the discussion)

| # | Choice | Alternative | Why / cost | Normal-form angle |
|---|---|---|---|---|
| 1 | **Gov mirror vs platform data**: `shelter_animal` (sync-owned, overwritten) and `pet` (user-owned) are separate, linked 1:1 by `pet.source_animal_id UNIQUE` | One table, flag column | Sync must never clobber staff-entered health data; PET exists without a gov record | No redundancy; two independent entities |
| 2 | **Values-at-event snapshots**: `recommendation.*_used`, `recommendation_item.daily_grams/reason/rule_code`, `group_summary_pet.(rec_id,product_id)` | Recompute from current pet/product | A recommendation must be reproducible/auditable after the pet's weight or the rules change | Looks like transitive redundancy (`weight_kg_used` ≈ latest `pet_record`) but is a *different attribute* (value at time *t*); not an FD of the pet |
| 3 | **`feeding_guide` = one wide row per official cell with nullable range dimensions**, no UNIQUE | EAV, or one table per dimension, or normalised "guide → dimensions → portions" | 6 table layouts, ranges, NULL = "dimension not applicable"; UNIQUE with NULLs doesn't work (v3 used `NA`/0 sentinels). Duplicate check moved to loader | PK `(product_id, guide_no)`; all attributes depend on whole key → BCNF holds, but "which dimension applies" is enforced by CHECKs, not by structure |
| 4 | **Price stored in `product_package`** (4 nullable columns, all-or-none CHECK), latest only | `price_history` table | Course/competition need current reference price only; one source | Mild: price attributes describe the package; the all-or-none CHECK expresses a multivalued-ish dependency |
| 5 | **`net_weight_g` generated** from `unit_weight_g × unit_count` | Plain column | Derived value stored for fast per-gram price queries, cannot drift | Redundancy removed by DB, not by decomposition |
| 6 | **`ingredient_allergen` M:N** | `allergen_group` column on ingredient | One ingredient can cover several groups (e.g. 水解動物蛋白（家禽、魚肉） → POULTRY+FISH) | Fixes a 1NF/4NF violation (multivalued attribute) |
| 7 | **`product_size` table** instead of weight min/max | Range columns | Official sizes are 5 fixed categories, not continuous | Multivalued attribute → own relation |
| 8 | **`condition` shared** by pets and products with `category`/`vet_referral`, guarded by triggers (`trg_product_condition_rules`, `trg_condition_locked`) | Separate vocabularies | One vocabulary lets rules join pet needs to product claims | Single entity; cross-table rules need triggers |
| 9 | **Rules in versioned JSON** (`rules-v3.json`), `recommendation.model_version` + `rule_code` record what ran | Rules in DB tables, Admin-editable | Reviewable in git, unit-testable, immune to UI edits; cost: not changeable at runtime | — |
| 10 | **Which rules live in the DB**: 16 triggers for cross-table integrity (role checks, species match, partner-shelter filing, deferred outcome↔items consistency); **state transitions live in services** (accept transfer ⇒ move pet, approve application ⇒ update shelter+account) | All in triggers / all in app | Triggers guarantee integrity even for ad-hoc SQL; transitions need locks and are easier to test in services | — |
| 11 | **Expected-adult-weight vs size consistency is validated in the service, not a trigger** | Trigger with hard-coded kg ranges | Ranges are a versioned rule parameter (`dog_size_kg`); a trigger would be a second source of truth | — |
| 12 | **Soft delete** via `status`; FKs `ON DELETE RESTRICT`, `CASCADE` only for pure parts (`product_*` detail rows, `pet_record`, `pet_condition`, `diet_record`, `recommendation_item/condition`, `ingredient_allergen`) | CASCADE everywhere | Course explicit; preserves history (a deleted pet account must not erase recommendations) | — |
| 13 | **Group summary totals are computed on read**, not stored; the snapshot (`group_summary_pet`) stores only which recommendation/product was chosen; reuse of a recommendation within 24 h | Store totals | Totals derive from items + current prices; storing invites inconsistency | Avoids derived-data redundancy |
| 14 | **Mirror tables keep gov IDs as PK**; others use `GENERATED BY DEFAULT AS IDENTITY` (explicit ids allowed for bulk load); `rc_item_code` is a unique alternate key | Surrogate everywhere | Idempotent sync upserts; bulk load of synthetic data | — |
| 15 | **Partial & covering indexes** (`WHERE status='ACTIVE'`, `INCLUDE (weight_kg)`) | Plain indexes | Smaller, index-only latest-weight scans (WP8 measures it) | — |
| 16 | **MongoDB `events`** for behaviour logs | PostgreSQL table | Append-only, heterogeneous fields per event type, analysis-only, not part of any business transaction; write failure must never fail a user action | — |

### 6.4 Concurrency & transaction inventory (keep; tests exist — all must stay green)

Accept transfer vs cancel (`SELECT … FOR UPDATE` on transfer row) · two PENDING transfers for one pet (`uq_transfer_one_pending`) · two staff filing the same gov animal (`pet.source_animal_id UNIQUE` → 409) · two admins reviewing one application (row lock + PENDING check) · concurrent gov sync (`pg_try_advisory_lock`) · recommendation header+items atomic (single transaction + deferred constraint triggers) · pet access re-checked inside the write transaction (pet may have been transferred meanwhile). Recommendation compute runs under `REPEATABLE READ` (snapshot read) and **LLM calls happen outside any DB transaction** — keep both.

---

## 7. Recommendation engine (the core of the migration)

The existing `services/recommendation.py::_evaluate` is a **pure function** — keep that property; it is what makes golden tests and synthetic generation possible.

### 7.1 Pipeline (unchanged shape)

① collect snapshot → ② validate → ③ safety check → ④ hard filter + rules → ⑤ rank top 3 → ⑥ portion → ⑦ budget → ⑧ explain (template; LLM optional, validated) → ⑨ persist (one transaction).

**② Validation** — missing `weight_kg` ⇒ 422 `DATA_REQUIRED` (weight mandatory, never guessed). Young **dog** without `adult_size` ⇒ `DATA_REQUIRED`. Everything else unknown stays "unknown" (never imputed).
**③ Safety** — any ACTIVE pet condition with `vet_referral = true` ⇒ outcome `VET_REFERRAL`, **no products**, warning text, disclaimer. (8 seeded conditions; **list unreviewed → mark provisional**, D5.)

### 7.2 Hard filters (in `repositories/recommendations.CANDIDATES` + `_evaluate`) — all deterministic

1. `product.status='ON_SALE'`, same species, `age_min_month ≤ age ≤ age_max_month` (NULL = no upper bound).
2. `neutered_target='NEUTERED'` only if pet `neutered='T'` (unknown `N` ⇒ only `ANY`).
3. **Environment (new):** `product.environment='INDOOR'` only if `pet.environment='INDOOR'`; unknown ⇒ not offered.
4. **Breed-specific:** if the product has any `product_breed` rows, the pet's breed must be among them.
5. **Dog size (changed):** if the product has `product_size` rows, `size_used ∈ sizes`; no rows ⇒ no constraint. `size_used` = `pet.adult_size` for young dogs, otherwise derived from current weight via `rules.size_of_weight` (existing behaviour). Cats: no size filter.
6. **Allergy (changed):** pet allergen set = `allergen_group` of its ACTIVE ALLERGY conditions. Exclude a product if any of its ingredients has a row in `ingredient_allergen` whose group is in that set, **or if the product has no `product_ingredient` rows at all (4 products) and the pet has any allergy**. Ingredients with `origin_unspecified = true` ⇒ **warning only** ("含來源未標示的成分，過敏寵物請留意"). *Delete the regex-based `unknown_source_keywords` mechanism; use the flag.*
7. Specialized-first / generic-fallback via rules (§7.3).
8. Must yield a portion (guide or formula) — else excluded as `no_portion`.
9. Budget (if given): products with no price are excluded (`no_price`); `monthly_cost = round(daily_grams × 30 × per_gram)`, `per_gram = min(list_price / net_weight_g)` over ON_SALE priced packages (`DERIVED_PER_UNIT` rows are already per-unit with `unit_count=1`, same formula). Without a budget, unpriced products are still recommended and cost shows "無參考價".

Exclusion counters (`size, allergy, rule, no_portion, no_price, over_budget` + new `environment`) are returned with the response, not stored.

### 7.3 Rules (`rules-v3.json`)

Keep the file format of `rules-v2.json` (priority, `when.species`, `when.has_condition`, `select.product_condition | generic`, `exclude_products`). **Regenerate the rule list from the v4 condition seed:** the real seed has exactly 9 special-need codes — `weight_management, digestive_support, skin_and_coat_support, urinary_support, tendency_to_beg_for_food, appetite_stimulation, oral_dental_hygiene, hairballs, pregnant` — and only 33 product↔need links. `rules-v2.json` has 35 rules, of which **16 reference codes that don't exist** (`joint_support, adaptation_to_stressful_situations, food_sensitivities, obesity, chronic_gastritis, atopic_dermatitis, osteoarthritis, periodontal_disease` — rules `*_JOINT_01, *_STRESS_01, *_SENSITIVE_01, *_OBESITY_01, *_GASTRO_01, *_ATOPIC_01, *_ARTHRITIS_01, *_PERIODONTAL_01` for DOG and CAT). Keep the 19 valid ones, drop the 16, set `version: "rules-v3"`, keep `forbidden_words`, `warnings`, `energy` blocks (energy coefficients are **provisional**, D5), and drop `unknown_source_keywords`.
**Test:** every `condition_code` referenced by any rule exists in the DB; every non-generic rule selects ≥1 product of its species (or is listed in an explicit allow-list with a reason).

Semantics (unchanged): a pet with needs gets products linked to those needs first, generic products last; a pet with no needs only gets generic products (74 of 106 are generic).
**Ranking keys, in order:** rule priority ↑ → number of matched needs ↓ → preferred category match → currently eating it (open `diet_record`) → past acceptance ≤ 2 ranks lower (not excluded) → lower monthly cost (unpriced last) → name. Top `top_n = 3`.

### 7.4 Portion algorithm (rewrite `grams_from_guide`; formula stays as fallback)

Result = `(grams:int, portion_basis: 'GUIDE'|'FORMULA')`. Never return a portion from a guide row the pet's state doesn't fit.

**Row eligibility** for product *P* and pet state:
- Feed mode by category: `DRY`/`MILK` → rows `DRY_ONLY`; `WET` → rows `WET_ONLY`. **`MIXED` rows are ignored in v1.**
- Body condition: if `bcs_used = 'OVER'` → rows with `body_condition='OVER'` **only** (the pack's `OVERWEIGHT` label is mapped to `OVER` by `etl/load_clean.py`, so the guide and `pet_record.bcs` share one domain); if *P* has none ⇒ no guide (→ formula, which applies `bcs_factor`). Otherwise rows with `body_condition IN ('IDEAL','NA')`.
- Life stage young (age < `life_stage.young_max_month`): rows with `age_month_min IS NOT NULL`; adult/senior: rows with `age_month_min IS NULL`.
- Activity (adult rows): rows whose `activity_level` = pet's level; if none, rows `NA`; if none, `MEDIUM` (existing fallback chain).

**Interpolation.** Pick the x-axis dimension present in the eligible rows: `expected_adult_weight_kg_*` (young) → x = `pet.expected_adult_weight_kg`, else for dogs `rules.dog_size_kg[adult_size].expected`, else none ⇒ no guide; else `body_weight_kg_*` → x = current weight; age-only tables → constant. For young pets first choose the **age bucket**: the `(age_month_min, age_month_max)` interval containing the pet's age, else nearest by distance, tie → younger.
Each row is an interval `[lo, hi]` with `hi = coalesce(max, min)` and value `y = mean(dry_g_min, coalesce(dry_g_max, dry_g_min))` (dry) or `wet_pouch × unit_weight_g` (wet; all packages of a wet product share one `unit_weight_g` — verified for all 33). If x lies inside a row's interval ⇒ that row's `y`. Else linear interpolation between neighbouring rows' midpoints. **x outside the table's overall range ⇒ no guide** (→ formula; never extrapolate). Round half-up to int; must be ≥ 1.

**Formula fallback** (as implemented): `MER = 70 × kg^0.75 × life_stage_factor × activity_factor × bcs_factor`; grams = `MER / kcal_per_kg × 1000`; coefficients from `rules-v3.json` (**provisional**). Keep the 20 % guide-vs-formula cross-check as a *logged warning only*. For the 20 products without any guide row the formula is the only path — the UI must say so (`份量依據：熱量公式估算（暫定）` vs `官網餵食表`).

Store `portion_basis` on every `recommendation_item`. Expose it in the API.

### 7.5 Warnings (keep, extend)

Keep all existing `warnings_for` messages (vet referral, health, life stage, BCS, weight change >10 % in 30 d, unknown neutering, transition advice, pregnancy). Add: formula-based portion ⇒ "份量由熱量公式估算，建議向獸醫師確認"; origin-unspecified ingredient with allergy (above). Thresholds marked 暫定 stay marked.

### 7.6 Group summary (`services/summary.py`)

Behaviour unchanged (per-pet recommendation reused if ≤ 24 h old with identical inputs; greedy set cover to minimise distinct products; totals computed on read; vet-referral and missing-data lists; AI-written text validated, fallback template). v4 adjustments: per-gram price via `list_price/net_weight_g`; **if some chosen products lack prices, show cost as a partial total with an explicit "部分產品無參考價，總額僅供參考"**; wet foods are summed in grams (optionally also "約 N 包/罐" using `unit_weight_g`, P1).

---

## 8. LLM usage (optional, validated)

Existing `services/reason_writer.py` stays: LLM only turns **given facts** into sentences; output is validated (forbidden words, product names and numbers must match facts; length ≤ `MAX_REASON`), one retry, then template fallback; `recommendation.model_version` = `rules-v3` or `rules-v3+llm`. Calls happen outside DB transactions, 20 s timeout (`LLM_TIMEOUT`, raised from 8 s in WP-AI), no key ⇒ template.
v4 additions: facts now include `portion_basis`; any **quoted benefit text** must be an exact substring of an allowed `product_benefit.description/label` (validator) — the LLM may *select/connect* but never paraphrase official text (§10.3).
**Conversational data entry — implemented as WP-AI** ([SPEC_AI.md](SPEC_AI.md), [worklog](worklog/WP-AI.md)): LLM converts free text to a structured *proposal*, code validates and resolves every entity, **the user confirms before anything is written** (propose → confirm → commit). Proposals live in a MongoDB collection; no PostgreSQL schema change.

---

## 9. API & frontend changes

Keep all existing endpoints and role guards; adapt payloads. Existing behaviour is documented in `docs/TEAM_GUIDE.md` §6–7 (still accurate for routes). Changes:

| Area | Change |
|---|---|
| `GET /products`, `/products/{id}` | Drop `weight_min_kg/weight_max_kg`; return `sizes[]`, `model_code`, `environment`, `source_url`, packages with `unit_weight_g, unit_count, net_weight_g, list_price, price_basis, price_source, price_observed_at`, ingredients with `allergen_groups[]` + `origin_unspecified`, **benefits (filtered, §10.3)**, **`official_pairs[]`** (name + category of partner), conditions, breeds. Never return `composition_raw` rewritten; if shown, verbatim |
| Product filters | add `environment`, `size`; allergen filter uses `ingredient_allergen` |
| `/pets` (create/update/get) | add `environment` (INDOOR/OUTDOOR/null), `expected_adult_weight_kg` (optional; if both it and `adult_size` set, service checks it lies within `dog_size_kg[adult_size]`; **dogs only for size, dogs+cats for weight**) |
| `/pets/{id}/recommendations` | items add `portion_basis`; response adds `excluded.environment`; disclaimer stays in payload |
| `/summaries` | partial-price flag (§7.6) |
| `/admin/products…` | remove write endpoints for feeding-guide and ingredients (D10); keep core fields, packages, conditions, breeds, status toggles; package payload uses v4 columns |
| `/admin/stats/{name}` (**new, WP7**) | de-identified aggregates from the analysis queries; frontend replaces the `ComingSoon` stats page |
| Frontend | `api/types.ts`, `api/workflow.ts`, `ProductListPage/DetailPage`, `AdminPages` (product form), `PetFormModal` (+environment, +expected weight), `RecommendTab` (show `portion_basis` badge, provisional marker, per-item disclaimer), `HealthTabs`, `labels.ts` |

Frontend keeps `sessionStorage` JWT so two tabs can log in as different users (course demo requirement).

---

## 10. Compliance (acceptance criteria — tests where possible)

Source: `docs/context/competition_rules.md`, `docs/context/royal_canin_reply.md`.

**10.1 Disclaimer.** Every screen/API response that gives individualized health/nutrition advice (single recommendation, comparison, group summary) must show **verbatim**:
> 本作品提供之資訊僅供輔助參考，不能取代獸醫師之診斷、治療或專業建議。貓犬之健康與營養需求可能因個體狀況而異，如有健康疑慮或需要調整飲食與照護方式，請諮詢合格獸醫師。

Not only in a footer/external link. (Constant exists in `services/recommendation.py::DISCLAIMER`; **test:** recommendation + summary responses contain it; frontend recommendation/summary views render it in the content area.)

**10.2 Positioning & wording.** The system is "資訊整理／照護提醒／輔助判斷／決策支持". It must not claim to diagnose, treat, cure or prevent; must not replace a vet; must not present outputs as certain/prescriptive; must never discourage vet visits. Keep the `forbidden_words` validator for all generated text; vet-referral conditions ⇒ no food recommended.

**10.3 Royal Canin text.** Official names/ingredients/nutrition/applicability are used **as published — never rewritten, extended or cherry-picked**; no implication of endorsement. `product_benefit` is displayed only after passing a **deny-list filter stored in `rules-v3.json` (`benefit_filter.deny_patterns`)** — starter patterns (measured on the real 360 rows): percentages `\d\s*[%％]`; research/statistics/satisfaction `滿意|臨床|研究|實證|證實|測試|調查|數據|統計`; disease/organ claims `預防|治療|治癒|疾病|症狀|腎|心臟|糖尿|結石|泌尿道?(?:疾|感染)|減少.{0,6}風險|降低.{0,6}風險`. These three groups remove 48 rows and leave **312/360, still covering all 106 products**. Show label + description verbatim with product-page link (`source_url`) and the attribution line; **never** show filtered-out rows; never feed them to the LLM. Review of the deny-list is **provisional (D5)**.
**Attribution line** (RC's required wording; must appear in any slide/video frame showing RC names/images, and on the product pages & recommendation view):
> 本簡報/影片所使用之產品名稱與圖片，均引用自 Royal Canin 官方網站及電商平台公開資訊，僅作為學術/競賽開發與成果展示之用途。

**10.4 Data policy.** No Royal Canin–derived data in the repo (D4). Permission covers retrieval/collection of public info and display in slides/video; **no republishing the dataset, no commercial use**. Prices are a single third-party reference (PChome), labelled with source and date. External resources to disclose in docs: gov dataset, RC public info, PChome prices, Claude API, open-source libraries.

**10.5 Animal welfare / privacy.** No surveillance-like features; Admin (also the food supplier) sees **only de-identified aggregates**.

---

## 11. Work packages (course P0 first)

Each WP lists what "done" means. Order matters; WP1→WP2→WP3 unblock the rest. Target dates assume the freeze on 12-12.

| WP | Work | Done when | By |
|---|---|---|---|
| **WP1** Setup & hygiene | Remove obsolete files (§4). `etl/init_db.py` applies `db/ddl` (keep `--reset`, `--no-indexes`). Update README quick start (`init_db → load_clean → seed_demo → run`) incl. the data-pack step. Windows/PowerShell instructions stay | clean clone + data pack ⇒ app runs in ≤10 steps | 12-06 |
| **WP2** Loader & sync | `etl/load_clean.py` per §5.2–5.3 with tests (`test_load_clean_counts`, idempotency, missing-pack message). `gov_sync.normalize` aligned with `pipeline/clean_shelter.py` (§5.4); **parity test**: same raw snapshot ⇒ same `(animal_id, shelter_id, kind, sex, bodytype, age, sterilization, status, open_date, closed_date, source_updated_at, breed)` as the pipeline output (tolerate the documented difference: `breed` is a pipeline-only normalization — map it too if cheap). `seed_demo` adapted | counts in §5.2 reproduced; sync tests green | 12-07 |
| **WP3** Engine v4 | §7 in full: CANDIDATES SQL, `_evaluate`, `grams_from_guide`, `rules-v3.json`, `portion_basis`, environment, allergy via `ingredient_allergen`, price per gram. **Golden tests** (below). Schema tests updated for new CHECKs/triggers | all engine tests green; no reference to removed columns | 12-08 |
| **WP4** API + frontend | §9. Old tests updated, not deleted, unless the feature is gone (D10). Keep 387-test coverage level; add tests for new behaviour. `npm run build` passes | full `pytest` + build green; every role's happy path clickable | 12-09 |
| **WP5** Stress profile | `etl/gen_synthetic.py` (§5.6); engine-generated recommendations; deterministic; documented volumes | table counts meet course minimums; re-runnable | 12-09 |
| **WP6** Concurrency demo | Re-verify the six scenarios (§6.4) after migration. Add `scripts/concurrency_demo.py` (N threads/processes → exactly one winner, rest 409) and optional `DEMO_TX_DELAY` env to hold locks for a two-tab live demo | script prints pass/fail; tests green | 12-10 |
| **WP7** Analysis | `db/analysis/`: **≥5 SQL analytics + ≥2 MongoDB**, one file each, header = purpose and *what decision it supports* (see list below); Admin stats page + `GET /admin/stats/{name}` for the de-identified ones | each runs on `stress` data in < a few s; results saved in `db/analysis/results.md` | 12-10 |
| **WP8** Performance | `db/perf/`: pick the 2–3 slowest/most-used queries, measure on `stress` data **before/after** indexes (`init_db --no-indexes` vs full) and across query formulations; `EXPLAIN (ANALYZE, BUFFERS)`, 5 runs, mean; write `db/perf/results.md` with tables ready to paste into the report | numbers + plan excerpts + one-paragraph interpretation each | 12-11 |
| **WP9** Delivery | `pg_dump -Fc` (stress) + `mongodump --archive --gzip` to `db/backup/` (git-ignored; distribution see §12-O1); README restore instructions; run README from a clean clone on a second machine/VM | TA can follow README without help | 12-12 |
| **WP10** Contest polish — **已拆分 (split 2026-12-13)** | ① attribution line in UI and ② official pairing block: **already done**, verified in WP-CHECK. ③ guard-rail / explanation-validation tests → WP-CHECK §3. ④ golden tests vs the official feeding finder → shrunk to ~20 combos, **optional**, WP-CHECK §6. ⑤ 3-min demo script → WP-PITCH §7 (the demo video is part of the *preliminary* submission). ⑥ Docker Compose → deferred to finals | superseded | — |
| **WP-AI** Chat assistant | [SPEC_AI.md](SPEC_AI.md) — bubble UI, proposal store (Mongo), LLM understanding + code validation, mini evaluation | steps AI-1…AI-6 | — |
| **WP-CHECK** Compliance | [SPEC_CHECK.md](SPEC_CHECK.md) — checklist C01–C21, tests, `docs/DISCLOSURE.md`, submission checklist | stage 1 after AI-3; stage 2 after the deck, video and report | — |
| **WP-SYNC** Repo alignment | [SPEC_SYNC.md](SPEC_SYNC.md) — `docs/facts.md`, regenerate figures, README/docs alignment (report moved to WP-RPT) | S1 now; S2+ after AI-4 | — |
| **WP-RPT** Competition report | [SPEC_RPT.md](SPEC_RPT.md) — rewrite the report for the competition: business / AI / database in balance, new security chapter, drop data dictionary and reflections, link from the deck appendix | R0 (sync with `main`) now; R1 business chapter; R2 AI/security/DB; R3 after AI-5; R4 final | — |
| **WP-PITCH** Proposal deck + demo video | [SPEC_PITCH.md](SPEC_PITCH.md) — official template, ≤15 body pages, AI usage statement, demo script | phases A/B/C | **2027-01-06 17:00 (hard)** |
| **WP-V** DB viewer (P0-optional) | Interactive ER diagram + Data Dictionary page in one HTML file, generated from `db/ddl`; full spec in [DB_VIEWER_SPEC.md](DB_VIEWER_SPEC.md) | tests in its §10 pass; a human has chosen the ER layout (§11) | 12-12 |
| **WP-S** Site map + screenshots (P0-optional) | Page tree and clickable map page (Part 1, no running app — **done 2026-12-10**), then 14 screenshots of the final frontend (Part 2, needs the app — **done 2026-12-11**, taken by hand at 1440 px wide); full spec in [SITEMAP_SPEC.md](SITEMAP_SPEC.md), notes in [worklog/WP-S.md](worklog/WP-S.md) | tests in its §4 pass; the 14 images exist and pass their page assertions (§5) | 12-12 |

**Golden tests for WP3** (put expected values in the test file with a comment on how they were derived; use a fixed small catalog built in `conftest`, *not* the Royal Canin data, so tests run without the data pack):
(a) adult dog, interpolation inside a weight table; (b) weight exactly on a range cell; (c) weight outside the table ⇒ FORMULA; (d) `OVER` pet with and without an OVER table; (e) puppy: age bucket choice + expected-adult-weight interpolation; kitten with `expected_adult_weight_kg`; (f) wet food: pouches × `unit_weight_g`; (g) allergy: excluded by group, excluded by missing ingredients, `origin_unspecified` ⇒ warning only; (h) INDOOR product vs unknown environment; (i) vet-referral ⇒ no items; (j) budget with unpriced product; (k) determinism: same input ⇒ identical ordered output; (l) every `rules-v3` code exists.
Plus a **data-backed smoke test** (skipped when the data pack is absent): load real data, run the engine for one pet of each species/stage, assert outcome `OK` and a portion in a sane range (e.g. 5–2000 g).

**Analysis ideas (pick ≥5 SQL + ≥2 Mongo; each needs a one-line "so what"; be honest that synthetic data limits conclusions):**
- SQL: (A1) weight-change anomalies per pet (`LAG` window, >10 %/30 d) → vet-attention list; (A2) acceptance ranking of products per condition (`feedback` × `pet_condition`, `RANK() OVER`); (A3) recommendation outcome mix per shelter (VET_REFERRAL / NO_MATCH rate); (A4) need-coverage gap — conditions with many pets but few linked products (`product_condition` vs `pet_condition`); (A5) adoption throughput per shelter per month and time-to-accept (`adoption_transfer`); (A6) share of recommendations by `portion_basis` per product → which products most need a vetted feeding table; (A7) monthly food cost per kg of body weight by category; (A8) shelter summary cost vs budget.
- Mongo: (M1) zero-result searches by filter combination; (M2) click-through by recommendation rank joined with SQL exposure counts; (M3) usage by hour × weekday (maintenance window).
**Admin stats** must stay de-identified (counts/ratios, no pet/owner identifiers).

---

## 12. Open items & risks (owner to resolve — implement the stated default meanwhile)

| # | Item | Default until resolved |
|---|---|---|
| O1 | **Course asks for the DB backup on GitHub; D4 forbids Royal Canin data in git.** A `stress` dump contains product data | **Resolved 2026-12-06 (owner): cloud link.** Dump + data pack shared via the same cloud folder, referenced in README; only `db/backup/*_manifest.json` is committed |
| O2 | Nobody with vet-nutrition expertise has reviewed the 8-item vet-referral list, energy coefficients, 10 %/30-day and 20 % thresholds, or the benefit deny-list | Shown as "暫定，待專業審核" (D5) |
| O3 | 26 `PARTIAL` feeding cells (8 products) | Excluded; formula fallback. Owner may hand-check against `rc_qa.json`. (The product-3000 puppy-table mis-parse was **fixed in the pipeline and the data pack switched on 2026-12-07**, §5.3; `petfeed_stress`, `db/backup/` and `db/analysis/results.md` must be regenerated from the new pack — steps in `docs/worklog/A6-fix.md`) |
| O4 | Only one price source (PChome); 13 products unpriced; 7 PChome-only models not imported | Reference price + source/date shown; unpriced excluded from budget comparisons only |
| O5 | The engine's `size_used` for adult dogs is derived from weight, but `product_size` is "adult size" — a young-adult dog (just past `young_max_month`) may be mis-sized | Existing behaviour retained; note in report |
| O6 | Data owner's suggested pipeline fixes (§5.4) | Loader handles them regardless |
| R1 | **9 days to submission.** Biggest schedule risks: WP3 (portion algorithm) and WP5 (generator volume/time) | Cut order if late: P2 → WP10 → M2/M3 → extra SQL analytics → frontend polish. **Never cut:** WP1–WP4, WP6, WP8, WP9, compliance |
| R2 | Existing tests assume 26-table fixtures (`conftest.py`) | Rewrite fixtures to v4 first; keep them independent of the data pack |

---

## Appendix A — change map (existing files → action)

**Backend** — `repositories/products.py`, `admin.py`, `recommendations.py`, `summaries.py`: rewrite SQL for v4 columns (packages, sizes, allergens, guide) · `repositories/pets.py`: + environment, expected weight; allergen reads move to `ingredient_allergen` · `repositories/reference.py`: breeds/conditions payloads (+`breed_code`) · `schemas/admin.py`, `schemas/pets.py`: new fields · `services/recommendation.py`: §7 (`_size_fits`→sizes, `grams_from_guide` rewrite, allergy, environment, `portion_basis`) · `services/summary.py`: price/partial logic · `services/catalog.py`, `admin.py`, `pets.py`: new payloads, D10 removals · `services/reason_writer.py`: facts + validator (§8) · `services/rules.py`: load `rules-v3.json`, benefit filter helper · `routers/admin.py`: remove guide/ingredient write routes, add `/admin/stats/{name}` · `config.py`, `main.py`: no change expected.
**ETL** — delete `rc_scrape.py rc_parse.py rc_load.py seed_reference.py`; add `load_clean.py`, `gen_synthetic.py`; adapt `seed_demo.py`, `gov_sync.py`, `init_db.py`.
**Tests** — rewrite `conftest.py` fixtures (v4); update `test_api_admin/catalog/pets/recommendations/summaries.py`, `test_schema.py`, `test_schema_rules.py`; delete `test_rc_parse.py`; add loader, parity, engine-golden, compliance, rules-v3 tests.
**Frontend** — `api/types.ts`, `api/workflow.ts`, `pages/public/ProductListPage.tsx`, `ProductDetailPage.tsx`, `pages/admin/AdminPages.tsx` (+ stats page), `components/PetFormModal.tsx`, `pages/pets/RecommendTab.tsx`, `HealthTabs.tsx`, `lib/labels.ts`.
**Data/docs** — `data/curated/`: delete four files, keep `demo_accounts.json` · README and `docs/data_notes.md`, `TEAM_GUIDE.md`, `schema_deviations.md` rewritten after migration (banners mark them stale).

## Appendix B — facts worth knowing before coding

* Real catalog: 106 products (dog 59 / cat 47; dry 71 / wet 33 / milk 2; on-sale 103); 180 packages; 74 generic products; 32 with ≥1 special need; 7 INDOOR; 4 NEUTERED-only; 29 breed-specific; dog size links 95.
* Wet products: 33; 26 have guide rows; 310 loaded guide rows use `wet_pouch` (102 `WET_ONLY` + 208 `MIXED`; fractions like `3+1/2` already parsed to 3.5). Cat guide rows keyed on expected adult weight exist only for two kitten wet foods (values 3/4/5 kg).
* Ingredients: 170 names, 40 touch an allergen group (42 links), a name can carry several groups.
* Prices: 144/180 packages, `PACKAGE` 135, `DERIVED_PER_UNIT` 9; all dated 2026-12-03.
* Local development DB ports from the README (`55432` Postgres, `57017` Mongo) are kept.
* Tooling used to validate the DDL: PostgreSQL 16.15, psycopg 3. Constraint/trigger error codes remain SQLSTATE `23514` with the rule name as constraint name (backend maps to 422).
