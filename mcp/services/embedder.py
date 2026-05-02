"""
Embedding Service

Primary: Ollama (embed-gemma:300m)
Fallback: sentence-transformers (all-MiniLM-L6-v2)
"""

from __future__ import annotations

import os
from typing import List, Optional

import httpx

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

OLLAMA_HOST: str = os.environ.get("OLLAMA_HOST", "http://ollama:11434")
DEFAULT_EMBED_MODEL: str = os.environ.get("DEFAULT_EMBED_MODEL", "embed-gemma:300m")
EMBED_FALLBACK_MODEL: str = os.environ.get("EMBED_FALLBACK_MODEL", "all-MiniLM-L6-v2")
EMBED_BATCH_SIZE: int = int(os.environ.get("EMBED_BATCH_SIZE", "32"))

# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class EmbedderService:
    """Async embedding service with Ollama primary + sentence-transformers fallback."""

    def __init__(
        self,
        ollama_host: str = OLLAMA_HOST,
        default_model: str = DEFAULT_EMBED_MODEL,
        fallback_model: str = EMBED_FALLBACK_MODEL,
        batch_size: int = EMBED_BATCH_SIZE,
    ) -> None:
        self.ollama_host = ollama_host.rstrip("/")
        self.default_model = default_model
        self.fallback_model = fallback_model
        self.batch_size = batch_size
        self._fallback: Optional[Any] = None
        self._ollama_available: Optional[bool] = None

    async def _ollama_embed(self, texts: List[str], model: str) -> List[List[float]]:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self.ollama_host}/api/embed",
                json={"model": model, "input": texts},
            )
            response.raise_for_status()
            data = response.json()
            return data["embeddings"]

    def _fallback_embed(self, texts: List[str]) -> List[List[float]]:
        if self._fallback is None:
            from sentence_transformers import SentenceTransformer
            self._fallback = SentenceTransformer(self.fallback_model)
        return self._fallback.encode(texts, convert_to_numpy=True).tolist()

    async def embed(
        self,
        texts: List[str],
        model: Optional[str] = None,
    ) -> List[List[float]]:
        """Embed texts using Ollama if available, else sentence-transformers."""
        model = model or self.default_model

        # Try Ollama first
        if self._ollama_available is not False:
            try:
                embeddings = await self._ollama_embed(texts, model)
                self._ollama_available = True
                return embeddings
            except Exception:
                self._ollama_available = False

        # Fallback to sentence-transformers
        return self._fallback_embed(texts)

    async def embed_query(self, text: str, model: Optional[str] = None) -> List[float]:
        """Embed a single query string."""
        embeddings = await self.embed([text], model=model)
        return embeddings[0]

    async def health_check(self) -> bool:
        """Check if Ollama is reachable."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.ollama_host}/api/tags")
                return response.status_code == 200
        except Exception:
            return False


# Singleton instance
embedder = EmbedderService()
