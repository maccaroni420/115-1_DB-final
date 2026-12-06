# WP6：併行控制展示（2026-12-06）

## 做了什麼

### 1. 重新驗證六個併行情境（SPEC §6.4）
v4 遷移後，既有的併行測試全部仍然通過（`test_api_workflow.py`、`test_gov_sync.py`、`test_api_admin.py`、`test_api_pets.py`）：

| 情境 | 併行控制方式 | 自動化測試 |
|---|---|---|
| 接受移轉 vs 取消 | `SELECT … FOR UPDATE` 鎖住移轉列再檢查 PENDING；上鎖順序 移轉 → 寵物 | `test_concurrent_accept_and_cancel_only_one_wins`（5 輪）、`test_double_click_accept_is_idempotent_in_effect` |
| 同一寵物兩筆 PENDING 移轉 | 部分唯一索引 `uq_transfer_one_pending` | `test_concurrent_transfer_creation_only_one_pending` |
| 兩位員工建檔同一隻政府動物 | `pet.source_animal_id` UNIQUE（不先查再插） | `test_concurrent_filing_of_same_animal_creates_one_pet` |
| 兩位管理者審核同一申請 | 鎖申請列＋PENDING 檢查；上鎖順序 申請 → 收容所 → 帳號 | `test_concurrent_reviews_only_one_wins` |
| 同時執行政府資料同步 | `pg_try_advisory_lock` | `test_concurrent_sync_is_rejected`、`test_second_sync_rejected_while_one_is_running` |
| 推薦表頭＋項目全有或全無 | 單一交易＋延遲檢查的 constraint trigger；計算用 `REPEATABLE READ`，LLM 在交易外 | `test_engine_db.py`、`test_accept_rolls_back_entirely_if_handover_fails`（交易回復） |
| 寫入時重新檢查寵物權限 | 寫入交易內重新讀取寵物歸屬 | `test_staff_loses_access_after_pet_moves_to_owner` |

### 2. `DEMO_TX_DELAY`（現場兩個分頁展示用）
- 新設定 `DEMO_TX_DELAY`（秒，預設 0）。大於 0 時，`db.demo_pause()` 會在**已取得鎖、尚未提交**的時間點暫停，並在後端終端機印出「DEMO_TX_DELAY：接受移轉 … 已取得鎖，暫停 N 秒後提交」。
- 會暫停的操作：發起／接受／拒絕／取消移轉、審核申請、建檔政府資料動物（員工建檔與飼主匯入）。
- 等鎖上限 `lock_timeout` 原本 3 秒，開了暫停時自動放寬為「3 秒＋暫停秒數」，讓後到的請求等到前一筆提交後才判斷，看到的是「此移轉已被處理」而不是等鎖逾時。
- 新測試 `test_demo_tx_delay_makes_loser_wait_then_conflict`：暫停 1 秒時，敗方確實等了約 1 秒、拿到 `TRANSFER_NOT_PENDING`。

### 3. `scripts/concurrency_demo.py`
對**執行中的後端**用 HTTP 同時送出 N 個請求（`threading.Barrier` 讓所有執行緒同一瞬間送出），檢查每個情境「恰好一個成功、其餘 409」，並印出每個請求的狀態、耗時與錯誤訊息，最後印 PASS／FAIL（有 FAIL 時結束碼 1）。

```powershell
.venv\Scripts\python -X utf8 scripts/concurrency_demo.py -n 8 --rounds 5
.venv\Scripts\python -X utf8 scripts/concurrency_demo.py --only accept_cancel --base-url http://localhost:8001
```

情境：同時發起移轉、接受 vs 取消（多輪，並檢查寵物最後屬於勝方）、連點接受、同時建檔同一隻政府動物、兩位管理者同時審核（核准與駁回交錯）。資料都自己建（名稱以「併行展示」開頭），結束時軟刪除；審核情境會註冊一個臨時員工加入已合作的收容所，不改變任何收容所的合作狀態。政府資料同步不放進腳本（會連到政府 API），由測試涵蓋。

### 4. 實際執行結果（後端連 `petfeed_stress`，`-n 6`）
- `DEMO_TX_DELAY=1`：5 個情境全部 PASS。接受 vs 取消 3 輪，寵物歸屬都與勝方一致。
- `DEMO_TX_DELAY=3`：連點接受、同時發起移轉，勝方與 5 個敗方都在約 3.0 秒時回應。敗方排隊等鎖，等勝方提交後才拿到 409：
  ```
  接受#6  HTTP 200 成功  3.02 秒
  接受#1  HTTP 409 失敗  3.02 秒  TRANSFER_NOT_PENDING：此移轉已被處理（已接受、拒絕或取消）
  員工甲#3 HTTP 201 成功  3.04 秒
  員工甲#1 HTTP 409 失敗  3.04 秒  CONFLICT：此寵物已有一筆待確認的移轉
  ```
- 第一次執行時，部分敗方多等了約 1 秒。推測是後端剛啟動、連線池按需建立連線，不影響結果；第二次執行沒有出現。
- **完整 `pytest backend/tests`：430 個全部通過。**

### 5. README
新增「併行控制展示」一節：兩個分頁的操作方式、`DEMO_TX_DELAY` 用法、腳本指令與情境對照表；資料夾表加上 `scripts/`。

## 現場展示建議
1. 用 `$env:DEMO_TX_DELAY = "5"` 啟動後端。
2. 同一瀏覽器開兩個分頁，分別登入 `user@petfeed.test` 與 `staff@petfeed.test`。
3. 分頁 A 按「接受」（轉圈 5 秒），5 秒內在分頁 B 按「取消」，B 會等 A 完成後收到「此移轉已被處理」。
4. 再跑一次 `scripts/concurrency_demo.py` 給評審看自動化結果。

## 下一步
WP7：分析 SQL（≥5 分析＋≥1 NoSQL）與管理者統計頁。
