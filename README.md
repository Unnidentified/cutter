# cutter

Cut a clip from a remote or local video without downloading the whole file, burn in styled subtitles (from `.srt` or OCR'd directly from embedded Blu-ray PGS bitmaps), and optionally isolate dialogue/vocals with UVR on Apple Silicon.

## Features

- **Remote range-request cutting** via `ffmpeg` (`-ss` before `-i`), avoiding full-file downloads.
- **Subtitle support**:
  - External `.srt` files (re-based to the clip timeline, HTML/ASS tags stripped).
  - Embedded text subtitles (`subrip` / `ass`).
  - Embedded Blu-ray **PGS** (`hdmv_pgs_subtitle`) bitmaps decoded in Python and OCR'd via Apple's `Vision` framework (`swift/vision_ocr.swift`).
- **Crisp subtitle burn-in**: 3× supersampled `NimbusMono-Regular` text downscaled with Lanczos onto a tight, square, semi-transparent dark-grey box.
- **Voice isolation (UVR)** via `audio-separator`:
  - `BS-RoFormer` (`model_bs_roformer_ep_317_sdr_12.9755.ckpt`) on Apple Silicon MPS GPU.
  - `MDX-Net Voc FT` (`UVR-MDX-NET-Voc_FT.onnx`) on Apple CoreML.
- **Live terminal UI**: per-stage `rich` progress bars with status icons, elapsed/ETA, and stage details (`2.6x realtime`, `OCR 4/9`, `chunk 7/17`).

## Install

Requires `uv`, `ffmpeg`, and Xcode Command Line Tools (`swiftc` for PGS OCR):

```bash
./install.sh
```

For an editable development install:

```bash
CUTTER_EDITABLE=1 ./install.sh
```

## Usage

Run `cutter` and follow the prompts:

1. **Video URL or path**
2. **Start** (e.g. `38:02`, `38-02`, `1:02:03`, or seconds)
3. **End** (e.g. `38:36` or `+34`)
4. **Subtitles** (`.srt` path, or leave blank for embedded English)
5. **Voice isolation** (`1` Off, `2` BS-RoFormer, `3` MDX-Net Voc FT)

Finished `.mp4` clips are written to `~/Desktop` by default.

### Environment overrides

- `CUTTER_HOME` — OCR helper and cached UVR models (default: `~/.local/share/cutter`)
- `CUTTER_OUTPUT` — output directory (default: `~/Desktop`)
- `CUTTER_FONT` — path to `.ttf`/`.otf` subtitle font

## Development

```bash
~/.local/share/cutter/venv/bin/python -m pytest -q
```
