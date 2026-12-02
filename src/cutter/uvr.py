"""Voice isolation with UVR models through ``audio-separator`` (Apple Silicon accelerated).

``audio-separator`` reports progress through ``tqdm`` bars drawn on stderr. We swap
``tqdm.tqdm`` for a silent subclass that forwards ``(n, total, unit)`` to a callback
*before* the library is imported, so the CLI can draw its own progress bar instead.
"""

from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Callable

from .config import MODELS_DIR

# (fraction 0..1, human readable detail)
VoiceProgress = Callable[[float, str], None]
_TqdmCallback = Callable[[float, float | None, str], None]

_callback: _TqdmCallback | None = None
_hooked = False


def _ensure_tqdm_hook() -> None:
    """Install the silent, forwarding tqdm exactly once (must run before audio_separator imports)."""
    global _hooked
    if _hooked:
        return
    import tqdm as tqdm_module

    class ForwardingTqdm(tqdm_module.tqdm):
        def __init__(self, *args, **kwargs):
            kwargs["file"] = io.StringIO()  # swallow the terminal drawing
            kwargs["mininterval"] = 0       # refresh (and so notify) on every step
            super().__init__(*args, **kwargs)

        def display(self, msg=None, pos=None):  # called on every refresh, incl. iterator mode
            if _callback is not None:
                _callback(self.n, self.total, self.unit)

    tqdm_module.tqdm = ForwardingTqdm
    _hooked = True


def isolate_voice(
    wav_in: Path,
    model_filename: str,
    workdir: Path,
    on_progress: VoiceProgress | None = None,
    *,
    models_dir: Path = MODELS_DIR,
) -> Path:
    """Return the path of the isolated-vocals WAV for ``wav_in``."""
    global _callback
    emit = on_progress or (lambda fraction, detail: None)
    models_dir.mkdir(parents=True, exist_ok=True)

    # Progress budget: [download] -> [load] -> [separate chunks]
    needs_download = not (models_dir / model_filename).exists()
    download_w, load_w = (0.30, 0.05) if needs_download else (0.0, 0.08)
    separate_start = download_w + load_w

    def on_tqdm(n: float, total: float | None, unit: str) -> None:
        if not total:
            return
        fraction = min(1.0, n / total)
        if unit in ("iB", "B"):
            emit(download_w * fraction, f"downloading model {n / 1e6:.0f}/{total / 1e6:.0f} MB")
        else:
            emit(separate_start + (1 - separate_start) * fraction, f"chunk {int(n)}/{int(total)}")

    _ensure_tqdm_hook()
    _callback = on_tqdm
    try:
        try:
            from audio_separator.separator import Separator
        except ImportError as exc:  # pragma: no cover - depends on the install
            raise RuntimeError(
                "Voice isolation needs the 'uvr' extra: pip install 'cutter[uvr]'"
            ) from exc

        emit(download_w, "loading model…")
        separator = Separator(
            model_file_dir=str(models_dir),
            output_dir=str(workdir),
            output_format="WAV",
            output_single_stem="Vocals",
            use_autocast=True,
            log_level=logging.ERROR,
        )
        separator.load_model(model_filename=model_filename)
        emit(separate_start, "separating…")
        outputs = separator.separate(str(wav_in))
    finally:
        _callback = None

    if not outputs:
        raise RuntimeError("UVR separation produced no output files.")
    vocals = Path(outputs[0])
    return vocals if vocals.is_absolute() else workdir / vocals
