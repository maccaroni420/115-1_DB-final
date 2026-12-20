"""LLM 呼叫的唯一出入口：送出 system＋JSON 輸入，要求模型照 JSON Schema 回覆。

* 支援兩種供應商，由設定 LLM_PROVIDER 切換：
  - ``openai``（預設）：OpenAI Chat Completions 的 structured outputs；填 LLM_BASE_URL 可接其他
    OpenAI 相容平台。
  - ``anthropic``：Claude Messages API 的 ``output_config.format``。
  - ``fake``：只供開發與畫面展示，不連網路（見 ``fake_complete``）。正式環境不要使用。
* **任何問題一律回傳 None**（沒有金鑰、套件沒裝、逾時、HTTP 錯誤、回應被截斷、JSON 不合格），
  呼叫端據此改用模板或固定訊息，主要功能不會因為 LLM 失敗而中斷。
* 這裡只負責「呼叫與解析」；輸出內容是否可信，由各呼叫端的程式驗證決定。
"""
import json
import logging
from collections.abc import Callable

from ..config import settings

log = logging.getLogger(__name__)

DEFAULT_MODELS = {"openai": "gpt-5-mini", "anthropic": "claude-haiku-5-5", "fake": "fake"}

# 開發用假模型：由呼叫端（例如助理）註冊「schema 名稱 → 產生回覆的函式」
_FAKE_HANDLERS: dict[str, Callable[[str, dict], dict | None]] = {}


def provider() -> str:
    """實際使用的供應商。只填了舊設定 ANTHROPIC_API_KEY 時沿用 anthropic。"""
    if not settings.llm_api_key and settings.anthropic_api_key:
        return "anthropic"
    return settings.llm_provider.strip().lower() or "openai"


def api_key() -> str:
    return settings.llm_api_key or (settings.anthropic_api_key if provider() == "anthropic" else "")


def model() -> str:
    return settings.llm_model.strip() or DEFAULT_MODELS.get(provider(), "")


def enabled() -> bool:
    """是否有可用的 LLM（有金鑰，或開發用的 fake）。"""
    if provider() == "fake":
        return True
    return provider() in ("openai", "anthropic") and bool(api_key())


def register_fake(schema_name: str, handler: Callable[[str, dict], dict | None]) -> None:
    _FAKE_HANDLERS[schema_name] = handler


def complete_json(system: str, payload: dict, schema: dict, *, name: str,
                  timeout: float | None = None, max_tokens: int = 2000) -> dict | None:
    """呼叫一次 LLM，回傳符合 schema 的 dict；任何問題都回傳 None。

    name：schema 的名稱（英數與底線），OpenAI 需要，也用來選擇 fake 的回覆函式。
    """
    if not enabled():
        return None
    timeout = timeout or settings.llm_timeout
    user = json.dumps(payload, ensure_ascii=False, default=str)
    try:
        match provider():
            case "openai":
                text = _openai(system, user, schema, name, timeout, max_tokens)
            case "anthropic":
                text = _anthropic(system, user, schema, timeout, max_tokens)
            case "fake":
                handler = _FAKE_HANDLERS.get(name)
                return handler(system, payload) if handler else None
            case other:
                log.warning("未知的 LLM_PROVIDER：%s", other)
                return None
    except Exception as exc:  # noqa: BLE001 — SDK 的例外型別眾多，任何失敗都要降級
        log.warning("LLM 呼叫失敗（%s）：%s: %s", provider(), type(exc).__name__, exc)
        return None
    if text is None:
        return None
    try:
        data = json.loads(text)
    except ValueError as exc:
        log.warning("LLM 回應不是 JSON：%s", exc)
        return None
    if not isinstance(data, dict):
        log.warning("LLM 回應不是 JSON 物件")
        return None
    return data


def _openai(system, user, schema, name, timeout, max_tokens) -> str | None:
    import openai

    client = openai.OpenAI(api_key=api_key(), base_url=settings.llm_base_url or None,
                           timeout=timeout, max_retries=0)
    extra = {}
    if settings.llm_reasoning_effort:
        extra["reasoning_effort"] = settings.llm_reasoning_effort
    response = client.chat.completions.create(
        model=model(),
        max_completion_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_schema",
                         "json_schema": {"name": name, "schema": schema, "strict": True}},
        **extra,
    )
    choice = response.choices[0]
    if choice.finish_reason != "stop":
        log.warning("LLM 未正常結束：%s", choice.finish_reason)
        return None
    if getattr(choice.message, "refusal", None):
        log.warning("LLM 拒絕回答：%s", choice.message.refusal)
        return None
    return choice.message.content


def _anthropic(system, user, schema, timeout, max_tokens) -> str | None:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key(), base_url=settings.llm_base_url or None,
                                 timeout=timeout, max_retries=0)
    response = client.messages.create(
        model=model(),
        max_tokens=max_tokens,
        system=system,
        output_config={"format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": user}],
    )
    if response.stop_reason != "end_turn":
        log.warning("LLM 未正常結束：%s", response.stop_reason)
        return None
    return next((b.text for b in response.content if b.type == "text"), None)
