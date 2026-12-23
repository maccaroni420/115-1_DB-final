# WP-SYNC：更新並對齊整個 repo

> **狀態：** 2026-12-13 規格，尚未執行。**分支：** 規格檔只放 `dev-docs`。**所有工作都在 `dev-docs`（或從它開的短期分支）進行，不可對 `main` 做任何 commit、merge、cherry-pick 或 push**——`main` 是課程版本，要保留到年底（見 [SPEC_SYNC.md](SPEC_SYNC.md) §5）。
> **先讀：** [AGENTS.md](../AGENTS.md)、[TEAM_GUIDE.md](TEAM_GUIDE.md) §4（程式地圖）、[worklog/WP-FIG.md](worklog/WP-FIG.md)、[worklog/WP-R.md](worklog/WP-R.md)、[worklog/A6-fix.md](worklog/A6-fix.md)。
> **背景：** 課程報告早已繳交，**repo 裡的報告沒有頁數限制**，可以更新。專案目標已從課程轉為競賽，WP-AI 會新增功能與 Mongo 集合。簡報（WP-PITCH）、README、報告、圖表、資料庫檢視器、頁面地圖裡的**數字與圖要一致**，而且每個數字都要能重現。
> **分工調整（2026-12-16）：** 報告的所有改寫（原 S3）移交 [SPEC_RPT.md](SPEC_RPT.md)（WP-RPT）。本 WP 不再編輯 `report/report_LaTex/*.tex`，只負責 `facts.md`、重新產生圖表與網頁、README／AGENTS／TEAM_GUIDE／SPEC 的對齊，以及分支切換的做法。

## 0. 目標

1. 建立一份**事實登記表** `docs/facts.md`：所有會出現在簡報、README、報告的數字，各附「如何重現」與日期。簡報**只能引用這份表**。
2. WP-AI 完成後，重新產生所有由程式產生的圖表與網頁，補上新功能。
3. 更新 README、`AGENTS.md`、`TEAM_GUIDE.md`、`SPEC.md` 的狀態，消除過時敘述（**報告由 WP-RPT 負責**）。
4. 把「將來要公開的內容」與「開發文件」分清楚，並備好年後切換成公開版的做法（§5、§6）。**切換本身由使用者決定，agent 不執行。**

**依賴：** S0–S1 現在就可以做；S2 以後要等 WP-AI 的 AI-4（前端）完成；S4 的截圖要等使用者拍。

## 1. 步驟

### S0 基準與工作樹
1. **確認分支**：`git branch --show-current` 必須是 `dev-docs`（或其短期分支）。若是 `main` 就停止回報。
2. 記錄 `dev-docs` 與 `main` 的差異（`git log dev-docs..main`、`git diff --stat dev-docs main`），貼進 `docs/worklog/WP-SYNC.md`。預期 `main` 多了「整理 repo」那一個 commit，也可能多了課程最終修改（例如報告的分工與心得，由 WP-RPT R0 取回）；出現其他意外差異就回報。向使用者要「整理 repo」commit 的 hash，記在 §6 的切換做法裡。**不要整支 merge `main`**（見 §5）。
3. 跑一次完整基準：`python -m pytest backend/tests -q`（記下通過／略過數）、`python -m pytest report/tools/tests -q`、`npm run build`。結果寫入 worklog。**不要在基準失敗時繼續。**

### S1 事實登記表 `docs/facts.md`
表格欄位：`事實｜數值｜如何重現（指令或 SQL）｜驗證日期｜資料來源｜出現在`。至少包含：
- 結構：資料表數（30）、trigger 數（16）、索引數、API 端點數、頁面數（來自 `gen_sitemap.py` 的 `PAGES`）、後端測試數、報告頁數。
- 資料：待領養犬貓動物數、收容所數、合作收容所數、產品數（106）、包裝數、特色文字筆數（360／通過過濾 312）、餵食表列數（1,151／載入 1,117 以哪個為準，**以 `A6-fix.md` 為準並重新驗證**）、成分數、品種數、狀況數。
- 合成資料：stress 設定下各表筆數（體重紀錄約 163 萬筆，要重新數）、產生方式與種子。
- 效能與分析：E1–E3 的前後數字、A1–A8／M1–M3 的關鍵結果。**特別注意**：課程簡報有「7.7 → 5.7 → 0.3 毫秒」，但 `WP-R.md` 與 README 寫過 12-10 重跑後 E1–E3 數字更新過——請以 `db/perf/results.md` 的最新結果為準，並在 `facts.md` 標出與舊簡報不同的數字。
- 競賽階段新增：助理提案的評測結果（`docs/assistant_eval/results.md`）、抽樣核對結果（若有做）。
- **其他 WP 追加的事實**：WP-RPT 查到的問題規模統計（含「前 10 大收容所占比」的重現方法）、報告頁數與三面篇幅比例等。各 WP 發現新事實時**在表中追加一列**（含重現方法與日期），不要另存一份。
- **需要資料包或 stress 資料庫才能重現的項目**：若環境沒有，不要沿用舊數字假裝驗證過；標「未重新驗證」並列在 worklog 給使用者處理。

