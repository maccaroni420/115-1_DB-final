# 效能實驗結果（自動產生，請勿手動編輯）

- 產生時間：2026-12-06 14:37；指令：`python -X utf8 db/perf/run_perf.py --runs 5`
- 環境：PostgreSQL 16.16 (Debian 16.16-1.pgdg13+1) on x86_64-pc-linux-gnu（Docker，本機）；shared_buffers 128MB、work_mem 4MB；JIT 關閉
- 資料：stress 資料庫（合成資料，見 docs/worklog/WP5.md）；`pet_record` 1,635,174 筆、222 MB；實驗用收容所 49（在所寵物 988、移轉 2638 筆）；`pet_record.recorded_at` 的物理排序相關係數 0.16
- 方法：每個查詢先暖機 1 次，再執行 5 次 `EXPLAIN (ANALYZE, BUFFERS)`，表中為執行時間平均（最小）。「無效能索引」＝只有 PK／UNIQUE（刪除 `db/ddl/04_indexes.sql` 的索引，等同 `init_db --no-indexes`）。緩衝區為頂層節點的 shared hit／read（8 KB 區塊）。資料多半已在快取中，時間代表「熱快取」情況。
- 索引大小：`ix_petrecord_weight` 51 MB、`pet_record_pkey` 49 MB、`perf_petrecord_time` 35 MB、`perf_petrecord_brin` 24 kB

## E1 一間收容所所有寵物的最新體重

飼料總結對全所寵物逐一取快照、收容所寵物清單也要顯示最新體重；推薦引擎的快照用的是 (a) 的寫法。pet_record 是最大的表（163 萬筆）。

| 寫法 | 無效能索引 | 有效能索引 | 結果列數 |
|---|---:|---:|---:|
| a 相關子查詢 ORDER BY … LIMIT 1 | 7.4 ms（7.2）<br>hit 4,896 / read 0 | 2.8 ms（2.4）<br>hit 3,321 / read 0 | 988 |
| b LEFT JOIN LATERAL … LIMIT 1 | 7.2 ms（6.9）<br>hit 4,896 / read 0 | 3.0 ms（2.4）<br>hit 3,321 / read 0 | 988 |
| c DISTINCT ON | 103.0 ms（85.9）<br>hit 9,784 / read 8,876 | 12.1 ms（11.7）<br>hit 3,445 / read 0 | 987 |
| d 視窗函式 row_number() | 82.1 ms（79.0）<br>hit 10,456 / read 8,204 | 12.5 ms（12.1）<br>hit 3,445 / read 0 | 987 |

主要執行計畫節點：

- **a 相關子查詢 ORDER BY … LIMIT 1／無效能索引**（完整計畫：`db/perf/plans/E1_a_無效能索引.txt`）
  ```
  Seq Scan on pet
    Limit
      Index Scan using pet_record_pkey
  ```
- **a 相關子查詢 ORDER BY … LIMIT 1／有效能索引**（完整計畫：`db/perf/plans/E1_a_有效能索引.txt`）
  ```
  Bitmap Heap Scan on pet
    Bitmap Index Scan using ix_pet_shelter
    Limit
      Index Only Scan using ix_petrecord_weight
  ```
- **b LEFT JOIN LATERAL … LIMIT 1／無效能索引**（完整計畫：`db/perf/plans/E1_b_無效能索引.txt`）
  ```
  Nested Loop
    Seq Scan on pet
    Limit
      Index Scan using pet_record_pkey
  ```
- **b LEFT JOIN LATERAL … LIMIT 1／有效能索引**（完整計畫：`db/perf/plans/E1_b_有效能索引.txt`）
  ```
  Nested Loop
    Bitmap Heap Scan on pet
      Bitmap Index Scan using ix_pet_shelter
    Limit
      Index Only Scan using ix_petrecord_weight
  ```
- **c DISTINCT ON／無效能索引**（完整計畫：`db/perf/plans/E1_c_無效能索引.txt`）
  ```
  Unique
    Gather Merge
      Sort
        Hash Join
          Seq Scan on pet_record
          Hash
            Seq Scan on pet
  ```
- **c DISTINCT ON／有效能索引**（完整計畫：`db/perf/plans/E1_c_有效能索引.txt`）
  ```
  Unique
    Sort
      Nested Loop
        Bitmap Heap Scan on pet
          Bitmap Index Scan using ix_pet_shelter
        Index Only Scan using ix_petrecord_weight
  ```
- **d 視窗函式 row_number()／無效能索引**（完整計畫：`db/perf/plans/E1_d_無效能索引.txt`）
  ```
  Subquery Scan
    WindowAgg
      Gather Merge
        Sort
          Hash Join
            Seq Scan on pet_record
            Hash
              Seq Scan on pet
  ```
