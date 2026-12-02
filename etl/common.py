"""ETL 共用工具：資料目錄、資料庫連線、有禮貌的 HTTP 抓取。

環境變數：
  PETFEED_DATA_DIR  原始資料（快照）的根目錄（預設 app/data）
  DATABASE_URL      PostgreSQL 連線字串
"""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("PETFEED_DATA_DIR", APP_DIR / "data"))
RAW_DIR = DATA_DIR / "raw"
CURATED_DIR = APP_DIR / "data" / "curated"  # 人工整理的檔案固定跟著程式碼走

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:55432/petfeed"
)

USER_AGENT = "petfeed-course-project/1.0 (database course project; polite crawler)"
_last_request = 0.0


class Response:
    def __init__(self, body: bytes):
        self.content = body

    @property
    def text(self):
        return self.content.decode("utf-8-sig")

    def json(self):
        return json.loads(self.text)


def fetch(url, *, min_interval=1.0, timeout=60, retries=3):
    """GET 一個網址；兩次請求間至少間隔 min_interval 秒，失敗時指數退避重試。

    使用標準函式庫 urllib：它會原樣送出 URL。requests/urllib3 會把 %2b 正規化成
    %2B，而 Royal Canin 會再 301 轉回小寫，造成無限轉址。
    """
    global _last_request
    last_error = None
    for attempt in range(retries):
        wait = min_interval - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return Response(resp.read())
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                raise
            last_error = exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = exc
        time.sleep(2 ** attempt * 2)
    raise last_error


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def connect(**kwargs):
    import psycopg

    return psycopg.connect(DATABASE_URL, **kwargs)
