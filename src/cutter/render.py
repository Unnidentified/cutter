"""Burn styled subtitles into a clip.

Each cue is rendered once at ``supersample`` x the target size and downscaled with
Lanczos (crisp, anti-aliased text), then composited with ffmpeg's ``overlay`` filter
and an ``enable=between(...)`` window.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import ffmpeg
from .config import SubtitleStyle, find_font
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
    audio: Path | None = None,
    style: SubtitleStyle = SubtitleStyle(),
    on_progress: ProgressCallback | None = None,
) -> None:
    """Write ``out``: ``raw`` + subtitles, with ``audio`` swapped in when given."""
    if not cues:
        if audio:
            ffmpeg.mux_audio(raw, audio, out, on_progress)
        else:
            shutil.move(str(raw), out)
        return

    video_w, video_h = _video_size(raw)
    font_path = find_font()
    inputs = ["-i", str(raw)]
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
        audio_args = ["-map", f"{len(cues) + 1}:a:0", "-c:a", "aac", "-b:a", "192k"]
    else:
        audio_args = ["-map", "0:a?", "-c:a", "copy"]

    ffmpeg.run(
        [
            *inputs, "-filter_complex", ";".join(graph),
            "-map", "[vout]", *audio_args,
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", str(out),
        ],
        total=ffmpeg.probe_duration(raw),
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
