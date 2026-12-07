from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./data.db"
    upload_dir: str = "./uploads"
    max_upload_mb: int = 50
    worker_threads: int = 4
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-5-5"
    ocr_dpi: int = 200
    ocr_lang: str = "eng"
    max_retries: int = 2
    api_key: str = ""  # if set, all requests need X-API-Key
    rate_limit_per_min: int = 120
    tolerance: float = 0.02  # absolute money tolerance for validation

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"}
