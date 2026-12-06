"""效能實驗：索引前後、不同寫法的 EXPLAIN (ANALYZE, BUFFERS) 比較，結果寫到 db/perf/results.md。

用法（對 stress 資料庫；會暫時刪除再重建 db/ddl/04_indexes.sql 的效能索引）：
    $env:DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/petfeed_stress"
    .venv\\Scripts\\python -X utf8 db/perf/run_perf.py [--runs 5]

流程：
  1. VACUUM ANALYZE（讓 index-only scan 可用、統計資訊最新）
  2. 刪除 04_indexes.sql 的所有索引（只留 PK／UNIQUE，等同 init_db --no-indexes）→ 量測「無效能索引」
  3. 重建 04_indexes.sql → 量測「有效能索引」
  4. 再加上候選索引（只在實驗中建立，量完刪除）→ 量測「＋候選索引」
每個查詢先執行 1 次暖機，再跑 N 次 EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) 取執行時間平均與最小值。
結束時（包含中途出錯）一定把 04 的索引補回來、刪除候選索引。
"""
import argparse
import datetime as dt
import json
import re
import statistics
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import settings  # noqa: E402
from app.repositories.transfers import TRANSFER_SELECT  # noqa: E402

INDEX_FILE = ROOT / "db" / "ddl" / "04_indexes.sql"
OUT = Path(__file__).with_name("results.md")
PLAN_DIR = Path(__file__).with_name("plans")

# ---------------------------------------------------------------- 實驗中的查詢

LATEST_SHELTER = """
SELECT a.shelter_id FROM pet a WHERE a.status = 'ACTIVE' AND a.shelter_id IS NOT NULL
 GROUP BY a.shelter_id ORDER BY count(*) DESC LIMIT 1"""

E1 = {
    "title": "E1 一間收容所所有寵物的最新體重",
    "why": "飼料總結對全所寵物逐一取快照、收容所寵物清單也要顯示最新體重；推薦引擎的快照用的是 (a) 的寫法。"
           "pet_record 是最大的表（163 萬筆）。",
    "variants": {
        "a 相關子查詢 ORDER BY … LIMIT 1": """
SELECT p.pet_id,
       (SELECT r.weight_kg FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
         ORDER BY r.recorded_at DESC LIMIT 1) AS weight_kg
  FROM pet p
 WHERE p.shelter_id = %(shelter_id)s AND p.status = 'ACTIVE'""",
        "b LEFT JOIN LATERAL … LIMIT 1": """
SELECT p.pet_id, w.weight_kg
  FROM pet p
  LEFT JOIN LATERAL (
        SELECT r.weight_kg FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
         ORDER BY r.recorded_at DESC LIMIT 1) w ON true
 WHERE p.shelter_id = %(shelter_id)s AND p.status = 'ACTIVE'""",
        "c DISTINCT ON": """
SELECT DISTINCT ON (r.pet_id) r.pet_id, r.weight_kg
  FROM pet_record r
  JOIN pet p ON p.pet_id = r.pet_id
 WHERE p.shelter_id = %(shelter_id)s AND p.status = 'ACTIVE' AND r.weight_kg IS NOT NULL
 ORDER BY r.pet_id, r.recorded_at DESC""",
        "d 視窗函式 row_number()": """
SELECT pet_id, weight_kg FROM (
    SELECT r.pet_id, r.weight_kg,
           row_number() OVER (PARTITION BY r.pet_id ORDER BY r.recorded_at DESC) AS rn
      FROM pet_record r
      JOIN pet p ON p.pet_id = r.pet_id
     WHERE p.shelter_id = %(shelter_id)s AND p.status = 'ACTIVE' AND r.weight_kg IS NOT NULL) x
 WHERE rn = 1""",
    },
}

