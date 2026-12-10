# WP-V：互動式資料庫檢視器（2026-12-10）

規格：[../DB_VIEWER_SPEC.md](../DB_VIEWER_SPEC.md)。成品：`docs/db-viewer/index.html`（單一檔案、約 266 KB（含兩種版面）、無網路請求；GitHub Pages 由 `/docs` 提供，網址為 `…/db-viewer/`）。

## 做了什麼
- `report/tools/gen_viewer.py`：讀 `db/ddl`（`ddl.parse()`）、Chen 模型（`gen_er.py` 的常數與 `build()`／`badness()`）、欄位說明（`gen_datadict.py` 的 `COL`／`TABLE_MEANING`／`MODULES`），用 `neato` 在建置時算好座標，輸出 HTML。`--default-layout combined|panels`（開啟時的版面）、`--out`、`--tries`；**兩種版面都內嵌在同一個 HTML**，頁面上方「合併圖／分組圖」按鈕切換（網址 `#layout=panels`）。
- 前端放在 `report/tools/viewer/`（`template.html`、`viewer.css`、`viewer.js`），由產生器內嵌；純 JS（ES2020），無框架、無 CDN。
- `report/tools/tests/test_gen_viewer.py`：20 項（純 Python 9 項、Playwright 11 項；沒有 Playwright／Chromium 時瀏覽器測試自動略過）。`python -m pytest report/tools/tests -q`。
- 並排模式的中間分隔線可拖曳（15%–85%）、方向鍵微調、雙擊還原（窄螢幕為上下分隔）；測試 `test_divider_drag`，共 19 項；另有 `test_layout_switch`，共 20 項。
- `report/tools/build.sh` 在 `gen_er.py` 之後加一行 `python3 gen_viewer.py`。`.gitignore` 加入 `report/tools/out/`（截圖）。
- 關係 ↔ 外部鍵的對應寫在 `gen_viewer.py` 的 `REL_FK`（Chen 模型的一部分）；產生時逐一對照 DDL，任何外部鍵缺漏或重複、欄位說明缺漏、版面重疊都會讓產生器以非零狀態結束。

## 版面結果（兩種都已建置）
| | 節點 | 邊 | 交叉／穿越分數 | 節點／標籤重疊 | 畫布（px） |
|---|---|---|---|---|---|
| `combined`（預設，12 個 seed 取最低；頁面「合併圖」） | 244 | 264 | 792 | 0 | 2564×1826 |
| `panels`（頁面「分組圖」；seed 與報告 er_1..5 相同：12／10／2／57／7） | 257 | 264 | 144 | 0 | 3453×4249 |

`panels` 的交叉分數低很多（子圖各自獨立），`combined` 是一張大圖。**請人工決定預設版面**（規格 §11）：若 `combined` 不易閱讀，把 `gen_viewer.py` 的 `DEFAULT_LAYOUT` 改成 `"panels"`（或用 `--default-layout panels`）後重新產生即可；使用者也能隨時在頁面上切換。截圖在 `report/tools/out/`（git 忽略，執行測試會重新產生）：`er_full(.png|_panels.png)`、`er_pet_300…`、`dictionary.png`、`split.png`。

## 測試結果
`pytest report/tools/tests`：20 passed。涵蓋規格 §10 的 1–12：決定性（兩次產生位元組相同）、30 表／51 FK 全部對應、說明字串無 `\` 與 `$`、兩種版面 0 重疊且都在 bbox 內、無 console 錯誤與網路請求、平移／滾輪以游標為中心縮放／上下限 0.1–8／符合畫面／鍵盤、三種模式與窄螢幕上下疊放、**hover oracle**（244 個 ER 圖形與 ~400 個字典列，期望值只用 `ddl.py` 與 `gen_er` 常數重算，不用檢視器自己的對應）、點擊釘選並移動另一邊而 hover 不移動、搜尋與 `#mode=…&focus=…` 深連結。`gen_datadict.py`、`gen_er.py` 沒有修改（兩者本來就可匯入）；重新執行後 `datadict.tex` 與 `er_*.dot` 與原本相同。

## 與規格不同或需要知道的地方
- 實體實際是 **20 個**（規格寫 30）：另外 10 張是交接表／多值屬性表，畫成關係或多值屬性。屬性橢圓 185、菱形 39。
- 51 個 FK 中 49 個屬於關係，2 個（`product_size.product_id`、`ingredient_allergen.ingredient_id`）屬於多值屬性（圖上沒有菱形）。
- 字典卡片位置由 CSS grid 依模組排列（每列 4 張等寬卡片），不是建置時算好的絕對座標，這樣文字換行不會讓卡片重疊。
- `breed_code` 的值域含正規表示式結尾符號 `\$`，為了符合「不含 `$`」改用全形「＄」。
- 報告字典不顯示的上標註記（`$^{b}$` 等）在檢視器同樣略去。Unique 的說明文字保留在值域欄。
- 觸發器顯示 `03_triggers.sql` 的名稱、事件與上方註解；報告的字典目前沒有列出 trigger，所以沒有「與報告相同」的格式可依循。
- 在 Linux 重新執行 `gen_datadict.py` 會把 `datadict.tex` 寫成 LF（原檔是 CRLF），內容相同；提交前請留意換行。

## 後續（規格 §11、§12）
1. 人工看三件事：`combined` 是否可讀、hover 高亮是否正確、字典 100% 是否清楚，並在此記錄預設版面。
2. 問助教報告可否精簡（問法見規格 §12）；有答案再動報告。

## 發佈
repo 公開後以 GitHub Pages 發佈 `/docs`（步驟在 README 開頭）；網址 `https://maccaroni420.github.io/115-1_DB-final/db-viewer/`。
