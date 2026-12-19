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
    metrics_enabled: bool = True
    llm_profile: str = "fake"
    providers_file: Path = Path("config/providers.yaml")
    database_url: str = "postgresql+psycopg://copilot:copilot@localhost:5432/copilot"
    chunk_strategy: ChunkStrategy = "heading"
    embed_dim: int = Field(default=1024, gt=0, le=2000)
    rerank_base_url: str = ""
    rerank_model: str = ""
    rerank_candidates: int = Field(default=20, ge=1)
    erp_url: str = ""
    erp_api_key: SecretStr = SecretStr("")
    mes_url: str = ""
    mes_read_token: SecretStr = SecretStr("")
    mes_mcp_enabled: bool = False
    mes_mcp_command: str = "dotnet"
    mes_mcp_args: list[str] = []
    jwt_issuer: str | None = Field(default=None, min_length=1)
    jwt_audience: str | None = Field(default=None, min_length=1)
    jwt_algorithms: list[Literal["HS256", "RS256"]] = Field(
        default_factory=lambda: ["HS256"], min_length=1, max_length=1
    )
    jwt_public_key_path: Path | None = None
    jwt_role_claim: str = Field(default="roles", min_length=1)
    jwt_role_map: dict[str, Literal["operator", "supervisor", "quality", "admin"]] = {}
    jwt_secret: SecretStr = SecretStr(DEV_JWT_SECRET)
    max_agent_steps: int = Field(default=6, gt=0)

    @property
    def external_auth(self) -> bool:
        return bool(
            self.jwt_issuer
            or self.jwt_audience
            or self.jwt_public_key_path
            or self.jwt_role_claim != "roles"
            or self.jwt_role_map
        )

    @model_validator(mode="after")
    def validate_production(self) -> Self:
        if (self.jwt_algorithms == ["RS256"]) != (self.jwt_public_key_path is not None):
            raise ValueError("RS256과 JWT 공개키 경로를 함께 지정하세요")
        if self.jwt_algorithms == ["HS256"] and (self.env == "prod" or self.external_auth):
            secret = self.jwt_secret.get_secret_value().strip()
            if secret in {"", DEV_JWT_SECRET} or len(secret) < 32:
                raise ValueError("운영 서명 키(32자 이상)를 지정하세요")
        if self.env == "prod" and not self.database_url.startswith("postgresql+psycopg://"):
            raise ValueError("운영 PostgreSQL URL을 지정하세요")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
