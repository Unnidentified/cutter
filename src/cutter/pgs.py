"""Decode Blu-ray PGS (``hdmv_pgs_subtitle``) bitmaps and OCR them with Apple Vision."""

from __future__ import annotations

import json
import re
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

from .config import VISION_OCR
from .srt import Cue

OcrProgress = Callable[[int, int], None]

# PGS segment types
_PCS = 0x16  # presentation composition
_PDS = 0x14  # palette definition
_ODS = 0x15  # object definition (the RLE bitmap)

_PIPE_I = re.compile(r"(?<!\w)\|(?=(?!\w)|['’])")


@dataclass
class PgsEvent:
    start: float
    end: float
    image: Image.Image


def clean_ocr_text(text: str) -> str:
    """Fix common PGS OCR artifacts (e.g. ``|`` read instead of ``I``) and tidy whitespace."""
    cleaned_lines: list[str] = []
    for raw_line in text.splitlines():
        line = _PIPE_I.sub("I", raw_line)
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def ycbcr_to_rgba(y: int, cr: int, cb: int, a: int) -> tuple[int, int, int, int]:
    r = max(0, min(255, int(y + 1.402 * (cr - 128))))
    g = max(0, min(255, int(y - 0.344136 * (cb - 128) - 0.714136 * (cr - 128))))
    b = max(0, min(255, int(y + 1.772 * (cb - 128))))
    return (r, g, b, a)


