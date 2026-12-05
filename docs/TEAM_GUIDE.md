> ⚠️ **本文件描述的是 v4 之前（26 張表）的狀態，部分內容已過時。** 目前的施工規格與優先順序請看 **[SPEC.md](SPEC.md)**。
> 仍然有效的：§1 課程要求與日期、§4 分層規則、§8 開發約定、§9 Git 流程。已過時的：§2 完成項目中的「26 張表」「Royal Canin 抓取（rc_*）」、§5 的 `etl/` 與 `data/curated/` 說明、§7 中與 `allergen_group`／`feeding_guide` 相關的對照。

# 糧伴｜組員協作指南

> 最後更新：2026-12-02。規格依組長更新的簡報與 `專案.md`（26 張表、飼料總結功能）。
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
| R3 | ≥10 張表、≥1 張表上萬筆 | ⚠️ 26 張表已建；目前最大的 `shelter_animal` 約 8,700 筆，**還差合成資料** | `db/ddl/`；待做 `etl/gen_synthetic.py` |
| R4 | 真實資料 | ✅ | 政府動物認領養 API、Royal Canin 官網 |
| R5 | NoSQL 存行為資料並被分析使用 | ⚠️ 寫入已完成；**分析還沒做** | `backend/app/mongo.py`、`routers/events.py` |
| R6 | 索引＋最慢查詢的優化分析 | ❌ 索引已建；**前後對比實驗還沒做** | `db/ddl/04_indexes.sql`；待做 `db/perf/` |
| R7 | 交易管理＋併行控制 | ✅ 5 個併行情境都有自動化測試 | `backend/tests/test_api_workflow.py`、`test_gov_sync.py` |
| R8 | 報告列 ≥10 個功能的 SQL（≥5 操作、≥5 分析、≥1 NoSQL） | ⚠️ 操作類 SQL 都在 repositories；**分析類還沒寫** | 待做 `db/analysis/` |
| R9 | 軟刪除 | ✅ | 帳號、寵物、產品、包裝都用 `status` |
| R10 | GitHub＋README＋DB 備份檔 | ⚠️ README 已寫；**備份檔還沒產生** | 待做 `db/backup/` |

---

## 2. 目前完成了哪些

### 資料庫（WP1）✅
- 26 張表、所有 CHECK／UNIQUE、14 個 trigger（跨表規則）、效能索引
- 新增的兩張表：`group_summary`（一份總結）、`group_summary_pet`（總結涵蓋的寵物與當次採用的推薦／產品）
- 與規格不同之處記在 [schema_deviations.md](schema_deviations.md)

### 真實資料 ETL（WP2）✅
- 政府資料同步：分頁抓取、欄位正規化、只收犬貓（其他略過並計入 `rows_skipped`）、advisory lock 防止重複執行、`sync_log` 紀錄
- Royal Canin：抓取 197 個產品頁 → 解析出產品、包裝、成分（含過敏原歸類）、餵食指南、適用品種與需求
- 處理細節記在 [data_notes.md](data_notes.md)

### 後端 API（WP3–WP6）✅
- 註冊／登入（JWT）、帳號設定、軟刪除
- 寵物檔案、體重與體態紀錄、健康狀況、飲食紀錄、使用回饋、從非合作收容所匯入
- 飼料目錄查詢（多條件篩選）、待領養動物查詢
- **推薦引擎 rules-v2**：規則表驅動、轉介獸醫、待補資料、前 3 名、份量計算、預算、AI 撰寫原因（含輸出檢查與模板備援）
- **飼料總結**：收容所／家戶，24 小時內相同條件的推薦會重用；各產品合計用量與花費即時計算不另存
- Staff：員工申請（註冊時自動送出）、本所動物建檔、發起／取消送養移轉
- User：接受／拒絕移轉
- Admin：產品與子資料管理、健康狀況管理（含「僅轉介獸醫」）、帳號管理、申請審核、收容所合作狀態（停用／恢復）、政府資料同步與資料品質檢查
- 行為紀錄寫入 MongoDB（搜尋、瀏覽、點擊推薦）
- **387 項 pytest 全數通過**（約束、trigger、API、併行）

