# 事實登記表

簡報、README、報告用到的數字，**只能引用這份表**。每一列都附重現方法與驗證日期。
發現新的數字時，直接在對應的區塊追加一列，不要另外存一份。

- **資料庫**：除非特別註明，查詢都在 `petfeed_stress` 上執行。這個資料庫用 2026-12-03 的政府資料快照與修正後的資料包建立，再依 README「安裝與啟動」第 4 步加上合成資料。
- **查詢方式**：表中的 SQL 用 `psql "$DATABASE_URL"` 執行，其中 `DATABASE_URL` 指向 `petfeed_stress`。
- **未重新驗證**：重現方法需要資料包或 stress 資料庫，而這次沒有重跑的數字，在「驗證日期」欄標「未重新驗證」，並沿用來源檔案的日期。

## 1. 系統結構

| 事實 | 數值 | 如何重現（指令或 SQL） | 驗證日期 | 資料來源 | 出現在 |
|---|---|---|---|---|---|
| PostgreSQL 資料表數 | 30 | `SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';` | 2026-12-23 | `db/ddl/01_tables.sql` | README、報告、簡報 P12、附錄 A5 |
| trigger 數 | 16 | `SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal;` | 2026-12-23 | `db/ddl/03_triggers.sql` | README、報告 |
| 索引數（含 PK、UNIQUE 與效能索引） | 78 | `SELECT count(*) FROM pg_indexes WHERE schemaname='public';` | 2026-12-23 | `db/ddl/02–04` | 報告 |
| 約束數（PK、FK、UNIQUE、CHECK） | 182 | `SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public';` | 2026-12-23 | `db/ddl/01–02` | 報告（TEAM_GUIDE 寫「約 180」） |
| API 端點數 | 80 個操作（63 個路徑）＝ 79 個 REST 端點＋1 個健康檢查 `/api/health`；其中 AI 助理 4 個 | `python -c "import sys;sys.path.insert(0,'backend');from app.main import app;p=app.openapi()['paths'];print(len(p),sum(len(v) for v in p.values()))"` | 2026-12-23 | `backend/app/routers/`（含 AI 助理的 4 個） | 報告第 3 章 |
| 前端頁面數 | 22 個頁面與分頁（頁面樹共 27 個節點：另有 3 個角色分組、2 個 AI 助理節點） | `python -c "import sys;sys.path.insert(0,'report/tools');import gen_sitemap as g;print(len(g.PAGES), sum(p['kind']!='role' and not p['id'].startswith('pet-assistant') for p in g.PAGES))"` | 2026-12-23 | `report/tools/gen_sitemap.py` 的 `PAGES` | 報告第 3 章 |
| 頁面截圖數 | 16（14 張已拍；AI 助理 2 張待補拍） | 同上，改印 `len(g.SHOTS)` | 2026-12-23 | `gen_sitemap.py` 的 `SHOTS` | 頁面地圖 |
| 推薦規則數 | 19（含 2 條通用保底） | `python -c "import json;print(len(json.load(open('backend/app/rules/rules-v3.json'))['rules']))"` | 2026-12-23 | `rules-v3.json` | 報告第 4 章、簡報 |
| 僅轉介獸醫的健康狀況 | 8 | `SELECT count(*) FROM condition WHERE vet_referral;` | 2026-12-23 | `pipeline/seed/` | 報告第 5 章 |
| LLM 輸出的禁用詞數 | 9 | `python -c "import json;print(len(json.load(open('backend/app/rules/rules-v3.json'))['forbidden_words']))"` | 2026-12-23 | `rules-v3.json` | 報告第 5 章 |
| 需要併行控制的情境 | 6 個（接受 vs 取消移轉、同時審核申請、同一寵物兩筆移轉、同一政府動物兩次建檔、同時同步、推薦期間寵物被移轉），另加助理提案的原子領取 | 報告表 `tab:conc`；測試 `test_api_workflow.py::test_concurrent_*`（4 個）、`test_gov_sync.py::test_concurrent_sync_is_rejected`、`test_schema_rules.py::test_recommendation_requester_must_manage_pet` | 2026-12-23 | `services/transfer.py`、`application.py`、`sync.py` | 報告第 5 章、簡報 P12 |
| AI 助理支援的操作種類 | 6 | 見 `backend/app/services/assistant.py` 的操作清單（`update_pet`、`add_record`、`add_condition`、`resolve_condition`、`add_diet`、`end_diet`） | 2026-12-23 | `docs/worklog/WP-AI.md` | 報告第 4 章、簡報 P7 |
| MongoDB 集合數 | 2（`events`、`assistant_proposals`） | `python -c "from pymongo import MongoClient;print(MongoClient('mongodb://localhost:57017')['petfeed'].list_collection_names())"`；`assistant_proposals` 在第一次產生提案時才建立（`backend/app/services/assistant_store.py`），所以全新的資料庫只會列出 `events` | 2026-12-23 | `backend/app/mongo.py`、`assistant_store.py` | 報告第 6 章 |
| 後端測試數 | 548 個（547 通過、1 失敗，見備註 1）；WP-CHECK 之前是 539 個 | `python -m pytest backend/tests -q` | 2026-12-23 | `backend/tests/` | README、報告 |
| 報告工具測試 | `check_report` 14 個通過；`test_gen_sitemap.py`、`test_gen_viewer.py` 因本機缺 `playwright` 整個模組略過（以假模組跑不需瀏覽器的部分：37 通過） | `python -m pytest report/tools/tests -q` | 2026-12-23 | `report/tools/tests/` | — |
| 前端建置 | `npm run build` 通過（含 `tsc`） | `cd frontend && npm run build` | 2026-12-23 | — | — |
| 課程版報告頁數 | 20 頁 | `pdfinfo report/report_LaTex/main.pdf` | 2026-12-23 | 課程版；競賽版由 WP-RPT R4 更新 | README |

