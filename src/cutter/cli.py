"""CLI entry point: supports both non-interactive flags and guided interactive prompts."""

from __future__ import annotations

import argparse
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from rich.console import Console
from rich.prompt import Prompt

from . import history, pipeline, ui
from .config import DEFAULT_CODEC, OUTPUT_DIR, VIDEO_CODECS, VOICE_MODELS, voice_by_slug
from .ffmpeg import FFmpegError
from .pipeline import Job
from .timeparse import clean_path, default_output_name, parse_end, parse_time


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cutter",
        description="Cut clips from remote/local videos, burn styled subtitles, and isolate voice with UVR.",
    )
    parser.add_argument("source", nargs="?", help="Video URL or local file path")
    parser.add_argument("start", nargs="?", help="Start time (e.g. 38:02, 38-02, 2282)")
    parser.add_argument("end", nargs="?", help="End time (e.g. 38:36 or +34)")
    parser.add_argument("-s", "--subs", help="External .srt file (omit to use embedded English)")
    parser.add_argument(
        "-v", "--voice",
        choices=["off", *(m.slug for m in VOICE_MODELS)],
        help="UVR voice isolation model (default: off)",
    )
    parser.add_argument(
        "-c", "--codec",
        choices=list(VIDEO_CODECS.keys()),
        help=f"Video encoder preset (default: {DEFAULT_CODEC})",
    )
    parser.add_argument("-o", "--output", help="Output .mp4 path (default: ~/Desktop/<auto>.mp4)")
    parser.add_argument(
        "--redo",
        nargs="?",
        const=1,
        type=int,
        metavar="N",
        help="Re-run the Nth most recent job from history (default: 1 = latest)",
    )
    parser.add_argument("--history", action="store_true", help="Show recent clips and exit")
    return parser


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


def collect_job(console: Console, args: argparse.Namespace) -> Job:
    source = clean_path(args.source) if args.source else _ask(console, "[bold cyan]Video URL or path[/]", _non_empty)
    start = parse_time(args.start) if args.start else _ask(console, "[bold cyan]Start[/] [dim](e.g. 38:02)[/]", parse_time)

    if args.end:
        end = parse_end(args.end, start)
        if end <= start:
            raise ValueError("End must be after start.")
    else:
        while True:
            end = _ask(console, "[bold cyan]End[/]   [dim](e.g. 38:36 or +34)[/]", lambda r: parse_end(r, start))
            if end > start:
                break
            console.print("[red]End must be after start.[/]")

    non_interactive = bool(args.source and args.start and args.end)
    if args.subs is not None:
        subs = _optional_file(args.subs)
    elif non_interactive:
        subs = None
    else:
        subs = _ask(
            console,
            "[bold cyan]Subtitles[/] [dim](.srt path, blank = embedded English)[/]",
            _optional_file,
            default="",
            show_default=False,
        )

    if args.voice is not None:
        voice = voice_by_slug(args.voice)
    elif non_interactive:
        voice = None
    else:
        ui.voice_menu(console)
        choice = Prompt.ask(
            "[bold cyan]Voice isolation[/]",
            console=console,
            choices=["1", *(m.key for m in VOICE_MODELS)],
            default="1",
        )
        voice = next((m for m in VOICE_MODELS if m.key == choice), None)

    codec = VIDEO_CODECS[args.codec or DEFAULT_CODEC]
    output = Path(clean_path(args.output)) if args.output else OUTPUT_DIR / default_output_name(source, start, end)
    return Job(source=source, start=start, end=end, output=output, subs=subs, voice=voice, codec=codec)


def resolve_redo_job(args: argparse.Namespace) -> Job:
    entries = history.load_history()
    idx = args.redo
    if not entries or idx < 1 or idx > len(entries):
        raise ValueError(f"No history entry #{idx} (have {len(entries)}).")
    return history.job_from_entry(
        entries[idx - 1],
        voice=voice_by_slug(args.voice) if args.voice is not None else None,
        voice_set=args.voice is not None,
        codec=VIDEO_CODECS[args.codec] if args.codec else None,
        output=Path(clean_path(args.output)) if args.output else None,
    )


def run(console: Console, argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.history:
        ui.history_panel(console, history.load_history())
        return 0

    ui.banner(console)
    try:
        job = resolve_redo_job(args) if args.redo is not None else collect_job(console, args)
    except ValueError as err:
        ui.error_panel(console, str(err))
        return 2

    console.print()
    ui.plan_panel(console, job)

    tracker = ui.StageTracker(console, pipeline.stages_for(job))
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="cutter_") as tmp:
        try:
            with tracker:
                pipeline.run_job(job, tracker, Path(tmp))
        except (FFmpegError, FileNotFoundError, RuntimeError) as err:
            ui.error_panel(console, str(err))
            return 1

    history.record_job(job)
    ui.result_panel(console, job, tracker, time.monotonic() - started)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    console = Console()
    try:
        return run(console, argv)
    except (KeyboardInterrupt, EOFError):
        console.print("\n[yellow]Cancelled.[/]")
        return 130
