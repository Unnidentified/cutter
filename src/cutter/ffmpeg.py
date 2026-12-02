"""Thin ffmpeg wrapper that reports live progress.

ffmpeg is started with ``-progress pipe:1`` so it prints ``key=value`` blocks on
stdout; we turn ``out_time_us`` into a fraction of the expected output duration.
stderr is captured and only surfaced if ffmpeg fails.
"""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


class FFmpegError(RuntimeError):
    """ffmpeg exited non-zero; the message carries the tail of its stderr."""


@dataclass(frozen=True)
class FFmpegProgress:
    seconds: float            # output time processed so far
    speed: float | None       # realtime multiple (2.5 == 2.5x)
    fraction: float           # 0..1, 0 if the total is unknown


ProgressCallback = Callable[[FFmpegProgress], None]


def parse_progress_line(line: str) -> tuple[str, str]:
    key, _, value = line.strip().partition("=")
    return key, value.strip()


def _seconds_from(key: str, value: str) -> float | None:
    if key in ("out_time_us", "out_time_ms") and value.lstrip("-").isdigit():
        return max(0.0, int(value) / 1_000_000)
    return None


def _speed_from(value: str) -> float | None:
    try:
        return float(value.rstrip("x"))
    except ValueError:
        return None


def run(args: list[str], *, total: float | None = None, on_progress: ProgressCallback | None = None) -> None:
    """Run ffmpeg with ``args`` (everything after the binary name)."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-nostats", "-progress", "pipe:1", *args,
    ]
    seconds, speed = 0.0, None
    with tempfile.TemporaryFile("w+") as stderr:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=stderr, stdin=subprocess.DEVNULL, text=True
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            key, value = parse_progress_line(line)
            parsed = _seconds_from(key, value)
            if parsed is not None:
                seconds = parsed
            elif key == "speed":
                speed = _speed_from(value)
            elif key == "progress" and on_progress:
                fraction = min(1.0, seconds / total) if total else 0.0
                on_progress(FFmpegProgress(seconds, speed, fraction))
        code = proc.wait()
        if code != 0:
            stderr.seek(0)
            tail = "\n".join(stderr.read().strip().splitlines()[-12:])
            raise FFmpegError(f"ffmpeg exited with status {code}\n{tail}")
    if on_progress:
        on_progress(FFmpegProgress(total or seconds, speed, 1.0))


def cut_clip(
    source: str, start: float, duration: float, out: Path, on_progress: ProgressCallback | None = None
) -> None:
    """Re-encode ``[start, start+duration]`` of ``source`` (works on URLs via range requests)."""
    run(
        [
            "-ss", f"{start:.3f}", "-i", source, "-t", f"{duration:.3f}",
            "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-map_chapters", "-1",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-ac", "2", str(out),
        ],
        total=duration,
        on_progress=on_progress,
    )


def extract_subtitle_stream(
    source: str, start: float, duration: float, stream_index: int, out: Path,
    *, copy: bool, on_progress: ProgressCallback | None = None,
) -> None:
    """Pull one subtitle stream for the clip range. ``copy`` keeps bitmaps (.sup) untouched."""
    args = ["-ss", f"{start:.3f}", "-i", source, "-t", f"{duration:.3f}", "-map", f"0:{stream_index}"]
    if copy:
        args += ["-c:s", "copy"]
    run([*args, str(out)], total=duration, on_progress=on_progress)


def extract_audio_wav(video: Path, out: Path, on_progress: ProgressCallback | None = None) -> None:
    """Decode the audio of ``video`` to 48 kHz stereo PCM (the input UVR expects)."""
    total = probe_duration(video)
    run(
        ["-i", str(video), "-vn", "-acodec", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out)],
        total=total,
        on_progress=on_progress,
    )


def probe_duration(path: Path) -> float | None:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def mux_audio(video: Path, audio: Path, out: Path, on_progress: ProgressCallback | None = None) -> None:
    """Replace the audio track of ``video`` with ``audio`` without touching the video stream."""
    run(
        [
            "-i", str(video), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(out),
        ],
        total=probe_duration(video),
        on_progress=on_progress,
    )