**備註 1**：失敗的是 `test_load_clean.py::test_real_pack_counts`，原因是這個工作樹的 `pipeline/data/` 仍是 2026-12-03 的舊資料包（餵食表 1,117 列）。測試預期的是 A6-fix 之後的新資料包（1,151 列），stress 資料庫用的就是新資料包。重新下載資料包後應該會通過。這不是程式問題。

## 2. 真實資料

| 事實 | 數值 | 如何重現 | 驗證日期 | 資料來源 | 出現在 |
|---|---|---|---|---|---|
| 政府資料快照時間 | 2026-12-03（同步紀錄 `sync_log` 第 1 筆） | `SELECT started_at, status, rows_fetched, rows_upserted, rows_skipped FROM sync_log;` | 2026-12-23 | 農業部「動物認領養」開放資料 | 報告、簡報 |
| 快照中抓到的動物筆數 | 8,741 筆（載入 8,726 隻犬貓，其他物種 15 筆不載入） | 同上（`rows_fetched`、`rows_upserted`、`rows_skipped`） | 2026-12-23 | 同上 | 報告第 7 章 |
| 開放認養的犬貓數 | 8,726 隻（犬 5,978、貓 2,748） | `SELECT kind, count(*) FROM shelter_animal WHERE status='OPEN' GROUP BY 1;` | 2026-12-23 | 同上，2026-12-03 快照 | 報告第 1、2 章、簡報 P2、P12 |
| 收容所數 | 33 | `SELECT count(*) FROM shelter;` | 2026-12-23 | 同上 | 報告、簡報 |
| 前 10 大收容所收容的犬貓占比 | 63.5% | `WITH c AS (SELECT shelter_id, count(*) n FROM shelter_animal GROUP BY 1) SELECT round(100.0*sum(n) FILTER (WHERE rk<=10)/sum(n),1) FROM (SELECT n, row_number() OVER (ORDER BY n DESC) rk FROM c) x;` | 2026-12-23 | 同上，2026-12-03 快照 | 報告第 2 章、簡報 P2 |
| 合作收容所數（示範資料庫 `petfeed`） | 1（另有 1 間申請中） | 在 `petfeed` 執行 `SELECT partner_status, count(*) FROM shelter GROUP BY 1;` | 2026-12-23 | `etl/seed_demo.py` | 報告 |
| 合作收容所數（`petfeed_stress`） | 20（另有 13 間申請中） | 同上，在 `petfeed_stress` 執行 | 2026-12-23 | `etl/gen_synthetic.py`（合成） | 報告第 7 章（只用於示範） |
| Royal Canin 產品數 | 106（犬 59、貓 47） | `SELECT species, count(*) FROM product GROUP BY 1;` | 2026-12-23 | Royal Canin 臺灣官網公開資訊 | 報告、簡報 P12 |
| 包裝數 | 180 | `SELECT count(*) FROM product_package;` | 2026-12-23 | 同上 | 報告 |
| 有參考價的包裝 | 144／180 | `SELECT count(*) FILTER (WHERE list_price IS NOT NULL), count(*) FROM product_package;` | 2026-12-23 | PChome 參考價，觀測日 2026-12-03 | 報告第 8 章 |
| 沒有任何參考價的產品 | 13 | `SELECT count(*) FROM product p WHERE NOT EXISTS (SELECT 1 FROM product_package k WHERE k.product_id=p.product_id AND k.list_price IS NOT NULL);` | 2026-12-23 | 同上 | 報告第 8 章 |
| 產品特色筆數 | 360（通過過濾可顯示 312，排除 48） | `SELECT count(*) FROM product_benefit;`；過濾數：`python -c "import sys,psycopg;sys.path.insert(0,'backend');from app.services import rules;r=psycopg.connect('postgresql://postgres:postgres@localhost:55432/petfeed_stress').execute('SELECT label, description FROM product_benefit').fetchall();print(sum(rules.benefit_allowed(a,b) for a,b in r))"` | 2026-12-23 | 官網原文；過濾規則見 `rules-v3.json` 的 `benefit_filter` | 報告第 5 章 |
| 官網餵食表列數 | 1,151 | `SELECT count(*) FROM feeding_guide;` | 2026-12-23 | 以 `docs/worklog/A6-fix.md` 為準（舊資料包是 1,117 列） | 報告 |
| 成分數 | 170 | `SELECT count(*) FROM ingredient;` | 2026-12-23 | 官網 | 報告 |
| 含過敏原的成分對應 | 42 | `SELECT count(*) FROM ingredient_allergen;` | 2026-12-23 | 團隊標註 | 報告 |
| 產品–成分對應 | 1,481 | `SELECT count(*) FROM product_ingredient;` | 2026-12-23 | 官網 | 報告 |
| 品種數 | 36 | `SELECT count(*) FROM breed;` | 2026-12-23 | `pipeline/seed/` | 報告 |
| 健康狀況數 | 26 | `SELECT count(*) FROM condition;` | 2026-12-23 | `pipeline/seed/` | 報告 |
| 縣市數 | 22 | `SELECT count(*) FROM area;` | 2026-12-23 | `pipeline/seed/` | 報告 |

