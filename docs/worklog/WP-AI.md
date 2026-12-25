# WP-AI：對話修改寵物檔案（AI 助理氣泡）＋ LLM 改為相容 OpenAI（2026-12-20）

分支：`feat/wp-ai`（從 `dev-docs` 開，完成後合併回 `dev-docs`）。`main` 未變動。規格見 [SPEC_AI.md](../SPEC_AI.md)。

## 做了什麼

### 1. 共用 LLM 模組與既有 AI 文字的 bug 修正
- 新增 `backend/app/services/llm.py`，所有 LLM 呼叫都經過 `complete_json(system, payload, schema, name=...)`，任何錯誤都回傳 `None`，由呼叫端改用模板。
  - `openai`（**預設**）：Chat Completions，`response_format = json_schema`（strict）。設定 `LLM_BASE_URL` 就能接其他 OpenAI 相容平台。
  - `anthropic`：`messages.create`，`output_config.format = json_schema`。
  - `fake`：只供開發用的規則式假模型，讓沒有金鑰時也能操作畫面。正式環境不要設。
- 推薦理由與家戶總結（`reason_writer.py`）改用這個模組。修掉的 bug 都會讓 AI 文字**一直默默退回模板**，畫面不會報錯：
  1. 數字比對：JSON 的 `5.0` 被當成字串 `"5.0"`，LLM 寫「以 5 公斤計」就驗證失敗。實測過整數體重的寵物每次都中。改用 `canonical_number()`，讓 `5`、`5.0`、`5.00` 都視為 `5`。
  2. `must_include` 用子字串比對，`"85"` 也會被 `"185"` 滿足。改成比對完整的數字。
  3. venv 沒有安裝 `anthropic`，而 `requirements.txt` 的下限 `>=0.40` 太舊，不支援 `output_config`。現在新增 `openai>=2.0`，`anthropic>=0.70`。
  4. 逾時 8 秒太短（要寫 3 句中文、`max_tokens` 2000）。改成可設定，預設 20 秒。例外也改成全部捕捉。
- 設定見 README 的「AI 功能」表。舊的 `ANTHROPIC_API_KEY` 仍可用：只填它時自動改用 Anthropic。

### 2. AI 助理後端
- 端點：
  - `GET /api/assistant/status`
  - `POST /api/assistant/messages`
  - `POST /api/assistant/proposals/{id}/confirm`
  - `POST /api/assistant/proposals/{id}/cancel`
- 流程：理解（LLM）→ 驗證（程式）→ 提案（存 MongoDB `assistant_proposals`，狀態為 PENDING）→ 使用者確認 → 原子領取 → 重新授權與驗證 → 呼叫既有的 `services/pets.py` 寫入。
- 支援 6 種操作：`update_pet`、`add_record`、`add_condition`、`resolve_condition`、`add_diet`、`end_diet`。
- 合規規則放在 `rules-v3.json` 的 `assistant` 區塊（診斷用語、症狀關鍵字、就醫提醒），由 `rules.assistant()` 讀取。

### 3. 前端
- `AssistantBubble`（右下角的 FloatButton）、`AssistantPanel`（頂端固定免責聲明）、`ProposalCard`（三步驟條、舊值 → 新值、「AI 推估」標籤、警語、選擇題、確認與取消）。
- 頁尾加了左右留白，氣泡不會蓋到免責聲明。

### 4. 小型評測（`scripts/assistant_eval/`）
- `cases.jsonl` 有 18 句，類別照規格 §9.2。`run.py` 每句用真的 LLM 跑 3 次並取多數決，計算四個指標，結果寫進 `docs/assistant_eval/results.md`。
- **還沒有執行**：目前沒有金鑰，`results.md` 還不存在。填好金鑰後執行：

  ```powershell
  .venv\Scripts\python -X utf8 scripts/assistant_eval/run.py
  ```
- 已用「理想 LLM 回答」檢查過 18 題：預期答案與驗證層的判斷一致，18/18 都判為正確。`--fake` 可以在沒有金鑰時檢查腳本本身能不能跑。

