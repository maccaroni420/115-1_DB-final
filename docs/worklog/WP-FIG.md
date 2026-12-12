# WP-FIG：報告兩張總覽圖的版面修正（任務敘述，2026-12-12 建立）

**狀態：尚未開始，等組員確認後才動工。** 本 WP 只改圖，不改報告文字；改完後頁數會變動，由 [WP-REPORT.md](WP-REPORT.md) 的版面檢查處理（本 WP 不處理頁數）。

## 範圍
- `report/tools/gen_overview.py`（產生 `report/report_LaTex/figures/er_overview.pdf` 與 `schema_overview.pdf`，只需 Graphviz）。
- 不改 `main.tex` 的文字；圖的寬度參數（`\includegraphics[width=…]`）可視需要調整。

## 圖 1：ER Diagram 總覽（`er_overview.pdf`）
1. **布局更橫的長方形。** 目標寬高比約 1.5–1.8，放進直式頁面時寬度可用滿 `\textwidth`。（2026-12-12 的 WP-REPORT 曾把 `best_seed` 改成偏向接近正方形，與本項相反：請改回，並以「寬高比落在目標區間」取代單邊門檻。）
2. **連線要流暢，不要 Z 字形。** 目前每條關係經過「基數小節點、名稱節點」多段連線，容易出現轉折；改成線條盡量近似直線或單一圓滑曲線（例如降低多段 `len` 的拉扯、或改以單一邊加 label，並在挑選 seed 的評分中加入「折線角度」的罰分）。
3. **基數 1、M、N 往實體框推近一點。** 目前基數離實體偏遠、靠近連線中點；請放在距離實體框約半個字高處，但不可與實體框、其他連線或其他基數重疊。
4. 驗收：縮放到直式頁面實際寬度後，實體名稱、關係名稱與基數都讀得清楚；交叉／穿越分數不高於目前的 28。

## 圖 2：Relational Schema 總覽（`schema_overview.pdf`）
1. **布局太集中在中間一排**，兩側留白很大。請讓 30 個關聯分布得更均勻（例如依領域分群：帳號與收容所、寵物與健康、飼料產品、推薦與總結；改用 `rankdir=TB` 或多欄、調整 `ranksep`／`nodesep`，或以 `cluster` 分區）。
2. 保持現有圖例：實線 RESTRICT（36）、虛線 CASCADE（15），共 51 個外部鍵；框內仍是「表名＋底線主鍵」。
3. 驗收：寬高比約 1.0–1.4；沒有大面積空白；箭頭交叉數不多於現況。

## 完成後
- 執行 `python3 report/tools/gen_overview.py`（或 `build.sh`），重新編譯 `main.pdf`。
- 在本檔記錄最後的 seed、寬高比、交叉分數。
