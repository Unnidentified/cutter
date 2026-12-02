"""Interactive entry point: ask a few questions, then run the pipeline with live progress."""

from __future__ import annotations

import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from rich.console import Console
from rich.prompt import Prompt

from . import pipeline, ui
from .config import OUTPUT_DIR, VOICE_MODELS
from .ffmpeg import FFmpegError
from .pipeline import Job
from .timeparse import clean_path, default_output_name, parse_end, parse_time


def _ask(console: Console, label: str, parse: Callable[[str], object], **kwargs):
    """Prompt until ``parse`` accepts the answer."""
    while True:
        raw = Prompt.ask(label, console=console, **kwargs).strip()
        try:
            return parse(raw)
        except ValueError as err:
            console.print(f"[red]{err}[/]")


def _non_empty(raw: str) -> str:
    cleaned = clean_path(raw)
    if not cleaned:
        raise ValueError("This one is required.")
    return cleaned


def _optional_file(raw: str) -> Path | None:
    if not raw:
        return None
    path = Path(clean_path(raw))
    if not path.is_file():
        raise ValueError(f"No such file: {path}")
    return path


def collect_job(console: Console) -> Job:
    source = _ask(console, "[bold cyan]Video URL or path[/]", _non_empty)
    start = _ask(console, "[bold cyan]Start[/] [dim](e.g. 38:02)[/]", parse_time)
    while True:
        end = _ask(console, "[bold cyan]End[/]   [dim](e.g. 38:36 or +34)[/]", lambda r: parse_end(r, start))
        if end > start:
            break
        console.print("[red]End must be after start.[/]")
    subs = _ask(
        console,
        "[bold cyan]Subtitles[/] [dim](.srt path, blank = embedded English)[/]",
        _optional_file,
        default="",
        show_default=False,
    )

    ui.voice_menu(console)
    choice = Prompt.ask(
        "[bold cyan]Voice isolation[/]",
        console=console,
        choices=["1", *(m.key for m in VOICE_MODELS)],
        default="1",
    )
    voice = next((m for m in VOICE_MODELS if m.key == choice), None)

    output = OUTPUT_DIR / default_output_name(source, start, end)
    return Job(source=source, start=start, end=end, output=output, subs=subs, voice=voice)


def run(console: Console) -> int:
    ui.banner(console)
    job = collect_job(console)
    console.print()
    ui.plan_panel(console, job)

    tracker = ui.StageTracker(console, pipeline.stages_for(job))
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="cutter_") as tmp:
        try:
            with tracker:
                pipeline.run_job(job, tracker, Path(tmp))
        except FFmpegError as err:
            ui.error_panel(console, str(err))
            return 1
        except (FileNotFoundError, RuntimeError) as err:
            ui.error_panel(console, str(err))
            return 1

    ui.result_panel(console, job, tracker, time.monotonic() - started)
    return 0


def main() -> int:
    console = Console()
    try:
        return run(console)
    except (KeyboardInterrupt, EOFError):
        console.print("\n[yellow]Cancelled.[/]")
        return 130
