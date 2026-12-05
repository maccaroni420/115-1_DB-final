"""依序執行：抓取 → 清洗 → 價格比對。
  python3 run_all.py                 全部（會連網）
  python3 run_all.py --skip-fetch    只重跑清洗與比對（使用 data/raw 內既有的原始檔）
  python3 run_all.py --only shelter  只跑 shelter / rc / prices 其中之一
"""
import argparse
import clean_rc
import clean_shelter
import fetch_pchome
import fetch_rc
import fetch_shelter
import match_prices


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--only", choices=["shelter", "rc", "prices"])
    ap.add_argument("--source", choices=["api", "next"], help="RC 詳情來源（預設：有 RC_DETAIL_API_KEY 用 api，否則 next）")
    ap.add_argument("--by-code", action="store_true", help="PChome 依官網型號逐一查詢（會多發約 100 次請求）")
    a = ap.parse_args()
    if a.only in (None, "shelter"):
        print("== 收容所動物 ==")
        if not a.skip_fetch:
            fetch_shelter.run()
        clean_shelter.run()
    if a.only in (None, "rc"):
        print("== 法國皇家官網產品 ==")
        if not a.skip_fetch:
            fetch_rc.run(source=a.source)
        clean_rc.run()
    if a.only in (None, "prices"):
        print("== PChome 價格 ==")
        if not a.skip_fetch:
            fetch_pchome.run(by_code=a.by_code)
        match_prices.run()


if __name__ == "__main__":
    main()
