"""環境設定。所有值都可用同名（大寫）環境變數或 .env 覆寫。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:55432/petfeed"
    db_pool_max: int = 10
    db_timezone: str = "Asia/Taipei"

    # 留空字串可停用行為紀錄（例如跑測試時）
    mongo_url: str = "mongodb://localhost:57017"
    mongo_db: str = "petfeed"

    jwt_secret: str = "dev-only-secret-change-me-in-production-0000"
    jwt_ttl_hours: int = 8

    # 選填：LLM 用來潤飾推薦原因與總結文字、以及 AI 助理理解使用者的話（見 services/llm.py）。
    # 沒有金鑰時推薦改用模板（結果完全相同），AI 助理不顯示。
    llm_provider: str = "openai"          # openai（含 OpenAI 相容平台）｜anthropic｜fake（僅開發用）
    llm_api_key: str = ""
    llm_base_url: str = ""                # 選填：OpenAI 相容平台的網址；留空用官方端點
    llm_model: str = ""                   # 留空依供應商用預設模型（services/llm.py 的 DEFAULT_MODELS）
    llm_reasoning_effort: str = "low"     # 只對 OpenAI 推理模型有效；非推理模型或相容平台不支援時請留空
    llm_timeout: float = 20.0
    # 舊設定：只填這個時沿用 Claude（anthropic）
    anthropic_api_key: str = ""

    # AI 助理（WP-AI）
    assistant_timeout: float = 20.0

    # 現場展示併行控制用：>0 時，交易取得鎖後先暫停這麼多秒再提交（見 db.demo_pause）。正式環境請保持 0。
    demo_tx_delay: float = 0

    cors_origins: str = "http://localhost:5173,http://localhost:8080"


settings = Settings()
