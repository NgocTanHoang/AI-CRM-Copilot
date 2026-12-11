"""Exercise local vector indexing, CRM queries and validated ticket writes."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from scripts.seed_db import seed
from src.config import Settings
from src.db.sqlite_client import connect
from src.schemas import TicketInput
from src.tools.create_crm_ticket import create_crm_ticket, list_tickets
from src.tools.query_crm_db import query_crm_db
from src.tools.search_policy import PolicySearch


def test_search_chroma_and_tfidf(settings: Settings) -> None:
    search = PolicySearch(settings.chroma_path, settings.knowledge_path)
    hits, backend = search.search("Phí khấu hao đổi trả bao nhiêu?")
    assert backend == "tfidf" and hits[0].source == "chinh_sach_doi_tra_hoan_tien.md"
    assert search.ingest() == search.ingest() == 10
    hits, backend = search.search("Phí khấu hao đổi trả bao nhiêu?")
    assert backend == "chromadb" and "15%" in hits[0].text and 0 < hits[0].score <= 1
    hits, _ = search.search("Bảo hành bao lâu?")
    assert hits[0].source == "chinh_sach_bao_hanh.md" and "12 tháng" in hits[0].text
    assert search.search("xyzzy quux frobnicator")[0] == []


def test_query_inventory(settings: Settings) -> None:
    result = query_crm_db(settings.db_path, "SELECT name, stock_qty FROM products WHERE sku = 'DT001'")
    assert result.columns == ["name", "stock_qty"]
    assert result.rows == [["iPhone 16 128GB", 28]]


def test_seed_idempotent(settings: Settings) -> None:
    seed(settings.db_path)
    with connect(settings.db_path, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM customers").fetchone()[0] == 15
        assert db.execute("SELECT count(*) FROM products").fetchone()[0] == 20
        assert db.execute("SELECT count(*) FROM orders").fetchone()[0] == 40


def test_ticket_validation_and_concurrent_codes(settings: Settings) -> None:
    data = dict(customer_name="Nguyễn Lan", customer_contact="lan@example.test",
                ticket_type="lead_sales", priority="high", lead_score=90,
                sentiment="positive", summary="Cần báo giá 20 máy.")
    for invalid in ({"lead_score": 101}, {"priority": "today"}, {"lead_score": "90"},
                    {"customer_contact": "không rõ"}, {"sentiment": "angry"}):
        with pytest.raises(ValidationError):
            TicketInput.model_validate({**data, **invalid})
    payload = TicketInput.model_validate(data)
    with ThreadPoolExecutor(max_workers=4) as pool:
        saved = list(pool.map(lambda _: create_crm_ticket(settings.db_path, payload), range(8)))
    assert len({row["ticket_code"] for row in saved}) == 8
    tickets = list_tickets(settings.db_path, 20)
    assert len(tickets) == 8 and tickets[0]["lead_score"] == 90
    assert tickets[-1]["ticket_code"].endswith("-001")
