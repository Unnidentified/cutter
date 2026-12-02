from __future__ import annotations

import shutil
import subprocess

import pytest

from cutter import ffmpeg
from cutter.ffmpeg import FFmpegError, FFmpegProgress, parse_progress_line


def test_parse_progress_line():
    assert parse_progress_line("out_time_us=1500000\n") == ("out_time_us", "1500000")
    assert parse_progress_line("speed=2.5x") == ("speed", "2.5x")
    assert parse_progress_line("progress=end") == ("progress", "end")
    assert parse_progress_line("junk") == ("junk", "")


def test_seconds_and_speed_parsing():
    assert ffmpeg._seconds_from("out_time_us", "2500000") == 2.5
    assert ffmpeg._seconds_from("out_time_us", "N/A") is None
    assert ffmpeg._seconds_from("out_time_us", "-1000") == 0.0  # clamped
    assert ffmpeg._speed_from("3.2x") == 3.2
    assert ffmpeg._speed_from("N/A") is None


needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


@needs_ffmpeg
def test_run_reports_increasing_fraction(tmp_path):
    out = tmp_path / "tone.wav"
    seen: list[FFmpegProgress] = []
    ffmpeg.run(
        ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", str(out)],
        total=2.0,
        on_progress=seen.append,
    )
    assert out.exists()
    assert seen and seen[-1].fraction == 1.0
    assert [p.fraction for p in seen] == sorted(p.fraction for p in seen)


@needs_ffmpeg
def test_run_raises_with_stderr_tail(tmp_path):
    with pytest.raises(FFmpegError) as err:
        ffmpeg.run(["-i", str(tmp_path / "missing.mp4"), str(tmp_path / "x.mp4")])
    assert "missing.mp4" in str(err.value)


@needs_ffmpeg
def test_mux_audio_keeps_video_stream(tmp_path):
    video, audio, out = tmp_path / "v.mp4", tmp_path / "a.wav", tmp_path / "out.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=1:r=24",
         "-f", "lavfi", "-i", "sine=duration=1", "-c:v", "libx264", "-c:a", "aac", str(video)],
        check=True,
    )
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=880:duration=1", str(audio)], check=True)
    ffmpeg.mux_audio(video, audio, out)
    assert out.exists() and ffmpeg.probe_duration(out) == pytest.approx(1.0, abs=0.2)


@needs_ffmpeg
def test_fetch_clip_preserves_timestamps_and_returns_trim(tmp_path):
    src, raw = tmp_path / "src.mkv", tmp_path / "raw.mkv"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=15:s=160x90:r=24",
         "-f", "lavfi", "-i", "sine=duration=15", "-c:v", "libx264", "-g", "48", "-c:a", "aac", str(src)],
        check=True,
    )
    trim = ffmpeg.fetch_clip(str(src), 8.0, 12.0, raw, preroll=3.0)
    assert raw.exists()
    assert trim >= 0.0
    raw_start = ffmpeg.probe_start_time(raw)
    assert raw_start is not None and raw_start + trim == pytest.approx(8.0, abs=0.1)
