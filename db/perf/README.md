# 索引與查詢優化分析（報告用）

完整數字與執行計畫由 `run_perf.py` 自動產生在 [`results.md`](results.md)；每個計畫的全文在 `plans/`。本頁是解讀，表格可以直接貼進報告。

- **資料**：stress 資料庫，`pet_record` 1,635,174 筆（222 MB），合成資料（見 `docs/worklog/WP5.md`）。
- **環境**：本機 Docker PostgreSQL 16，`shared_buffers` 128 MB，JIT 關閉。
- **方法**：每個查詢暖機 1 次後，跑 5 次 `EXPLAIN (ANALYZE, BUFFERS)` 取平均。
- **索引情境**：「無效能索引」只有 PK／UNIQUE（刪掉 `db/ddl/04_indexes.sql`），「有效能索引」是正式設定。
- **重現**：

```powershell
$env:DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/petfeed_stress"
.venv\Scripts\python -X utf8 db/perf/run_perf.py --runs 5
```

## 總表（平均執行時間，毫秒）

| 實驗 | 寫法 | 無效能索引 | 有效能索引 | 說明 |
|---|---|---:|---:|---|
| E1 全所寵物最新體重（988 隻） | a 相關子查詢 `ORDER BY … LIMIT 1` | 7.4 | **2.8** | 推薦引擎快照的寫法 |
| | b `LATERAL … LIMIT 1` | 7.2 | 3.0 | 與 a 相同計畫 |
| | c `DISTINCT ON` | 103.0 | 12.1 | |
| | d `row_number()` | 82.1 | 12.5 | |
| E2 體重異常分析（A1） | a 視窗函式 `RANGE`（原寫法） | 877 | 939 | 索引無效 |
| | b `DISTINCT ON`＋`LATERAL` | 662 | 633 | |
| | c 從寵物出發的兩個 `LATERAL`（**現行**） | 294 | **252** | ＋`recorded_at` B-tree：182；＋BRIN：271 |
| E3 移轉列表第一頁 | a `count(*) OVER ()`＋`LIMIT`（原寫法） | 19.5 | 11.3 | 索引被抵銷 |
| | b 只取第一頁（**現行**） | 14.7 | **0.2** | 快約 65 倍 |
| | c 另查總數 `count(*)`（**現行**） | 1.1 | 0.3 | |

## E1：一間收容所所有寵物的最新體重

**結論**：「每隻寵物取最新一筆」用 `ORDER BY recorded_at DESC LIMIT 1`（相關子查詢或 `LATERAL`），比 `DISTINCT ON`／`row_number()` 快 4–14 倍。部分覆蓋索引 `ix_petrecord_weight` 再快 2.6 倍。

**解讀**：
- **寫法 a/b**：即使沒有效能索引，主鍵 `(pet_id, recorded_at)` 也能讓每隻寵物從最新一筆往回掃，找到第一筆有體重的就停。所以只要 7 ms。
- **加上效能索引**：`ix_petrecord_weight (pet_id, recorded_at DESC) INCLUDE (weight_kg) WHERE weight_kg IS NOT NULL` 讓計畫變成 *Index Only Scan*，只看「有體重」的紀錄，不必回表。讀取的區塊從 4,896 降到 3,321。另外 `ix_pet_shelter` 把寵物表的循序掃描換成 Bitmap 掃描。
- **寫法 c/d**：必須先把這 988 隻寵物的**所有**體重紀錄（數萬筆）讀出來再排序、去重。沒有效能索引時還要從磁碟讀 8,876 個區塊（約 70 MB）。

**取捨**：這個索引 51 MB，和主鍵差不多大，每次新增體重紀錄都要多維護一棵 B-tree。但「最新體重」是推薦、飼料總結、寵物頁最常用的查詢，值得付出這個代價。

## E2：體重異常分析（A1，近 90 天）

**結論**：這個分析的瓶頸在**寫法**，不在索引。改寫後從 877–939 ms 降到 252 ms（3.6 倍），三種寫法的結果完全相同。`db/analysis/a1_weight_anomalies.sql` 已改用寫法 c。

**解讀**：
- **原寫法 a 的計畫**：把 132 萬筆體重紀錄依 `(pet_id, recorded_at)` 全部掃一遍（*Index Only Scan*），用 *Join Filter* 丟掉 97 萬筆不在 90 天內的，剩下的 34 萬筆再做兩次視窗運算。
  - 「近 90 天」的界線來自 CTE 的 `max(recorded_at)`，規劃器不能把它當成索引條件。
  - 視窗函式又需要依寵物排序，所以有沒有效能索引都要處理幾十萬筆，時間差不多。
- **寫法 c**：從 5 萬隻寵物出發，每隻用兩次 `LATERAL … LIMIT 1` 直接沿 `ix_petrecord_weight` 找「最新一筆」與「25–35 天前的第一筆」。共約 10 萬次很短的索引查找，不必處理那 34 萬筆。

**候選索引**：
- **B-tree `pet_record (recorded_at)`**：只讓 `max(recorded_at)` 從平行循序掃描（約 70 ms）變成一次索引查找，總時間 252 → 182 ms。但它有 35 MB，而且 `pet_record` 是寫入最頻繁的表。為了一支離線分析省 70 ms 不划算，**不加進正式索引**。
- **BRIN `pet_record (recorded_at)`**：只有 24 kB，但幾乎沒有效果（271 ms）。BRIN 要求資料的物理順序和欄位值相關，而 `recorded_at` 的相關係數只有 0.16：紀錄是依寵物寫入的，不是依時間。如果是真實上線、依時間持續寫入的資料，相關係數會接近 1，BRIN 就會有效。

## E3：員工的移轉列表（第一頁 20 筆）

**結論**：原寫法用 `count(*) OVER ()` 一次查回資料與總筆數，會讓索引完全失效。拆成「第一頁」與「總數」兩個查詢後，第一頁從 11.3 ms 降到 0.2 ms（約 65 倍）。`backend/app/repositories/transfers.py` 已改用新寫法。

**解讀**：
- **原寫法的問題**：視窗函式 `count(*) OVER ()` 必須在 `LIMIT` 之前看到該收容所全部 2,638 筆移轉（各自 JOIN 寵物、品種、收容所、兩個帳號），再排序取前 20 筆。所以有沒有 `ix_transfer_shelter (shelter_id, created_at DESC)` 都一樣慢。有索引時命中的區塊反而更多（15,883），因為改走索引逐筆回表。
- **新寫法**：第一頁沿索引讀 20 筆就停（命中 181 個區塊）。總數只掃索引，不必回表、也不必 JOIN（命中 14 個區塊）。代價是多一次來回，但兩個查詢合計仍不到 1 ms。
- **其他列表**：專案裡還有 8 個列表查詢用了同樣的 `count(*) OVER ()` 寫法（寵物、申請、帳號、產品等），沒有逐一量測。它們多半是單一飼主或收容所的少量資料，或是管理者頁面，所以暫時保留，報告中列為已知的優化方向。

## 方法限制
- **熱快取**：資料多半已在作業系統或 PostgreSQL 的快取中，時間代表熱快取情況；冷快取時，讀取區塊數（read）多的寫法差距會更大。
- **時間有波動**：每次執行約有 ±10% 的差異（例如 E2 a 兩次完整執行分別是 795 ms 與 877 ms）。所以只比較倍數差距，不比較個位數的毫秒差。
- **合成資料**：`pet_record` 每隻寵物 5–15 天一筆，真實資料的記錄頻率可能不同。不過 E1 與 E3 的計畫形狀不受影響。
