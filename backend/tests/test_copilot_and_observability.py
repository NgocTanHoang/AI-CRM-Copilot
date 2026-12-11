from conftest import auth
import json


def test_single_action_stops_after_the_first_route(client):
    admin = auth(client)
    result = chat(client, admin, "Tra tồn kho SKU TV-001", provider_override="mock")
    trace = result["tool_trace"]
    assert [attempt["stage"] for attempt in trace["attempts"]] == ["route", "sql", "synthesize"]
    assert result["sql_table"]["execution_ms"] >= 0
    assert result["sql_table"]["sql_generation_ms"] >= 0


def test_stream_emits_data_before_answer_and_persists_ttft(client, monkeypatch):
    monkeypatch.setattr(client.app.state.config, "mock_stream_delay_seconds", 0.0)
    headers = auth(client)
    with client.stream("POST", "/api/copilot/chat/stream", headers=headers,
                       json={"message":"Liệt kê các sản phẩm laptop", "provider_override":"mock"}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["x-accel-buffering"] == "no"
        events = []
        for block in response.read().decode().strip().split("\n\n"):
            event, data = block.splitlines()
            events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    names = [name for name, _ in events]
    assert events[0][1]["stage"] == "routing"
    assert names.index("data") < names.index("delta")
    table = next(data["sql_table"] for name, data in events if name == "data")
    assert table["row_count"] == 6
    assert "LOWER(category) = LOWER('Laptop')" in table["sql"]
    assert "status" not in table["sql"]
    event, result = events[-1]
    assert event == "done"
    assert result["answer"] == "".join(data["text"] for name, data in events if name == "delta").strip()
    metrics = result["metrics"]
    assert result["message_id"] == result["id"]
    assert 0 <= metrics["ttft_ms"] <= metrics["latency_ms"]
    history = client.get(f"/api/copilot/conversations/{result['conversation_id']}", headers=headers).json()
    assert history["messages"][-1]["metadata"]["metrics"] == metrics


def test_policy_answer_keeps_sources_out_of_the_body(client):
    result = chat(client, auth(client), "Phí khấu hao khi đổi trả?", provider_override="mock")
    assert result["citations"]
    assert all(citation["source_file"] not in result["answer"] for citation in result["citations"])

def chat(client,headers,message,**fields):
    response=client.post("/api/copilot/chat",headers=headers,json={"message":message,**fields})
    assert response.status_code==200,response.text
    return response.json()

def test_warranty_three_steps_confirmation_and_owner(client):
    import re
    admin=auth(client)
    prompt="Kiểm tra đơn hàng DH001 còn bảo hành không, nếu còn hãy tạo yêu cầu sửa chữa màn hình."
    result=chat(client,admin,prompt)
    assert [r["tool"] for r in result["tool_trace"]["steps"]]==["query_crm_db","search_policy","create_crm_ticket"]
    assert result["citations"]
    pending = result["pending_action"]
    assert pending["arguments"]["customer_id"] == 1
    assert pending["arguments"]["subject"] != prompt
    assert "DH001" in pending["arguments"]["subject"]
    assert pending["preview_fields"] and any(f["label"] == "Tiêu đề" for f in pending["preview_fields"])
    action={"action_id":pending["action_id"],"confirmed":True}
    support=auth(client,"support")
    assert client.post("/api/copilot/confirm-action",headers=support,json=action).status_code==404
    confirmation=client.post("/api/copilot/confirm-action",headers=admin,json=action)
    ticket_res = confirmation.json()["result"]
    assert re.fullmatch(r"TK-\d{3,}", ticket_res["ticket_code"])
    detail = client.get(f"/api/crm/tickets/{ticket_res['id']}", headers=admin).json()
    assert detail["customer"]["id"] == 1 and detail["customer"]["full_name"]
    assert client.post("/api/copilot/confirm-action",headers=admin,json=action).status_code==404
    assert client.get(f"/api/copilot/conversations/{result['conversation_id']}",headers=support).status_code==404

def test_runtime_feedback_and_role(client):
    admin=auth(client)
    sales=auth(client,"sales")
    message="Tôi là Nguyễn An, an@example.test, cần mua laptop, ngân sách 100 triệu tháng 12."
    denied=chat(client,auth(client,"support"),message)
    assert not denied["pending_action"]
    update={"default_provider":"mock","temperature":0.1,"rag_top_k":1,
            "max_output_tokens":256,"auto_fallback":True,"confirm_write":False}
    reply=client.put("/api/settings",headers=admin,json=update)
    assert reply.status_code==200
    assert client.get("/api/settings",headers=admin).json()["rag_top_k"]==1
    lead=chat(client,sales,message)
    assert lead["pending_action"] is None and "Lead #" in lead["answer"]
    payload={"log_id":lead["log_id"],"user_feedback":-1,"feedback_note":"Kiểm tra"}
    assert client.post("/api/monitoring/feedback",headers=sales,json=payload).status_code==200
    engineer=auth(client,"ai_engineer")
    assert client.post("/api/monitoring/evaluate",headers=engineer,json={
        "log_id":lead["log_id"],"hallucination_label":"grounded","feedback_note":"Đã đối chiếu"}).status_code==200
    row=client.get(f"/api/monitoring/logs/{lead['log_id']}",headers=engineer).json()
    assert row["user_feedback"]==-1 and row["hallucination_label"]=="grounded"
    assert row["feedback_note"]=="Kiểm tra" and row["evaluation_note"]=="Đã đối chiếu"
    assert client.get("/api/monitoring/overview",headers=engineer).json()["total_requests"]>=30


def test_hybrid_intent_guardrails():
    from app.config import Runtime
    from app.llm.gateway import Usage
    from app.services.intent import classify

    class FailGateway:
        def run(self, *args, **kwargs):
            raise AssertionError("Guardrail should route without calling LLM")

    class PolicyGateway:
        def run(self, *args, **kwargs):
            return {"intent": "policy_rag", "confidence": 0.95, "reasoning": "Policy"}

    runtime = Runtime(default_provider="openrouter")
    assert classify(FailGateway(), "Máy bị sọc màn hình, rất bức xúc chưa có kỹ thuật liên hệ", [], runtime, Usage(), None, warranty=False) == "create_ticket"
    assert classify(FailGateway(), "Công ty tôi cần mua 25 chiếc laptop, gửi báo giá với ngân sách 500 triệu", [], runtime, Usage(), None, warranty=False) == "create_lead"
    assert classify(PolicyGateway(), "Chính sách bảo hành khi máy bị hỏng màn hình như thế nào?", [], runtime, Usage(), None, warranty=False) == "policy_rag"
    assert classify(FailGateway(), "Đơn hàng doanh nghiệp trị giá 300 triệu mua laptop thì được chiết khấu bao nhiêu phần trăm và hạn mức công nợ thế nào?", [], runtime, Usage(), None, warranty=False) == "policy_rag"


def test_discount_and_credit_policy_routes_to_search_policy(client):
    admin = auth(client)
    result = chat(
        client,
        admin,
        "Đơn hàng doanh nghiệp trị giá 300 triệu mua laptop thì được chiết khấu bao nhiêu phần trăm và hạn mức công nợ thế nào?",
        provider_override="mock",
    )
    tools = [step["tool"] for step in result["tool_trace"]["steps"]]
    assert tools == ["search_policy"]
    assert result["sql_table"] is None
    assert result["citations"]


def test_mock_inventory_sort_ascending(client):
    admin = auth(client)
    result = chat(client, admin, "Kiểm tra tồn kho các sản phẩm từ ít đến nhiều", provider_override="mock")
    assert "ORDER BY stock_qty ASC" in result["sql_table"]["sql"]


def test_warranty_stream_emits_pending_action_before_done(client, monkeypatch):
    monkeypatch.setattr(client.app.state.config, "mock_stream_delay_seconds", 0.0)
    admin = auth(client)
    with client.stream(
        "POST",
        "/api/copilot/chat/stream",
        headers=admin,
        json={"message": "Kiểm tra đơn hàng DH001 còn bảo hành không, nếu còn hãy tạo yêu cầu sửa chữa màn hình.", "provider_override": "mock"},
    ) as response:
        assert response.status_code == 200
        events = []
        for block in response.read().decode().strip().split("\n\n"):
            event, data = block.splitlines()
            events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    data_events = [data for name, data in events if name == "data"]
    assert any("pending_action" in data and data["pending_action"]["tool"] == "create_crm_ticket" for data in data_events)
    assert events[-1][0] == "done"
    assert events[-1][1]["pending_action"]["tool"] == "create_crm_ticket"


def test_extract_lead_contact_patterns():
    from app.services.crm_service import extract_lead_contact

    assert extract_lead_contact("Tôi là Nguyễn An, an@example.test, cần mua laptop") == ("Nguyễn An", "an@example.test")
    assert extract_lead_contact("khách hàng tên là Nguyễn Văn B, sđt 03444444444") == ("Nguyễn Văn B", "03444444444")
    assert extract_lead_contact("tên khách hàng: Lê Minh số điện thoại 0901234567") == ("Lê Minh", "0901234567")
    assert extract_lead_contact("khách hàng: Phạm Hoa email hoa@tech.vn") == ("Phạm Hoa", "hoa@tech.vn")


def test_multi_step_inventory_lead_flow(client):
    admin = auth(client)
    settings = client.get("/api/settings", headers=admin).json()
    settings.pop("providers", None)
    settings["confirm_write"] = True
    client.put("/api/settings", headers=admin, json=settings)
    result = chat(
        client,
        admin,
        "Kiểm tra sản phẩm màn hình còn không, nếu còn thì lên đơn cho tôi, khách hàng tên là Nguyễn Văn B, sđt 03444444444",
        provider_override="mock",
    )
    tools = [step["tool"] for step in result["tool_trace"]["steps"]]
    assert tools == ["query_crm_db", "create_lead"]
    assert result["sql_table"]["row_count"] >= 1
    pending = result["pending_action"]
    assert pending["tool"] == "create_lead"
    assert pending["arguments"]["contact_name"] == "Nguyễn Văn B"
    assert pending["arguments"]["contact_info"] == "03444444444"
    assert pending["arguments"]["estimated_value"] == 13_490_000
    assert pending["preview_fields"]
