"""Hybrid search over LEC's knowledge: keyword (BM25) + semantic (embeddings), merged with
Reciprocal Rank Fusion. Keyword search always works; semantic search is added when an
embedding API key is set, and uses pgvector on PostgreSQL or an in-memory index on SQLite."""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import Engine, text

from app.knowledge import Chunk, build_chunks

log = logging.getLogger(__name__)

STOPWORDS = set(
    "a an and are as at be by can do does for from has have how i in is it my of on or our "
    "the to we what when which who will with you your me there their this that please "
    "tell about any".split()
)

# Words people use that differ from the website's wording, including common Arabic terms,
# so keyword search still finds the right facts without an embedding model.
SYNONYMS = {
    "fee": "fees", "price": "fees", "prices": "fees", "cost": "fees", "costs": "fees",
    "charge": "fees", "charges": "fees", "pay": "fees", "expensive": "fees",
    "alevels": "alevel", "much": "fees",
    "gcse": "igcse", "maths": "math", "mathematics": "math", "calc": "calculus",
    "location": "address", "located": "address", "where": "address", "branch": "centre",
    "branches": "centre", "center": "centre", "centers": "centre", "centres": "centre",
    "timing": "hours", "timings": "hours", "open": "hours", "opening": "hours", "close": "hours",
    "trial": "assessment", "demo": "assessment", "diagnostic": "assessment",
    "teacher": "tutor", "teachers": "tutor", "tutors": "tutor", "lady": "female", "woman": "female",
    "phone": "contact", "call": "contact", "number": "contact", "whatsapp": "contact", "email": "contact",
    "enroll": "enrol", "enrolment": "enrol", "enrollment": "enrol", "register": "enrol", "join": "enrol",
    "kids": "primary", "kid": "primary", "child": "student", "children": "student", "son": "student",
    "daughter": "student", "remote": "online", "zoom": "online", "virtual": "online",
    # Arabic
    "رسوم": "fees", "سعر": "fees", "الأسعار": "fees", "تكلفة": "fees", "كم": "fees",
    "عنوان": "address", "موقع": "address", "فرع": "centre", "مركز": "centre",
    "ساعات": "hours", "دوام": "hours", "رياضيات": "math", "فيزياء": "physics",
    "كيمياء": "chemistry", "أحياء": "biology", "انجليزي": "english", "إنجليزي": "english",
    "عربي": "arabic", "تقييم": "assessment", "مجاني": "free", "منزل": "home", "المنزل": "home",
    "أونلاين": "online", "اونلاين": "online", "مدرس": "tutor", "معلمة": "female", "هاتف": "contact",
    "واتساب": "contact", "تسجيل": "enrol",
}


def tokenize(value: str) -> list[str]:
    value = value.lower().replace("a-level", "alevel").replace("a level", "alevel")
    words = re.findall(r"[a-z0-9]+|[\u0600-\u06ff]+", value)
    out: list[str] = []
    for w in words:
        if w in STOPWORDS:
            continue
        w = SYNONYMS.get(w, w)
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]  # light plural folding: "sessions" -> "session"
        out.append(w)
    return out


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.75) -> None:
        self.docs = docs
        self.k1, self.b = k1, b
        self.avgdl = sum(len(d) for d in docs) / max(len(docs), 1)
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tfs = [Counter(d) for d in docs]

    def scores(self, query: list[str]) -> list[float]:
        result = []
        for tf, doc in zip(self.tfs, self.docs, strict=True):
            s = 0.0
            for t in query:
                if t not in tf:
                    continue
                f = tf[t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.avgdl))
            result.append(s)
        return result


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAICompatibleEmbedder:
    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        from openai import OpenAI

        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=30.0)
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), 50):
            resp = self.client.embeddings.create(model=self.model, input=texts[i:i + 50])
            vectors.extend(d.embedding for d in resp.data)
        return vectors


def _hash(chunk: Chunk, model: str) -> str:
    return hashlib.sha256(f"{model}|{chunk.title}|{chunk.text}".encode()).hexdigest()[:16]


