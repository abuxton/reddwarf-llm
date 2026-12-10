"""Tests for ingesting a subtitle folder into the store."""

from pathlib import Path

import pytest

from reddwarf.ingest import ingest_corpus
from reddwarf.store import Store

FIXTURE_SUBS = Path(__file__).parent.parent / "fixtures" / "subs"


def test_ingest_fixture_corpus() -> None:
    store = Store(":memory:")
    report = ingest_corpus(FIXTURE_SUBS, store)
    assert report.episodes == 1
    assert report.chunks == store.count_chunks() > 0
    assert [p.name for p in report.skipped] == ["notes.srt"]
    assert store.keyword_search("gazpacho", limit=3)


def test_ingest_twice_replaces() -> None:
    store = Store(":memory:")
    ingest_corpus(FIXTURE_SUBS, store)
    first = store.count_chunks()
    ingest_corpus(FIXTURE_SUBS, store)
    assert store.count_chunks() == first


def test_ingest_missing_dir(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make data"):
        ingest_corpus(tmp_path / "missing", Store(":memory:"))