### 2.1 問題規模（公開統計，WP-RPT R1 追加）

| 事實 | 數值 | 如何重現 | 驗證日期 | 資料來源 | 出現在 |
|---|---|---|---|---|---|
| 全國公立收容所入所數（2026-01～11） | 犬 21,509、貓 16,496，合計 38,005 | 全國動物收容管理系統 <https://www.pet.gov.tw/AnimalApp/ReportAnimalsAcceptFrontClose.aspx> → 報表選「全國公立動物收容所犬貓收容處理情形統計表（犬）」與「（貓）」，統計區間 115 年 1 月到 11 月，讀「總計」列的「總入所數」 | 2026-12-23 | 農業部，資料來源為各縣市公立動物收容處所 | 報告第 1、2 章、簡報 P2 |
| 全國公立收容所認領養數（2026-01～11） | 犬 8,215、貓 7,467，合計 15,682 | 同上，「總計」列的「認領養」 | 2026-12-23 | 同上 | 報告第 1、2 章、簡報 P2 |
| 全國公立收容所在所數（2026-11-30） | 犬 7,090、貓 1,461，合計 8,551 | 同上，「在所數」 | 2026-12-23 | 同上 | 報告第 1 章 |
| 全國收容率（在所數 ÷ 最大容留數） | 犬 71.5%、貓 70.1% | 同上，「收容率」 | 2026-12-23 | 同上 | 報告第 1 章 |
| 犬隻在所數超過最大容留數的縣市 | 4 個（彰化縣 142.2%、雲林縣 128.3%、基隆市 109.0%、南投縣 106.3%） | 同上，犬的報表逐縣市讀「收容率」 | 2026-12-23 | 同上 | 報告第 1 章 |

