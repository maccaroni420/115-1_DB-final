# 資料庫設計 v4 變更說明（步驟 3）

依據：你跑出來的完整資料（106 項產品、180 個包裝、1,215 格餵食指南、8,726 筆收容動物、152 筆 PChome 商品）。
> 📌 2026-12-07：本文件是 v4 的**設計變更紀錄**（當時相對於 26 張表）。v4 已實作在 `db/ddl/`；實作時與本文件不同的地方（犬貓皆可填預期成年體重等）見 [schema_deviations.md](../schema_deviations.md)；餵食表的格數已依 2026-12-07 修正後的資料包更新。

本文件只描述「與目前 Data Dictionary（26 張表）不同的地方」；確認後，步驟 4 再同步到 `競賽提案簡報草稿.md`。

## 1. 結論

- 資料表 **26 → 30 張**：新增 PRODUCT_SIZE、INGREDIENT_ALLERGEN、PRODUCT_BENEFIT、PRODUCT_PAIR；另有 8 張表的欄位變動。
- 每一項變更都對應到真實資料裡看到的現象（見下表「資料證據」），沒有「覺得可能需要」的欄位。
- 兩個原設計與資料衝突的地方被修正：**FEEDING_GUIDE 的結構放不下官網的表格**、**一個成分可以同時涉及多個過敏原類別**。

## 2. 變更總表

| # | 變更 | 資料證據 | 影響 |
|---|---|---|---|
| 1 | FEEDING_GUIDE 重新設計 | 1,215 格餵食表，維度有：目前體重、預期成年體重、月齡（含週齡）、活動量、體態（理想／過重）、乾濕搭配；份量有乾糧克數區間與濕糧包數。原本 5 欄放不下 | 重大 |
| 2 | 新增 PRODUCT_SIZE，移除 PRODUCT.weight_min_kg／weight_max_kg | 官網體型是 5 個固定類別（95 筆關聯：41 項單一體型、12 項兩種、6 項全體型），不是連續的體重區間 | 中 |
| 3 | 新增 INGREDIENT_ALLERGEN，移除 INGREDIENT.allergen_group | 「水解動物蛋白（家禽、魚肉）」同時是家禽與魚類；170 種成分中 40 種涉及過敏原 | 中 |
| 4 | INGREDIENT 改用官網完整寫法，新增 origin_unspecified | 「動物脂肪（家禽）」與「動物脂肪」是不同成分；15 種成分只寫「動物」「肉類」而未標示來源 | 中 |
| 5 | PRODUCT_PACKAGE：新增 unit_weight_g／unit_count，價格欄位擴充，sku 放寬為 14 碼 | 濕糧是「85 g × 12」；官網只列單罐，PChome 賣整盒，需以單價推算（9 個包裝）；有一個條碼是 14 碼 | 中 |
| 6 | PRODUCT 新增 model_code、environment、nfe_pct、composition_raw、additives_text、source_url；kcal_per_kg 改為 Not Null | 型號是價格比對的關鍵（103 種）；7 項是室內貓專用；熱量 106/106 都有 | 中 |
| 7 | 新增 PRODUCT_BENEFIT | 360 筆官方特色文字（106 項皆有）；競賽規定不得改寫官方資訊 | 小 |
| 8 | 新增 PRODUCT_PAIR | 109 組官方「濕糧搭配乾糧」配對；餵食表有 211 格乾濕搭配 | 小（v1 不使用） |
| 9 | BREED 新增 breed_code，擴充種子資料 | 官網以英文代碼標示專屬品種（29 項產品）；政府資料有 76 種品種寫法 | 小 |
| 10 | PET 新增 expected_adult_weight_kg、environment | 幼犬餵食表以「預期成年體重」為欄（191 格）；官網有室內貓專用產品 | 小 |
| 11 | RECOMMENDATION_ITEM 新增 portion_basis | 106 項產品中 20 項沒有可用的餵食表（19 項官網沒有、1 項格式特殊），需用熱量公式；要記錄份量是怎麼算的 | 小 |
| 12 | SHELTER_ANIMAL 補充清洗規則（不改欄位） | animal_update 有 2,009 筆空白、age 有 246 筆空白、closed_date 用 2999-12-31 當占位值 | 文件 |
| 13 | CONDITION 種子資料調整 | 官網有 9 種特殊需求代碼，其中 `pregnant`、`appetite_stimulation` 取代原本自訂的兩個 | 文件 |

## 3. 變更後的 Data Dictionary（只列有變動的表）

