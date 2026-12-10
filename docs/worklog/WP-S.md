# WP-S：前端頁面樹與可點擊地圖（2026-12-10）

規格：[../SITEMAP_SPEC.md](../SITEMAP_SPEC.md)。**第 1 部分（2026-12-10）與第 2 部分（2026-12-11，14 張截圖）都已完成**，第 2 部分的紀錄在檔案最後「第 2 部分：截圖（2026-12-11）」。

成品：`docs/site-map/index.html`（單一檔案、約 44 KB（無截圖時）、無網路請求；GitHub Pages 由 `/docs` 提供，網址 `https://maccaroni420.github.io/115-1_DB-final/site-map/`）。

## 做了什麼
- `report/tools/gen_sitemap.py`：一份資料表 `PAGES`（25 個節點：3 個角色節點＋22 個頁面）、`SHOTS`（14 張截圖）、`WORKFLOWS`（三個角色的主要流程）產生下列所有檔案。只用 Python 標準函式庫加 Graphviz `dot`；同樣的輸入產生位元組完全相同的輸出。
  - 版面用 `dot -Tplain` 算座標；節點大小固定（`fixedsize`），所以不受 CJK 字型量測影響。SVG 由程式自己畫，節點 `id` 就是 `PAGES` 的 id。
  - `docs/site-map/index.html`、`shots.json`（`[{id, file, route, account, state}]`）、`SHOTS.md`（手動拍攝檢查清單）、`docs/site-map/img/`（空的，只有 `.gitkeep`）。
  - `report/report_LaTex/figures/sitemap.pdf`：同一棵樹的小圖（Graphviz，四種角色顏色，▣ 表示有截圖）。**沒有放進 `main.tex`**（報告已 20 頁）。
- 前端放在 `report/tools/sitemap/`（`template.html`、`sitemap.css`、`sitemap.js`），純 JS、無函式庫；與 `report/tools/viewer/` 同一種做法。
  - 拖曳背景平移、滾輪以游標為中心縮放（0.1–8）、`+` `-` `0`、「符合畫面」；點節點更新右側面板（角色標籤、路由、說明、截圖）並寫入 `#page=…`，載入與 `hashchange` 時讀回。
  - 角色按鈕（全部／公開／飼主／員工／管理者）讓其他角色的節點變暗；流程按鈕（員工／飼主／管理者流程）標示路徑並加上步驟編號與虛線箭頭，面板出現「上一步／下一步」，方向鍵走同一條路徑，`Esc` 清除。角色按鈕與流程按鈕互斥。網址也記得流程：`#page=pet-recommend&flow=user`。
  - 沒有截圖檔時，面板顯示「截圖待補」與預期的檔名；截圖放進 `img/` 後**不必重新產生網頁**，點節點就會看到。
  - 頁尾的官方出處聲明由產生器**逐字**從 `docs/SPEC.md` §10.3 讀入（讀不到就中止），加上「畫面為展示用假資料」。淺色／深色（`prefers-color-scheme`）、390 px 寬時樹在上、面板在下。
