import os
import sqlite3

DB_PATH = os.getenv("CS_DB_PATH", "cs.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS orders (
        order_id TEXT PRIMARY KEY,
        status TEXT,
        logistics TEXT,
        items TEXT
    );
    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT,
        reason TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    conn.execute("INSERT OR IGNORE INTO orders VALUES ('A1001','已发货','顺丰 SF12345678，预计明天送达','纯棉T恤 M码 x1')")
    conn.execute("INSERT OR IGNORE INTO orders VALUES ('A1002','已签收','中通 ZT98765432，已于昨天签收','帆布包 黑色 x1')")
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    c = get_conn()
    print("orders:", [dict(r) for r in c.execute("SELECT * FROM orders").fetchall()])
    c.close()