### S2 重新產生圖表與網頁（WP-AI 的 AI-4 完成後）
用既有產生器，**不要手改產生物**：

| 產生器 | 產出 | 需要做的調整 |
|---|---|---|
| `report/tools/build.sh` 中的 `gen_datadict.py`、`gen_overview.py`、`gen_er.py`、`gen_schema_overview.py` | 資料字典、ER 總覽、Schema 總覽（PDF／tex） | WP-AI **不改 PostgreSQL schema**，預期輸出無差異；跑完 `git diff` 應該為空。若不為空，查原因再決定。（競賽版報告不再引用 `datadict.tex`，但產生器與產物照舊保留，db-viewer 不受影響。） |
| `gen_viewer.py` | `docs/db-viewer/index.html` | 同上，預期無差異。 |
| `architecture.dot`（系統架構圖） | `figures/architecture.pdf` | **要改**：加上「AI 助理（Anthropic API）」「MongoDB：events＋assistant_proposals」與資料流。 |
| `recommendation_flow.dot` | 推薦流程圖 | 不變。三層架構圖與 propose → confirm → commit 圖是 WP-RPT R2 在 `report/tools/` 新增的，不是本 WP 的事。 |
| `gen_sitemap.py`（`PAGES`、`SHOTS`、`WORKFLOWS`） | 頁面樹網頁、`shots.json`、`figures/sitemap.pdf` | **要改**：加一個「AI 助理氣泡（全域元件，USER 與員工寵物頁）」節點；新增兩張截圖項目（見 S4）；同步更新 `report/tools/tests/test_gen_sitemap.py` 中依賴節點／截圖數量的斷言（目前 25 個節點、14 張截圖）。 |

驗收：`python -m pytest report/tools/tests -q` 全過；`build.sh` 在有 graphviz 的環境跑過。**沒有 LaTeX（`xelatex`／`tectonic`）時**：只更新 `.tex` 與圖，不編 PDF，並在 worklog 與回報中請使用者在本機執行 `report/tools/build.sh`。

### S3 （已移交）報告更新
原本這一步的內容（更新報告、新增「競賽延伸」一節）已移交 [SPEC_RPT.md](SPEC_RPT.md)（WP-RPT），因為競賽版報告要整份重組（商業、AI、安全為主、刪 Data Dictionary 與心得），不是補一節。本 WP 在這裡只做三件事：
1. 盡早完成 `facts.md`（S1），這是 WP-RPT 與 WP-PITCH 的數字來源。
2. S2 的圖產生後，在 `docs/worklog/WP-SYNC.md` 列出路徑與更新時間，WP-RPT 的 R3 會取用。
3. **不編輯** `report/report_LaTex/main.tex` 與 `report/report_LaTex/sections/*.tex`，避免與 WP-RPT 衝突。

### S4 截圖與頁面地圖
`docs/site-map/img/` 的截圖是使用者手動拍的（1440 px 寬、淺色主題）。**agent 不拍，列出需要補拍的清單並更新 `shots.json` 與頁面地圖的項目**。至少新增：

| 檔名（建議） | 路由 | 帳號／狀態 |
|---|---|---|
| `assistant-proposal.png` | `/pets/:id` | 飼主；氣泡開啟，一張 PENDING 提案卡（體重＋觀察），可見免責聲明與步驟條停在②；背景為寵物頁 |
| `assistant-confirmed.png` | `/pets/:id` | 同一張卡確認後「已寫入」，背景的紀錄清單已出現新紀錄 |

這兩張同時是簡報 Demo 頁與 AI 架構頁的素材。既有的 14 張若畫面因版面改動而過時（例如右下角多了氣泡），列出需要重拍的清單給使用者；氣泡預設是收起的圓形按鈕，多半不需要全部重拍。

