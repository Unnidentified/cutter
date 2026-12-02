# <img src="assets/logo.svg" width="105" height="105" align="absmiddle" alt="cutter logo" /> cutter

[![CI](https://github.com/Unnidentified/cutter/actions/workflows/ci.yml/badge.svg)](https://github.com/Unnidentified/cutter/actions/workflows/ci.yml)

Cut clips from remote or local videos without downloading the full file, with styled subtitles (including Blu-ray PGS OCR) and Apple Silicon UVR voice isolation. See [docs/architecture.md](docs/architecture.md) and [docs/troubleshooting.md](docs/troubleshooting.md) for details.

---

## Install

Requires `uv`, `ffmpeg`, and Xcode Command Line Tools (`swiftc` for PGS OCR):

```bash
git clone https://github.com/Unnidentified/cutter.git
cd cutter
./install.sh
```

Uninstall with `./uninstall.sh` (pass `--purge` to also remove cached UVR models and history).

## CLI Usage

```bash
cutter                                                  # Guided interactive mode
cutter "<url-or-path>" 38:02 38:36                      # Embedded English subtitles (OCR if PGS)
cutter "<url-or-path>" 38:02 +34 -v roformer -c vt-h264 # Duration shorthand + BS-RoFormer + VideoToolbox
cutter movie.mkv 12:10 12:45 -s subs.srt -o clip.mp4    # External .srt and custom output path
cutter --history                                        # Show recent clips
cutter --redo -v roformer -c vt-hevc                    # Re-run latest clip with updated options
```

| Flag | Values | Default |
|---|---|---|
| `-s, --subs` | `.srt` file path | Embedded English |
| `-v, --voice` | `off`, `roformer` (MPS), `mdx` (CoreML) | `off` |
| `-c, --codec` | `x264`, `vt-h264`, `vt-hevc` | `x264` |
| `-o, --output` | Output `.mp4` path | `~/Desktop/<auto>.mp4` |
| `--redo [N]` | Re-run Nth recent clip | `1` (latest) |
| `--history` | Show recent runs and exit | none |

Environment overrides: `CUTTER_OUTPUT`, `CUTTER_FONT`, `CUTTER_HOME`, `CUTTER_BIN`.

## License

Released under the [MIT License](LICENSE).
