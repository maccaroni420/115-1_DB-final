# WP-R：報告數據重跑清單（2026-12-11 建立）

目的：期末報告（`report/report_LaTex/main.tex`）裡所有「由資料庫或程式算出來」的數字，必須與**目前的資料庫與程式**一致。執行者（agent）逐項重跑、核對，不一致就改 `main.tex` 並在下表記錄結果。**不要憑印象改數字，也不要改動資料來讓數字符合報告。**

## 為什麼要重跑（已知的不一致）

- 報告的分析結果寫「2026-12-08 執行」，但 `db/analysis/results.md` 是 2026-12-10 23:54 重新產生的；`db/perf/results.md` 則是 2026-12-06 產生。報告引用的數字可能已經過期。
- `docs/worklog/A6-fix.md`：2026-12-07 修正餵食表解析後，`feeding_guide` 由 1,151 列變成 **1,117 列**，有餵食表的產品由 86 項變成 **85 項**；報告表格（`FEEDING_GUIDE` 筆數）仍是 1,151。
- 報告寫 API 端點「74 個」；`backend/app/routers` 目前有 75 個 `@router` 裝飾器，另有 `/api/health`。
- DDL 的外部鍵為 51 個：**36 個 RESTRICT、15 個 CASCADE**（舊報告寫 37／14，已在本次修正；請順便確認其他結構性數字）。

## 重跑項目

| # | 報告位置 | 內容 | 來源／指令 | 要核對的數字 |
|---|---|---|---|---|
| R1 | 3.1 資料筆數表（`tab:data`）、備份段落 | stress 資料庫各表與 MongoDB 筆數、備份檔大小 | `db/backup/petfeed_stress_manifest.json`；必要時重跑 `etl/backup.py`（schema 變動後備份須重新產生，見 `報告要求與格式.md` §6.5） | 每一列筆數、`pg_dump` 28 MB、`mongodump` 14 MB、`PET_RECORD` 1,635,174 |
| R2 | 摘要與 2.1–2.3 | 結構統計 | 對 `db/ddl/*.sql` 或資料庫計數：表、欄位、外部鍵（RESTRICT／CASCADE）、trigger、索引 | 30 表、227 欄、51 FK（36／15）、16 trigger、索引數 |
| R3 | 2.6 前後端整合 | REST 端點數 | 啟動後端，從 `/openapi.json` 計算路徑×方法 | 目前寫 75（另有 `/api/health`） |
| R4 | 3.3 資料分析功能 A1–A6、M1–M3 | 每項分析的結果 | `python -X utf8 db/analysis/run_all.py` → `db/analysis/results.md` | A1：101 隻、最大 −7.7%；A3、A5、A6 的數字；M2 點擊率 37.2%／21.1%／12.2%；M3 尖峰時段；各分析的執行時間 |
| R5 | 3.4 效能優化（E1–E3） | 有／無索引的執行時間、執行計畫 | `python -X utf8 db/perf/run_perf.py --runs 5` → `db/perf/results.md` | 163 萬筆、222 MB；E1 a/b/c 各欄 ms；E2；E3；索引大小 |
| R6 | 3.6 併行控制 | 併行示範輸出 | `python scripts/concurrency_demo.py`（需先啟動後端與資料庫） | 每個情境的結果與回應碼 |
| R7 | 1.2、3.1、限制與未來工作 | 餵食表與產品數 | `docs/data_notes.md`、資料庫 `feeding_guide` | 1,117 列、85 項有餵食表（舊報告 1,151／86）；官網 106 項產品、其餘只用熱量公式的數量 |
| R8 | 3.x（若有提到） | 測試數量與通過情況 | `pytest`（backend）、`report/tools/tests` | 報告內若有提到測試數，與實際一致 |
| R9 | 3.3 M3 結論 | 凌晨 3 點同步／備份 | 確認專案是否已實作排程（目前沒有） | 若實作，更新「尚未排程」的敘述（3.3、限制與未來工作） |

## 完成後

1. 在每列的「要核對的數字」旁記錄實際值與是否已更新 `main.tex`。
2. 重新編譯報告（`report/tools/build.sh`，或在 `report/report_LaTex` 執行兩次 `xelatex main.tex`），確認頁數與圖表沒有跑版。
3. 若分析或效能結果的**結論**改變（例如索引不再有效），先與組員討論再改報告的敘述。
