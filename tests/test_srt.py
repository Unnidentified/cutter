from __future__ import annotations

from cutter.media import pick_english_sub_stream
from cutter.srt import Cue, parse_srt_text

SAMPLE = """1
00:00:03,420 --> 00:00:05,754
FINCH:
You are being watched.

2
00:38:03,000 --> 00:38:05,500
<i>Italic</i> {\\an8}line

3
00:38:34,000 --> 00:38:40,000
Runs past the end.

4
00:39:00,000 --> 00:39:02,000
Outside the clip.
"""


def test_parse_srt_rebases_and_clips():
    cues = parse_srt_text(SAMPLE, offset=38 * 60 + 2, duration=34)
    assert cues == [
        Cue(1.0, 3.5, "Italic line"),
        Cue(32.0, 34.0, "Runs past the end."),
    ]


def test_parse_srt_ignores_malformed_blocks():
    assert parse_srt_text("garbage\n\nmore garbage", 0, 10) == []


def test_pick_english_prefers_eng_then_first():
    streams = [
        {"index": 0, "codec_type": "video"},
        {"index": 1, "codec_type": "subtitle", "tags": {"language": "dan"}},
        {"index": 2, "codec_type": "subtitle", "tags": {"language": "eng"}},
    ]
    assert pick_english_sub_stream(streams)["index"] == 2
    assert pick_english_sub_stream(streams[:2])["index"] == 1
    assert pick_english_sub_stream(streams[:1]) is None
