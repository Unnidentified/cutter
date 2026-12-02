# Security Policy

## Supported Versions

Security fixes are released on the latest `0.2.x` version on `main`.

| Version | Supported |
|---|---|
| `0.2.x` | Yes |
| `< 0.2.0` | No |

## Trust Boundaries

`cutter` runs unprivileged as the current user, but processes external inputs and invokes native tools:

- Untrusted video URLs, local media paths, and `.srt` files passed to `ffmpeg`, `ffprobe`, and the PGS RLE decoder
- Temporary working directories (`tempfile.TemporaryDirectory`) and output paths under `CUTTER_OUTPUT`
- Subprocess argument passing to the compiled `vision_ocr` helper binary (`swift/vision_ocr.swift`)
- Downloaded UVR model weights cached under `CUTTER_HOME/models` via `audio-separator`

## Reporting a Vulnerability

Please do not open a public GitHub issue for security vulnerabilities or parser crashes on untrusted media.

Instead, report vulnerabilities privately through [GitHub Security Advisories](https://github.com/Unnidentified/cutter/security/advisories/new) on this repository. Include:

- A description of the issue and affected module or file
- Steps or a minimal sample input to reproduce
- Your OS, Python version, and `ffmpeg` version

You should expect an initial response acknowledging receipt, followed by investigation and a fix in a new release.
