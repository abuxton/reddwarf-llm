"""Embedding index and hybrid (keyword + vector) search over the dialogue store."""

from collections.abc import Callable

import numpy as np

from .ollama import Embedder
from .store import Store, StoredChunk

CANDIDATES = 30  # per search method, before fusion
RRF_K = 60  # reciprocal rank fusion constant


class IndexNotBuiltError(RuntimeError):
    """No embeddings exist for the configured model."""


def build_index(
    store: Store,
    embedder: Embedder,
    model: str,
    batch_size: int = 64,
    progress: Callable[[int, int], None] | None = None,
) -> int:
    """Embed every chunk that has no embedding for ``model`` yet; returns how many."""
    missing = store.chunks_missing_embeddings(model)
    for start in range(0, len(missing), batch_size):
        batch = missing[start : start + batch_size]
        vectors = embedder.embed(model, [c.chunk.text for c in batch])
        store.set_embeddings(model, list(zip([c.id for c in batch], vectors, strict=True)))
        if progress:
            progress(start + len(batch), len(missing))
    return len(missing)


class Retriever:
    """Finds the dialogue chunks most relevant to a question."""

    def __init__(self, store: Store, embedder: Embedder, embed_model: str) -> None:
        self.store = store
        self.embedder = embedder
        self.embed_model = embed_model

    def search(self, query: str, k: int = 6) -> list[StoredChunk]:
        """Top ``k`` chunks by reciprocal rank fusion of vector and keyword rankings.

        Raises:
            IndexNotBuiltError: if no embeddings exist for the embed model.
        """
        ids, matrix = self.store.embedding_matrix(self.embed_model)
        if not ids:
            raise IndexNotBuiltError(
                f"No search index for embedding model '{self.embed_model}'. "
                "Run `make index` first."
            )

        query_vec = np.asarray(self.embedder.embed(self.embed_model, [query])[0], np.float32)
        norm = float(np.linalg.norm(query_vec))
        scores = matrix @ (query_vec / norm) if norm else np.zeros(len(ids), np.float32)
        vector_ranked = [ids[i] for i in np.argsort(-scores)[:CANDIDATES]]
        keyword_ranked = self.store.keyword_search(query, CANDIDATES)

        fused: dict[int, float] = {}
        for ranking in (vector_ranked, keyword_ranked):
            for rank, chunk_id in enumerate(ranking):
                fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank + 1)
        best = sorted(fused, key=lambda cid: fused[cid], reverse=True)[:k]
        return self.store.get_chunks(best)
