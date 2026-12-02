<p align="center">
  <img src="assets/logo.svg" alt="cutter logo" width="110" />
</p>

<h1 align="center">cutter</h1>

<p align="center">
  Cut clips from remote or local videos without downloading the full file — with styled subtitles (including Blu-ray PGS OCR) and Apple Silicon UVR voice isolation.
</p>

---

## Install

Requires `uv`, `ffmpeg`, and Xcode Command Line Tools (`swiftc` for PGS OCR):

```bash
git clone https://github.com/Unnidentified/cutter.git
cd cutter
./install.sh
```

## Usage

**Interactive:**
```bash
cutter
```

**Direct CLI:**
```bash
# Cut 38:02 → 38:36 using embedded English subtitles (auto-OCR if PGS)
cutter "https://example.com/movie.mkv" 38:02 38:36

# Duration shorthand, BS-RoFormer voice isolation, Apple VideoToolbox H.264
cutter "https://example.com/movie.mkv" 38:02 +34 --voice roformer --codec vt-h264

# External .srt + custom output path
cutter movie.mkv 12:10 12:45 -s subs.srt -o clip.mp4

# List recent clips or re-run the last one with new options
cutter --history
cutter --redo --voice roformer --codec vt-hevc
```

## Options

| Flag | Values | Default |
| --- | --- | --- |
| `-s, --subs` | `.srt` file path | Embedded English |
| `-v, --voice` | `off`, `roformer` (MPS), `mdx` (CoreML) | `off` |
| `-c, --codec` | `x264`, `vt-h264`, `vt-hevc` | `x264` |
| `-o, --output` | Output `.mp4` path | `~/Desktop/<auto>.mp4` |
| `--redo [N]` | Re-run Nth recent clip | `1` (latest) |
| `--history` | Show recent runs | — |

Environment overrides: `CUTTER_OUTPUT`, `CUTTER_FONT`, `CUTTER_HOME`.
