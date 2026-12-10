"""Load a folder of Red Dwarf subtitle files into the store."""

from dataclasses import dataclass, field
from pathlib import Path

from .corpus.chunker import chunk_cues
from .corpus.episodes import episode_from_path
from .corpus.srt import parse_srt
from .store import Store


@dataclass(frozen=True)
class IngestReport:
    """What an ingest run did."""

    episodes: int
    chunks: int
    skipped: list[Path] = field(default_factory=list)


def ingest_corpus(
    subs_dir: Path,
    store: Store,
    max_chars: int = 800,
    overlap: int = 2,
    scene_gap_ms: int = 8000,
) -> IngestReport:
    """Replace the store's contents with every episode found under ``subs_dir``.

    Files whose path doesn't look like ``NN - Series/NN-EE Title.srt`` are skipped.

    Raises:
        FileNotFoundError: if ``subs_dir`` doesn't exist.
    """
    if not subs_dir.is_dir():
        raise FileNotFoundError(
            f"Subtitle folder not found: {subs_dir}. Run `make data` to fetch the subtitles."
        )

    store.reset()
    episodes = chunks = 0
    skipped: list[Path] = []
    for path in sorted(subs_dir.rglob("*.srt")):
        episode = episode_from_path(path)
        if episode is None:
            skipped.append(path)
            continue
        cues = parse_srt(path.read_text(encoding="utf-8-sig", errors="replace"))
        chunks += store.add_chunks(chunk_cues(cues, episode, max_chars, overlap, scene_gap_ms))
        episodes += 1
    return IngestReport(episodes=episodes, chunks=chunks, skipped=skipped)
