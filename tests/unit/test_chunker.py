"""Tests for grouping subtitle cues into chunks."""

from reddwarf.corpus.chunker import chunk_cues
from reddwarf.corpus.episodes import Episode
from reddwarf.corpus.srt import Cue

EP = Episode(series=1, series_label="Series I", number=1, title="The End")


def _cues(n: int, length: int = 100, step_ms: int = 1000) -> list[Cue]:
    return [
        Cue(start_ms=i * step_ms, end_ms=i * step_ms + 900, text=f"{i:02d}".ljust(length, "x"))
        for i in range(n)
    ]


def test_chunk_respects_max_chars() -> None:
    cues = _cues(20)
    chunks = chunk_cues(cues, EP, max_chars=450, overlap=2)
    assert all(len(c.text) <= 450 for c in chunks)
    covered = {line for c in chunks for line in c.text.split("\n")}
    assert covered == {c.text for c in cues}
    assert all(c.episode == EP for c in chunks)


def test_chunk_overlap_on_size_break() -> None:
    cues = _cues(10)
    first, second = chunk_cues(cues, EP, max_chars=450, overlap=2)[:2]
    assert second.text.split("\n")[:2] == first.text.split("\n")[-2:]


def test_chunk_breaks_on_gap_without_overlap() -> None:
    cues = [
        Cue(0, 1000, "before the gap"),
        Cue(1500, 2000, "still before"),
        Cue(12_000, 13_000, "after the gap"),
    ]
    chunks = chunk_cues(cues, EP, max_chars=800, overlap=2, scene_gap_ms=8000)
    assert [c.text for c in chunks] == ["before the gap\nstill before", "after the gap"]
    assert (chunks[0].start_ms, chunks[0].end_ms) == (0, 2000)
    assert (chunks[1].start_ms, chunks[1].end_ms) == (12_000, 13_000)


def test_chunk_single_long_cue() -> None:
    chunks = chunk_cues([Cue(0, 1000, "y" * 2000)], EP, max_chars=800)
    assert len(chunks) == 1
    assert chunks[0].text == "y" * 2000


def test_chunk_large_overlap_still_progresses() -> None:
    chunks = chunk_cues(_cues(12), EP, max_chars=250, overlap=5)
    assert 0 < len(chunks) <= 12


def test_chunk_empty() -> None:
    assert chunk_cues([], EP) == []
