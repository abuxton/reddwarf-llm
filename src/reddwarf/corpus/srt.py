"""Parse SRT subtitle files into clean dialogue cues."""

import re
from dataclasses import dataclass

_TIMESTAMP = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
# Parenthesised text with no lowercase letters is a stage direction: (SIGHS), (DRAMATIC MUSIC)
_STAGE_DIRECTION = re.compile(r"\([^()a-z]*\)")


@dataclass(frozen=True)
class Cue:
    """One subtitle cue: a time range and its cleaned dialogue.

    Separate speakers within a cue (``- line`` in the source) are joined with newlines.
    """

    start_ms: int
    end_ms: int
    text: str


def _to_ms(h: str, m: str, s: str, ms: str) -> int:
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms.ljust(3, "0"))


def _clean_line(line: str) -> str:
    line = _STAGE_DIRECTION.sub("", line).replace("#", "")
    return re.sub(r"\s+", " ", line).strip()


def _clean_text(lines: list[str]) -> str:
    turns: list[str] = []
    for raw in lines:
        new_turn = raw.lstrip().startswith("-")
        line = _clean_line(raw.lstrip().removeprefix("-") if new_turn else raw)
        if not line:
            continue
        if new_turn or not turns:
            turns.append(line)
        else:
            turns[-1] = f"{turns[-1]} {line}"
    return "\n".join(turns)


def parse_srt(text: str) -> list[Cue]:
    """Parse SRT text into cues, dropping malformed blocks and cues left empty after cleaning."""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        for i, line in enumerate(lines[:2]):
            match = _TIMESTAMP.search(line)
            if match:
                body = _clean_text(lines[i + 1 :])
                if body:
                    g = match.groups()
                    cues.append(Cue(_to_ms(*g[:4]), _to_ms(*g[4:]), body))
                break
    return cues


def format_timestamp(ms: int) -> str:
    """Format milliseconds as ``HH:MM:SS``."""
    seconds = ms // 1000
    return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
