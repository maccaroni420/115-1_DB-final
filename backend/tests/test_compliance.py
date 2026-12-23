"""WP-CHECK：競賽規定的合規測試（SPEC_CHECK §3）。

已有測試涵蓋的項目不重寫，只在 docs/compliance/CHECKLIST.md 引用：
- 轉介獸醫不推薦飼料：test_api_recommendations.test_vet_referral_records_outcome_without_products、
  test_engine_db.test_i_vet_referral_gives_no_products
- 過敏原與沒有成分資料的產品排除：test_engine.test_g_allergy_filters；預算排除後回 NO_MATCH：
  test_api_recommendations.test_budget_excludes_over_budget_and_unpriced
- LLM 輸出的逐條把關（禁用詞、編造數字、漏份量、重試一次）：test_api_recommendations.test_llm_output_is_validated
- 管理者統計的權限與 A1 不開放：test_api_stats.test_stats_api_permissions_and_privacy
全部使用假的 LLM，不呼叫外部 API。
"""
import json
import re
from pathlib import Path

import pytest

from test_api_recommendations import ctx, make_pet, recommend  # noqa: F401（ctx 是 fixture）

LABELS_TS = Path(__file__).resolve().parents[2] / "frontend/src/lib/labels.ts"

# 不得送給 LLM 的身分欄位（鍵名）
IDENTITY_KEYS = {"account_id", "owner_id", "email", "phone", "tel", "password", "password_hash",
                 "account_name", "owner_name", "requested_by", "requested_by_name", "staff_name",
                 "pet_id", "shelter_id", "rec_id", "summary_id"}  # 內部編號也不送
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def walk(obj, path=""):
    """逐一產生 (路徑, 鍵, 值)。"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield path, k, v
            yield from walk(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")


def assert_no_identity(payload, *, names=()):
    for path, key, value in walk(payload):
        assert key not in IDENTITY_KEYS, f"送給 LLM 的資料含身分欄位 {path}.{key}"
        if isinstance(value, str):
            assert not EMAIL.search(value), f"送給 LLM 的資料含信箱格式 {path}.{key}={value}"
            for n in names:
                assert n not in value, f"送給 LLM 的資料含帳號名稱 {path}.{key}={value}"


@pytest.fixture
def capture_llm(monkeypatch):
    """開啟 LLM（假金鑰），記錄每次送出的 payload；回覆由 reply(name, payload) 決定。"""
    from app.config import settings
    from app.services import llm
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    calls = []

    def install(reply):
        def fake(system, payload, schema, *, name, **kw):
            calls.append({"name": name, "payload": payload})
            return reply(name, payload)
        monkeypatch.setattr(llm, "complete_json", fake)
        return calls
    return install


def ts_constant(name):
    """讀出 labels.ts 中 `export const NAME = "..." + "...";` 的字串。"""
    src = LABELS_TS.read_text(encoding="utf-8")
    m = re.search(rf"export const {name} =\s*((?:\"[^\"]*\"\s*\+?\s*)+);", src)
    assert m, f"labels.ts 找不到 {name}"
    return "".join(re.findall(r"\"([^\"]*)\"", m.group(1)))


# ---------------------------------------------------------------- 1. 免責聲明（C08）、4. 出處聲明（C11）

def test_frontend_disclaimer_and_attribution_match_backend():
    from app.services.catalog import ATTRIBUTION
    from app.services.recommendation import DISCLAIMER
    assert ts_constant("DISCLAIMER") == DISCLAIMER
    assert ts_constant("ATTRIBUTION") == ATTRIBUTION


def test_disclaimer_and_attribution_are_verbatim_in_every_individualized_response(client, ctx):
    from app.services.catalog import ATTRIBUTION
    from app.services.recommendation import DISCLAIMER
    pet_id, h = make_pet(client, ctx)
    first, second = recommend(client, pet_id, h), recommend(client, pet_id, h)
    for rec in (first, second):
        assert rec["disclaimer"] == DISCLAIMER and rec["attribution"] == ATTRIBUTION

    again = client.get(f"/api/recommendations/{first['rec_id']}", headers=h).json()
    assert again["disclaimer"] == DISCLAIMER and again["attribution"] == ATTRIBUTION

    cmp = client.get(f"/api/recommendations/compare?a={first['rec_id']}&b={second['rec_id']}", headers=h).json()
    assert cmp["a"]["disclaimer"] == DISCLAIMER and cmp["b"]["disclaimer"] == DISCLAIMER

    r = client.post("/api/summaries", headers=h, json={})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["disclaimer"] == DISCLAIMER and s["attribution"] == ATTRIBUTION
    again = client.get(f"/api/summaries/{s['summary_id']}", headers=h).json()
    assert again["disclaimer"] == DISCLAIMER and again["attribution"] == ATTRIBUTION

    product = client.get(f"/api/products/{ctx['基本成犬糧']}").json()
    assert product["attribution"] == ATTRIBUTION


# ---------------------------------------------------------------- 2. LLM 輸出把關：不合格就退回模板，推薦不中斷

@pytest.mark.parametrize("bad", ["forbidden", "invented_number", "missing_grams", "failure"])
def test_bad_llm_output_never_blocks_recommendation(client, ctx, capture_llm, bad):
    def reply(name, payload):
        if bad == "failure":
            return None              # llm.complete_json 遇到逾時、例外、格式錯誤時一律回 None（test_llm.py）
        text = {"forbidden": "每日 {g} 公克，可治療腸胃",
                "invented_number": "每日 {g} 公克，熱量 98765",
                "missing_grams": "很適合這隻狗"}[bad]
        return {"reasons": [text.format(g=i["daily_grams"]) for i in payload["items"]]}

    calls = capture_llm(reply)
    pet_id, h = make_pet(client, ctx)
    rec = recommend(client, pet_id, h)
    assert rec["outcome"] == "OK" and len(rec["items"]) == 3
    assert rec["model_version"] == "rules-v3"                       # 不是 rules-v3+llm
    assert all("每日約" in i["reason"] for i in rec["items"])       # 改用模板
    assert len(calls) == 2                                           # 重試一次後放棄


# ---------------------------------------------------------------- 3. 被過濾的產品特色不外洩（C09）

def test_filtered_benefit_never_leaves_the_server(client, ctx, capture_llm):
    pid = ctx["基本成犬糧"]
    allowed, denied = "幫助維持理想體態", "臨床實證可預防腎臟疾病"
    client.db.execute("DELETE FROM product_benefit WHERE product_id = %s", (pid,))
    client.db.execute("INSERT INTO product_benefit (product_id, seq_no, label, description) VALUES"
                      " (%s, 1, '體態', %s), (%s, 2, '保健', %s)", (pid, allowed, pid, denied))
    calls = capture_llm(lambda name, payload: {"reasons": [f"每日 {i['daily_grams']} 公克。" for i in payload["items"]]})

    product = client.get(f"/api/products/{pid}").json()
    texts = json.dumps(product["benefits"], ensure_ascii=False)
    assert allowed in texts and denied not in texts

    pet_id, h = make_pet(client, ctx)
    rec = recommend(client, pet_id, h)
    assert pid in [i["product_id"] for i in rec["items"]]
    assert denied not in json.dumps(rec, ensure_ascii=False)
    assert calls and all(denied not in json.dumps(c["payload"], ensure_ascii=False) for c in calls)


# ---------------------------------------------------------------- 5. 送給 LLM 的資料最小化（C05）

def test_recommendation_and_summary_payloads_carry_no_identity(client, ctx, capture_llm):
    def reply(name, payload):
        if name == "reasons":
            return {"reasons": [f"每日 {i['daily_grams']} 公克。" for i in payload["items"]]}
        return None                                                  # 總結：退回模板即可
    calls = capture_llm(reply)
    pet_id, h = make_pet(client, ctx)
    recommend(client, pet_id, h)
    assert client.post("/api/summaries", headers=h, json={}).status_code == 201
    kinds = {c["name"] for c in calls}
    assert {"reasons", "points"} <= kinds, kinds
    for c in calls:
        assert_no_identity(c["payload"], names=("rec-alice",))


def test_assistant_payload_carries_no_identity(client, ctx, capture_llm):
    from app.services import assistant_store
    assistant_store.use(assistant_store.MemoryProposalStore())
    try:
        calls = capture_llm(lambda name, payload: {"actions": [], "clarification": None, "unsupported": True})
        pet_id, h = make_pet(client, ctx)
        r = client.post("/api/assistant/messages", headers=h,
                        json={"text": "阿福今天 6.2 公斤", "pet_id": pet_id, "history": []})
        assert r.status_code == 200, r.text
    finally:
        assistant_store.use(None)
    assert calls, "助理沒有呼叫 LLM"
    for c in calls:
        assert_no_identity(c["payload"], names=("rec-alice",))
        assert "pet_id" not in json.dumps(c["payload"])               # 寵物以名稱呈現，不送內部編號
