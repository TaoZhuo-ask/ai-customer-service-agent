import json

import agent


def test_init_db_seeds_orders(temp_db):
    conn = temp_db.get_conn()
    ids = [r["order_id"] for r in conn.execute("SELECT order_id FROM orders ORDER BY order_id")]
    conn.close()
    assert ids == ["A1001", "A1002"]


def test_get_order_found(temp_db):
    result = json.loads(agent.run_tool("get_order", {"order_id": "A1001"}, "s1"))
    assert result["status"] == "已发货"
    assert "SF12345678" in result["logistics"]


def test_get_order_is_case_insensitive(temp_db):
    result = json.loads(agent.run_tool("get_order", {"order_id": " a1001 "}, "s1"))
    assert result["order_id"] == "A1001"


def test_get_order_not_found(temp_db):
    result = json.loads(agent.run_tool("get_order", {"order_id": "A9999"}, "s1"))
    assert "error" in result


def test_create_ticket_writes_row(temp_db):
    result = json.loads(agent.run_tool("create_ticket", {"reason": "测试工单"}, "s1"))
    assert result["ok"] is True
    assert isinstance(result["ticket_id"], int)
    conn = temp_db.get_conn()
    row = conn.execute("SELECT * FROM tickets WHERE id=?", (result["ticket_id"],)).fetchone()
    conn.close()
    assert row["session_id"] == "s1"
    assert row["reason"] == "测试工单"


def test_unknown_tool_returns_error(temp_db):
    result = json.loads(agent.run_tool("drop_table", {}, "s1"))
    assert "error" in result