E2 = {
    "title": "E2 A1 體重異常變化分析（掃描近 90 天紀錄）",
    "why": "報告用分析中最慢的一支（db/analysis/a1_weight_anomalies.sql）：找出最新體重與約 30 天前相比變化超過 5% 的成年寵物。"
           "三種寫法的結果完全相同（同樣 50 筆、同樣的寵物與變化率）。",
    "variants": {
        # A1 最初的寫法（WP7 第一版）；db/analysis/a1 已依本實驗改用寫法 c
        "a 視窗函式 RANGE（A1 原寫法）": """
WITH latest AS (
    SELECT max(recorded_at) AS now_ts FROM pet_record
), w AS (
    SELECT r.pet_id, r.recorded_at, r.weight_kg,
           first_value(r.weight_kg) OVER (
               PARTITION BY r.pet_id ORDER BY r.recorded_at
               RANGE BETWEEN INTERVAL '35 days' PRECEDING AND INTERVAL '25 days' PRECEDING
           ) AS kg_30d_ago,
           row_number() OVER (PARTITION BY r.pet_id ORDER BY r.recorded_at DESC) AS rn
      FROM pet_record r, latest
     WHERE r.weight_kg IS NOT NULL
       AND r.recorded_at >= latest.now_ts - INTERVAL '90 days'
)
SELECT w.pet_id,
       b.species,
       CASE WHEN p.shelter_id IS NOT NULL THEN '收容所' ELSE '飼主' END        AS caretaker,
       (date_part('year', age(w.recorded_at, p.birth_date)) * 12
        + date_part('month', age(w.recorded_at, p.birth_date)))::int          AS age_month,
       w.kg_30d_ago,
       w.weight_kg                                                            AS latest_kg,
       round(100 * (w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago, 1)            AS change_pct,
       CASE WHEN abs(w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago > 0.10
            THEN '建議就醫' ELSE '留意' END                                       AS level,
       w.recorded_at::date                                                    AS latest_date,
       count(*) OVER ()                                                       AS flagged_pets
  FROM w
  JOIN pet p   ON p.pet_id = w.pet_id
  JOIN breed b ON b.breed_id = p.breed_id
 WHERE w.rn = 1                                   -- 每隻寵物最新一筆
   AND w.kg_30d_ago IS NOT NULL
   AND p.status = 'ACTIVE'
   AND w.recorded_at >= p.birth_date + INTERVAL '18 months'
   AND abs(w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago > 0.05
 ORDER BY abs(w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago DESC
 LIMIT 50""",
        "b DISTINCT ON 取最新＋LATERAL 找 30 天前": """
WITH latest AS (
    SELECT max(recorded_at) AS now_ts FROM pet_record
), last AS (
    SELECT DISTINCT ON (r.pet_id) r.pet_id, r.recorded_at, r.weight_kg
      FROM pet_record r, latest
     WHERE r.weight_kg IS NOT NULL AND r.recorded_at >= latest.now_ts - INTERVAL '90 days'
     ORDER BY r.pet_id, r.recorded_at DESC
)
SELECT l.pet_id, prev.weight_kg AS kg_30d_ago, l.weight_kg AS latest_kg,
       round(100 * (l.weight_kg - prev.weight_kg) / prev.weight_kg, 1) AS change_pct
  FROM last l
  JOIN pet p ON p.pet_id = l.pet_id
  CROSS JOIN LATERAL (
        SELECT r.weight_kg FROM pet_record r
         WHERE r.pet_id = l.pet_id AND r.weight_kg IS NOT NULL
           AND r.recorded_at BETWEEN l.recorded_at - INTERVAL '35 days' AND l.recorded_at - INTERVAL '25 days'
         ORDER BY r.recorded_at LIMIT 1) prev
 WHERE p.status = 'ACTIVE'
   AND l.recorded_at >= p.birth_date + INTERVAL '18 months'
   AND abs(l.weight_kg - prev.weight_kg) / prev.weight_kg > 0.05
 ORDER BY abs(l.weight_kg - prev.weight_kg) / prev.weight_kg DESC
 LIMIT 50""",
        "c 從寵物出發：兩個 LATERAL … LIMIT 1": """
SELECT p.pet_id, prev.weight_kg AS kg_30d_ago, last.weight_kg AS latest_kg,
       round(100 * (last.weight_kg - prev.weight_kg) / prev.weight_kg, 1) AS change_pct
  FROM pet p
 CROSS JOIN LATERAL (
        SELECT r.recorded_at, r.weight_kg FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
         ORDER BY r.recorded_at DESC LIMIT 1) last
 CROSS JOIN LATERAL (
        SELECT r.weight_kg FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
           AND r.recorded_at BETWEEN last.recorded_at - INTERVAL '35 days' AND last.recorded_at - INTERVAL '25 days'
         ORDER BY r.recorded_at LIMIT 1) prev
 WHERE p.status = 'ACTIVE'
   AND last.recorded_at >= (SELECT max(recorded_at) FROM pet_record) - INTERVAL '90 days'
   AND last.recorded_at >= p.birth_date + INTERVAL '18 months'
   AND abs(last.weight_kg - prev.weight_kg) / prev.weight_kg > 0.05
 ORDER BY abs(last.weight_kg - prev.weight_kg) / prev.weight_kg DESC
 LIMIT 50""",
    },
    "candidates": [
        ("B-tree (recorded_at)", "CREATE INDEX perf_petrecord_time ON pet_record (recorded_at)", "perf_petrecord_time"),
        ("BRIN (recorded_at)", "CREATE INDEX perf_petrecord_brin ON pet_record USING brin (recorded_at)", "perf_petrecord_brin"),
    ],
}

