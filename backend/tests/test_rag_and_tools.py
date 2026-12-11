from conftest import auth
from app.schemas import Lead
from app.services.crm_service import score
import pytest

@pytest.mark.parametrize("estimated,expected",[(0,80),(30_000_000,87),(100_000_000,95),(500_000_000,100)])
def test_score(estimated,expected):
    lead = Lead(contact_name="Nguyễn An",contact_info="an@example.test",company="Tech",
                need_summary="Mua laptop",estimated_value=estimated,has_clear_need=True,
                has_defined_budget=True,has_specific_timeline=True)
    total,tier,points = score(lead)
    assert total==expected and tier=="Hot" and sum(points.values())==total

def test_qdrant_files(client):
    h=auth(client,"ai_engineer")
    result=client.post("/api/knowledge/upload",headers=h,files={"file":("pin.txt","Chính sách hỗ trợ pin thay thế trong 12 tháng.".encode())})
    assert result.status_code==200
    found=client.post("/api/knowledge/playground",headers=h,json={"query":"pin thay thế","top_k":3}).json()
    assert any(item["source_file"]=="pin.txt" for item in found)
    assert client.get("/api/knowledge/documents/pin.txt/chunks",headers=h).json()[0]["chunk_index"]==0
    assert client.post("/api/knowledge/documents/pin.txt/reindex",headers=h).status_code==200
    assert client.delete("/api/knowledge/documents/pin.txt",headers=h).status_code==204
