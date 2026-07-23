"""Tiny local vector retriever for process policy/documentation evidence."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import numpy as np
from openai import OpenAI

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POLICY_PATH = PROJECT_ROOT / "src" / "resources" / "process_policy.md"
DEFAULT_INDEX_PATH = PROJECT_ROOT / "data" / "analysis_cache" / "process_policy_vector_index.json"

EMBEDDING_MODEL = "text-embedding-3-small"

@dataclass
class DocumentChunk:
    """One markdown-derived documentation chunk."""

    chunk_id: str
    source_name: str
    heading: str
    text: str
    metadata: dict[str, Any]

@dataclass
class IndexedChunk:
    """A document chunk plus its embedding."""

    chunk: DocumentChunk
    embedding: list[float]

def load_markdown(path: Path = DEFAULT_POLICY_PATH) -> str:
    """Read the process policy markdown file."""
    if not path.exists():
        raise FileNotFoundError(f"Process policy file not found: {path}")
    return path.read_text(encoding="utf-8")

def chunk_markdown_by_heading(
    text: str,
    source_name: str = "process_policy.md",
    max_chars: int = 900,
) -> list[DocumentChunk]:
    """
    Simple heading-aware chunker.

    For now:
    - split by markdown headings
    - preserve heading as metadata
    - split long sections into smaller paragraph-based chunks
    """
    sections: list[tuple[str, str]] = []

    current_heading = "General"
    current_lines: list[str] = []

    for line in text.splitlines():
        heading_match = re.match(r"^(#+)\s+(.+)$", line.strip())
        if heading_match:
            if current_lines:
                sections.append((current_heading, "\n".join(current_lines).strip()))
                current_lines = []
            current_heading = heading_match.group(2).strip()
        else:
            current_lines.append(line)
        
    if current_lines:
        sections.append((current_heading, "\n".join(current_lines).strip()))

    chunks: list[DocumentChunk] = []

    for section_idx, (heading, body) in enumerate(sections):
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]

        buffer: list[str] = []
        buffer_len = 0
        part_idx = 0

        for paragraph in paragraphs:
            if buffer and buffer_len + len(paragraph) > max_chars:
                chunk_text = "\n\n".join(buffer).strip()
                chunks.append(
                    _make_chunk(
                        source_name=source_name,
                        heading=heading,
                        text=chunk_text,
                        section_idx=section_idx,
                        part_idx=part_idx,
                    )
                )
                buffer = []
                buffer_len = 0
                part_idx += 1
            
            buffer.append(paragraph)
            buffer_len += len(paragraph)
        

        if buffer:
            chunk_text = "\n\n".join(buffer).strip()
            chunks.append(
                _make_chunk(
                    source_name=source_name,
                    heading=heading,
                    text=chunk_text,
                    section_idx=section_idx,
                    part_idx=part_idx,
                )
            )

    return [chunk for chunk in chunks if chunk.text]

def _make_chunk(
    source_name: str,
    heading: str,
    text: str,
    section_idx: int,
    part_idx: int,
) -> DocumentChunk:
    raw_id = f"{source_name}:{heading}:{section_idx}:{part_idx}:{text}"
    chunk_id = hashlib.sha1(raw_id.encode("utf-8")).hexdigest()[:12]

    return DocumentChunk(
        chunk_id=chunk_id,
        source_name=source_name,
        heading=heading,
        text=text,
        metadata={
            "section_idx": section_idx,
            "part_idx": part_idx,
        },
    )

def embed_texts(texts: list[str], model: str = EMBEDDING_MODEL) -> list[list[float]]:
    if not texts:
        return []
    
    client = OpenAI()
    response = client.embeddings.create(
        model=model,
        input=texts,
    )

    return [item.embedding for item in response.data]

def build_policy_vector_index(
    policy_path: Path = DEFAULT_POLICY_PATH,
    index_path: Path = DEFAULT_INDEX_PATH,
    force_rebuild: bool = False,
) -> list[IndexedChunk]:
    """
    Build or load a small local vector index.

    This is intentionally simple:
    - JSON file cache
    - no external vector DB
    - cosine similarity at query time
    """
    if index_path.exists() and not force_rebuild:
        return load_policy_vector_index(index_path)
    
    text = load_markdown(policy_path)
    chunks = chunk_markdown_by_heading(text, source_name=policy_path.name)

    embedding_inputs = [
        f"Section: {chunk.heading}\n\n{chunk.text}"
        for chunk in chunks
    ]
    embeddings = embed_texts(embedding_inputs)

    indexed = [
        IndexedChunk(chunk=chunk, embedding=embedding)
        for chunk, embedding in zip(chunks, embeddings)
    ]

    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(
            [
                {
                    "chunk": asdict(item.chunk),
                    "embedding": item.embedding,
                }
                for item in indexed
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return indexed

def load_policy_vector_index(index_path: Path = DEFAULT_INDEX_PATH) -> list[IndexedChunk]:
    """Load the cached local vector index."""
    raw = json.loads(index_path.read_text(encoding="utf-8"))

    indexed: list[IndexedChunk] = []
    for item in raw:
        chunk_data = item["chunk"]
        chunk = DocumentChunk(
            chunk_id=chunk_data["chunk_id"],
            source_name=chunk_data["source_name"],
            heading=chunk_data["heading"],
            text=chunk_data["text"],
            metadata=chunk_data["metadata"],
        )
        indexed.append(
            IndexedChunk(
                chunk=chunk,
                embedding=item["embedding"],
            )
        )
    return indexed

def cosine_similarity(query_embedding: list[float], matrix: np.ndarray) -> np.ndarray:
    """Return cosine similarity scores for one query vector against a matrix."""
    query = np.array(query_embedding, dtype=np.float32)

    query_norm = np.linalg.norm(query)
    matrix_norm = np.linalg.norm(matrix, axis=1)

    denominator = matrix_norm * query_norm
    denominator = np.where(denominator == 0, 1e-12, denominator)

    return matrix @ query / denominator

def retrieve_policy_chunks(
    query: str,
    top_k: int = 3,
    policy_path: Path = DEFAULT_POLICY_PATH,
    index_path: Path = DEFAULT_INDEX_PATH,
) -> list[dict[str, Any]]:
    """Retrieve the top matching policy chunks for a user query."""
    if not query.strip():
        return []

    query_cache_path = (
        index_path.with_name("corpus_query_cache.json")
        if index_path.name == "corpus_index.json"
        else None
    )
    cache_key = hashlib.sha256(
        f"{EMBEDDING_MODEL}\0{top_k}\0{query.strip().casefold()}".encode("utf-8")
    ).hexdigest()
    query_cache = _load_query_cache(query_cache_path)
    if cache_key in query_cache:
        return query_cache[cache_key]
    
    indexed = build_policy_vector_index(
        policy_path=policy_path,
        index_path=index_path,
        force_rebuild=False,
    )

    if not indexed:
        return []
    
    query_embedding = embed_texts([query])[0]
    matrix = np.array([item.embedding for item in indexed], dtype=np.float32)
    scores = cosine_similarity(query_embedding, matrix)

    ranked_indices = np.argsort(scores)[::-1][:top_k]

    results: list[dict[str, Any]] = []
    for rank, idx in enumerate(ranked_indices, start=1):
        item = indexed[int(idx)]
        score = float(scores[int(idx)])

        results.append(
            {
                "rank": rank,
                "source_type": "process_documentation",
                "source_name": item.chunk.source_name,
                "chunk_id": item.chunk.chunk_id,
                "heading": item.chunk.heading,
                "text": item.chunk.text,
                "similarity": round(score, 4),
                "retrieval_method": "vector_embedding",
                "metadata": item.chunk.metadata,
            }
        )
    if query_cache_path is not None:
        query_cache[cache_key] = results
        _write_query_cache(query_cache_path, query_cache)
    return results


def _load_query_cache(path: Path | None) -> dict[str, list[dict[str, Any]]]:
    if path is None or not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_query_cache(
    path: Path,
    payload: dict[str, list[dict[str, Any]]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    trimmed = dict(list(payload.items())[-100:])
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(trimmed, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)
