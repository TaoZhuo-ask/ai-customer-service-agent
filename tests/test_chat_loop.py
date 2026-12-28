import json
from types import SimpleNamespace

import pytest

import agent


class FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0
        self.kwargs_history = []
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.kwargs_history.append(kwargs)
        index = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return SimpleNamespace(choices=[SimpleNamespace(message=self._responses[index])])


def message(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


def tool_call(name, args, call_id="call_1"):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=json.dumps(args, ensure_ascii=False)),
    )


@pytest.fixture(autouse=True)
def no_faq_retrieval(monkeypatch):
    monkeypatch.setattr(agent, "retrieve_faq_context", lambda query: "")


def test_chat_returns_final_answer_without_tools(temp_db, monkeypatch):
    fake = FakeClient([message(content="你好，我是智能客服")])
    monkeypatch.setattr(agent, "get_client", lambda: fake)

    reply = agent.chat("s1", "你好", user_id=1)

    assert reply == "你好，我是智能客服"
    assert fake.calls == 1
    conn = temp_db.get_conn()
    rows = conn.execute("SELECT role, content FROM messages WHERE session_id=? ORDER BY id", ("s1",)).fetchall()
    conn.close()
    assert [(r["role"], r["content"]) for r in rows] == [
        ("user", "你好"),
        ("assistant", "你好，我是智能客服"),
    ]


def test_chat_executes_tool_and_records_trace(temp_db, monkeypatch):
    fake = FakeClient([
        message(tool_calls=[tool_call("get_order", {"order_id": "a1001"})]),
        message(content="您的订单已发货，运单号 SF12345678。"),
    ])
    monkeypatch.setattr(agent, "get_client", lambda: fake)

    trace = []
    reply = agent.chat("s2", "帮我查下订单 a1001", user_id=1, trace=trace)

    assert "SF12345678" in reply
    assert fake.calls == 2
    assert [t["name"] for t in trace] == ["get_order"]
    assert "已发货" in trace[0]["result"]


def test_chat_fallback_really_creates_ticket(temp_db, monkeypatch):
    fake = FakeClient([message(content=None, tool_calls=None)])
    monkeypatch.setattr(agent, "get_client", lambda: fake)

    trace = []
    reply = agent.chat("s3", "一个模型解决不了的问题", user_id=1, trace=trace)

    assert fake.calls == agent.MAX_TOOL_ROUNDS
    assert "工单号" in reply
    assert len(trace) == 1
    assert trace[0]["fallback"] is True
    conn = temp_db.get_conn()
    tickets = conn.execute("SELECT session_id, reason, user_id FROM tickets").fetchall()
    conn.close()
    assert len(tickets) == 1
    assert tickets[0]["session_id"] == "s3"
    assert tickets[0]["user_id"] == 1


def test_chat_injects_faq_context(temp_db, monkeypatch):
    monkeypatch.setattr(
        agent,
        "retrieve_faq_context",
        lambda query: "[1] 标题：退款到账时间\n内容：1-3 个工作日",
    )
    fake = FakeClient([message(content="根据《退款到账时间》，退款在 1-3 个工作日内到账。")])
    monkeypatch.setattr(agent, "get_client", lambda: fake)

    reply = agent.chat("s4", "退款多久到账", user_id=1)

    system_content = fake.kwargs_history[0]["messages"][0]["content"]
    assert "已检索到的 FAQ 知识" in system_content
    assert "退款到账时间" in system_content
    assert "1-3 个工作日" in reply


def test_chat_forces_get_order_when_message_has_order_id(temp_db, monkeypatch):
    fake = FakeClient([
        message(tool_calls=[tool_call("get_order", {"order_id": "A1001"})]),
        message(content="您的订单已发货。"),
    ])
    monkeypatch.setattr(agent, "get_client", lambda: fake)

    reply = agent.chat("s5", "a1001 到哪了", user_id=1)

    assert "已发货" in reply
    assert fake.kwargs_history[0]["tool_choice"] == {
        "type": "function",
        "function": {"name": "get_order"},
    }
    assert "tool_choice" not in fake.kwargs_history[1]
