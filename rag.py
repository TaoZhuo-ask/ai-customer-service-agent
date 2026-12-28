import json
import math
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
FAQ_PATH = BASE_DIR / "knowledge" / "faq.md"
INDEX_PATH = BASE_DIR / "knowledge" / "faq_index.json"
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")

_embed_client = None


def get_embed_client():
    global _embed_client
    if _embed_client is None:
        _embed_client = OpenAI(
            base_url=os.getenv("EMBED_BASE_URL") or os.getenv("LLM_BASE_URL"),
            api_key=os.getenv("EMBED_API_KEY") or os.getenv("LLM_API_KEY"),
        )
    return _embed_client


def load_chunks(path=None):
    path = Path(path) if path else FAQ_PATH
    text = path.read_text(encoding="utf-8")
    chunks = []
    current_title = None
    current_lines = []
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if line.startswith("## "):
            if current_title:
                content = "\n".join(current_lines).strip()
                if content:
                    chunks.append({"id": len(chunks) + 1, "title": current_title, "content": content})
            current_title = line[3:].strip()
            current_lines = []
        elif current_title is not None:
            current_lines.append(line)
    if current_title:
        content = "\n".join(current_lines).strip()
        if content:
            chunks.append({"id": len(chunks) + 1, "title": current_title, "content": content})
    return chunks


def embed_texts(texts):
    resp = get_embed_client().embeddings.create(model=EMBED_MODEL, input=texts)
    ordered = sorted(resp.data, key=lambda d: d.index)
    return [d.embedding for d in ordered]


def cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def search_faq(query, top_k=3):
    if not INDEX_PATH.exists():
        return {"error": "FAQ 索引不存在，请先运行 python build_faq_index.py"}
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    chunks = index.get("chunks", [])
    if not chunks:
        return {"error": "FAQ 索引为空，请重新运行 python build_faq_index.py"}
    query_vector = embed_texts([query])[0]
    scored = [
        {
            "title": c["title"],
            "content": c["content"],
            "score": round(cosine_similarity(query_vector, c["embedding"]), 4),
        }
        for c in chunks
    ]
    scored.sort(key=lambda x: x["score"], reverse=True)
    return {"query": query, "results": scored[:top_k]}
