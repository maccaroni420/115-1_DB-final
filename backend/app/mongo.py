"""MongoDB：行為資料（events collection）與 AI 助理的提案（assistant_proposals）。

行為紀錄是輔助資料：寫入失敗只記 log，絕不影響主要請求。
一筆文件一個事件：
  { ts, account_id, role, session_id, type, payload }
"""
import datetime as dt
import logging

from pymongo import ASCENDING, DESCENDING, MongoClient

from .config import settings

log = logging.getLogger(__name__)

EVENT_TYPES = {"product_search", "product_view", "animal_search", "animal_view", "rec_item_click"}

_client = None


def events():
    """回傳 events collection；未設定 MONGO_URL 時回傳 None。"""
    global _client
    if not settings.mongo_url:
        return None
    if _client is None:
        _client = MongoClient(settings.mongo_url, serverSelectionTimeoutMS=1500)
    return _client[settings.mongo_db]["events"]


def proposals():
    """AI 助理的提案集合（assistant_proposals，見 services/assistant_store.py）；未設定 MONGO_URL 時回傳 None。"""
    col = events()
    return None if col is None else col.database["assistant_proposals"]


def ensure_indexes():
    col = events()
    if col is None:
        return
    try:
        col.create_index([("type", ASCENDING), ("ts", DESCENDING)])
        col.create_index([("payload.product_id", ASCENDING), ("ts", DESCENDING)])
        col.create_index([("account_id", ASCENDING), ("ts", DESCENDING)])
        props = proposals()
        props.create_index([("account_id", ASCENDING), ("pet_id", ASCENDING), ("status", ASCENDING),
                            ("created_at", DESCENDING)])
        props.create_index([("created_at", ASCENDING)], expireAfterSeconds=7 * 24 * 3600)  # 7 天後自動刪除
    except Exception as exc:  # Mongo 沒開也要能啟動
        log.warning("無法建立 MongoDB 索引：%s", exc)


def log_event(event_type: str, payload: dict, *, account=None, session_id=None):
    """寫入一筆行為事件（通常由 BackgroundTasks 在回應送出後呼叫）。"""
    col = events()
    if col is None:
        return
    try:
        col.insert_one({
            "ts": dt.datetime.now(dt.timezone.utc),
            "account_id": account["account_id"] if account else None,
            "role": account["role"] if account else "ANON",
            "session_id": session_id,
            "type": event_type,
            "payload": payload,
        })
    except Exception as exc:
        log.warning("行為事件寫入失敗（%s）：%s", event_type, exc)