E3 = {
    "title": "E3 員工的領養移轉列表（第一頁 20 筆）",
    "why": "收容所員工「移轉紀錄」頁（backend/app/repositories/transfers.list_by_shelter）。"
           "原寫法用 count(*) OVER () 一次取得總筆數；依本實驗改為 b＋c 兩個查詢（現行寫法）。",
    "variants": {
        "a 原寫法：count(*) OVER () ＋ LIMIT": "SELECT x.*, count(*) OVER () AS total FROM (" + TRANSFER_SELECT + """
         WHERE t.shelter_id = %(shelter_id)s
        ) x ORDER BY x.created_at DESC, x.transfer_id DESC LIMIT 20""",
        "b 現行：只取第一頁（ORDER BY … LIMIT）": TRANSFER_SELECT + """
         WHERE t.shelter_id = %(shelter_id)s
         ORDER BY t.created_at DESC, t.transfer_id DESC LIMIT 20""",
        "c 現行：另外查總數 count(*)": "SELECT count(*) FROM adoption_transfer t WHERE t.shelter_id = %(shelter_id)s",
    },
}

EXPERIMENTS = [E1, E2, E3]

# ---------------------------------------------------------------- 量測工具


def index_statements():
    """04_indexes.sql 拆成 (索引名稱, CREATE 語句)。"""
    sql = re.sub(r"--[^\n]*", "", INDEX_FILE.read_text(encoding="utf-8"))
    stmts = [s.strip() for s in sql.split(";") if s.strip()]
    return [(re.search(r"CREATE INDEX (\w+)", s).group(1), s) for s in stmts]


def drop_perf_indexes(conn):
    for name, _ in index_statements():
        conn.execute(f"DROP INDEX IF EXISTS {name}")
    conn.execute("ANALYZE")


def create_perf_indexes(conn):
    for name, stmt in index_statements():
        conn.execute(stmt.replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1))
    conn.execute("ANALYZE")


def plan_nodes(node, depth=0, out=None):
    """把 JSON 計畫攤平成「節點（關聯／索引）」清單，供表格摘要。"""
    out = [] if out is None else out
    label = node["Node Type"]
    if node.get("Index Name"):
        label += f" using {node['Index Name']}"
    elif node.get("Relation Name"):
        label += f" on {node['Relation Name']}"
    out.append(("  " * depth) + label)
    for child in node.get("Plans", []):
        plan_nodes(child, depth + 1, out)
    return out


def measure(conn, sql, params, runs):
    params = params if "%(" in sql else None
    conn.execute("EXPLAIN (ANALYZE) " + sql, params)       # 暖機
    times, plans = [], []
    for _ in range(runs):
        (doc,) = conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, params).fetchone()
        plans.append(doc[0])
        times.append(doc[0]["Execution Time"])
    top = plans[-1]["Plan"]
    text = "\n".join(r[0] for r in conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params).fetchall())
    return {
        "mean_ms": statistics.mean(times), "min_ms": min(times), "max_ms": max(times),
        "planning_ms": plans[-1]["Planning Time"],
        "hit": top.get("Shared Hit Blocks", 0), "read": top.get("Shared Read Blocks", 0),
        "rows": top.get("Actual Rows"), "nodes": plan_nodes(top), "text": text,
    }


def index_size(conn, name):
    return conn.execute("SELECT pg_size_pretty(pg_relation_size(%s::regclass))", (name,)).fetchone()[0]


