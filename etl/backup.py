"""資料庫備份與還原（PostgreSQL pg_dump -Fc＋MongoDB mongodump --archive --gzip）。

透過 docker exec 執行容器內的 pg_dump／pg_restore／mongodump／mongorestore，本機不需要安裝這些工具。

備份（預設備份 stress 資料庫）：
    python -X utf8 etl/backup.py dump --db petfeed_stress
  產生 db/backup/<db>.dump、db/backup/<db>_events.archive.gz 與 db/backup/<db>_manifest.json（各表筆數與檔案雜湊）。

還原（目標資料庫不存在時自動建立；已存在則先清掉同名物件再還原）：
    python -X utf8 etl/backup.py restore --db petfeed_stress
    python -X utf8 etl/backup.py restore --db petfeed_stress --target petfeed_restore_check
  還原後會逐表比對 manifest 的筆數，全部相同才算成功。

備份檔含 Royal Canin 衍生的產品資料，依資料使用授權不進 git（.gitignore 已排除），分享方式見 README。
容器名稱可用環境變數 PG_CONTAINER（預設 petfeed-test-pg）、MONGO_CONTAINER（預設 petfeed-mongo）覆寫。
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKUP_DIR = ROOT / "db" / "backup"
PG = os.environ.get("PG_CONTAINER", "petfeed-test-pg")
MONGO = os.environ.get("MONGO_CONTAINER", "petfeed-mongo")
PG_USER = os.environ.get("PG_USER", "postgres")


def files(db):
    return (BACKUP_DIR / f"{db}.dump", BACKUP_DIR / f"{db}_events.archive.gz", BACKUP_DIR / f"{db}_manifest.json")


def run(cmd, *, stdin=None, stdout=None, check=True):
    """執行指令；stdout 指定檔案時以二進位寫入（備份檔是二進位）。"""
    result = subprocess.run(cmd, stdin=stdin, stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE)
    if check and result.returncode != 0:
        sys.exit(f"指令失敗（{' '.join(cmd[:4])} …）：\n{result.stderr.decode('utf-8', 'replace')}")
    return result


def psql(db, sql):
    out = run(["docker", "exec", PG, "psql", "-U", PG_USER, "-d", db, "-AtX", "-c", sql]).stdout
    return out.decode("utf-8").strip()


def table_counts(db):
    tables = psql(db, "SELECT string_agg(tablename, ',' ORDER BY tablename) FROM pg_tables WHERE schemaname = 'public'")
    counts = {}
    for t in tables.split(","):
        counts[t] = int(psql(db, f"SELECT count(*) FROM {t}"))
    return counts


def mongo_count(db):
    out = run(["docker", "exec", MONGO, "mongosh", "--quiet", db, "--eval",
               "db.events.countDocuments({})"]).stdout
    return int(out.decode().strip())


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dump(db):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    pg_file, mongo_file, manifest_file = files(db)
    print(f"PostgreSQL：pg_dump -Fc {db} → {pg_file.name}")
    with open(pg_file, "wb") as f:
        run(["docker", "exec", PG, "pg_dump", "-U", PG_USER, "-Fc", "--no-owner", "-d", db], stdout=f)
    print(f"MongoDB：mongodump --archive --gzip {db} → {mongo_file.name}")
    with open(mongo_file, "wb") as f:
        run(["docker", "exec", MONGO, "mongodump", "--db", db, "--archive", "--gzip", "--quiet"], stdout=f)
    manifest = {
        "database": db,
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "postgres_version": psql(db, "SHOW server_version"),
        "files": {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)} for p in (pg_file, mongo_file)},
        "table_counts": table_counts(db),
        "mongo_events": mongo_count(db),
    }
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for p in (pg_file, mongo_file):
        print(f"  {p.name}: {p.stat().st_size / 1e6:.1f} MB")
    print(f"  {manifest_file.name}: {len(manifest['table_counts'])} 張表、MongoDB 事件 {manifest['mongo_events']:,} 筆")


def restore(db, target):
    pg_file, mongo_file, manifest_file = files(db)
    for p in (pg_file, mongo_file, manifest_file):
        if not p.exists():
            sys.exit(f"找不到 {p}：請先下載備份檔放到 db/backup/（見 README）")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    for p in (pg_file, mongo_file):
        if sha256(p) != manifest["files"][p.name]["sha256"]:
            sys.exit(f"{p.name} 的雜湊與 manifest 不符，檔案可能不完整，請重新下載")

    exists = psql("postgres", f"SELECT 1 FROM pg_database WHERE datname = '{target}'")
    if not exists:
        run(["docker", "exec", PG, "createdb", "-U", PG_USER, target])
    print(f"PostgreSQL：pg_restore {pg_file.name} → {target}")
    with open(pg_file, "rb") as f:
        run(["docker", "exec", "-i", PG, "pg_restore", "-U", PG_USER, "-d", target,
             "--no-owner", "--clean", "--if-exists", "--exit-on-error"], stdin=f)
    print(f"MongoDB：mongorestore {mongo_file.name} → {target}")
    with open(mongo_file, "rb") as f:
        run(["docker", "exec", "-i", MONGO, "mongorestore", "--archive", "--gzip", "--drop", "--quiet",
             f"--nsFrom={db}.*", f"--nsTo={target}.*"], stdin=f)

    counts, expected = table_counts(target), manifest["table_counts"]
    diff = {t: (expected.get(t), counts.get(t)) for t in set(expected) | set(counts) if expected.get(t) != counts.get(t)}
    events = mongo_count(target)
    if diff or events != manifest["mongo_events"]:
        for t, (want, got) in sorted(diff.items()):
            print(f"  ✗ {t}: 備份時 {want}，還原後 {got}")
        if events != manifest["mongo_events"]:
            print(f"  ✗ MongoDB events: 備份時 {manifest['mongo_events']}，還原後 {events}")
        sys.exit("還原後的筆數與備份時不同")
    print(f"還原完成：{len(counts)} 張表的筆數都與備份時相同（pet_record {counts['pet_record']:,} 筆），"
          f"MongoDB 事件 {events:,} 筆")


def main():
    ap = argparse.ArgumentParser(description="資料庫備份與還原")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump", help="備份到 db/backup/")
    d.add_argument("--db", default="petfeed_stress")
    r = sub.add_parser("restore", help="從 db/backup/ 還原")
    r.add_argument("--db", default="petfeed_stress", help="備份檔名稱（備份時的資料庫名稱）")
    r.add_argument("--target", help="還原到哪個資料庫（預設同名）")
    args = ap.parse_args()
    if args.cmd == "dump":
        dump(args.db)
    else:
        restore(args.db, args.target or args.db)


if __name__ == "__main__":
    main()
