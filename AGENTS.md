# AGENTS.md — read this first

This repo is a **database-course final project** *and* an entry for the **Royal Canin "AI for Pets" competition**
(project name: 糧伴 / Gongban). You are most likely here to implement `docs/SPEC.md`.

## Order of authority (when documents disagree)
1. `db/ddl/01–04_*.sql` — the **DB v4 schema (30 tables)**. Source of truth for tables/columns. Already validated: applies cleanly and loads the real data.
2. `docs/SPEC.md` — what to build, in which order, with acceptance criteria.
3. `docs/context/*` — background (data facts, v4 change log, competition rules, Royal Canin permission).
4. `docs/TEAM_GUIDE.md`, `README.md` — written for the **old 26-table version**; partly stale (each has a banner).

## Non-negotiables
- **Do not commit Royal Canin–derived data** (`pipeline/data/clean/` product/ingredient/feeding/benefit/price files). `.gitignore` already enforces it. Never `git add -f` them.
- **Never rewrite, extend or cherry-pick official Royal Canin text.** Quote verbatim or omit. LLMs never choose products or compute portions.
- **Every screen/API response that gives individualized advice carries the disclaimer** (text in `docs/SPEC.md` §10), not just a footer.
- **Course rules shape the design:** soft delete via `status` (no hard deletes of business data), `ON DELETE RESTRICT` by default, hand-written SQL in `repositories/` (no ORM), transactions in `services/`, router→service→repository layering.
- Pipeline code in `pipeline/` belongs to the data owner: don't change its output format; if you find a data bug, report it (SPEC §5.4 lists known ones) and handle it in the loader.
- UI strings and code comments: Traditional Chinese (Taiwan). Identifiers: English.

## Commands
See `README.md` (setup is being updated by SPEC work package WP1). Tests: `python -m pytest backend/tests -q` must stay green.
