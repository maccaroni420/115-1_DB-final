# AGENTS.md — read this first

This repo is a **database-course final project** *and* an entry for the **Royal Canin "AI for Pets" competition**
(project name: 糧伴 / Gongban). **Status (2026-12-07): `docs/SPEC.md` work packages WP1–WP9 are implemented** (per-WP notes in `docs/worklog/`); what remains is listed in `docs/TEAM_GUIDE.md` §3 and SPEC §11 (WP10, contest polish). Read the spec for *why* things are the way they are before changing them.

## Order of authority (when documents disagree)
1. `db/ddl/01–04_*.sql` — the **DB v4 schema (30 tables, 16 triggers)**. Source of truth for tables/columns; deviations from the v4 design doc are in `docs/schema_deviations.md`.
2. `docs/SPEC.md` — what to build, in which order, with acceptance criteria. The DB viewer (WP-V) has its own spec: `docs/DB_VIEWER_SPEC.md`; the site map and screenshots (WP-S) have theirs: `docs/SITEMAP_SPEC.md` (Part 1, tree and clickable map, is done — `docs/site-map/`, notes in `docs/worklog/WP-S.md`; Part 2, the 14 screenshots, is open).
3. `docs/context/*` — background (data facts, v4 change log, competition rules, Royal Canin permission).
4. `README.md` (setup, demo accounts, how to run each part), `docs/TEAM_GUIDE.md` (who does what, code map), `docs/data_notes.md` (data provenance) — kept current as of 2026-12-07. `docs/worklog/*` are dated history: trust the newest entry (e.g. `A6-fix.md` supersedes the 1,117-row numbers in `WP9.md`).

## Non-negotiables
- **Do not commit Royal Canin–derived data** (`pipeline/data/clean/` product/ingredient/feeding/benefit/price files). `.gitignore` already enforces it. Never `git add -f` them.
- **Never rewrite, extend or cherry-pick official Royal Canin text.** Quote verbatim or omit. LLMs never choose products or compute portions.
- **Every screen/API response that gives individualized advice carries the disclaimer** (text in `docs/SPEC.md` §10), not just a footer.
- **Course rules shape the design:** soft delete via `status` (no hard deletes of business data), `ON DELETE RESTRICT` by default, hand-written SQL in `repositories/` (no ORM), transactions in `services/`, router→service→repository layering.
- Pipeline code in `pipeline/` belongs to the data owner: don't change its output format; if you find a data bug, report it (SPEC §5.4 lists known ones) and handle it in the loader. The data pack (the whole `pipeline/data/`, shared as a cloud folder — see README) is outside git; after the owner updates it, re-download and run `python etl/load_clean.py --reset`.
- UI strings and code comments: Traditional Chinese (Taiwan). Identifiers: English.

## Commands
See `README.md` §「安裝與啟動」. Tests: `python -m pytest backend/tests -q` must stay green (448 passed as of 2026-12-08 with the full data pack; tests that need the real data pack skip themselves when it is absent).
