from secrets import token_hex
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    DATABASE_URL: str = 'sqlite:///./voltvision.db'
    SECRET_KEY: str = Field(default_factory=lambda: token_hex(32))
    ALGORITHM: str = 'HS256'
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CURRENCY_CACHE_MINUTES: int = 60
    OLLAMA_URL: str = 'http://127.0.0.1:11434'
    OLLAMA_MODEL: str = 'qwen2.5-coder:1.5b'
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

settings = Settings()
