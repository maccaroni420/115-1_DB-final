"""執行 db/analysis/ 的所有分析，把結果寫到 db/analysis/results.md（報告用）。

用法（建議對 stress 資料庫執行）：
    $env:DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/petfeed_stress"
    $env:MONGO_DB = "petfeed_stress"
    .venv\Scripts\python -X utf8 db/analysis/run_all.py [--rows 15]

執行方式與管理者統計頁相同（backend/app/services/stats.py），每個分析在唯讀交易中執行並計時。
"""
import argparse
import datetime as dt
import decimal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.db import pool  # noqa: E402
from app.services import stats  # noqa: E402

OUT = Path(__file__).with_name("results.md")


def fmt(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, dt.datetime):
        return value.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    if isinstance(value, decimal.Decimal):
        return format(value, "f")
    return str(value).replace("|", "\|")


def table(result, limit):
    cols = result["columns"]
    lines = ["| " + " | ".join(c["title"] for c in cols) + " |", "|" + "---|" * len(cols)]
    for row in result["rows"][:limit]:
        lines.append("| " + " | ".join(fmt(row[c["key"]]) for c in cols) + " |")
    if len(result["rows"]) > limit:
        lines.append(f"\n（共 {len(result['rows'])} 列，只列前 {limit} 列）")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=15, help="每個分析最多列出幾列")
    args = ap.parse_args()
    pool.open()
    db_name = settings.database_url.rsplit("/", 1)[-1]
    out = [
        "# 分析結果（自動產生，請勿手動編輯）",
        "",
        f"- 產生時間：{dt.datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- 資料庫：PostgreSQL `{db_name}`、MongoDB `{settings.mongo_db}`",
        "- 指令：`python -X utf8 db/analysis/run_all.py`（SQL 與 pipeline 原文見同資料夾的 `.sql`／`.json`）",
        "- **資料說明**：stress 資料庫的帳號、寵物、紀錄、回饋與行為事件為合成資料（見 `docs/worklog/WP5.md`），"
        "產品與收容所為真實資料。以下數字用來示範分析方法，不代表真實使用情形。",
        "",
        "| 分析 | 資料來源 | 執行時間（毫秒） | 結果列數 |",
        "|---|---|---:|---:|",
    ]
    sections = []
    for name in stats.ALL:
        r = stats.run(name, include_private=True)
        print(f"{name}: {r['elapsed_ms']} ms, {len(r['rows'])} 列")
        out.append(f"| {r['title']} | {r['source']} | {r['elapsed_ms']} | {len(r['rows'])} |")
        private = "（含個別寵物，不提供給管理者統計頁）" if name in stats.PRIVATE else ""
        sections += [
            f"## {r['title']}{private}",
            "",
            f"- 檔案：`db/analysis/{name}.{'json' if name.startswith('m') else 'sql'}`"
            + ("、`db/analysis/m2_ctr_by_rank_exposure.sql`" if name == "m2_ctr_by_rank" else ""),
            f"- 目的：{r['purpose']}",
            f"- 支援的決策：{r['decision']}",
            f"- 技巧：{r['technique']}",
            f"- 限制：{r['limits']}",
            f"- 執行時間：{r['elapsed_ms']} 毫秒",
            "",
            table(r, args.rows),
            "",
        ]
    OUT.write_text("\n".join(out + [""] + sections), encoding="utf-8")
    print(f"已寫入 {OUT}")


if __name__ == "__main__":
    main()
