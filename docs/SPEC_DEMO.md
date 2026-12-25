# WP-DEMO：靜態示範版（給評審上手操作）

> **狀態：** 2026-12-25 規格，尚未實作。**分支：** 只在 `dev-docs`（或從它開的短期分支）。**不可對 `main` 做任何 commit、merge、cherry-pick 或 push。**
> **先讀：** [AGENTS.md](../AGENTS.md)（全部規則沿用）、[SPEC_AI.md](SPEC_AI.md) §5（助理行為）、[context/royal_canin_reply.md](context/royal_canin_reply.md)。這份文件只講「多出來的部分」。
> **為什麼做：** 評審沒辦法在本機架 PostgreSQL、MongoDB 與 LLM 金鑰。做一個放在 GitHub Pages 的純靜態版本，讓評審用瀏覽器就能走過三種角色的主要流程。
> **時程：** 2027-01-06 17:00 初賽截止，連結要放進簡報。建議 12/30 前完成實作與自測。
> **執行方式：** 本文件已定案，請一次做到 §10 驗收完成，不必中途詢問。沒寫到的細節照「與正式版行為一致 → 改動最少 → 寫進 worklog」的順序自己決定。只有一件事要停下來回報：某個需求非改後端、資料庫或 `main` 不可。

---

## 0. 已定案的決策（來自討論，不要重開）

| # | 決策 |
|---|---|
| D1 | **沿用現有前端**，用建置旗標切成示範模式。不複製一份前端、不另寫頁面框架。正式版的行為與建置結果不得改變。 |
| D2 | 沒有後端：所有 API 由瀏覽器內的假資料回應，**不發出任何網路 API 請求**（含 LLM）。 |
| D3 | 部署在頁面地圖的同一個 GitHub Pages 站：建置結果放 `docs/demo/`，網址 `https://maccaroni420.github.io/115-1_DB-final/demo/`。 |
| D4 | **全部是虛構資料**：產品（「示範飼料 A」等）、價格、份量、收容所、動物、人名、信箱。不放 Royal Canin 的任何產品名稱、圖片、文字、連結或出處聲明，不放政府開放資料的照片與聯絡資訊，不放 PChome 價格。（官方回覆只同意簡報與影片展示，公開網站不在範圍內。） |
| D5 | 一開始是**未登入的訪客**，和正式版一樣。首頁中間提示「右上角切換身分」。 |
| D6 | 右上角的「登入／註冊」換成**身分選單**：訪客／飼主／收容所員工／管理者。切換不需帳密，資料保留。 |
| D7 | 身分選單旁有「**重置示範資料**」按鈕。重新整理頁面也會回到初始狀態（訪客、初始資料）。 |
| D8 | 有**引導**：員工建檔 → 移轉 → 飼主用 AI 補登（§6）。 |
| D9 | 頂端固定橫幅：「**靜態示範版．虛構產品與預錄 AI 回覆**」。免責聲明照正式版保留。 |
| D10 | 看不到意義的功能**直接隱藏**：註冊、登入頁、帳號設定（含改密碼、刪除帳號）。 |
| D11 | 「手動同步」政府資料：按鈕保留，按下顯示「靜態示範版不提供政府資料同步」。 |
| D12 | 產品管理頁：**整頁所有修改按鈕都停用**（新增、編輯、下架／重新上架），停用原因寫在頁面上方。健康狀況的新增與標記改善**照常可用**。 |
| D13 | 推薦是**固定回覆**，畫面標明「示範版為固定推薦，不隨健康狀態調整」。唯一例外是安全規則：有需獸醫處理的狀況時顯示轉介獸醫、不列產品（§5.2）。 |
| D14 | AI 助理只能選**三句固定輸入**，回覆預錄並標「預錄示範」，保留「提案 → 確認 → 寫入」。 |
| D15 | 併行控制（兩人同時操作）不在示範版處理，也不要做假的。 |
| D16 | 手機只要求不嚴重跑版。 |

---

## 1. 做法

### 1.1 建置模式

