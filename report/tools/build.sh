#!/usr/bin/env bash
# 重新產生圖表與 Data Dictionary，並編譯報告。需要：python3、graphviz（dot／neato）、tectonic（或 xelatex）。
set -euo pipefail
cd "$(dirname "$0")"
OUT=../report_LaTex
python3 gen_datadict.py        # db/ddl → sections/datadict.tex（HackMD 格式：每表一張欄位表＋referential triggers）
python3 gen_schema_tikz.py     # db/ddl → figures/schema_1..4.pdf（TikZ，需要 tectonic）
python3 gen_er.py              # → figures/er_1..5.pdf（Chen notation，neato 搜尋交叉最少的 seed）
python3 gen_viewer.py          # db/ddl → ../../docs/db-viewer/index.html（互動式 ER 圖＋資料字典，有 Graphviz neato）
python3 gen_sitemap.py         # → ../../docs/site-map/（前端頁面樹網頁、shots.json、SHOTS.md）與 figures/sitemap.pdf（需 dot 與 Noto Sans CJK TC 字型）
dot -Tpdf architecture.dot -o "$OUT/figures/architecture.pdf"
cd "$OUT"
if command -v tectonic >/dev/null; then tectonic main.tex; else xelatex main.tex && xelatex main.tex; fi
pdfinfo main.pdf 2>/dev/null | grep Pages || true
