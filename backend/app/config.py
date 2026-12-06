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

    # 選填：有設定時用 Claude 潤飾推薦原因文字；留空則使用模板（推薦結果不受影響）
    anthropic_api_key: str = ""

    # 現場展示併行控制用：>0 時，交易取得鎖後先暫停這麼多秒再提交（見 db.demo_pause）。正式環境請保持 0。
    demo_tx_delay: float = 0

    cors_origins: str = "http://localhost:5173,http://localhost:8080"


settings = Settings()
