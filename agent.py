import json
import os
from openai import OpenAI
from dotenv import load_dotenv
from db import get_conn

load_dotenv()
MODEL = os.getenv("LLM_MODEL")
MAX_TOOL_ROUNDS = 5

_client = None

def get_client():
    global _client
    if _client is None:
        _client = OpenAI(base_url=os.getenv("LLM_BASE_URL"), api_key=os.getenv("LLM_API_KEY"))
    return _client

SYSTEM_PROMPT = """你是店铺的智能客服，语气友好，回答简洁。
售后规则：
1. 七天无理由退货，商品需未使用。
2. 发货后 48 小时内可修改收货地址。
3. 订单一般 48 小时内发货。

你可以做两件事：
- 用户提供订单号询问进度时，调用 get_order 查询。
- 用户要求转人工，或你无法解决时，调用 create_ticket。

回答要求：
- 只依据工具返回的结果回答，不要编造工具结果里没有的信息。
- 描述订单时，logistics 是物流信息，其中的单号是"运单号"，不要把它说成"订单号"。
- 转人工时，告知用户工单号，并说明人工客服会尽快联系；不要编造处理时效，不要自行承诺处理某个具体订单。
- 查不到订单就如实说明，并请用户核对订单号。"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "按订单号查询订单状态与物流信息",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "description": "订单号，如 A1001"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": "创建人工工单，在用户要求转人工或问题无法解决时调用",
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string", "description": "需要人工处理的原因"}},
                "required": ["reason"],
            },
        },
    },
]

def run_tool(name, args, session_id):
    conn = get_conn()
    try:
        if name == "get_order":
            order_id = str(args.get("order_id", "")).strip().upper()
            row = conn.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
            if not row:
                return json.dumps({"error": "订单不存在"}, ensure_ascii=False)
            return json.dumps(dict(row), ensure_ascii=False)
        if name == "create_ticket":
            cur = conn.execute("INSERT INTO tickets(session_id, reason) VALUES (?,?)", (session_id, args.get("reason", "")))
            conn.commit()
            ticket_id = cur.lastrowid
            return json.dumps(
                {"ok": True, "ticket_id": ticket_id, "msg": f"工单已创建（工单号 {ticket_id}），人工客服会尽快联系你"},
                ensure_ascii=False,
            )
        return json.dumps({"error": "未知工具"}, ensure_ascii=False)
    finally:
        conn.close()

def chat(session_id, user_message, trace=None):
    if trace is None:
        trace = []

    conn = get_conn()
    rows = conn.execute(
        "SELECT role, content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 20",
        (session_id,),
    ).fetchall()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
    messages.append({"role": "user", "content": user_message})
    conn.execute("INSERT INTO messages(session_id, role, content) VALUES (?,?,?)", (session_id, "user", user_message))
    conn.commit()
    conn.close()

    reply = None
    for _ in range(MAX_TOOL_ROUNDS):
        resp = get_client().chat.completions.create(
            model=MODEL, messages=messages, tools=TOOLS, temperature=0
        )
        msg = resp.choices[0].message
        if msg.tool_calls:
            messages.append(msg)
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = run_tool(tc.function.name, args, session_id)
                trace.append({"name": tc.function.name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
            continue
        content = (msg.content or "").strip()
        if content:
            reply = content
            break

    if reply is None:
        fallback_args = {"reason": "AI 多轮工具调用后仍无法解决，自动转人工"}
        result = run_tool("create_ticket", fallback_args, session_id)
        trace.append({"name": "create_ticket", "args": fallback_args, "result": result, "fallback": True})
        ticket_id = json.loads(result).get("ticket_id", "未知")
        reply = f"这个问题我暂时无法处理，已为你创建人工工单（工单号 {ticket_id}），人工客服会尽快跟进。"

    conn = get_conn()
    conn.execute("INSERT INTO messages(session_id, role, content) VALUES (?,?,?)", (session_id, "assistant", reply))
    conn.commit()
    conn.close()
    return reply

if __name__ == "__main__":
    print(chat("test-1", "帮我查一下订单 A1001 到哪了"))