- `frontend/.env.demo`：`VITE_DEMO=1`（這個檔沒有密鑰，要進 git）。
- `frontend/vite.config.ts` 改用 `defineConfig(({ mode }) => …)`：`mode === "demo"` 時 `base: "./"`、`build.outDir: "../docs/demo"`、`build.emptyOutDir: true`。其他模式維持原設定。
- `frontend/package.json` 加 `"build:demo": "tsc --noEmit && vite build --mode demo"`。`dev`、`build`、`preview` 不動。
- `frontend/src/lib/demo.ts`：`export const DEMO = import.meta.env.VITE_DEMO === "1"`（需要時補 `vite-env.d.ts` 的型別）。
- 示範專用程式全部放 `frontend/src/demo/`。正式建置的產物不可包含假資料（用 `DEMO` 常數讓 Rollup 去掉死碼，或動態 import）。

### 1.2 唯一的資料接縫

所有請求都走 `src/api/client.ts` 的 `api`（axios 實例），因此示範模式只要換掉它的 adapter：`api.defaults.adapter = demoAdapter`。頁面元件與 `api/*.ts` 不必知道自己在示範版。

adapter 要注意：

- 此時 `config.url` 不含 `/api` 前綴；`config.data` 是 JSON 字串；`config.params` 是物件（陣列參數是陣列）。
- 失敗時丟 `AxiosError`，並附 `response = { status, data: { error: { code, message } } }`，讓既有攔截器轉成 `ApiError`。
- 找不到對應路由時回 501「靜態示範版不支援此功能」，並 `console.warn` 方法與路徑（驗收時整個走查不可出現任何一次）。
- 加 150–400 ms 延遲讓載入狀態正常（AI 助理 600–900 ms）。
- 回應的欄位形狀以 `src/api/types.ts`、`workflow.ts`、`assistant.ts` 的型別為準；分頁回 `{ items, total, page, page_size }`。

狀態是模組層級的記憶體物件（`src/demo/store.ts`），不寫 localStorage。日期一律相對「現在」產生。「重置」＝重建初始狀態、登出、`queryClient.clear()`、回首頁；不需要整頁重新整理。

### 1.3 路由與登入

- 示範模式用 `HashRouter`（GitHub Pages 沒有伺服器端路由），正式版維持 `BrowserRouter`。
- 啟動時清掉 `tokenStore`，確保重新整理後是訪客。
- 身分選單：呼叫 `signIn({ token: "demo-<role>", account })`；選訪客呼叫 `signOut()`。切換後導到該角色的首要頁面（飼主 `/pets`、員工 `/staff/animals`、管理者 `/admin/applications`、訪客 `/`）。`signOut` 會清 query cache，示範 store 不可因此被清掉。
- 示範模式下 `/login`、`/register`、`/account` 導回 `/`。`RequireRole` 導向登入頁時因此會回到首頁。

---

## 2. 介面調整（只在示範模式）

| 位置 | 調整 |
|---|---|
| `AppLayout` | 頂端固定橫幅（D9）；右上角身分選單＋重置按鈕（取代登入、註冊、帳號下拉） |
| `HomePage` | 移除「免費註冊」與卡片上的「登入」連結；改放明顯提示「右上角切換身分」與引導卡（§6） |
| 產品列表、產品詳情 | 假產品 `image_url`、`source_url` 為 `null`（用既有的無圖樣式）；`attribution` 為空字串且不顯示 |
| Royal Canin 出處聲明 | 所有顯示 `ATTRIBUTION` 的地方在示範模式不顯示：`ProposalCard`、`SummaryPages`、`ProductListPage`、`HealthTabs`（兩處）、`RecommendTab`（兩處，注意 `rec.attribution \|\| ATTRIBUTION` 的後備值）。**不要改 `lib/labels.ts` 的常數內容**（`backend/tests/test_compliance.py` 會比對）。 |
| `RecommendTab` | 加說明「示範版為固定推薦，不隨健康狀態調整」 |
| 資料同步頁 | D11 |
| 產品管理頁 | D12 |
| 帳號管理、收容所合作 | 可操作，但停權三個示範身分本人、或停用示範收容所 A 時，提示「示範版不能停用示範身分」 |
| 送養移轉對話框 | 領養人信箱預先填好示範飼主的信箱 |
| AI 助理面板 | §4 |

被停用的按鈕要看得出原因（Tooltip 或頁面上方一行說明），不要只是按了沒反應。

---

## 3. 假資料（`src/demo/data.ts`）

只能手寫虛構內容。**不可以**讀取或複製 `pipeline/data/`、本機資料庫、`data/raw/` 的任何內容。文字中不可出現「診斷、治療、治癒、預防、療效、保證、取代獸醫」（免責聲明本身除外）。