### 前端（WP8）✅（除了統計頁）
- 公開頁：首頁、登入、註冊、飼料目錄、產品詳情、待領養動物、動物詳情
- USER：我的寵物、寵物詳情（5 個分頁）、家戶總結、領養移轉
- STAFF：合作狀態、本所動物、寵物檔案、飼料總結、送養移轉
- ADMIN：產品管理、申請審核、帳號管理、資料同步（統計頁目前是「即將推出」）

---

## 3. 接下來要做的事

依優先順序排列。認領時請在群組說一聲，並開一個分支（見 §9）。

### P1｜課程硬性要求，必須在 12/14 前完成

| 工作 | 內容 | 會動到的檔案 | 對應要求 |
|---|---|---|---|
| **A. 合成資料**（WP7） | 寫 `etl/gen_synthetic.py`：用固定亂數種子產生帳號（數千）、寵物（數萬）、體重紀錄（**≥100 萬筆**，依品種成長曲線＋雜訊）、飲食、回饋、移轉、申請；推薦紀錄要**呼叫真正的推薦引擎**產生，不能亂數配對；另產生數十萬筆 MongoDB 行為事件。大量寫入用 `COPY` | `etl/gen_synthetic.py`（新）、`data/curated/` | R3、R5 |
| **B. 分析 SQL**（WP9） | 在 `db/analysis/` 寫 ≥5 支分析查詢，每支一個檔案、檔頭註解說明用途。建議題目：各健康狀況的產品平均接受度排名（視窗函式）、推薦後 30 天內實際採用率、換糧前後食慾／糞便變化、各收容所送養成效、需求缺口（寵物多但產品少的狀況）、體重異常偵測 | `db/analysis/*.sql`（新） | R8 |
| **C. NoSQL 分析**（WP9） | MongoDB aggregation：零結果搜尋的條件組合、推薦名次點擊率（需與 SQL 的曝光數合併）、看多吃少的產品 | `db/analysis/*.js` 或 `.py`（新） | R5、R8 |
| **D. 效能實驗**（WP9） | `init_db.py --no-indexes` 量基準 → 套用 `04_indexes.sql` 再量；用 `EXPLAIN (ANALYZE, BUFFERS)` 比較；也比較不同寫法（例：取最新體重用相關子查詢 vs `DISTINCT ON` vs `LATERAL`）。結果存檔供報告製表 | `db/perf/`（新） | R6 |
| **E. Admin 統計頁** | 規格 Admin 功能 4：產品推薦情形（去識別化、各推薦結果比例）與基本統計。後端加 `GET /admin/stats/{name}`（可直接用 B、C 的查詢），前端把 `/admin/stats` 的「即將推出」換成表格／圖 | `routers/admin.py`、`services/`、`repositories/`、`frontend/src/pages/admin/` | 規格功能 |
| **F. 備份檔** | `pg_dump -Fc` → `db/backup/petfeed.dump`；`mongodump --archive --gzip`。檔案大就放 GitHub Release，README 寫下載與還原方式 | `db/backup/`、README | R10 |

### P2｜讓 demo 更完整

| 工作 | 內容 |
|---|---|
| G. Docker Compose（WP10） | 一個 `docker compose up` 啟動 PostgreSQL、MongoDB、後端、前端（nginx 提供靜態檔並轉發 `/api`）；空資料庫時自動還原備份 |
| H. 每日自動同步 | 規格寫「每日更新」。目前只有 Admin 手動同步；用 APScheduler 在後端啟動時排程每天 03:00 執行（同步本身已有 advisory lock，不會與手動執行衝突） |
| I. 推薦階段 ① 對話補資料 | 規格中「選用」的功能：使用者用自然語言描述寵物，LLM 轉成結構化欄位、追問缺漏，**經使用者確認才寫入** |
| J. demo 腳本 | 寫一份 demo 操作順序（三個角色、兩個分頁的併行情境），12/16 照著走 |

