"""PostgreSQL 連線池與交易邊界。

規則：service 層用 `with transaction() as conn:` 開交易；repository 只接收 conn、
不自行 commit。區塊正常結束即 COMMIT，丟出例外即 ROLLBACK。
"""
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

LOCK_TIMEOUT = "3s"  # 等鎖超過此時間即放棄（轉成 HTTP 409），避免請求卡住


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


def get_conn():
    """FastAPI dependency：單一請求一個交易（唯讀端點用）。"""
    with transaction() as conn:
        yield conn
