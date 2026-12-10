"""Tests for the SQLite dialogue store."""

from pathlib import Path

import numpy as np

from reddwarf.corpus.chunker import Chunk
from reddwarf.corpus.episodes import Episode
from reddwarf.store import Store

EP1 = Episode(series=1, series_label="Series I", number=1, title="The End")
EP2 = Episode(series=1, series_label="Series I", number=6, title="Me2")


def _store() -> Store:
    store = Store(":memory:")
    store.add_chunks(
        [
            Chunk(EP1, 65_040, 70_000, "Have you ever been hit over the head with a mallet?"),
            Chunk(EP2, 1_000, 5_000, "The gazpacho soup was meant to be served cold."),
            Chunk(EP2, 9_000, 12_000, "Smeg! Rimmer's diary is open again."),
        ]
    )
    return store


def test_store_roundtrip() -> None:
    store = _store()
    assert store.count_chunks() == 3
    assert store.count_episodes() == 2
    got = store.get_chunks([3, 1])
    assert [c.id for c in got] == [3, 1]
    assert got[1].chunk.text.startswith("Have you ever")
    assert got[1].chunk.episode == EP1
    assert got[1].citation == "Series I · The End (01-01) @ 00:01:05"


def test_store_creates_parent_dir(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "db.sqlite"
    Store(path).close()
    assert path.exists()


def test_keyword_search_finds_phrase() -> None:
    assert _store().keyword_search("gazpacho", limit=5)[0] == 2


def test_keyword_search_tolerates_fts_syntax() -> None:
    store = _store()
    for query in ["Rimmer's", '"smeg"', "AND", "*", "-x", "(", "NEAR(", "", "   "]:
        store.keyword_search(query, limit=5)
    assert 3 in store.keyword_search("Rimmer's diary", limit=5)


def test_embeddings_per_model() -> None:
    store = _store()
    store.set_embeddings("a", [(1, [3.0, 4.0]), (2, [1.0, 0.0])])
    assert {c.id for c in store.chunks_missing_embeddings("a")} == {3}
    assert {c.id for c in store.chunks_missing_embeddings("b")} == {1, 2, 3}
    ids, matrix = store.embedding_matrix("a")
    assert ids == [1, 2]
    assert matrix.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(matrix, axis=1), [1.0, 1.0], rtol=1e-6)
    np.testing.assert_allclose(matrix[0], [0.6, 0.8], rtol=1e-6)


def test_embedding_matrix_empty() -> None:
    ids, matrix = _store().embedding_matrix("none")
    assert ids == []
    assert matrix.shape[0] == 0


def test_reset_clears_everything() -> None:
    store = _store()
    store.set_embeddings("a", [(1, [1.0, 0.0])])
    store.reset()
    assert store.count_chunks() == 0
    assert store.keyword_search("gazpacho", limit=5) == []
    assert store.embedding_matrix("a")[0] == []