- `report/tools/tests/test_gen_sitemap.py`：30 項。`python -m pytest report/tools/tests -q`（含 WP-V 的 20 項，共 50 項全部通過）。
  - 純 Python（15 項）：每個節點的路由都在 `App.tsx`、節點角色等於該路由的 `guard`；`App.tsx` 的每條路由都有節點或在明列的省略清單；選單文字與 `AppLayout.tsx` 一致，且選單的每個 `key` 都有節點（只有 `/admin/accounts` 是規格刻意省略的）；是一棵樹（一個根、無環、id 與截圖檔名不重複、每個角色頁面都在對應角色節點之下）；三個流程的節點與順序；`shots.json`／`SHOTS.md` 與 `SITEMAP_SPEC.md` §3 表格逐欄相同；兩次產生位元組相同（含 PDF）；已提交的 `docs/site-map/` 檔案與現在產生的相同（改了 `PAGES`、模板或路由後忘了重新產生會失敗）；版面無重疊、方向正確、節點大小固定；HTML 自足且 ≤ 300 KB；頁尾出處聲明逐字相同。
  - 瀏覽器（15 項，Playwright；沒有 Playwright／Chromium 會自動略過）：無 console 錯誤、無網路請求；沒有截圖時 25 個節點都能點、面板與占位框正確；深連結與錯誤的 hash；角色按鈕變暗的節點集合；三個流程的標示與順序、上一步／下一步／方向鍵／`Esc`；縮放（游標為中心、上下限）、平移、鍵盤與按鈕、拖曳不會選到節點；每個節點的文字都放得進方框；頁尾；有截圖時 `naturalWidth > 0` 且占位框消失；深色主題；窄螢幕。
  - 我另外把資料故意弄錯（路由、角色、選單文字、父節點、截圖表、流程順序）確認測試會失敗。
  - 給人工看的截圖在 `report/tools/out/`（git 忽略，跑測試會重新產生）：`sitemap_tree.png`、`sitemap_panel_placeholder.png`、`sitemap_workflow_staff.png`、`sitemap_mobile.png`。
- `report/tools/build.sh` 加一行 `python3 gen_sitemap.py`。

## 與規格不同或需要知道的地方
1. **樹改成由左到右（LR），規格寫由上到下。** 由上到下時 12 個節點擠在同一層，寬約 1,700 單位，「符合畫面」後字只剩約 8 px；由左到右接近正方形，1:1 就能讀（報告用的小圖也一樣）。`gen_sitemap.py` 的 `RANKDIR = "TB"` 可以改回去（邊會跟著換方向）。已同步改 `SITEMAP_SPEC.md` §4。**請人工確認可接受。**
2. 寵物詳情實際只有 **5 個分頁**（體重與觀察、健康狀況與過敏、飲食歷程、飼料推薦、使用回饋），規格 §2 寫 6 個；已改規格與節點說明。
3. 飼主流程的第三步用「分頁：飼料推薦」這個節點（規格寫「寵物詳情（飼料推薦）」，那一步要看的就是這個分頁）；員工流程的「寵物詳情」是 `/staff/pets/:id` 那個節點，沒有截圖。
4. 規格 §3 寫 README 的「展示帳號」，實際標題是「示範帳號」；已改規格。
5. `img/` 空的時候，點到有截圖的節點，瀏覽器的 console 會出現一則「Failed to load resource」（頁面試著載入圖、找不到檔案、改顯示占位框）。我選擇「一律先試著載入」，這樣放進圖就會自動出現；測試只允許這一種錯誤。
6. `sitemap.pdf` 的中文字用 **Noto Sans CJK TC**（`gen_sitemap.py` 的 `PDF_FONT`）；沒有這個字型的電腦重新產生時 Graphviz 可能改用別的字型或顯示方框。網頁版不受影響（字型由瀏覽器決定、版面與字型無關）。目前的 PDF 是在有該字型的環境產生的。
7. 新增的測試檔把 `browser` fixture 設成 `module` 範圍：`test_gen_viewer.py` 的 `browser` 是 `session` 範圍，兩個檔案同時跑時，兩個 Playwright 同步 API 不能同時存在。`test_gen_viewer.py` 沒有修改。
8. `main.tex`、前端程式、後端、資料庫都沒有動；`pytest backend/tests` 沒有執行（沒有改動）。

## 人工確認（規格 §4 末）
- 樹好不好讀？省略的頁面（`/register`、`/account`、404、`/admin/accounts`）可以接受嗎？
- 25 個節點的一行說明是我依程式與報告 2.5 節寫的，請快速看過，特別是產品、統計、同步三頁。
- 是否接受 LR（上面第 1 點）。

