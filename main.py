import sqlite3

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agent import chat as agent_chat
from auth import generate_token, hash_password, hash_token, verify_password
from db import get_conn, init_db

init_db()
app = FastAPI(title="AI 客服 MVP")


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=6, max_length=64)


class LoginRequest(BaseModel):
    username: str
    password: str


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    reply: str


class AuthResponse(BaseModel):
    token: str
    username: str


def issue_token(user_id: int) -> str:
    token = generate_token()
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO auth_tokens(token_hash, user_id) VALUES (?,?)",
            (hash_token(token), user_id),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def get_current_user(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    token = authorization[len("Bearer "):].strip()
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    conn = get_conn()
    try:
        row = conn.execute(
            """
            SELECT u.id, u.username
            FROM auth_tokens t
            JOIN users u ON u.id = t.user_id
            WHERE t.token_hash = ? AND t.created_at >= datetime('now', '-7 days')
            """,
            (hash_token(token),),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return {"id": row["id"], "username": row["username"]}


@app.post("/register", response_model=AuthResponse)
def register(req: RegisterRequest):
    username = req.username.strip()
    conn = get_conn()
    try:
        try:
            cur = conn.execute(
                "INSERT INTO users(username, password_hash) VALUES (?,?)",
                (username, hash_password(req.password)),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="用户名已存在")
        user_id = cur.lastrowid
    finally:
        conn.close()
    return {"token": issue_token(user_id), "username": username}


@app.post("/login", response_model=AuthResponse)
def login(req: LoginRequest):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username=?",
            (req.username.strip(),),
        ).fetchone()
    finally:
        conn.close()
    if not row or not verify_password(req.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return {"token": issue_token(row["id"]), "username": row["username"]}


@app.get("/me")
def me(user=Depends(get_current_user)):
    return {"user_id": user["id"], "username": user["username"]}


@app.post("/logout")
def logout(authorization: str = Header(default="")):
    if authorization.startswith("Bearer "):
        token = authorization[len("Bearer "):].strip()
        if token:
            conn = get_conn()
            try:
                conn.execute("DELETE FROM auth_tokens WHERE token_hash=?", (hash_token(token),))
                conn.commit()
            finally:
                conn.close()
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest, user=Depends(get_current_user)):
    return {"reply": agent_chat(req.session_id, req.message, user["id"])}
