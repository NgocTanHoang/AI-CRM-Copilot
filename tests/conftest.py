"""Isolated seeded databases and an offline FastAPI app."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from scripts.seed_db import seed
from src.config import ROOT, Settings
from src.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    config = Settings(
        _env_file=None, db_path=tmp_path / "crm.db", chroma_path=tmp_path / "chroma",
        knowledge_path=ROOT / "data" / "knowledge", primary_provider="mock", fallback_provider="mock",
        openai_api_key=SecretStr(""), gemini_api_key=SecretStr(""),
    )
    seed(config.db_path)
    return config


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
