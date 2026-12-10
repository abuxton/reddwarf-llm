"""Group subtitle cues into scene-sized chunks for search."""

from collections.abc import Sequence
from dataclasses import dataclass

from .episodes import Episode
from .srt import Cue


@dataclass(frozen=True)
class Chunk:
    """A run of consecutive dialogue from one episode."""

    episode: Episode
    start_ms: int
    end_ms: int
    text: str


def _joined_len(cues: Sequence[Cue]) -> int:
    return sum(len(c.text) for c in cues) + max(len(cues) - 1, 0)


def chunk_cues(
    cues: Sequence[Cue],
    episode: Episode,
    max_chars: int = 800,
    overlap: int = 2,
    scene_gap_ms: int = 8000,
) -> list[Chunk]:
    """Split cues into chunks of at most ``max_chars`` (a single longer cue stands alone).

    A silence of ``scene_gap_ms`` or more starts a fresh chunk. When a chunk is split only
    because it is full, the next one repeats its last ``overlap`` cues for context.
    """
    chunks: list[Chunk] = []
    current: list[Cue] = []

    def flush() -> None:
        chunks.append(
            Chunk(
                episode=episode,
                start_ms=current[0].start_ms,
                end_ms=current[-1].end_ms,
                text="\n".join(c.text for c in current),
            )
        )

    for cue in cues:
        if current and cue.start_ms - current[-1].end_ms >= scene_gap_ms:
            flush()
            current = []
        elif current and _joined_len([*current, cue]) > max_chars:
            flush()
            # Keep fewer cues than the chunk had, so every chunk adds something new.
            current = current[-overlap:] if 0 < overlap < len(current) else []
            while current and _joined_len([*current, cue]) > max_chars:
                current.pop(0)
        current.append(cue)

    if current:
        flush()
    return chunks
