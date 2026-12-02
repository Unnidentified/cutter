from __future__ import annotations

import pytest
from rich.console import Console

from cutter.ui import TOTAL, StageTracker


def _tracker():
    console = Console(record=True, force_terminal=False, width=100)
    return StageTracker(console, [("cut", "Cut clip"), ("render", "Render & export")]), console


def _task(tracker, key):
    return tracker.progress.tasks[tracker._ids[key]]


def test_stages_start_pending_and_unstarted():
    tracker, _ = _tracker()
    task = _task(tracker, "cut")
    assert task.fields["state"] == "pending" and task.completed == 0 and task.start_time is None


def test_fraction_never_completes_a_stage_on_its_own():
    tracker, _ = _tracker()
    with tracker:
        tracker.begin("cut", "connecting…")
        tracker.fraction("cut", 1.0, "2.0x realtime")
        task = _task(tracker, "cut")
        assert task.completed < TOTAL and not task.finished
        assert task.fields["state"] == "running" and task.fields["detail"] == "2.0x realtime"
        tracker.finish("cut", "38.0 MB")
        assert task.finished and task.fields["state"] == "done"
        assert "cut" in tracker.durations


def test_fraction_without_detail_keeps_previous_detail():
    tracker, _ = _tracker()
    with tracker:
        tracker.begin("cut", "hello")
        tracker.fraction("cut", 0.5)
        assert _task(tracker, "cut").fields["detail"] == "hello"
        assert _task(tracker, "cut").completed == pytest.approx(0.5 * TOTAL)


def test_exception_marks_current_stage_failed():
    tracker, _ = _tracker()
    with pytest.raises(RuntimeError):
        with tracker:
            tracker.begin("cut")
            raise RuntimeError("boom")
    assert _task(tracker, "cut").fields["state"] == "failed"


def test_final_render_shows_every_stage():
    tracker, console = _tracker()
    with tracker:
        tracker.begin("cut")
        tracker.finish("cut", "1.0 MB")
    out = console.export_text()
    assert "Cut clip" in out and "Render & export" in out and "100%" in out
