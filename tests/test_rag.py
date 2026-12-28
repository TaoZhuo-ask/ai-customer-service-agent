import json

import rag


def test_load_chunks_parses_markdown_headings(tmp_path):
    path = tmp_path / "faq.md"
    path.write_text(
        "# 标题\n\n## 问题一\n回答一第一行\n回答一第二行\n\n## 问题二\n回答二\n",
        encoding="utf-8",
    )
    chunks = rag.load_chunks(path)
    assert [c["title"] for c in chunks] == ["问题一", "问题二"]
    assert "回答一第二行" in chunks[0]["content"]
    assert chunks[1]["content"] == "回答二"


def test_cosine_similarity():
    assert rag.cosine_similarity([1, 0], [1, 0]) == 1.0
    assert rag.cosine_similarity([1, 0], [0, 1]) == 0.0
    assert rag.cosine_similarity([1, 0], [-1, 0]) == -1.0
    assert rag.cosine_similarity([0, 0], [1, 0]) == 0.0


def test_search_faq_returns_most_similar(tmp_path, monkeypatch):
    index_path = tmp_path / "faq_index.json"
    index_path.write_text(
        json.dumps(
            {
                "chunks": [
                    {"id": 1, "title": "A", "content": "内容A", "embedding": [1.0, 0.0]},
                    {"id": 2, "title": "B", "content": "内容B", "embedding": [0.0, 1.0]},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(rag, "INDEX_PATH", index_path)
    monkeypatch.setattr(rag, "embed_texts", lambda texts: [[0.9, 0.1] for _ in texts])

    result = rag.search_faq("问题A", top_k=2)

    assert result["results"][0]["title"] == "A"
    assert len(result["results"]) == 2


def test_search_faq_missing_index(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "INDEX_PATH", tmp_path / "missing.json")
    result = rag.search_faq("问题")
    assert "error" in result
