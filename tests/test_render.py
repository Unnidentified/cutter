from __future__ import annotations

import shutil
import subprocess

import pytest

from cutter import render
from cutter.config import SubtitleStyle, find_font
from cutter.srt import Cue


def _font():
    try:
        return find_font()
    except FileNotFoundError:
        pytest.skip("no subtitle font available")


def test_overlay_is_a_tight_translucent_box():
    img = render.build_overlay("Hello\nWorld", 1080, SubtitleStyle(), _font())
    assert img.mode == "RGBA" and img.width > 20 and img.height > 20
    # corner pixel is (almost) pure box colour: no padding, no rounded corners.
    # Lanczos downscaling may shift it a few levels because the text bbox is tight.
    corner, box = img.getpixel((0, 0)), SubtitleStyle().box_rgba
    assert all(abs(a - b) <= 8 for a, b in zip(corner, box))


def test_overlay_scales_with_video_height():
    small = render.build_overlay("Hello", 540, SubtitleStyle(), _font())
    big = render.build_overlay("Hello", 2160, SubtitleStyle(), _font())
    assert big.height > small.height * 3


def test_two_lines_taller_than_one():
    one = render.build_overlay("Hello", 1080, SubtitleStyle(), _font())
    two = render.build_overlay("Hello\nHello", 1080, SubtitleStyle(), _font())
    assert two.height > one.height * 1.7


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_render_final_burns_cue(tmp_path):
    _font()
    raw, out = tmp_path / "raw.mp4", tmp_path / "out.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=2:r=24",
         "-f", "lavfi", "-i", "sine=duration=2", "-c:v", "libx264", "-c:a", "aac", str(raw)],
        check=True,
    )
    render.render_final(raw, [Cue(0.0, 1.5, "Hi there")], out, tmp_path)
    assert out.exists() and out.stat().st_size > 0


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_render_final_with_videotoolbox(tmp_path):
    from cutter.config import VIDEO_CODECS

    encoders = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True)
    if "h264_videotoolbox" not in encoders:
        pytest.skip("h264_videotoolbox not available")
    raw, out = tmp_path / "raw.mp4", tmp_path / "out.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=2:r=24",
         "-f", "lavfi", "-i", "sine=duration=2", "-c:v", "libx264", "-c:a", "aac", str(raw)],
        check=True,
    )
    render.render_final(raw, [], out, tmp_path, duration=1.5, codec=VIDEO_CODECS["vt-h264"])
    assert out.exists() and out.stat().st_size > 0
