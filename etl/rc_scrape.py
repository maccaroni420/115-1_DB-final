"""抓取 Royal Canin 臺灣官網的產品頁，存成原始 JSON。

流程：sitemap index -> sitemap-products.xml -> 每個產品頁內嵌的
__NEXT_DATA__（pageProps.productData.response）。
只讀取 sitemap 公開列出的頁面，不呼叫 robots.txt 禁止的 /api/ 路徑，
每次請求間隔至少 1 秒。已抓過的產品會略過，可中斷後續跑。

輸出：<DATA_DIR>/raw/royalcanin/<mainItem>.json
用法：python etl/rc_scrape.py [--limit N] [--refresh]
"""
import argparse
import json
import re
import sys

from common import RAW_DIR, fetch, write_json

SITEMAP_INDEX = "https://www.royalcanin.com/tw/sitemap.xml"
OUT_DIR = RAW_DIR / "royalcanin"
LOC = re.compile(r"<loc>([^<]+)</loc>")
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
ITEM_CODE = re.compile(r"-(\d+)$")


def product_urls():
    index = fetch(SITEMAP_INDEX).text
    urls = []
    for sitemap in LOC.findall(index):
        if "product" in sitemap:
            urls += LOC.findall(fetch(sitemap).text)
    # 只要產品詳情頁（結尾為 -<mainItem>）
    return sorted({u for u in urls if "/products/" in u and ITEM_CODE.search(u)})


def scrape(url):
    html = fetch(url).text
    m = NEXT_DATA.search(html)
    if not m:
        return None
    props = json.loads(m.group(1))["props"]["pageProps"]
    data = (props.get("productData") or {}).get("response")
    if not data:
        return None
    return {"source_url": url, "product": data}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--refresh", action="store_true", help="重新抓取已存在的產品")
    args = ap.parse_args()

    urls = product_urls()
    print(f"sitemap 中的產品頁：{len(urls)}")
    saved = skipped = failed = 0
    for url in urls[: args.limit]:
        code = ITEM_CODE.search(url).group(1)
        out = OUT_DIR / f"{code}.json"
        if out.exists() and not args.refresh:
            skipped += 1
            continue
        try:
            doc = scrape(url)
        except Exception as exc:  # 單一頁面失敗不中斷整批
            print(f"  失敗 {url}: {exc}", file=sys.stderr)
            failed += 1
            continue
        if doc is None:
            print(f"  無產品資料 {url}", file=sys.stderr)
            failed += 1
            continue
        write_json(out, doc)
        saved += 1
        if saved % 20 == 0:
            print(f"  已存 {saved}")
    print(f"完成：新存 {saved}、略過 {skipped}、失敗 {failed} -> {OUT_DIR}")


if __name__ == "__main__":
    main()
