"""Burn styled subtitles into a clip in a single encode pass.

Each cue is rendered once at ``supersample`` x the target size and downscaled with
Lanczos (crisp, anti-aliased text), then composited with ffmpeg's ``overlay`` filter
and an ``enable=between(...)`` window.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import ffmpeg
from .config import DEFAULT_CODEC, VIDEO_CODECS, SubtitleStyle, VideoCodec, find_font
from .ffmpeg import ProgressCallback
from .srt import Cue


def build_overlay(
    text: str, video_height: int, style: SubtitleStyle, font_path: Path
) -> Image.Image:
    """Render one cue to an RGBA image: grey box hugging light text, no padding, square corners."""
    scale_to_video = video_height / 1080.0
    size = max(14, round(style.font_size * scale_to_video))
    spacing = max(4, round(style.line_spacing * scale_to_video))
    ss = style.supersample
    font = ImageFont.truetype(str(font_path), size * ss)

    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    left, top, right, bottom = probe.multiline_textbbox(
        (0, 0), text, font=font, align="center", spacing=spacing * ss
    )
    width, height = max(1, round(right - left)), max(1, round(bottom - top))

    big = Image.new("RGBA", (width, height), style.box_rgba)
    ImageDraw.Draw(big).multiline_text(
        (-left, -top), text, font=font, fill=style.text_rgba, align="center", spacing=spacing * ss
    )
    return big.resize((max(1, round(width / ss)), max(1, round(height / ss))), Image.LANCZOS)


def render_final(
    raw: Path,
    cues: list[Cue],
    out: Path,
    workdir: Path,
    *,
    trim: float = 0.0,
    duration: float | None = None,
    audio: Path | None = None,
    style: SubtitleStyle = SubtitleStyle(),
    codec: VideoCodec | None = None,
    on_progress: ProgressCallback | None = None,
) -> None:
    """Single-step encode from ``raw`` at ``[trim, trim+duration]`` with subtitles and audio."""
    enc = codec or VIDEO_CODECS[DEFAULT_CODEC]
    total = duration if duration is not None else ffmpeg.probe_duration(raw)
    v_args = ["-c:v", enc.encoder, *enc.args]
    t_args = ["-t", f"{duration:.3f}"] if duration is not None else []

    if not cues:
        inputs = ["-ss", f"{trim:.3f}", "-i", str(raw)]
        if audio:
            inputs += ["-i", str(audio)]
            maps = ["-map", "0:v:0", "-map", "1:a:0"]
        else:
            maps = ["-map", "0:v:0", "-map", "0:a:0?"]
        ffmpeg.run(
            [*inputs, *t_args, *maps, *v_args, "-c:a", "aac", "-b:a", "192k", "-ac", "2", str(out)],
            total=total,
            on_progress=on_progress,
        )
        return

    video_w, video_h = _video_size(raw)
    font_path = find_font()
    inputs = ["-ss", f"{trim:.3f}", "-i", str(raw)]
    graph: list[str] = []
    previous = "[0:v]"
    for i, cue in enumerate(cues):
        overlay = build_overlay(cue.text, video_h, style, font_path)
        x = (video_w - overlay.width) // 2
        y = video_h - round(style.margin_bottom * video_h / 1080.0) - overlay.height
        png = workdir / f"sub_{i}.png"
        overlay.save(png)
        inputs += ["-i", str(png)]
        label = "[vout]" if i == len(cues) - 1 else f"[v{i}]"
        graph.append(
            f"{previous}[{i + 1}:v]overlay={x}:{y}:enable='between(t,{cue.start:.3f},{cue.end:.3f})'{label}"
        )
        previous = label

    if audio:
        inputs += ["-i", str(audio)]
        audio_map = ["-map", f"{len(cues) + 1}:a:0"]
    else:
        audio_map = ["-map", "0:a:0?"]

    ffmpeg.run(
        [
            *inputs, *t_args, "-filter_complex", ";".join(graph),
            "-map", "[vout]", *audio_map,
            *v_args, "-c:a", "aac", "-b:a", "192k", "-ac", "2", str(out),
        ],
        total=total,
        on_progress=on_progress,
    )


def _video_size(path: Path) -> tuple[int, int]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    width, height = (int(v) for v in result.stdout.strip().split(",")[:2])
    return width, height
