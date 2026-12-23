# 競賽規定逐條檢核（WP-CHECK）

規格見 [SPEC_CHECK.md](../SPEC_CHECK.md)。分支：`dev-docs`。第 1 階段檢核日期：2026-12-23。

- **狀態只有三種：**
  - **PASS**：附證據。
  - **FIX**：有問題，附修正項目與是否已修。
  - **OPEN**：需要使用者決定或提供資料。
- **條號：**「依據」欄的條號來自 SPEC_CHECK。官方〈參賽注意事項〉的原件不在 repo，條號尚未逐條對照原件（見 OPEN-0）。

## 需要使用者處理的項目（OPEN）

| # | 項目 | 需要使用者做什麼 |
|---|---|---|
| OPEN-0 | 全部 | 提供〈參賽注意事項〉原件，以便核對條號與條文。目前依 SPEC_CHECK 的摘要檢核 |
| OPEN-1 | C02、C03 | 確認開發過程用過哪些 AI 工具與用途；目前只寫了 git 歷史看得到的 Claude（`DISCLOSURE.md` §1.2） |
| OPEN-2 | C03 | 簡報與影片使用的字型、圖示、照片、音樂的來源與授權（WP-PITCH 製作時補上） |
| OPEN-3 | C04 | PChome 參考價的授權依據：使用條款尚未核對。可以選擇保留並註明來源，或改用其他資料來源 |
| OPEN-4 | C10 | 是否在網站頁尾與 README 加一行獨立聲明「本作品為參賽團隊獨立開發，未經 Royal Canin 背書或認證」。**建議加**。`DISCLOSURE.md` §5 已有這段文字 |
| OPEN-5 | C16 | `dev-docs` 的 README 仍有兩處雲端資料夾連結（第 107、252 行）。年後切換成公開版時，依 SPEC_SYNC §6 第 2 點改成「向作者索取」；在 WP-SYNC S5 也會處理 |
| OPEN-6 | C17–C21 | 第 2 階段：要等簡報、Demo 影片腳本與競賽版報告初稿完成 |

## 第 1 階段：程式、畫面、文件

