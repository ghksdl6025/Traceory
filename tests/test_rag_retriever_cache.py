from tools import rag_retriever


def test_repeated_document_query_reuses_cached_result(tmp_path, monkeypatch):
    corpus = tmp_path / "corpus.md"
    index = tmp_path / "corpus_index.json"
    corpus.write_text("# SLA\n\nApproval within 24 hours.", encoding="utf-8")
    indexed = [
        rag_retriever.IndexedChunk(
            chunk=rag_retriever.DocumentChunk(
                chunk_id="chunk",
                source_name="corpus.md",
                heading="SLA",
                text="Approval within 24 hours.",
                metadata={},
            ),
            embedding=[1.0, 0.0],
        )
    ]
    calls = 0

    def fake_embed(texts, model=rag_retriever.EMBEDDING_MODEL):
        nonlocal calls
        calls += 1
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(rag_retriever, "build_policy_vector_index", lambda **_: indexed)
    monkeypatch.setattr(rag_retriever, "embed_texts", fake_embed)

    first = rag_retriever.retrieve_policy_chunks(
        "What is the approval SLA?",
        policy_path=corpus,
        index_path=index,
    )
    second = rag_retriever.retrieve_policy_chunks(
        "What is the approval SLA?",
        policy_path=corpus,
        index_path=index,
    )

    assert second == first
    assert calls == 1
