"""共用設定與工具：路徑、.env 讀取、禮貌的 HTTP 客戶端、CSV/JSON 讀寫。"""
import csv
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
SEED = ROOT / "seed"


def load_env():
    """讀取 pipeline/.env（KEY=VALUE），不覆蓋已存在的環境變數。"""
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()


class StopCrawl(Exception):
    """對方回 403/429 時中止，不硬闖。"""


class Http:
    """限速 + 重試的 HTTP 客戶端。impersonate=True 時優先使用 curl_cffi（僅用於法國皇家官網，
    該站的 CDN 會因 TLS 指紋回 403；已取得法國皇家對官網公開資訊的同意）。"""

    def __init__(self, delay=2.0, impersonate=False):
        self.delay = delay
        self.last = 0.0
        self.extra = {}
        self.client = "requests"
        if impersonate:
            try:
                from curl_cffi import requests as r
                self.extra = {"impersonate": "chrome"}
                self.client = "curl_cffi"
            except Exception as e:
                import requests as r
                print(f"[提示] 無法載入 curl_cffi（{type(e).__name__}: {e}）。目前使用的 Python：{sys.executable}\n"
                      f"       請用同一個 Python 安裝：  {sys.executable} -m pip install curl_cffi")
        else:
            import requests as r
        self.s = r.Session()

    def request(self, method, url, **kw):
        last_err = None
        for attempt in range(3):
            wait = self.delay - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            try:
                self.last = time.time()
                resp = self.s.request(method, url, timeout=30, **self.extra, **kw)
            except Exception as e:  # 連線錯誤，退避重試
                last_err = e
                time.sleep(3 * (attempt + 1))
                continue
            if resp.status_code in (403, 429):
                raise StopCrawl(f"HTTP {resp.status_code} @ {url}（使用的客戶端：{self.client}）：對方拒絕或限流，已停止。"
                                f"法國皇家官網需要 curl_cffi 才不會被擋；其他情況請降低頻率或稍後再試。")
            if resp.status_code >= 500:
                last_err = RuntimeError(f"HTTP {resp.status_code}")
                time.sleep(3 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError(f"請求失敗：{url}（{last_err}）")

    def get_json(self, url, **kw):
        return self.request("GET", url, **kw).json()

    def post_json(self, url, **kw):
        return self.request("POST", url, **kw).json()


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_csv(path, rows, fields):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"  → {path.relative_to(ROOT)}（{len(rows)} 列）")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def need_key(name):
    v = os.environ.get(name)
    if not v:
        sys.exit(f"缺少 {name}：請複製 .env.example 為 .env，並從瀏覽器 DevTools（Network）取得網站前端使用的金鑰填入。")
    return v
