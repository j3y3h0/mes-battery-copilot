import os
from pathlib import Path
from string import Template
from typing import Literal

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr

from copilot.llm.base import LLMClient
from copilot.llm.embedding import EmbeddingClient, FakeEmbeddingClient, OpenAICompatEmbeddingClient
from copilot.llm.fake import FakeLLMClient
from copilot.llm.openai_compat import OpenAICompatClient


class FakeProvider(BaseModel):
    kind: Literal["fake"]


class RemoteProvider(BaseModel):
    kind: Literal["openai_compat"]
    model: str = Field(min_length=1)
    api_key: SecretStr
    base_url: str = Field(min_length=1)
    timeout_s: float = 60
    tool_call_fallback: bool = False


class FakeEmbed(FakeProvider):
    dim: int = Field(gt=0)


class RemoteEmbed(RemoteProvider):
    dim: int = Field(gt=0)


class ProviderProfile(BaseModel):
    llm: FakeProvider | RemoteProvider
    embedding: FakeEmbed | RemoteEmbed


def load_profile(path: Path, name: str) -> ProviderProfile:
    profiles = yaml.safe_load(path.read_text(encoding="utf-8"))["profiles"]
    if name not in profiles:
        raise ValueError(f"알 수 없는 프로필: {name}")
    env = {**dotenv_values(".env"), **os.environ}
    values = {k: v for k, v in env.items() if v}
    selected = profiles[name]
    for section in selected.values():
        for key, value in section.items():
            if isinstance(value, str):
                try:
                    section[key] = Template(value).substitute(values)
                except KeyError as exc:
                    raise ValueError(f"환경변수 누락: {exc.args[0]}") from exc
    return ProviderProfile.model_validate(selected)


def build_llm_client(profile: ProviderProfile) -> LLMClient:
    p = profile.llm
    if isinstance(p, FakeProvider):
        return FakeLLMClient([])
    return OpenAICompatClient(
        p.base_url, p.api_key.get_secret_value(), p.model, p.timeout_s, p.tool_call_fallback
    )


def build_embedding_client(profile: ProviderProfile) -> EmbeddingClient:
    p = profile.embedding
    if isinstance(p, FakeEmbed):
        return FakeEmbeddingClient(p.dim)
    return OpenAICompatEmbeddingClient(p.base_url, p.api_key.get_secret_value(), p.model, p.dim, p.timeout_s)
