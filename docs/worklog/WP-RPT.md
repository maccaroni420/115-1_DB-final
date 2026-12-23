# WP-RPT：競賽版報告

規格見 [SPEC_RPT.md](../SPEC_RPT.md)。分支：`dev-docs`。

## R0 對齊 `main`（2026-12-23）

### `main` 有而 `dev-docs` 沒有的 commit

```
fe2668d docs(report): 依最新 main.tex 重新編譯 PDF
ec2066d docs(report): 修正推薦項目筆數與程式碼 3 標題，程式碼手動換行
8040b95 docs(report): 封面加上 YouTube 展示影片連結並直接顯示網址
83cc9f7 docs(report): 圖 3 標題改為互動版網頁連結，移除推薦收容所歸屬限制
2b523cd docs(report): 加入分工與心得、推薦畫面截圖，統一清單與標籤格式、修正行距與浮動圖位置
ca84437 整理 repo：開發文件移到 dev-docs 分支，雲端連結改為向作者索取
```

`2b523cd`、`83cc9f7` 的內容在 `dev-docs` 已有（`0ce6bdd`、`ae2825d`），所以 `main.tex` 只剩 `8040b95`、`ec2066d` 的差異。

### `git diff --stat dev-docs main -- report/ README.md docs/`

- `docs/`：除了 `data_notes.md`、`schema_deviations.md` 兩檔改寫，其餘差異都是「整理 repo」commit 刪除的開發文件（SPEC、worklog、context…）。
- `report/`：`main.tex`、`main.pdf`、`tools/build.sh`、`tools/gen_sitemap.py`、`tools/gen_viewer.py` 與兩個測試、`報告要求與格式.md`（被刪除）。

### 判斷

使用者決定（2026-12-23）：課程版與競賽版的使用情境不同，**只取回資料更新，其他課程修改都不取回**。

| 差異 | 來源 | 取回？ | 理由 |
|---|---|---|---|
| 表 31：`RECOMMENDATION_ITEM` 99,853 → 99,876 | `ec2066d` | ✅ 取回 | 資料更新：與重建後的 manifest 一致（見 [A6-fix.md](A6-fix.md) 第 124 行） |
| 封面改為顯示 GitHub 網址與課程展示影片網址 | `8040b95` | ❌ | 課程影片不可當成競賽影片（SPEC_RPT R6）；標題區會依 §4.0 重寫 |
| 程式碼 3 標題改為「推薦結果的寫入（節錄）」、5 段程式碼手動換行 | `ec2066d` | ❌ | 課程版排版；競賽版的資料庫章節會精簡重寫 |
| `main.pdf` 重新編譯 | `fe2668d` | ❌ | 改為由 `dev-docs` 的 `main.tex` 重新編譯 |
| `data_notes.md`、`schema_deviations.md`、`report/tools/*` 的改寫 | `ca84437` | ❌ | 只是移除開發文件的連結與規格引用 |
| `報告要求與格式.md` 被刪除 | `ca84437` | ❌ | 「整理 repo」commit |

只改了 `main.tex` 裡的那一個數字，沒有 `checkout` 或 `cherry-pick` 整個檔案或 commit，所以不會帶入其他課程修改。分工資訊以 `dev-docs` 現有版本為準（與 `main` 相同）。
