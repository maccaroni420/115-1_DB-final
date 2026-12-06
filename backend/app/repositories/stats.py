"""報告用分析查詢：SQL 與 MongoDB pipeline 都放在 db/analysis/，這裡讀檔執行。

分析的 SQL 只有一份（db/analysis/*.sql），報告引用、psql 手動執行、管理者統計頁都用同一份。
每個 SQL 檔開頭的註解依固定格式寫標題、目的、支援的決策、技巧與限制，這裡一併解析給前端顯示。
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from .. import mongo

ANALYSIS_DIR = Path(__file__).resolve().parents[3] / "db" / "analysis"

# 註解標籤 -> 欄位
_HEADER_KEYS = {"目的": "purpose", "支援的決策": "decision", "技巧": "technique", "限制": "limits"}


def _parse_header(sql: str) -> dict:
    """解析 SQL 檔開頭的註解：第一行是標題，之後「標籤：內容」，縮排的續行接到前一個標籤。"""
    meta, key = {}, None
    for i, line in enumerate(sql.splitlines()):
        if not line.startswith("--"):
            break
        text = line[2:].strip()
        if i == 0:
            meta["title"] = text
            continue
        m = re.match(r"^(\S+?)：(.*)$", text)
        if m and m.group(1) in _HEADER_KEYS:
            key = _HEADER_KEYS[m.group(1)]
            meta[key] = m.group(2).strip()
        elif key and line[2:].startswith("   "):   # 續行
            meta[key] += text
        else:
            key = None
    return meta


@lru_cache(maxsize=None)
def sql_file(name: str) -> tuple[str, dict]:
    """回傳 (SQL 文字, 註解解析結果)。"""
    sql = (ANALYSIS_DIR / f"{name}.sql").read_text(encoding="utf-8")
    return sql, _parse_header(sql)


@lru_cache(maxsize=None)
def mongo_file(name: str) -> dict:
    return json.loads((ANALYSIS_DIR / f"{name}.json").read_text(encoding="utf-8"))


def run_sql(conn, name: str, params: dict | None = None):
    """執行分析 SQL，回傳 (欄位名稱 list, 資料列 list[dict])。沒有參數時不做 %s 解析。"""
    sql, _ = sql_file(name)
    cur = conn.execute(sql, params) if params else conn.execute(sql)
    columns = [d.name for d in cur.description]
    return columns, cur.fetchall()


def aggregate(name: str) -> list[dict] | None:
    """執行 MongoDB 分析 pipeline；未設定 MongoDB 時回傳 None。"""
    spec = mongo_file(name)
    col = mongo.events()
    if col is None:
        return None
    return list(col.database[spec["collection"]].aggregate(spec["pipeline"], allowDiskUse=True))


def condition_names(conn) -> tuple[dict[int, str], dict[str, str]]:
    """(健康狀況編號 -> 名稱, 過敏原類別 -> 過敏狀況名稱)，用來把搜尋條件轉成中文。"""
    rows = conn.execute("SELECT condition_id, condition_name, allergen_group FROM condition").fetchall()
    return ({r["condition_id"]: r["condition_name"] for r in rows},
            {r["allergen_group"]: r["condition_name"] for r in rows if r["allergen_group"]})


def has_synthetic_data(conn) -> bool:
    """資料庫是否含 gen_synthetic 產生的合成資料（合成帳號的信箱網域固定）。"""
    return conn.execute(
        "SELECT EXISTS (SELECT 1 FROM account WHERE email LIKE %s)", ("%@synthetic.petfeed.test",)
    ).fetchone()["exists"]
