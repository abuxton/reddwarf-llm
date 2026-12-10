"""SQLite store for dialogue chunks: keyword index (FTS5) and per-model embeddings."""

import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from .corpus.chunker import Chunk
from .corpus.episodes import Episode
from .corpus.srt import format_timestamp

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    series INTEGER NOT NULL,
    series_label TEXT NOT NULL,
    episode_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL,
    text TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, tokenize = 'porter unicode61');
CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id INTEGER NOT NULL REFERENCES chunks(id),
    model TEXT NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (chunk_id, model)
);
"""

_CHUNK_COLUMNS = "id, series, series_label, episode_number, title, start_ms, end_ms, text"

Matrix = npt.NDArray[np.float32]


@dataclass(frozen=True)
class StoredChunk:
    """A chunk with its database id."""

    id: int
    chunk: Chunk

    @property
    def citation(self) -> str:
        """Human-readable source, e.g. ``Series I · The End (01-01) @ 00:01:05``."""
        ep = self.chunk.episode
        when = format_timestamp(self.chunk.start_ms)
        return f"{ep.series_label} · {ep.title} ({ep.code}) @ {when}"


def _row_to_stored(row: tuple[int, int, str, int, str, int, int, str]) -> StoredChunk:
    id_, series, label, number, title, start, end, text = row
    episode = Episode(series=series, series_label=label, number=number, title=title)
    return StoredChunk(id=id_, chunk=Chunk(episode, start, end, text))


def _fts_query(query: str) -> str:
    """Quote every word so user text can never be read as FTS5 syntax."""
    return " OR ".join(f'"{token}"' for token in re.findall(r"\w+", query))


class Store:
    """Local SQLite database of dialogue chunks."""

    def __init__(self, path: str | Path) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    def reset(self) -> None:
        """Delete all chunks and embeddings."""
        with self._db:
            self._db.execute("DELETE FROM embeddings")
            self._db.execute("DELETE FROM chunks_fts")
            self._db.execute("DELETE FROM chunks")

    def add_chunks(self, chunks: Sequence[Chunk]) -> int:
        """Insert chunks; returns how many were added."""
        with self._db:
            for c in chunks:
                ep = c.episode
                cur = self._db.execute(
                    "INSERT INTO chunks (series, series_label, episode_number, title, start_ms,"
                    " end_ms, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (ep.series, ep.series_label, ep.number, ep.title, c.start_ms, c.end_ms, c.text),
                )
                self._db.execute(
                    "INSERT INTO chunks_fts (rowid, text) VALUES (?, ?)", (cur.lastrowid, c.text)
                )
        return len(chunks)

    def count_chunks(self) -> int:
        return int(self._db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])

    def count_episodes(self) -> int:
        row = self._db.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT series, episode_number FROM chunks)"
        ).fetchone()
        return int(row[0])

    def chunks_missing_embeddings(self, model: str) -> list[StoredChunk]:
        rows = self._db.execute(
            f"SELECT {_CHUNK_COLUMNS} FROM chunks WHERE id NOT IN"
            " (SELECT chunk_id FROM embeddings WHERE model = ?) ORDER BY id",
            (model,),
        ).fetchall()
        return [_row_to_stored(r) for r in rows]

    def set_embeddings(self, model: str, items: Sequence[tuple[int, Sequence[float]]]) -> None:
        with self._db:
            self._db.executemany(
                "INSERT OR REPLACE INTO embeddings (chunk_id, model, vector) VALUES (?, ?, ?)",
                [(cid, model, np.asarray(vec, dtype=np.float32).tobytes()) for cid, vec in items],
            )

    def embedding_matrix(self, model: str) -> tuple[list[int], Matrix]:
        """All embeddings for ``model`` as L2-normalised rows, with their chunk ids."""
        rows = self._db.execute(
            "SELECT chunk_id, vector FROM embeddings WHERE model = ? ORDER BY chunk_id", (model,)
        ).fetchall()
        if not rows:
            return [], np.zeros((0, 0), dtype=np.float32)
        matrix = np.stack([np.frombuffer(v, dtype=np.float32) for _, v in rows])
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        normalised: Matrix = (matrix / np.where(norms == 0, 1, norms)).astype(np.float32)
        return [int(cid) for cid, _ in rows], normalised

    def keyword_search(self, query: str, limit: int) -> list[int]:
        """Chunk ids matching any word of ``query``, best (BM25) first."""
        match = _fts_query(query)
        if not match:
            return []
        rows = self._db.execute(
            "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts)"
            " LIMIT ?",
            (match, limit),
        ).fetchall()
        return [int(r[0]) for r in rows]

    def get_chunks(self, ids: Sequence[int]) -> list[StoredChunk]:
        """Fetch chunks by id, in the order given (unknown ids are skipped)."""
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        rows = self._db.execute(
            f"SELECT {_CHUNK_COLUMNS} FROM chunks WHERE id IN ({marks})", list(ids)
        ).fetchall()
        by_id = {r[0]: _row_to_stored(r) for r in rows}
        return [by_id[i] for i in ids if i in by_id]
