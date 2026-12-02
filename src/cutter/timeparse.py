"""Small parsing / formatting helpers shared by the CLI and the pipeline."""

from __future__ import annotations

import os
import re
import urllib.parse


def parse_time(value: str) -> float:
    """Parse ``38:02``, ``38-02``, ``1:02:03``, ``38:02.5`` or plain seconds into seconds."""
    s = value.strip().replace("-", ":").replace(",", ".")
    if not s:
        raise ValueError("empty time")
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return float(s)
    parts = s.split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError:
        pass
    raise ValueError(f"Invalid time format: {value!r}")


def parse_end(value: str, start: float) -> float:
    """Parse an end time; a leading ``+`` means "this many seconds after ``start``"."""
    v = value.strip()
    if v.startswith("+"):
        return start + parse_time(v[1:])
    return parse_time(v)


def fmt_clock(seconds: float) -> str:
    """``2282`` -> ``38:02``; ``3723`` -> ``1:02:03``."""
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_time_tag(seconds: float) -> str:
    """Filename-safe timestamp: ``2282`` -> ``38m02s``."""
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m:02d}m{s:02d}s"


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def clean_path(raw: str) -> str:
    """Undo shell quoting / escaping from a drag-and-dropped or pasted path."""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1]
    return os.path.expanduser(s.replace("\\ ", " "))


def default_output_name(source: str, start: float, end: float) -> str:
    """``.../Show.S01E03.mkv`` + 2282..2316 -> ``Show.S01E03.38m02s-38m36s.mp4``."""
    parsed = urllib.parse.urlparse(source)
    base = os.path.basename(urllib.parse.unquote(parsed.path if parsed.scheme else source))
    stem = os.path.splitext(base)[0] or "clip"
    stem = re.sub(r"[^\w.\-]+", "_", stem).strip("_")
    return f"{stem}.{fmt_time_tag(start)}-{fmt_time_tag(end)}.mp4"
