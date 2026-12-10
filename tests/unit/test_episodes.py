"""Tests for deriving episode metadata from subtitle file paths."""

from pathlib import Path

from reddwarf.corpus.episodes import Episode, episode_from_path


def test_episode_from_path() -> None:
    ep = episode_from_path(Path("subs/01 - Series I/01-01 The End.srt"))
    assert ep == Episode(series=1, series_label="Series I", number=1, title="The End")
    assert ep is not None and ep.code == "01-01"


def test_episode_from_path_special_series() -> None:
    ep = episode_from_path(Path("09 - Back to Earth/09-02 Back To Earth - Part 2.srt"))
    assert ep == Episode(
        series=9, series_label="Back to Earth", number=2, title="Back To Earth - Part 2"
    )


def test_episode_from_path_not_an_episode() -> None:
    assert episode_from_path(Path("random/notes.srt")) is None
    assert episode_from_path(Path("01 - Series I/notes.srt")) is None
