# WP1：改用資料管線的資料包（2026-12-05，commit 209e56f）

（補記；之後每個 WP 推上去時都會附一份這樣的紀錄。）

- 資料來源改為組員的 `pipeline/` 產出的資料包（`pipeline/data/clean/*.csv`，不進版控，解壓 `data.zip` 取得）。
- 刪除舊的 Royal Canin 抓取／解析／載入程式（`etl/rc_scrape.py`、`rc_parse.py`、`rc_load.py`、`seed_reference.py`）與舊的 `data/curated/*.json`、對應測試。
- `etl/common.py` 新增 `CLEAN_DIR`、`SEED_DIR`、`read_csv()`。
- README 改寫：安裝步驟（取得資料包 → `init_db` → `load_clean` → `seed_demo`）、資料來源表、Royal Canin 出處聲明、免責聲明；`docs/TEAM_GUIDE.md` 資料夾結構更新為 30 張表、16 個 trigger。
- `.gitignore` 排除資料包、備份檔與 `.env`。