| 類別 | 內容 |
|---|---|
| 身分 | 示範飼主 `owner@demo.example`、示範員工 `staff@demo.example`（示範收容所 A，合作中）、示範管理者 `admin@demo.example` |
| 收容所 | 示範收容所 A（`APPROVED`）、示範收容所 B（有一筆待審核申請）；縣市叫「示範市」；地址、電話留 `null` |
| 產品 | 8 項「示範飼料 A」–「示範飼料 H」：成犬乾糧 3、幼犬 1、成貓 2、幼貓 1、濕糧 1。營養數字、包裝、價格、餵食表、成分都是編的；**被固定推薦用到的產品，成分不含任何禽肉與牛肉**（避免和過敏示範互相矛盾） |
| 健康狀況 | 代碼與名稱照 `pipeline/seed/condition_manual.csv`（含 `vet_referral`） |
| 品種 | 米克斯（犬、貓）加各 3 個常見品種即可 |
| 待領養動物 | 6 隻（犬 4、貓 2），`album_file = null`。其中一隻成犬（中型）尚未建檔，是引導用：建檔後預設名字「**小黑**」 |
| 收容所寵物 | 2–3 隻已建檔（含 1 隻有腎臟疾病的貓，用來看轉介獸醫），各有體重紀錄 |
| 飼主寵物 | 犬「麻糬」（米克斯、36 個月、體重紀錄約 14.6 → 14.8 公斤、1 筆飲食、1 筆回饋、**2 筆歷史推薦**可比較）、貓「芝麻」 |
| 總結 | 飼主、收容所各預放 1 份 |
| 移轉 | 預放 1 筆已完成的歷史紀錄即可；不要預放待確認的（留給引導） |
| 同步紀錄、資料品質、統計 | 固定的合成數字；`synthetic_data: true`，並標示為示範數字 |

---

## 4. AI 助理（固定輸入）

`GET /assistant/status` 對飼主與員工回 `enabled: true`。面板的文字框在示範模式改為**三個按鈕**（不能自由輸入），上方標「預錄示範：實際系統由 LLM 理解自由輸入」。顯示條件沿用正式版（飼主每頁、員工只在寵物詳情頁）。

| 按鈕文字 | 回覆 |
|---|---|
| 「今天 15.6 公斤，食慾有點差」 | 提案 `add_record`：體重 15.6（`before` 為目前最新體重）、食慾偏低（`inferred: true`）。回覆「我整理了 1 項變更，請確認後才會寫入。」 |
| 「他對雞肉過敏」 | 提案 `add_condition`：家禽過敏，開始日期今天；警告「開始日期預設為今天」 |
| 「他一直吐，好像腎臟有問題」 | **不新增疾病**。提案 `add_record`，備註＝原句；回覆「我整理了 1 項變更，請確認後才會寫入。」換行「若症狀持續或惡化，請盡快諮詢獸醫師。」並在卡片下加一句「沒有獸醫診斷，系統只記下觀察，不新增疾病」 |

- 標題、欄位名稱、值的中文、已寫入的提示，照 `backend/app/services/assistant.py`（`_change`、`MSG_*`、`WARN_*` 與欄位名稱對照）與 `lib/labels.ts`，讓示範版和真的系統長得一樣。
- **對象寵物**：在寵物詳情頁 → 該寵物；其他頁面且名下只有一隻犬 → 該犬；超過一隻 → 回 `pet_choices`「請問是哪一隻寵物？」。三句以犬為例，選到貓時回「這三句預錄示範以犬為例，請打開狗狗的檔案頁再試。」不產生提案。
- 確認：寫進 store（體重紀錄或健康狀況），`status: "CONFIRMED"`；取消：`CANCELLED`；同一隻寵物的新提案取代舊的待確認提案。不必模擬逾時。
- 已經有同樣的過敏時，加警告「這項狀況已在紀錄中，確認後會更新開始日期與備註」。

---

## 5. API 行為

### 5.1 對照表

