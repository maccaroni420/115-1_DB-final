# WP-REPORT：期末報告第二輪修訂（進行中，2026-12-11）

依據：助教 12/11 回覆（報告改放**總覽圖、精簡版 ER Diagram、Data Dictionary、網頁超連結**，刪除完整 ER 與 Schema 圖）與組員的 23 點修改意見。**狀態：約完成一半；目前 24 頁，超過 20 頁上限（分工與心得尚未寫，約再 +1 頁）。**

## 已完成（`report/report_LaTex/main.tex` 與 `report/tools/`）
- 刪除 `er_1..5.pdf`、`schema_1..4.pdf` 與 `gen_schema_tikz.py`；新增 `gen_overview.py`（只需 Graphviz）產生 `figures/er_overview.pdf`（精簡 ER：20 實體、33 個關係，省略屬性與 6 條稽核關係）與 `figures/schema_overview.pdf`（30 個關聯，實線 RESTRICT、虛線 CASCADE）。兩張放在橫式頁面（`pdflscape`）。`gen_er.py` 保留，互動式檢視器仍會用到。
- 新增 `recommendation_flow.dot`（推薦流程圖，放在 3.2）；`architecture.dot` 改直式並放大；`figures/shot_pet_recommend.png`（推薦頁截圖，已裁掉下半部含「競賽」字樣的小字）；`sitemap.pdf` 放進 2.5。
- 第 1 章：移除所有競賽相關語句；第一次出現 Royal Canin 處加腳註；STAFF 申請流程、粗體「未登入者／資料分析師」、第 10–15 點、一般功能移到 1.2。
- 2.1、2.2 重寫；2.4 改為概念優先；2.4.1 補 `pet_condition` 複合主鍵與絕育欄位兩個取捨；2.5 結合頁面樹與截圖；2.6 端點數改為 75；2.7、3.1 措辭與 repo 超連結；新增「限制與未來工作」。
- 修正：外部鍵 36 RESTRICT／15 CASCADE、寵物詳情五個分頁、「凌晨 3 點排程」改為「適合排在」（專案尚無排程）。

## 待辦
1. **頁數**（需組員決定）：Data Dictionary 約 4.5 頁，建議縮成欄位／型別／鍵三欄並連到 db-viewer；再視情況縮小截圖、流程圖與 3.4 的 SQL 範例。目標：含分工與心得 ≤ 20 頁。
2. 第 4 章分工與第 5 章心得、YouTube 連結（仍是 `\TODO`）。
3. 第 3 章（SQL、效能、交易、併行）逐段審查；2.3 Data Dictionary 檢查。
4. 數據重跑：見 [WP-R.md](WP-R.md)（重跑後再改 `main.tex` 的數字）。
5. 確認 `repo` 巨集的超連結分支為 `main`、GitHub Pages 三個網址可開。
6. 定稿後更新 `report/報告要求與格式.md`（圖表產生程式、頁數說明已過期）；`main.pdf` 最後再編譯、再進 repo。
