"""PostgreSQL 連線池與交易邊界。

規則：service 層用 `with transaction() as conn:` 開交易；repository 只接收 conn、
不自行 commit。區塊正常結束即 COMMIT，丟出例外即 ROLLBACK。
"""
import logging
import time
from contextlib import contextmanager

from psycopg import IsolationLevel
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

pool = ConnectionPool(
    settings.database_url,
    min_size=1,
    max_size=settings.db_pool_max,
    # 連線時區設為使用者所在時區：current_date、預設日期、月齡計算都以當地日期為準
    # （否則台灣凌晨 0–8 點時，UTC 的「今天」還是前一天）
    kwargs={"row_factory": dict_row, "options": f"-c timezone={settings.db_timezone}"},
    open=False,
)

log = logging.getLogger(__name__)

# 等鎖超過此時間即放棄（轉成 HTTP 409），避免請求卡住。
# 開了 DEMO_TX_DELAY 時一併放寬，讓後到的請求能等到前一筆提交後再判斷，而不是逾時。
LOCK_TIMEOUT = f"{int((3 + max(settings.demo_tx_delay, 0)) * 1000)}ms"


@contextmanager
def transaction(isolation: IsolationLevel | None = None):
    """取得連線並開一個交易。isolation 預設為 READ COMMITTED。"""
    with pool.connection() as conn:
        conn.isolation_level = isolation
        try:
            with conn.transaction():
                conn.execute(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'")
                yield conn
        finally:
            conn.isolation_level = None


def demo_pause(what: str):
    """現場展示用：設定 DEMO_TX_DELAY（秒）時，在「已取得鎖、尚未提交」的時間點暫停。

    兩個前端分頁幾乎同時操作同一筆資料時，先到的請求會在這裡握著鎖等幾秒，
    後到的請求就看得到「排隊等鎖 → 前一筆提交 → 發現狀態已改變 → 409」的過程。
    預設 0，正式環境與測試都不會暫停。
    """
    delay = settings.demo_tx_delay
    if delay > 0:
        log.warning("DEMO_TX_DELAY：%s 已取得鎖，暫停 %.1f 秒後提交", what, delay)
        time.sleep(delay)


def get_conn():
    """FastAPI dependency：單一請求一個交易（唯讀端點用）。"""
    with transaction() as conn:
        yield conn
