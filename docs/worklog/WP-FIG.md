# WP-FIG：報告兩張總覽圖的版面修正（任務敘述，2026-12-12 建立）

**狀態：圖 1、圖 2 已重畫（2026-12-12），等組員確認。** 本 WP 只改圖，不改報告文字；改完後頁數會變動，由 [WP-REPORT.md](WP-REPORT.md) 的版面檢查處理（本 WP 不處理頁數）。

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

## 結果（2026-12-12）
依組員要求，兩張圖改回計畫書（HackMD）的格式，內容與舊版總覽相同（ER 20 個實體、Schema 30 個關聯各一次、只列主鍵）。
兩張圖不再用 neato 自動排版（自動排版字只有約 4.5pt、基數擠在 PET／PRODUCT 旁邊），改為在 `gen_overview.py` 的
`POS`、`SCHEMA_POS` 指定位置（產品群在左、寵物在中、收容所與帳號在右；兩張圖排法相同，Schema 的多對多表放在 ER 菱形的位置），以 `neato -n2` 輸出。

- **圖 1（er_overview.pdf）**：Chen notation——矩形＝實體、雙框矩形＝弱實體、菱形＝關係、雙框菱形＝識別關係、雙線＝全部參與，
  基數由程式算出實體框邊緣的位置、放在線旁約半個字高處。33 個關係（省略 6 個稽核關係，同舊版）。
  （第一版寬高比 1.77，後改為下面的第二版。）
- **圖 2（schema_overview.pdf）**：依組員選擇改為「三欄、每列一個關聯」的計畫書格式（`report/tools/gen_schema_overview.py`）：
  每列列出主鍵（底線）與外部鍵欄位，字 7pt；每個外部鍵一條箭頭（不合併），從外部鍵格下方出發、經欄間通道直角走線、
  由下方指進主鍵格；被很多箭頭指到的格子會加寬。實線 RESTRICT（36）、虛線 CASCADE（15），共 51 個外部鍵（52 條，
  `group_summary_pet.rec_id` 參與兩個外部鍵）。車道、通道與欄內順序以模擬退火最小化交叉（32 個種子取最佳），
  排法存在 `report/tools/schema_overview_layout.json`，外部鍵沒變就直接沿用（`--search` 重新搜尋，約 4 分鐘）。
  交叉 **54** 處、寬高比 **1.64**。需要 numpy 與 tectonic。
- **圖 1 重新排版（2026-12-12 第二版）**：依組員要求改得更扁、疏密平均：四列（上排 INGREDIENT／BREED／PET_RECORD／
  SHELTER_ANIMAL／SYNC_LOG，中排 PRODUCT—DIET_RECORD—PET—SHELTER，下排 PRODUCT_PACKAGE／RECOMMENDATION／
  GROUP_SUMMARY／ADOPTION_TRANSFER／ACCOUNT），SUBMITS 與 REVIEWS 兩個菱形往兩側錯開。寬高比 **2.25**。
  二元關係的菱形放在兩個實體框邊緣之間的中點（兩邊的線一樣長）；FOR_SHELTER、FROM_SHELTER、OWNS、COVERS 以 `DIAMOND_AT`
  指定位置，COVERS 放在 PET 正下方。**所有線都不穿過（也不在 8pt 內貼近）其他菱形或實體框**，避免看起來像多一條邊；
  `gen_overview.py` 產圖時會檢查（`passes_through()`），有違反就印出提醒。
  基數放在實體框與菱形之間線段的中點旁邊；被其他圖形、基數或其他線段（15pt 內）佔住時，沿線與兩側依序試其他位置。
- `main.tex`：兩張圖寬度改為 `\textwidth`；圖 1 的圖說改成新的圖例（舊圖說「粗線為識別關係、菱形為三元關係」已不符）。仍為 20 頁。
- **圖 3（前端頁面樹，2026-12-12）**：由兩欄改為四欄並排（公開頁面｜飼主｜員工｜管理者，後三欄都從「登入（續）」開始），
  高度約減半、寬度用滿 `\textwidth`。節點文字放在零寬的 makebox 裡（forest 才不會把子節點推到父節點文字右邊），
  所以每欄的寬度由 `gen_sitemap.py` 的 `col_width()` 依文字長度與層數估算，四欄頂端對齊。報告由 20 頁降為 19 頁。

## 圖 4 系統架構圖改扁（2026-12-12）

- `report/tools/architecture.dot` 改成 `neato -n2` 固定座標（`build.sh` 同步改指令）：左上前端、中間後端三層由上而下、右側 MongoDB／PostgreSQL、左下資料管線；邊的標籤以 plaintext 節點手動放置，「synthetic events」繞過 PostgreSQL 右側，沒有線穿過方框。
- 尺寸由直式改為 991 × 404 pt（約 2.45:1），報告中改用 `width=\textwidth`；整份報告仍 19 頁，圖 4 附近沒有空白。
- 舊版保存在 git 歷史（7d74c91 之前的 `architecture.dot`）。