### P3｜報告與影片
- 報告要引用的：ER 圖與正規化（`專案.md`）、[schema_deviations.md](schema_deviations.md)、[data_notes.md](data_notes.md)、各功能的 SQL（`backend/app/repositories/` 與 `db/analysis/`）、併行測試（`backend/tests/test_api_workflow.py`）、效能實驗結果（`db/perf/`）

### 已知限制（不用修，但報告要說明）
- 官網沒有價格：預設 `list_price` 為 NULL；展示資料用 `rc_load.py --simulated-prices` 填入估算參考價
- 獸醫處方食品預設不載入；腎臟、糖尿病、心臟、肝臟、胰臟炎等狀況一律轉介獸醫
- `condition_code` 長度由規格的 30 改為 40（官網代碼最長 34 字）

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
    Repo --> PG[("PostgreSQL 16<br/>26 張表")]
    R -. 行為事件 .-> MG[("MongoDB 7<br/>events")]
    RW -. 選用 .-> CL["Claude API"]
    ETL["etl/ 腳本"] --> PG
    GOV["政府動物認領養 API"] --> ETL
    RC["Royal Canin 官網"] --> ETL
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
│  └─ ddl/                   資料庫結構，依檔名順序套用
│     ├─ 01_tables.sql       26 張表（欄位、PK、FK）
│     ├─ 02_constraints.sql  CHECK、UNIQUE、部分唯一索引
│     ├─ 03_triggers.sql     需要查其他表的規則（14 個 trigger）
│     └─ 04_indexes.sql      效能索引（與 PK/UQ 分開，方便做前後對比）
├─ data/
│  ├─ raw/gov/               政府資料的快照 JSON（可重現載入）
│  ├─ raw/royalcanin/        官網產品頁原始資料（不進版控，用 rc_scrape.py 自己抓）
│  └─ curated/               人工整理的參考資料
│     ├─ areas.json          縣市
│     ├─ breeds.json         品種（含官網品種代碼對照）
│     ├─ conditions.json     健康狀況／特殊需求／過敏（含 vet_referral 標記）
│     ├─ product_rules.json  成分→過敏原規則、估算價格模型
│     └─ demo_accounts.json  示範帳號
├─ etl/                      資料建置腳本（在專案根目錄執行）
│  ├─ common.py              共用：DB 連線、HTTP 抓取、JSON 讀寫
│  ├─ init_db.py             套用 db/ddl（--reset 清空重建、--no-indexes 不建索引）
│  ├─ gov_sync.py            政府資料同步（後端的「手動同步」也呼叫同一份程式）
│  ├─ rc_scrape.py           抓 Royal Canin 產品頁 → data/raw/royalcanin/
│  ├─ rc_parse.py            解析產品頁（成分、營養、餵食指南表格）
│  ├─ rc_load.py             把解析結果寫入產品相關的 7 張表
│  ├─ seed_reference.py      載入品種、健康狀況
│  └─ seed_demo.py           建立示範帳號與合作收容所
├─ backend/
│  ├─ requirements.txt       Python 套件
│  ├─ app/
│  │  ├─ main.py             FastAPI 進入點、掛載所有 router
│  │  ├─ config.py           設定（讀環境變數／.env）
│  │  ├─ db.py               PostgreSQL 連線池、transaction()
│  │  ├─ mongo.py            MongoDB 連線、寫入行為事件
│  │  ├─ security.py         密碼雜湊、JWT
│  │  ├─ deps.py             取得目前帳號、角色檢查、寵物存取權限
│  │  ├─ errors.py           錯誤 → HTTP 狀態碼
│  │  ├─ routers/            API 端點（每個檔案一組資源，見 §6）
│  │  ├─ services/           業務邏輯
│  │  ├─ repositories/       SQL
│  │  ├─ schemas/            Pydantic 輸入／輸出格式
│  │  └─ rules/rules-v2.json 推薦規則表（改規則只要改這個檔）
│  └─ tests/                 pytest（會清空重建 petfeed_test 資料庫）
├─ frontend/
│  └─ src/
│     ├─ App.tsx             路由表（哪個網址給哪個角色、哪個頁面）
│     ├─ api/                呼叫後端的函式與 TypeScript 型別
│     ├─ auth/               登入狀態、角色守衛
│     ├─ layouts/            頁框與依角色產生的選單
│     ├─ components/         共用元件（寵物表單）
│     ├─ lib/                代碼→中文標籤、行為事件上報、共用 hooks
│     └─ pages/              各頁面（public / pets / staff / admin / 總結）
└─ docs/
   ├─ TEAM_GUIDE.md          本文件
   ├─ schema_deviations.md   與規格不同的 schema 實作（報告用）
   └─ data_notes.md          資料來源、筆數與處理方式（報告用）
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
| 1 | 管理飼料產品 | `/admin/products`（含 packages、conditions、breeds、feeding-guide、下架／重新上架） | `routers/admin.py` → `services/admin.py` → `repositories/admin.py` | `admin/AdminPages.tsx`（產品管理） |
| 2 | 管理健康狀況與成分 | `/admin/conditions`、`/admin/ingredients/{id}` | 同上 | `admin/AdminPages.tsx` |
| 3 | 帳號與資格審核、合作狀態 | `/admin/accounts`、`/admin/applications/{id}/review`、`PATCH /admin/shelters/{id}/partner` | 同上＋`services/application.py` | `admin/AdminPages.tsx`（申請審核、帳號管理） |
| 4 | 查詢系統資料（統計） | **尚未實作**（見 §3 E） | — | `/admin/stats` 目前為 `ComingSoonPage.tsx` |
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

