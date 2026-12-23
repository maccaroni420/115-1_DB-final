# WP-CHECK：競賽規定檢核

分支：`dev-docs`。`main` 未變動。規格見 [SPEC_CHECK.md](../SPEC_CHECK.md)。

## 第 1 階段（2026-12-23）

### 產出
- [docs/compliance/CHECKLIST.md](../compliance/CHECKLIST.md)：C01–C21 都有狀態與證據。OPEN 項目集中列在最前面。
- [docs/DISCLOSURE.md](../DISCLOSURE.md)：AI 使用範圍、資料來源與授權、第三方資源、開發背景、其他聲明。
- 新增 `backend/tests/test_compliance.py`，共 9 個測試；擴充 `test_api_stats.py`，改成檢查全部公開的 SQL 分析。

### 修正（`fix:` commit）
- **飼料總結頁：**
  - 免責聲明原本只在頁面最底部的小字顯示，改成頂端的 Alert。
  - 新增 Royal Canin 出處聲明。
  - 總結 API 新增 `attribution` 欄位。
- **寵物的「飲食歷程」與「回饋」分頁：**會顯示產品名稱，補上出處聲明。
- **瀏覽器實測：**用 `user@petfeed.test` 產生家戶總結，頂端有免責聲明，底部有出處聲明。這次實測在本機示範資料庫 `petfeed` 留下一筆總結（summary_id 1）。

### 驗證
- `python -m pytest backend/tests -q`：548 項，547 通過。唯一的失敗與舊資料包有關，見 WP-SYNC。
- `test_compliance.py` 做過變異測試：拿掉總結 API 的 `attribution` 後，測試會失敗。
- `npm run build` 通過。

### 驗證後的修正
無背景驗證者回報 5 項，已全部修正：
1. 推薦比較視窗沒有免責與出處聲明：已補上。
2. DISCLOSURE 的 commit 數寫錯（43）：改成引用 facts.md（40 個，附重現指令）。
3. README 沒有標註 JWT 預設密鑰只供開發：已補上。
4. DISCLOSURE 的資料來源表少了種子資料：已補上，README 也連到 DISCLOSURE。
5. 推薦與總結的 payload 測試沒有檢查 `pet_id`：身分欄位清單加入 `pet_id`、`shelter_id`、`rec_id`、`summary_id`。

### 與規格不同之處
- §4.1 的模型欄，規格寫 Anthropic `claude-haiku-5-5`。WP-AI 已改成預設 OpenAI `gpt-5-mini`、可切換成 Anthropic，`DISCLOSURE.md` 依實作撰寫。
- C11：管理者的產品管理頁沒有加出處聲明，因為那是內部維護畫面。若簡報或影片會拍到這個畫面，要補上。

### 環境備註（給使用者）
- 本機 venv 沒有安裝 `openai` 套件，而 LLM 的預設供應商就是 OpenAI。
- 填好金鑰之前，要先執行 `pip install -r backend/requirements.txt`，否則 AI 功能會一直退回模板，評測也跑不起來。