標記：**【新】** 新增、**【改】** 修改、**【刪】** 移除。

### PRODUCT（表 14，修改）

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| product_id | 產品代號 | bigint | PK | Not Null |  |
| rc_item_code | 官網產品編號 | varchar(10) |  | Not Null, Unique | 官網 mainItemCode |
| model_code 【新】 | 型號代碼 | varchar(12) |  |  | 如：DMMN；**不唯一**（FHNW 兩項產品共用，另有 2 項沒有型號） |
| product_name | 產品名稱 | varchar(50) |  | Not Null |  |
| species | 適用物種 | varchar(3) |  | Not Null | {DOG, CAT} |
| category | 產品種類 | varchar(4) |  | Not Null | {DRY, WET, MILK} |
| age_min_month | 適用最低月齡 | int |  | Not Null | ≥ 0 |
| age_max_month | 適用最高月齡 | int |  |  | 空值表示無上限 |
| neutered_target | 適用絕育狀態 | varchar(8) |  | Not Null | {ANY, NEUTERED} |
| environment 【新】 | 適用生活環境 | varchar(6) |  | Not Null | {ANY, INDOOR}；INDOOR 為室內專用產品 |
| protein_pct … ash_pct | 蛋白質、脂肪、纖維、灰分（%） | decimal(4,1) |  |  | 0–100；官網未列者為空值 |
| moisture_pct | 水分（%） | decimal(4,1) |  |  | 乾糧通常不列（53 項為空值） |
| nfe_pct 【新】 | 無氮浸出物（%） | decimal(4,1) |  |  | 0–100；僅部分產品列出 |
| kcal_per_kg 【改】 | 代謝能（kcal/kg） | decimal(6,1) |  | Not Null | > 0（106 項都有） |
| composition_raw 【新】 | 官網成分原文 | text |  |  | 原樣保留，顯示時不改寫（4 項沒有成分資料） |
| additives_text 【新】 | 官網添加劑原文 | text |  |  |  |
| description | 產品說明 | text |  |  |  |
| image_url | 產品圖片網址 | varchar(255) |  |  |  |
| source_url 【新】 | 官網產品頁網址 | varchar(255) |  |  | 用於出處標示 |
| status | 販售狀態 | varchar(12) |  | Not Null | {ON_SALE, DISCONTINUED} |

【刪】weight_min_kg、weight_max_kg（改由 PRODUCT_SIZE 表示）。

### PRODUCT_SIZE【新】

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| product_id | 產品代號 | bigint | PK, FK: PRODUCT(product_id) | Not Null |  |
| adult_size | 適用成犬體型 | varchar(6) | PK | Not Null | {XSMALL, SMALL, MEDIUM, LARGE, GIANT} |

- 對應官網 pet_size：x-small → XSMALL、mini → SMALL、medium → MEDIUM、maxi → LARGE、giant → GIANT。
- On Delete：product_id Cascade。trigger：產品物種必須為 DOG。貓產品沒有體型分類，不建立資料列。

### PRODUCT_PACKAGE（表 19，修改）

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| package_id | 包裝代號 | bigint | PK | Not Null |  |
| product_id | 產品代號 | bigint | FK: PRODUCT(product_id) | Not Null |  |
| sku | 商品條碼 | varchar(14) |  | Not Null, Unique | EAN-13；有 1 筆為 GTIN-14 |
| unit_weight_g 【新】 | 單罐／單包／單袋重量（公克） | int |  | Not Null | > 0 |
| unit_count 【新】 | 入數 | int |  | Not Null | ≥ 1；乾糧為 1，濕糧如 12 |
| net_weight_g 【改】 | 淨重（公克） | int |  | Not Null | 由 unit_weight_g × unit_count 計算（generated column） |
| list_price 【改】 | 參考價格（新台幣元） | decimal(8,2) |  |  | > 0；空值表示沒有價格 |
| price_basis 【新】 | 價格依據 | varchar(16) |  |  | {PACKAGE, DERIVED_PER_UNIT}；後者為「以整盒價格除以入數」推算的單價 |
| price_source 【新】 | 價格來源 | varchar(30) |  |  | 如：PChome 24h |
| price_observed_at 【新】 | 價格擷取日期 | date |  |  |  |
| status | 上架狀態 | varchar(9) |  | Not Null | {ON_SALE, OFF_SHELF} |

