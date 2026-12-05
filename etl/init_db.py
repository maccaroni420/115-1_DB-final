"""在 DATABASE_URL 指向的資料庫套用 db/ddl/*.sql。

用法：
  python etl/init_db.py            # 套用 01–04（資料庫必須是空的）
  python etl/init_db.py --reset    # 先清空 public schema 再套用（會刪除所有資料）
  python etl/init_db.py --no-indexes   # 只套用 01–03，供效能實驗量測基準
"""
import argparse

from common import APP_DIR, DATABASE_URL, connect

DDL_DIR = APP_DIR / "db" / "ddl"


def apply_ddl(conn, *, reset=False, no_indexes=False, verbose=False):
    """在 autocommit 連線上套用 DDL；reset=True 時先刪除整個 public schema。"""
    files = sorted(DDL_DIR.glob("*.sql"))
    if no_indexes:
        files = [f for f in files if not f.name.startswith("04")]
    if reset:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    for f in files:
        conn.execute(f.read_text(encoding="utf-8"))
        if verbose:
            print(f"已套用 {f.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--no-indexes", action="store_true")
    args = ap.parse_args()

    with connect(autocommit=True) as conn:
        apply_ddl(conn, reset=args.reset, no_indexes=args.no_indexes, verbose=True)
    print(f"完成：{DATABASE_URL.rsplit('@', 1)[-1]}")


if __name__ == "__main__":
    main()