注意：這個系統的犬、貓報表只能從民國 115 年 1 月起查詢。2025 年全年的數字要改用資料開放平臺的資料集（data.gov.tw 41236），但這次的環境連不上 `data.moa.gov.tw`，所以沒有採用。

## 3. 合成資料（stress 設定）

產生指令：`python etl/gen_synthetic.py --profile stress --seed 115`（README「安裝與啟動」第 4 步）。這些資料只用來展示方法與效能，不代表真實分布。

| 事實 | 數值 | 如何重現 | 驗證日期 | 出現在 |
|---|---|---|---|---|
| 帳號 | 6,219 | `SELECT count(*) FROM account;` | 2026-12-23 | 報告第 7 章 |
| 寵物 | 50,016 | `SELECT count(*) FROM pet;` | 2026-12-23 | 報告 |
| 體重與體態紀錄 `pet_record`（最大的表） | 1,635,174 | `SELECT count(*) FROM pet_record;` | 2026-12-23 | 報告、簡報（若提到資料量） |
| 健康狀況紀錄 `pet_condition` | 57,738 | `SELECT count(*) FROM pet_condition;` | 2026-12-23 | 報告 |
| 飲食紀錄 `diet_record` | 79,496 | `SELECT count(*) FROM diet_record;` | 2026-12-23 | 報告 |
| 回饋 `feedback` | 100,572 | `SELECT count(*) FROM feedback;` | 2026-12-23 | 報告 |
| 領養移轉 `adoption_transfer` | 26,250 | `SELECT count(*) FROM adoption_transfer;` | 2026-12-23 | 報告 |
| 推薦 `recommendation`／推薦項目／推薦條件 | 46,697／99,876／34,290 | `SELECT count(*) FROM recommendation;`（另兩張表同理） | 2026-12-23 | 報告表 31 |
| 飼料總結 `group_summary`／明細 | 1,996／59,204 | `SELECT count(*) FROM group_summary;`、`SELECT count(*) FROM group_summary_pet;` | 2026-12-23 | 報告 |
| 收容所合作申請 | 34 | `SELECT count(*) FROM shelter_application;` | 2026-12-23 | 報告 |
| MongoDB 行為事件 `events` | 320,000 | `mongosh petfeed_stress --eval 'db.events.countDocuments()'` | 2026-12-23 | 報告第 6、7 章 |

## 4. 效能實驗（`db/perf/results.md`，2026-12-12 16:19 產生）

本次沒有重跑（SPEC_SYNC S6 選用）。數字直接取自 `results.md`，重現指令：`python -X utf8 db/perf/run_perf.py --runs 5`。表中的時間是 5 次的平均，熱快取。

| 事實 | 數值 | 驗證日期 | 出現在 |
|---|---|---|---|
| E1 一間收容所 988 隻寵物的最新體重：相關子查詢寫法 | 無效能索引 4.1 ms → 有效能索引 1.0 ms | 未重新驗證（2026-12-12） | 報告第 7 章 |
| E1 同上：`DISTINCT ON`／視窗函式寫法 | 53.1／52.7 ms → 6.4／6.2 ms | 未重新驗證（2026-12-12） | 報告第 7 章 |
| E2 A1 體重異常分析：原寫法（視窗函式 RANGE）→ 從寵物出發的兩個 LATERAL | 有效能索引時 541.4 ms → 143.6 ms（約 3.8 倍）；加 `recorded_at` B-tree 時 497.9 → 104.1 ms | 未重新驗證（2026-12-12） | 報告第 7 章 |
| E3 員工移轉列表第一頁：原寫法 `count(*) OVER ()` → 只取第一頁 | 有效能索引時 5.7 ms → 0.1 ms（另查總數 0.2 ms）；無效能索引時 7.7 → 7.0 ms | 未重新驗證（2026-12-12） | 報告第 7 章 |

