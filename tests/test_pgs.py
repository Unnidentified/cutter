from __future__ import annotations

import struct

from cutter.pgs import clean_ocr_text, decode_rle, parse_pgs, ycbcr_to_rgba

RED = (255, 0, 0, 255)


def _segment(seg_type: int, payload: bytes, pts_seconds: float = 0.0) -> bytes:
    pts = int(pts_seconds * 90000)
    return b"PG" + struct.pack(">II", pts, 0) + bytes([seg_type]) + struct.pack(">H", len(payload)) + payload


def test_ycbcr_white_and_black():
    assert ycbcr_to_rgba(255, 128, 128, 255) == (255, 255, 255, 255)
    assert ycbcr_to_rgba(0, 128, 128, 255) == (0, 0, 0, 255)


def test_decode_rle_runs_and_transparency():
    # 3 pixels of colour 1, then 1 transparent pixel, end of line
    data = bytes([0x00, 0x83, 0x01, 0x00, 0x01, 0x00, 0x00])
    # 0x00 0x01 = 1 transparent pixel (color 0, count 1)
    img = decode_rle(data, 4, 1, {1: RED})
    assert [img.getpixel((x, 0)) for x in range(3)] == [RED] * 3
    assert img.getpixel((3, 0))[3] == 0


def test_parse_pgs_builds_timed_event():
    # PDS: palette id/version, then entry 1 = white
    pds = bytes([0, 0, 1, 255, 128, 128, 255])
    # ODS: id=1, version=0, sequence flag=0xC0 (first+last), data length (3 bytes),
    # width=2, height=1, RLE: 2 px of colour 1, end of line.
    rle = bytes([0x00, 0x82, 0x01, 0x00, 0x00])
    ods = struct.pack(">HBB", 1, 0, 0xC0) + (len(rle) + 4).to_bytes(3, "big") + struct.pack(">HH", 2, 1) + rle
    # PCS with one object, then a PCS with zero objects to clear it.
    pcs_show = bytes(10) + bytes([1])
    pcs_clear = bytes(10) + bytes([0])
    stream = (
        _segment(0x16, pcs_show, 1.0)
        + _segment(0x14, pds, 1.0)
        + _segment(0x15, ods, 1.0)
        + _segment(0x16, pcs_clear, 3.5)
    )
    events = parse_pgs(stream, duration=10.0)
    assert len(events) == 1
    assert (events[0].start, events[0].end) == (1.0, 3.5)
    assert events[0].image.size == (2, 1)
    assert events[0].image.getpixel((0, 0)) == (255, 255, 255, 255)


def test_parse_pgs_drops_events_outside_clip():
    pds = bytes([0, 0, 1, 255, 128, 128, 255])
    rle = bytes([0x00, 0x82, 0x01, 0x00, 0x00])
    ods = struct.pack(">HBB", 1, 0, 0xC0) + (len(rle) + 4).to_bytes(3, "big") + struct.pack(">HH", 2, 1) + rle
    stream = (
        _segment(0x16, bytes(10) + bytes([1]), 20.0)
        + _segment(0x14, pds, 20.0)
        + _segment(0x15, ods, 20.0)
        + _segment(0x16, bytes(10) + bytes([0]), 22.0)
    )
    assert parse_pgs(stream, duration=10.0) == []


def test_parse_pgs_combines_multi_object_composition():
    pds = bytes([0, 0, 1, 255, 128, 128, 255, 2, 76, 255, 84, 255])
    rle1 = bytes([0x00, 0x82, 0x01, 0x00, 0x00])
    rle2 = bytes([0x00, 0x82, 0x02, 0x00, 0x00])
    ods1 = struct.pack(">HBB", 1, 0, 0xC0) + (len(rle1) + 4).to_bytes(3, "big") + struct.pack(">HH", 2, 1) + rle1
    ods2 = struct.pack(">HBB", 2, 0, 0xC0) + (len(rle2) + 4).to_bytes(3, "big") + struct.pack(">HH", 2, 1) + rle2
    # Object 2 is above object 1 (y=100 vs y=900)
    pcs = bytes(10) + bytes([2]) + struct.pack(">HBBHH", 1, 0, 0, 100, 900) + struct.pack(">HBBHH", 2, 1, 0, 100, 100)
    stream = (
        _segment(0x16, pcs, 1.0)
        + _segment(0x14, pds, 1.0)
        + _segment(0x15, ods1, 1.0)
        + _segment(0x15, ods2, 1.0)
        + _segment(0x16, bytes(10) + bytes([0]), 3.0)
    )
    events = parse_pgs(stream, duration=10.0)
    assert len(events) == 1
    img = events[0].image
    # Two 1px objects separated by a 16px vertical gap -> height 18, top row is obj 2 (red-ish), bottom row is obj 1 (white)
    assert img.height == 18
    assert img.getpixel((0, 0)) != (255, 255, 255, 255)
    assert img.getpixel((0, 17)) == (255, 255, 255, 255)


def test_clean_ocr_text_fixes_pipes_and_spaces():
    assert clean_ocr_text("  | think |'m   ready.\n\n| won't  go. ") == "I think I'm ready.\nI won't go."
