"""在 DATABASE_URL 指向的資料庫套用 db/ddl/*.sql。

用法：
  python etl/init_db.py            # 套用 01–04（資料庫必須是空的）
  python etl/init_db.py --reset    # 先清空 public schema 再套用（會刪除所有資料）
  python etl/init_db.py --no-indexes   # 只套用 01–03，供效能實驗量測基準
"""
import argparse

from common import APP_DIR, DATABASE_URL, connect


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--no-indexes", action="store_true")
    args = ap.parse_args()

    files = sorted((APP_DIR / "db" / "ddl").glob("*.sql"))
    if args.no_indexes:
        files = [f for f in files if not f.name.startswith("04")]

    with connect(autocommit=True) as conn:
        if args.reset:
            conn.execute("DROP SCHEMA public CASCADE")
            conn.execute("CREATE SCHEMA public")
        for f in files:
            conn.execute(f.read_text(encoding="utf-8"))
            print(f"已套用 {f.name}")
    print(f"完成：{DATABASE_URL.rsplit('@', 1)[-1]}")


if __name__ == "__main__":
    main()
