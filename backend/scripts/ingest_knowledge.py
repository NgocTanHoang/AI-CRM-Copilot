"""Build the configured Qdrant policy index."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Config
from app.services.document_parser import EXTENSIONS
from app.services.rag_service import PolicyIndex

if __name__ == "__main__":
    config = Config()
    index = PolicyIndex(config)
    try:
        count = sum(index.index(path.name, path.read_bytes()) for path in sorted(config.knowledge_path.iterdir())
                    if path.is_file() and path.suffix.lower() in EXTENSIONS)
        print(f"Indexed {count} chunks in Qdrant collection {config.qdrant_collection}")
    finally:
        index.close()
