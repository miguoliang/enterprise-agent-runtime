"""Milvus adapter. Offline tests never import pymilvus unless configured."""

from __future__ import annotations

from typing import Any

from enterprise_agent_runtime.exceptions import RetrievalError
from enterprise_agent_runtime.rag.vector import embed


class MilvusVectorStore:
    name = "milvus"

    def __init__(
        self,
        uri: str,
        collection: str = "ear_chunks",
        dim: int = 256,
    ) -> None:
        self.uri = uri
        self.collection_name = collection
        self.dim = dim
        self._collection: Any = None

    def connect(self) -> None:  # pragma: no cover - requires milvus
        try:
            from pymilvus import Collection, connections
        except ImportError as exc:
            raise RetrievalError("pymilvus is not installed; `pip install .[vector]`") from exc
        connections.connect(alias="default", uri=self.uri)
        self._collection = Collection(self.collection_name)

    def search(self, query: str, top_k: int = 8) -> list[dict[str, Any]]:  # pragma: no cover
        if self._collection is None:
            self.connect()
        vector = embed(query, self.dim)
        results = self._collection.search(
            data=[vector],
            anns_field="embedding",
            param={"metric_type": "IP", "params": {"nprobe": 8}},
            limit=top_k,
            output_fields=["text", "doc_id", "chunk_id"],
        )
        hits = []
        for hit in results[0]:
            hits.append(
                {
                    "id": hit.id,
                    "score": float(hit.score),
                    "doc_id": hit.entity.get("doc_id"),
                    "chunk_id": hit.entity.get("chunk_id"),
                    "text": hit.entity.get("text"),
                }
            )
        return hits
