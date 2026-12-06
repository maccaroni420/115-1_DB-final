# WP8：索引與查詢優化實驗（2026-12-06）

## 做了什麼

### 1. 量測腳本 `db/perf/run_perf.py`
對 stress 資料庫（`pet_record` 163 萬筆）執行，流程：
1. `VACUUM ANALYZE`。
2. 刪除 `db/ddl/04_indexes.sql` 的所有效能索引，只留 PK／UNIQUE（等同 `init_db --no-indexes`），量測。
3. 重建效能索引，再量測。
4. 為 E2 另外建兩個候選索引（B-tree、BRIN），量完就刪。

每個查詢暖機 1 次，再跑 5 次 `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`，取平均與最小值，並記錄緩衝區命中／讀取數與執行計畫節點。結束時（包含中途出錯）一定會把正式索引補回來、刪掉候選索引。
- 自動產生 `db/perf/results.md`（數字與計畫摘要）和 `db/perf/plans/*.txt`（26 份完整計畫）。
- 手寫解讀放在 `db/perf/README.md`，總表與每個實驗的說明可以直接貼進報告。

### 2. 三個實驗與結論（平均毫秒）

| 實驗 | 原本 | 優化後 | 關鍵 |
|---|---:|---:|---|
| E1 全所 988 隻寵物的最新體重 | 7.4（只有 PK） | 2.8 | 部分覆蓋索引 `ix_petrecord_weight` → Index Only Scan；`DISTINCT ON`／`row_number()` 寫法慢 4–14 倍 |
| E2 A1 體重異常分析 | 877–939 | 252 | **寫法比索引重要**：從寵物出發的兩個 `LATERAL … LIMIT 1`，避免掃描並視窗運算 34 萬筆 |
| E3 移轉列表第一頁 | 11.3 | 0.2 | `count(*) OVER ()` 讓索引失效；改成「第一頁＋另查總數」 |

- E2 試了兩個候選索引：
  - `recorded_at` 的 B-tree：再降到 182 ms，但它有 35 MB，而且建在寫入最頻繁的表上，只為一支離線分析不划算，**不採用**。
  - BRIN：幾乎無效。`recorded_at` 的物理排序相關係數只有 0.16，因為資料是依寵物寫入的。這可以在報告中當作 BRIN 適用條件的實例。

### 3. 依實驗結果改的程式
- `db/analysis/a1_weight_anomalies.sql` 改用 E2 寫法 c，結果完全相同（同樣 101 隻、前 50 筆一致），640 → 267 ms。原寫法保留在效能腳本中當對照組。
- `backend/app/repositories/transfers.py`：`list_by_shelter` 拆成「取一頁」與 `count_by_shelter`（依照一個函式一個語句的規則），`services/transfer.py` 合併兩個結果。API 回應格式不變。
- 其他 8 個列表查詢也用 `count(*) OVER ()`，沒有逐一量測，暫時保留，列為已知的優化方向。

### 4. 驗證
- 三種 E2 寫法在 stress 資料上的結果逐筆相同（寵物編號與變化率總和一致）。
- `db/analysis/results.md` 已重新產生。
- **完整 `pytest backend/tests`：443 個全部通過。**

## 下一步
WP9：備份（`pg_dump -Fc`＋`mongodump`）、README 還原步驟、從乾淨的 clone 照 README 走一次。
另外待查：A6 發現幼犬產品有餵食表卻 100% 用公式估算（見 WP7.md）。
