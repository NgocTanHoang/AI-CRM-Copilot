from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.config import Config, ROOT
from app.main import create_app
from scripts.seed_db import seed


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    folder = tmp_path_factory.mktemp("backend")
    config = Config(_env_file=None, db_path=folder/"crm.db", qdrant_path=folder/"qdrant",
                    knowledge_path=folder/"knowledge", qdrant_url="", qdrant_collection="test_crm",
                    primary_provider="mock", demo_login=True)
    seed(config.db_path)
    with TestClient(create_app(config)) as client:
        index = client.app.state.index
        for file in (ROOT/"data/knowledge").glob("*.md"):
            index.index(file.name,file.read_bytes())
        yield client


def auth(client, role="admin"):
    reply = client.post("/api/auth/demo-login",json={"role":role})
    assert reply.status_code==200
    return {"Authorization":"Bearer "+reply.json()["access_token"]}
