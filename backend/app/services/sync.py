"""政府「動物認領養」資料同步的後端入口。

實際的同步邏輯在 etl/gov_sync.py（CLI、排程、管理者手動同步共用同一份程式）。
同步可能需要數十秒，因此在背景執行緒進行；端點只等到「取得鎖並寫入 RUNNING 紀錄」
就回應，前端再輪詢同步紀錄。已有同步在執行時（advisory lock 取不到）回 409。
"""
import logging
import sys
import threading
from pathlib import Path

import psycopg

from ..config import settings
from ..errors import conflict

log = logging.getLogger(__name__)

_ETL_DIR = Path(__file__).resolve().parents[3] / "etl"
if str(_ETL_DIR) not in sys.path:
    sys.path.append(str(_ETL_DIR))

import gov_sync  # noqa: E402


def start(triggered_by=None, *, wait=10.0):
    """啟動一次同步，回傳 sync_id。triggered_by 為 None 表示排程自動執行。"""
    started = threading.Event()
    outcome = {}

    def worker():
        try:
            with psycopg.connect(settings.database_url, autocommit=True) as conn:
                gov_sync.run_sync(
                    conn, triggered_by=triggered_by,
                    on_started=lambda sync_id: (outcome.update(sync_id=sync_id), started.set()),
                )
        except gov_sync.SyncInProgress:
            outcome["busy"] = True
        except Exception as exc:  # 失敗已記錄在 SYNC_LOG，這裡只留 log
            log.warning("政府資料同步失敗：%s", exc)
            outcome.setdefault("error", str(exc))
        finally:
            started.set()

    threading.Thread(target=worker, name="gov-sync", daemon=True).start()
    started.wait(wait)
    if outcome.get("busy"):
        raise conflict("SYNC_IN_PROGRESS", "已有同步正在執行，請稍後再試")
    if "sync_id" not in outcome:
        raise conflict("SYNC_NOT_STARTED", "同步無法啟動：" + outcome.get("error", "逾時"))
    return outcome["sync_id"]