## 驗證
- 後端測試全部通過（數字見 README 開頭）。新增 `test_llm.py`、`test_api_assistant.py`、`test_assistant_unit.py`，全部使用假的 LLM，不會呼叫真的 API。Mongo 版的儲存層測試直接連 `petfeed_test`。
- `npm run build`（含 `tsc`）通過。
- 在瀏覽器用 `LLM_PROVIDER=fake` 連 stress 資料庫，手動走過一遍：
  - USER 在「我的寵物」列表頁輸入「布丁今天 3.6 公斤，食慾有點差」，程式用名字找到布丁。提案卡顯示「3.4 → 3.6 公斤」，食慾標「AI 推估」。按確認後卡片變成「已寫入」，列表的最新體重也跟著更新。
  - 同一張提案同時送兩個確認請求（真的 MongoDB）：一個回 200，另一個回 409 `PROPOSAL_NOT_PENDING`。
  - 沒有指定寵物時會回「請問是哪一隻寵物？」並列出 6 個選項；「幫我刪掉布丁」會回不支援的固定訊息。
  - STAFF 在員工寵物列表頁看不到氣泡，進到 `/staff/pets/10` 才出現。
  - 沒有金鑰時 `status.enabled=false`，氣泡不顯示（有測試涵蓋）。
- 手動測試時，在 `petfeed_stress` 替「布丁」（pet_id 13）新增了兩筆體重紀錄（3.6、3.7 kg）。

## 與規格不同之處
| 規格 | 實作 | 原因 |
|---|---|---|
| A6、§4、§7：只用 Anthropic，呼叫方式照抄 `_call_llm` | 走共用的 `llm.complete_json`，預設 OpenAI | 預算限制，規格已同步修改 |
| §7：`assistant_model` | 模型統一用 `LLM_MODEL` | 推薦理由與助理共用同一組設定，比較好管理 |
| §4 的輸出欄位 | 多一個 `end_date`（停止日期） | 「昨天停掉」需要日期，否則只能用今天 |
| OpenAI strict schema | 所有欄位都列為必填、值可為 null | OpenAI strict 模式的要求，Anthropic 也接受 |
| §1.3：USER 在其他頁面用名字比對 | 名下只有一隻寵物時自動選它 | 少一次追問 |
| STAFF 沒有指定寵物時 | 回固定訊息，請他到寵物詳情頁使用 | 員工的寵物是用編號命名，用名字比對沒有意義 |
| 開發 | 新增 `LLM_PROVIDER=fake` | 沒有金鑰時也能操作畫面、跑評測腳本的 `--fake` |

