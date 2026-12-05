"""抓取 PChome 24h 的法國皇家商品價格（僅公開顯示的名稱、售價、連結）。
策略：多組關鍵字 ＋（選用）每個官網型號各查一次，取聯集；每個查詢頁數遇到連續兩頁沒有皇家商品就停止。
輸出：data/raw/pchome/{tag}_p{N}.json
"""
import argparse
import re
from urllib.parse import urlencode
from common import CLEAN, RAW, Http, read_csv, save_json

ENDPOINT = "https://ecshweb.pchome.com.tw/search/v4.3/all/results"
GENERIC_QUERIES = ["皇家 Royal Canin", "法國皇家 乾糧", "法國皇家 濕糧", "法國皇家 貓", "法國皇家 犬", "Royal Canin 幼貓 幼犬"]
RC = re.compile(r"Royal\s*Canin|法國皇家", re.I)
HEADERS = {"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/120.0 Safari/537.36 student-project",
           "accept": "application/json, text/plain, */*", "accept-language": "zh-TW,zh;q=0.9",
           "referer": "https://24h.pchome.com.tw/"}


def find_items(data):
    if isinstance(data, dict):
        for k in ("Prods", "prods", "products"):
            if k in data and isinstance(data[k], list):
                return data[k]
    return []


def run_query(http, tag, q, max_pages):
    empty_streak, total_pages = 0, None
    for page in range(1, max_pages + 1):
        url = ENDPOINT + "?" + urlencode({"q": q, "page": page, "sort": "sale/dc"})
        data = http.get_json(url, headers=HEADERS)
        save_json(RAW / "pchome" / f"{tag}_p{page}.json", data)
        items = find_items(data)
        total_pages = data.get("TotalPage") if isinstance(data, dict) else total_pages
        hits = sum(1 for p in items if RC.search(str(p.get("Name", ""))))
        print(f"  [{tag}] 第 {page} 頁：{len(items)} 筆，皇家 {hits} 筆")
        empty_streak = empty_streak + 1 if hits == 0 else 0
        if not items or empty_streak >= 2 or (total_pages and page >= int(total_pages)):
            break


def run(by_code=False, max_pages=9, url=None):
    http = Http(delay=2.5)
    if url:  # 使用從 DevTools 複製的網址（page 或 p 參數會被替換）
        from urllib.parse import urlparse, parse_qsl, urlunparse
        for page in range(1, max_pages + 1):
            u = urlparse(url)
            qs = dict(parse_qsl(u.query, keep_blank_values=True))
            qs["page" if "page" in qs or "p" not in qs else "p"] = str(page)
            data = http.get_json(urlunparse(u._replace(query=urlencode(qs))), headers=HEADERS)
            save_json(RAW / "pchome" / f"url_p{page}.json", data)
            n = len(find_items(data))
            print(f"  [url] 第 {page} 頁：{n} 筆")
            if not n:
                break
        return
    for i, q in enumerate(GENERIC_QUERIES):
        run_query(http, f"g{i}", q, max_pages)
    if by_code:
        prods = read_csv(CLEAN / "product.csv")
        codes = sorted({p["model_code"] for p in prods if p.get("model_code")})
        for c in codes:
            run_query(http, "code_" + re.sub(r"\W", "_", c), f"法國皇家 {c}", 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--by-code", action="store_true", help="依官網型號逐一查詢（需先跑 clean_rc.py 產生 product.csv）")
    ap.add_argument("--max-pages", type=int, default=9)
    ap.add_argument("--url", help="從 DevTools 複製的商品清單 API 網址")
    a = ap.parse_args()
    run(a.by_code, a.max_pages, a.url)
