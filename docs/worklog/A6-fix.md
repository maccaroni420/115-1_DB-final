# A6 追查：幼犬產品有餵食表卻 100% 用公式估算（2026-12-06）

WP7 的 A6 分析發現「MNP 小型幼犬專用乾糧」「MNPW 小型幼犬主食濕糧」有官網餵食表，被推薦時卻 100% 用熱量公式估算份量。追查後兩項的原因不同。

## 原因

### MNPW（1099，濕糧）：設計如此，不是錯誤
- 它唯一的一張餵食表是「乾濕混餵」（`feed_mode = MIXED`：1 包濕糧＋若干克乾糧）。
- SPEC §7.4 規定 v1 不使用 MIXED 表：濕糧只看 `WET_ONLY` 列，所以引擎本來就沒有可用的表，改用公式是正確行為。
- 106 項產品中只有這一項是「只有 MIXED 表」。

### MNP（3000，乾糧）：資料包解析錯誤
官網的 HTML 表格（`pipeline/data/raw/rc/detail_3000.json`）其實是**兩段表放在同一個 `<table>` 裡**：

```
只餵乾糧                                    | 成犬預期體重
幼犬幾個月/公斤                              | 2 kg | 5 kg | 7 kg | 10 kg
2                                           | 49 g | 93 g | 113 g | 146 g
…（4、6、10、11 個月）
乾濕換餵每日1/2包皇家幼犬主食濕糧 85 g        | 成犬預期體重
幼犬幾個月/公斤                              | 2 kg | 5 kg | 7 kg | 10 kg
2                                           | 28 g | 72 g | 92 g | 125 g
…
```

列是**幼犬月齡**，欄是**成犬預期體重**。第一段是只餵乾糧，第二段是「每天 1/2 包濕糧＋乾糧」的乾濕混餵。

資料管線 `pipeline/clean_rc.py` 的 `parse_guides` 有兩個問題：
1. **月齡被當成體重**：左欄是純數字時，程式用表頭判斷單位（`unit_hint`）。規則是表頭有「月」**而且沒有**「公斤」才算月齡。這張表的表頭「幼犬幾個月/公斤」兩個都有，被判成體重，所以月齡寫進 `body_weight_kg_min`。接著「列是體重」又讓程式不把欄標題「2 kg」轉成預期成犬體重，結果 `age_month_*` 與 `expected_adult_weight_kg_*` 都是空的。
2. **第二段表頭沒被認出來**：程式只用第一個資料列之前的表頭。第二段的表頭列「乾濕換餵…」不是數字，被當成雜訊跳過，所以混餵的數字沿用第一段的表頭，也被標成「只餵乾糧」（`DRY_ONLY`）。

載入程式無法只靠 CSV 可靠地補回這些維度，自行改欄位也等於改寫官方資料，所以整批不載入。

- **原本的影響**：
  - 這 34 列（另有 6 格本來就是 PARTIAL）沒有月齡，引擎把它們當成「成犬表」。
  - MNP 只推薦給 2–10 個月的幼犬，所以實際上從未被用到，推薦結果沒有算錯。
  - 但資料庫裡存著「體重 2 kg → 49 g」這種錯誤的對應；只要規則改動，就可能把月齡當體重查表。

## 做了什麼
1. **`etl/load_clean.py`**：新增 `_header_not_parsed`。表頭寫的是月齡（「幾個月」「月齡」）或「預期」體重，但對應欄位是空的 → 不載入並計數（「表頭是月齡或預期成犬體重，但沒有解析到對應欄位」）。
   - 在真實資料包上只擋到 MNP 的 34 列 OK 格子；另外 2 格命中的是 4058 本來就是 PARTIAL 的格子，原本就不載入。
   - 載入後的餵食表 1,151 → **1,117 列**；有餵食表的產品 86 → 85。
   - 資料包的輸出格式沒有改。
2. **既有資料庫**：demo（`petfeed`）與 stress（`petfeed_stress`）用同一條件刪除這 34 列。在交易中執行，刪除筆數不是 34 就整筆回滾。沒有其他表參照 `feeding_guide`。
3. **A6 分析**：`has_feeding_guide` 改成「有引擎可用的餵食表」：乾糧看 `DRY_ONLY`、濕糧看 `WET_ONLY`。欄名改為「有可用的官網餵食表」。重新產生 `db/analysis/results.md`：100% 公式的前 15 名現在都是「否」，矛盾消失。
4. **備份**：重新備份 `petfeed_stress`。manifest 只有 `feeding_guide` 1151 → 1117，其餘筆數不變。
5. **文件**：SPEC §5.3、§5.4、O3 與 README 的筆數已更新。
6. **測試**：`test_load_clean.py` 的迷你資料包加入這個陷阱的例子，真實資料包的預期筆數改為 1,117，並檢查略過 34 列。