- CHECK：list_price 為空值時，price_basis、price_source、price_observed_at 也必須為空值，反之亦然。
- 預算計算以「每公克單價」為準：`list_price ÷ net_weight_g`。DERIVED_PER_UNIT 的包裝（unit_count = 1）已是單罐價格，計算方式相同。

### FEEDING_GUIDE（表 20，重新設計）

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| product_id | 產品代號 | bigint | PK, FK: PRODUCT(product_id) | Not Null |  |
| guide_no | 餵食建議序號 | int | PK | Not Null | ≥ 1 |
| feed_mode 【新】 | 餵食方式 | varchar(8) |  | Not Null | {DRY_ONLY, MIXED, WET_ONLY} |
| body_condition 【新】 | 適用體態 | varchar(10) |  | Not Null | {IDEAL, OVERWEIGHT, NA} |
| activity_level | 活動量 | varchar(6) |  | Not Null | {LOW, MEDIUM, HIGH, NA} |
| body_weight_kg_min 【改】 | 目前體重（下限） | decimal(5,2) |  |  | > 0 |
| body_weight_kg_max 【新】 | 目前體重（上限） | decimal(5,2) |  |  | ≥ 下限；單一數值時為空 |
| expected_adult_weight_kg_min 【新】 | 預期成年體重（下限） | decimal(5,2) |  |  | 幼犬、幼貓的表格使用 |
| expected_adult_weight_kg_max 【新】 | 預期成年體重（上限） | decimal(5,2) |  |  |  |
| age_month_min 【改】 | 月齡（下限） | decimal(4,1) |  |  | ≥ 0；週齡換算成月，例：3 週 = 0.7 |
| age_month_max 【新】 | 月齡（上限） | decimal(4,1) |  |  |  |
| dry_g_min 【改】 | 每日乾糧份量（公克，下限） | decimal(6,1) |  |  | > 0 |
| dry_g_max 【新】 | 每日乾糧份量（公克，上限） | decimal(6,1) |  |  | 官網寫區間時才有值（如 29–49 g） |
| wet_pouch 【新】 | 每日濕糧包數（罐數） | decimal(4,2) |  |  | > 0；如 5.5、0.25 |
| source_text 【新】 | 官網表格原文 | varchar(60) |  |  | 如：67 g (6/8 杯)，用於核對與顯示 |

- 【刪】body_weight_kg、age_month、daily_grams、原 Unique 限制。
- CHECK：DRY_ONLY → dry_g_min 非空且 wet_pouch 為空；WET_ONLY → wet_pouch 非空且 dry_g_min 為空；MIXED → 兩者皆非空。
- CHECK：body_weight_kg_min、expected_adult_weight_kg_min、age_month_min 至少有一個非空（每一列都必須能被查到）。
- **不再以 UNIQUE 限制內容重複。** 原設計用 NA／0 代替空值來讓 UNIQUE 生效；現在多個維度都是可空的區間，這個做法不再可行。guide_no 仍是主鍵，內容不重複由匯入程式在匯入時檢查。
- 份量換算：濕糧包數 × unit_weight_g = 公克數，推薦結果一律以公克儲存（RECOMMENDATION_ITEM.daily_grams）。

### INGREDIENT（表 17，修改）與 INGREDIENT_ALLERGEN【新】

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| ingredient_id | 成分代號 | int | PK | Not Null |  |
| ingredient_name 【改】 | 成分名稱 | varchar(60) |  | Not Null, Unique | 官網印刷的完整寫法，含括號內來源，如：動物脂肪（家禽） |
| origin_unspecified 【新】 | 來源是否未標示 | boolean |  | Not Null | TRUE：只寫「動物」「肉類」等，無法判斷過敏原類別 |

【刪】allergen_group（改由 INGREDIENT_ALLERGEN 表示）。

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| ingredient_id | 成分代號 | int | PK, FK: INGREDIENT(ingredient_id) | Not Null |  |
| allergen_group | 過敏原類別 | varchar(10) | PK | Not Null | {POULTRY, BEEF, PORK, FISH, DAIRY, EGG, WHEAT, SOY, CORN} |

- On Delete：ingredient_id Cascade。一個成分可對應多個類別（例：水解動物蛋白（家禽、魚肉）→ POULTRY、FISH）。

### PRODUCT_BENEFIT【新】

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| product_id | 產品代號 | bigint | PK, FK: PRODUCT(product_id) | Not Null |  |
| seq_no | 順序 | int | PK | Not Null | ≥ 1 |
| label | 特色標題 | varchar(50) |  | Not Null | 官網原文 |
| description | 特色說明 | text |  | Not Null | 官網原文，不改寫 |

