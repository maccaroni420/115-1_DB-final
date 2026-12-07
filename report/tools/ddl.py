"""解析 db/ddl/01_tables.sql，供 Schema 圖與 Data Dictionary 共用。

parse() 回傳 {表名: {"cols": [欄位 dict...], "pk": [...], "fks": [(欄位們, 參考表, 參考欄位們, ON DELETE)]}}，
欄位 dict：name、type、notnull、pk、extra（Identity／Generated／Default …）。
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
DDL = ROOT / "db/ddl/01_tables.sql"


def _items(body):
    # 把跨行的欄位定義接起來：以「四個空白＋識別字」開頭的行是新項目
    items, cur = [], ""
    for line in body.split("\n"):
        if re.match(r"    [a-z_]+\s", line) or line.strip().startswith(("PRIMARY KEY", "CONSTRAINT")):
            if cur:
                items.append(cur)
            cur = line.strip()
        elif line.strip():
            cur += " " + line.strip()
    if cur:
        items.append(cur)
    return [i.rstrip(",") for i in items]


def parse():
    text = re.sub(r"--[^\n]*", "", DDL.read_text(encoding="utf-8"))
    tables = {}
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", text, re.S):
        name, body = m.group(1), m.group(2)
        cols, pk, fks = [], [], []
        for it in _items(body):
            if it.startswith("PRIMARY KEY"):
                pk += [c.strip() for c in re.search(r"\((.*?)\)", it).group(1).split(",")]
                continue
            if it.startswith("CONSTRAINT"):
                fm = re.search(r"FOREIGN KEY \((.*?)\)\s+REFERENCES (\w+)\s*\((.*?)\).*ON DELETE (\w+)", it)
                fks.append(([c.strip() for c in fm.group(1).split(",")], fm.group(2),
                            [c.strip() for c in fm.group(3).split(",")], fm.group(4)))
                continue
            col = it.split()[0]
            typ = re.match(r"\w+\s+(\w+(?:\([\d,]+\))?)", it).group(1)
            if "PRIMARY KEY" in it:
                pk.append(col)
            ref = re.search(r"REFERENCES (\w+)\((\w+)\).*?ON DELETE (\w+)", it)
            if ref:
                fks.append(([col], ref.group(1), [ref.group(2)], ref.group(3)))
            extra = []
            if "IDENTITY" in it:
                extra.append("Identity")
            g = re.search(r"GENERATED ALWAYS AS \((.*?)\) STORED", it)
            if g:
                extra.append("Generated")
            d = re.search(r"(?<!BY )DEFAULT ([^\s,]+)", it)
            if d and "IDENTITY" not in it:
                extra.append("Default " + d.group(1).replace("'", ""))
            cols.append(dict(name=col, type=typ, notnull="NOT NULL" in it or "PRIMARY KEY" in it, extra=extra))
        for c in cols:
            c["pk"] = c["name"] in pk
            if c["pk"]:
                c["notnull"] = True
        tables[name] = dict(cols=cols, pk=pk, fks=fks)
    assert len(tables) == 30, len(tables)
    return tables


if __name__ == "__main__":
    t = parse()
    print(sum(len(v["fks"]) for v in t.values()), "FKs;", sum(len(v["cols"]) for v in t.values()), "columns")
    print(t["group_summary_pet"])
