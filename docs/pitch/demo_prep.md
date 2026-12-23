# 競賽 Demo 影片的拍攝準備

依照 [demo_script.md](demo_script.md) 的分鏡。帳號與密碼見 README「示範帳號」。

## 1. 把資料庫還原成可重複拍攝的狀態
每次重拍前執行。這會清空本機的 `petfeed` 資料庫，**不要對 `petfeed_stress` 執行**：

```powershell
.venv\Scripts\python etl/init_db.py --reset
.venv\Scripts\python etl/load_clean.py
.venv\Scripts\python etl/seed_demo.py
```

還原後的狀態：
- 「臺北市動物之家」是合作收容所。
- 小黑（成犬，三筆體重，最新 15.4 公斤）已由員工建檔，還沒有移轉。
- `user@petfeed.test` 名下有 Lucky、奶茶、布丁、Momo 四隻寵物。

**不需要新增重置腳本**：上面三行就能回到相同的狀態。MongoDB 的提案會在 15 分鐘後過期、7 天後自動刪除，不影響重拍。如果想清空提案，刪掉 `petfeed` 資料庫的 `assistant_proposals` 集合即可。

## 2. 設定
- `.env` 要設定 `LLM_API_KEY`（不設的話，AI 助理不會出現）；`LLM_PROVIDER` 用預設的 `openai`。
- 先執行 `pip install -r backend/requirements.txt`：這次的工作樹沒有安裝 `openai` 套件。
- 拍併行那一段時，啟動後端前設定 `DEMO_TX_DELAY=5`（README「併行控制展示」）。其他段落**保持 0**。
- 瀏覽器視窗 1920 × 1080、淺色主題、語言 `zh-TW`。帳號用兩個分頁分開登入（JWT 存在各自分頁的 `sessionStorage`）。

## 3. 拍攝順序與可重拍點
1. **員工段（15–40 秒）：**取得推薦會留下紀錄，可以重拍；重拍時畫面會多一筆歷史推薦。
2. **移轉段（40–55 秒）：**移轉接受後就無法回到收容所。要重拍，必須先做第 1 節的還原。
3. **助理段（55–125 秒）：**每按一次確認就會多一筆紀錄。要重拍，先還原，再做一次移轉；也可以先在小黑移轉後備份資料庫，重拍時直接還原備份。
4. **推薦比較、總結、統計、併行（125–162 秒）：**可以重拍。

## 4. 拍攝前先驗證三句話
- 每句至少送 3 次，記下提案卡的內容，填進 `demo_script.md` 的「驗證」欄。
- 結果和預期不同時，改用評測集（`scripts/assistant_eval/cases.jsonl`）中通過的說法，例如 R1「布丁今天 5.2 公斤，食慾有點差」，並把寵物名稱換成小黑。
