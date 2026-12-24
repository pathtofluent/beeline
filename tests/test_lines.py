"""Tests for which subtitle lines Beeline counts as speech.
Run:  python3 tests/test_lines.py
Example numbers refer to section 4 of SPEC.md."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import beeline as bl



def test_example_7_music_symbols_alone_are_ignored():
    assert not bl.counts_as_speech("♪♪")
    assert not bl.counts_as_speech("♪ ♫ ～")
    assert not bl.counts_as_speech("♪♪", skip_sung=False)


def test_example_8_a_bracketed_line_is_ignored():
    assert not bl.counts_as_speech("[música tensa]")
    assert not bl.counts_as_speech("(suspira)")
    assert not bl.counts_as_speech("{risas}")
    assert not bl.counts_as_speech("[música]\n[pasos]")


def test_example_9_speech_beside_a_bracketed_part_is_kept():
    assert bl.counts_as_speech("(suspira) No lo sé.")
    assert bl.counts_as_speech("[risas]\nVamos.")


def test_example_10_a_sung_line_is_ignored_unless_switched_on():
    assert not bl.counts_as_speech("♪ Bella ciao, bella ciao ♪")
    assert bl.counts_as_speech("♪ Bella ciao, bella ciao ♪", skip_sung=False)
    assert not bl.counts_as_speech("<i>♪ Una mattina\nmi son svegliato ♪</i>")


def test_a_line_with_one_music_symbol_is_not_sung():
    assert bl.counts_as_speech("♪ Canta conmigo")
    assert not bl.is_sung("♪")


def test_example_11_formatting_does_not_hide_speech():
    assert bl.counts_as_speech("<i>- ¿Qué?</i>")
    assert bl.counts_as_speech("{\\an8}Buenos días.")
    assert bl.counts_as_speech('<font color="#ffff00">Oui.</font>')


def test_example_12_a_line_empty_under_its_formatting_is_ignored():
    assert not bl.counts_as_speech("<i></i>")
    assert not bl.counts_as_speech("{\\an8}")
    assert not bl.counts_as_speech("")
    assert not bl.counts_as_speech("  \n ")


def test_rule_13_a_dash_or_name_does_not_make_a_line_count():
    assert not bl.counts_as_speech("- [risas]")
    assert not bl.counts_as_speech("TOKIO: (suspira)")
    assert not bl.counts_as_speech("- [risas]\n- (tose)")


def test_rule_13_a_dash_or_name_does_not_stop_a_line_counting():
    assert bl.counts_as_speech("- ¿Qué?")
    assert bl.counts_as_speech("TOKIO: Vámonos.")
    assert bl.counts_as_speech("- [risas]\n- Hola.")
    assert bl.counts_as_speech("Son las diez: vamos.")


def test_punctuation_alone_is_not_speech():
    assert not bl.counts_as_speech("...")
    assert not bl.counts_as_speech("- ¿?")


def test_numbers_and_other_scripts_are_speech():
    assert bl.counts_as_speech("1984")
    assert bl.counts_as_speech("はい")


def test_nested_brackets_are_ignored():
    assert not bl.counts_as_speech("[música (suave)]")


def test_strip_markup_removes_tags_only():
    assert bl.strip_markup("<b>Hola</b> {\\i1}tú{\\i0} {aparte}") == "Hola tú {aparte}"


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
