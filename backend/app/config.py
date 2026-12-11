"""Local settings and OpenAI-compatible provider configuration."""
import os
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = {
    "openrouter": ("OPENROUTER", "https://openrouter.ai/api/v1", "google/gemma-4-26b-a4b-it:free"),
    "openrouter_secondary": ("OPENROUTER", "https://openrouter.ai/api/v1", "google/gemma-4-31b-it:free"),
    "groq": ("GROQ", "https://api.groq.com/openai/v1", "qwen/qwen-3.8-27b"),
    "cerebras": ("CEREBRAS", "https://api.cerebras.ai/v1", "qwen-3.8-27b"),
    "nvidia": ("NVIDIA_NIM", "https://integrate.api.nvidia.com/v1", "qwen/qwen3-27b"),
    "openai": ("OPENAI", "https://api.openai.com/v1", "gpt-5.4-mini"),
    "gemini": ("GEMINI", "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.5-flash-lite"),
}
PRICES = {"gpt-5.4-mini": (0.75, 4.50), "gemini-3.5-flash-lite": (0.30, 2.50)}


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8-sig", extra="ignore")
    db_path: Path = ROOT / "data/crm.db"
    knowledge_path: Path = ROOT / "data/knowledge"
    qdrant_path: Path = ROOT / "data/qdrant"
    qdrant_url: str = ""
    qdrant_api_key: SecretStr = SecretStr("")
    qdrant_collection: str = "techviet_crm_policy"
    jwt_secret: SecretStr = SecretStr("")
    demo_login: bool = True
    primary_provider: str = "mock"
    llm_provider_chain: str = "openrouter,openrouter_secondary,cerebras,groq,nvidia,mock"
    llm_ttft_timeout_seconds: float = Field(default=12, gt=0, le=120)
    mock_stream_delay_seconds: float = Field(default=0.02, ge=0, le=1)
    openrouter_reasoning_effort: str = "none"

    def provider(self, name: str) -> tuple[str, str, list[str]]:
        prefix, default_url, model = PROVIDERS[name]
        values = {**dotenv_values(ROOT / ".env", encoding="utf-8-sig"), **os.environ}
        setting = {"openrouter": "OPENROUTER_MODEL_PRIMARY", "openrouter_secondary": "OPENROUTER_MODEL_SECONDARY"}.get(name, prefix + "_MODEL")
        key = values.get(prefix + "_API_KEY") or (values.get("NVIDIA_API_KEY") if name == "nvidia" else "")
        models = dict.fromkeys([values.get(setting) or model, *(values.get(prefix + "_FALLBACK_MODELS") or "").split(",")])
        return key or "", values.get(prefix + "_BASE_URL") or default_url, [m.strip() for m in models if m.strip()]


class Runtime(BaseModel):
    model_config = ConfigDict(extra="forbid")
    default_provider: str = "mock"
    temperature: float = Field(default=0.2, ge=0, le=2)
    rag_top_k: int = Field(default=4, ge=1, le=10)
    max_output_tokens: int = Field(default=2048, ge=128, le=8192)
    auto_fallback: bool = True
    confirm_write: bool = True
