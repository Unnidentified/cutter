"""Terminal UI: live per-stage progress bars, prompts and summary panels (built on rich)."""

from __future__ import annotations

import time
from collections.abc import Sequence

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, ProgressColumn, Task, TaskProgressColumn, TextColumn
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from .config import VOICE_MODELS
from .pipeline import Job
from .timeparse import fmt_bytes, fmt_clock

TOTAL = 1000  # every stage is a 0..TOTAL bar; callers pass fractions


class StatusColumn(ProgressColumn):
    """○ pending · spinner running · ✔ done · ✖ failed."""

    def __init__(self) -> None:
        super().__init__()
        self._spinner = Spinner("dots", style="cyan")

    def render(self, task: Task):
        state = task.fields.get("state", "pending")
        if state == "running":
            return self._spinner.render(task.get_time())
        symbol, style = {
            "done": ("✔", "bold green"),
            "failed": ("✖", "bold red"),
        }.get(state, ("○", "dim"))
        return Text(symbol, style=style)


class TimingColumn(ProgressColumn):
    """Elapsed time (and ETA while running); blank until the stage starts."""

    def render(self, task: Task):
        if task.fields.get("state", "pending") == "pending":
            return Text("")
        elapsed = task.finished_time if task.finished_time is not None else task.elapsed
        if elapsed is None:
            return Text("")
        text = fmt_clock(elapsed)
        if task.fields.get("state") == "running" and task.time_remaining is not None:
            text += f" · eta {fmt_clock(task.time_remaining)}"
        return Text(text, style="dim")


class StageTracker:
    """Implements the pipeline's tracker protocol with one rich progress bar per stage."""

    def __init__(self, console: Console, stages: Sequence[tuple[str, str]]) -> None:
        width = max(len(label) for _, label in stages)
        self.progress = Progress(
            StatusColumn(),
            TextColumn(f"[bold]{{task.description:<{width}}}"),
            BarColumn(bar_width=34, style="grey23", complete_style="cyan", finished_style="green"),
            TaskProgressColumn(),
            TimingColumn(),
            TextColumn("[dim]{task.fields[detail]}"),
            console=console,
        )
        self._ids = {
            key: self.progress.add_task(label, total=TOTAL, start=False, state="pending", detail="")
            for key, label in stages
        }
        self._started: dict[str, float] = {}
        self.durations: dict[str, float] = {}
        self._current: str | None = None

    # context manager: owns the live display
    def __enter__(self) -> "StageTracker":
        self.progress.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None and self._current is not None:
            self.progress.update(self._ids[self._current], state="failed")
        self.progress.stop()

    # tracker protocol
    def begin(self, key: str, detail: str = "") -> None:
        self._current = key
        self._started[key] = time.monotonic()
        self.progress.start_task(self._ids[key])
        self.progress.update(self._ids[key], state="running", detail=detail)

    def fraction(self, key: str, fraction: float, detail: str | None = None) -> None:
        # stop just short of TOTAL: only finish() marks a stage complete
        completed = min(max(fraction, 0.0), 0.999) * TOTAL
        fields = {} if detail is None else {"detail": detail}
        self.progress.update(self._ids[key], completed=completed, **fields)

    def finish(self, key: str, detail: str = "") -> None:
        self.durations[key] = time.monotonic() - self._started.get(key, time.monotonic())
        self.progress.update(self._ids[key], completed=TOTAL, state="done", detail=detail)
        if self._current == key:
            self._current = None


# ── static pieces ────────────────────────────────────────────────────────────

def banner(console: Console) -> None:
    console.print(
        Panel.fit(
            "[bold cyan]cutter[/]  [dim]cut · subtitle · isolate voice[/]",
            border_style="cyan",
            padding=(0, 2),
        )
    )


def voice_menu(console: Console) -> None:
    table = Table.grid(padding=(0, 2))
    table.add_row("[bold cyan]1[/]", "[bold]Off[/]", "[dim]keep the original audio[/]")
    for model in VOICE_MODELS:
        table.add_row(f"[bold cyan]{model.key}[/]", f"[bold]{model.name}[/]", f"[dim]{model.blurb}[/]")
    console.print(Panel(table, title="Voice isolation (UVR)", title_align="left", border_style="dim"))


def plan_panel(console: Console, job: Job) -> None:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="dim", justify="right")
    grid.add_column()
    grid.add_row("source", job.source if len(job.source) < 80 else job.source[:38] + "…" + job.source[-39:])
    grid.add_row("range", f"{fmt_clock(job.start)} → {fmt_clock(job.end)}  [dim]({job.duration:.0f}s)[/]")
    grid.add_row("subtitles", str(job.subs) if job.subs else "embedded English (OCR if PGS)")
    grid.add_row("voice", job.voice.name if job.voice else "original audio")
    grid.add_row("codec", job.codec.label)
    grid.add_row("output", str(job.output))
    console.print(Panel(grid, title="Plan", title_align="left", border_style="dim"))


def history_panel(console: Console, entries: list[dict], limit: int = 15) -> None:
    if not entries:
        console.print("[dim]No history recorded yet.[/]")
        return
    table = Table(show_header=True, header_style="bold cyan", box=None, pad_edge=False)
    table.add_column("#", justify="right", style="cyan")
    table.add_column("Range", style="bold")
    table.add_column("Voice", style="dim")
    table.add_column("Codec", style="dim")
    table.add_column("Output")
    for idx, entry in enumerate(entries[:limit], 1):
        rng = f"{fmt_clock(entry['start'])}→{fmt_clock(entry['end'])}"
        table.add_row(
            str(idx),
            rng,
            entry.get("voice") or "off",
            entry.get("codec") or "x264",
            entry.get("output", ""),
        )
    console.print(Panel(table, title="Recent clips (use --redo N)", title_align="left", border_style="dim"))


def result_panel(console: Console, job: Job, tracker: StageTracker, elapsed: float) -> None:
    size = fmt_bytes(job.output.stat().st_size) if job.output.exists() else "?"
    timings = " · ".join(f"{key} {fmt_clock(secs)}" for key, secs in tracker.durations.items())
    body = Text.assemble(
        (str(job.output), "bold"), (f"  ({size})\n", "dim"), (f"{timings}  ·  total {fmt_clock(elapsed)}", "dim")
    )
    console.print(Panel(body, title="✔ Done", title_align="left", border_style="green"))


def error_panel(console: Console, message: str) -> None:
    console.print(Panel(Text(message), title="✖ Failed", title_align="left", border_style="red"))
