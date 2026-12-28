import json
import os
from openai import OpenAI
from dotenv import load_dotenv
from db import get_conn

load_dotenv()
client = OpenAI(base_url=os.getenv("LLM_BASE_URL"), api_key=os.getenv("LLM_API_KEY"))
MODEL = os.getenv("LLM_MODEL")

SYSTEM_PROMPT = """你是店铺的智能客服，语气友好，回答简洁。
售后规则：
1. 七天无理由退货，商品需未使用。
2. 发货后 48 小时内可修改收货地址。
3. 订单一般 48 小时内发货。
你可以做两件事：
- 用户提供订单号询问进度时，调用 get_order 查询。
- 用户要求转人工，或你无法解决时，调用 create_ticket。
不要编造订单信息；查不到就如实说明。"""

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
            row = conn.execute("SELECT * FROM orders WHERE order_id=?", (args.get("order_id", ""),)).fetchone()
            if not row:
                return json.dumps({"error": "订单不存在"}, ensure_ascii=False)
            return json.dumps(dict(row), ensure_ascii=False)
        if name == "create_ticket":
            conn.execute("INSERT INTO tickets(session_id, reason) VALUES (?,?)", (session_id, args.get("reason", "")))
            conn.commit()
            return json.dumps({"ok": True, "msg": "工单已创建，人工客服会尽快联系你"}, ensure_ascii=False)
        return json.dumps({"error": "未知工具"}, ensure_ascii=False)
    finally:
        conn.close()

def chat(session_id, user_message):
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

    reply = "抱歉，我这边暂时处理不了，已为你记录转人工。"
    for _ in range(5):
        resp = client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS)
        msg = resp.choices[0].message
        if msg.tool_calls:
            messages.append(msg)
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = run_tool(tc.function.name, args, session_id)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
            continue
        reply = msg.content or ""
        break

    conn = get_conn()
    conn.execute("INSERT INTO messages(session_id, role, content) VALUES (?,?,?)", (session_id, "assistant", reply))
    conn.commit()
    conn.close()
    return reply

if __name__ == "__main__":
    print(chat("test-1", "帮我查一下订单 A1001 到哪了"))