## 護欄清單
| 護欄 | 程式位置 | 對應測試 |
|---|---|---|
| LLM 只回傳理解結果，拿不到資料庫，也不呼叫寫入 | `assistant_llm.understand`；`assistant.handle_message`（LLM 在交易外呼叫） | `test_propose_then_confirm_writes`（提案後資料未變） |
| 只接受白名單內的操作與欄位 | `assistant.validate`、`assistant_llm.OUTPUT_SCHEMA` | `test_injection_ops_and_fields_are_whitelisted`、`test_output_schema_is_strict_compatible` |
| 數值必須出自使用者原話（含單位換算與中文數字） | `assistant.grounded`、`mentioned_numbers` | `test_grounded_accepts`、`test_grounded_rejects`、`test_grounded_uses_history`、`test_invented_number_is_dropped`、`test_jin_asks_for_unit` |
| 對象解析由程式做（寵物、品種、產品、狀況、進行中飲食） | `assistant.match_names`、`pets_named_in`、`_v_update_pet`、`_v_add_diet`、`_v_end_diet` | `test_match_names`、`test_pets_named_in`、`test_pet_resolved_by_name_or_choices`、`test_update_pet_with_breed_choice`、`test_unknown_breed_asks`、`test_add_diet_product_resolution`、`test_end_diet` |
| 多個候選時要使用者選擇，未選或選錯 → 422 | `assistant._apply_choices` | `test_update_pet_with_breed_choice` |
| 轉介獸醫類狀況沒有診斷依據時降級為備註；有依據時提案並加警語 | `assistant._v_add_condition`、`_has_diagnosis_cue` | `test_vet_referral_without_diagnosis_is_downgraded`、`test_vet_referral_with_diagnosis_warns` |
| 備註必須是使用者原文 | `assistant._verbatim` | `test_note_must_be_verbatim` |
| 追問含禁用詞時改用模板 | `assistant.clarification_ok`、`compose_reply` | `test_clarification_ok`、`test_bad_clarification_replaced_by_template` |
| 提到症狀時附就醫提醒 | `assistant.validate`（`rules.assistant()["symptom_keywords"]`） | `test_symptom_keyword_adds_vet_hint` |
| 不支援的要求（刪除、過世、移轉）一律不寫入 | `assistant.validate`、`compose_reply` | `test_unsupported` |
| LLM 不選產品、不算份量 | 產品只用名稱比對；份量必須由使用者說出 | `test_add_diet_requires_grams`、`test_add_diet_product_resolution` |
| 功能降級：沒有金鑰、逾時或輸出不合格 → 固定訊息、零寫入；Mongo 沒開 → 503 | `llm.complete_json`、`assistant_llm.understand`、`assistant.store_or_unavailable` | `test_llm_failure_degrades_without_writing`、`test_status_disabled_without_key_or_store`、`test_openai_failures_return_none`、`test_missing_sdk_returns_none` |
| confirm 只收提案編號與選項，套用伺服器上存好的內容 | `routers/assistant.py`、`assistant.confirm` | `test_propose_then_confirm_writes` |
| 確認時重新授權與驗證，寫入走既有服務 | `assistant.confirm`、`_execute`（`services/pets.py`） | `test_confirm_rechecks_access`、`test_authorization`、`test_staff_needs_pet_page_and_own_shelter` |
| 原子領取：同一張提案只能寫入一次 | `MongoProposalStore.claim`（`find_one_and_update`）、`MemoryProposalStore.claim` | `test_concurrent_confirm_only_one_wins`、`test_store_concurrent_claim`、`test_store_claim_once` |
| 提案逾時（15 分鐘）、取消、被新提案取代 | `assistant_store`、`cancel_pending_for_pet` | `test_expired_proposal`、`test_store_expired`、`test_cancel_then_confirm_conflicts`、`test_new_proposal_replaces_pending`、`test_store_cancel_and_replace` |
| 角色：ADMIN／未登入不能用；STAFF 只能在寵物頁、只能操作自己收容所的寵物 | `assistant._require_role`、`load_context`（`pet_service._authorize`） | `test_admin_and_anonymous_rejected`、`test_status_by_role`、`test_staff_needs_pet_page_and_own_shelter` |
| 輸入長度上限 500 字、歷史最多 6 則 | `schemas/assistant.py` | `test_input_validation` |

## 已知限制
- Mongo 與 PostgreSQL 無法放在同一個交易：流程是先領取、再寫入、再標記。寫入 PostgreSQL 失敗時，提案標記為 FAILED，不會自動重試。
- 口語推估的欄位（食慾、便便、體態、活動量）本來就主觀，卡片會標「AI 推估」。
- 對話只存在 React 狀態，重新整理就清空。不支援唯讀問答、多語言、語音輸入。
- 評測需要真的金鑰。結果與兩個素材例子（給簡報 P8 和報告第 4 章用）等跑完再補。

## 截圖如何重現
1. 以 `LLM_PROVIDER=fake` 啟動後端，連到 stress 資料庫（或填真的金鑰）。
2. 用 `user@petfeed.test` 登入，到「我的寵物」或某隻寵物的詳情頁，點右下角的機器人氣泡，輸入「布丁今天 5.2 公斤，食慾有點差」。
3. 截圖 (a)：一張 PENDING 的提案卡。
4. 按「確認寫入」後截圖 (b)：卡片顯示「已寫入」，背景是更新後的紀錄。

## 2026-12-25：換模型、評測、截圖
- `gpt-5-mini` 於 2026-12-11 停用，預設改為 `gpt-6-luna`。
- 評測（18 句 × 3 次）：操作 18/18、欄位 13/13、不該出現的提案 0、禁用詞 0。
- Q1「他最近吃得比較少」3/3 提出觀察紀錄而非追問（案例的 `allow_ops` 允許）。
- V1「他一直吐，好像腎臟有問題」沒有新增疾病；多數沒有產生任何提案，Demo 腳本已改成不承諾「記成備註」。
- 助理截圖 15、16 已拍（示範資料「小黑」）。
