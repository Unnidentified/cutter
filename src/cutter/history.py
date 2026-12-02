"""Append-only JSONL run history powering ``cutter --history`` and ``cutter --redo``."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .config import DEFAULT_CODEC, HISTORY_FILE, VIDEO_CODECS, VideoCodec, VoiceModel, voice_by_slug
from .pipeline import Job


def record_job(job: Job, path: Path = HISTORY_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": job.source,
        "start": job.start,
        "end": job.end,
        "output": str(job.output),
        "subs": str(job.subs) if job.subs else None,
        "voice": job.voice.slug if job.voice else "off",
        "codec": job.codec.key,
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def load_history(path: Path = HISTORY_FILE) -> list[dict]:
    """Return recorded runs, newest first."""
    if not path.exists():
        return []
    entries: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    entries.reverse()
    return entries


def job_from_entry(
    entry: dict,
    *,
    voice: VoiceModel | None = None,
    voice_set: bool = False,
    codec: VideoCodec | None = None,
    output: Path | None = None,
) -> Job:
    resolved_voice = voice if voice_set else voice_by_slug(entry.get("voice"))
    codec_key = entry.get("codec", DEFAULT_CODEC)
    resolved_codec = codec or VIDEO_CODECS.get(codec_key, VIDEO_CODECS[DEFAULT_CODEC])
    subs_raw = entry.get("subs")
    return Job(
        source=entry["source"],
        start=float(entry["start"]),
        end=float(entry["end"]),
        output=output or Path(entry["output"]),
        subs=Path(subs_raw) if subs_raw else None,
        voice=resolved_voice,
        codec=resolved_codec,
    )
