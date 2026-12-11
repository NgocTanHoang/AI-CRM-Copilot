"""Policy ingestion and retrieval using Qdrant with offline Vietnamese features."""
import hashlib
import re
import unicodedata
from pathlib import Path
from threading import RLock
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse
from app.config import Config
from app.services.document_parser import DocumentContentError, parse

DIMENSIONS = 1024


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
                   if not unicodedata.combining(c))


def embed(text: str) -> list[float]:
    words = re.findall(r"[a-z0-9]+", fold(text))
    vector = [0.0] * DIMENSIONS
    for term in words + [a + " " + b for a, b in zip(words, words[1:])]:
        index = int.from_bytes(hashlib.blake2b(term.encode(), digest_size=4).digest(), "big")
        vector[index % DIMENSIONS] += 2 if " " in term else 1
    return vector


def chunk_sections(text: str, *, markdown: bool = False, pdf: bool = False) -> list[str]:
    sections = []
    heading = ""
    for paragraph in re.split(r"\n\s*\n|\n(?=#)" if markdown else r"\n\s*\n", text.strip()):
        first, _, body = paragraph.partition("\n")
        if markdown and re.match(r"^#{1,6}\s+", first):
            heading, paragraph = first.lstrip("# "), body
        elif pdf and re.fullmatch(r"\[Trang \d+\]", first):
            heading, paragraph = first, body
        # Slice by token offsets to retain table row breaks, separators and PDF layout.
        words = list(re.finditer(r"\S+", paragraph))
        for start in range(0, len(words), 85):
            end = min(start + 100, len(words))
            piece = paragraph[words[start].start():words[end - 1].end()]
            sections.append((heading + "\n" + piece).strip())
            if end == len(words):
                break
    return sections


class PolicyIndex:
    def __init__(self, config: Config):
        self.config = config
        self.collection = config.qdrant_collection
        self.client = None
        self.lock = RLock()

    def open(self) -> QdrantClient:
        if self.client is None:
            if self.config.qdrant_url:
                self.client = QdrantClient(url=self.config.qdrant_url, api_key=self.config.qdrant_api_key.get_secret_value(), timeout=12)
            else:
                self.config.qdrant_path.parent.mkdir(parents=True, exist_ok=True)
                self.client = QdrantClient(path=str(self.config.qdrant_path))
        return self.client

    def close(self):
        if self.client is not None:
            self.client.close()
            self.client = None

    def chunks(self, source: str | None = None) -> list[dict]:
        with self.lock:
            client = self.open()
            if not client.collection_exists(self.collection):
                return []
            offset, chunks = None, []
            while True:
                points, offset = client.scroll(self.collection, scroll_filter=self._filter(source),
                                               offset=offset, limit=100, with_payload=True)
                chunks.extend(point.payload for point in points if point.payload)
                if offset is None:
                    return sorted(chunks, key=lambda item: (item["source_file"], item["chunk_index"]))

    @staticmethod
    def _filter(source: str | None):
        return models.Filter(must=[models.FieldCondition(key="source_file", match=models.MatchValue(value=source))]) if source else None

    def _ensure_collection(self, client: QdrantClient) -> None:
        if not client.collection_exists(self.collection):
            client.create_collection(
                self.collection,
                vectors_config=models.VectorParams(size=DIMENSIONS, distance=models.Distance.COSINE),
            )
        if self.config.qdrant_url:
            # Qdrant Cloud strict mode requires indexes for filters on reads and writes.
            existing = client.get_collection(self.collection).payload_schema or {}
            for field, schema in (
                ("source_file", models.PayloadSchemaType.KEYWORD),
                ("chunk_index", models.PayloadSchemaType.INTEGER),
            ):
                if field not in existing:
                    client.create_payload_index(
                        self.collection, field_name=field, field_schema=schema, wait=True,
                    )

    def index(self, name: str, raw: bytes) -> int:
        text = parse(name, raw)
        suffix = Path(name).suffix.lower()
        sections = chunk_sections(text, markdown=suffix == ".md", pdf=suffix == ".pdf")
        if not sections:
            raise DocumentContentError("Tài liệu không có văn bản để lập chỉ mục.")
        with self.lock:
            client = self.open()
            self._ensure_collection(client)
            points = [models.PointStruct(id=str(uuid5(NAMESPACE_URL, f"{name}:{i}")), vector=embed(content),
                      payload={"source_file": name, "chunk_index": i, "content": content})
                      for i, content in enumerate(sections)]
            client.upsert(self.collection, points, wait=True)
            client.delete(self.collection, models.FilterSelector(filter=models.Filter(
                must=[*self._filter(name).must, models.FieldCondition(key="chunk_index", range=models.Range(gte=len(points)))])), wait=True)
            return len(points)

    def delete(self, name: str):
        with self.lock:
            self.open().delete(self.collection, models.FilterSelector(filter=self._filter(name)), wait=True)

    def search(self, query: str, top_k: int) -> list[dict]:
        with self.lock:
            client = self.open()
            try:
                points = client.query_points(self.collection, query=embed(query), limit=top_k,
                                             with_payload=True, score_threshold=0.15).points
            except UnexpectedResponse as exc:
                if exc.status_code == 404:
                    return []
                raise
            except ValueError:
                if not client.collection_exists(self.collection):
                    return []
                raise
            return self._hits(points)

    @staticmethod
    def _hits(points):
        return [{**point.payload, "similarity_score": round(point.score, 5)} for point in points if point.payload]

    def search_parts(self, queries: list[str], limit: int) -> list[list[dict]]:
        if len(queries) == 1:
            return [self.search(queries[0], limit)]
        requests = [models.QueryRequest(query=embed(query), limit=limit, with_payload=True,
                                       score_threshold=0.15) for query in queries]
        with self.lock:
            client = self.open()
            try:
                results = client.query_batch_points(self.collection, requests=requests)
            except UnexpectedResponse as exc:
                if exc.status_code == 404:
                    return [[] for _ in queries]
                raise
            except ValueError:
                if not client.collection_exists(self.collection):
                    return [[] for _ in queries]
                raise
            return [self._hits(result.points) for result in results]
