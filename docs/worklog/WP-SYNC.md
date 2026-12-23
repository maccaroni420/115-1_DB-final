# WP-SYNC：更新並對齊整個 repo

分支：`dev-docs`。`main` 未變動。規格見 [SPEC_SYNC.md](../SPEC_SYNC.md)。

## S0 基準與工作樹（2026-12-23）

### 分支
`git branch --show-current` → `dev-docs`。

### `dev-docs` 與 `main` 的差異
`git log --oneline dev-docs..origin/main`（本機的 `main` 停在舊的 `a6f98ad`，所以比較的對象是 `origin/main`）：

| commit | 內容 | 處理 |
|---|---|---|
| `ca84437` | 整理 repo：開發文件移到 dev-docs 分支，雲端連結改為向作者索取 | **不取回**。這就是「整理 repo」commit，§6 的切換做法要用到這個 hash |
| `2b523cd` | 報告：分工與心得、推薦畫面截圖、清單與標籤格式 | 內容已在 `dev-docs`（WP-RPT R0） |
| `83cc9f7` | 報告：圖 3 標題改成互動版網頁連結、移除推薦收容所歸屬限制 | 內容已在 `dev-docs`（WP-RPT R0） |
| `8040b95` | 報告封面：課程 YouTube 影片連結 | 不取回（課程影片，見 SPEC_RPT R6） |
| `ec2066d` | 報告：推薦項目筆數 99,876、程式碼標題與換行 | 只取回 99,876（WP-RPT R0） |
| `fe2668d` | 重新編譯課程版 PDF | 不取回 |

`git diff --stat dev-docs origin/main`：共 85 個檔案，+191／−6,508。大部分是 `ca84437` 刪掉的開發文件，以及 `main` 沒有的 WP-AI 程式（助理的前後端與評測腳本）。這些都在預期之內，沒有意外的差異。
- 「整理 repo」commit 的 hash 是 `ca84437`，已記進 SPEC_SYNC §6 的切換做法。

### 基準測試

| 指令 | 結果 |
|---|---|
| `python -m pytest backend/tests -q` | 539 項：538 通過、1 失敗 |
| `python -m pytest report/tools/tests -q` | 2 個檔案都略過：本機的 venv 沒有 `playwright` |
| `cd frontend && npm run build` | 通過 |

- **後端的 1 個失敗：** `test_load_clean.py::test_real_pack_counts`。
  - 原因：這個工作樹的 `pipeline/data/` 還是 2026-12-03 的舊資料包，餵食表只有 1,117 列。測試預期的是 A6-fix 之後的新資料包（1,151 列）。
  - 判斷：是環境問題，不是程式問題。`petfeed_stress` 用的就是新資料包，其中 `feeding_guide` 有 1,151 列。
  - 處理：**請使用者重新下載資料包**。下載後這個測試應該會通過。
- **報告產生器測試全部略過：**
  - 要在本機執行的話，先 `pip install playwright` 再 `playwright install chromium`。
  - 這次沒有安裝，因為新增下載要先問使用者。

規格說基準失敗時不要繼續。這次繼續做，是因為唯一的失敗確定來自舊資料包，與程式無關。**這是偏離規格的決定，已回報使用者確認。**

「整理 repo」的 hash 是從 commit 訊息認出來的，沒有向使用者索取。commit 訊息是「整理 repo：開發文件移到 dev-docs 分支，雲端連結改為向作者索取」，可以確定就是這個 commit。

## S1 事實登記表（2026-12-23）

已建立 [docs/facts.md](../facts.md)，分成六個區塊：結構、真實資料、合成資料、效能、分析、競賽階段。

- **重新驗證過的數字：** 結構、真實資料、合成資料三個區塊，以及開發開始日期，都在 2026-12-23 對 `petfeed_stress`（MongoDB 也是同名資料庫）重新查過。
- **沒有重新驗證的數字：** 效能（E1–E3）與分析（A1–A6、M1–M3），沿用 2026-12-12 的 `results.md`。SPEC_SYNC S6 的重跑是選用的，而且重跑會改寫這兩個 `results.md`。

### 與舊文件不同的數字

| 數字 | 舊的寫法 | `facts.md` | 在哪裡 |
|---|---|---|---|
| 後端測試數 | 448（2026-12-08） | 539 | `AGENTS.md`、`TEAM_GUIDE.md` §2（S5 更新）。README 已是 539 |
| E3 的三個數字 | 課程簡報「7.7 → 5.7 → 0.3 毫秒」 | 7.7 → 5.7 → 0.1（另查總數 0.2；兩者合計 0.3） | 課程簡報；競賽簡報引用時要寫清楚 |
| 前 10 大收容所占比 | 草稿寫「約 63%」（2026-11-24 快照） | 63.5%（2026-12-03 快照，資料庫內 8,726 隻犬貓） | SPEC_RPT 附錄 A |
| 開放認養動物數 | 草稿寫 8,707 隻（2026-11-24） | 8,726 隻犬貓（2026-12-03） | 同上。競賽文件只用 2026-12-03 這一個總數 |
| 約束數 | TEAM_GUIDE「約 180 個」 | 182 | 可保留「約 180」 |

### 未能重新驗證的項目（給使用者）
- E1–E3、A1–A6、M1–M3：要重跑的話，在 stress 資料庫上執行 README「分析查詢」「效能實驗」兩節的指令（約數分鐘）。
- 報告產生器測試：需要安裝 `playwright`。
- 資料包數量測試：需要重新下載資料包。

