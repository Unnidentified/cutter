"""SRT parsing, re-based onto a clip's timeline."""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple


class Cue(NamedTuple):
    start: float
    end: float
    text: str


_TIMING = re.compile(
    r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)"
)
_TAGS = re.compile(r"<[^>]+>|\{\\[^}]*\}")


def _seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 10 ** len(ms)


def parse_srt_text(text: str, offset: float, duration: float) -> list[Cue]:
    """Return the cues that overlap ``[offset, offset + duration]``, shifted so the clip starts at 0."""
    cues: list[Cue] = []
    for block in re.split(r"\r?\n\r?\n", text.strip()):
        lines = block.splitlines()
        if len(lines) < 3:
            continue
        timing = _TIMING.match(lines[1])
        if not timing:
            continue
        groups = timing.groups()
        start = _seconds(*groups[:4]) - offset
        end = _seconds(*groups[4:]) - offset
        if end <= 0 or start >= duration:
            continue
        body = _TAGS.sub("", "\n".join(lines[2:])).strip()
        if body:
            cues.append(Cue(max(0.0, start), min(end, duration), body))
    return cues


def parse_srt(path: str | Path, offset: float, duration: float) -> list[Cue]:
    text = Path(path).read_text(encoding="utf-8-sig")
    return parse_srt_text(text, offset, duration)
