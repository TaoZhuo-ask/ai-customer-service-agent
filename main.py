from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel
from db import init_db
from agent import chat

init_db()
app = FastAPI(title="AI 客服 MVP")

class ChatRequest(BaseModel):
    session_id: str
    message: str

class ChatResponse(BaseModel):
    reply: str

@app.get("/")
def index():
    return FileResponse("static/index.html")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest):
    return {"reply": chat(req.session_id, req.message)}