### S5 文件對齊
下列檔案的過時敘述逐一更新；**公開版會保留的內容（功能、設定、數字）與只屬於開發文件的內容分開 commit**（見 §5）；README 的改動用「公開寫法」（不放開發進度、不放雲端連結），以便 §6 的切換少衝突。
- `README.md`：功能清單加入 AI 助理（一小段，附設定項 `ASSISTANT_MODEL`、`ASSISTANT_TIMEOUT` 與「沒有金鑰時功能自動隱藏」）；技術表加 Mongo 第二個集合；測試數字（報告頁數由 WP-RPT R4 更新）；連結區的 Pages 網址不變。dev-docs 版本的「目前進度」區塊把過時的「繳交前還要做」改成競賽階段的待辦（指向各 SPEC）。
- `AGENTS.md`、`docs/TEAM_GUIDE.md`（§3 待辦、§4 程式地圖加入 `routers/assistant.py`、`services/assistant*.py`、`components/assistant/`）、`docs/SPEC.md`（頂端狀態、§8 的 stretch 改為已實作並指向 SPEC_AI）。
- `docs/data_notes.md`：若 `facts.md` 的資料數字有出入，更新。
- `docs/worklog/WP-SYNC.md`：做了什麼、`facts.md` 中與舊簡報／報告不同的數字清單、未能重新驗證的項目。

### S6 資料與分析（選用，需要資料包與 stress 資料庫）
- 若環境有資料包與 stress 資料庫：重新執行 `db/analysis` 與 `db/perf` 的產生指令（README「分析查詢」「效能實驗」兩節），讓 `results.md` 與 `facts.md` 一致。沒有就不要改這兩個檔案，只在 worklog 註記。
- （選用）新增一個 Mongo 分析 **M4：助理提案的確認率**（`assistant_proposals` 依 `status`、`op` 彙總；只輸出去識別化的計數與比例），檔頭寫明用途與「支持什麼決策」，並放進 Admin 統計頁；Demo 資料量很小，結果只能當作方法展示。不做也可以。

## 2. 驗收

- `docs/facts.md` 存在，每個數字有重現方法與日期；「未重新驗證」的項目被明確列出。
- `python -m pytest backend/tests -q`、`python -m pytest report/tools/tests -q`、`npm run build` 全過，數量記錄在 `facts.md`。
- README、`TEAM_GUIDE.md`、`AGENTS.md`、`SPEC.md` 中沒有與 `facts.md` 衝突的數字（用全文搜尋舊數字確認，例如 `448`、`19 頁`、`20 頁`、`25 個節點`、`14 張`）；**報告內的數字由 WP-RPT 核對**。
- 產生物與其產生器同步：重跑 `build.sh`（或各產生器）後 `git diff` 只剩預期的變更。
- 沒有指向不存在檔案的相對連結（在 `dev-docs` 檢查；§6 的公開版另檢查一次）。

## 3. 不做

不編輯報告（交給 WP-RPT）；不改 DDL；不重新抓取資料（`pipeline/` 屬於資料負責人，見 AGENTS.md）；不拍截圖。

## 4. 與其他 WP 的關係

| 對象 | 關係 |
|---|---|
| WP-AI | S2 起依賴 AI-4；S1、S3 的核對部分可先做 |
| WP-CHECK | `DISCLOSURE.md` 的數字引用 `facts.md` |
| WP-PITCH | 簡報的數字只引用 `facts.md`；使用 S2 的架構圖與 S4 的截圖；附錄連結頁用 README 的 Pages 網址 |
| WP-RPT | 報告由它改寫；本 WP 的 `facts.md`（S1）與 S2 的圖是它的輸入；README 的報告頁數由它更新 |

## 5. 分支政策（所有 WP 共用）

**時程背景**：課程的現場展示是 **12/16（三）**，展示影片欣賞與回饋是 **12/30（三）**。因此：

1. **`main` 保留目前的課程版本，直到年底**。競賽階段的所有工作都在 **`dev-docs`**（可從它開短期分支，做完合併回 `dev-docs`）。**不可對 `main` 做 commit、merge、cherry-pick、push。** 每次 commit 前先 `git branch --show-current` 確認；在 `main` 上就停止回報。**唯一允許的反向操作**：把 `main` 上課程最終修改**單向取回**到 `dev-docs`（`git checkout main -- <指定檔案>` 或 `git cherry-pick <hash>`，只改 `dev-docs`；見 SPEC_RPT R0）。**不得整支 `git merge main`**：`main` 上的「整理 repo」commit 會把開發文件從 `dev-docs` 刪掉。
2. 新年之後，使用者可能把競賽分支切換成 `main`（改名或取代）。**這是使用者的決定與操作**；agent 只負責把 §6 的做法與檢查表備好。
3. 初賽截止是 **2027-01-06 17:00**，簡報附錄會連到 repo 與 GitHub Pages（Pages 由 `main` 的 `/docs` 提供）。所以**切換必須在簡報定稿前完成，也不得早於 12/30（課程展示影片欣賞日，課程仍使用 `main`）**，否則評審點進去看到的是沒有 AI 助理的課程版。WP-PITCH 與 WP-CHECK 的驗收都要在切換後實測連結。

