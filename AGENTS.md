# AGENTS.md — read this first

This repo is a **database-course final project** *and* an entry for the **Royal Canin "AI for Pets" competition**
(project name: 糧伴; it has no official English name — do not invent one). **Status (2026-12-07): `docs/SPEC.md` work packages WP1–WP9 are implemented** (per-WP notes in `docs/worklog/`); the course deliverables are done. **Competition phase (from 2026-12-13):** five work packages with their own specs — `docs/SPEC_AI.md` (WP-AI), `docs/SPEC_CHECK.md` (WP-CHECK), `docs/SPEC_SYNC.md` (WP-SYNC), `docs/SPEC_PITCH.md` (WP-PITCH), `docs/SPEC_RPT.md` (WP-RPT: the competition-version report). The old WP10 is split among the first four. **Added 2026-12-25:** `docs/SPEC_DEMO.md` (WP-DEMO: static judge-facing demo on GitHub Pages, fictional data only; not implemented yet). Execution order and dependencies: `docs/TEAM_GUIDE.md` §P1. Preliminary submission is due **2027-01-06 17:00**: proposal deck (PDF) **plus a 3-minute demo video link**. Read the spec for *why* things are the way they are before changing them.

## Order of authority (when documents disagree)
1. `db/ddl/01–04_*.sql` — the **DB v4 schema (30 tables, 16 triggers)**. Source of truth for tables/columns; deviations from the v4 design doc are in `docs/schema_deviations.md`.
2. `docs/SPEC.md` — what to build, in which order, with acceptance criteria. For the competition phase the work-package specs `docs/SPEC_AI.md`, `SPEC_CHECK.md`, `SPEC_SYNC.md`, `SPEC_PITCH.md`, `SPEC_RPT.md` apply; where one conflicts with `SPEC.md`, the newer WP spec wins. The DB viewer (WP-V) has its own spec: `docs/DB_VIEWER_SPEC.md`; the site map and screenshots (WP-S) have theirs: `docs/SITEMAP_SPEC.md` (done 2026-12-11: tree, clickable map and the 14 screenshots — `docs/site-map/`, notes in `docs/worklog/WP-S.md`).
3. `docs/context/*` — background (data facts, v4 change log, competition rules, Royal Canin permission).
4. `README.md` (setup, demo accounts, how to run each part), `docs/TEAM_GUIDE.md` (who does what, code map), `docs/data_notes.md` (data provenance) — kept current as of 2026-12-07. `docs/worklog/*` are dated history: trust the newest entry (e.g. `A6-fix.md` supersedes the 1,117-row numbers in `WP9.md`).

## Non-negotiables
- **Do not commit Royal Canin–derived data** (`pipeline/data/clean/` product/ingredient/feeding/benefit/price files). `.gitignore` already enforces it. Never `git add -f` them.
- **Never rewrite, extend or cherry-pick official Royal Canin text.** Quote verbatim or omit. LLMs never choose products or compute portions.
- **Every screen/API response that gives individualized advice carries the disclaimer** (text in `docs/SPEC.md` §10), not just a footer.
- **Course rules shape the design:** soft delete via `status` (no hard deletes of business data), `ON DELETE RESTRICT` by default, hand-written SQL in `repositories/` (no ORM), transactions in `services/`, router→service→repository layering.
- Pipeline code in `pipeline/` belongs to the data owner: don't change its output format; if you find a data bug, report it (SPEC §5.4 lists known ones) and handle it in the loader. The data pack (the whole `pipeline/data/`, shared as a cloud folder — see README) is outside git; after the owner updates it, re-download and run `python etl/load_clean.py --reset`.
- UI strings and code comments: Traditional Chinese (Taiwan). Identifiers: English.

- **Two different videos.** The course demo video (a course deliverable) and the competition 3-minute demo video (WP-PITCH §7) are separate. Never reuse or link the course video as the competition video; label each clearly wherever both appear.
- **No English project name.** The project is 糧伴 only. Don't add or invent an English name in docs, figures, file names or slides.
- **Competition content only.** The report and the deck are competition documents; the course-report rules (20-page limit, course group header, personal reflections) no longer apply to them. No cloud-folder links (the data-pack backups contain Royal Canin–derived data) in the report, the deck or the public README.

## Branches and commits (competition phase) — read before every commit
- **`main` is the course version and is FROZEN until the end of the year** (course live demo 12-16, demo-video review 12-30). **Never commit, merge, cherry-pick or push to `main`.** All competition work happens on **`dev-docs`** (or a short-lived branch off it that is merged back into `dev-docs`). Run `git branch --show-current` before each commit; if it prints `main`, stop and tell the owner. **One allowed reverse flow:** course-final edits on `main` (e.g. the report's team-contribution section) may be brought **one way** into `dev-docs` with `git checkout main -- <file>` or `git cherry-pick <hash>` (see `docs/SPEC_RPT.md` R0). **Never `git merge main` into `dev-docs`**: `main`'s cleanup commit would delete the dev docs.
- `dev-docs` lacks the repo-cleanup commit that `main` has (dev docs hidden, cloud links replaced by "ask the author"); `main` may also carry late course edits (see WP-RPT R0). After the course period the owner may turn the competition branch into `main`; that cleanup then has to be redone. The recipe is in `docs/SPEC_SYNC.md` §6 — **prepare it, do not execute it.** The Pages links used in the pitch only show the competition version after that switch, so it must happen before the deck is finalised — but not before 12-30, when the course still uses `main`.
- **Keep code and documents in separate commits.** Commit messages: short English, `feat:` / `fix:` / `test:` / `docs:` prefix, one change per commit.
- Never invent facts for the deck or the disclosure: unknown ⇒ ask the owner or mark `【待補】`. The official pitch template and the course deck are **not in the repo** — ask the owner for them when you start the deck.

## Commands
See `README.md` §「安裝與啟動」. Tests: `python -m pytest backend/tests -q` must stay green (548 tests as of 2026-12-23 — current numbers and how to reproduce them are in `docs/facts.md`; with an old data pack `test_real_pack_counts` fails, and tests that need the real data pack skip themselves when it is absent).
