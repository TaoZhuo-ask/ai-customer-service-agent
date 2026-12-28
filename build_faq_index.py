import json

from rag import EMBED_MODEL, FAQ_PATH, INDEX_PATH, embed_texts, load_chunks


def main():
    chunks = load_chunks()
    if not chunks:
        raise SystemExit(f"知识库为空，请检查 {FAQ_PATH}")
    texts = [f"{c['title']}\n{c['content']}" for c in chunks]
    vectors = embed_texts(texts)
    if len(vectors) != len(chunks):
        raise SystemExit(f"向量数量不匹配：{len(vectors)} != {len(chunks)}")
    payload = {
        "model": EMBED_MODEL,
        "source": FAQ_PATH.name,
        "chunks": [
            {"id": c["id"], "title": c["title"], "content": c["content"], "embedding": v}
            for c, v in zip(chunks, vectors)
        ],
    }
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"indexed {len(chunks)} chunks with {EMBED_MODEL} -> {INDEX_PATH}")


if __name__ == "__main__":
    main()
