> ⚠️ **v4 遷移進行中（2026-12-05）。** 資料庫已改為 **30 張表（DB v4）**，資料改由 `pipeline/` 產生、以 `etl/load_clean.py` 載入。
> 本文件的「26 張表」「`rc_scrape.py` / `rc_load.py` / 模擬價格」等說明是**舊版**，遷移完成前以 **[docs/SPEC.md](docs/SPEC.md)** 為準；遷移完成後由實作者更新本文件。

# 糧伴 — 收容所到家庭不中斷的 AI 寵物飼料推薦平台

資料庫管理（115-1）期末專案。平台串接政府「動物認領養」開放資料與 Royal Canin 臺灣官網產品資料，讓合作收容所的員工為收容動物建立寵物檔案、記錄健康與飲食；動物被領養後，整份檔案移轉給飼主繼續使用。系統依寵物的月齡、體重、體態、活動量、絕育與健康狀況，以**規則表**挑出飼料並計算每日份量，AI 只負責撰寫推薦原因與總結文字。

- 三種角色：一般飼主（USER）、收容所員工（STAFF）、系統管理者／飼料供應商（ADMIN），共用同一個前端，依角色顯示功能
- 單隻寵物推薦：結果為「有推薦（前 3 名）／無符合產品／轉介獸醫」，附每日份量、每月參考花費與推薦原因
- **飼料總結**：一次彙整整個收容所或一位飼主名下所有寵物的推薦，計算各產品合計用量與花費，列出需轉介獸醫、待補資料的寵物
- 領養移轉：員工發起、領養人接受，健康與飲食紀錄保留在同一份檔案

> 給組員的進度說明、功能與程式的對照、每個資料夾的用途，請看 **[docs/TEAM_GUIDE.md](docs/TEAM_GUIDE.md)**。

## 技術

| 層 | 使用 |
|---|---|
| 前端 | React 18、Vite、TypeScript、Ant Design、TanStack Query |
| 後端 | Python 3.11+、FastAPI、psycopg 3（手寫 SQL，不用 ORM） |
| 關聯式資料庫 | PostgreSQL 16（26 張表、CHECK、trigger、索引） |
| NoSQL | MongoDB 7（使用者行為紀錄 `events`） |
| AI | Claude API（選用；沒有金鑰時改用模板文字，推薦結果相同） |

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

環境變數的預設值已經對應上面的 docker 指令，不用設定也能跑。要改設定時複製 `.env.example` 成 `.env`（後端會讀它；ETL 腳本只讀系統環境變數）。

### 3. 建立資料

```powershell
.venv\Scripts\python etl/init_db.py --reset
.venv\Scripts\python etl/gov_sync.py --from-file data/raw/gov/animals_20261116.json
.venv\Scripts\python etl/rc_scrape.py
.venv\Scripts\python etl/rc_load.py --simulated-prices
.venv\Scripts\python etl/seed_demo.py
```

| 步驟 | 作用 |
|---|---|
| `init_db.py --reset` | 清空資料庫，依序套用 `db/ddl/01`–`04`（建表、約束、trigger、索引） |
| `gov_sync.py --from-file …` | 從版控內的政府資料快照載入縣市、收容所、待領養犬貓；不加 `--from-file` 會改抓即時 API |
| `rc_scrape.py` | 從 Royal Canin 官網抓產品頁到 `data/raw/royalcanin/`（約 200 頁、限速，需數分鐘；已抓過的會略過）。**這份原始資料授權申請中，所以不放進 GitHub，每個人第一次要自己抓** |
| `rc_load.py --simulated-prices` | 載入品種、健康狀況、產品、成分、包裝、餵食指南。官網沒有價格，加這個參數才會填入估算的參考價 |
| `seed_demo.py` | 建立示範帳號，並把「臺北市動物之家」設為合作收容所 |

### 4. 啟動後端與前端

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

### 5. 跑測試

```powershell
.venv\Scripts\python -m pytest backend/tests -q
```

測試會**清空並重建** `petfeed_test` 資料庫（由 `TEST_DATABASE_URL` 指定），不會動到開發用的 `petfeed`。目前 387 項測試全數通過。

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

**併行控制展示**：JWT 存在 `sessionStorage`，同一瀏覽器的兩個分頁可以登入不同帳號。例如分頁 A 用領養人按「接受」、分頁 B 用員工同時按「取消」，後送出的一方會收到「此移轉已被處理」。

## 資料來源

- 政府資料開放平臺「動物認領養」資料集（只匯入犬、貓）
- Royal Canin 臺灣官網公開產品頁（資料使用授權申請中；未取得授權前不公開原始資料）

資料處理細節見 [docs/data_notes.md](docs/data_notes.md)，與規格不同的 schema 實作見 [docs/schema_deviations.md](docs/schema_deviations.md)。

> 本平台提供一般營養參考，不能取代獸醫師的診斷與建議。
