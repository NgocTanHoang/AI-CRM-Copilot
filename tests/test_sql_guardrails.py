"""Verify read-only and scope constraints on generated SQL."""

import sqlite3

import pytest

from src.config import Settings
from src.db.sqlite_client import connect
from src.tools.query_crm_db import SQLRejected, query_crm_db, validate_sql


@pytest.mark.parametrize("sql", [
    "INSERT INTO products(sku) VALUES ('X')",
    "UPDATE products SET stock_qty = 0",
    "DELETE FROM orders",
    "DROP TABLE customers",
    "ALTER TABLE customers RENAME TO contacts",
    "ATTACH DATABASE 'other.db' AS aux",
    "PRAGMA table_info(customers)",
    "VACUUM",
    "SELECT id FROM orders; DELETE FROM orders",
    "WITH rows AS (SELECT id FROM orders) DELETE FROM orders",
    "SELECT 1 -- trailing comment",
    "SELECT /* block */ 1",
    "SELECT load_extension('arbitrary')",
])
def test_reject_unsafe_statement(sql: str) -> None:
    with pytest.raises(SQLRejected):
        validate_sql(sql)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM chat_logs",
    "SELECT * FROM tickets",
    "SELECT email FROM customers",
    "SELECT * FROM sqlite_master",
    "SELECT * FROM pragma_table_info('orders')",
])
def test_authorizer_blocks_out_of_scope_reads(settings: Settings, sql: str) -> None:
    with pytest.raises(SQLRejected):
        query_crm_db(settings.db_path, sql)


def test_allow_select_cte_and_quoted_literal(settings: Settings) -> None:
    result = query_crm_db(settings.db_path, """WITH x AS (
        SELECT order_code FROM orders WHERE order_code = 'TV-00001'
    ) SELECT order_code, 'DROP; -- literal' AS label FROM x;""")
    assert result.rows == [["TV-00001", "DROP; -- literal"]]


def test_cap_rows_even_with_explicit_limit(settings: Settings) -> None:
    for clause in ("", " LIMIT 10000"):
        result = query_crm_db(settings.db_path, "SELECT id FROM orders ORDER BY id" + clause)
        assert len(result.rows) == 20 and result.truncated
    assert len(query_crm_db(settings.db_path, "SELECT id FROM orders LIMIT 2").rows) == 2


def test_connection_is_physically_read_only(settings: Settings) -> None:
    with connect(settings.db_path, readonly=True) as db:
        assert db.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM orders")
