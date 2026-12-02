# Troubleshooting

## OCR helper not found (`vision_ocr`)

If PGS subtitle extraction fails because `vision_ocr` is missing, Xcode Command Line Tools were probably missing during install:

```bash
xcode-select --install
./install.sh
```

## No subtitle font found

`cutter` looks for `NimbusMono-Regular.otf`, `Menlo.ttc`, or `Courier.ttc` on macOS. On another OS or to use a custom font, set `CUTTER_FONT`:

```bash
CUTTER_FONT=/path/to/font.ttf cutter ...
```

## Remote URL returns HTTP 403 or 404

Debrid / signed download links expire or bind to an IP address. Re-generate the link and pass it directly, or run `cutter` with the new URL.

## First UVR run pauses at "downloading model..."

`BS-RoFormer` (~600 MB) and `UVR-MDX-NET Voc FT` are downloaded on first use and cached under `~/.local/share/cutter/models` (or `$CUTTER_HOME/models`). Subsequent runs load the cached weights locally in about one second.

## VideoToolbox codec fails

`--codec vt-h264` and `--codec vt-hevc` require macOS with Apple VideoToolbox (`h264_videotoolbox` / `hevc_videotoolbox`). On Linux or older systems, use the default `--codec x264`.
