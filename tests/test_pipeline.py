from __future__ import annotations

import shutil
import subprocess

import pytest

from cutter import pipeline
from cutter.config import find_font
from cutter.pipeline import Job, stages_for
from cutter.config import VOICE_MODELS


class RecordingTracker:
    def __init__(self):
        self.events: list[tuple[str, str]] = []

    def begin(self, key, detail=""):
        self.events.append(("begin", key))

    def fraction(self, key, fraction, detail=None):
        assert 0.0 <= fraction <= 1.0

    def finish(self, key, detail=""):
        self.events.append(("finish", key))


def test_stages_depend_on_voice_choice(tmp_path):
    base = Job("x.mkv", 0, 10, tmp_path / "o.mp4")
    assert [k for k, _ in stages_for(base)] == ["cut", "subs", "render"]
    with_voice = Job("x.mkv", 0, 10, tmp_path / "o.mp4", voice=VOICE_MODELS[0])
    assert [k for k, _ in stages_for(with_voice)] == ["cut", "subs", "voice", "render"]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_run_job_with_external_srt(tmp_path):
    try:
        find_font()
    except FileNotFoundError:
        pytest.skip("no subtitle font available")

    source = tmp_path / "source.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=320x180:d=6:r=24",
         "-f", "lavfi", "-i", "sine=duration=6", "-c:v", "libx264", "-c:a", "aac", str(source)],
        check=True,
    )
    srt = tmp_path / "subs.srt"
    srt.write_text("1\n00:00:03,000 --> 00:00:04,000\nHello clip\n", encoding="utf-8")

    job = Job(str(source), 2.0, 5.0, tmp_path / "out" / "clip.mp4", subs=srt)
    work = tmp_path / "work"
    work.mkdir()
    tracker = RecordingTracker()
    out = pipeline.run_job(job, tracker, work)

    assert out == job.output and out.exists()
    assert [e for e in tracker.events if e[0] == "finish"] == [
        ("finish", "cut"), ("finish", "subs"), ("finish", "render"),
    ]