## 交給第 2 部分（拍截圖）
- 清單與檔名在 `docs/site-map/shots.json`（`account` 是 `user`／`staff`／`admin`／`null`，對應 README「示範帳號」的 `user@`／`staff@`／`admin@petfeed.test`；`route` 的 `:id` 要換成實際 id）；手動拍攝照 `docs/site-map/SHOTS.md`。
- 圖放進 `docs/site-map/img/`；之後重新執行 `python report/tools/gen_sitemap.py` 不是必要的，但無害。完成後在這份檔案補上第 2 部分的紀錄（做了哪些 pass、與規格不同之處），並依規格 §7 第 3 點更新 README、`TEAM_GUIDE.md`、`報告要求與格式.md`。
- 驗收第 4 點（圖已放入後 `naturalWidth > 0`）已有測試 `test_images_load_when_present`（用假圖片）；放入真圖後可再跑 `python -m pytest report/tools/tests/test_gen_sitemap.py -q`。

## 發佈
repo 公開後以 GitHub Pages 發佈 `/docs`（步驟在 README 開頭）；網址 `https://maccaroni420.github.io/115-1_DB-final/site-map/`。

## 第 2 部分：截圖（2026-12-11）
**手動拍攝**（規格 §5 所說的人工路線，沒有寫 `scripts/take_screenshots.mjs`），14 張放在 `docs/site-map/img/`；`index.html`、`shots.json` 的內容沒有變（只重跑了產生器確認一致），`SHOTS.md` 的勾選欄改為 ☑、拍攝說明改為 DPR 1。

- **檢查過每一張**：頁面與帳號正確（飼料目錄 狗＋消化道呵護 4 項；產品詳情含成分、營養、餵食表、官方搭配；飼主 Momo 的體重折線與飼料推薦含份量、提示與免責聲明；家戶總結 4 隻寵物；領養移轉一筆待確認一筆已取消；員工合作狀態、本所動物含「建立檔案」、送養移轉兩種狀態；管理者申請審核有 `staff-pending`、資料同步有 3 個批次）；沒有看到金鑰、token 或檔案路徑；登入的帳號都是示範帳號。
- **解析度：與規格不同。** 原始檔是 DPR 2（2880 px 寬，共 14 MB，其中 `04-animals.png` 5.6 MB）。規格要求 ≤ 8 MB，改 1.5×（2160 px）仍有 9.5 MB，所以**一律縮成 1440 px 寬（DPR 1）**，共 5.1 MB（最大的 `04-animals.png` 1.3 MB，其餘 74–520 KB）。高度依頁面長度為 900–2,047 px。需要較清楚的圖時可用 DPR 2 重拍並只換單張。
- **第 13 張（統計）** 用壓力測試資料庫（`petfeed_stress`）拍，頁面上方的黃色提示「此資料庫含合成資料」是真的畫面，符合規格 pass B；**第 14 張**的同步紀錄包含一次「失敗」批次（批次 2），是拍攝過程留下的，也可以接受。
- **第 5 張**的體重折線只有 3 個點（規格要求「足夠畫折線」，勉強可看）；有空可多補幾筆體重再重拍。
- **第 4 張**（待領養動物）是政府公開資料的真實動物照片，其中有兩張照片裡有人的身體（沒有清楚的臉）；若在意可重拍時換一頁，或略過。
- 驗證：`python -m pytest report/tools/tests/test_gen_sitemap.py -q`，30 項全過（含瀏覽器測試）。放入真圖後的 `naturalWidth > 0` 是用測試的假圖驗證，沒有逐張點過真圖。
- 其他文件：README、`TEAM_GUIDE.md`、`報告要求與格式.md`、`SPEC.md`、`AGENTS.md`、`SITEMAP_SPEC.md` 已改成「已完成」。**未做**：報告 2.5 節印出網址、把 `sitemap.pdf` 放進 `main.tex`（頁數已滿）、問助教報告能否精簡（見規格 §7 第 3 點）。
