"""The cut -> subtitles -> (voice) -> render pipeline, independent of any UI.

Progress is reported through a tracker exposing ``begin / fraction / finish``
(see :class:`cutter.ui.StageTracker`; :class:`NullTracker` is a no-op for tests).
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from . import ffmpeg, media, pgs, render, srt, uvr
from .config import VoiceModel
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
    subs: Path | None = None       # external .srt; None = use the embedded English stream
    voice: VoiceModel | None = None  # None = keep the original audio

    @property
    def duration(self) -> float:
        return self.end - self.start


def stages_for(job: Job) -> list[tuple[str, str]]:
    stages = [("cut", "Cut clip"), ("subs", "Subtitles")]
    if job.voice:
        stages.append(("voice", "Isolate voice"))
    stages.append(("render", "Render & export"))
    return stages


def _speed(p: FFmpegProgress) -> str | None:
    return f"{p.speed:.1f}x realtime" if p.speed else None


def run_job(job: Job, tracker: Tracker, workdir: Path) -> Path:
    """Execute ``job`` inside ``workdir`` and return the final output path."""
    raw = workdir / "clip_raw.mp4"

    tracker.begin("cut", "connecting…")
    ffmpeg.cut_clip(
        job.source, job.start, job.duration, raw,
        on_progress=lambda p: tracker.fraction("cut", p.fraction, _speed(p)),
    )
    tracker.finish("cut", fmt_bytes(raw.stat().st_size))

    cues = _read_subtitles(job, tracker, workdir)

    vocals: Path | None = None
    if job.voice:
        vocals = _isolate_voice(job.voice, raw, tracker, workdir)

    tracker.begin("render", "compositing…")
    final = workdir / "final.mp4"
    render.render_final(
        raw, cues, final, workdir, audio=vocals,
        on_progress=lambda p: tracker.fraction("render", p.fraction, _speed(p)),
    )
    job.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(final), job.output)
    tracker.finish("render", fmt_bytes(job.output.stat().st_size))
    return job.output


def _read_subtitles(job: Job, tracker: Tracker, workdir: Path) -> list[Cue]:
    tracker.begin("subs", "looking for subtitles…")

    if job.subs:
        cues = srt.parse_srt(job.subs, job.start, job.duration)
        tracker.finish("subs", f"{len(cues)} cues · SRT file")
        return cues

    stream = media.pick_english_sub_stream(media.probe_streams(job.source))
    if stream is None:
        tracker.finish("subs", "no subtitle stream found")
        return []

    index, codec = stream["index"], stream.get("codec_name", "")
    if codec in media.BITMAP_SUBTITLE_CODECS:
        sup = workdir / "subs.sup"
        ffmpeg.extract_subtitle_stream(
            job.source, job.start, job.duration, index, sup, copy=True,
            on_progress=lambda p: tracker.fraction("subs", 0.30 * p.fraction, "fetching PGS stream"),
        )
        tracker.fraction("subs", 0.30, "decoding bitmaps…")
        events = pgs.parse_pgs(sup.read_bytes(), job.duration)

        def on_ocr(done: int, total: int) -> None:
            tracker.fraction("subs", 0.35 + 0.65 * (done / total if total else 1), f"OCR {done}/{total}")

        cues = pgs.ocr_events(events, workdir, on_ocr)
        tracker.finish("subs", f"{len(cues)} cues · OCR (PGS)")
        return cues

    text_srt = workdir / "extracted.srt"
    ffmpeg.extract_subtitle_stream(
        job.source, job.start, job.duration, index, text_srt, copy=False,
        on_progress=lambda p: tracker.fraction("subs", 0.9 * p.fraction, "fetching text stream"),
    )
    cues = srt.parse_srt(text_srt, 0.0, job.duration)
    tracker.finish("subs", f"{len(cues)} cues · embedded {codec}")
    return cues


def _isolate_voice(model: VoiceModel, raw: Path, tracker: Tracker, workdir: Path) -> Path:
    tracker.begin("voice", "extracting audio…")
    wav = workdir / "audio_in.wav"
    ffmpeg.extract_audio_wav(
        raw, wav, on_progress=lambda p: tracker.fraction("voice", 0.04 * p.fraction, "extracting audio")
    )

    def on_uvr(fraction: float, detail: str) -> None:
        tracker.fraction("voice", 0.04 + 0.96 * fraction, detail)

    vocals = uvr.isolate_voice(wav, model.filename, workdir, on_uvr)
    tracker.finish("voice", model.name)
    return vocals
