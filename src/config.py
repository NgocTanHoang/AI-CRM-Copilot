"""Configuration for the local TechViet CRM Copilot."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
ProviderName = Literal["openai", "gemini", "mock"]
TOKEN_PRICES: dict[str, tuple[float, float]] = {
    "gpt-5.4-mini": (0.75, 4.50),
    "gemini-3.5-flash-lite": (0.30, 2.50),
}


class Settings(BaseSettings):
    """Environment variables override values in the workspace .env file."""

    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    db_path: Path = ROOT / "data" / "crm.db"
    chroma_path: Path = ROOT / "data" / "chroma_db"
    knowledge_path: Path = ROOT / "data" / "knowledge"
    primary_provider: ProviderName = "mock"
    fallback_provider: ProviderName = "mock"
    openai_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-5.4-mini"
    gemini_model: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: float = Field(default=15, gt=0, le=120)
    openai_input_usd_per_million: float | None = Field(default=None, ge=0)
    openai_output_usd_per_million: float | None = Field(default=None, ge=0)
    gemini_input_usd_per_million: float | None = Field(default=None, ge=0)
    gemini_output_usd_per_million: float | None = Field(default=None, ge=0)

    def rate(self, provider: ProviderName, model: str) -> tuple[float, float] | None:
        """Return standard input/output rates in USD per million tokens."""
        if provider == "mock":
            return (0.0, 0.0)
        canonical = next(
            (name for name in TOKEN_PRICES if model == name or model.startswith(name + "-")),
            model,
        )
        default = TOKEN_PRICES.get(canonical)
        if provider == "openai":
            buy, sell = self.openai_input_usd_per_million, self.openai_output_usd_per_million
        else:
            buy, sell = self.gemini_input_usd_per_million, self.gemini_output_usd_per_million
        if default is None:
            return (buy, sell) if buy is not None and sell is not None else None
        return (default[0] if buy is None else buy, default[1] if sell is None else sell)
