"""Search local policy chunks with hashed embeddings and lexical TF-IDF fallback."""

import hashlib
import logging
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from src.schemas import PolicyHit

if TYPE_CHECKING:
    from chromadb.api.models.Collection import Collection

logger = logging.getLogger(__name__)
DIMENSIONS = 1024
COLLECTION = "techviet_policy_v1"
STOP = set("toi ban cua va la cho duoc thi co bao nhieu nao the nao hoi minh em gi ve voi trong khi tu khong bi".split())


def normalize(text: str) -> str:
    """Fold Vietnamese accents for matching across input styles."""
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(char for char in text if not unicodedata.combining(char))


def terms(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", normalize(text))
    return [word for word in words if word not in STOP and len(word) > 1] + [
        f"{left} {right}" for left, right in zip(words, words[1:])
        if left not in STOP and right not in STOP
    ]


def embedding(text: str) -> list[float]:
    """Build a unit-normalized feature-hash vector without model downloads."""
    vector = [0.0] * DIMENSIONS
    for term, count in Counter(terms(text)).items():
        hashed = int.from_bytes(hashlib.blake2b(term.encode(), digest_size=4).digest(), "big")
        weight = (1.0 + math.log(count)) * (2.0 if " " in term else 1.0)
        vector[hashed % DIMENSIONS] += weight if hashed & DIMENSIONS else -weight
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def expand_query(query: str) -> str:
    """Map common Vietnamese warranty questions to the terms used in the policy."""
    text = normalize(query)
    if "bao hanh" not in text:
        return query
    if re.search(r"\b(bao lau|may thang|thoi han)\b", text):
        return f"{query} thời hạn bảo hành"
    if re.search(r"\b(roi|nuoc|vo|thao may|chap dien)\b", text):
        return f"{query} điều kiện từ chối bảo hành"
    return query


@dataclass(frozen=True)
class Chunk:
    source: str
    text: str

    @property
    def key(self) -> str:
        return hashlib.sha256(f"{self.source}\n{self.text}".encode()).hexdigest()


def read_chunks(path: Path) -> list[Chunk]:
    """Split Markdown by section and pack paragraphs into bounded chunks."""
    chunks: list[Chunk] = []
    for file in sorted(path.glob("*.md")):
        contents = file.read_text(encoding="utf-8").strip()
        for section in re.split(r"(?m)(?=^#{1,6} )", contents):
            heading, _, body = section.strip().partition("\n")
            words = body.split() if heading.startswith("#") else section.split()
            span = 140
            for start in range(0, len(words), span):
                paragraph = " ".join(words[start:start + span])
                prefix = heading.lstrip("# ") if heading.startswith("#") else ""
                chunks.append(Chunk(file.name, f"{prefix}\n{paragraph}".strip()))
    return chunks


def hit(chunk: Chunk, score: float) -> PolicyHit:
    return PolicyHit(source=chunk.source, text=chunk.text, score=round(score, 4))


def rank_tfidf(query: str, chunks: Iterable[Chunk]) -> list[PolicyHit]:
    documents = [(chunk, Counter(terms(chunk.text))) for chunk in chunks]
    frequencies = Counter(term for _, bag in documents for term in bag)
    query_bag = Counter(terms(query))

    def weighted(bag: Counter[str]) -> dict[str, float]:
        return {
            term: (1 + math.log(count)) * (1 + math.log((1 + len(documents)) / (1 + frequencies[term])))
            * (2 if " " in term else 1)
            for term, count in bag.items()
        }

    q = weighted(query_bag)
    q_norm = math.sqrt(sum(value * value for value in q.values())) or 1
    candidates = []
    for chunk, bag in documents:
        weights = weighted(bag)
        norm = math.sqrt(sum(value * value for value in weights.values())) or 1
        score = sum(value * weights.get(term, 0) for term, value in q.items()) / (norm * q_norm)
        candidates.append(hit(chunk, score))
    return sorted(candidates, key=lambda item: -item.score)


class PolicySearch:
    """Use the on-disk Chroma index when available."""

    def __init__(self, chroma_path: Path, knowledge_path: Path) -> None:
        self.chroma_path = chroma_path
        self.knowledge_path = knowledge_path

    def _collection(self, *, create: bool = False) -> "Collection":
        import chromadb

        if not create and not (self.chroma_path / "chroma.sqlite3").is_file():
            raise FileNotFoundError("Chroma index is missing")
        client = chromadb.PersistentClient(path=str(self.chroma_path))
        if create:
            return client.get_or_create_collection(
                COLLECTION, embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
            )
        return client.get_collection(COLLECTION, embedding_function=None)

    def ingest(self) -> int:
        chunks = read_chunks(self.knowledge_path)
        if not chunks:
            raise ValueError("No knowledge chunks found")
        collection = self._collection(create=True)
        ids = [chunk.key for chunk in chunks]
        unique = dict(zip(ids, chunks))
        collection.upsert(
            ids=list(unique), embeddings=[embedding(chunk.text) for chunk in unique.values()],
            documents=[chunk.text for chunk in unique.values()],
            metadatas=[{"source": chunk.source} for chunk in unique.values()],
        )
        stale = set(collection.get(include=[])["ids"]).difference(unique)
        if stale:
            collection.delete(ids=sorted(stale))
        return len(unique)

    def health(self) -> dict[str, object]:
        try:
            count = self._collection().count()
            if count:
                return {"status": "ok", "backend": "chromadb", "chunks": count}
        except Exception:
            logger.debug("Chroma health check failed", exc_info=True)
        try:
            count = len(read_chunks(self.knowledge_path))
        except OSError:
            count = 0
        return {"status": "degraded" if count else "unavailable", "backend": "tfidf", "chunks": count}

    def search(self, query: str, top_k: int = 3) -> tuple[list[PolicyHit], str]:
        query = expand_query(query)
        query_terms = set(terms(query))
        if not query_terms:
            return [], "none"
        try:
            collection = self._collection()
            count = collection.count()
            if not count:
                raise LookupError("Chroma index is empty")
            result = collection.query(
                query_embeddings=[embedding(query)], n_results=min(count, top_k * 3),
                include=["documents", "metadatas", "distances"],
            )
            candidates = [
                hit(Chunk(str(meta["source"]), doc), max(0.0, min(1.0, 1 - distance)))
                for doc, meta, distance in zip(
                    result["documents"][0], result["metadatas"][0], result["distances"][0]
                )
                if query_terms.intersection(terms(doc))
            ]
            matches = self._relevant(candidates, top_k)
            if matches:
                return matches, "chromadb"
        except Exception:
            logger.debug("Using TF-IDF fallback", exc_info=True)
        return self._relevant(rank_tfidf(query, read_chunks(self.knowledge_path)), top_k), "tfidf"

    @staticmethod
    def _relevant(candidates: list[PolicyHit], top_k: int) -> list[PolicyHit]:
        if not candidates:
            return []
        threshold = max(0.12, candidates[0].score * 0.6)
        return [item for item in candidates if item.score >= threshold][:top_k]