| 端點 | 示範行為 |
|---|---|
| `GET /me` | 目前身分 |
| `/auth/*`、`PATCH /me`、`/me/password`、`DELETE /me` | 介面已隱藏，不必實作 |
| `GET /products`、`/products/{id}` | 物種、類別、關鍵字、排序、分頁要有作用；其他篩選盡量依假資料過濾 |
| `GET /animals`、`/animals/{id}`、`/animals/kinds` | 類型、性別、年齡、體型、合作收容所、分頁 |
| `GET /breeds`、`/conditions`、`/areas`、`/shelters` | 固定清單 |
| `/pets`（列表、取得、新增、修改、刪除）、`/pets/import` | 可操作（刪除＝標記狀態）；存取範圍同正式版（飼主看自己的、員工看本所的） |
| `/pets/{id}/records`、`conditions`、`diets`、`feedback` | 讀寫 store |
| `POST /pets/{id}/recommendations`、`GET` 清單、`/recommendations/{id}`、`/recommendations/compare` | §5.2 |
| `/summaries` | §5.3 |
| `/transfers/incoming`、`accept`、`reject` | 接受後寵物改為飼主所有、`shelter_id = null`，員工看不到 |
| `/staff/animals`、`/staff/animals/pet` | 本所動物與建檔 |
| `/staff/applications`（GET/POST） | 固定清單；POST 不必支援（合作中的員工看不到表單） |
| `/staff/transfers`（清單、建立、取消） | 同一隻寵物只能有一筆待確認；領養人信箱不是示範飼主時回「找不到這個信箱的一般使用者帳號」 |
| `/admin/applications`、`review` | 可核准、退件 |
| `/admin/accounts`、`PATCH` | 可操作（§2 的限制） |
| `PATCH /admin/shelters/{id}/partner` | 可操作（§2 的限制） |
| `/admin/products*` | 只需 `GET` 清單；寫入按鈕已停用 |
| `/admin/sync-logs`、`/admin/animals/quality` | 固定資料 |
| `POST /admin/sync/run` | 介面攔下（D11） |
| `/admin/stats`、`/admin/stats/{name}` | 固定合成結果；清單與欄位照 `backend/app/services/stats.py` 的公開項目，每項 3–8 列 |
| `POST /events` | 回 204，什麼都不做 |
| `/assistant/*` | §4 |

### 5.2 推薦（固定）

1. 沒有體重紀錄 → 和正式版一樣回「資料不足」（錯誤碼與訊息照後端 `DataRequired`），讓引導中「先記體重」有意義。
2. 有任何進行中且 `vet_referral` 的狀況 → `outcome: "VET_REFERRAL"`、沒有產品、警告「有需獸醫處理的狀況（…），系統不推薦飼料，請諮詢獸醫師。」
3. 其他 → `outcome: "OK"`，依「犬／貓 × 幼年（未滿 12 個月）／成年」取四組寫死的產品與份量（每組 1–3 項，含推薦理由）。健康狀況、預算、類別偏好都不改變結果。
4. `rec` 的快照欄位（體重、月齡、狀況清單等）用寵物當下的值；`disclaimer` 照正式版；`model_version` 填 `demo-fixed`。
5. 每次產生加一筆歷史；`compare` 由兩筆歷史算出 `RecCompare`。

### 5.3 總結

用 store 裡該身分目前的寵物組出來：每隻套 §5.2 的結果（沒體重＝待補資料），再加總產品、月費。`summary_text` 用固定句型帶入數量。預算只影響 `over_budget` 與顯示。

---

## 6. 引導

首頁放一張引導卡，其他頁面收成可展開、可關閉的小條。步驟依 store 狀態自動打勾，每步有一顆「帶我去」（需要時順便切換身分）。

| 步驟 | 身分 | 動作 |
|---|---|---|
| 1 員工建檔 | 收容所員工 | 本所動物 → 為尚未建檔的成犬按建檔（成為「小黑」） |
| 2 移轉 | 員工 → 飼主 | 小黑的檔案頁發起送養移轉 → 切換飼主 → 領養移轉按接受 |
| 3 AI 補登 | 飼主 | 打開小黑 → 右下角 AI 助理 → 選一句 → 確認寫入 |

完成後提示「接著可以產生推薦，或切到管理者看審核與統計」。

---

## 7. 部署與連結

