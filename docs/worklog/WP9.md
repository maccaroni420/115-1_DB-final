# WP9：備份、還原與交付（2026-12-06）

## 做了什麼

### 1. `etl/backup.py`：備份與還原
- 透過 `docker exec` 使用容器內的 `pg_dump`／`pg_restore`／`mongodump`／`mongorestore`，**本機不需要安裝這些工具**（Windows 上的助教不必另外裝 PostgreSQL client）。
- `dump --db petfeed_stress` 產生：
  - `db/backup/petfeed_stress.dump`（`pg_dump -Fc`，28 MB）
  - `db/backup/petfeed_stress_events.archive.gz`（`mongodump --archive --gzip`，14 MB）
  - `db/backup/petfeed_stress_manifest.json`（30 張表的筆數、MongoDB 事件數、兩個檔案的 SHA-256）。備份約 16 秒。
- `restore --db petfeed_stress [--target 名稱]`：
  - 先檢查雜湊，目標資料庫不存在就建立，再還原 PostgreSQL（`--clean --if-exists --exit-on-error`）與 MongoDB（`--nsFrom/--nsTo` 可改名、`--drop`）。
  - 最後**逐表比對筆數**，有任何不同就以錯誤結束。
- 備份檔已被 `.gitignore` 排除（含 Royal Canin 衍生資料），只有 manifest 進 git。

### 2. 還原驗證
- 還原到全新的 `petfeed_restore_check`（約 22 秒）：30 張表筆數全部相同（`pet_record` 1,635,174），MongoDB 事件 320,000。
- 索引 78、trigger 16、約束 182，與原資料庫完全相同。
- 9 個分析查詢在還原後的資料庫上都正常執行。驗證完已刪除這個資料庫。
- 備份內容是 WP5 的 stress 資料，另外還有 WP6 併行展示腳本留下、已軟刪除的「併行展示」寵物與一個臨時員工帳號（都有標示）。

### 3. 從乾淨的 clone 照 README 走一次
用 PowerShell 照 README 的指令（不加 `-X utf8`），在獨立的 `petfeed_cleanclone` 資料庫上執行：git clone → 建 venv → `pip install -r backend/requirements.txt` → 放入資料包 → `init_db --reset` → `load_clean` → `seed_demo` → `pytest`。
- **發現並修正一個會讓助教卡住的問題**：`backend/requirements.txt` 有中文註解，在繁體中文 Windows（系統編碼 cp950）上，舊版 pip（22.3）讀檔時會出現 `UnicodeDecodeError`，第 2 步就失敗。修法是在檔案開頭加上 UTF-8 BOM：pip 會先依 BOM 判斷編碼，新舊版本都適用，中文註解也保留。
- 修正後全部步驟成功：產品 106、待領養動物 8,726、示範帳號 7。測試 442 通過、1 個略過：`test_gov_sync` 的對照測試需要 `pipeline/data/raw` 的原始政府快照，資料包只有 `clean/`，這是預期中的略過。
- 驗證完已刪除 clone 與它的資料庫。

### 4. README
- 開頭橫幅改為「WP1–WP9 已完成」，並附課程要求的對照連結。
- 新增「備份與還原」：檔案說明、取得方式、還原指令、讓網站使用還原資料的環境變數、重新備份的指令。
- 資料夾表加上 `db/backup/`。

## 決定（SPEC §12 O1，2026-12-06）
備份檔交給助教的方式：**雲端連結**（與資料包放在同一個雲端資料夾，README 寫「向組員索取」）。repo 維持現狀，備份檔不進 git，只有 `db/backup/petfeed_stress_manifest.json`（筆數與雜湊，不含產品資料）進 git。
交付前要做的事：把 `db/backup/` 的兩個備份檔上傳到資料包所在的雲端資料夾，並確認助教有存取權限。

## 下一步
- ~~待查：A6 幼犬產品 100% 用公式估算~~ → 已查明並修正，見 [A6-fix.md](A6-fix.md)。備份檔因此重新產生（manifest 的 `feeding_guide` 1151 → 1117）。
