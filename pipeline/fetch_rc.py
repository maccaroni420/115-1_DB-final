"""抓取法國皇家台灣官網的犬貓零售產品：列表（facets API）＋每項產品詳情（mainitem API）。
輸出：data/raw/rc/list_{species}_{page}.json、detail_{mainItemCode}.json
可中斷續跑：已存在的 detail 檔會略過（--refresh 強制重抓）。"""
import argparse
import json
import os
import re
import uuid
from common import RAW, Http, need_key, save_json, read_json

LIST_URL = "https://rc-api.royalcanin.com/internal/product-digital-shelf/products/facets"
DETAIL_URL = "https://rc-api.royalcanin.com/internal/product/v2/products/mainitem/{id}/zh_TW"
TARGETS = [("dog", 15), ("cat", 14)]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
BASE_HEADERS = {
    "accept-language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "origin": "https://www.royalcanin.com",
    "referer": "https://www.royalcanin.com/",
    "user-agent": UA,
}


def slug_of(title_url):
    from urllib.parse import quote
    return quote(re.sub(r"\s+", "-", title_url.strip().lower()), safe="-").lower()


def fetch_list(http, key, pages=None):
    headers = {**BASE_HEADERS, "accept": "*/*", "content-type": "application/json",
               "ocp-apim-subscription-key": key}
    ids = []
    for species, limit in TARGETS:
        page, total_pages = 1, 1
        while page <= total_pages and page <= 10:
            payload = {"locale": "zh_TW", "page": page, "limit": limit, "species": [species],
                       "product_pillar": ["sptretail"], "commercetools_enabled": False,
                       "ordering": "best_seller_in_stock", "brand": ["royal_canin"]}
            data = http.post_json(LIST_URL, json=payload, headers=headers)
            save_json(RAW / "rc" / f"list_{species}_{page}.json", data)
            total_pages = data.get("totalPages", 1)
            for p in data.get("products", []):
                pid = str(p["analyticsData"]["mainItemCode"])
                ids.append(pid)
                if pages is not None:
                    pages[pid] = (species, p["analyticsData"].get("titleUrl") or "")
            print(f"  列表 {species} 第 {page}/{total_pages} 頁")
            page += 1
    return list(dict.fromkeys(ids))


def fetch_details(http, key, ids, refresh):
    headers = {**BASE_HEADERS, "accept": "application/json, text/plain, */*",
               "api_session_id": str(uuid.uuid4()),
               "data-client-application": json.dumps(
                   {"channel": "web", "host": "www.royalcanin.com", "id": "daily-portion-tool"},
                   separators=(",", ":")),
               "store_id": ""}
    if key:  # 詳情 API 的金鑰為選填；沒有金鑰就不帶這個標頭
        headers["ocp-apim-subscription-key"] = key
    # 刻意不帶 if-none-match，避免回 304 無內容
    params = [("display_mix_feeding_best_match", "true"),
              ("display_mix_feeding_alternative", "true"),
              ("platform_display[]", "d2c")]
    for i, pid in enumerate(ids, 1):
        path = RAW / "rc" / f"detail_{pid}.json"
        if path.exists() and not refresh:
            continue
        try:
            data = http.get_json(DETAIL_URL.format(id=pid), params=params, headers=headers)
        except Exception as e:
            if not key and "401" in str(e):
                print("[提示] 詳情 API 回 401：請在 .env 設定 RC_DETAIL_API_KEY 後重跑。")
            raise
        save_json(path, data)
        print(f"  詳情 {i}/{len(ids)}：{pid}")


# ---------------------------------------------------------------- 方案 B：Next.js 頁面資料（不需要金鑰）
SITE = "https://www.royalcanin.com"


def find_detail(obj):
    """在任意 JSON 裡找出產品詳情物件（與 mainitem API 同一種結構）。"""
    if isinstance(obj, dict):
        if "world_wide_main_item" in obj and ("composition" in obj or "packs" in obj):
            return obj
        for v in obj.values():
            r = find_detail(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_detail(v)
            if r:
                return r
    return None


def discover_build_id(http, sample_url):
    html = http.request("GET", sample_url, headers={**BASE_HEADERS, "accept": "text/html"}).text
    m = re.search(r'"buildId"\s*:\s*"([^"]+)"', html) or re.search(r"/_next/static/([^/\"]+)/_buildManifest", html)
    return m.group(1) if m else None


def next_data_url(build_id, species, slug):
    seg = "dogs" if species == "dog" else "cats"
    path = f"/_next/data/{build_id}/zh-tw/tw/{seg}/products/retail-products/{slug}.json"
    return SITE + path


def fetch_details_next(http, pages, refresh):
    from urllib.parse import unquote
    items = [(pid, sp, t) for pid, (sp, t) in pages.items() if t]
    first = items[0]
    seg = "dogs" if first[1] == "dog" else "cats"
    page_url = f"{SITE}/tw/{seg}/products/retail-products/{slug_of(first[2])}-{first[0]}"
    build_id = os.environ.get("RC_NEXT_BUILD_ID") or discover_build_id(http, page_url)
    if not build_id:
        raise SystemExit("找不到 Next.js buildId：請在 .env 設定 RC_NEXT_BUILD_ID（見 curl 裡的 x-deployment-id，例如 2.5.141）。")
    print(f"  buildId = {build_id}")
    found, missing = 0, []
    for i, (pid, sp, title_url) in enumerate(items, 1):
        out = RAW / "rc" / f"detail_{pid}.json"
        if out.exists() and not refresh:
            found += 1
            continue
        slug = f"{slug_of(title_url)}-{pid}"
        params = [("site", "tw"), ("language", "zh-tw"), ("path", "dogs" if sp == "dog" else "cats"),
                  ("path", "products"), ("path", "retail-products"), ("path", unquote(slug))]
        headers = {**BASE_HEADERS, "accept": "*/*", "x-nextjs-data": "1", "x-deployment-id": build_id}
        data = http.get_json(next_data_url(build_id, sp, slug), params=params, headers=headers)
        save_json(RAW / "rc" / f"next_{pid}.json", data)
        d = find_detail(data)
        if d and str(d.get("world_wide_main_item")) == pid:
            save_json(out, d)
            found += 1
            print(f"  詳情 {i}/{len(items)}：{pid}")
        else:
            missing.append(pid)
            print(f"  [找不到詳情物件] {pid}（原始 JSON 已存成 next_{pid}.json，請檢查結構）")
    print(f"Next.js 方案：取得 {found}/{len(items)} 項；缺 {len(missing)} 項")


def run(refresh=False, list_only=False, source=None):
    http = Http(delay=1.5, impersonate=True)
    pages = {}
    ids = fetch_list(http, need_key("RC_API_KEY"), pages)
    print(f"列表共 {len(ids)} 項產品")
    if list_only:
        return
    key = os.environ.get("RC_DETAIL_API_KEY", "")
    source = source or ("api" if key else "next")
    print(f"詳情來源：{source}")
    if source == "next":
        fetch_details_next(http, pages, refresh)
    else:
        fetch_details(http, key, ids, refresh)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument("--source", choices=["api", "next"],
                    help="詳情來源：api（需 RC_DETAIL_API_KEY，可能免）或 next（Next.js 頁面資料，免金鑰）；預設有金鑰用 api，否則用 next")
    a = ap.parse_args()
    run(a.refresh, a.list_only, a.source)
