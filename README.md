# <img src="assets/logo.svg" width="105" height="105" align="absmiddle" alt="cutter logo" /> cutter

[![CI](https://github.com/Unnidentified/cutter/actions/workflows/ci.yml/badge.svg)](https://github.com/Unnidentified/cutter/actions/workflows/ci.yml)

Remote and local video clipper with styled subtitle burn-in (including Blu-ray PGS OCR) and Apple Silicon UVR voice isolation. See [requirements](#requirements) first.

When you cut a clip from a remote URL (like a Real-Debrid MKV), `cutter` seeks straight to your timestamp using HTTP range requests so it never downloads the full file. It fetches video, audio, and embedded subtitles in a single copy pass, runs Apple Vision OCR if the subtitles are Blu-ray PGS bitmaps, optionally isolates dialogue with UVR on Apple Silicon, and encodes once to `~/Desktop`.

---

### Table of Contents

- [Features](#features)
- [CLI Usage](#cli-usage)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [How to install](#how-to-install)
- [How to uninstall](#how-to-uninstall)
- [Project layout](#project-layout)
- [License](#license)

## Features

| Name | Explained | Notes |
|---|---|---|
| single-pass fetch | HTTP range-request slicing | Copies video, audio, and embedded subtitle streams in one `-c copy -copyts` pass |
| subtitles | External `.srt`, text, or PGS | Decodes Blu-ray `hdmv_pgs_subtitle` bitmaps and runs Apple Vision OCR (`vision_ocr`) |
| subtitle style | 3x Lanczos burn-in | Pale white `NimbusMono-Regular` on a tight square translucent grey box, no `libass` needed |
| voice isolation | UVR dialogue separation | `BS-RoFormer` on Apple Silicon MPS GPU or `MDX-Net Voc FT` on Apple CoreML |
| hardware encode | VideoToolbox presets | `x264` (CRF 18) by default, or `vt-h264` / `vt-hevc` hardware encoding |
| live progress | `rich` stage bars | Streams `ffmpeg -progress` and `audio-separator` chunks with elapsed time and ETA |
| history | `--history` and `--redo` | Records every run to `history.jsonl` so clips can be re-rendered with new flags |

See [docs/architecture.md](docs/architecture.md) for pipeline internals and [docs/troubleshooting.md](docs/troubleshooting.md) for common fixes.

---

## CLI Usage

```bash
cutter                                                  # Guided interactive mode
cutter "<url-or-path>" 38:02 38:36                      # Cut range using embedded English subtitles
cutter "<url-or-path>" 38:02 +34 -v roformer            # Duration shorthand + BS-RoFormer voice isolation
cutter "<url-or-path>" 38:02 +34 -c vt-h264             # Apple VideoToolbox H.264 hardware encode
cutter movie.mkv 12:10 12:45 -s subs.srt -o clip.mp4    # External .srt and custom output path
cutter --history                                        # Show recent clips
cutter --redo --voice roformer --codec vt-hevc          # Re-run the latest clip with updated options
```

| Flag | Values | Default |
|---|---|---|
| `-s, --subs` | `.srt` file path | Embedded English |
| `-v, --voice` | `off`, `roformer` (MPS), `mdx` (CoreML) | `off` |
| `-c, --codec` | `x264`, `vt-h264`, `vt-hevc` | `x264` |
| `-o, --output` | Output `.mp4` path | `~/Desktop/<auto>.mp4` |
| `--redo [N]` | Re-run Nth recent clip | `1` (latest) |
| `--history` | Show recent runs and exit | none |

---

## How it works

1. `ffprobe` inspects the source streams once and picks the English subtitle stream (unless `-s` was provided).
2. `ffmpeg` copies `[start - preroll, end + 1]` into a local `slice.mkv` with `-c copy -copyts`, avoiding a full-file download and preserving exact timestamps.
3. If the stream is `hdmv_pgs_subtitle`, `cutter` decodes the RLE bitmaps in Python and batches them through the compiled Swift `vision_ocr` helper (`VNRecognizeTextRequest`). If voice isolation is selected, `audio-separator` extracts dialogue on MPS or CoreML.
4. Subtitles are rasterized at 3x resolution with Pillow, downscaled with Lanczos, and burned in during a single final video encode.

---

## Requirements

| Requirement | Why |
|---|---|
| `ffmpeg` and `ffprobe` | Stream probing, HTTP range slicing, audio extraction, and final encoding |
| Python 3.10+ and `uv` | Creates the isolated runtime environment and installs `cutter[uvr]` |
| macOS + Xcode CLT (`swiftc`) | Compiles `vision_ocr` for PGS OCR and enables MPS / CoreML / VideoToolbox |

---

## How to install

```bash
git clone https://github.com/Unnidentified/cutter.git
cd cutter
./install.sh
```

For an editable development install:

```bash
CUTTER_EDITABLE=1 ./install.sh
```

---

## How to uninstall

```bash
./uninstall.sh          # Removes ~/.local/bin/cutter, venv, and vision_ocr (keeps cached models)
./uninstall.sh --purge  # Also removes cached UVR models and history.jsonl
```

---

## Project layout

```text
src/cutter/       CLI, pipeline, ffmpeg runner, PGS decoder, Pillow renderer, UVR wrapper, rich UI
swift/            vision_ocr.swift (Apple Vision OCR helper)
tests/            unit and ffmpeg integration tests
docs/             architecture and troubleshooting guides
assets/           SVG logo
.github/          CI workflow, issue templates, and PR template
```

Installed paths and environment overrides:

| Where | Explained | Override |
|---|---|---|
| `~/.local/bin/cutter` | CLI symlink | `CUTTER_BIN` |
| `~/.local/share/cutter` | Venv, `vision_ocr`, cached UVR models, `history.jsonl` | `CUTTER_HOME` |
| `~/Desktop` | Default destination for exported `.mp4` clips | `CUTTER_OUTPUT` |
| `~/Library/Fonts/NimbusMono-Regular.otf` | Subtitle font (falls back to `Menlo.ttc` / `Courier.ttc`) | `CUTTER_FONT` |

---

## License

Released under the [MIT License](LICENSE).
