import os
import sqlite3

from auth import hash_password

DB_PATH = os.getenv("CS_DB_PATH", "cs.db")
DEMO_PASSWORD = "demo1234"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn, table, column, definition):
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    conn = get_conn()
    try:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS auth_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_hash TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            status TEXT,
            logistics TEXT,
            items TEXT,
            user_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER
        );
        """)

        # Migrate databases created before authentication was added.
        _ensure_column(conn, "messages", "user_id", "INTEGER")
        _ensure_column(conn, "orders", "user_id", "INTEGER")
        _ensure_column(conn, "tickets", "user_id", "INTEGER")

        # Demo accounts (for local showcase only).
        for username in ("alice", "bob"):
            exists = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO users(username, password_hash) VALUES (?,?)",
                    (username, hash_password(DEMO_PASSWORD)),
                )

        alice_id = conn.execute("SELECT id FROM users WHERE username='alice'").fetchone()["id"]
        bob_id = conn.execute("SELECT id FROM users WHERE username='bob'").fetchone()["id"]

        conn.execute(
            "INSERT OR IGNORE INTO orders(order_id, status, logistics, items, user_id) VALUES (?,?,?,?,?)",
            ("A1001", "已发货", "顺丰 SF12345678，预计明天送达", "纯棉T恤 M码 x1", alice_id),
        )
        conn.execute(
            "INSERT OR IGNORE INTO orders(order_id, status, logistics, items, user_id) VALUES (?,?,?,?,?)",
            ("A1002", "已签收", "中通 ZT98765432，已于昨天签收", "帆布包 黑色 x1", alice_id),
        )
        conn.execute(
            "INSERT OR IGNORE INTO orders(order_id, status, logistics, items, user_id) VALUES (?,?,?,?,?)",
            ("A1003", "已发货", "京东 JD20260001，预计后天送达", "保温杯 白色 x1", bob_id),
        )
        # Existing orders from older versions had no owner; assign the demo owner.
        conn.execute(
            "UPDATE orders SET user_id=? WHERE order_id IN ('A1001','A1002') AND user_id IS NULL",
            (alice_id,),
        )
        conn.execute(
            "UPDATE orders SET user_id=? WHERE order_id='A1003' AND user_id IS NULL",
            (bob_id,),
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    c = get_conn()
    print("orders:", [dict(r) for r in c.execute("SELECT order_id, status, user_id FROM orders ORDER BY order_id").fetchall()])
    c.close()