## 驗證
- 完整 `pytest backend/tests`：**443 個全部通過**；改完 A6 查詢後再跑 `test_api_stats.py`＋`test_load_clean.py`：20 個通過。
- 修正後的載入規則套用到真實資料包：1,117 列、85 項產品有餵食表（與資料庫刪除後的筆數相同）。

## 需要你做的事
- `db/backup/` 的兩個備份檔**已重新產生**。上傳雲端資料夾時，請用新的檔案；如果已經上傳過，請覆蓋。manifest 的雜湊已更新，舊檔還原時會被判定雜湊不符。
- 可以回報給資料提供者（**不影響 12/14 繳交，建議 12/14 之後再改**，因為換資料包要重建資料庫、重做備份）：
  1. `parse_guides` 判斷 `unit_hint` 時，表頭有「幾個月」或「月齡」就當月齡，即使同時出現「公斤」。
  2. 同一個 `<table>` 中遇到新的表頭列時，要另起一段，重新計算表頭、`feed_mode` 與 `wet_pouch`。3000 的第二段應為 `MIXED`、`wet_pouch = 0.5`。
- 新版資料包修好後，這些列的月齡與預期成犬體重會填在正確欄位，自動通過載入檢查，不用改程式。只需更新 `test_load_clean.py` 的預期筆數、重建資料庫、重新備份。

---

## 後續（2026-12-07）：資料管線已修正，資料包已切換

### 已完成
- **資料管線**：`pipeline/clean_rc.py` 的 `parse_guides` 兩個問題都修好了。表頭有「幾個月」或「月齡」就當月齡（即使同時有「公斤」）；同一個 `<table>` 內遇到連續的新表頭列就另起一段，該段的標題決定 `feed_mode` 與 `wet_pouch`。細節見 `pipeline/README.md`「餵食指南的解析規則」。
- 用真實原始頁面重跑整條清洗：**只有 `feeding_guide.csv` 的 3000 那 40 列不同**（其餘檔案內容相同，只有重跑時的觀察日期不同，已忽略）。3000 修正後：17 格 `DRY_ONLY`＋17 格 `MIXED`（`wet_pouch = 0.5`）皆為 `OK`，月齡與預期成犬體重都填在正確欄位，另 6 格 `PARTIAL`（「轉換皇家小型成犬」）。1,215 格總數與 OK／EMPTY／PARTIAL 的數量都不變。
- **資料包已切換**：資料負責人把新的 `feeding_guide.csv` 放進 `pipeline/data/clean/`，並更新雲端的 `data.zip`（整個 `pipeline/data/`）。**組員請重新下載 `data.zip` 並覆蓋本機的 `pipeline/data/`**；沒有更新的話，本機的 `test_real_pack_counts` 會失敗（預期值已改為 1,151，舊資料包載入是 1,117），這是預期中的提醒，不是程式錯誤。
- **程式只改一處**：`backend/tests/test_load_clean.py::test_real_pack_counts` 的預期值 `feeding_guide` 1,117 → **1,151**、「表頭是月齡…」略過 34 → **0**。`etl/load_clean.py` 沒有改，載入端的保護機制保留。新增回歸測試 `backend/tests/test_pipeline_parse_guides.py`（4 個，虛構數字、不需要資料包；在舊版 `clean_rc.py` 上 2 個失敗，修正後全過）。
- **`pytest backend/tests`：446 通過、1 略過。**

| | 舊資料包 | 修正後資料包 |
|---|---|---|
| `feeding_guide` 載入列數 | 1,117 | **1,151** |
| 「表頭是月齡…沒有解析到對應欄位」略過數 | 34 | **0** |
| 有餵食表的產品數 | 85 | **86**（MNP 3000 回來；沒有餵食表的剩 20 項） |
| 載入的 `MIXED` 列數 | 191 | 208（3000 的 17 列；引擎 v1 不使用 MIXED） |
| 載入的 `wet_pouch` 列數 | 293 | 310 |

### 對推薦結果的影響（已驗證）
- **demo 資料不受影響**：用新舊兩個資料包各建一份 demo 資料庫，16 隻示範寵物的推薦結果（產品、份量、`portion_basis`）**完全相同**，因為沒有示範寵物會用到 MNP。
- **MNP（2–10 個月、成犬預期 ≤10 kg 的小型幼犬）的份量改變**：舊資料包沒有 MNP 的餵食表，所有幼犬不論預期體重都得到同一個公式值（78 g、`FORMULA`）；新資料包直接查官網表：

