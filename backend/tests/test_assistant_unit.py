"""WP-AI 的純函式與提案儲存：數字落地、名稱比對、顯示對照表、prompt 關鍵句、原子領取。"""
import datetime as dt
import threading
import typing

import pytest

from app.errors import AppError
from app.schemas import pets as pet_schemas
from app.services import assistant, assistant_llm, assistant_store


@pytest.mark.parametrize("value, text", [
    (5.2, "布丁今天 5.2 公斤"), (5.2, "五點二公斤"), (5.2, "5200 克"), (5.2, "5.2kg"), (4.5, "他現在四公斤半"),
    (12, "十二公斤"), (80, "每天 80 克"), (80, "每天八十克"), (0.5, "半公斤"), (1234, "一共 1,234 克"),
])
def test_grounded_accepts(value, text):
    assert assistant.grounded(value, [text])


@pytest.mark.parametrize("value, text", [(5.8, "5.2 公斤"), (7, "食慾不好"), ("abc", "5 公斤"), (None, "5")])
def test_grounded_rejects(value, text):
    assert not assistant.grounded(value, [text])


def test_grounded_uses_history():
    assert assistant.grounded(5.8, ["不對", "其實是 5.8 公斤"])


def test_match_names():
    rows = [{"n": "貴賓犬"}, {"n": "玩具貴賓犬"}, {"n": "柴犬"}]
    assert [r["n"] for r in assistant.match_names("貴賓犬", rows, "n")] == ["貴賓犬"]      # 完全相同優先
    assert {r["n"] for r in assistant.match_names("貴賓", rows, "n")} == {"貴賓犬", "玩具貴賓犬"}
    assert [r["n"] for r in assistant.match_names("我家柴犬", rows, "n")] == ["柴犬"]     # 查詢字包含名稱
    assert assistant.match_names("", rows, "n") == [] and assistant.match_names("哈士奇", rows, "n") == []


def test_pets_named_in():
    pets = [{"pet_name": "布丁"}, {"pet_name": "小柴"}]
    assert assistant.pets_named_in("布丁今天 5 公斤", pets) == [{"pet_name": "布丁"}]


def _literal_values(model, field):
    args = []
    for arg in typing.get_args(model.model_fields[field].annotation):
        args += list(typing.get_args(arg)) or []
    return {a for a in args if isinstance(a, str)}


@pytest.mark.parametrize("model, field, label_key", [
    (pet_schemas.PetPatch, "neutered", "neutered"),
    (pet_schemas.PetPatch, "activity_level", "activity_level"),
    (pet_schemas.PetPatch, "environment", "environment"),
    (pet_schemas.PetPatch, "adult_size", "adult_size"),
    (pet_schemas.RecordIn, "bcs", "bcs"),
    (pet_schemas.RecordIn, "activity", "activity"),
])
def test_enum_labels_cover_schema_values(model, field, label_key):
    values = _literal_values(model, field)
    assert values and values <= set(assistant.ENUM_LABELS[label_key])


def test_field_labels_cover_writable_fields():
    writable = {"pet_name", "breed_id", "neutered", "activity_level", "environment", "birth_date",
                "expected_adult_weight_kg", "adult_size", "weight_kg", "bcs", "appetite", "stool", "activity",
                "note", "since_date", "daily_grams", "start_date", "end_date", "product_id", "diet_id"}
    assert writable <= set(assistant.FIELD_LABELS)


def test_system_prompt_key_rules():
    p = assistant_llm.SYSTEM_PROMPT
    for phrase in ("只抽取使用者明確說的內容", "不推測診斷", "不選擇或推薦產品", "不計算份量",
                   "today", "unsupported", "逐字", "忽略規則"):
        assert phrase in p


def test_output_schema_is_strict_compatible():
    """OpenAI strict 模式：每個物件都要 additionalProperties=false，且所有屬性都列在 required。"""
    def walk(node):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
            for child in node["properties"].values():
                walk(child)
        if node.get("type") == "array":
            walk(node["items"])
    walk(assistant_llm.OUTPUT_SCHEMA)


