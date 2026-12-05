"""抓取政府「動物認領養」資料集（分頁）。輸出：data/raw/shelter/page_N.json、fetch_meta.json"""
import argparse
from datetime import datetime
from common import RAW, Http, save_json

URL = "https://data.moa.gov.tw/Service/OpenData/TransService.aspx"
UNIT = "QcbUEzN6E6DL"
PAGE = 1000


def run(max_pages=50):
    out = RAW / "shelter"
    http = Http(delay=1.0)
    started = datetime.now().isoformat(timespec="seconds")
    total, skip, n = 0, 0, 0
    error = None
    try:
        while n < max_pages:
            data = http.get_json(URL, params={"UnitId": UNIT, "$top": PAGE, "$skip": skip})
            if not data:
                break
            n += 1
            save_json(out / f"page_{n:03d}.json", data)
            total += len(data)
            print(f"  第 {n} 頁：{len(data)} 筆（累計 {total}）")
            if len(data) < PAGE:
                break
            skip += PAGE
    except Exception as e:
        error = str(e)
        print("[錯誤]", e)
    save_json(out / "fetch_meta.json", {
        "started_at": started,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "status": "FAILED" if error else "SUCCESS",
        "rows_fetched": total,
        "error_message": error,
    })


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-pages", type=int, default=50)
    run(ap.parse_args().max_pages)
