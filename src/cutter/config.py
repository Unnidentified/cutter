"""Paths, subtitle style and the list of voice-isolation models.

Everything that is machine specific can be overridden with environment variables:

* ``CUTTER_HOME``   - where the OCR helper and the UVR models live
* ``CUTTER_OUTPUT`` - where finished clips are written (default: ``~/Desktop``)
* ``CUTTER_FONT``   - path to the font used for the burned-in subtitles
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(os.environ.get("CUTTER_HOME", Path.home() / ".local" / "share" / "cutter"))
VISION_OCR = DATA_DIR / "vision_ocr"
MODELS_DIR = DATA_DIR / "models"
OUTPUT_DIR = Path(os.environ.get("CUTTER_OUTPUT", Path.home() / "Desktop"))

_FONT_CANDIDATES = (
    Path.home() / "Library" / "Fonts" / "NimbusMono-Regular.otf",
    Path("/System/Library/Fonts/Menlo.ttc"),
    Path("/System/Library/Fonts/Courier.ttc"),
)


def find_font() -> Path:
    """Return the subtitle font, honouring ``CUTTER_FONT`` first."""
    override = os.environ.get("CUTTER_FONT")
    candidates = (Path(override).expanduser(),) if override else _FONT_CANDIDATES
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "No subtitle font found. Set CUTTER_FONT to a .ttf/.otf file."
    )


@dataclass(frozen=True)
class SubtitleStyle:
    """Look of the burned-in subtitles. Sizes are in px at 1080p and scale with the video."""

    font_size: int = 24
    margin_bottom: int = 22
    line_spacing: int = 8
    supersample: int = 3
    text_rgba: tuple[int, int, int, int] = (235, 235, 235, 255)
    box_rgba: tuple[int, int, int, int] = (28, 28, 28, 150)


@dataclass(frozen=True)
class VoiceModel:
    """A UVR model selectable in the voice-isolation menu."""

    key: str
    filename: str
    name: str
    blurb: str


VOICE_MODELS: tuple[VoiceModel, ...] = (
    VoiceModel(
        "2",
        "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
        "BS-RoFormer",
        "best quality · Apple Silicon (MPS)",
    ),
    VoiceModel(
        "3",
        "UVR-MDX-NET-Voc_FT.onnx",
        "MDX-Net Voc FT",
        "fast · Apple CoreML",
    ),
)
