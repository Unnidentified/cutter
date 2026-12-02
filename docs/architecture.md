# Architecture

`cutter` is a single-pass video clipper that pairs `ffmpeg` range-request slicing with local subtitle rendering (external `.srt`, embedded text, or OCR'd Blu-ray PGS bitmaps), optional Apple Silicon UVR voice isolation, and a `rich` live terminal UI.

## Pipeline overview

`src/cutter/pipeline.py` runs four stages inside a temporary directory and moves the finished `.mp4` to `CUTTER_OUTPUT` (`~/Desktop` by default) only on success:

1. **Fetch slice (`ffmpeg.fetch_clip`)**: Probes the source streams once with `ffprobe` and copies the video, audio, and selected English subtitle stream in a single `-ss <start - preroll> -i <source> -to <end + 1> -c copy -copyts` pass into `slice.mkv`. Using `-copyts` preserves original timestamps so `probe_start_time()` yields the exact local `trim` offset without a second network request.
2. **Subtitles (`srt.py`, `pgs.py`)**:
   - External `.srt`: parsed and re-based onto the clip timeline, stripping HTML and ASS tags.
   - Embedded text (`subrip`, `ass`): extracted from `slice.mkv` at `[trim, trim + duration]` and parsed.
   - Embedded Blu-ray PGS (`hdmv_pgs_subtitle`): copied out as `.sup`, decoded in pure Python (`parse_pgs` + `decode_rle` + `ycbcr_to_rgba`), stacked top-to-bottom for multi-object compositions, composited on black, and OCR'd in batches via Apple's `Vision` framework (`swift/vision_ocr.swift`), with pipe/whitespace cleanup (`clean_ocr_text`).
3. **Isolate voice (`uvr.py`)**: Optional. Extracts 48 kHz stereo PCM WAV from `slice.mkv` and separates vocals using `audio-separator` (`BS-RoFormer` on Apple Silicon MPS GPU, or `UVR-MDX-NET Voc FT` on Apple CoreML). A silent forwarding `tqdm` subclass captures model download and chunk progress so the CLI renders its own progress bar.
4. **Render and export (`render.py`)**: Renders each cue at 3x supersampled resolution (`NimbusMono-Regular`, pale white `(235, 235, 235)` on a tight square translucent dark-grey box `(28, 28, 28, 150)`) and downscales with Lanczos. Composites all cues and encodes the video once using `libx264` (`x264`), `h264_videotoolbox` (`vt-h264`), or `hevc_videotoolbox` (`vt-hevc`).

## Terminal UI and history

`src/cutter/ui.py` implements the pipeline's `Tracker` protocol (`begin`, `fraction`, `finish`) with one `rich` progress bar per stage, live speed/OCR/chunk details, and elapsed + ETA timing. Every completed run is appended to `CUTTER_HOME/history.jsonl` (`src/cutter/history.py`) so `cutter --history` and `cutter --redo [N]` can replay or re-encode earlier clips.

## Project layout

```text
src/cutter/
  cli.py          argument parser, interactive prompts, --history / --redo
  config.py       paths, SubtitleStyle, VoiceModel, and VideoCodec presets
  ffmpeg.py       ffmpeg runner with -progress pipe:1 streaming
  history.py      JSONL run log and job reconstruction
  media.py        ffprobe stream discovery and English subtitle selection
  pgs.py          Blu-ray PGS .sup segment/RLE decoder and Vision OCR batching
  pipeline.py     UI-agnostic StageTracker orchestration
  render.py       3x Lanczos subtitle rasterizer and single-step encoder
  srt.py          SRT parser and timeline rebasing
  timeparse.py    timestamp, duration (+N), byte-size, and filename helpers
  ui.py           rich banners, plan/result panels, and StageTracker bars
  uvr.py          audio-separator wrapper with silent tqdm progress hook
swift/
  vision_ocr.swift  macOS Vision VNRecognizeTextRequest helper binary
tests/            unit and ffmpeg integration tests
install.sh        creates uv venv, installs cutter[uvr], builds vision_ocr
uninstall.sh      removes CLI symlink, venv, and vision_ocr (--purge removes models)
```

## Installed paths

| Path | Purpose |
|---|---|
| `~/.local/bin/cutter` | Symlink to the venv entrypoint |
| `~/.local/share/cutter/venv` | Isolated Python 3.11 environment with `cutter[uvr]` |
| `~/.local/share/cutter/vision_ocr` | Compiled Swift Vision OCR helper |
| `~/.local/share/cutter/models/` | Cached UVR model weights |
| `~/.local/share/cutter/history.jsonl` | Run history for `--history` and `--redo` |