1. `npm run build:demo` 產生 `docs/demo/`，**建置結果要進 git**（Pages 直接讀檔；`docs/.nojekyll` 已存在）。之後前端有改，示範版要重建。
2. README 頂端、頁面地圖連結旁加示範版連結，註明「靜態示範版．虛構產品與預錄 AI 回覆」。
3. 簡報附錄的連結頁（附錄 A6）加一條可點、文字印出網址的連結。**直接改 `.pptx`，不要重跑 `build_deck.py`**（會蓋掉手動修改）。同一次 commit 把網址加進 `docs/pitch/check_deck.py` 的 `EXPECTED_LINKS`（缺連結會報錯），並同步 `outline.md`。
4. `docs/DISCLOSURE.md` 補一列：示範版使用虛構資料與預錄回覆，未呼叫任何 AI 服務。
5. 簡報與影片不可把示範版說成實際系統；**競賽 Demo 影片仍用真的系統錄**。
6. 網址要等使用者在 12/30 之後完成分支切換（[SPEC_SYNC.md](SPEC_SYNC.md) §6）才會生效。**切換由使用者做，agent 不碰 `main`。** 若示範版沒有通過 §10，就不要把連結放進簡報。

---

## 8. 步驟與 commit

開始前：`git branch --show-current` 必須不是 `main`。程式與文件分開 commit，訊息用短英文。環境不能 commit 時，改成把變更檔打包並附上同樣分組的 commit 訊息。

| 步驟 | 內容 | commit |
|---|---|---|
| S1 | 建置模式、adapter、store、身分選單、橫幅、隱藏項目 | `feat: add static demo mode to frontend` |
| S2 | 假資料與 §5 端點、推薦、總結 | `feat: add demo data and in-browser API` |
| S3 | AI 助理三句、引導、停用按鈕、手機檢查 | `feat: add scripted assistant and guided tour to demo` |
| S4 | 建置輸出 `docs/demo/` | `feat: build static demo for GitHub Pages` |
| S5 | §7 文件、簡報連結、`docs/worklog/WP-DEMO.md` | `docs: add demo links and WP-DEMO notes` |

---

## 9. 不做

後端、資料庫、ETL 的任何修改；真的 LLM 呼叫；自由輸入；帳號系統；併行控制展示；離線 PWA；分析追蹤；新的頁面地圖截圖。`frontend` 的 `dependencies` 不增加。

---

## 10. 驗收

自己跑完並把結果寫進 `docs/worklog/WP-DEMO.md`；跑不了的項目寫明原因，不要寫成通過。

1. `cd frontend && npm ci && npm run build` 與 `npm run build:demo` 都成功。
2. 正式版沒有變：`npm run build` 的產物中搜不到「示範飼料」與「靜態示範版」。
3. 在 `docs/demo/` 搜尋不到 `royalcanin`（網域、圖片網址）、`data.moa.gov.tw`、`asms.coa.gov.tw`。（`Royal Canin` 字串可能因 `labels.ts` 常數留在 bundle；要求是**畫面上**任何一頁都看不到。）
4. `python -m pytest backend/tests -q` 維持通過（沒有改後端）；`python docs/pitch/check_deck.py` 通過。
5. 用靜態伺服器放在子路徑下開啟（例如 `python -m http.server -d docs` 後開 `/demo/`），重新整理任何頁面不會 404。
6. 用瀏覽器（可暫時用 Playwright，不加進相依套件）走完：
   - 訪客：首頁提示、飼料目錄與詳情、待領養動物；直接輸入 `#/pets`、`#/account` 不會壞。
   - 引導三步全部打勾，接著產生推薦。
   - 飼主：體重、健康狀況、飲食、回饋、推薦比較、總結、三句助理各一次（含取消）。
   - 新增腎臟疾病後產生推薦 → 轉介獸醫、沒有產品。
   - 員工：建檔、發起與取消移轉、總結。
   - 管理者：審核申請、帳號、合作收容所、產品管理按鈕停用、同步按鈕提示、統計每一項。
   - 重置與重新整理回到初始訪客狀態。
7. 走查期間沒有任何 `/api` 網路請求、沒有未對應路由的警告、console 沒有錯誤。
8. 390 px 寬：沒有整頁橫向捲動到看不見主要按鈕，身分選單與 AI 面板可用。

---

## 11. 交付後給使用者的事

1. 本機 `npm run build:demo` 後自己點一遍引導。
2. 12/30 之後做分支切換，確認 Pages 上的示範版、資料庫檢視器、頁面地圖三個連結都打得開（含手機）。
3. 重新匯出簡報 PDF，在 PDF 裡點示範版連結確認可用。
