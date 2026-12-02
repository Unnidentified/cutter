"""The fetch -> subtitles -> (voice) -> render pipeline, independent of any UI.

Downloads video, audio, and embedded subtitles in a single stream-copy pass, then
extracts subtitles/audio locally and encodes video only once during final render.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from . import ffmpeg, media, pgs, render, srt, uvr
from .config import DEFAULT_CODEC, VIDEO_CODECS, VideoCodec, VoiceModel
from .ffmpeg import FFmpegProgress
from .srt import Cue
from .timeparse import fmt_bytes


class Tracker(Protocol):
    def begin(self, key: str, detail: str = "") -> None: ...
    def fraction(self, key: str, fraction: float, detail: str | None = None) -> None: ...
    def finish(self, key: str, detail: str = "") -> None: ...


class NullTracker:
    def begin(self, key: str, detail: str = "") -> None: ...
    def fraction(self, key: str, fraction: float, detail: str | None = None) -> None: ...
    def finish(self, key: str, detail: str = "") -> None: ...


@dataclass
class Job:
    source: str
    start: float
    end: float
    output: Path
    subs: Path | None = None          # external .srt; None = use the embedded English stream
    voice: VoiceModel | None = None   # None = keep the original audio
    codec: VideoCodec = field(default_factory=lambda: VIDEO_CODECS[DEFAULT_CODEC])

    @property
    def duration(self) -> float:
        return self.end - self.start


def stages_for(job: Job) -> list[tuple[str, str]]:
    stages = [("cut", "Fetch slice"), ("subs", "Subtitles")]
    if job.voice:
        stages.append(("voice", "Isolate voice"))
    stages.append(("render", "Render & export"))
    return stages


def _speed(p: FFmpegProgress) -> str | None:
    return f"{p.speed:.1f}x realtime" if p.speed else None


def run_job(job: Job, tracker: Tracker, workdir: Path) -> Path:
    """Execute ``job`` inside ``workdir`` and return the final output path."""
    raw = workdir / "slice.mkv"

    tracker.begin("cut", "probing streams…")
    sub_stream: dict | None = None
    if job.subs is None:
        sub_stream = media.pick_english_sub_stream(media.probe_streams(job.source))

    tracker.fraction("cut", 0.02, "fetching slice…")
    trim = ffmpeg.fetch_clip(
        job.source, job.start, job.end, raw,
        sub_stream=sub_stream["index"] if sub_stream else None,
        on_progress=lambda p: tracker.fraction("cut", 0.02 + 0.98 * p.fraction, _speed(p)),
    )
    tracker.finish("cut", fmt_bytes(raw.stat().st_size))

    cues = _read_subtitles(job, raw, trim, sub_stream, tracker, workdir)

    vocals: Path | None = None
    if job.voice:
        vocals = _isolate_voice(job.voice, raw, trim, job.duration, tracker, workdir)

    tracker.begin("render", f"encoding ({job.codec.key})…")
    final = workdir / "final.mp4"
    render.render_final(
        raw, cues, final, workdir,
        trim=trim,
        duration=job.duration,
        audio=vocals,
        codec=job.codec,
        on_progress=lambda p: tracker.fraction("render", p.fraction, _speed(p)),
    )
    job.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(final), job.output)
    tracker.finish("render", fmt_bytes(job.output.stat().st_size))
    return job.output


def _read_subtitles(
    job: Job,
    raw: Path,
    trim: float,
    sub_stream: dict | None,
    tracker: Tracker,
    workdir: Path,
) -> list[Cue]:
    tracker.begin("subs", "reading subtitles…")

    if job.subs:
        cues = srt.parse_srt(job.subs, job.start, job.duration)
        tracker.finish("subs", f"{len(cues)} cues · SRT file")
        return cues

    if sub_stream is None:
        tracker.finish("subs", "no subtitle stream found")
        return []

    codec = sub_stream.get("codec_name", "")
    if codec in media.BITMAP_SUBTITLE_CODECS:
        sup = workdir / "subs.sup"
        ffmpeg.extract_local_subtitles(
            raw, trim, job.duration, sup, copy=True,
            on_progress=lambda p: tracker.fraction("subs", 0.20 * p.fraction, "extracting PGS"),
        )
        tracker.fraction("subs", 0.25, "decoding bitmaps…")
        events = pgs.parse_pgs(sup.read_bytes(), job.duration)

        def on_ocr(done: int, total: int) -> None:
            tracker.fraction("subs", 0.30 + 0.70 * (done / total if total else 1), f"OCR {done}/{total}")

        cues = pgs.ocr_events(events, workdir, on_ocr)
        tracker.finish("subs", f"{len(cues)} cues · OCR (PGS)")
        return cues

    text_srt = workdir / "extracted.srt"
    ffmpeg.extract_local_subtitles(
        raw, trim, job.duration, text_srt, copy=False,
        on_progress=lambda p: tracker.fraction("subs", 0.9 * p.fraction, "extracting text"),
    )
    cues = srt.parse_srt(text_srt, 0.0, job.duration)
    tracker.finish("subs", f"{len(cues)} cues · embedded {codec}")
    return cues


def _isolate_voice(
    model: VoiceModel,
    raw: Path,
    trim: float,
    duration: float,
    tracker: Tracker,
    workdir: Path,
) -> Path:
    tracker.begin("voice", "extracting audio…")
    wav = workdir / "audio_in.wav"
    ffmpeg.extract_audio_wav(
        raw, wav, trim=trim, duration=duration,
        on_progress=lambda p: tracker.fraction("voice", 0.04 * p.fraction, "extracting audio"),
    )

    def on_uvr(fraction: float, detail: str) -> None:
        tracker.fraction("voice", 0.04 + 0.96 * fraction, detail)

    vocals = uvr.isolate_voice(wav, model.filename, workdir, on_uvr)
    tracker.finish("voice", model.name)
    return vocals
