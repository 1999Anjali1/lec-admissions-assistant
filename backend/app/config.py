"""Settings, read from environment variables (or a .env file)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Any OpenAI-compatible provider works. Defaults point at Google Gemini's free tier.
    #   Gemini: https://generativelanguage.googleapis.com/v1beta/openai/  model gemini-3.8-flash
    #   Groq:   https://api.groq.com/openai/v1                           model llama-3.3-70b-versatile
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str = ""
    llm_model: str = "gemini-3.8-flash"
    # Tried in order when the main model is busy (503), rate-limited (429) or unavailable (404).
    llm_fallback_models: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: float = 30.0

    # Embeddings for semantic search. Leave the key empty to use keyword search only.
    embed_base_url: str = ""          # empty = same as llm_base_url
    embed_api_key: str = ""           # empty = same as llm_api_key
    embed_model: str = "gemini-embedding-001"

    # SQLite for local development; PostgreSQL (with pgvector) in production.
    database_url: str = "sqlite:///./assistant.db"

    # Staff dashboard token. Must be set in production.
    admin_token: str = "change-me"

    max_message_chars: int = 1000
    max_history_messages: int = 16
    max_agent_steps: int = 6
    rate_limit_per_minute: int = 20

    @property
    def llm_models(self) -> list[str]:
        extra = [m.strip() for m in self.llm_fallback_models.split(",") if m.strip()]
        return [self.llm_model, *[m for m in extra if m != self.llm_model]]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def embeddings_enabled(self) -> bool:
        return bool(self.embed_api_key or self.llm_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
