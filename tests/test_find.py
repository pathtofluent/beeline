"""Tests for finding an episode's subtitles and audio track. No ffmpeg needed.
Run:  python3 tests/test_find.py
Example numbers refer to section 4 of SPEC.md."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import beeline as bl


VIDEO = "La casa de papel_S01E02_Imprudencias letales.mp4"


def names(found):
    return [f["name"] for f in found]


def stream(kind, codec, language=None, **more):
    s = {"codec_type": kind, "codec_name": codec}
    if language:
        s["tags"] = {"language": language}
    s.update(more)
    return s


def test_rule_4_a_subtitle_named_after_the_video_belongs_to_it():
    folder = [VIDEO, "La casa de papel_S01E02_Imprudencias letales.srt",
              "La casa de papel_S01E03_Errar al disparar.srt", "notes.txt"]
    found = bl.find_subtitle_files(VIDEO, folder, "es")
    assert names(found) == ["La casa de papel_S01E02_Imprudencias letales.srt"]
    assert found[0]["match"] == "name"


def test_rule_4_failing_that_the_same_episode_number_belongs():
    found = bl.find_subtitle_files("Show.S01E03.mkv", ["Show S01E03 Title.es.srt", "Show S01E04.es.srt"], "es")
    assert names(found) == ["Show S01E03 Title.es.srt"]
    assert found[0]["match"] == "episode" and found[0]["language"] == "es"


def test_rule_4_a_longer_episode_number_is_not_the_same_name():
    assert bl.find_subtitle_files("Show S01E01.mp4", ["Show S01E010.srt"], "es") == []


def test_rule_2a_dot_files_are_never_read():
    folder = ["._Lupin_S01E01_Chapter 1.srt", "Lupin_S01E01_Chapter 1.srt", ".hidden.srt"]
    assert names(bl.find_subtitle_files("Lupin_S01E01_Chapter 1.mp4", folder, "fr")) == [
        "Lupin_S01E01_Chapter 1.srt"]


def test_rule_5_languages_marked_in_the_file_name():
    v = "Show S01E03.mkv"
    assert bl.subtitle_language("Show S01E03.es.srt", v) == "es"
    assert bl.subtitle_language("Show S01E03.spa.srt", v) == "es"
    assert bl.subtitle_language("Show S01E03.Spanish.srt", v) == "es"
    assert bl.subtitle_language("Show S01E03 español.srt", v) == "es"
    assert bl.subtitle_language("Show S01E03.es-419.forced.srt", v) == "es"
    assert bl.subtitle_language("Show S01E03.fr.srt", v) == "fr"
    assert bl.subtitle_language("Show S01E03.srt", v) == ""


def test_rule_5_a_word_in_the_title_is_not_a_language():
    assert bl.subtitle_language(VIDEO[:-4] + ".srt", VIDEO) == ""
    assert bl.subtitle_language("It_S01E01_De nada.srt", "It_S01E01_De nada.mp4") == ""


def test_rule_5_the_wanted_language_comes_first_then_unmarked_then_others():
    folder = ["Show S01E03.en.srt", "Show S01E03.srt", "Show S01E03.es.srt"]
    found = bl.find_subtitle_files("Show S01E03.mkv", folder, "es")
    assert names(found) == ["Show S01E03.es.srt", "Show S01E03.srt", "Show S01E03.en.srt"]
    assert bl.choose_subtitles(found, [], "es") == ("file:Show S01E03.es.srt", "")


def test_example_17_an_unmarked_file_is_used_and_the_row_says_so():
    found = bl.find_subtitle_files("Show_S01E03.mp4", ["Show_S01E03.srt"], "es")
    assert bl.choose_subtitles(found, [], "es") == (
        "file:Show_S01E03.srt", "language not marked in file name")


def test_a_file_marked_with_another_language_is_not_chosen():
    found = bl.find_subtitle_files("Show S01E03.mkv", ["Show S01E03.en.srt"], "es")
    assert names(found) == ["Show S01E03.en.srt"]
    assert bl.choose_subtitles(found, [], "es") == ("", "no subtitles")


def test_rule_6_a_separate_file_wins_over_a_track_inside_the_video():
    tracks = bl.subtitle_tracks([stream("video", "h264"), stream("subtitle", "subrip", "spa")])
    found = bl.find_subtitle_files("Show S01E03.mkv", ["Show S01E03.srt"], "es")
    assert bl.choose_subtitles(found, tracks, "es")[0] == "file:Show S01E03.srt"
    assert bl.choose_subtitles([], tracks, "es") == ("embedded:0", "subtitles inside the video")


def test_rule_6_only_text_tracks_in_the_language_count():
    tracks = bl.subtitle_tracks([
        stream("subtitle", "hdmv_pgs_subtitle", "spa"),
        stream("subtitle", "subrip", "eng"),
        stream("subtitle", "ass", "spa"),
    ])
    assert [t["text"] for t in tracks] == [False, True, True]
    assert bl.choose_subtitles([], tracks, "es")[0] == "embedded:2"
    assert bl.choose_subtitles([], tracks, "fr") == ("", "no subtitles")


def test_example_18_the_audio_track_in_the_language_is_used():
    tracks = bl.audio_tracks([stream("video", "h264"), stream("audio", "ac3", "fre", channels=6),
                              stream("audio", "aac", "spa", channels=2)])
    assert bl.choose_audio(tracks, "es") == (1, "")
    assert bl.choose_audio(tracks, "fr") == (0, "")


def test_rule_8_with_no_track_in_the_language_the_first_is_used_and_named():
    tracks = bl.audio_tracks([stream("audio", "ac3", "eng"), stream("audio", "aac", "ita")])
    assert bl.choose_audio(tracks, "es") == (0, "no Spanish track; using the first (eng)")


def test_rule_8_a_single_unmarked_track_needs_no_note():
    tracks = bl.audio_tracks([stream("audio", "aac", "und", channels=2, sample_rate="44100")])
    assert bl.choose_audio(tracks, "es") == (0, "")
    assert tracks[0]["rate"] == 44100 and tracks[0]["channels"] == 2
    assert bl.choose_audio([], "es") == (None, "no audio")


def test_a_cover_stuck_to_the_video_is_not_a_picture_to_take_a_frame_from():
    assert bl.has_picture([stream("video", "h264"), stream("audio", "aac")])
    assert not bl.has_picture([stream("audio", "mp3"),
                               stream("video", "png", disposition={"attached_pic": 1})])


def test_example_20_a_cover_file_in_the_folder_is_found():
    assert bl.find_cover(["a.mp4", "Cover.JPG", "a.srt"]) == "Cover.JPG"
    assert bl.find_cover(["a.mp4", "cover.png"]) == "cover.png"
    assert bl.find_cover(["a.mp4", "._cover.jpg"]) == ""


def test_language_tags_and_tokens():
    assert bl.language_of("spa") == "es" and bl.language_of("FRE") == "fr"
    assert bl.language_of("und") == "" and bl.language_of(None) == ""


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
