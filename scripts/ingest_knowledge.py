"""Index Vietnamese policy documents into persistent ChromaDB."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import Settings
from src.tools.search_policy import PolicySearch

if __name__ == "__main__":
    settings = Settings()
    indexed = PolicySearch(settings.chroma_path, settings.knowledge_path).ingest()
    print(f"Ingest OK: {indexed} chunks -> {settings.chroma_path}")