# ---------------------------------------------------------------- 主程式


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    args = ap.parse_args()
    PLAN_DIR.mkdir(exist_ok=True)

    results = {}   # (實驗, 寫法, 情境) -> 量測
    sizes = {}
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute("SET jit = off")   # JIT 編譯時間會干擾小查詢的比較
        shelter_id = conn.execute(LATEST_SHELTER).fetchone()[0]
        params = {"shelter_id": shelter_id}
        info = conn.execute(
            "SELECT version(), current_setting('shared_buffers'), current_setting('work_mem'),"
            " pg_size_pretty(pg_total_relation_size('pet_record')),"
            " (SELECT count(*) FROM pet_record), (SELECT count(*) FROM pet WHERE shelter_id = %s AND status = 'ACTIVE'),"
            " (SELECT count(*) FROM adoption_transfer WHERE shelter_id = %s),"
            " (SELECT correlation FROM pg_stats WHERE tablename = 'pet_record' AND attname = 'recorded_at')",
            (shelter_id, shelter_id)).fetchone()
        print("VACUUM ANALYZE …")
        conn.execute("VACUUM ANALYZE")
        try:
            for phase, setup in [("無效能索引", drop_perf_indexes), ("有效能索引", create_perf_indexes)]:
                print(f"== {phase}")
                setup(conn)
                for e in EXPERIMENTS:
                    for vname, sql in e["variants"].items():
                        r = measure(conn, sql, params, args.runs)
                        results[(e["title"], vname, phase)] = r
                        print(f"  {e['title'][:2]} {vname}: {r['mean_ms']:.1f} ms（讀 {r['read']}、命中 {r['hit']}）")
            sizes["ix_petrecord_weight"] = index_size(conn, "ix_petrecord_weight")
            sizes["pet_record_pkey"] = index_size(conn, "pet_record_pkey")
            for label, create, name in E2["candidates"]:
                phase = f"＋{label}"
                print(f"== {phase}")
                conn.execute(create)
                conn.execute("ANALYZE pet_record")
                sizes[name] = index_size(conn, name)
                for vname, sql in E2["variants"].items():
                    r = measure(conn, sql, params, args.runs)
                    results[(E2["title"], vname, phase)] = r
                    print(f"  E2 {vname}: {r['mean_ms']:.1f} ms")
                conn.execute(f"DROP INDEX {name}")
        finally:
            for _, _, name in E2["candidates"]:
                conn.execute(f"DROP INDEX IF EXISTS {name}")
            create_perf_indexes(conn)

    write_report(results, sizes, info, shelter_id, args.runs)


def write_report(results, sizes, info, shelter_id, runs):
    version, shared_buffers, work_mem, rec_size, rec_rows, shelter_pets, shelter_transfers, corr = info
    md = [
        "# 效能實驗結果（自動產生，請勿手動編輯）",
        "",
        f"- 產生時間：{dt.datetime.now().strftime('%Y-%m-%d %H:%M')}；指令：`python -X utf8 db/perf/run_perf.py --runs {runs}`",
        f"- 環境：{version.split(',')[0]}（Docker，本機）；shared_buffers {shared_buffers}、work_mem {work_mem}；JIT 關閉",
        f"- 資料：stress 資料庫（合成資料，見 docs/worklog/WP5.md）；`pet_record` {rec_rows:,} 筆、{rec_size}；"
        f"實驗用收容所 {shelter_id}（在所寵物 {shelter_pets}、移轉 {shelter_transfers} 筆）；"
        f"`pet_record.recorded_at` 的物理排序相關係數 {corr:.2f}",
        f"- 方法：每個查詢先暖機 1 次，再執行 {runs} 次 `EXPLAIN (ANALYZE, BUFFERS)`，表中為執行時間平均（最小）。"
        "「無效能索引」＝只有 PK／UNIQUE（刪除 `db/ddl/04_indexes.sql` 的索引，等同 `init_db --no-indexes`）。"
        "緩衝區為頂層節點的 shared hit／read（8 KB 區塊）。資料多半已在快取中，時間代表「熱快取」情況。",
        "- 索引大小：" + "、".join(f"`{k}` {v}" for k, v in sizes.items()),
        "",
    ]
    for e in EXPERIMENTS:
        phases = sorted({k[2] for k in results if k[0] == e["title"]},
                        key=lambda p: ["無效能索引", "有效能索引"].index(p) if p in ("無效能索引", "有效能索引") else 9)
        md += [f"## {e['title']}", "", e["why"], "",
               "| 寫法 | " + " | ".join(phases) + " | 結果列數 |",
               "|---|" + "---:|" * len(phases) + "---:|"]
        for vname in e["variants"]:
            cells = []
            for p in phases:
                r = results[(e["title"], vname, p)]
                cells.append(f"{r['mean_ms']:.1f} ms（{r['min_ms']:.1f}）<br>hit {r['hit']:,} / read {r['read']:,}")
            md.append(f"| {vname} | " + " | ".join(cells) + f" | {results[(e['title'], vname, phases[0])]['rows']} |")
        md += ["", "主要執行計畫節點：", ""]
        for vname in e["variants"]:
            for p in phases:
                r = results[(e["title"], vname, p)]
                slug = re.sub(r"\W+", "_", f"{e['title'][:2]}_{vname[:1]}_{p}")
                (PLAN_DIR / f"{slug}.txt").write_text(r["text"], encoding="utf-8")
                md.append(f"- **{vname}／{p}**（完整計畫：`db/perf/plans/{slug}.txt`）")
                md.append("  ```")
                md += [f"  {line}" for line in r["nodes"][:8]]
                md.append("  ```")
        md.append("")
    OUT.write_text("\n".join(md), encoding="utf-8")
    print(f"已寫入 {OUT}")


if __name__ == "__main__":
    main()
