import pytest
from conftest import auth

@pytest.mark.parametrize("role,allowed", [
    ("admin",{"customers","orders","products","leads","tickets"}),
    ("sales",{"customers","orders","products","leads"}),
    ("support",{"customers","orders","products","tickets"}),
    ("ai_engineer",set()),
])
def test_matrix(client,role,allowed):
    headers = auth(client,role)
    for group in ("customers","orders","products","leads","tickets"):
        assert client.get("/api/crm/"+group,headers=headers).status_code==(200 if group in allowed else 403)
    assert client.get("/api/crm/dashboard",headers=headers).status_code==200
    assert client.get("/api/settings",headers=headers).status_code==(200 if role=="admin" else 403)
    assert client.get("/api/monitoring/overview",headers=headers).status_code==(200 if role in ("admin","ai_engineer") else 403)

def test_updates(client):
    assert client.get("/api/crm/orders").status_code==401
    assert client.patch("/api/crm/orders/2",json={"status":"shipping"},headers=auth(client,"sales")).status_code==200
    assert client.patch("/api/crm/orders/2",json={"total_amount":4},headers=auth(client,"sales")).status_code==403
    assert client.patch("/api/crm/products/1",json={"stock_qty":8},headers=auth(client,"support")).status_code==403