- On Delete：product_id Cascade。用途：推薦原因引用官方文字；LLM 只能引用這裡的原文，不得自行改寫產品功效。

### PRODUCT_PAIR【新，v1 不使用】

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| product_id | 產品代號 | bigint | PK, FK: PRODUCT(product_id) | Not Null |  |
| partner_product_id | 官方建議搭配的產品 | bigint | PK, FK: PRODUCT(product_id) | Not Null |  |
| kind | 配對種類 | varchar(11) |  | Not Null | {BEST_MATCH}（資料中另有 ALTERNATIVE 欄位，目前全為 BEST_MATCH） |

- trigger：兩項產品的物種相同、種類不同（乾糧搭配濕糧）。為「乾濕糧搭配」後續擴充預留，若想精簡可不建。

### BREED（表 7，修改）

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| breed_id | 品種代號 | int | PK | Not Null |  |
| breed_code 【新】 | 品種代碼 | varchar(40) |  | Not Null, Unique | 官網英文代碼，如 poodle；另含 mixed_dog、mixed_cat、other_dog、other_cat |
| species | 物種 | varchar(3) |  | Not Null | {DOG, CAT} |
| breed_name | 品種名稱 | varchar(30) |  | Not Null | 含「米克斯犬」「米克斯貓」「其他犬」「其他貓」 |

- 「其他犬／其他貓」是對應不到時的備用品種（目前政府資料有 46 隻、約 0.5%）。政府資料的品種文字對應用的別名清單放在應用程式設定檔（`seed/breed.csv`），不另建資料表。

### PET（表 8，修改）

| Column Name | Meaning | Data Type | Key | Constraint | Domain |
| --- | --- | --- | --- | --- | --- |
| …（其餘欄位不變） |  |  |  |  |  |
| adult_size | 成年後體型（僅犬） | varchar(6) |  |  | {XSMALL, SMALL, MEDIUM, LARGE, GIANT}；貓為空值 |
| expected_adult_weight_kg 【新】 | 預期成年體重（僅犬，選填） | decimal(5,2) |  |  | > 0；幼犬可填，讓餵食表能內插；填寫時需落在 adult_size 的範圍內 |
| environment 【新】 | 生活環境 | varchar(7) |  |  | {INDOOR, OUTDOOR}；空值表示未知 |

- 從政府資料建檔時，體型的預設對應為 SMALL → SMALL、MEDIUM → MEDIUM、BIG → LARGE，由員工確認。
- 室內專用產品（environment = INDOOR）只推薦給 environment = INDOOR 的寵物；未知時不推薦，與「專屬需求優先」的規則一致。

### RECOMMENDATION_ITEM（表 22，修改）

新增 portion_basis varchar(7) Not Null {GUIDE, FORMULA}：份量取自餵食指南或熱量公式。

### SHELTER_ANIMAL（表 6，只補充清洗規則，欄位不變）

- source_updated_at：animal_update 空白時，依序改用 animal_createtime、animal_opendate（2,009 筆）。
- closed_date：資料集用 `2999-12-31` 表示沒有結束日，匯入時改為空值。
- age：空白（246 筆）保留為空值，代表年紀未知。
- bodytype：實際資料只有 SMALL、MEDIUM、BIG（沒有 MINI），Domain 維持不變。

## 4. 完整性規則的變動

**ON DELETE**
- CASCADE 清單新增：PRODUCT_SIZE、PRODUCT_BENEFIT、PRODUCT_PAIR（兩個外部鍵皆 Cascade），INGREDIENT_ALLERGEN（隨 INGREDIENT）。

**CHECK**
- PRODUCT_PACKAGE：價格四欄同有同無。
- FEEDING_GUIDE：feed_mode 與份量欄位一致；至少一個維度非空；各個 max ≥ min。

**Trigger**
- PRODUCT_SIZE：產品必須是 DOG。
- PRODUCT_PAIR：物種相同、種類不同。
- PET.adult_size 與 expected_adult_weight_kg：只限 DOG；兩者同時存在時，體重須落在體型範圍內。

**Unique**
- 新增 BREED.breed_code。移除 FEEDING_GUIDE 的四欄 Unique。PRODUCT.model_code **不加** Unique。

## 5. 對推薦流程（第 3 章）的影響