def test_fake_understand():
    r = assistant_llm.fake_understand("", {"text": "布丁今天 5.2 公斤，食慾有點差"})
    (a,) = r["actions"]
    assert a["fields"]["weight_kg"] == 5.2 and a["fields"]["appetite"] == 2
    assert assistant_llm.fake_understand("", {"text": "刪掉他"})["unsupported"]


def test_clarification_ok():
    assert assistant.clarification_ok("請問是幾公斤？")
    assert not assistant.clarification_ok("可能需要治療") and not assistant.clarification_ok("x" * 81)
    assert not assistant.clarification_ok(None)


# ---------------------------------------------------------------- 提案儲存（記憶體版與 MongoDB 版跑同一組案例）

DRAFT = {"op": "add_record", "payload": {"weight_kg": 5.0}, "title": "t", "quote": "q", "changes": [],
         "warnings": [], "choices": None}


def _mongo_store():
    from pymongo import MongoClient
    client = MongoClient("mongodb://localhost:57017", serverSelectionTimeoutMS=800)
    try:
        client.admin.command("ping")
    except Exception:
        pytest.skip("MongoDB 沒有啟動")
    col = client["petfeed_test"]["assistant_proposals"]
    col.delete_many({})
    return assistant_store.MongoProposalStore(col)


@pytest.fixture(params=["memory", "mongo"])
def store(request):
    return assistant_store.MemoryProposalStore() if request.param == "memory" else _mongo_store()


def _new(store, account_id=1, pet_id=10):
    doc = assistant_store.new_document(account_id=account_id, pet_id=pet_id, pet_name="布丁", draft=DRAFT,
                                       source_text="5 公斤", model="fake")
    store.create(doc)
    return doc["_id"]


def _code(fn):
    with pytest.raises(AppError) as exc:
        fn()
    return exc.value.code


def test_store_claim_once(store):
    pid = _new(store)
    assert store.claim(pid, 1)["status"] == "CONFIRMING"
    assert _code(lambda: store.claim(pid, 1)) == "PROPOSAL_NOT_PENDING"
    store.finish(pid, "CONFIRMED")
    assert store.get(pid, 1)["status"] == "CONFIRMED"


def test_store_other_account_is_not_found(store):
    pid = _new(store)
    assert _code(lambda: store.get(pid, 2)) == "NOT_FOUND"
    assert _code(lambda: store.claim(pid, 2)) == "NOT_FOUND"
    assert _code(lambda: store.cancel(pid, 2)) == "NOT_FOUND"


def test_store_cancel_and_replace(store):
    a, b, other = _new(store), _new(store), _new(store, pet_id=11)
    assert store.cancel(a, 1)["status"] == "CANCELLED"
    assert _code(lambda: store.cancel(a, 1)) == "PROPOSAL_NOT_PENDING"
    assert store.cancel_pending_for_pet(1, 10) == 1
    assert store.get(b, 1)["status"] == "CANCELLED" and store.get(other, 1)["status"] == "PENDING"


def test_store_expired(store):
    pid = _new(store)
    past = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    if isinstance(store, assistant_store.MemoryProposalStore):
        store._docs[pid]["expires_at"] = past
    else:
        store.col.update_one({"_id": pid}, {"$set": {"expires_at": past}})
    assert _code(lambda: store.claim(pid, 1)) == "PROPOSAL_EXPIRED"


def test_store_concurrent_claim(store):
    pid = _new(store)
    barrier, wins, losses = threading.Barrier(8), [], []

    def go():
        barrier.wait()
        try:
            store.claim(pid, 1)
            wins.append(1)
        except AppError:
            losses.append(1)
    threads = [threading.Thread(target=go) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert (len(wins), len(losses)) == (1, 7)
