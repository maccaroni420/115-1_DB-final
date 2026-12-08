# 資料建置說明（寫報告「資料建置方式」時引用）

> 最後更新：2026-12-07。資料由資料負責人的 `pipeline/` 產生，再由 `etl/load_clean.py` 載入資料庫。逐項的資料觀察與數字來源見 [context/data_insights.md](context/data_insights.md)，已知問題與處理見 [SPEC.md §5](SPEC.md)。

## 重建步驟

```
python etl/init_db.py --reset        # 套用 db/ddl/01–04（30 張表）
python etl/load_clean.py             # 載入資料包（pipeline/data/clean/*.csv）
python etl/seed_demo.py              # 示範帳號、示範寵物與合作收容所
python etl/gen_synthetic.py --profile stress --seed 115   # 選用：大量合成資料（課程用，請用另一個資料庫）
```

資料包（`data.zip`，整個 `pipeline/data/`）不在 GitHub 上，取得方式見 README「取得資料包」。重新抓取原始資料用 `pipeline/run_all.py`（需要金鑰，見 `pipeline/README.md`）；政府資料另可由後端的「手動同步」或 `python etl/gov_sync.py` 更新。

## 來源與筆數

| 資料表 | 來源 | 筆數 |
|---|---|---|
| area / shelter / shelter_animal | 政府資料開放平臺「動物認領養」（2026-12-03 快照：抓取 8,741 筆、只收犬貓，略過 15 筆、0 筆拒絕） | 22 / 33 / 8,726 |
| product / product_package | Royal Canin 臺灣官網公開產品頁（零售產品；條碼、重量、入數為官網資料） | 106 / 180 |
| product_size / product_breed / product_condition / product_benefit | 同上（適用體型、品種專用、特殊需求、產品特色原文） | 95 / 29 / 33 / 360 |
| ingredient / ingredient_allergen / product_ingredient | 產品頁成分表；過敏原類別由管線依成分名稱歸類 | 170 / 42 / 1,481 |
| feeding_guide | 產品頁餵食指南表格（1,215 格，載入其中解析成功的 1,151 列） | 1,151（86 項產品） |
| product_pair | 官網「建議搭配」（109 組，載入 108 組） | 108 |
| list_price 等價格欄位 | PChome 24h 搜尋結果（單一平台參考價，取中位數） | 144／180 個包裝有價格；93／106 項產品至少一個價格 |
| breed / condition | 管線種子表（人工整理，`pipeline/seed/`） | 36 / 26 |
| account、pet、pet_record 等使用者資料 | **合成**：demo（少量示範）或 stress（大量，`pet_record` 160 萬筆以上；MongoDB 事件約 32 萬筆） | 見 `db/backup/petfeed_stress_manifest.json` |

合成資料一律可辨識：帳號信箱為 `…@synthetic.petfeed.test`，MongoDB 事件有 `synthetic: true`。**合成資料只用來示範方法與效能，不代表真實分布。**

## 需要在報告中說明的處理

1. **官網沒有價格。** 官網臺灣站所有商品的 price 都是 0，改取 PChome 作為單一參考價：135 個包裝整包直接對上、9 個以整盒單價推算（官網只列單罐、PChome 賣整盒；`price_basis = DERIVED_PER_UNIT`），其餘 36 個沒有價格；另有 7 筆 PChome 商品（官網沒有的型號）未匯入。價格連同來源與查詢日期一起存（`price_source`、`price_observed_at`，四個價格欄位同有同無，由 CHECK 保證）；沒有價格的產品仍會被推薦，只是不納入預算比較。
2. **官方文字不改寫。** 產品名稱、成分、營養、餵食表、產品特色都照官網原文使用；產品特色先經排除規則（百分比、研究／滿意度、疾病或器官宣稱）過濾才顯示，過濾規則在 `rules-v3.json`，標示「暫定，待審核」。Royal Canin 衍生資料依資料使用授權不進 GitHub。
3. **餵食指南只載入能可靠解析的格子。** 1,215 格中 `OK` 1,152、`EMPTY` 37、`PARTIAL` 26（8 項產品）；`EMPTY`／`PARTIAL` 不載入。載入時另有 1 格份量欄位與餵食方式不一致（略過）、4 格區間寫成由大到小（交換後載入，原文留在 `source_text`）。乾濕混餵（`MIXED`，208 列）已載入但 v1 推薦不使用。86 項產品有餵食表，其餘 20 項只能用熱量公式。2026-12-07 修正了 3000 號產品（幼犬表）的月齡與乾濕換餵解析，詳見 [worklog/A6-fix.md](worklog/A6-fix.md)。
4. **營養分析缺漏保留為 NULL。** 官網未標示的營養項目不補 0；`kcal_per_kg` 是例外（必填，熱量公式需要）。
5. **過敏原歸類。** 一個成分可涉及多個類別（`ingredient_allergen` 多對多，170 種成分中 40 種涉及過敏原）。只寫「動物」「肉類」等、來源未標示的成分（15 種，`origin_unspecified`）無法判斷，推薦時只提醒、不排除；沒有任何成分資料的 4 項產品，在寵物有過敏時一律不推薦。
6. **政府資料只收犬、貓。** 其他動物於清洗／同步時略過，計入 `sync_log.rows_skipped`；`rows_fetched = rows_upserted + rows_skipped + error_count`（`ck_sync_rows_balance`）。
7. **政府資料的欄位處理**（管線與 `gov_sync` 規則相同，有逐欄對照測試）：來源異動時間 `animal_update` 有 2,009 筆空白，依序退回 `animal_createtime`、`animal_opendate`；結案日 `2999-12-31` 是占位值，存為 NULL；品種是自由文字（76 種寫法），對應到 `breed`，46 隻（約 0.5%）對不到，歸為「其他犬／其他貓」；年紀空白 246 筆保留為未知；政府資料沒有體重與出生日期，建檔時由員工補。同步時已消失的動物會標為 `NONE`。
8. **轉介獸醫的健康狀況**（`condition.vet_referral`，8 項）：寵物有這類 ACTIVE 狀況時，推薦結果是 `VET_REFERRAL`（提示就醫、不推薦飼料）；清單尚未經專業審核，標示「暫定」。
