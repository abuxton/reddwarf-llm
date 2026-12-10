"""Tests for building the embedding index and hybrid search."""

import pytest

from reddwarf.corpus.chunker import Chunk
from reddwarf.corpus.episodes import Episode
from reddwarf.retrieval import IndexNotBuiltError, Retriever, build_index
from reddwarf.store import Store
from tests.fakes import FakeEmbedder

EP = Episode(series=1, series_label="Series I", number=1, title="The End")
TEXTS = [
    "Another curry tonight, the vindaloo kind.",
    "The gazpacho soup was served cold on purpose.",
    "The hologram computer needs a reboot.",
    "Engine room report: all quiet.",
    "Mind the skutters in corridor 159.",
]


def _store() -> Store:
    store = Store(":memory:")
    store.add_chunks([Chunk(EP, i * 1000, i * 1000 + 900, t) for i, t in enumerate(TEXTS)])
    return store


def test_build_index_embeds_all() -> None:
    store, embedder = _store(), FakeEmbedder()
    progress: list[tuple[int, int]] = []
    count = build_index(
        store, embedder, "m", batch_size=2, progress=lambda d, t: progress.append((d, t))
    )
    assert count == 5
    assert [len(c) for c in embedder.embed_calls] == [2, 2, 1]
    assert progress[-1] == (5, 5)
    assert store.chunks_missing_embeddings("m") == []


def test_build_index_only_embeds_missing() -> None:
    store, embedder = _store(), FakeEmbedder()
    build_index(store, embedder, "m")
    assert build_index(store, embedder, "m") == 0
    assert build_index(store, embedder, "other-model") == 5


def test_search_prefers_relevant_chunk() -> None:
    store, embedder = _store(), FakeEmbedder()
    build_index(store, embedder, "m")
    results = Retriever(store, embedder, "m").search("Tell me about the soup", k=3)
    assert results[0].chunk.text == TEXTS[1]


def test_search_keyword_rescues_rare_word() -> None:
    store, embedder = _store(), FakeEmbedder()
    build_index(store, embedder, "m")
    # "skutters" is not in the fake embedder's vocabulary; only keyword search can find it.
    results = Retriever(store, embedder, "m").search("skutters", k=2)
    assert TEXTS[4] in [r.chunk.text for r in results]


def test_search_without_index_raises() -> None:
    with pytest.raises(IndexNotBuiltError, match="make index"):
        Retriever(_store(), FakeEmbedder(), "m").search("soup")


def test_search_returns_at_most_k() -> None:
    store, embedder = _store(), FakeEmbedder()
    build_index(store, embedder, "m")
    assert len(Retriever(store, embedder, "m").search("the", k=2)) == 2