- **d 視窗函式 row_number()／有效能索引**（完整計畫：`db/perf/plans/E1_d_有效能索引.txt`）
  ```
  Subquery Scan
    WindowAgg
      Sort
        Nested Loop
          Bitmap Heap Scan on pet
            Bitmap Index Scan using ix_pet_shelter
          Index Only Scan using ix_petrecord_weight
  ```

## E2 A1 體重異常變化分析（掃描近 90 天紀錄）

報告用分析中最慢的一支（db/analysis/a1_weight_anomalies.sql）：找出最新體重與約 30 天前相比變化超過 5% 的成年寵物。三種寫法的結果完全相同（同樣 50 筆、同樣的寵物與變化率）。

| 寫法 | 無效能索引 | 有效能索引 | ＋B-tree (recorded_at) | ＋BRIN (recorded_at) | 結果列數 |
|---|---:|---:|---:|---:|---:|
| a 視窗函式 RANGE（A1 原寫法） | 877.4 ms（797.9）<br>hit 19,328 / read 14,648 | 939.4 ms（882.2）<br>hit 11,705 / read 13,121 | 867.9 ms（814.2）<br>hit 9,185 / read 0 | 926.5 ms（863.5）<br>hit 13,881 / read 10,945 | 50 |
| b DISTINCT ON 取最新＋LATERAL 找 30 天前 | 662.3 ms（595.5）<br>hit 146,764 / read 26,087 | 632.9 ms（624.1）<br>hit 127,785 / read 12,449 | 565.1 ms（552.9）<br>hit 124,593 / read 0 | 658.0 ms（618.1）<br>hit 129,961 / read 10,273 | 50 |
| c 從寵物出發：兩個 LATERAL … LIMIT 1 | 294.3 ms（289.4）<br>hit 331,203 / read 25,094 | 252.1 ms（245.6）<br>hit 271,213 / read 11,777 | 182.2 ms（180.1）<br>hit 267,349 / read 0 | 271.4 ms（241.8）<br>hit 273,389 / read 9,601 | 50 |

主要執行計畫節點：

- **a 視窗函式 RANGE（A1 原寫法）／無效能索引**（完整計畫：`db/perf/plans/E2_a_無效能索引.txt`）
  ```
  Limit
    Sort
      WindowAgg
        Nested Loop
          Nested Loop
            Subquery Scan
              WindowAgg
                Incremental Sort
  ```
- **a 視窗函式 RANGE（A1 原寫法）／有效能索引**（完整計畫：`db/perf/plans/E2_a_有效能索引.txt`）
  ```
  Limit
    Sort
      WindowAgg
        Nested Loop
          Nested Loop
            Subquery Scan
              WindowAgg
                Incremental Sort
  ```
- **a 視窗函式 RANGE（A1 原寫法）／＋B-tree (recorded_at)**（完整計畫：`db/perf/plans/E2_a__B_tree_recorded_at_.txt`）
  ```
  Limit
    Sort
      WindowAgg
        Nested Loop
          Nested Loop
            Subquery Scan
              WindowAgg
                Incremental Sort
  ```
- **a 視窗函式 RANGE（A1 原寫法）／＋BRIN (recorded_at)**（完整計畫：`db/perf/plans/E2_a__BRIN_recorded_at_.txt`）
  ```
  Limit
    Sort
      WindowAgg
        Nested Loop
          Nested Loop
            Subquery Scan
              WindowAgg
                Incremental Sort
  ```
- **b DISTINCT ON 取最新＋LATERAL 找 30 天前／無效能索引**（完整計畫：`db/perf/plans/E2_b_無效能索引.txt`）
  ```
  Limit
    Sort
      Nested Loop
        Hash Join
          Unique
            Sort
              Nested Loop
                Aggregate
  ```
- **b DISTINCT ON 取最新＋LATERAL 找 30 天前／有效能索引**（完整計畫：`db/perf/plans/E2_b_有效能索引.txt`）
  ```
  Limit
    Sort
      Nested Loop
        Hash Join
          Unique
            Nested Loop
              Index Only Scan using ix_petrecord_weight
              Materialize
  ```
- **b DISTINCT ON 取最新＋LATERAL 找 30 天前／＋B-tree (recorded_at)**（完整計畫：`db/perf/plans/E2_b__B_tree_recorded_at_.txt`）
  ```
  Limit
    Sort
      Nested Loop
        Hash Join
          Unique
            Nested Loop
              Index Only Scan using ix_petrecord_weight
              Materialize
  ```