| ID | 依據 | 要求（摘要） | 狀態 | 證據 |
|---|---|---|---|---|
| C01 | #12 | 說明 AI 的角色、資料輸入與輸出、如何解決需求 | PASS | `docs/DISCLOSURE.md` §1.1（三種 AI 功能的輸入、輸出、把關與不做的事）、§1.3（資料流向）。簡報附錄 A2 要引用同一份內容（第 2 階段核對） |
| C02 | #13、#14 | 作品基礎與外部資源；不是既有作品的延伸 | PASS（AI 工具見 OPEN-1） | 第一個 commit 是 2026-12-02 的 `0163d07`，晚於徵件啟動日 2026-10-14。`DISCLOSURE.md` §4 寫明同時是課程期末專案，也寫了兩個階段各做了什麼 |
| C03 | #15、#16 | 開源元件、模型與 API、資料集、素材的授權揭露 | PASS（素材見 OPEN-2） | `DISCLOSURE.md` §3：後端依 `importlib.metadata`、前端依 `node_modules/*/package.json` 的 license 欄位整理。OpenAI SDK 在本機 venv 未安裝，版本待補（Apache-2.0） |
| C04 | #31 | 公開與第三方資料的來源、取得方式、授權、範圍、保護 | PASS（PChome 見 OPEN-3） | `DISCLOSURE.md` §2：<br>・政府資料：data.gov.tw 資料集 85903，授權欄位為「政府資料開放授權條款－第1版」，2026-12-23 查詢。<br>・Royal Canin：依 `docs/context/royal_canin_reply.md` 的書面回覆。<br>・品種與健康狀況的種子資料（`pipeline/seed/`）也列在表中，與 README「資料來源」一致；README 已連到 `DISCLOSURE.md` |
| C05 | #31、#32 | 不用真實飼主資料；資料最小化；送給 LLM 的內容不含身分 | PASS | ・示範帳號都是 `@petfeed.test`（`data/curated/demo_accounts.json`）。<br>・合成帳號是 `@synthetic.petfeed.test`，Mongo 事件標記 `synthetic: true`（`etl/gen_synthetic.py`）。<br>・新增測試：`test_compliance.py::test_recommendation_and_summary_payloads_carry_no_identity`、`::test_assistant_payload_carries_no_identity` |
| C06 | #33 | 不暗示診斷、治療、預防或取代獸醫 | PASS | 用 `診斷\|治療\|治癒\|預防\|療效\|保證\|根治\|取代獸醫\|處方` 搜尋 `frontend/src`、`backend/app`、README、`docs/site-map`、`docs/db-viewer`。命中的都是否定句（免責聲明、LLM 的禁止指示、程式註解；「保證」是程式註解中的「由索引保證」），對外文字沒有違規用語 |
| C07 | #33 | 不鼓勵延誤就醫 | PASS | 搜尋「不用看醫生、不必就醫」等用語：沒有結果。轉介獸醫時不推薦飼料（`test_vet_referral_records_outcome_without_products`）。助理遇到症狀用語時固定附上「若症狀持續或惡化，請盡快諮詢獸醫師。」（`rules-v3.json` 的 `vet_hint`；測試 `test_symptom_keyword_adds_vet_hint`） |
| C08 | #35 | 個別化建議的畫面在內容區顯示逐字免責聲明 | FIX（已修） | ・推薦頁：`RecommendTab.tsx`，頂端 Alert。<br>・AI 助理面板：`AssistantPanel.tsx`，頂端 Alert。<br>・**飼料總結頁原本只在頁面最底部的小字顯示，已改成頂端 Alert**（`SummaryPages.tsx`，`fix:` commit），並在瀏覽器實測確認。<br>・**推薦比較視窗（`RecommendTab.tsx` 的 `CompareModal`）原本沒有免責聲明，已在頂端加上 Alert**；API 的比較回應原本就有 `disclaimer`。<br>・API：推薦、推薦紀錄、比較、總結都逐字等於常數，前端 `labels.ts` 的常數也與後端相同（`test_compliance.py::test_disclaimer_and_attribution_are_verbatim_in_every_individualized_response`、`::test_frontend_disclaimer_and_attribution_match_backend`） |
| C09 | #34 | Royal Canin 產品資料不得改寫、擴張、斷章取義 | PASS | ・產品特色只原文顯示，含療效、統計宣稱的整筆排除（`rules-v3.json` 的 `benefit_filter`，360 筆排除 48 筆；`test_engine.py::test_benefit_deny_list`）。<br>・被排除的特色不出現在產品 API、推薦回應與 LLM 的輸入中（新增 `test_compliance.py::test_filtered_benefit_never_leaves_the_server`）。<br>・LLM 的原因說明不引用特色文字：輸入只有結構化事實 |
| C10 | #34 | 不暗示 Royal Canin、獸醫或機構的背書 | PASS（獨立聲明見 OPEN-4） | 搜尋「官方合作\|授權\|認證\|背書\|合作夥伴」：命中的「合作夥伴」都是指收容所與本平台的合作狀態；「授權」是指資料使用授權與確認時的重新授權。沒有暗示品牌背書的字句 |
| C11 | RC 回信 | 顯示 Royal Canin 產品名稱或圖片的畫面附出處聲明 | FIX（已修） | ・已有：產品列表、產品詳情、推薦頁、AI 提案卡（`ProposalCard.tsx`）。<br>・**原本缺少，已補上**：飼料總結頁（API 也新增 `attribution`）、推薦比較視窗（`CompareModal`）、寵物的「飲食歷程」與「回饋」分頁（`HealthTabs.tsx`）。<br>・`docs/site-map/index.html` 有出處聲明；`docs/db-viewer/` 只有資料表結構，沒有產品名稱。<br>・管理者的產品管理頁沒有加，因為那是內部維護畫面，不會出現在簡報或影片中 |
| C12 | #36 | 不得有感測、追蹤、過度監控、不合理實驗 | PASS | 系統沒有任何感測、影像、定位功能（`DISCLOSURE.md` §5）。管理者統計只能執行 `PUBLIC` 清單；每一個公開分析的欄位都不含寵物、飼主識別欄位（`test_api_stats.py::test_stats_api_permissions_and_privacy`，本次擴充成檢查全部公開的 SQL 分析） |
| C13 | #11、#12 | AI 不得生成侵權、違法、不當內容 | PASS | ・`forbidden_words` 套用在推薦原因（`reason_writer._llm_reasons`）與總結（`write_summary`）的每一句；助理的追問用 `clarification_ok` 把關。<br>・LLM 輸出不合格時一律退回模板，推薦不中斷（新增 `test_compliance.py::test_bad_llm_output_never_blocks_recommendation`，四種情況）。<br>・助理的注入測試：`test_injection_ops_and_fields_are_whitelisted` |
| C14 | #30 | 競賽專用資料（模板、注意事項）不外流 | PASS | `git log --all --name-only` 找不到任何 `.pptx` 或模板檔，簡報資料夾 `docs/pitch/` 尚未建立 |
| C15 | #15、#17 | 不洩露金鑰 | PASS | ・對全部歷史搜尋 `sk-ant`、`sk-…`、`*_API_KEY=` 後面有值：只命中 SPEC 中的說明文字。<br>・`.env` 在 `.gitignore`。<br>・`config.py` 的 `jwt_secret` 預設值是 `dev-only-secret-change-me-in-production-0000`，只供開發使用；README「安裝與啟動」已標註對外展示前要在 `.env` 更換（`.env.example` 第 13 行也有註解） |
| C16 | SPEC D4、RC 回信 | Royal Canin 衍生資料不進 git、不重新公開發布 | PASS（README 連結見 OPEN-5） | `git ls-files` 與全部歷史都沒有 `pipeline/data/`、`*.dump`、`*.archive` 檔案，只有 `db/backup/petfeed_stress_manifest.json`（清單，不含資料）。`.gitignore` 第 23、28、29 行。競賽版報告中的雲端連結已在 WP-RPT R1 移除 |
| C17 | 徵件頁 | 評分項目 → 簡報頁碼 → 證據 | OPEN（第 2 階段） | 等 WP-PITCH 提供頁碼 |
| C18 | #12 | AI 是真的核心能力，說明與實作一致 | PASS（第 1 階段範圍） | `DISCLOSURE.md` 列的三種 AI 功能都有程式與測試：`services/assistant*.py`（`test_api_assistant.py`）、`reason_writer.py`（`test_api_recommendations.py`）。**助理評測（AI-5）尚未執行**，所以簡報與報告不得寫出評測結果 |
| C19 | #33–#35 | 競賽版報告的定位、免責、出處、不背書、無殘留 | OPEN（第 2 階段） | 報告目前是 R1 初稿；`check_report.py` 由 WP-RPT 新增 |
| C20 | #12、#33 | 報告與簡報的每一項安全主張都有程式與測試 | OPEN（第 2 階段） | 依 SPEC_RPT §4.5 逐列核對；本階段已補上第 3、5、6、7、14 列需要的測試（見下方第 3 節） |
| C21 | 徵件頁 | 競賽 Demo 影片與課程展示影片不同 | OPEN（第 2 階段） | 競賽影片尚未錄製；報告標題區只留競賽影片的 `\TODO` |