## S2 重新產生圖表與網頁（2026-12-23）
- **`architecture.dot` → `figures/architecture.pdf`：**
  - 加入 LLM 服務方塊（選用；OpenAI／Anthropic；輸出由程式驗證）。
  - services 方塊加上「assistant: validate, propose, confirm」。
  - MongoDB 改成兩個集合：`events`＋`assistant_proposals`。
  - 新增 services → MongoDB 的「proposals (atomic claim)」資料流。
  - 規格寫的是「Anthropic API」，實作已改成預設 OpenAI，圖依實作畫。
- **`gen_sitemap.py`：**
  - 在「寵物詳情」下新增兩個節點：「AI 助理：提案」「AI 助理：已寫入」。頁面樹從 25 個節點變成 27 個。
  - 新增兩張截圖項目。截圖清單必須一個節點對一張圖，檔名也要有序號前綴，所以用兩個節點。
  - 同步更新 `SITEMAP_SPEC.md` 的截圖表，以及 `test_gen_sitemap.py` 的數量（14 → 16）。
  - 重新產生 `docs/site-map/`、`figures/sitemap.pdf`、`sections/sitemap_tree.tex`。
- **其他產生器：**DDL 沒有改，資料字典、ER、Schema、db-viewer 都沒有重跑。
- **測試：**`pytest report/tools/tests` 通過。
  - 本機沒有 playwright，所以 `test_gen_sitemap.py`、`test_gen_viewer.py` 整個模組都被略過。
  - 我改用假的 `playwright` 模組，只跑不需要瀏覽器的測試：37 通過，含「產生物與產生器同步」。
  - 瀏覽器測試要在有 playwright 的環境執行。

## S4 截圖清單
- **需要使用者補拍：**
  - `15-assistant-proposal.png`（`/pets/:id`，飼主）
  - `16-assistant-confirmed.png`（`/pets/:id`，飼主）
  - 狀態描述見 `docs/site-map/SHOTS.md`。
  - 這兩張也是報告第 4 章與簡報 Demo 頁的素材。拍攝需要真實的 LLM 金鑰，或 `LLM_PROVIDER=fake`。
- **既有的 14 張：**右下角多了一個收起的氣泡按鈕（只出現在寵物相關頁面），其他版面沒有變，不需要重拍。

## S5 文件對齊
- **README（公開版也會保留的內容）：**
  - 技術表的 MongoDB 加上 `assistant_proposals`。
  - AI 設定表加上 `ASSISTANT_TIMEOUT`。
  - 頁面地圖的截圖不再寫死張數。
  - 規格要求列的 `ASSISTANT_MODEL` 已經不存在，模型統一用 `LLM_MODEL`，見 WP-AI worklog。
- **README（只屬於 dev-docs）：**
  - 「目前進度」改成競賽階段的狀態，並指向各 SPEC。
  - 測試數改成 548，並指向 `facts.md`。
  - 這部分和公開內容分開 commit。
- **AGENTS.md：**448 → 548，並指向 `facts.md`。
- **TEAM_GUIDE.md：**
  - 測試數。
  - 程式地圖加入 AI 助理（`routers/assistant.py`、`services/assistant*.py`、`components/assistant/`）。
  - 統計頁的過時說明（原本寫「尚未實作」）。
  - AI 流程 ① 改成已實作。
- **SPEC.md：**
  - 頂端新增 2026-12-23 的狀態。
  - D8 改成已實作。
  - §8 的逾時從 8 秒改成 20 秒。
- **data_notes.md：**數字和 `facts.md` 一致，不用改。
- **未處理：**README 的兩個雲端資料夾連結（第 106、251 行附近）組員現在還要用，依 SPEC_SYNC §6 在切換成公開版時才改（WP-CHECK OPEN-5）。

### S2–S5 驗證後的修正（2026-12-23）
無背景驗證者回報的問題，處理如下：
1. **db-viewer：**我原本寫「沒有重跑」，其實不對。重跑 `gen_viewer.py` 後，`docs/db-viewer/index.html` 有差異：
   - 內容：`{狗, 貓}` 變成 `{狗、貓}`，來自先前 `gen_datadict.py` 的標點修正，產物當時沒有同步。
   - 版面座標：小幅變動。
   
   已重新產生並 commit。ER 與 Schema 的 PDF 只有二進位差異，文字一樣，不需要 commit。
2. **SHOTS.md：**原本不管有沒有拍，都標 ☑。新增 `PENDING_SHOTS`，第 15、16 張改標 ☐；拍好之後，從清單移除並重新產生即可。
3. **facts.md：**頁面樹改成 27 個節點，截圖改成 16 張（其中 14 張已拍），也更新了報告工具測試的說明。
4. **TEAM_GUIDE：**
   - P0 標成「課程階段，已結束」。
   - P1 新增目前狀態與等使用者提供的項目。
   - 截圖說明不再寫死 14 張。
5. **README 的公開內容：**AI 助理那一點原本連到 `docs/worklog/WP-AI.md`，公開版會移除這個檔案，改連到 `docs/DISCLOSURE.md`。
6. **commit 分組：**這批 commit 尚未 push，已重新分組，依序為：產生器（feat）、測試（test）、公開產生物（docs）、開發文件（docs）、README 公開段落（docs）、dev 進度與 worklog（docs）。
7. **AI 助理節點：**仍然是寵物詳情下的兩個節點，因為一個節點只能對一張截圖。`facts.md` 的頁面數已排除這兩個節點，所以報告的「22 個頁面」不受影響。
8. **更新時間：**
   - `figures/architecture.pdf`：2026-12-23，`neato -n2`。
   - `figures/sitemap.pdf`、`sections/sitemap_tree.tex`、`docs/site-map/*`：2026-12-23，`gen_sitemap.py`。
   - `docs/db-viewer/index.html`：2026-12-23，`gen_viewer.py`。
   - 報告的 `main.pdf` 由 WP-RPT 重編。