def decode_rle(
    data: bytes, width: int, height: int, palette: dict[int, tuple[int, int, int, int]]
) -> Image.Image:
    """Decode a PGS run-length-encoded bitmap into an RGBA image."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    px = img.load()
    x = y = i = 0
    n = len(data)
    while i < n and y < height:
        c = data[i]
        i += 1
        if c != 0:  # a single pixel of palette entry ``c``
            if x < width:
                px[x, y] = palette.get(c, (255, 255, 255, 255))
            x += 1
            continue
        if i >= n:
            break
        b = data[i]
        i += 1
        if b == 0:  # end of line
            x = 0
            y += 1
            continue
        flag = b & 0xC0
        if flag == 0x00:
            count, color = b & 0x3F, 0
        elif flag == 0x40:
            count, color = ((b & 0x3F) << 8) | data[i], 0
            i += 1
        elif flag == 0x80:
            count, color = b & 0x3F, data[i]
            i += 1
        else:
            count, color = ((b & 0x3F) << 8) | data[i], data[i + 1]
            i += 2
        if color != 0:
            rgba = palette.get(color, (0, 0, 0, 0))
            for _ in range(count):
                if x < width:
                    px[x, y] = rgba
                x += 1
        else:
            x += count
    return img


def _parse_pcs_positions(payload: bytes) -> dict[int, tuple[int, int]]:
    """Extract ``{object_id: (x, y)}`` from a PCS payload."""
    positions: dict[int, tuple[int, int]] = {}
    num_objs = payload[10]
    off = 11
    for _ in range(num_objs):
        if off + 8 > len(payload):
            break
        oid, _wid, cropped, x, y = struct.unpack(">HBBHH", payload[off:off + 8])
        positions[oid] = (x, y)
        off += 16 if (cropped & 0x80) else 8
    return positions


def _combine_objects(
    objects: dict[int, Image.Image], positions: dict[int, tuple[int, int]]
) -> Image.Image:
    """Stack multiple PGS objects top-to-bottom into one bitmap for OCR."""
    ordered = sorted(
        objects.items(),
        key=lambda item: (positions.get(item[0], (0, item[0]))[1], positions.get(item[0], (0, item[0]))[0]),
    )
    imgs = [img for _, img in ordered]
    if len(imgs) == 1:
        return imgs[0]
    gap = 16
    width = max(img.width for img in imgs)
    height = sum(img.height for img in imgs) + gap * (len(imgs) - 1)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    y = 0
    for img in imgs:
        canvas.paste(img, ((width - img.width) // 2, y), img)
        y += img.height + gap
    return canvas


def parse_pgs(data: bytes, duration: float) -> list[PgsEvent]:
    """Walk the segment stream of a ``.sup`` file and return timed subtitle bitmaps."""
    pos, n = 0, len(data)
    palette: dict[int, tuple[int, int, int, int]] = {}
    ods_buf: dict[int, bytearray] = {}
    ods_dims: dict[int, tuple[int, int]] = {}
    # active: [start_pts, positions_by_oid, images_by_oid]
    active: list | None = None
    events: list[PgsEvent] = []

    def flush(end_pts: float) -> None:
        nonlocal active
        if active is not None and active[2]:
            combined = _combine_objects(active[2], active[1])
            events.append(PgsEvent(active[0], min(end_pts, duration), combined))
        active = None

    while pos + 13 <= n:
        if data[pos:pos + 2] != b"PG":
            pos += 1
            continue
        pts = struct.unpack(">I", data[pos + 2:pos + 6])[0] / 90000.0
        seg_type = data[pos + 10]
        seg_size = struct.unpack(">H", data[pos + 11:pos + 13])[0]
        payload = data[pos + 13:pos + 13 + seg_size]
        pos += 13 + seg_size

        if seg_type == _PCS and len(payload) >= 11:
            if payload[10] == 0:  # no objects: the current subtitle is cleared
                flush(pts)
            else:
                if active is not None and active[2]:
                    flush(pts)
                active = [pts, _parse_pcs_positions(payload), {}]
        elif seg_type == _PDS and len(payload) >= 2:
            for k in range(2, len(payload) - 4, 5):
                entry, y, cr, cb, a = payload[k:k + 5]
                palette[entry] = ycbcr_to_rgba(y, cr, cb, a)
        elif seg_type == _ODS and len(payload) >= 4:
            oid = struct.unpack(">H", payload[0:2])[0]
            seq = payload[3]
            if seq & 0x80:  # first fragment carries the dimensions
                w, h = struct.unpack(">HH", payload[7:11])
                ods_dims[oid] = (w, h)
                ods_buf[oid] = bytearray(payload[11:])
            else:
                ods_buf.setdefault(oid, bytearray()).extend(payload[4:])
            if (seq & 0x40) and oid in ods_dims and active is not None:
                w, h = ods_dims[oid]
                active[2][oid] = decode_rle(bytes(ods_buf[oid]), w, h, palette)

    flush(duration)
    return [e for e in events if e.end > 0 and e.start < duration]


def ocr_events(
    events: list[PgsEvent],
    workdir: Path,
    on_progress: OcrProgress | None = None,
    *,
    ocr_bin: Path = VISION_OCR,
    chunk_size: int = 8,
) -> list[Cue]:
    """OCR every bitmap with the Vision helper, a few images per process call."""
    if not events:
        return []
    if not ocr_bin.exists():
        raise FileNotFoundError(
            f"OCR helper not found at {ocr_bin}. Run install.sh to build it."
        )

    paths: list[Path] = []
    for i, event in enumerate(events):
        # Vision reads white-on-transparent poorly: composite onto black with a margin.
        canvas = Image.new("RGB", (event.image.width + 40, event.image.height + 40), (0, 0, 0))
        canvas.paste(event.image, (20, 20), event.image)
        path = workdir / f"ocr_{i}.png"
        canvas.save(path)
        paths.append(path)

    texts: dict[str, str] = {}
    done = 0
    if on_progress:
        on_progress(0, len(paths))
    for i in range(0, len(paths), chunk_size):
        batch = paths[i:i + chunk_size]
        result = subprocess.run(
            [str(ocr_bin), *map(str, batch)], capture_output=True, text=True, check=True
        )
        texts.update(json.loads(result.stdout))
        done += len(batch)
        if on_progress:
            on_progress(done, len(paths))

    cues = []
    for event, path in zip(events, paths):
        text = clean_ocr_text(texts.get(str(path), ""))
        if text:
            cues.append(Cue(max(0.0, event.start), event.end, text))
    return cues


def extract_pgs_cues(
    sup_path: Path, workdir: Path, duration: float, on_progress: OcrProgress | None = None
) -> list[Cue]:
    events = parse_pgs(Path(sup_path).read_bytes(), duration)
    return ocr_events(events, workdir, on_progress)