## SPEC_CHECK §3 的測試對照

| # | 要求 | 測試 |
|---|---|---|
| 1 | 免責聲明逐字 | 新增 `test_compliance.py::test_disclaimer_and_attribution_are_verbatim_in_every_individualized_response`、`::test_frontend_disclaimer_and_attribution_match_backend` |
| 2 | LLM 輸出把關 | 既有 `test_api_recommendations.py::test_llm_output_is_validated`（逐條）、`::test_falls_back_to_template_when_llm_fails`；新增 `test_compliance.py::test_bad_llm_output_never_blocks_recommendation`（四種情況，推薦不中斷、版本為 `rules-v3`）；逾時與例外轉成 `None` 的測試：`test_llm.py::test_openai_failures_return_none` |
| 3 | 被過濾的特色不外洩 | 新增 `test_compliance.py::test_filtered_benefit_never_leaves_the_server` |
| 4 | 出處聲明逐字 | 同第 1 項 |
| 5 | 送給 LLM 的資料最小化 | 新增 `test_compliance.py::test_recommendation_and_summary_payloads_carry_no_identity`、`::test_assistant_payload_carries_no_identity`（身分欄位與 `pet_id` 等內部編號都檢查） |
| 6 | 轉介獸醫不推薦 | 既有 `test_api_recommendations.py::test_vet_referral_records_outcome_without_products`、`test_engine_db.py::test_i_vet_referral_gives_no_products` |
| 7 | 管理者統計不含識別資訊 | 既有 `test_api_stats.py::test_stats_api_permissions_and_privacy`（本次擴充成檢查全部公開的 SQL 分析） |
| 8 | 不確定就不推薦 | 既有 `test_engine.py::test_g_allergy_filters`（含過敏原、沒有成分資料都排除）、`test_api_recommendations.py::test_budget_excludes_over_budget_and_unpriced`（沒有符合的產品時回 `NO_MATCH`，不硬湊） |

測試結果（2026-12-23）：`python -m pytest backend/tests -q` 共 548 項，547 通過。唯一的失敗是 `test_load_clean.py::test_real_pack_counts`，原因是本機的資料包過時，與這些修改無關（見 `docs/worklog/WP-SYNC.md`）。

## 第 2 階段：簡報、影片、報告

尚未開始。輸入是 WP-PITCH 的簡報與 `docs/pitch/demo_script.md`，以及 WP-RPT 的報告初稿。完成後填入這裡，並產生 `docs/compliance/SUBMISSION.md`。
