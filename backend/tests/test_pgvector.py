"""Semantic search on real PostgreSQL + pgvector. Runs when PG_TEST_URL is set (CI sets it)."""
import hashlib
import math
import os

import pytest
from sqlalchemy import create_engine, text

from app.knowledge import build_chunks
from app.retrieval import HybridRetriever, VectorIndex, tokenize

PG_URL = os.environ.get("PG_TEST_URL")


class HashEmbedder:
    """Deterministic stand-in for an embedding API: hashed bag of words, 64 dimensions."""

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        out = []
        for t in texts:
            v = [0.0] * 64
            for w in tokenize(t):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


def check_index(url: str) -> None:
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS kb_vectors"))
    embedder = HashEmbedder()
    index = VectorIndex(engine, embedder, "hash-64")
    index.build(build_chunks())
    hits = index.search("SAT preparation mock tests", 3)
    assert hits[0][0] == "course-sat" and 0 < hits[0][1] <= 1.0001

    # a restart reuses stored vectors instead of paying for embeddings again
    calls = embedder.calls
    VectorIndex(engine, embedder, "hash-64").build(build_chunks())
    assert embedder.calls == calls

    # hybrid search still ranks the right fact first
    assert HybridRetriever(index).search("IB extended essay", 1)[0].chunk.id == "course-ib"


def test_vector_index_on_sqlite(tmp_path) -> None:  # type: ignore[no-untyped-def]
    check_index(f"sqlite:///{tmp_path}/v.db")


@pytest.mark.skipif(not PG_URL, reason="set PG_TEST_URL to a PostgreSQL database with pgvector")
def test_vector_index_on_pgvector() -> None:
    assert PG_URL
    check_index(PG_URL.replace("postgresql://", "postgresql+psycopg://", 1))