規格的九個階段（`專案.md`「AI 飼料推薦系統」）。**只有 ① 與 ⑧ 會用 LLM**；產品與份量全部由規則與程式決定。

| 階段 | 程式位置 | 狀態 |
|---|---|---|
| ① 資料收集（LLM 對話補資料，選用） | — | 未做（§3 I） |
| ② 驗證：缺體重、幼犬缺成年體型 → 回 422 `DATA_REQUIRED` | `services/recommendation.py` 的 `_prepare` | ✅ |
| ③ 安全檢查：有 `vet_referral` 狀況 → `VET_REFERRAL` | `services/recommendation.py` | ✅ |
| ④ 規則引擎：硬性篩選＋規則表 | SQL：`repositories/recommendations.py` 的 `CANDIDATES`；規則：`rules/rules-v2.json`、`services/rules.py` | ✅ |
| ⑤ 排序取前 3（規則優先度、符合需求數、偏好種類、目前在吃、不喜歡、月花費、名稱） | `services/recommendation.py` 的 `_evaluate` | ✅ |
| ⑥ 份量：餵食指南內插；超出範圍改用熱量公式並交叉檢查 | `services/recommendation.py` 的 `daily_grams` | ✅ |
| ⑦ 預算：超出預算或沒有價格的產品排除 | `services/recommendation.py` | ✅ |
| ⑧ 解釋：LLM 只能引用給定事實；檢查禁用字、數字、克數，失敗重試一次再退回模板 | `services/reason_writer.py` | ✅ |
| ⑨ 寫入 `recommendation`、`recommendation_item`、`recommendation_condition` | `repositories/recommendations.py` | ✅ |
| 飼料總結：對每隻寵物重用或產生推薦，以貪婪集合覆蓋挑最少種產品，再彙總用量與花費 | `services/summary.py` | ✅ |

`model_version` 欄位會記錄 `rules-v2`（模板文字）或 `rules-v2+llm`（AI 文字），報告可據此說明。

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
