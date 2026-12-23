> 🔎 **互動式資料庫檢視器（ER 圖＋Data Dictionary，可縮放、互相連動）：<https://maccaroni420.github.io/115-1_DB-final/db-viewer/>**
>  原始檔 [docs/db-viewer/index.html](docs/db-viewer/index.html)（單一檔案，也可直接用瀏覽器開啟）。網站由 GitHub Pages 提供：repo 改為公開後，到 Settings → Pages → Build and deployment，Source 選 *Deploy from a branch*，Branch 選 `main`、資料夾 `/docs`，儲存後約一分鐘生效。
>
> 🗺️ **前端頁面地圖（頁面樹，點節點看說明與截圖，可標示各角色的主要流程）：<https://maccaroni420.github.io/115-1_DB-final/site-map/>**
>  原始檔 [docs/site-map/index.html](docs/site-map/index.html)（單一檔案，也可直接用瀏覽器開啟；Pages 設定同上）。截圖放在 [docs/site-map/img/](docs/site-map/img/)，點節點即可在右側看到（清單見 [SHOTS.md](docs/site-map/SHOTS.md)）。

> ✅ **v4 已完成 [docs/SPEC.md](docs/SPEC.md) 的 WP1–WP9（2026-12-06）；每個 WP 的紀錄見 [docs/worklog/](docs/worklog/)。**
> 課程要求對照：大量資料見「安裝與啟動」第 4 步的 stress 說明、[併行控制展示](#併行控制展示)、[分析查詢](#分析查詢)、[效能實驗](#效能實驗)、[備份與還原](#備份與還原)。`pytest backend/tests`：548 項（數字與重現方法見 [docs/facts.md](docs/facts.md)）。
>
> 📑 **競賽交付物（只在 `dev-docs` 分支）**
>
> | 交付物 | 檔案 | 說明 |
> |---|---|---|
> | 初賽提案簡報（第一版） | [docs/pitch/糧伴_初賽提案.pptx](docs/pitch/糧伴_初賽提案.pptx) | 用官方模板製作；修改前先讀 [製作想法與待補清單](docs/pitch/DECK_NOTES.md) |
> | 簡報頁面稿 | [docs/pitch/outline.md](docs/pitch/outline.md) | 每頁的標題、要點與資料來源 |
> | Demo 影片腳本與拍攝準備 | [docs/pitch/demo_script.md](docs/pitch/demo_script.md)、[docs/pitch/demo_prep.md](docs/pitch/demo_prep.md) | 3 分鐘競賽影片，不可與課程影片混用 |
> | 競賽版報告 | [report/report_LaTex/main.pdf](report/report_LaTex/main.pdf) | 技術細節（第 3–7 章）與商業分析（第 2 章） |
> | 揭露聲明 | [docs/DISCLOSURE.md](docs/DISCLOSURE.md) | AI 使用範圍、資料來源與授權、開發背景 |
>
> 官方模板只放在本機的 `docs/pitch/_private/`，不進 git，需要時向隊友索取。修改簡報後執行：
>
> ```bash
> python3 docs/pitch/check_deck.py
> ```
>
> **目前進度（2026-12-23，競賽階段）**
> - 課程階段已完成（`main` 分支）。競賽階段的規格與分工見 [docs/TEAM_GUIDE.md](docs/TEAM_GUIDE.md) §P1；各工作包：
>   - AI 助理（[docs/SPEC_AI.md](docs/SPEC_AI.md)）：已實作，小型評測待填金鑰後執行；
>   - 競賽規定檢核（[docs/SPEC_CHECK.md](docs/SPEC_CHECK.md)）：第 1 階段完成，見 [docs/compliance/CHECKLIST.md](docs/compliance/CHECKLIST.md)、[docs/DISCLOSURE.md](docs/DISCLOSURE.md)；
>   - 文件與數字同步（[docs/SPEC_SYNC.md](docs/SPEC_SYNC.md)）：事實登記表 [docs/facts.md](docs/facts.md)；
>   - 競賽版報告（[docs/SPEC_RPT.md](docs/SPEC_RPT.md)）：已完成 R2，`report/report_LaTex/` 目前 25 頁；
>   - 簡報與 Demo 影片（[docs/SPEC_PITCH.md](docs/SPEC_PITCH.md)）：第一版簡報 `docs/pitch/糧伴_初賽提案.pptx` 已完成；製作想法與待補清單見 [docs/pitch/DECK_NOTES.md](docs/pitch/DECK_NOTES.md)。Demo 腳本見 [docs/pitch/demo_script.md](docs/pitch/demo_script.md)。官方模板只放本機的 `docs/pitch/_private/`，不進 git。
> - **程式部分只差 LLM 金鑰。**設定 `LLM_API_KEY` 並 `pip install -r backend/requirements.txt` 之後才能做：
>   - AI 助理的小型評測（WP-AI AI-5）；
>   - 助理截圖；
>   - 驗證 Demo 要說的話。
> - **其他待補（需要團隊提供）：**
>   - 團隊資料；
>   - 錄製 Demo 影片並提供網址；
>   - 開發用過的 AI 工具；
>   - PChome 授權依據。
>   - 這些都列在 DECK_NOTES.md §5。
> - 頁面地圖新增 AI 助理兩個節點，兩張截圖（`15-assistant-proposal.png`、`16-assistant-confirmed.png`）待補拍。
> - 本機若是 12-03 的舊資料包，`test_real_pack_counts` 會失敗（餵食表 1,117 列而非 1,151），請換成新版資料包。

# 糧伴 — 收容所到家庭不中斷的 AI 寵物飼料推薦平台

資料庫管理（115-1）期末專案，同時參加 Royal Canin「AI for Pets」競賽（收容主題）。平台串接政府「動物認領養」開放資料與 Royal Canin 臺灣官網的公開產品資料，讓合作收容所的員工為收容動物建立寵物檔案、記錄健康與飲食；動物被領養後，整份檔案移轉給飼主繼續使用。系統依寵物的月齡、體重、體態、活動量、絕育、生活環境與健康狀況，以**規則表**挑出飼料、依**官網餵食表**計算每日份量，AI 只負責把結果寫成說明文字。

- 三種角色：一般飼主（USER）、收容所員工（STAFF）、系統管理者／飼料供應商（ADMIN），共用同一個前端，依角色顯示功能
- 單隻寵物推薦：結果為「有推薦（前 3 名）／無符合產品／轉介獸醫」，附每日份量與份量依據、每月參考花費、推薦原因
- **飼料總結**：一次彙整整個收容所或一位飼主名下所有寵物的推薦，計算各產品合計用量與花費，列出需轉介獸醫、待補資料的寵物
- 領養移轉：員工發起、領養人接受，健康與飲食紀錄保留在同一份檔案
- **AI 助理**（右下角氣泡）：用一句話更新寵物檔案，例如「布丁今天 5.2 公斤，食慾有點差」。AI 只把話整理成提案卡，使用者按「確認寫入」才寫進資料庫；數字必須出自使用者原話，診斷類狀況沒有獸醫依據時只記成備註（AI 的使用範圍見 [docs/DISCLOSURE.md](docs/DISCLOSURE.md)）

> 開發規格與工作分配：**[docs/SPEC.md](docs/SPEC.md)**（AI 開發代理請先讀 [AGENTS.md](AGENTS.md)）。

## 技術

| 層 | 使用 |
|---|---|
| 前端 | React 18、Vite、TypeScript、Ant Design、TanStack Query |
| 後端 | Python 3.11+、FastAPI、psycopg 3（手寫 SQL，不用 ORM） |
| 關聯式資料庫 | PostgreSQL 16（**30 張表**、CHECK、16 個 trigger、部分／覆蓋索引） |
| NoSQL | MongoDB 7（使用者行為紀錄 `events`、AI 助理提案 `assistant_proposals`） |
| 資料管線 | `pipeline/`：抓取與清洗政府資料、Royal Canin 官網、PChome 價格 |
| AI | OpenAI 相容 API（預設）或 Claude API（選用；沒有金鑰時推薦理由改用模板文字、推薦結果相同，AI 助理不顯示） |

## 資料夾

| 路徑 | 內容 |
|---|---|
| `db/ddl/` | 資料庫結構，依檔名順序套用：建表 → 約束 → trigger → 索引 |
| `pipeline/` | 資料管線（爬資料、清洗、價格比對）；輸出在 `pipeline/data/clean/`，見 [pipeline/README.md](pipeline/README.md) |
| `pipeline/seed/` | 人工維護的縣市、品種、健康狀況種子 |
| `etl/` | 把資料寫進資料庫的腳本（建表、載入資料包、政府資料同步、示範資料、壓力測試合成資料） |
| `scripts/` | 併行控制展示腳本；`assistant_eval/` 是 AI 助理的小型評測 |
| `db/analysis/` | 報告用分析：SQL（`a*.sql`）、MongoDB pipeline（`m*.json`）、執行結果 `results.md` |
| `db/perf/` | 索引與查詢優化實驗：`run_perf.py`、結果 `results.md`、解讀 `README.md` |
| `db/backup/` | 資料庫備份放這裡（備份檔不進 git，只有筆數與雜湊清單 `*_manifest.json`） |
| `data/raw/gov/` | 政府資料快照（`gov_sync.py --from-file` 與測試使用） |
| `data/curated/demo_accounts.json` | 示範帳號 |
| `backend/` | FastAPI：`routers/`（HTTP）→ `services/`（業務規則、交易）→ `repositories/`（SQL） |
| `frontend/` | React 單頁網站 |
| `docs/` | 規格（`SPEC.md`）、背景資料（`context/`）、報告用說明 |
| `report/` | 期末報告：`report_LaTex/`（LaTeX 原始檔與 PDF，可直接繳交）、`tools/`（由 `db/ddl` 產生 ER／Schema 圖與 Data Dictionary，`build.sh` 一次重建） |

## 安裝與啟動（本機開發）

需要：Docker Desktop、Python 3.11 以上、Node.js 20 以上（沒有 Node 也可以用 Docker 跑前端，見下方）。

以下指令都在專案根目錄執行。Windows 用 PowerShell，macOS／Linux 把 `.venv\Scripts\` 換成 `.venv/bin/`。

### 1. 啟動資料庫

```powershell
docker run -d --name petfeed-test-pg -e POSTGRES_PASSWORD=postgres -p 55432:5432 postgres:16
docker run -d --name petfeed-mongo -p 57017:27017 mongo:7
docker exec petfeed-test-pg createdb -U postgres petfeed
docker exec petfeed-test-pg createdb -U postgres petfeed_test
```

之後開機只要 `docker start petfeed-test-pg petfeed-mongo`。

### 2. 安裝 Python 套件

```powershell
python -m venv .venv
.venv\Scripts\pip install -r backend/requirements.txt
```

環境變數的預設值已經對應上面的 docker 指令，不用設定也能跑。要改設定時複製 `.env.example` 成 `.env`（放在專案根目錄；後端會讀它；ETL 腳本只讀系統環境變數）。

`JWT_SECRET` 的預設值（`backend/app/config.py`）只供本機開發使用；對外展示或部署前，一定要在 `.env` 換成 32 字元以上的亂數。

AI 功能（選用）的設定，寫在同一個 `.env`：

| 變數 | 預設 | 說明 |
|---|---|---|
| `LLM_PROVIDER` | `openai` | `openai`（也適用任何 OpenAI 相容平台）或 `anthropic` |
| `LLM_API_KEY` | 空白 | 金鑰；空白時推薦理由用模板文字、AI 助理不顯示 |
| `LLM_MODEL` | 空白 | 空白＝OpenAI 用 `gpt-5-mini`、Anthropic 用 `claude-haiku-5-5` |
| `LLM_BASE_URL` | 空白 | 其他 OpenAI 相容平台的網址（選填） |
| `LLM_REASONING_EFFORT` | `low` | 只對 OpenAI 推理模型有效；空白＝不送 |
| `LLM_TIMEOUT` | `20` | 單次呼叫逾時（秒） |
| `ASSISTANT_TIMEOUT` | `20` | AI 助理理解一句話的逾時（秒）；逾時就請使用者改用表單，不寫入任何東西 |

舊的 `ANTHROPIC_API_KEY` 仍可用：只填它時自動改用 Anthropic。

### 3. 取得資料包

Royal Canin 衍生的資料（產品、成分、餵食表、特色文字、價格）依資料使用授權**不放進 GitHub**，改放在雲端資料夾分享：請從[雲端資料夾](https://drive.google.com/drive/folders/1iIFiuxuihkIVr0oLnQggeqROvioV_kzc?usp=sharing)下載整個 `data` 資料夾（內容是 `pipeline/data/` 的 `clean/` 與 `raw/`），放到 `pipeline/` 底下，讓檔案位於 `pipeline/data/clean/`；已有舊的 `pipeline/data/` 時直接覆蓋。

確認 `pipeline/data/clean/product.csv` 存在即可（有 `raw/` 時，`test_gov_sync` 的對照測試也會一併執行）。也可以自行執行 `pipeline/run_all.py` 重新產生（需要金鑰，見 [pipeline/README.md](pipeline/README.md)）。

### 4. 建立資料

```powershell
.venv\Scripts\python etl/init_db.py --reset
.venv\Scripts\python etl/load_clean.py
.venv\Scripts\python etl/seed_demo.py
```

| 步驟 | 作用 |
|---|---|
| `init_db.py --reset` | 清空資料庫，依序套用 `db/ddl/01`–`04`（`--no-indexes` 可不建效能索引，供效能實驗量基準） |
| `load_clean.py` | 把資料包載入 30 張表：縣市 22、收容所 33、待領養犬貓 8,726、產品 106、包裝 180、餵食表 1,151 列等（WP2；資料包含 2026-12-07 的 A6 修正，見 [docs/worklog/A6-fix.md](docs/worklog/A6-fix.md)） |
| `seed_demo.py` | 建立示範帳號與少量示範寵物，並把「臺北市動物之家」設為合作收容所 |

課程要求的大量資料（體重紀錄 150 萬筆以上等）另外用 `etl/gen_synthetic.py --profile stress` 產生，**請用另一個資料庫**（例：`petfeed_stress`，並設 `MONGO_DB=petfeed_stress`），步驟見 `docs/worklog/WP5.md`。所有合成帳號的信箱都是 `…@synthetic.petfeed.test`，MongoDB 合成事件都有 `synthetic: true`。

### 5. 啟動後端與前端

```powershell
.venv\Scripts\python -X utf8 -m uvicorn app.main:app --app-dir backend --port 8000 --reload
```

另開一個終端機：

```powershell
cd frontend
npm install
npm run dev
```

打開 <http://localhost:5173>。API 文件在 <http://localhost:8000/docs>。

沒有安裝 Node 時，可用 Docker 跑前端（在專案根目錄執行）：

```powershell
docker run --rm -it -p 5173:5173 -e VITE_API_PROXY=http://host.docker.internal:8000 -e VITE_USE_POLLING=1 -v "${PWD}/frontend:/app" -v petfeed_node_modules:/app/node_modules -w /app node:22 sh -c "npm install && npm run dev"
```

### 6. 跑測試

```powershell
.venv\Scripts\python -m pytest backend/tests -q
```

測試會**清空並重建** `petfeed_test` 資料庫（由 `TEST_DATABASE_URL` 指定），不會動到開發用的 `petfeed`；測試用自建的小型產品目錄，不需要資料包。

## 示範帳號

密碼都是 `petfeed-demo-2026`（只存在本機展示資料庫）。

| 帳號 | 角色 | 說明 |
|---|---|---|
| `admin@petfeed.test`、`admin2@petfeed.test` | ADMIN | 兩位管理者，可展示同時審核同一申請 |
| `staff@petfeed.test`、`staff2@petfeed.test` | STAFF | 臺北市動物之家（合作收容所）的員工 |
| `staff-pending@petfeed.test` | STAFF | 新北板橋收容所，申請審核中 |
| `user@petfeed.test`、`user2@petfeed.test` | USER | 一般飼主 |

## 簡易操作流程

1. 以 `staff@petfeed.test` 登入 →「本所動物」為政府資料中的動物建立寵物檔案 → 在寵物頁記錄體重、體態、健康狀況、飲食
2. 寵物頁的「飼料推薦」分頁取得推薦；選單的「飼料總結」一次產生全所動物的總結
3. 在寵物頁按「發起送養移轉」並輸入 `user@petfeed.test` → 以 `user@petfeed.test` 登入，在「領養移轉」接受，寵物連同紀錄出現在「我的寵物」
4. 以 `admin@petfeed.test` 登入，審核 `staff-pending` 的申請、管理產品與健康狀況、執行政府資料同步

## 併行控制展示

**兩個前端分頁**：JWT 存在 `sessionStorage`，同一瀏覽器的兩個分頁可以登入不同帳號。例如分頁 A 用領養人按「接受」、分頁 B 用員工同時按「取消」，後送出的一方會收到「此移轉已被處理」。

人手很難「同時」按下，所以現場展示時可讓後端在**取得鎖之後、提交之前**暫停幾秒：

```powershell
$env:DEMO_TX_DELAY = "5"
.venv\Scripts\python -X utf8 -m uvicorn app.main:app --app-dir backend --port 8000
```

先按的分頁會轉圈 5 秒（後端終端機印出「DEMO_TX_DELAY：接受移轉 … 已取得鎖」），這段時間內另一個分頁按下的請求會排隊等鎖，前一筆提交後看到狀態已改變而得到 409。會暫停的操作：發起／接受／拒絕／取消移轉、審核申請、建檔政府資料動物。**正式使用請保持 0（預設）。**

**自動化腳本**：`scripts/concurrency_demo.py` 對執行中的後端同時送出 N 個請求，檢查每個情境都「恰好一個成功、其餘 409」，並印出每個請求的狀態與耗時：

```powershell
.venv\Scripts\python -X utf8 scripts/concurrency_demo.py -n 8 --rounds 5
```

| 情境 | 併行控制方式 |
|---|---|
| 同一隻寵物同時發起多筆移轉 | 部分唯一索引 `uq_transfer_one_pending` |
| 領養人接受 vs 員工取消 | `SELECT … FOR UPDATE` 鎖住移轉列再檢查是否仍為 PENDING；上鎖順序 移轉 → 寵物 |
| 領養人連點「接受」 | 同上 |
| 兩位員工同時建檔同一隻政府資料動物 | `pet.source_animal_id` UNIQUE（不先查再插） |
| 兩位管理者同時審核同一筆申請 | `FOR UPDATE` 鎖住申請列再檢查 PENDING；上鎖順序 申請 → 收容所 → 帳號 |
| 同時執行兩次政府資料同步 | `pg_try_advisory_lock`（腳本不含，會連到政府 API；見 `test_gov_sync.py`） |

腳本會在資料庫留下名稱以「併行展示」開頭的寵物與一個臨時員工帳號（結束時軟刪除），並用掉一隻尚未建檔的政府資料動物，建議對 `petfeed_stress` 等非展示用資料庫執行。對應的自動化測試在 `backend/tests/test_api_workflow.py`、`test_gov_sync.py`。

## 分析查詢

`db/analysis/` 有 6 個 SQL 分析與 3 個 MongoDB 分析，每個檔案開頭都寫了目的、支援的決策、使用的技巧與限制；管理者的「統計」頁執行的就是同一份檔案（含個別寵物的 A1 除外）。

| 檔案 | 分析 |
|---|---|
| `a1_weight_anomalies.sql` | 體重異常變化名單（視窗函式、時間區間 RANGE） |
| `a2_acceptance_by_condition.sql` | 各健康狀況下的產品接受度排名（`RANK() OVER`） |
| `a3_outcome_by_shelter.sql` | 各收容所的推薦結果分布 |
| `a4_need_coverage_gap.sql` | 需求缺口：寵物多、可用產品少的健康狀況／過敏 |
| `a5_adoption_throughput.sql` | 各收容所送養成效（接受率、天數中位數） |
| `a6_portion_basis_by_product.sql` | 哪些產品最常只能用熱量公式估算份量 |
| `m1_zero_result_searches.json` | MongoDB：零結果搜尋的篩選條件 |
| `m2_ctr_by_rank.json`＋`m2_ctr_by_rank_exposure.sql` | MongoDB 點擊 ÷ PostgreSQL 曝光：依名次的點擊率 |
| `m3_usage_by_hour.json` | MongoDB：星期 × 小時的使用分布 |

重新產生 `db/analysis/results.md`（建議對 stress 資料庫）：

```powershell
$env:DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/petfeed_stress"
$env:MONGO_DB = "petfeed_stress"
.venv\Scripts\python -X utf8 db/analysis/run_all.py
```

MongoDB pipeline 也可以直接在 mongosh 執行：`db.events.aggregate(<檔案中的 pipeline 陣列>)`。

## 效能實驗

`db/perf/run_perf.py` 在 stress 資料庫上比較「只有 PK／UNIQUE」與「加上 `db/ddl/04_indexes.sql`」兩種情況，以及同一查詢的不同寫法（每個查詢 5 次 `EXPLAIN (ANALYZE, BUFFERS)` 取平均）。執行時會暫時刪除再重建效能索引：

```powershell
$env:DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/petfeed_stress"
.venv\Scripts\python -X utf8 db/perf/run_perf.py --runs 5
```

結論與可貼進報告的表格見 [db/perf/README.md](db/perf/README.md)。

## 備份與還原

課程要求的資料庫備份是**stress 資料庫**（真實的產品與收容所資料，加上合成的帳號、寵物、163 萬筆體重紀錄、4.7 萬次推薦、32 萬筆行為事件）。它有兩個檔案：

| 檔案 | 內容 | 大小 |
|---|---|---:|
| `db/backup/petfeed_stress.dump` | PostgreSQL `pg_dump -Fc`（30 張表、索引、trigger、約束） | 約 28 MB |
| `db/backup/petfeed_stress_events.archive.gz` | MongoDB `mongodump --archive --gzip`（`events`） | 約 14 MB |
| `db/backup/petfeed_stress_manifest.json` | 各表筆數與兩個檔案的 SHA-256（在 git 中） | |

**取得方式**：備份檔含 Royal Canin 衍生的產品資料，依資料使用授權**不放進 GitHub**。請從[雲端資料夾](https://drive.google.com/drive/folders/1OWgnHxsOB8SqQBqcDgxQCE4x-CSuVKbX?usp=sharing)下載兩個備份檔，放到 `db/backup/`。

**還原**（先完成「安裝與啟動」的第 1、2 步；不需要資料包，本機也不用安裝 PostgreSQL／MongoDB 工具，腳本會用容器內的工具）：

```powershell
.venv\Scripts\python -X utf8 etl/backup.py restore --db petfeed_stress
```

腳本會做這幾件事：
1. 檢查檔案雜湊。
2. 建立 `petfeed_stress` 資料庫並還原 PostgreSQL 與 MongoDB。
3. 逐表比對筆數，全部和清單相同才算成功（約 20 秒）。

要讓網站使用這份資料，啟動後端前設定：

```powershell
$env:DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/petfeed_stress"
$env:MONGO_DB = "petfeed_stress"
.venv\Scripts\python -X utf8 -m uvicorn app.main:app --app-dir backend --port 8000
```

示範帳號（見上方）也在這份資料中。**重新備份**（例如重新產生 stress 資料後）：`.venv\Scripts\python -X utf8 etl/backup.py dump --db petfeed_stress`。

## 資料來源

| 資料 | 來源 |
|---|---|
| 縣市、收容所、待領養犬貓 | 政府資料開放平臺「動物認領養」資料集（只收犬、貓） |
| 產品、包裝、成分、餵食表、特色文字 | Royal Canin 臺灣官網公開資訊（經法國皇家同意檢索與收集；不公開轉載） |
| 包裝參考價 | PChome 24h 公開商品資訊（單一來源，僅供參考，標示來源與日期） |
| 品種、健康狀況 | 本組整理的種子資料（`pipeline/seed/`） |
| 帳號、寵物、紀錄、推薦等 | 示範資料或合成資料，非真實個人資料 |

各資料的授權依據、AI 的使用範圍與第三方元件，見 [docs/DISCLOSURE.md](docs/DISCLOSURE.md)。

本作品所使用之產品名稱與圖片，均引用自 Royal Canin 官方網站及電商平台公開資訊，僅作為學術/競賽開發與成果展示之用途。

> 本作品提供之資訊僅供輔助參考，不能取代獸醫師之診斷、治療或專業建議。貓犬之健康與營養需求可能因個體狀況而異，如有健康疑慮或需要調整飲食與照護方式，請諮詢合格獸醫師。
