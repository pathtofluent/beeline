"""Tests for the spans Beeline keeps. No ffmpeg needed.
Run:  python3 tests/test_spans.py
Example numbers refer to section 4 of SPEC.md."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import beeline as bl



def cue(start_s, end_s, text="Hola."):
    return (int(round(start_s * 1000)), int(round(end_s * 1000)), text)


def test_example_1_two_lines_far_apart_make_two_spans():
    spans = bl.make_spans([cue(10, 12), cue(20, 21)])
    assert spans == [[9500, 12500], [19500, 21500]]
    assert bl.total_ms(spans) == 5000


def test_example_2_overlapping_padded_spans_merge():
    assert bl.make_spans([cue(10, 12), cue(12.8, 14)]) == [[9500, 14500]]


def test_example_3_spans_under_the_smallest_gap_merge():
    assert bl.make_spans([cue(10, 12), cue(13.2, 14)]) == [[9500, 14500]]


def test_example_4_spans_over_the_smallest_gap_stay_apart():
    assert bl.make_spans([cue(10, 12), cue(13.4, 14)]) == [[9500, 12500], [12900, 14500]]


def test_a_gap_of_exactly_the_smallest_gap_stays_apart():
    assert bl.make_spans([cue(10, 12), cue(13.3, 14)]) == [[9500, 12500], [12800, 14500]]


def test_example_5_a_span_never_starts_before_zero():
    assert bl.make_spans([cue(0.2, 1.5)]) == [[0, 2000]]


def test_example_6_a_span_never_ends_after_the_audio():
    assert bl.make_spans([cue(3118, 3119.8)], duration_ms=3120000) == [[3117500, 3120000]]


def test_example_13_only_sound_effects_gives_no_spans():
    assert bl.make_spans([cue(1, 2, "[música]"), cue(5, 6, "[música tensa]")]) == []


def test_example_19_shift_moves_the_times_first():
    assert bl.make_spans([cue(10, 12)], shift_ms=-400) == [[9100, 12100]]


def test_rule_16_touching_spans_merge_even_with_no_smallest_gap():
    assert bl.make_spans([cue(10, 12), cue(13, 14)], min_gap_ms=0) == [[9500, 14500]]


def test_zero_padding_and_zero_gap_keeps_the_lines_as_they_are():
    spans = bl.make_spans([cue(10, 12), cue(12.1, 14)], padding_ms=0, min_gap_ms=0)
    assert spans == [[10000, 12000], [12100, 14000]]


def test_ignored_lines_between_spoken_ones_are_cut_out():
    spans = bl.make_spans([cue(10, 12), cue(20, 25, "♪♪"), cue(40, 41)])
    assert spans == [[9500, 12500], [39500, 41500]]


def test_cues_out_of_order_are_sorted():
    assert bl.make_spans([cue(20, 21), cue(10, 12)]) == [[9500, 12500], [19500, 21500]]


def test_a_line_inside_another_does_not_shorten_the_span():
    assert bl.make_spans([cue(10, 20), cue(12, 13)]) == [[9500, 20500]]


def test_a_cue_that_ends_before_it_starts_is_dropped():
    assert bl.make_spans([cue(12, 10), cue(20, 21)]) == [[19500, 21500]]


def test_a_line_shifted_wholly_past_the_end_is_dropped():
    assert bl.make_spans([cue(100, 101)], duration_ms=50000) == []


def test_sung_lines_can_be_kept():
    sung = [cue(10, 12, "♪ Bella ciao, bella ciao ♪")]
    assert bl.make_spans(sung) == []
    assert bl.make_spans(sung, skip_sung=False) == [[9500, 12500]]


def test_minutes_are_whole_and_never_zero():
    assert bl.minutes(52 * 60000) == "52 min"
    assert bl.minutes(20000) == "1 min"
    assert bl.minutes(31.4 * 60000) == "31 min"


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