| 幼犬月齡 / 預期成犬體重 | 舊 | 新 | 官網表 |
|---|---|---|---|
| 4 個月 / 5 kg | 78 g `FORMULA` | **110 g `GUIDE`** | 110 g |
| 4 個月 / 2 kg | 78 g `FORMULA` | **55 g `GUIDE`** | 55 g |
| 6 個月 / 7 kg | 78 g `FORMULA` | **141 g `GUIDE`** | 141 g |
| 8 個月 / 6 kg | 78 g `FORMULA` | 121 g `GUIDE` | 官網表沒有 8 個月：8 與 6、10 個月等距，引擎取較小的 6 個月那列，再依預期體重在 5 kg（100 g）與 7 kg（141 g）之間內插 |

### 已完成（2026-12-08）：重建 stress 資料庫與備份
2026-12-08 已照下列指令做完：`load_clean.py` 載入 `feeding_guide` 1,151 列且沒有「表頭是月齡」警告；stress 重建與合成資料產生共 856 秒；`etl/backup.py dump` 後 manifest 的 `feeding_guide` 為 1,151，兩個備份檔已覆蓋雲端；`db/analysis/results.md` 的 A6 不再列出 MNP（只剩 MNPW，設計如此）。資料包同時改放新的雲端資料夾（連結見 README「3. 取得資料包」）。合成資料的筆數與 12-06 版略有不同（例如 `pet` 50,024 → 50,016、`recommendation_item` 99,835 → 99,853），因為推薦引擎的輸出已隨新資料包改變；以下是當時規劃的步驟與預期，保留作紀錄。

`petfeed_stress`、`db/backup/` 和 `db/analysis/results.md` 目前還是舊資料包的結果（合成推薦是用舊資料包的引擎輸出產生的，MNP 一律走公式）。要與新資料包一致就需要重建；沒有重建也不會出錯，只是 A6 分析與備份 manifest 仍顯示舊的筆數。

```powershell
# 1. 先用新資料包確認載入沒有警告（應顯示 feeding_guide 1,151，且沒有「表頭是月齡」那一行）
.venv\Scripts\python -X utf8 etl/load_clean.py --reset
.venv\Scripts\python -X utf8 etl/seed_demo.py                      # demo 資料庫（petfeed）

# 2. 重建 stress（--anchor 沿用上次的基準日，日期型的分析結果才能與上次比較）
$env:DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/petfeed_stress"
$env:MONGO_DB = "petfeed_stress"
.venv\Scripts\python -X utf8 etl/init_db.py --reset
.venv\Scripts\python -X utf8 etl/load_clean.py
.venv\Scripts\python -X utf8 etl/seed_demo.py
.venv\Scripts\python -X utf8 etl/gen_synthetic.py --profile stress --seed 115 --anchor 2026-12-05   # 約 12 分鐘

# 3. 重新跑分析（更新 db/analysis/results.md）與效能實驗（結果只會因資料微小差異而略有不同，可選）
.venv\Scripts\python -X utf8 db/analysis/run_all.py
.venv\Scripts\python -X utf8 db/perf/run_perf.py --runs 5          # 可選

# 4. 重新備份、更新 manifest，並覆蓋雲端上的兩個備份檔
.venv\Scripts\python -X utf8 etl/backup.py dump --db petfeed_stress
```

重建後預期會變的地方：
- `db/analysis/results.md` 的 **A6**（「最常只能用公式估算份量的產品」）：MNP 不應再是 100% 公式；MNPW（只有乾濕混餵表，v1 不使用）仍然只能用公式，這是設計。其他分析（A1–A5、M1–M3）的數字會因合成推薦略有不同而小幅變動。
- `db/backup/petfeed_stress_manifest.json`：`feeding_guide` 1117 → 1151，兩個備份檔的雜湊與大小。
- 報告若引用 A6，請改用新的結果；WP7、WP9 的 worklog 是當時的紀錄，不需要改。

## 補充（2026-12-10）：重新產生備份檔
- 雲端資料夾還沒有 12-08 版的備份檔，所以用同樣的指令（`--seed 115 --anchor 2026-12-05`）在本機重建 `petfeed_stress`，約 14 分鐘，再重新備份，並覆蓋 manifest。
- 與 12-08 的 manifest 相比，30 張表只有 `recommendation_item` 不同（99,853 → 99,876，多 23 筆），MongoDB 事件同為 320,000。原因是 `etl/seed_demo.py` 依執行當天的日期產生示範資料，`--anchor` 只固定合成資料的日期。A2–A6 分析結果因此有個位數的差異。
- 同時用新資料包與新 schema 重建 demo 資料庫（`petfeed`）：`feeding_guide` 1,151 列，`body_condition` 為 IDEAL／OVER／NA。
- 完整 `pytest backend/tests`：**448 個全部通過**（新資料包）。
- 兩個新的備份檔需要上傳到 README「備份與還原」的雲端資料夾，覆蓋同名檔案；manifest 的雜湊對應這次的檔案。
