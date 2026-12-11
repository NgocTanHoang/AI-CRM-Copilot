import pytest
from app.services.sql_service import query_crm_db, SQLRejected

@pytest.mark.parametrize("sql", [
    "INSERT INTO orders(id) VALUES (9)", "UPDATE orders SET status='completed'",
    "DELETE FROM orders", "DROP TABLE orders", "ALTER TABLE users ADD x",
    "SELECT * FROM users", "SELECT * FROM chat_logs", "PRAGMA foreign_keys",
    "SELECT id FROM orders; SELECT 2", "ATTACH DATABASE 'other.db' AS aux",
])
def test_rejected(client,sql):
    with pytest.raises(SQLRejected):
        query_crm_db(client.app.state.config.db_path,sql)

def test_read_and_cap(client):
    result = query_crm_db(client.app.state.config.db_path,"WITH recent AS (SELECT id FROM orders) SELECT id FROM recent")
    assert len(result.rows)==20 and result.truncated


def test_filter_laptop_and_active_status(client):
    result = query_crm_db(
        client.app.state.config.db_path,
        "SELECT sku, name, category, status FROM products WHERE LOWER(category) = LOWER('Laptop') AND LOWER(status) = 'active'",
    )
    assert len(result.rows) == 6
    assert all(row[2] == "Laptop" and row[3] == "active" for row in result.rows)
