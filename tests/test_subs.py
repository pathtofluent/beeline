"""Tests for reading subtitle files: SubRip, WebVTT and Advanced SubStation.
Run:  python3 tests/test_subs.py"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import beeline as bl


SRT = """1
00:00:10,000 --> 00:00:12,000
Hola.

2
00:00:20,500 --> 00:00:21,250 X1:100 X2:200
<i>- ¿Qué?</i>
- Nada.

3
01:02:03,004 --> 01:02:04,005
[música]
"""

VTT = """WEBVTT

NOTE made by hand

intro
00:10.000 --> 00:12.000 align:start
Bonjour.

01:00:00.500 --> 01:00:02.000
Au revoir.
"""

ASS = """[Script Info]
Title: test

[V4+ Styles]
Format: Name, Fontname
Style: Default,Arial

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:10.00,0:00:12.00,Default,,0,0,0,,{\\an8}Hola, ¿qué tal?
Comment: 0,0:00:13.00,0:00:14.00,Default,,0,0,0,,not a line
Dialogue: 0,0:01:00.50,0:01:02.25,Default,,0,0,0,,Uno\\NDos
"""


def test_srt_times_and_text():
    cues = bl.parse_subs(SRT, ".srt")
    assert cues == [
        (10000, 12000, "Hola."),
        (20500, 21250, "<i>- ¿Qué?</i>\n- Nada."),
        (3723004, 3724005, "[música]"),
    ]


def test_srt_with_windows_line_endings():
    assert bl.parse_subs(SRT.replace("\n", "\r\n"), "srt") == bl.parse_subs(SRT, "srt")


def test_srt_with_no_blank_lines_between_cues():
    text = "1\n00:00:01,000 --> 00:00:02,000\nUno.\n2\n00:00:03,000 --> 00:00:04,000\nDos.\n"
    assert bl.parse_subs(text, "srt") == [(1000, 2000, "Uno."), (3000, 4000, "Dos.")]


def test_a_cue_with_no_text_is_read_as_empty():
    text = "1\n00:00:01,000 --> 00:00:02,000\n\n2\n00:00:03,000 --> 00:00:04,000\nDos.\n"
    assert bl.parse_subs(text, "srt") == [(1000, 2000, ""), (3000, 4000, "Dos.")]


def test_vtt_times_without_hours_and_with_settings():
    assert bl.parse_subs(VTT, ".vtt") == [
        (10000, 12000, "Bonjour."),
        (3600500, 3602000, "Au revoir."),
    ]


def test_ass_dialogue_lines_only_and_commas_in_the_text():
    assert bl.parse_subs(ASS, ".ass") == [
        (10000, 12000, "{\\an8}Hola, ¿qué tal?"),
        (60500, 62250, "Uno\nDos"),
    ]


def test_ass_is_recognised_without_its_extension():
    assert len(bl.parse_subs(ASS, "")) == 2
    assert len(bl.parse_subs(SRT, "")) == 3


def test_text_is_decoded_from_common_encodings():
    assert bl.decode_text("¿Qué?".encode("utf-8")) == "¿Qué?"
    assert bl.decode_text(b"\xef\xbb\xbf" + "¿Qué?".encode("utf-8")) == "¿Qué?"
    assert bl.decode_text("¿Qué?".encode("utf-16")) == "¿Qué?"
    assert bl.decode_text("¿Qué?".encode("cp1252")) == "¿Qué?"


def test_a_whole_file_from_text_to_spans():
    spans = bl.make_spans(bl.parse_subs(SRT, "srt"))
    assert spans == [[9500, 12500], [20000, 21750]]


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("ok    ", name)
        except Exception as e:
            failed += 1
            print("FAILED", name, repr(e))
    print("%d passed, %d failed" % (len(tests) - failed, failed))
    sys.exit(1 if failed else 0)
