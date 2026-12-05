> ⚠️ 本文件描述的是舊的 Royal Canin 抓取流程（`etl/rc_*`）。新的資料來源是 `pipeline/`（見 `pipeline/README.md` 與 [data_insights.md](context/data_insights.md)），遷移完成後請重寫本文件。

# 資料建置說明（寫報告「資料建置方式」時引用）

## 重建步驟

```
python etl/init_db.py --reset                                   # 套用 db/ddl/*.sql
python etl/gov_sync.py --from-file data/raw/gov/animals_20261116.json
python etl/rc_load.py --simulated-prices                        # 加 --include-vet 可一併載入處方食品
python etl/seed_demo.py                                         # 示範帳號與合作收容所
```

`rc_load.py` 會先呼叫 `seed_reference.py` 載入品種與健康狀況；`data/raw/royalcanin/` 不在版控中，第一次要先跑 `python etl/rc_scrape.py`。

重新抓取原始資料：`python etl/gov_sync.py`（政府 API，另存當日快照）、`python etl/rc_scrape.py`（Royal Canin 產品頁，已抓過的略過）。

## 來源與筆數（2026-11-16 快照）

| 資料表 | 來源 | 筆數 |
|---|---|---|
| area / shelter / shelter_animal | 政府「動物認領養」OpenData API，全量 | 22 / 33 / 8,747 |
| product | Royal Canin 臺灣官網 sitemap 列出的 197 個產品頁中的零售產品 | 106 |
| product_package | 同上（條碼、淨重為真實資料；價格為估算） | 179 |
| ingredient / product_ingredient | 產品頁成分表 | 125 / 1,485 |
| feeding_guide | 產品頁餵食指南表格 | 794（80 項產品） |
| product_breed / product_condition | 產品頁的品種與特殊需求標示 | 29 / 33 |
| breed / condition | 人工整理（data/curated/） | 55 / 34 |

## 需要在報告中說明的處理

1. **官網沒有價格。** 官網臺灣站不販售商品，所有包裝的 price 都是 0。依規格「缺少的資訊以空值表示」，`rc_load.py` 預設把 `list_price` 存為 NULL；推薦時沒有價格的產品不算每月花費，設定預算時則被排除。展示用可加 `--simulated-prices`，依包裝淨重以 `data/curated/product_rules.json` 的 `price_model` 估算參考價（大包裝單價較低、品種專用與處方食品加成），畫面上會註明「非實際售價」。
2. **預設不載入獸醫處方食品**（87 項）。處方食品須經獸醫師指示使用，而本平台定位為不取代獸醫診斷的日常營養工具。「腎臟疾病」「糖尿病」「心臟疾病」「肝臟疾病」「胰臟炎」在 `conditions.json` 標為 `vet_referral`：寵物有這類 ACTIVE 狀況時，推薦結果為 `VET_REFERRAL`（提示轉介獸醫、不推薦飼料），載入產品時也不會把這類狀況連到產品。加上 `--include-vet` 可載入全部 193 項。
3. **餵食指南只收能可靠解析的表格。** 官網表格格式不一，目前支援：體重 × 活動量、幼犬月齡 × 預期成年體重、貓的理想體重表、濕糧包數（以單包重量換算公克）。體態欄位（瘦／正常／過重）schema 沒有對應欄位，只取「正常／理想」，`activity_level` 記為 `NA`。懷孕、幼貓體重區間、乾濕混餵等格式不收。零售產品中 80/106 有餵食指南，其餘由推薦引擎以代謝能推算。
4. **營養分析缺漏保留為 NULL。** 官網未提供該項目時不補 0（例如多數乾糧未標示水分）。
5. **過敏原歸類採關鍵字規則**（`allergen_rules`）。只歸類來源明確的成分；「肉及其相關產品」「動物脂肪」「水解動物蛋白」等未標示來源者為 NULL，因此對這類成分無法排除過敏原，推薦說明中應提醒使用者。
6. **政府資料只收犬、貓。** 其他類型的動物（例如兔、鳥）於同步時略過，計入 `sync_log.rows_skipped`；`rows_fetched = rows_upserted + rows_skipped + error_count`。
7. **政府資料的來源異動時間**：`animal_update` 約兩成為空，依序退回 `animal_createtime`、`cDate`。API 只列出公告中的動物；之後同步時已消失的動物會改為 `NONE`。
8. 4 個產品頁未載入：1 項液態營養品（不屬於 DRY／WET／MILK），其餘缺少產品代碼或物種。
