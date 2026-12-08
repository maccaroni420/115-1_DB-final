# 糧伴資料管線（抓取 → 清洗 → 價格比對）

## 安裝與設定
```
pip install requests curl_cffi
cp .env.example .env   # Windows：copy .env.example .env；填入 RC_API_KEY（列表用，必填）；RC_DETAIL_API_KEY（詳情用，選填：留空就不帶金鑰，若回 401 再填）
```
（`.env.example`、`.gitignore` 是隱藏檔：Windows 檔案總管請開啟「顯示隱藏的項目」，終端機請用 `ls -a`／`dir /a` 才看得到。）
`.env` 與 `data/raw/` 已列入 `.gitignore`，不要提交。

## 執行
```
python3 run_all.py                    # 全部：抓取 → 清洗 → 價格比對（約 10 分鐘）
python3 run_all.py --only shelter     # 只跑收容所動物（shelter / rc / prices）
python3 run_all.py --only rc --source next   # 詳情改用 Next.js 頁面資料（免金鑰）；沒設 RC_DETAIL_API_KEY 時預設就是這個
python3 run_all.py --skip-fetch       # 不連網，只用 data/raw 重跑清洗與比對
python3 run_all.py --only prices --by-code   # PChome 依官網型號逐一查詢，提高覆蓋率（約 100 次請求）
```
順序提醒：`--by-code` 需要先有 `data/clean/product.csv`（先跑過 `--only rc`）。
任何一站回 403/429 都會直接停止，不會硬闖。

## 輸出（data/clean/）
| 檔案 | 內容 |
|---|---|
| area / shelter / shelter_animal / sync_log | 政府資料（僅犬貓）；`sync_log` 滿足 fetched = upserted + skipped + error |
| shelter_qa.json、variety_map.csv | 品質報告；品種文字 → breed 代碼的審核表 |
| product / product_package | 產品與包裝（`list_price` 來自 PChome 比對） |
| ingredient / ingredient_allergen / product_ingredient / ingredient_review.csv | 成分（沿用官網完整寫法）與過敏原類別（一個成分可有多個類別；`origin_unspecified` 標記來源未標示者） |
| feeding_guide | 餵食指南（長表：重量／預期成年體重／月齡區間、活動量、體態、乾糧克數區間、濕糧包數、乾濕搭配） |
| condition / product_condition / breed / product_breed / product_size | 對照與關聯 |
| product_benefit / product_mixfeed | 官方特色原文／乾濕搭配配對 |
| price_match / unmatched_pchome / packages_without_price / price_qa.json | 價格比對結果與檢查 |
| rc_qa.json | 產品清洗的品質報告 |

## 清洗原則
- 缺漏一律留空，不猜測；官方原文（成分、營養分析、特色）原樣保留。
- 產品以 `rc_item_code` 當暫時主鍵；匯入資料庫時再換成代理鍵。
- 價格：同一包裝有多筆 PChome 商品時取中位數；比對鍵為「官網型號＋包裝重量（濕糧另比入數）」。官網只列單罐、PChome 賣整盒時，以單價推算（`price_basis = DERIVED_PER_UNIT`）。

## 已驗證與未驗證
- 已用你提供的樣本驗證：乾糧犬／貓、濕糧的詳情解析、餵食指南三種格式、PChome 價格比對（5/5 包裝正確）。
- 幼犬／幼貓、奶粉的餵食指南版型：已用真實頁面檢查（解析規則見下一節）；無法解析的格子標 PARTIAL，不會丟棄；
  政府資料已用真實資料跑過（2026-12-03 快照：抓取 8,741 筆、保留犬貓 8,726 筆、略過 15 筆非犬貓、0 筆拒絕，見 `shelter_qa.json`）；`seed/area.csv` 的縣市代碼需對照資料集代碼表（腳本會自動檢查名稱前綴）。

## 餵食指南的解析規則（`clean_rc.py` 的 `parse_guides`）
- 列是月齡的表（如 3000 的表頭「幼犬幾個月/公斤」）：表頭只要有「幾個月」或「月齡」就把左欄當月齡，**即使表頭同時有「公斤」**；欄標題的「2 kg」「5 kg」是「成犬預期體重」，寫進 `expected_adult_weight_kg_*`，`body_weight_kg_*` 留空。
- 同一個 `<table>` 疊了兩段以上的表時（3000：「只餵乾糧」＋「乾濕換餵 每日1/2包…濕糧 85 g」）：資料列之後又連續出現 ≥2 列非資料列，就從第一個表頭列另起一段，重新計算表頭。**只有被切成多段的表**才用該段標題決定 `feed_mode`（含「乾」又含「濕」＝`MIXED`）與 `wet_pouch`（「每日1/2包」＝0.5）；只有一段的表行為不變。`row_no` 跨段接續編號，`(rc_item_code, table_no, row_no, col_no)` 仍然唯一。
- 寫不成份量的格子（如「轉換皇家小型成犬」）標 `PARTIAL`。
- 2026-12-07 修正前的資料包中，3000 的 40 格（34 OK＋6 PARTIAL）是錯的；修正後 `feeding_guide.csv` 只有這 40 列不同，其餘輸出檔不變。回歸測試：`backend/tests/test_pipeline_parse_guides.py`（虛構數字，不需資料包）。
