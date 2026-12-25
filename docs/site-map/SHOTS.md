# 截圖檢查清單（WP-S 第 2 部分，2026-12-11 已全部完成）

> 由 `report/tools/gen_sitemap.py` 產生，請勿手改；要改請改產生器內的 `SHOTS` 再重新執行。

要重拍時（約 15 分鐘）：先照 [docs/SITEMAP_SPEC.md](../SITEMAP_SPEC.md) §5 準備好示範資料、啟動後端與前端，帳號與密碼見 README「示範帳號」。

1. Chrome 開 DevTools（F12）→ 裝置工具列 → 尺寸設 **1440 × 900**，DPR 1（DPR 2 會讓 16 張超過 8 MB），淺色主題，語言 `zh-TW`。
2. 照下表登入對應角色、進入該頁並準備好「需要的狀態」；按 DevTools 選單 → *Capture screenshot*。
3. 存成下表的檔名，放進 `docs/site-map/img/`（直接覆蓋）。整頁較長的圖可用 *Capture full size screenshot*，寬度維持 1440 px。不需要重新產生網頁，開啟網頁點節點就會看到。
4. 畫面不可出現真實個資、API 金鑰、token 或檔案路徑（只能用示範帳號與產生的資料）。

| 完成 | # | 檔案（`docs/site-map/img/`） | 節點 | 路由 | 帳號 | 需要的狀態 |
|---|---|---|---|---|---|---|
| ☑ | 1 | `01-login.png` | 登入 | `/login` | — | logged out |
| ☑ | 2 | `02-products.png` | 飼料目錄 | `/products` | — | filters set to 狗 + one 需求, results visible |
| ☑ | 3 | `03-product-detail.png` | 產品詳情 | `/products/:id` | — | a product with 成分, 營養, 餵食表 and 官方搭配 |
| ☑ | 4 | `04-animals.png` | 待領養動物 | `/animals` | — | list with real animals |
| ☑ | 5 | `05-pet-records.png` | 分頁：體重與觀察 | `/pets/:id` | user | a pet with enough weights for the line chart |
| ☑ | 6 | `06-pet-recommend.png` | 分頁：飼料推薦 | `/pets/:id` | user | recommendation already run: product cards, 份量 and 份量依據 label, disclaimer visible |
| ☑ | 7 | `07-summaries.png` | 家戶總結 | `/summaries/:id` | user | household with ≥ 2 pets, summary generated |
| ☑ | 8 | `08-user-transfers.png` | 領養移轉 | `/transfers` | user | one pending transfer from the shelter |
| ☑ | 9 | `09-staff-status.png` | 合作狀態 | `/staff/status` | staff | approved partner shelter |
| ☑ | 10 | `10-staff-animals.png` | 本所動物 | `/staff/animals` | staff | list with the one-click 建立寵物檔案 action visible |
| ☑ | 11 | `11-staff-transfers.png` | 送養移轉 | `/staff/transfers` | staff | transfers in more than one status |
| ☑ | 12 | `12-admin-applications.png` | 申請審核 | `/admin/applications` | admin | at least one pending application (`staff-pending`) |
| ☑ | 13 | `13-admin-stats.png` | 統計 | `/admin/stats` | admin | **stress data** so charts are filled (see Part 2, pass B) |
| ☑ | 14 | `14-admin-sync.png` | 資料同步 | `/admin/sync` | admin | sync log with at least one batch |
| ☑ | 15 | `15-assistant-proposal.png` | AI 助理：提案 | `/pets/:id` | user | bubble open with one PENDING proposal card (weight + observation), disclaimer visible, steps at ② |
| ☑ | 16 | `16-assistant-confirmed.png` | AI 助理：已寫入 | `/pets/:id` | user | the same card after 確認 shows 已寫入; the new record is visible in the list behind |

圖 2、3、6 會出現 Royal Canin 產品名稱或圖片；網頁頁尾已放官方出處聲明，不需要在圖上另加。