**公開版與開發文件的分工**（切換成公開版時要隱藏的是右欄）：

| 內容 | 公開版保留 | 開發文件（公開版移除，完整內容留在另一個分支） |
|---|---|---|
| 程式、測試、`scripts/`、`etl/`、`pipeline/`（不含資料） | ✅ | |
| `docs/db-viewer/`、`docs/site-map/`（含 `img/`） | ✅ | `docs/site-map/SHOTS.md` |
| `docs/DISCLOSURE.md`、`docs/facts.md`、`docs/assistant_eval/` | ✅ | |
| `report/`（報告與產生器） | ✅ | `report/報告要求與格式.md` |
| `README.md` | ✅（公開寫法） | |
| | | `AGENTS.md`、`CLAUDE.md`、`docs/SPEC*.md`、`docs/TEAM_GUIDE.md`、`docs/DB_VIEWER_SPEC.md`、`docs/SITEMAP_SPEC.md`、`docs/context/`、`docs/reference/`、`docs/worklog/`、`docs/compliance/`、`docs/pitch/` |

**Commit 規則（使用者要求）**：「程式」與「文件」分開 commit；開發文件的變更不要與其他變更混在同一個 commit，這樣切換時才容易整理。

## 6. 年後切換成公開版的做法（只準備，不執行）

`main` 上目前那個「整理 repo」commit（`ca84437`，2026-12-23 由 S0 確認）做了這些事，競賽分支變成 `main` 之前**要再做一遍**：

1. **移除開發文件**：`AGENTS.md`、`CLAUDE.md`、`docs/SPEC.md`（含新的 `SPEC_AI/CHECK/SYNC/PITCH/RPT.md`）、`TEAM_GUIDE.md`、`DB_VIEWER_SPEC.md`、`SITEMAP_SPEC.md`、`docs/context/`、`docs/reference/`、`docs/worklog/`、`report/報告要求與格式.md`、`docs/site-map/SHOTS.md`，以及新增的 `docs/compliance/`、`docs/pitch/`。完整內容保留在另一個分支（例如把現在的 `dev-docs` 保留為開發分支，從它再切出公開分支）。
2. **README**：移除開發進度與待辦，改成線上檢視連結；**資料包與資料庫備份的雲端資料夾連結改為「向作者索取」**；stress 資料的產生步驟直接寫在 README。此外要全文搜尋 `drive.google.com`（README、docs、report、簡報）確認沒有殘留。
3. **`gen_sitemap.py`**：出處聲明改讀 `backend/app/services/catalog.py` 的 `ATTRIBUTION`（不再讀 `docs/SPEC.md`），不再產生 `SHOTS.md`；對應測試同步更新（產出網頁內容不變）。
4. 其餘檔案中指向已移除文件的路徑一併更新。
5. 驗證：`python -m pytest backend/tests -q` 全過（該 commit 當時是 448 項；之後數字以 `facts.md` 為準）、`python -m pytest report/tools/tests -q`、全文檢查沒有失效的相對連結、`git ls-files` 沒有 RC 衍生資料與金鑰（WP-CHECK C15、C16）。

**建議做法**（由使用者決定）：在競賽分支上 `git cherry-pick ca84437`，會在 `README.md`、`gen_sitemap.py` 與其測試產生衝突（因為競賽階段改過這些檔案），逐一解決，原則是「保留競賽階段的新內容，採用整理 repo 的公開寫法」；然後做第 1 點中新增的檔案。**為了降低衝突，WP-SYNC 對 `gen_sitemap.py` 只改資料表（`PAGES`／`SHOTS`／`WORKFLOWS`），不改它讀取出處聲明的邏輯；README 的改動盡量集中在功能與設定的段落。**

建議 commit 訊息：`docs: add facts register`、`docs: refresh architecture figure and sitemap`、`docs: sync readme with assistant feature`、`test: update sitemap tests`。
