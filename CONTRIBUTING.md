# Contributing to cutter

Thank you for helping improve cutter. Please read [docs/architecture.md](docs/architecture.md) before modifying code.

## Requirements

- macOS on Apple Silicon (recommended for Apple Vision PGS OCR, VideoToolbox hardware encoding, and MPS/CoreML UVR voice isolation)
- Python 3.10+ (`uv` recommended)
- `ffmpeg` and `ffprobe` on `PATH`
- Xcode Command Line Tools (`swiftc`) for building the Vision OCR helper

## Building and Checking Locally

```bash
CUTTER_EDITABLE=1 ./install.sh
~/.local/share/cutter/venv/bin/python -m pytest -q
cutter --help
```

Check shell scripts if you touch `install.sh` or `uninstall.sh`:

```bash
bash -n install.sh uninstall.sh
shellcheck install.sh uninstall.sh
```

## Pull Requests and Commit Style

- Branch from `main` using `type/short-description` where `type` is one of `feat`, `fix`, `docs`, `chore`, `ci`, `refactor`.
- Keep one concern per branch and PR.
- Format commit messages and PR titles as `type: description` (lowercase, no scope, no trailing period, no `(#123)` suffix). GitHub appends the PR number on squash merge.
- Do not use em dashes, en dashes, or emoji in commit messages, docs, comments, or UI strings (CI rejects them).
- Keep the `pyproject.toml` version and `src/cutter/__init__.py` `__version__` in sync.
- For subtitle rendering or logo changes, include rendered visual verification in the PR description.

## Hard Constraints

- Keep remote fetching single-pass (`ffmpeg.fetch_clip` with `-c copy -copyts`) and video encoding single-step (`render.render_final`) to avoid double downloads and generation loss.
- Do not depend on `ffmpeg` being compiled with `libass` (`subtitles` filter), since default Homebrew builds omit it; keep subtitle rendering self-contained via Pillow + `overlay`.
- Keep the processing pipeline (`src/cutter/pipeline.py`) decoupled from `rich` terminal rendering via the `Tracker` protocol.
