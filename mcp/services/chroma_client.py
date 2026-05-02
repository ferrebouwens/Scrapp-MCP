"""
Async ChromaDB Client Service

Wraps ChromaDB for vector operations per namespace.
"""

from __future__ import annotations

import os
from typing import Any, List, Optional

import chromadb
from chromadb.api.types import QueryResult
from chromadb.config import Settings

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

CHROMA_HOST: str = os.environ.get("CHROMA_HOST", "chroma")
CHROMA_PORT: int = int(os.environ.get("CHROMA_PORT", "8000"))

# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

class ChromaService:
    """Async-capable ChromaDB wrapper."""

    def __init__(
        self,
        host: str = CHROMA_HOST,
        port: int = CHROMA_PORT,
    ) -> None:
        self.host = host
        self.port = port
        self._client: Optional[chromadb.HttpClient] = None

    @property
    def client(self) -> chromadb.HttpClient:
        if self._client is None:
            self._client = chromadb.HttpClient(
                host=self.host,
                port=self.port,
                settings=Settings(anonymized_telemetry=False),
            )
        return self._client

    def collection_name(self, namespace: str) -> str:
        return f"research_{namespace}"

    def get_or_create_collection(
        self,
        namespace: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> Any:
        name = self.collection_name(namespace)
        return self.client.get_or_create_collection(
            name=name,
            metadata=metadata,
        )

    def get_collection(self, namespace: str) -> Any:
        name = self.collection_name(namespace)
        return self.client.get_collection(name=name)

    def delete_collection(self, namespace: str) -> None:
        name = self.collection_name(namespace)
        try:
            self.client.delete_collection(name=name)
        except Exception:
            pass

    def query(
        self,
        namespace: str,
        query_embeddings: List[List[float]],
        n_results: int = 10,
        where: Optional[dict[str, Any]] = None,
        include: Optional[List[str]] = None,
    ) -> QueryResult:
        collection = self.get_collection(namespace)
        kwargs: dict[str, Any] = {
            "query_embeddings": query_embeddings,
            "n_results": n_results,
        }
        if where is not None:
            kwargs["where"] = where
        if include is not None:
            kwargs["include"] = include
        return collection.query(**kwargs)

    def add(
        self,
        namespace: str,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[dict[str, Any]],
    ) -> None:
        collection = self.get_or_create_collection(namespace)
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def delete_where(self, namespace: str, job_id: str) -> None:
        collection = self.get_collection(namespace)
        collection.delete(where={"job_id": job_id})

    def count(self, namespace: str) -> int:
        collection = self.get_collection(namespace)
        return collection.count()

    def peek(self, namespace: str, n: int = 5) -> QueryResult:
        collection = self.get_collection(namespace)
        return collection.peek(n)


# Singleton instance
chroma = ChromaService()
