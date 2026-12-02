from __future__ import annotations

from pathlib import Path

from rich.console import Console

from cutter import cli, history
from cutter.config import VIDEO_CODECS, VOICE_MODELS
from cutter.pipeline import Job


def test_history_roundtrip_newest_first(tmp_path):
    log = tmp_path / "history.jsonl"
    j1 = Job("https://example.com/a.mkv", 10.0, 20.0, tmp_path / "a.mp4")
    j2 = Job(
        "https://example.com/b.mkv", 30.0, 45.0, tmp_path / "b.mp4",
        voice=VOICE_MODELS[0], codec=VIDEO_CODECS["vt-hevc"],
    )
    history.record_job(j1, log)
    history.record_job(j2, log)

    entries = history.load_history(log)
    assert [e["source"] for e in entries] == [j2.source, j1.source]

    restored = history.job_from_entry(entries[0])
    assert restored.source == j2.source
    assert restored.voice == VOICE_MODELS[0]
    assert restored.codec == VIDEO_CODECS["vt-hevc"]


def test_history_job_overrides(tmp_path):
    log = tmp_path / "history.jsonl"
    history.record_job(Job("x.mkv", 5.0, 15.0, tmp_path / "x.mp4", voice=VOICE_MODELS[0]), log)
    entry = history.load_history(log)[0]

    overridden = history.job_from_entry(
        entry, voice=None, voice_set=True, codec=VIDEO_CODECS["vt-h264"], output=tmp_path / "new.mp4"
    )
    assert overridden.voice is None
    assert overridden.codec == VIDEO_CODECS["vt-h264"]
    assert overridden.output == tmp_path / "new.mp4"


def test_cli_non_interactive_args_parsing(tmp_path):
    args = cli.build_parser().parse_args([
        "https://example.com/ep.mkv", "38:02", "+34",
        "--voice", "roformer", "--codec", "vt-h264", "-o", str(tmp_path / "clip.mp4"),
    ])
    job = cli.collect_job(Console(record=True), args)
    assert job.start == 2282.0 and job.end == 2316.0
    assert job.voice == VOICE_MODELS[0]
    assert job.codec == VIDEO_CODECS["vt-h264"]
    assert job.output == Path(tmp_path / "clip.mp4")


def test_cli_history_flag_prints_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(history, "HISTORY_FILE", tmp_path / "missing.jsonl")
    console = Console(record=True)
    assert cli.run(console, ["--history"]) == 0
    assert "No history" in console.export_text()
