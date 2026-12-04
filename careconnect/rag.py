"""IT guide search (RAG): chunking, embeddings, and vector search.

Default: ChromaDB with its built-in all-MiniLM-L6-v2 sentence embeddings
(384 dimensions, runs locally, nothing leaves the machine). Swap for Pinecone or
Weaviate by replacing ChromaStore with a class that has the same `search` method.

Fallback (VECTOR_STORE=local or chromadb missing): a small TF-IDF vector store in
numpy, so the project runs anywhere.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional

from . import config
from .safety import clean_retrieved as sanitize_retrieved


@dataclass
class Chunk:
    id: str
    doc: str          # file name, used for citations
    title: str        # document title
    section: str      # section heading
    text: str


@dataclass
class Hit:
    chunk: Chunk
    score: float      # cosine similarity, 0..1 (higher is better)


def load_chunks() -> List[Chunk]:
    """One chunk per '## ' section, prefixed with the doc title for context."""
    chunks: List[Chunk] = []
    for path in sorted(config.GUIDE_DIR.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        title = raw.splitlines()[0].lstrip("# ").strip()
        parts = re.split(r"^## ", raw, flags=re.M)
        for i, part in enumerate(parts[1:], start=1):
            heading, _, body = part.partition("\n")
            text = f"{title} - {heading.strip()}\n{body.strip()}"
            chunks.append(Chunk(f"{path.stem}#{i}", path.name, title, heading.strip(), text))
    return chunks


class LocalTfidfStore:
    name = "local-tfidf"

    def __init__(self, chunks: List[Chunk]):
        self.chunks = chunks
        docs = [self._tok(c.text) for c in chunks]
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log((n + 1) / (f + 1)) + 1 for t, f in df.items()}
        self.vecs = [self._vec(d) for d in docs]

    @staticmethod
    def _tok(text: str) -> List[str]:
        stop = {"the", "a", "an", "and", "or", "to", "of", "in", "is", "for", "on", "my", "i", "it", "be", "can", "you", "your", "with", "how", "do", "what"}
        return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in stop]

    def _vec(self, toks: List[str]) -> Dict[str, float]:
        tf = Counter(toks)
        v = {t: c * self.idf.get(t, 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    def search(self, query: str, k: int = 3, doc_filter: Optional[List[str]] = None) -> List[Hit]:
        q = self._vec(self._tok(query))
        hits = []
        for c, v in zip(self.chunks, self.vecs):
            if doc_filter and c.doc not in doc_filter:
                continue
            hits.append(Hit(c, sum(w * v.get(t, 0.0) for t, w in q.items())))
        return sorted(hits, key=lambda h: h.score, reverse=True)[:k]


class ChromaStore:
    name = "chroma-minilm"

    def __init__(self, chunks: List[Chunk]):
        import chromadb
        self.chunks = {c.id: c for c in chunks}
        client = chromadb.PersistentClient(path=str(config.ROOT / ".chroma"))
        self.col = client.get_or_create_collection("careconnect_it_guide", metadata={"hnsw:space": "cosine"})
        stored = self.col.get(include=["documents"])
        if dict(zip(stored["ids"], stored["documents"])) != {c.id: c.text for c in chunks}:  # (re)index when any guide text changes
            if stored["ids"]:
                self.col.delete(ids=stored["ids"])
            self.col.add(
                ids=[c.id for c in chunks],
                documents=[c.text for c in chunks],
                metadatas=[{"doc": c.doc, "section": c.section} for c in chunks],
            )

    def search(self, query: str, k: int = 3, doc_filter: Optional[List[str]] = None) -> List[Hit]:
        where = {"doc": {"$in": doc_filter}} if doc_filter else None
        res = self.col.query(query_texts=[query], n_results=k, where=where)
        return [Hit(self.chunks[i], 1.0 - d) for i, d in zip(res["ids"][0], res["distances"][0])]


@lru_cache(maxsize=1)
def get_store():
    chunks = load_chunks()
    if config.VECTOR_STORE == "chroma":
        try:
            return ChromaStore(chunks)
        except Exception as e:  # chromadb missing or model download blocked
            print(f"[rag] Chroma unavailable ({e}); using local TF-IDF store")
    return LocalTfidfStore(chunks)


def retrieve(query: str, k: int = 3, doc_filter: Optional[List[str]] = None) -> List[Hit]:
    hits = get_store().search(query, k=k, doc_filter=doc_filter)
    for h in hits:  # retrieved text is untrusted content
        h.chunk.text = sanitize_retrieved(h.chunk.text)
    return hits


@lru_cache(maxsize=1)
def embedder():
    """The same MiniLM model Chroma uses, for the meaning-based intake classifier."""
    try:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        return DefaultEmbeddingFunction()
    except Exception:
        return None
