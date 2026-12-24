"""Tests for the names and tags Beeline works out from file names.
Run:  python3 tests/test_names.py
Example numbers refer to section 4 of SPEC.md."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import beeline as bl



def test_example_14_a_named_episode_in_a_numbered_folder():
    video = "La casa de papel_S01E02_Imprudencias letales.mp4"
    assert bl.output_name(video) == "La casa de papel_S01E02_Imprudencias letales.m4a"
    assert bl.make_tags(video, "004. La casa de papel", "es") == {
        "title": "S01E02 Imprudencias letales",
        "artist": "La casa de papel",
        "album_artist": "La casa de papel",
        "album": "La casa de papel S01",
        "track": 2,
        "disc": 1,
        "genre": "Beeline",
        "grouping": "Spanish",
    }


def test_example_15_a_file_with_no_episode_number():
    tags = bl.make_tags("holiday video.mp4", "012. Entrevías", "es")
    assert tags["title"] == "holiday video"
    assert tags["artist"] == tags["album_artist"] == tags["album"] == "Entrevías"
    assert "track" not in tags and "disc" not in tags


def test_rule_3_episode_numbers_from_common_names():
    assert bl.episode_key("Show S01E03.mkv") == (1, 3)
    assert bl.episode_key("show.s1e3.720p.mkv") == (1, 3)
    assert bl.episode_key("Serie.1x04.mkv") == (1, 4)
    assert bl.episode_key("Serie - E07.mp4") == (None, 7)
    assert bl.episode_key("Serie Ep 8.mp4") == (None, 8)
    assert bl.episode_key("Serie Episode 9.mp4") == (None, 9)
    assert bl.episode_key("Lupin_S02E10_Chapitre 10.mp4") == (2, 10)


def test_rule_3_other_numbers_are_not_episodes():
    assert bl.episode_key("Film 1920x1080 x264.mkv") is None
    assert bl.episode_key("holiday video.mp4") is None
    assert bl.episode_key("The Movie 2019.mp4") is None


def test_rule_27_the_show_comes_from_the_file_name_before_the_folder():
    tags = bl.make_tags("Lupin_S01E01_Chapitre 1.mp4", "007. Some other folder", "fr")
    assert tags["artist"] == "Lupin"
    assert tags["grouping"] == "French"


def test_rule_27_the_folder_names_the_show_when_the_file_does_not():
    tags = bl.make_tags("S01E05_El final.mp4", "012. Entrevías", "es")
    assert tags["artist"] == "Entrevías"
    assert tags["album"] == "Entrevías S01"
    assert tags["title"] == "S01E05 El final"


def test_rule_27_the_list_number_is_dropped_from_the_folder():
    assert bl.folder_show("004. La casa de papel") == "La casa de papel"
    assert bl.folder_show("/Volumes/Drive/Media/012. Entrevías/") == "Entrevías"
    assert bl.folder_show("Vis a vis") == "Vis a vis"
    assert bl.folder_show("3 - Élite") == "Élite"


def test_a_show_whose_name_starts_with_a_number_keeps_it():
    assert bl.folder_show("1899") == "1899"
    assert bl.folder_show("30 monedas") == "30 monedas"


def test_rule_26_an_episode_with_no_title_uses_the_file_name():
    tags = bl.make_tags("Show S01E03.mkv", "Show")
    assert tags["title"] == "Show S01E03"
    assert tags["track"] == 3 and tags["disc"] == 1


def test_rule_28_no_season_means_the_album_is_the_show_alone():
    tags = bl.make_tags("Serie - E07 - El plan.mp4", "Serie")
    assert tags["album"] == "Serie"
    assert tags["title"] == "E07 El plan"
    assert tags["track"] == 7 and "disc" not in tags


def test_rule_31_a_corrected_show_name_wins():
    tags = bl.make_tags("La casa de papel_S01E02_Imprudencias letales.mp4",
                        "004. La casa de papel", "es", show="Money Heist")
    assert tags["artist"] == "Money Heist" and tags["album"] == "Money Heist S01"


def test_dotted_names_are_read_as_words():
    tags = bl.make_tags("La.casa.de.papel.S01E02.Imprudencias.letales.mkv", "x")
    assert tags["artist"] == "La casa de papel"
    assert tags["title"] == "S01E02 Imprudencias letales"


def test_a_full_path_gives_the_same_tags_as_the_bare_name():
    path = "/Volumes/Drive/Media S01E99/004. La casa de papel/La casa de papel_S01E02_Imprudencias letales.mp4"
    assert bl.make_tags(path, "004. La casa de papel", "es") == bl.make_tags(
        "La casa de papel_S01E02_Imprudencias letales.mp4", "004. La casa de papel", "es")
    assert bl.episode_key(path) == (1, 2)


def test_an_underscore_standing_in_for_a_colon_is_read_as_one():
    tags = bl.make_tags("Criminal_ France_S01E01_Émilie.mp4", "013. Criminal France", "fr")
    assert tags["artist"] == "Criminal: France"
    assert tags["album"] == "Criminal: France S01"
    assert tags["title"] == "S01E01 Émilie"


def test_rule_30a_language_names():
    assert bl.language_name("es") == "Spanish"
    assert bl.language_name("FR") == "French"
    assert bl.language_name("spa") == "Spanish"
    assert bl.language_name("Catalan") == "Catalan"
    assert "grouping" not in bl.make_tags("Show S01E03.mkv", "Show")


def test_rule_22_the_output_name_keeps_the_video_name():
    assert bl.output_name("/some/folder/Show S01E03.es.mkv") == "Show S01E03.es.m4a"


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