**與課程簡報不同**：課程簡報寫「7.7 → 5.7 → 0.3 毫秒」。依 2026-12-12 的結果，E3 是 7.7（原寫法、無效能索引）→ 5.7（原寫法、有效能索引）→ **0.1**（新寫法、有效能索引；另外查總數 0.2 ms，兩者合計 0.3 ms）。引用時要寫清楚 0.3 是兩個查詢的合計。

## 5. 資料分析（`db/analysis/results.md`，2026-12-12 16:18 產生，合成資料）

重現指令：`python -X utf8 db/analysis/run_all.py`。帳號、寵物、紀錄與行為事件是合成的，結果只用來展示方法。

| 事實 | 數值 | 驗證日期 | 出現在 |
|---|---|---|---|
| 分析數量 | 6 個 SQL（A1–A6）＋ 3 個 MongoDB（M1–M3，M2 與 PostgreSQL 合併） | 2026-12-23（檔案數） | 報告第 7 章 |
| A1 體重異常（約 30 天內變化超過 ±5%）的成年寵物 | 符合條件 101 隻，名單列前 50 | 未重新驗證（2026-12-12） | 報告第 7 章 |
| A3 收容所發起的推薦中「無合適產品」比例最高的收容所 | 5.8%（高雄市燕巢動物保護關愛園區，886 次推薦） | 未重新驗證（2026-12-12） | 報告第 2、7 章 |
| M2 推薦第 1／2／3 名的點擊率 | 37.6%／20.4%／12.1%（合成資料依名次設定） | 未重新驗證（2026-12-12） | 報告第 7 章 |
| A2 各健康狀況下的產品接受度排名 | 123 列（依健康狀況與物種分組排名，附與同物種全體平均的差異） | 未重新驗證（2026-12-12） | 報告第 7 章 |
| A4 需求缺口 | 有健康狀況但「可用產品數」為 0 的組合存在（例：犬的口腔／牙齒衛生 2,102 隻、刺激食慾 1,509 隻） | 未重新驗證（2026-12-12） | 報告第 2、7 章 |
| A5 送養成效（移轉最多的收容所） | 臺北市動物之家：2,631 筆移轉、接受率 79.2%、接受天數中位數 2.0 天 | 未重新驗證（2026-12-12） | 報告第 2、7 章 |
| A6 份量只能用熱量公式估算的產品 | 沒有可用官網餵食表的產品，被推薦時 100% 用公式估算（例：被推薦 1,829 次全部是公式） | 未重新驗證（2026-12-12） | 報告第 5、7 章 |
| M1 零結果搜尋最多的篩選條件 | 6,214 次搜尋、2,484 個帳號（合成） | 未重新驗證（2026-12-12） | 報告第 7 章 |
| M3 使用時段分布 | 24 × 7 的表（合成事件依「晚上 8–10 點最多、週末較多」的假設產生） | 未重新驗證（2026-12-12） | 報告第 7 章 |
| 最慢的分析 | A1，671 毫秒 | 未重新驗證（2026-12-12） | 報告第 7 章 |

## 6. 競賽階段新增

| 事實 | 數值 | 如何重現 | 驗證日期 | 出現在 |
|---|---|---|---|---|
| 開發開始日期（第一個 commit） | 2026-12-02（晚於徵件啟動日 2026-10-14） | `git log --reverse --format='%h %ad' --date=short \| head -1` | 2026-12-23 | `DISCLOSURE.md`、簡報附錄 A1 |
| 帶有 `Co-Authored-By: Claude` 標記的 commit | 40 個（`dev-docs`，截至 `039f9fd`；會隨新 commit 增加） | `git rev-list --count dev-docs --grep='Co-Authored-By: Claude'` | 2026-12-23 | `DISCLOSURE.md` §1.2 |
| AI 助理小型評測 | gpt-6-luna，18 句 × 3 次：操作 18/18、欄位 13/13、不該出現的提案 0、禁用詞 0 | `python -X utf8 scripts/assistant_eval/run.py` → `docs/assistant_eval/results.md` | 2026-12-25 | 報告第 4 章、簡報 P8 |
| 官網餵食查詢抽樣核對（選用） | 未做 | WP-CHECK §6 | — | 簡報 P12（若有做） |