1. **餵食表選擇：** 成年用「目前體重 × 活動量」；體態為偏胖時用 OVERWEIGHT 的表（120 格）；幼犬貓用「月齡 × 預期成年體重」（191 格），重量落在兩欄之間時內插。
2. **公式備援成為必要：** 20 項產品沒有可用的餵食表（起始糧、AIRLIFT 罐頭等），全部都有熱量資料，因此「餵食表優先、熱量公式備援」的設計得到驗證，且要記錄 portion_basis。
3. **過敏排除：** 一個成分可涉及多個類別；沒有任何成分資料的產品（4 項）在寵物有過敏時直接排除；`origin_unspecified` 的成分維持「提示」。
4. **預算：** 有價格的產品 93／106；沒有價格者不納入預算比較，這個規則維持。
5. **室內專用：** 7 項產品使用 environment 條件；原本「不處理室內外環境」的決定改為處理（見下方待確認）。
6. **乾濕搭配：** 餵食表已有 211 格搭配資料，官方配對 109 組；v1 仍不提供搭配推薦，但資料已齊備，後續擴充成本低。
7. **官方文字：** 推薦原因只能引用 PRODUCT_BENEFIT 的原文與規則觸發結果，LLM 只負責串接語句。

## 6. 管線輸出 → 資料表對照（供匯入程式使用）

| CSV（data/clean/） | 資料表 | 備註 |
|---|---|---|
| product.csv | PRODUCT | rc_item_code 對應到 product_id；不載入 lifestages、density、retailers、legal_heading、range_code 等輔助欄位 |
| product_package.csv | PRODUCT_PACKAGE | 價格欄位已含 price_basis／source／observed_at |
| product_size.csv | PRODUCT_SIZE | 使用 adult_size 欄 |
| ingredient.csv、ingredient_allergen.csv、product_ingredient.csv | INGREDIENT、INGREDIENT_ALLERGEN、PRODUCT_INGREDIENT | lang 欄不載入；4 項產品沒有成分資料 |
| feeding_guide.csv | FEEDING_GUIDE | 只載入 parse_status = OK；`PARTIAL` 共 26 格需人工檢查（見 rc_qa.json） |
| product_benefit.csv | PRODUCT_BENEFIT | |
| product_mixfeed.csv | PRODUCT_PAIR | 可略過 |
| condition.csv、product_condition.csv | CONDITION、PRODUCT_CONDITION | 手動種子中的「僅轉介獸醫」清單需專業人士審核 |
| breed.csv、product_breed.csv | BREED、PRODUCT_BREED | |
| area.csv、shelter.csv、shelter_animal.csv、sync_log.csv | AREA、SHELTER、SHELTER_ANIMAL、SYNC_LOG | |

## 7. 需要你確認的事

1. **新增 4 張表（共 30 張）。** 其中 PRODUCT_PAIR（v1 不使用）與 PRODUCT_BENEFIT 較可有可無：後者我建議保留（出處合規）；前者想精簡可刪。
2. **PET.environment：** 這推翻了先前「不處理室內外」的決定，理由是資料中有 7 項室內專用產品。同意嗎？
3. **PET 同時有 adult_size（類別）與 expected_adult_weight_kg（數值，選填）：** 類別給一般使用者填、數值讓餵食表更準。如果想只留一個，我傾向保留類別。
4. **FEEDING_GUIDE 不再用 UNIQUE 限制內容重複**，改由匯入程式檢查。
5. **價格放在 PRODUCT_PACKAGE 的欄位裡（只存最新參考價）：** 不建價格歷史表。同意嗎？
6. **沒有成分資料的產品在寵物有過敏時直接排除**（4 項）。同意嗎？
7. **「僅轉介獸醫」的狀況清單**（腎臟、糖尿病等 8 項）是我寫的暫定清單，需要有專業背景的人審核。
8. 政府資料體型對應 BIG → LARGE 是預設，員工可修改。

## 8. 步驟 4 要同步到簡報草稿的地方

- 第 2 章：總表與關聯表（26 → 30 張）、「Royal Canin 官網欄位對應」表、設計原則 #5／#6／#10／#11、完整性規則四個清單、Data Dictionary（變動的 12 張表加新增的 4 張，並重新編號）、「目前不處理的範圍」（移除「室內外環境」，改寫「乾濕糧搭配」）。
- 第 3 章：輸入資料表（environment、expected_adult_weight）、餵食量計算（OVERWEIGHT 表、portion_basis）、過敏規則、特殊需求種子（`pregnant`、`appetite_stimulation`）、資料庫的對應表。
- 第 1 章：相關設定中的體型與體重描述。
- 簡報：第 14、A1 頁的「26 張資料表」→ 30 張。
