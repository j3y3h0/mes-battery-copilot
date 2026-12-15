from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

type ChunkStrategy = Literal["heading", "fixed", "table_split"]

DEV_JWT_SECRET = "development-only-secret-do-not-use-in-prod"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COPILOT_", env_file=".env", extra="ignore")
    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    llm_profile: str = "fake"
    providers_file: Path = Path("config/providers.yaml")
    database_url: str = "postgresql+psycopg://copilot:copilot@localhost:5432/copilot"
    chunk_strategy: ChunkStrategy = "heading"
    embed_dim: int = Field(default=1024, gt=0, le=2000)
    rerank_base_url: str = ""
    rerank_model: str = ""
    rerank_candidates: int = Field(default=20, ge=1)
    mes_mcp_enabled: bool = False
    mes_mcp_command: str = "dotnet"
    mes_mcp_args: list[str] = []
    jwt_secret: SecretStr = SecretStr(DEV_JWT_SECRET)
    max_agent_steps: int = Field(default=6, gt=0)

    @model_validator(mode="after")
    def validate_production(self) -> Self:
        if self.env == "prod":
            secret = self.jwt_secret.get_secret_value().strip()
            if secret in {"", DEV_JWT_SECRET} or len(secret) < 32:
                raise ValueError("운영 서명 키(32자 이상)를 지정하세요")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("운영 PostgreSQL URL을 지정하세요")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
