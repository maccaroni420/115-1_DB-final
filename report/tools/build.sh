#!/usr/bin/env bash
# 重新產生圖表與 Data Dictionary，並編譯報告。需要：python3、graphviz（dot／neato）、xelatex（或 tectonic）。
set -euo pipefail
cd "$(dirname "$0")"
OUT=../report_LaTex
python3 gen_datadict.py        # db/ddl → sections/datadict.tex（HackMD 格式：每表一張欄位表＋referential triggers）
python3 gen_overview.py        # → figures/er_overview.pdf（精簡版 ER 總覽）、figures/schema_overview.pdf（Schema 總覽）
python3 gen_viewer.py          # db/ddl → ../../docs/db-viewer/index.html（互動式 ER 圖＋資料字典，有 Graphviz neato）
python3 gen_sitemap.py         # → ../../docs/site-map/（前端頁面樹網頁、shots.json、SHOTS.md）與 figures/sitemap.pdf（需 dot 與 Noto Sans CJK TC 字型）
neato -n2 -Tpdf architecture.dot -o "$OUT/figures/architecture.pdf"
dot -Tpdf recommendation_flow.dot -o "$OUT/figures/recommendation_flow.pdf"
dot -Tpdf stakeholders.dot -o "$OUT/figures/stakeholders.pdf"
dot -Tpdf ai_layers.dot -o "$OUT/figures/ai_layers.pdf"
dot -Tpdf propose_confirm.dot -o "$OUT/figures/propose_confirm.pdf"
cd "$OUT"
if command -v tectonic >/dev/null; then tectonic main.tex; else xelatex main.tex && xelatex main.tex; fi
pdfinfo main.pdf 2>/dev/null | grep Pages || true
