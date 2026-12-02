"""Stream discovery with ffprobe."""

from __future__ import annotations

import json
import subprocess

BITMAP_SUBTITLE_CODECS = {"hdmv_pgs_subtitle"}


def probe_streams(source: str) -> list[dict]:
    """List the streams of ``source`` (local path or URL) with codec, language and title."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "stream=index,codec_type,codec_name:stream_tags=language,title",
        "-of", "json", source,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(result.stdout).get("streams", [])


def pick_english_sub_stream(streams: list[dict]) -> dict | None:
    """First English subtitle stream, falling back to the first subtitle stream, else ``None``."""
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]
    for stream in subs:
        lang = (stream.get("tags", {}).get("language") or "").lower()
        if lang in ("eng", "en"):
            return stream
    return subs[0] if subs else None