- **b DISTINCT ON 取最新＋LATERAL 找 30 天前／＋BRIN (recorded_at)**（完整計畫：`db/perf/plans/E2_b__BRIN_recorded_at_.txt`）
  ```
  Limit
    Sort
      Nested Loop
        Hash Join
          Unique
            Nested Loop
              Index Only Scan using ix_petrecord_weight
              Materialize
  ```
- **c 從寵物出發：兩個 LATERAL … LIMIT 1／無效能索引**（完整計畫：`db/perf/plans/E2_c_無效能索引.txt`）
  ```
  Limit
    Aggregate
      Gather
        Aggregate
          Seq Scan on pet_record
    Sort
      Nested Loop
        Nested Loop
  ```
- **c 從寵物出發：兩個 LATERAL … LIMIT 1／有效能索引**（完整計畫：`db/perf/plans/E2_c_有效能索引.txt`）
  ```
  Limit
    Aggregate
      Gather
        Aggregate
          Seq Scan on pet_record
    Sort
      Nested Loop
        Nested Loop
  ```
- **c 從寵物出發：兩個 LATERAL … LIMIT 1／＋B-tree (recorded_at)**（完整計畫：`db/perf/plans/E2_c__B_tree_recorded_at_.txt`）
  ```
  Limit
    Result
      Limit
        Index Only Scan using perf_petrecord_time
    Sort
      Nested Loop
        Nested Loop
          Seq Scan on pet
  ```
- **c 從寵物出發：兩個 LATERAL … LIMIT 1／＋BRIN (recorded_at)**（完整計畫：`db/perf/plans/E2_c__BRIN_recorded_at_.txt`）
  ```
  Limit
    Aggregate
      Gather
        Aggregate
          Seq Scan on pet_record
    Sort
      Nested Loop
        Nested Loop
  ```

## E3 員工的領養移轉列表（第一頁 20 筆）

收容所員工「移轉紀錄」頁（backend/app/repositories/transfers.list_by_shelter）。原寫法用 count(*) OVER () 一次取得總筆數；依本實驗改為 b＋c 兩個查詢（現行寫法）。

| 寫法 | 無效能索引 | 有效能索引 | 結果列數 |
|---|---:|---:|---:|
| a 原寫法：count(*) OVER () ＋ LIMIT | 19.5 ms（16.5）<br>hit 1,472 / read 0 | 11.3 ms（10.6）<br>hit 15,883 / read 0 | 20 |
| b 現行：只取第一頁（ORDER BY … LIMIT） | 14.7 ms（13.0）<br>hit 1,472 / read 0 | 0.2 ms（0.2）<br>hit 181 / read 0 | 20 |
| c 現行：另外查總數 count(*) | 1.1 ms（1.1）<br>hit 322 / read 0 | 0.3 ms（0.3）<br>hit 14 / read 0 | 1 |

主要執行計畫節點：

- **a 原寫法：count(*) OVER () ＋ LIMIT／無效能索引**（完整計畫：`db/perf/plans/E3_a_無效能索引.txt`）
  ```
  Limit
    Sort
      WindowAgg
        Hash Join
          Nested Loop
            Nested Loop
              Seq Scan on shelter
              Hash Join
  ```
- **a 原寫法：count(*) OVER () ＋ LIMIT／有效能索引**（完整計畫：`db/perf/plans/E3_a_有效能索引.txt`）
  ```
  Limit
    Incremental Sort
      WindowAgg
        Nested Loop
          Nested Loop
            Nested Loop
              Nested Loop
                Nested Loop
  ```
- **b 現行：只取第一頁（ORDER BY … LIMIT）／無效能索引**（完整計畫：`db/perf/plans/E3_b_無效能索引.txt`）
  ```
  Limit
    Sort
      Hash Join
        Nested Loop
          Nested Loop
            Seq Scan on shelter
            Hash Join
              Hash Join
  ```
- **b 現行：只取第一頁（ORDER BY … LIMIT）／有效能索引**（完整計畫：`db/perf/plans/E3_b_有效能索引.txt`）
  ```
  Limit
    Incremental Sort
      Nested Loop
        Nested Loop
          Nested Loop
            Nested Loop
              Nested Loop
                Index Scan using ix_transfer_shelter
  ```
- **c 現行：另外查總數 count(*)／無效能索引**（完整計畫：`db/perf/plans/E3_c_無效能索引.txt`）
  ```
  Aggregate
    Seq Scan on adoption_transfer
  ```
- **c 現行：另外查總數 count(*)／有效能索引**（完整計畫：`db/perf/plans/E3_c_有效能索引.txt`）
  ```
  Aggregate
    Index Only Scan using ix_transfer_shelter
  ```
