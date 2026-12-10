"""Episode metadata derived from the reddwarfsubs folder layout.

Layout: ``<NN> - <Series label>/<NN>-<EE> <Title>.srt``, e.g.
``01 - Series I/01-01 The End.srt``.
"""

import re
from dataclasses import dataclass
from pathlib import Path

_SERIES_DIR = re.compile(r"^(\d+)\s*-\s*(.+)$")
_EPISODE_FILE = re.compile(r"^(\d+)-(\d+)\s+(.+)$")


@dataclass(frozen=True)
class Episode:
    """One episode of the show."""

    series: int
    series_label: str
    number: int
    title: str

    @property
    def code(self) -> str:
        """Series-episode code, e.g. ``01-01``."""
        return f"{self.series:02d}-{self.number:02d}"


def episode_from_path(path: Path) -> Episode | None:
    """Return the episode a subtitle file belongs to, or None if the path doesn't match."""
    series = _SERIES_DIR.match(path.parent.name)
    episode = _EPISODE_FILE.match(path.stem)
    if not series or not episode:
        return None
    return Episode(
        series=int(series.group(1)),
        series_label=series.group(2).strip(),
        number=int(episode.group(2)),
        title=episode.group(3).strip(),
    )