def _normalise(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class VectorIndex:
    """Stores chunk embeddings in the database (cached by content hash, so restarts don't
    re-embed) and searches them: pgvector's cosine operator on PostgreSQL, Python on SQLite."""

    def __init__(self, engine: Engine, embedder: Embedder, model: str) -> None:
        self.engine, self.embedder, self.model = engine, embedder, model
        self.is_pg = engine.dialect.name == "postgresql"
        self.memory: dict[str, list[float]] = {}

    def build(self, chunks: tuple[Chunk, ...]) -> None:
        hashes = {c.id: _hash(c, self.model) for c in chunks}
        cached = self._load_cached()
        missing = [c for c in chunks if cached.get(c.id, ("", None))[0] != hashes[c.id]]
        if missing:
            vectors = self.embedder.embed([f"{c.title}. {c.text}" for c in missing])
            self._store([(c.id, hashes[c.id], _normalise(v)) for c, v in zip(missing, vectors, strict=True)])
            cached = self._load_cached()
        if not self.is_pg:
            self.memory = {cid: vec for cid, (_, vec) in cached.items() if cid in hashes and vec is not None}
        log.info("vector index ready: %d chunks (%d embedded now)", len(chunks), len(missing))

    def _load_cached(self) -> dict[str, tuple[str, list[float] | None]]:
        with self.engine.begin() as conn:
            if self.is_pg:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                conn.execute(text(
                    "CREATE TABLE IF NOT EXISTS kb_vectors (chunk_id text PRIMARY KEY, content_hash text NOT NULL, embedding vector)"
                ))
                rows = conn.execute(text("SELECT chunk_id, content_hash FROM kb_vectors")).all()
                return {r[0]: (r[1], None) for r in rows}
            conn.execute(text(
                "CREATE TABLE IF NOT EXISTS kb_vectors (chunk_id TEXT PRIMARY KEY, content_hash TEXT NOT NULL, embedding TEXT NOT NULL)"
            ))
            rows = conn.execute(text("SELECT chunk_id, content_hash, embedding FROM kb_vectors")).all()
            return {r[0]: (r[1], json.loads(r[2])) for r in rows}

    def _store(self, items: list[tuple[str, str, list[float]]]) -> None:
        with self.engine.begin() as conn:
            for cid, h, vec in items:
                conn.execute(text("DELETE FROM kb_vectors WHERE chunk_id = :c"), {"c": cid})
                value = json.dumps(vec)
                if self.is_pg:
                    conn.execute(text("INSERT INTO kb_vectors VALUES (:c, :h, CAST(:v AS vector))"), {"c": cid, "h": h, "v": value})
                else:
                    conn.execute(text("INSERT INTO kb_vectors VALUES (:c, :h, :v)"), {"c": cid, "h": h, "v": value})

    def search(self, query: str, k: int) -> list[tuple[str, float]]:
        q = _normalise(self.embedder.embed([query])[0])
        if self.is_pg:
            with self.engine.begin() as conn:
                rows = conn.execute(
                    text("SELECT chunk_id, 1 - (embedding <=> CAST(:q AS vector)) AS score FROM kb_vectors "
                         "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"),
                    {"q": json.dumps(q), "k": k},
                ).all()
            return [(r[0], float(r[1])) for r in rows]
        scored = [(cid, sum(a * b for a, b in zip(q, vec, strict=True))) for cid, vec in self.memory.items()]
        return sorted(scored, key=lambda x: x[1], reverse=True)[:k]


@dataclass
class SearchHit:
    chunk: Chunk
    score: float


class HybridRetriever:
    def __init__(self, vector_index: VectorIndex | None = None) -> None:
        self.chunks = build_chunks()
        self.by_id = {c.id: c for c in self.chunks}
        self.bm25 = BM25([tokenize(f"{c.title} {c.title} {c.text}") for c in self.chunks])
        self.vectors = vector_index

    def search(self, query: str, k: int = 4) -> list[SearchHit]:
        rrf: dict[str, float] = {}
        bm = self.bm25.scores(tokenize(query))
        ranked = sorted((i for i, s in enumerate(bm) if s > 0), key=lambda i: bm[i], reverse=True)
        for rank, i in enumerate(ranked[:10]):
            rrf[self.chunks[i].id] = rrf.get(self.chunks[i].id, 0) + 1 / (60 + rank)
        if self.vectors is not None:
            try:
                for rank, (cid, score) in enumerate(self.vectors.search(query, 10)):
                    if score >= 0.35:  # ignore weak semantic matches
                        rrf[cid] = rrf.get(cid, 0) + 1 / (60 + rank)
            except Exception:  # keyword search still answers if the embedding API is down
                log.exception("semantic search failed; using keyword search only")
        best = sorted(rrf.items(), key=lambda x: x[1], reverse=True)[:k]
        return [SearchHit(self.by_id[cid], round(score, 5)) for cid, score in best]
