"""AI 助理的提案儲存（MongoDB 集合 assistant_proposals；測試用記憶體版）。

提案狀態：PENDING → CONFIRMING → CONFIRMED | FAILED；PENDING → CANCELLED | EXPIRED。
「確認」先用一次原子操作把 PENDING 改成 CONFIRMING（領取），領到的人才能寫入；
兩個分頁同時按確認，只有一個會成功，另一個得到 409。
PostgreSQL 與 MongoDB 無法放在同一個交易：寫入 PG 失敗時把提案標成 FAILED，不自動重試。
"""
import copy
import datetime as dt
import threading
import uuid

from ..errors import AppError, conflict, not_found
from .. import mongo

TTL = dt.timedelta(minutes=15)

PROPOSAL_EXPIRED = AppError(410, "PROPOSAL_EXPIRED", "這項提案已逾時，請重新說一次")


def not_pending():
    return conflict("PROPOSAL_NOT_PENDING", "這項提案已經處理過（已確認、已取消或已被新的提案取代）")


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _aware(value: dt.datetime | None) -> dt.datetime | None:
    """Mongo 讀回的時間沒有時區（UTC），統一補上。"""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value


def new_document(*, account_id: int, pet_id: int, pet_name: str, draft: dict, source_text: str,
                 model: str) -> dict:
    created = now()
    return {
        "_id": uuid.uuid4().hex, "account_id": account_id, "pet_id": pet_id, "pet_name": pet_name,
        **{k: draft[k] for k in ("op", "payload", "title", "quote", "changes", "warnings", "choices")},
        "source_text": source_text[:500], "status": "PENDING", "model": model,
        "created_at": created, "expires_at": created + TTL, "resolved_at": None, "error_code": None,
    }


class ProposalStore:
    """介面：兩個實作的行為必須一致（測試對兩者跑同一組案例）。"""

    def create(self, doc: dict) -> None: ...
    def get(self, proposal_id: str, account_id: int) -> dict: ...
    def claim(self, proposal_id: str, account_id: int) -> dict: ...
    def finish(self, proposal_id: str, status: str, error_code: str | None = None) -> None: ...
    def cancel(self, proposal_id: str, account_id: int) -> dict: ...
    def cancel_pending_for_pet(self, account_id: int, pet_id: int) -> int: ...

    def _explain(self, doc: dict | None) -> AppError:
        """領取或取消失敗時，依實際狀態決定回 404、410 或 409。"""
        if doc is None:
            return not_found("提案")
        if doc["status"] == "PENDING" and _aware(doc["expires_at"]) <= now():
            return PROPOSAL_EXPIRED
        if doc["status"] == "EXPIRED":
            return PROPOSAL_EXPIRED
        return not_pending()


class MemoryProposalStore(ProposalStore):
    def __init__(self):
        self._docs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def create(self, doc):
        with self._lock:
            self._docs[doc["_id"]] = copy.deepcopy(doc)

    def _find(self, proposal_id, account_id):
        doc = self._docs.get(proposal_id)
        return doc if doc is not None and doc["account_id"] == account_id else None

    def get(self, proposal_id, account_id):
        with self._lock:
            doc = self._find(proposal_id, account_id)
            if doc is None:
                raise not_found("提案")
            return copy.deepcopy(doc)

    def claim(self, proposal_id, account_id):
        with self._lock:
            doc = self._find(proposal_id, account_id)
            if doc is None or doc["status"] != "PENDING" or doc["expires_at"] <= now():
                raise self._explain(doc)
            doc["status"] = "CONFIRMING"
            return copy.deepcopy(doc)

    def finish(self, proposal_id, status, error_code=None):
        with self._lock:
            doc = self._docs[proposal_id]
            doc.update(status=status, error_code=error_code, resolved_at=now())

    def cancel(self, proposal_id, account_id):
        with self._lock:
            doc = self._find(proposal_id, account_id)
            if doc is None or doc["status"] != "PENDING":
                raise self._explain(doc)
            doc.update(status="CANCELLED", resolved_at=now())
            return copy.deepcopy(doc)

    def cancel_pending_for_pet(self, account_id, pet_id):
        with self._lock:
            hits = [d for d in self._docs.values()
                    if d["account_id"] == account_id and d["pet_id"] == pet_id and d["status"] == "PENDING"]
            for d in hits:
                d.update(status="CANCELLED", resolved_at=now())
            return len(hits)


class MongoProposalStore(ProposalStore):
    def __init__(self, collection):
        self.col = collection

    def create(self, doc):
        self.col.insert_one(doc)

    def get(self, proposal_id, account_id):
        doc = self.col.find_one({"_id": proposal_id, "account_id": account_id})
        if doc is None:
            raise not_found("提案")
        return doc

    def claim(self, proposal_id, account_id):
        from pymongo import ReturnDocument

        doc = self.col.find_one_and_update(
            {"_id": proposal_id, "account_id": account_id, "status": "PENDING", "expires_at": {"$gt": now()}},
            {"$set": {"status": "CONFIRMING"}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            raise self._explain(self.col.find_one({"_id": proposal_id, "account_id": account_id}))
        return doc

    def finish(self, proposal_id, status, error_code=None):
        self.col.update_one({"_id": proposal_id},
                            {"$set": {"status": status, "error_code": error_code, "resolved_at": now()}})

    def cancel(self, proposal_id, account_id):
        from pymongo import ReturnDocument

        doc = self.col.find_one_and_update(
            {"_id": proposal_id, "account_id": account_id, "status": "PENDING"},
            {"$set": {"status": "CANCELLED", "resolved_at": now()}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            raise self._explain(self.col.find_one({"_id": proposal_id, "account_id": account_id}))
        return doc

    def cancel_pending_for_pet(self, account_id, pet_id):
        return self.col.update_many(
            {"account_id": account_id, "pet_id": pet_id, "status": "PENDING"},
            {"$set": {"status": "CANCELLED", "resolved_at": now()}},
        ).modified_count


_override: ProposalStore | None = None


def use(store: ProposalStore | None) -> None:
    """測試用：指定要使用的儲存（None 表示恢復預設）。"""
    global _override
    _override = store


def current() -> ProposalStore | None:
    """目前的提案儲存；MongoDB 沒有設定時回傳 None（助理停用）。"""
    if _override is not None:
        return _override
    col = mongo.proposals()
    return MongoProposalStore(col) if col is not None else None


def public_view(doc: dict) -> dict:
    """給前端的提案物件：不含 payload、原文與帳號。"""
    return {
        "proposal_id": doc["_id"], "op": doc["op"], "pet_id": doc["pet_id"],
        "pet_name": doc.get("pet_name"), "title": doc["title"], "quote": doc["quote"],
        "changes": doc["changes"], "warnings": doc["warnings"], "choices": doc["choices"],
        "status": doc["status"], "expires_at": _aware(doc["expires_at"]).isoformat(),
    }
