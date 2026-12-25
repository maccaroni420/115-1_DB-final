> ✅ **2026-12-07 已依 DB v4 與 WP1–WP9 的成果更新 §1–§7。** 施工規格與取捨清單請看 **[SPEC.md](SPEC.md)**，每個 WP 的做法與驗證紀錄在 [worklog/](worklog/)。API 的細節以程式（`backend/app/routers/`）與 `http://localhost:8000/docs` 為準。

# 糧伴｜組員協作指南

> 最後更新：2026-12-07（v4：30 張表；資料來源改為 `pipeline/` 的資料包）。
> 環境安裝請先看根目錄的 [README.md](../README.md)。

目錄
1. [時程與課程要求](#1-時程與課程要求)
2. [目前完成了哪些](#2-目前完成了哪些)
3. [接下來要做的事](#3-接下來要做的事)
4. [專案架構](#4-專案架構)
5. [每個資料夾在做什麼](#5-每個資料夾在做什麼)
6. [功能與程式的對照](#6-功能與程式的對照)
7. [AI 推薦流程與程式的對照](#7-ai-推薦流程與程式的對照)
8. [開發約定](#8-開發約定)
9. [Git 協作流程](#9-git-協作流程)

---

## 1. 時程與課程要求

| 日期 | 事項 |
|---|---|
| 12/4 | 專案諮詢（要能 demo 主要流程） |
| **12/14 23:59** | 繳交系統、報告、影片 |
| 12/16 | 現場 demo |

課程硬性要求與目前狀態：

| # | 要求 | 狀態 | 在哪裡 |
|---|---|---|---|
| R1 | 前後端分離、透過 API | ✅ | React SPA ↔ FastAPI REST |
| R2 | 單一前端、依角色顯示功能 | ✅ | `frontend/src/App.tsx`、`layouts/AppLayout.tsx` |
| R3 | ≥10 張表、≥1 張表上萬筆 | ✅ 30 張表；真實資料最大的 `shelter_animal` 8,726 筆，stress 資料的 `pet_record` 160 萬筆以上 | `db/ddl/`、`etl/gen_synthetic.py` |
| R4 | 真實資料 | ✅ 政府動物認領養資料；Royal Canin 臺灣官網公開資料（106 項產品、1,151 列餵食表）；PChome 參考價 | `pipeline/`、`etl/load_clean.py` |
| R5 | NoSQL 存行為資料並被分析使用 | ✅ 寫入＋3 個 MongoDB 分析（M1–M3，其中 M2 與 PostgreSQL 合併） | `backend/app/mongo.py`、`db/analysis/m*.json` |
| R6 | 索引＋最慢查詢的優化分析 | ✅ 三個實驗（E1–E3）：有無索引、不同寫法，`EXPLAIN (ANALYZE, BUFFERS)` | `db/ddl/04_indexes.sql`、`db/perf/` |
| R7 | 交易管理＋併行控制 | ✅ 6 個併行情境都有自動化測試與展示腳本（可用 `DEMO_TX_DELAY` 做兩個分頁的現場展示） | `backend/tests/test_api_workflow.py`、`test_gov_sync.py`、`scripts/concurrency_demo.py` |
| R8 | 報告列 ≥10 個功能的 SQL（≥5 操作、≥5 分析、≥1 NoSQL） | ✅ 操作類 SQL 在 repositories；分析類 6 個 SQL＋3 個 MongoDB | `db/analysis/`（結果 `results.md`） |
| R9 | 軟刪除 | ✅ | 帳號、寵物、產品、包裝都用 `status` |
| R10 | GitHub＋README＋DB 備份檔 | ✅ README 與還原腳本已完成；備份檔以雲端連結交付，manifest 在 git。2026-12-08 已用新資料包與目前的 schema 重建並重新備份（見 [A6-fix.md](worklog/A6-fix.md)） | `db/backup/`、`etl/backup.py`、README |

---

## 2. 目前完成了哪些

### 資料庫（DB v4）✅
- 30 張表、16 個 trigger（跨表規則）、約 180 個約束、78 個索引（含效能索引）；**軟刪除**（`status`），外鍵預設 `ON DELETE RESTRICT`
- 與 v4 設計文件不同之處記在 [schema_deviations.md](schema_deviations.md)；設計取捨（寫報告「正規化」章節用）在 [SPEC.md §6.3](SPEC.md)

### 資料管線與載入 ✅
- `pipeline/`（資料負責人）：抓取 → 清洗 → 價格比對，輸出 `pipeline/data/clean/*.csv`
- `etl/load_clean.py`：資料包 → 30 張表（單一交易、`COPY`、可重複執行、缺資料包時給明確訊息）
- `etl/gov_sync.py`：政府資料同步（advisory lock、`sync_log`、已消失的動物標為 `NONE`），正規化規則與 `pipeline/clean_shelter.py` 逐欄相同（有對照測試）
- 2026-12-07：修正 `pipeline/clean_rc.py` 對 3000 號產品餵食表的解析並切換資料包，細節見 [worklog/A6-fix.md](worklog/A6-fix.md)
- 2026-12-08：資料包改放新的雲端資料夾；stress 資料庫以新資料包重建（約 14 分鐘）、重跑 `db/analysis/run_all.py`、重新備份並覆蓋雲端備份檔
- 處理細節與資料來源筆數記在 [data_notes.md](data_notes.md)

### 後端 ✅
- 註冊／登入（JWT）、帳號設定、軟刪除；寵物檔案、體重與體態、健康狀況、飲食、回饋、匯入政府資料動物
- **推薦引擎 rules-v3**：規則表驅動（19 條規則）、轉介獸醫、待補資料、前 3 名；硬篩選含生活環境、成犬體型、過敏原（`ingredient_allergen`）；份量「官網餵食表內插、算不出才用熱量公式」並記錄 `portion_basis`；預算與價格；AI 只撰寫原因（輸出檢查＋模板備援）
- **飼料總結**（收容所／家戶）、產品特色（先過濾再顯示、原文不改寫）、官方建議搭配
- 官網資料唯讀（餵食表、成分、特色、搭配）；Admin 可管產品主檔、包裝與價格、健康狀況、帳號、申請審核、合作狀態、政府資料同步、統計
- 行為紀錄寫入 MongoDB；Admin 統計頁取用分析查詢的去識別化結果

### 前端 ✅
- 公開頁、USER、STAFF、ADMIN 各角色頁面（含 Admin 統計頁）；推薦頁顯示份量依據與「暫定」標示、每個推薦畫面都有免責聲明

### 課程要求項目 ✅
- stress 合成資料（`etl/gen_synthetic.py`）、併行控制展示、分析查詢、索引與優化實驗、備份與還原腳本

### 測試
- `pytest backend/tests`：**548 項**（2026-12-23；數字與重現方法以 [facts.md](facts.md) 為準。舊資料包會讓 `test_real_pack_counts` 失敗，換新版資料包即可）

---

## 3. 接下來要做的事

### P0｜12/14 之前（課程階段，已結束；保留作為紀錄，競賽階段的待辦見下方 P1）
| 工作 | 內容 |
|---|---|
| 從乾淨的 clone 再走一次 README | 確認助教照 README 可以裝起來（助教安裝失敗最多扣 10 分） |
| 報告與影片 | 見下方 P3 |
| 資料庫檢視器（選用） | 互動式 ER 圖與 Data Dictionary（已完成：`docs/db-viewer/index.html`，由 `report/tools/gen_viewer.py` 產生，見 [worklog/WP-V.md](worklog/WP-V.md)；規格 [DB_VIEWER_SPEC.md](DB_VIEWER_SPEC.md)）；待人工看過版面後問助教報告可以移除或精簡哪些圖 |
| 頁面樹與截圖（選用） | 前端頁面關係圖（樹狀、可點擊）加關鍵頁面截圖（課程階段 14 張已拍；競賽階段新增 AI 助理 2 張，待補拍，見 `docs/site-map/SHOTS.md` 的 ☐），規格見 [SITEMAP_SPEC.md](SITEMAP_SPEC.md)。**已完成（2026-12-11）**：`docs/site-map/index.html`（由 `report/tools/gen_sitemap.py` 產生）加 14 張截圖（手動拍攝，1440 px 寬，放在 `docs/site-map/img/`），見 [worklog/WP-S.md](worklog/WP-S.md)；待人工看過樹與說明文字。要重拍某一張時照 `docs/site-map/SHOTS.md`，直接覆蓋同檔名即可，不必重新產生網頁 |

### P1｜競賽初賽（2027-01-06 17:00 截止；舊的 WP10 已拆分）
- **分支**：`main` 到年底保持課程版本；競賽工作全部在 `dev-docs`，規則見 [AGENTS.md](../AGENTS.md) 與 [SPEC_SYNC.md](SPEC_SYNC.md) §5（只能**單向取回** `main` 的課程最終修改，**不得整支 merge**）
- **五個 WP**：

| WP | 做什麼 | 規格 |
|---|---|---|
| **WP-AI** | 右下角 AI 助理氣泡，對話修改寵物檔案（提案 → 確認 → 寫入）；小型評測；護欄清單 | [SPEC_AI.md](SPEC_AI.md) |
| **WP-CHECK** | 競賽規定逐條檢核（C01–C21，含報告與影片區分）、`docs/DISCLOSURE.md`、補測試、提交前清單 | [SPEC_CHECK.md](SPEC_CHECK.md) |
| **WP-SYNC** | `docs/facts.md` 事實登記表、重新產生圖表與網頁、README／AGENTS／TEAM_GUIDE／SPEC 對齊、年後切換成公開版的做法 | [SPEC_SYNC.md](SPEC_SYNC.md) |
| **WP-RPT** | **競賽版報告**：商業、AI、資料庫三面平衡，新增安全章；刪 Data Dictionary 與心得；附錄連結到簡報 | [SPEC_RPT.md](SPEC_RPT.md) |
| **WP-PITCH** | 官方模板簡報（正文 ≤15 頁，著重商業分析與安全，含 AI 使用範圍聲明與超連結附錄）與 **3 分鐘競賽 Demo 影片**（與課程展示影片不同） | [SPEC_PITCH.md](SPEC_PITCH.md) |
| **WP-DEMO** | 給評審操作的靜態示範版（GitHub Pages，虛構資料、預錄 AI 回覆）；尚未實作，建議 12/30 前完成 | [SPEC_DEMO.md](SPEC_DEMO.md) |

- **分工調整（2026-12-16）**：

| 事項 | 原本 | 調整後 | 理由 |
|---|---|---|---|
| 報告改寫 | WP-SYNC S3（補一節） | **WP-RPT** | 要整份重組成三面平衡並新增安全章，不是補一節 |
| 商業分析（問題規模、四方價值、落地路徑） | WP-PITCH §5 | 完整版在 **WP-RPT R1**；簡報摘要 | 報告放細節、簡報要精簡，兩邊數字才不會不一致 |
| 三層架構圖、提案 → 確認 → 寫入圖 | WP-PITCH 畫、報告取用 | **WP-RPT** 在 `report/tools/` 產生（單一來源）；WP-PITCH 依模板配色重繪 | 報告先寫，避免兩個版本 |
| 安全機制整理 | 沒有人負責 | **WP-RPT §4.5** 整理；**WP-AI AI-6** 提供助理護欄清單；**WP-CHECK** 核對（C20）並補測試 | 商業評審重視可信度 |
| 報告稽核 | 未涵蓋 | **WP-CHECK** 新增 C19–C21 | 報告是對外文件 |
| 新事實登記 | 只有 WP-SYNC 寫 `facts.md` | 任何 WP 都可追加列 | 避免互相等待 |
| README 的報告頁數 | WP-SYNC S5 | WP-RPT R4（只改那一個數字） | 報告最後定稿 |
| 取回 `main` 的課程最終修改 | 禁止任何 merge | 允許**單向取回指定檔案或 commit**，不得整支 merge | 否則「整理 repo」commit 會把開發文件刪掉 |

- **目前狀態（2026-12-23）**：WP-CHECK 第 1 階段、WP-RPT R0–R2、WP-SYNC S0–S2、S4–S5 已完成並 push；WP-AI 只剩 AI-5 評測（需要金鑰）；WP-PITCH 只有頁面稿與 Demo 腳本（`docs/pitch/`），要等官方模板。**等使用者提供的項目**：LLM 金鑰、官方模板與課程簡報、團隊資料、助理截圖 2 張、開發用 AI 工具、Demo 影片網址。
- **執行順序**（日期是建議，可依進度調整；硬限制只有 2027-01-06 17:00 與「分支切換不早於 12/30」）：

| 波次 | 建議日期 | 做什麼 | 完成後解鎖 |
|---|---|---|---|
| 0 | 12/17–12/19 | **WP-SYNC** S0–S1（`facts.md`）；**WP-RPT** R0（對齊 `main`）；**WP-AI** AI-1 → AI-3；**WP-PITCH** §0 向使用者索取模板與資料、`outline.md` 骨架 | 數字來源；報告可動工；助理端點可對照 |
| 1 | 12/20–12/23 | **WP-RPT** R1（商業章、四方共贏圖、問題規模數字）；**WP-AI** AI-4；**WP-CHECK** 第 1 階段（AI-3 之後）；**WP-PITCH** 階段 A（非商業頁；商業頁等 R1 再摘要） | 簡報商業頁可摘要化 |
| 2 | 12/24–12/27 | **WP-AI** AI-5；**WP-RPT** R2（系統、AI、安全、資料庫章與兩張 AI 圖）；**WP-SYNC** S2（架構圖、頁面樹，AI-4 之後）；**WP-CHECK** 第 1 階段完成；使用者拍助理截圖 | 評測結果與截圖 |
| 3 | 12/28–12/30 | **WP-AI** AI-6（護欄清單）；**WP-RPT** R3（評測、截圖、數字核對）；**WP-SYNC** S4–S5；**WP-PITCH** 階段 B；使用者錄**競賽 Demo 影片**；12/30 課程展示影片欣賞（`main` 仍是課程版） | 簡報與報告初稿完整 |
| 4 | 12/31–1/2 | **使用者**切換分支（不早於 12/30）；**WP-CHECK** 第 2 階段（簡報、影片、報告）；**WP-RPT** R4；**WP-PITCH** 階段 C（匯出 PDF、連結實測） | 可提交版本 |
| 5 | 1/3–1/5 | 連結實測、`SUBMISSION.md` 逐項勾選、上傳影片、提交（期限 1/6 17:00，建議提前一天） | — |

  關鍵路徑：AI-1…AI-5 → WP-RPT R3／WP-PITCH 階段 B → WP-CHECK 第 2 階段 → 分支切換後的連結實測 → 提交。**12/27 檢查點**：若 AI-4 還沒完成，由使用者決定縮減助理範圍（例如只保留「新增體重與觀察」一種操作），而不是延期；簡報、報告、影片只寫已完成的部分（WP-CHECK C18）。
- 選用：約 20 組寵物×產品對照官網餵食查詢（WP-CHECK §6）
- 決賽才做：Docker Compose 一鍵啟動、Demo Day 彩排

### P2｜選用
- 每日自動同步（目前只有 Admin 手動同步）

### P3｜報告與影片
> 這一節是**課程階段**的報告與影片（已完成）。競賽版報告見 P1 的 [WP-RPT](SPEC_RPT.md)；競賽 Demo 影片是另一支，與課程展示影片不同。
- 報告要引用的：ER 圖與正規化（`專案.md`＋[SPEC.md §6.3](SPEC.md)）、[schema_deviations.md](schema_deviations.md)、[data_notes.md](data_notes.md)、各功能的 SQL（`backend/app/repositories/` 與 `db/analysis/`）、併行測試與展示（`backend/tests/test_api_workflow.py`、`scripts/concurrency_demo.py`）、效能實驗（`db/perf/results.md`）、分析結果（`db/analysis/results.md`，合成資料只用來示範方法）
- 檢視器做好後問助教：Data Dictionary 可否改放精簡版、ER 圖可否只放總覽（問法見 [DB_VIEWER_SPEC.md](DB_VIEWER_SPEC.md) §12）；有結果再決定報告要移除哪些圖
- 頁面樹與截圖做好後，報告 2.5 節只放小的頁面樹圖（`report/report_LaTex/figures/sitemap.pdf` 已產生，尚未放進 `main.tex`；完整可點擊版與截圖放網站），並印出網址文字與超連結；截圖含 Royal Canin 產品名稱或圖片，頁面頁尾要有官方出處聲明（見 [SITEMAP_SPEC.md](SITEMAP_SPEC.md) §4）
- 展示影片出現 Royal Canin 產品名稱或圖片時，要附上官方要求的出處聲明（README 與 [SPEC.md §10.3](SPEC.md) 有原文）

### 已知限制（不用修，但報告要說明）
- 價格只有 PChome 一個來源（單一平台參考價），144／180 個包裝有價格、13 項產品沒有價格（預算比較時排除）；官網本身沒有價格
- 轉介獸醫的 8 個狀況、熱量公式係數、體重變化門檻、產品特色排除清單**尚未經專業審核**，介面與文件標示「暫定，待審核」
- 乾濕混餵（`MIXED`）的餵食表已載入但 v1 不使用；20 項產品沒有可用的餵食表，只能用熱量公式
- 26 格 `PARTIAL` 的餵食表格未載入（8 項產品）；備援為熱量公式
- `condition_code` 長度由規格的 30 改為 40（官網代碼最長 34 字）；合成資料只用來展示方法與效能，不代表真實分布

---

## 4. 專案架構

```mermaid
flowchart LR
    subgraph Browser["瀏覽器"]
        SPA["React SPA<br/>(Vite, antd)"]
    end
    subgraph Backend["FastAPI 後端"]
        R["routers/<br/>驗證輸入、權限"] --> S["services/<br/>業務規則、交易邊界"]
        S --> Repo["repositories/<br/>手寫 SQL"]
        S --> RW["reason_writer<br/>AI 文字"]
    end
    SPA -- "/api (JSON, JWT)" --> R
    Repo --> PG[("PostgreSQL 16<br/>30 張表")]
    R -. 行為事件 .-> MG[("MongoDB 7<br/>events")]
    RW -. 選用 .-> CL["Claude API"]
    ETL["etl/ 腳本<br/>load_clean、gov_sync"] --> PG
    PIPE["pipeline/ 資料管線<br/>抓取→清洗→價格比對"] -- "資料包 CSV" --> ETL
    GOV["政府動物認領養 API"] --> PIPE
    RC["Royal Canin 官網／PChome"] --> PIPE
    GOV -- "手動同步" --> ETL
```

**分層規則（一定要遵守）**
- `routers/`：只負責 HTTP（解析參數、檢查角色、回傳狀態碼），**不寫 SQL**
- `services/`：業務邏輯，**在這裡開交易**（`with db.transaction() as conn:`），把 `conn` 傳給 repository
- `repositories/`：**所有 SQL 都在這裡**，一個函式一句 SQL，不 commit、不開交易
- 不使用 ORM：報告要逐條列 SQL、demo 會被問 SQL

**錯誤處理**：資料庫的 CHECK／trigger 違規 → 422、唯一性衝突或併行衝突 → 409、其他業務錯誤用 `errors.py` 的 `AppError`。回應格式統一為 `{"error": {"code": "...", "message": "中文訊息"}}`，前端直接顯示 `message`。

**認證**：登入取得 JWT（存在 `sessionStorage`，每個分頁獨立，方便兩個分頁登入不同帳號做併行 demo）。後端每次請求都重新查 DB 確認帳號狀態，停權即時生效。

---

## 5. 每個資料夾在做什麼

```
final/
├─ README.md                 專案簡介、安裝、示範帳號
├─ .env.example              環境變數樣板（複製成 .env 使用，.env 不進版控）
├─ db/
│  ├─ analysis/              分析查詢（6 個 SQL＋3 個 MongoDB）與 run_all.py、results.md
│  ├─ perf/                  索引與查詢優化實驗（run_perf.py、results.md、plans/）
│  ├─ backup/                備份檔（不進 git）；只有 manifest.json 進 git
│  └─ ddl/                   資料庫結構，依檔名順序套用
│     ├─ 01_tables.sql       30 張表（欄位、PK、FK）— DB v4
│     ├─ 02_constraints.sql  CHECK、UNIQUE、部分唯一索引
│     ├─ 03_triggers.sql     需要查其他表的規則（16 個 trigger）
│     └─ 04_indexes.sql      效能索引（與 PK/UQ 分開，方便做前後對比）
├─ pipeline/                 資料負責人的資料管線（抓取 → 清洗 → 價格比對）
│  ├─ seed/                  縣市、品種、健康狀況種子（進版控）
│  └─ data/                  clean/（輸出）與 raw/（原始抓取）；Royal Canin 衍生資料不進版控，由雲端資料夾的資料包（整個 data/）取得
├─ data/
│  ├─ raw/gov/               政府資料的快照 JSON（gov_sync --from-file 與測試使用）
│  └─ curated/demo_accounts.json  示範帳號
├─ etl/                      資料建置腳本（在專案根目錄執行）
│  ├─ common.py              共用：DB 連線、HTTP 抓取、JSON／CSV 讀寫、資料目錄
│  ├─ init_db.py             套用 db/ddl（--reset 清空重建、--no-indexes 不建索引）
│  ├─ load_clean.py          （WP2）資料包 → 30 張表
│  ├─ gov_sync.py            政府資料同步（後端的「手動同步」也呼叫同一份程式）
│  ├─ seed_demo.py           建立示範帳號、示範寵物與合作收容所
│  ├─ gen_synthetic.py       大量合成資料（--profile stress／small）
│  └─ backup.py              備份與還原（dump／restore）
├─ scripts/
│  └─ concurrency_demo.py    併行控制展示
├─ backend/
│  ├─ requirements.txt       Python 套件
│  ├─ app/
│  │  ├─ main.py             FastAPI 進入點、掛載所有 router
│  │  ├─ config.py           設定（讀環境變數／.env）
│  │  ├─ db.py               PostgreSQL 連線池、transaction()
│  │  ├─ mongo.py            MongoDB 連線、寫入行為事件、AI 助理提案集合
│  │  ├─ security.py         密碼雜湊、JWT
│  │  ├─ deps.py             取得目前帳號、角色檢查、寵物存取權限
│  │  ├─ errors.py           錯誤 → HTTP 狀態碼
│  │  ├─ routers/            API 端點（每個檔案一組資源，見 §6）
│  │  ├─ services/           業務邏輯
│  │  ├─ repositories/       SQL
│  │  ├─ schemas/            Pydantic 輸入／輸出格式
│  │  └─ rules/rules-v3.json 推薦規則表（改規則只要改這個檔）
│  └─ tests/                 pytest（會清空重建 petfeed_test 資料庫）
├─ frontend/
│  └─ src/
│     ├─ App.tsx             路由表（哪個網址給哪個角色、哪個頁面）
│     ├─ api/                呼叫後端的函式與 TypeScript 型別
│     ├─ auth/               登入狀態、角色守衛
│     ├─ layouts/            頁框與依角色產生的選單
│     ├─ components/         共用元件（寵物表單；assistant/ 是 AI 助理氣泡、對話面板、提案卡）
│     ├─ lib/                代碼→中文標籤、行為事件上報、共用 hooks
│     └─ pages/              各頁面（public / pets / staff / admin / 總結）
└─ docs/
   ├─ SPEC.md                施工規格、決策表與取捨清單
   ├─ DB_VIEWER_SPEC.md      資料庫檢視器（互動式 ER 圖與 Data Dictionary）的施工規格
   ├─ SITEMAP_SPEC.md        前端頁面樹、可點擊地圖與截圖的施工規格
   ├─ site-map/              （WP-S）頁面樹網頁、shots.json、SHOTS.md；截圖放 img/
   ├─ TEAM_GUIDE.md          本文件
   ├─ schema_deviations.md   與 v4 設計文件不同的 schema 實作（報告用）
   ├─ data_notes.md          資料來源、筆數與處理方式（報告用）
   ├─ context/               背景資料：資料洞察、v4 變更說明、比賽規則、Royal Canin 回覆
   ├─ reference/             拋棄式的載入原型（只用來驗證 DDL）
   └─ worklog/               WP1–WP9 與 A6 的做法、驗證與決定
```

---

## 6. 功能與程式的對照

編號對應 `專案.md`「系統功能」各角色的功能編號。後端路徑都省略前綴 `/api`；檔名省略 `backend/app/` 與 `frontend/src/pages/`。

### 共同與公開

| 功能 | API | 後端 | 前端頁面 |
|---|---|---|---|
| 註冊、登入、帳號設定 | `POST /auth/register`、`POST /auth/login`、`GET/PATCH/DELETE /me` | `routers/auth.py` → `services/auth.py` → `repositories/accounts.py` | `public/RegisterPage.tsx`、`public/LoginPage.tsx`、`AccountPage.tsx` |
| 下拉選單資料 | `GET /breeds`、`/conditions`、`/areas`、`/shelters` | `routers/reference.py` → `repositories/reference.py` | — |
| 行為紀錄 | `POST /events` | `routers/events.py` → `mongo.py` | `lib/track.ts` |
| AI 助理（飼主，以及員工在本所寵物頁） | `GET /assistant/status`、`POST /assistant/messages`、`POST /assistant/proposals/{id}/confirm`、`/cancel` | `routers/assistant.py` → `services/assistant.py`（驗證與寫入）、`services/assistant_llm.py`（理解）、`services/assistant_store.py`（MongoDB 提案）→ 既有 `services/pets.py` | `components/assistant/`（`AssistantBubble`、`AssistantPanel`、`ProposalCard`） |

### Staff

| # | 功能 | API | 後端 | 前端頁面 |
|---|---|---|---|---|
| 註冊申請 | 員工申請、重新申請 | `POST/GET /staff/applications` | `routers/staff.py` → `services/application.py` → `repositories/applications.py` | `staff/StaffStatusPage.tsx` |
| 1 | 管理收容動物、建立寵物檔案 | `GET /staff/animals`、`POST /staff/animals/pet` | `routers/staff.py` → `services/pets.py` | `staff/StaffPages.tsx`（本所動物） |
| 2 | 記錄健康與飲食 | `/pets/{id}/records`、`/conditions`、`/diets` | `routers/pets.py` → `services/pets.py` → `repositories/pets.py` | `pets/PetDetailPage.tsx`、`pets/HealthTabs.tsx` |
| 3 | 取得飼料推薦 | `POST /pets/{id}/recommendations` | 見 §7 | `pets/RecommendTab.tsx` |
| 4 | 收容所飼料總結 | `POST/GET /summaries`、`GET /summaries/{id}` | `routers/summaries.py` → `services/summary.py` → `repositories/summaries.py` | `SummaryPages.tsx` |
| 5 | 發起／取消送養移轉 | `POST/GET /staff/transfers`、`POST /staff/transfers/{id}/cancel` | `routers/staff.py` → `services/transfer.py` → `repositories/transfers.py` | `pets/PetDetailPage.tsx`（發起）、`staff/StaffPages.tsx`（紀錄） |

### User

| # | 功能 | API | 後端 | 前端頁面 |
|---|---|---|---|---|
| 1 | 建立與管理寵物檔案 | `GET/POST /pets`、`GET/PATCH/DELETE /pets/{id}` | `routers/pets.py` → `services/pets.py` | `pets/PetListPage.tsx`、`components/PetFormModal.tsx` |
| 2 | 健康與飲食資訊 | `/pets/{id}/records`、`/conditions`、`/diets` | 同 Staff 2 | `pets/HealthTabs.tsx` |
| 3 | 查詢飼料 | `GET /products`、`GET /products/{id}` | `routers/products.py` → `services/catalog.py` → `repositories/products.py` | `public/ProductListPage.tsx`、`public/ProductDetailPage.tsx` |
| 4 | 個人化飼料推薦 | `POST /pets/{id}/recommendations` | 見 §7 | `pets/RecommendTab.tsx` |
| 5 | 家戶飼料總結 | `POST/GET /summaries` | 同 Staff 4（依角色決定範圍） | `SummaryPages.tsx` |
| 6 | 歷史推薦與比較 | `GET /pets/{id}/recommendations`、`GET /recommendations/{id}`、`GET /recommendations/compare` | `services/recommendation.py` | `pets/RecommendTab.tsx` |
| 7 | 使用回饋 | `GET/POST /pets/{id}/feedback`、`PATCH /feedback/{id}` | `routers/pets.py` → `services/pets.py` | `pets/HealthTabs.tsx` 的 `FeedbackTab`（使用回饋分頁） |
| 8 | 查詢待領養動物 | `GET /animals`、`GET /animals/{id}` | `routers/animals.py` → `repositories/animals.py` | `public/AnimalListPage.tsx`、`public/AnimalDetailPage.tsx` |
| 9 | 匯入非合作收容所的動物 | `POST /pets/import` | `services/pets.py` | `public/AnimalDetailPage.tsx` |
| — | 接受／拒絕移轉 | `GET /transfers/incoming`、`POST /transfers/{id}/accept`、`/reject` | `routers/transfers.py` → `services/transfer.py` | `user/IncomingTransfersPage.tsx` |

### Admin

| # | 功能 | API | 後端 | 前端頁面 |
|---|---|---|---|---|
| 1 | 管理飼料產品 | `/admin/products`（含 packages、conditions、breeds、下架／重新上架；餵食表、成分、特色、搭配是官網資料，唯讀） | `routers/admin.py` → `services/admin.py` → `repositories/admin.py` | `admin/AdminPages.tsx`（產品管理） |
| 2 | 管理健康狀況 | `/admin/conditions` | 同上 | `admin/AdminPages.tsx` |
| 3 | 帳號與資格審核、合作狀態 | `/admin/accounts`、`/admin/applications/{id}/review`、`PATCH /admin/shelters/{id}/partner` | 同上＋`services/application.py` | `admin/AdminPages.tsx`（申請審核、帳號管理） |
| 4 | 查詢系統資料（統計） | `GET /admin/stats`、`GET /admin/stats/{name}`（只能執行公開清單的去識別化分析） | `routers/admin.py` → `services/stats.py` → `db/analysis/*.sql` | `/admin/stats` 統計頁 |
| 5 | 管理動物認領養資料 | `GET /admin/sync-logs`、`POST /admin/sync/run`、`GET /admin/animals/quality` | `routers/admin.py` → `services/sync.py` → `etl/gov_sync.py` | `admin/AdminPages.tsx`（資料同步） |

### 交易與併行控制（報告 R7）

| 情境 | 作法 | 程式 | 測試 |
|---|---|---|---|
| 接受移轉 vs 員工同時取消 | `SELECT … FOR UPDATE` 鎖移轉列再檢查狀態 | `services/transfer.py` | `test_concurrent_accept_and_cancel_only_one_wins` |
| 同一寵物同時發起兩筆移轉 | 部分唯一索引 `uq_transfer_one_pending` | `services/transfer.py` | `test_concurrent_transfer_creation_only_one_pending` |
| 兩人同時為同一隻政府動物建檔 | `pet.source_animal_id` UNIQUE，衝突回 409 | `services/pets.py` | `test_concurrent_filing_of_same_animal_creates_one_pet` |
| 兩位 Admin 同時審核同一申請 | 鎖申請列 → 檢查 PENDING → 同一交易更新收容所與帳號 | `services/application.py` | `test_concurrent_reviews_only_one_wins` |
| 重複觸發政府資料同步 | `pg_try_advisory_lock` | `etl/gov_sync.py` | `test_concurrent_sync_is_rejected` |
| 推薦主檔與明細一致 | 同一交易寫入＋延遲檢查的約束 trigger | `services/recommendation.py`、`03_triggers.sql` | `test_schema_rules.py` |

---

## 7. AI 推薦流程與程式的對照

規格的九個階段（`專案.md`「AI 飼料推薦系統」）。**只有 ① 與 ⑧ 會用 LLM**（① 的輸出要使用者確認才寫入）；產品與份量全部由規則與程式決定。

| 階段 | 程式位置 | 狀態 |
|---|---|---|
| ① 資料收集（LLM 對話補資料） | AI 助理：`services/assistant.py`、`assistant_llm.py`（提案 → 確認 → 寫入，見 [SPEC_AI.md](SPEC_AI.md)） | ✅（競賽階段） |
| ② 驗證：缺體重、幼犬缺成年體型 → 回 422 `DATA_REQUIRED` | `services/recommendation.py` 的 `_prepare` | ✅ |
| ③ 安全檢查：有 `vet_referral` 狀況 → `VET_REFERRAL` | `services/recommendation.py` | ✅ |
| ④ 規則引擎：硬性篩選＋規則表 | SQL：`repositories/recommendations.py` 的 `CANDIDATES`；規則：`rules/rules-v3.json`、`services/rules.py` | ✅ |
| ⑤ 排序取前 3（規則優先度、符合需求數、偏好種類、目前在吃、不喜歡、月花費、名稱） | `services/recommendation.py` 的 `_evaluate` | ✅ |
| ⑥ 份量：官網餵食表內插（超出表格範圍不外推）；算不出來才用熱量公式（`portion_basis` = `GUIDE`／`FORMULA`），並與公式交叉檢查 | `services/recommendation.py` 的 `daily_grams` | ✅ |
| ⑦ 預算：超出預算或沒有價格的產品排除 | `services/recommendation.py` | ✅ |
| ⑧ 解釋：LLM 只能引用給定事實；檢查禁用字、數字、克數，失敗重試一次再退回模板 | `services/reason_writer.py` | ✅ |
| ⑨ 寫入 `recommendation`、`recommendation_item`、`recommendation_condition` | `repositories/recommendations.py` | ✅ |
| 飼料總結：對每隻寵物重用或產生推薦，以貪婪集合覆蓋挑最少種產品，再彙總用量與花費 | `services/summary.py` | ✅ |

`model_version` 欄位會記錄 `rules-v3`（模板文字）或 `rules-v3+llm`（AI 文字），報告可據此說明。

---

## 8. 開發約定

- **改 schema**：改 `db/ddl/*.sql` → `python etl/init_db.py --reset` 重建 → 補 `backend/tests/test_schema*.py` 的正反例 → 若與規格不同，寫進 `docs/schema_deviations.md`
- **加 API**：router → service → repository 三層各加一個函式；SQL 寫在 repository；在 `backend/tests/` 加測試
- **加頁面**：`frontend/src/pages/` 加元件 → `App.tsx` 加路由與角色守衛 → `layouts/AppLayout.tsx` 加選單；API 呼叫寫在 `frontend/src/api/`
- **送出前**：`pytest backend/tests -q` 全綠；前端 `npm run build` 能通過（含 TypeScript 檢查）
- **不要 commit**：`.env`、API 金鑰、`data/raw/royalcanin/`、`node_modules/`、資料庫備份檔（都已寫在 `.gitignore`）
- 程式註解與畫面文字用繁體中文；變數與函式名稱用英文

---

## 9. Git 協作流程

1. 第一次：`git clone <repo 網址>`，照 README 安裝
2. 開始一項工作前：`git switch main` → `git pull` → `git switch -c feat/<工作名稱>`（例如 `feat/synthetic-data`、`feat/admin-stats`）
3. 小步 commit，訊息寫清楚做了什麼（中英文皆可）
4. 推上去：`git push -u origin feat/<工作名稱>`，在 GitHub 開 Pull Request，請另一位組員看過再 merge
5. 不要直接 push 到 `main`；不要 force push 別人的分支
6. 兩個人改同一個檔案前先在群組說一聲（特別是 `App.tsx`、`AppLayout.tsx`、`routers/admin.py`、`01_tables.sql`）
