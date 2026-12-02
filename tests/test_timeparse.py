from __future__ import annotations

import pytest

from cutter.timeparse import (
    clean_path,
    default_output_name,
    fmt_bytes,
    fmt_clock,
    fmt_time_tag,
    parse_end,
    parse_time,
)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("38:02", 2282),
        ("38-02", 2282),
        ("1:02:03", 3723),
        ("00:38:02", 2282),
        ("2282", 2282),
        ("38:02.5", 2282.5),
        ("38:02,5", 2282.5),
    ],
)
def test_parse_time(raw, expected):
    assert parse_time(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "1:2:3:4", "x:10"])
def test_parse_time_rejects_garbage(raw):
    with pytest.raises(ValueError):
        parse_time(raw)


def test_parse_end_relative_and_absolute():
    assert parse_end("+34", 2282) == 2316
    assert parse_end("38:36", 2282) == 2316


def test_formatting():
    assert fmt_clock(2282) == "38:02"
    assert fmt_clock(3723) == "1:02:03"
    assert fmt_time_tag(2282) == "38m02s"
    assert fmt_time_tag(3723) == "1h02m03s"
    assert fmt_bytes(512) == "512 B"
    assert fmt_bytes(38 * 1024 * 1024) == "38.0 MB"


def test_clean_path_strips_quotes_and_escapes():
    assert clean_path("'/tmp/a b.srt'") == "/tmp/a b.srt"
    assert clean_path("/tmp/a\\ b.srt") == "/tmp/a b.srt"


def test_default_output_name_from_url():
    url = "https://x.example/d/ABC/Person.of.Interest.S01E03.Mission.Creep.mkv"
    assert (
        default_output_name(url, 2282, 2316)
        == "Person.of.Interest.S01E03.Mission.Creep.38m02s-38m36s.mp4"
    )


def test_default_output_name_from_local_path():
    assert default_output_name("/videos/My Movie.mkv", 5, 65) == "My_Movie.00m05s-01m05s.mp4"
