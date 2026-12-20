"""services/llm.py：供應商切換、兩種 SDK 的呼叫參數、任何失敗都回傳 None；數字正規化。

不連網路：用假的 openai／anthropic 模組取代 SDK。
"""
import json
import sys
import types

import pytest

from app.config import settings
from app.services import llm
from app.services.reason_writer import canonical_number, numbers_in, passes_checks

SCHEMA = {"type": "object", "properties": {"reasons": {"type": "array", "items": {"type": "string"}}},
          "required": ["reasons"], "additionalProperties": False}


@pytest.fixture
def cfg(monkeypatch):
    def set_(**kw):
        defaults = {"llm_provider": "openai", "llm_api_key": "", "anthropic_api_key": "", "llm_model": "",
                    "llm_base_url": "", "llm_reasoning_effort": "low"}
        for k, v in (defaults | kw).items():
            monkeypatch.setattr(settings, k, v)
    return set_


def fake_openai(monkeypatch, content='{"reasons": ["a"]}', finish="stop", refusal=None, error=None):
    calls = []

    class Client:
        def __init__(self, **kw):
            calls.append({"init": kw})

            def create(**kw2):
                calls[-1]["create"] = kw2
                if error:
                    raise error
                msg = types.SimpleNamespace(content=content, refusal=refusal)
                return types.SimpleNamespace(choices=[types.SimpleNamespace(finish_reason=finish, message=msg)])
            self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=Client))
    return calls


def fake_anthropic(monkeypatch, text='{"reasons": ["a"]}', stop="end_turn"):
    calls = []

    class Client:
        def __init__(self, **kw):
            calls.append({"init": kw})

            def create(**kw2):
                calls[-1]["create"] = kw2
                return types.SimpleNamespace(stop_reason=stop, content=[types.SimpleNamespace(type="text", text=text)])
            self.messages = types.SimpleNamespace(create=create)
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=Client))
    return calls


def call():
    return llm.complete_json("sys", {"x": 1}, SCHEMA, name="reasons", timeout=5)


def test_disabled_without_key(cfg, monkeypatch):
    cfg()
    calls = fake_openai(monkeypatch)
    assert not llm.enabled() and call() is None and calls == []


def test_openai_request_shape(cfg, monkeypatch):
    cfg(llm_api_key="k", llm_base_url="https://example.test/v1")
    calls = fake_openai(monkeypatch)
    assert llm.provider() == "openai" and call() == {"reasons": ["a"]}
    init, create = calls[0]["init"], calls[0]["create"]
    assert init["max_retries"] == 0 and init["timeout"] == 5 and init["base_url"] == "https://example.test/v1"
    assert create["model"] == llm.DEFAULT_MODELS["openai"]
    assert create["response_format"]["type"] == "json_schema"
    assert create["response_format"]["json_schema"] == {"name": "reasons", "schema": SCHEMA, "strict": True}
    assert create["messages"][0] == {"role": "system", "content": "sys"}
    assert json.loads(create["messages"][1]["content"]) == {"x": 1}
    assert create["reasoning_effort"] == "low"


def test_openai_options(cfg, monkeypatch):
    cfg(llm_api_key="k", llm_model="my-model", llm_reasoning_effort="")
    calls = fake_openai(monkeypatch)
    call()
    assert calls[0]["create"]["model"] == "my-model" and "reasoning_effort" not in calls[0]["create"]
    assert calls[0]["init"]["base_url"] is None


@pytest.mark.parametrize("kw", [
    {"finish": "length"}, {"refusal": "no"}, {"content": "not json"}, {"content": "[1, 2]"},
    {"error": RuntimeError("timeout")},
])
def test_openai_failures_return_none(cfg, monkeypatch, kw):
    cfg(llm_api_key="k")
    fake_openai(monkeypatch, **kw)
    assert call() is None


def test_anthropic_request_shape(cfg, monkeypatch):
    cfg(llm_provider="anthropic", llm_api_key="k")
    calls = fake_anthropic(monkeypatch)
    assert call() == {"reasons": ["a"]}
    create = calls[0]["create"]
    assert create["model"] == llm.DEFAULT_MODELS["anthropic"] and calls[0]["init"]["max_retries"] == 0
    assert create["output_config"] == {"format": {"type": "json_schema", "schema": SCHEMA}}
    assert create["system"] == "sys"


def test_legacy_anthropic_key_selects_anthropic(cfg, monkeypatch):
    cfg(anthropic_api_key="old-key")
    calls = fake_anthropic(monkeypatch)
    assert llm.provider() == "anthropic" and llm.enabled()
    call()
    assert calls[0]["init"]["api_key"] == "old-key"


def test_anthropic_truncated_returns_none(cfg, monkeypatch):
    cfg(llm_provider="anthropic", llm_api_key="k")
    fake_anthropic(monkeypatch, stop="max_tokens")
    assert call() is None


def test_missing_sdk_returns_none(cfg, monkeypatch):
    cfg(llm_api_key="k")
    monkeypatch.setitem(sys.modules, "openai", None)  # import openai -> ImportError
    assert call() is None


def test_fake_provider_uses_registered_handler(cfg, monkeypatch):
    cfg(llm_provider="fake")
    monkeypatch.setattr(llm, "_FAKE_HANDLERS", {"reasons": lambda system, payload: {"reasons": [str(payload["x"])]}})
    assert llm.enabled() and call() == {"reasons": ["1"]}
    assert llm.complete_json("s", {}, SCHEMA, name="other") is None


@pytest.mark.parametrize("token, expected", [
    ("5", "5"), ("5.0", "5"), ("05.00", "5"), ("0.50", "0.5"), ("110", "110"), ("100", "100"), ("3.25", "3.25"),
])
def test_canonical_number(token, expected):
    assert canonical_number(token) == expected


def test_numbers_in_handles_thousands_and_decimals():
    assert numbers_in("每月約 1,234 元，以 5.0 公斤計") == {"1234", "5"}


def test_must_include_matches_whole_numbers():
    allowed = json.dumps({"daily_grams": 85, "other": 185})
    assert passes_checks("每日約 85 公克", allowed, ["85"])
    assert not passes_checks("每日約 185 公克", allowed, ["85"])   # 以前 "85" in "185" 會誤判通過
