"""Tests for cutting audio, the ffmpeg commands, settings and the Apple Music
hand-off. No ffmpeg needed: the audio here is made up of numbers.
Run:  python3 tests/test_cut.py"""
import io, json, tempfile
from array import array
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import beeline as bl



def pcm(frames, channels=1, value=1000):
    return array("h", [value] * (frames * channels)).tobytes()


def ramp(frames):
    """One channel at 1000 Hz, so a millisecond is one sample; sample n is n."""
    return array("h", range(frames)).tobytes()


def samples(data):
    a = array("h")
    a.frombytes(data)
    return list(a)


def run(data, spans, rate=1000, channels=1, fade_ms=0):
    out = io.BytesIO()
    n = bl.cut_pcm(io.BytesIO(data).read, out.write, spans, rate, channels, fade_ms)
    return n, samples(out.getvalue())


def test_rule_18_spans_are_joined_in_order_with_nothing_between():
    n, got = run(ramp(100), [[10, 13], [50, 52]])
    assert n == 5 and got == [10, 11, 12, 50, 51]


def test_a_span_from_the_very_start_and_to_the_very_end():
    assert run(ramp(20), [[0, 3], [17, 20]])[1] == [0, 1, 2, 17, 18, 19]


def test_audio_that_ends_early_gives_what_there_is():
    n, got = run(ramp(12), [[10, 15], [30, 40]])
    assert n == 2 and got == [10, 11]


def test_stereo_frames_stay_whole():
    data = array("h", [v for i in range(10) for v in (i, -i)]).tobytes()
    n, got = run(data, [[2, 4]], channels=2)
    assert n == 2 and got == [2, -2, 3, -3]


def test_times_are_turned_into_samples_at_the_audio_rate():
    n, got = run(pcm(48000), [[500, 750]], rate=48000)
    assert n == 12000


def test_a_reader_that_gives_short_reads_still_works():
    src = io.BytesIO(ramp(100))
    out = io.BytesIO()
    bl.cut_pcm(lambda n: src.read(min(n, 3)), out.write, [[10, 20]], 1000, 1, 0)
    assert samples(out.getvalue()) == list(range(10, 20))


def test_progress_reaches_one():
    seen = []
    bl.cut_pcm(io.BytesIO(ramp(100)).read, io.BytesIO().write, [[0, 10], [20, 30]], 1000, 1, 0, seen.append)
    assert seen == [0.5, 1.0]


def test_edges_are_faded_so_a_cut_does_not_click():
    got = samples(bl.fade_edges(pcm(10), 1, 4))
    assert got == [0, 250, 500, 750, 1000, 1000, 750, 500, 250, 0]


def test_fades_never_overlap_in_a_short_span():
    got = samples(bl.fade_edges(pcm(4), 1, 100))
    assert got == [0, 500, 500, 0]
    assert bl.fade_edges(pcm(1), 1, 100) == pcm(1)
    assert bl.fade_edges(b"", 2, 100) == b""


def test_fades_treat_both_stereo_channels_alike():
    got = samples(bl.fade_edges(pcm(6, 2), 2, 2))
    assert got == [0, 0, 500, 500, 1000, 1000, 1000, 1000, 500, 500, 0, 0]


def test_cut_spans_are_faded_by_default():
    out = io.BytesIO()
    bl.cut_pcm(io.BytesIO(pcm(48000)).read, out.write, [[0, 500]], 48000, 1)
    got = samples(out.getvalue())
    assert got[0] == 0 and got[-1] == 0 and got[12000] == 1000


def test_rule_21_more_than_two_channels_become_stereo_and_mono_stays():
    assert [bl.output_channels(n) for n in (1, 2, 6, 8)] == [1, 2, 2, 2]


def test_the_decode_command_reads_one_audio_track_only():
    cmd = bl.decode_cmd("ffmpeg", "/v/Show S01E01.mkv", 1, 48000, 2)
    assert cmd[cmd.index("-map") + 1] == "0:a:1"
    assert cmd[cmd.index("-ac") + 1] == "2" and cmd[cmd.index("-ar") + 1] == "48000"
    assert "-vn" in cmd and cmd[-3:] == ["-f", "s16le", "-"]
    assert "first_pts=0" in cmd[cmd.index("-af") + 1]
    assert "-y" not in cmd


def test_the_encode_command_carries_the_tags_and_the_cover():
    tags = bl.make_tags("La casa de papel_S01E02_Imprudencias letales.mp4", "004. La casa de papel", "es")
    cmd = bl.encode_cmd("ffmpeg", 48000, 2, tags, "/out/x.m4a", "/tmp/cover.jpg", 128, "aac")
    meta = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-metadata"]
    assert meta == ["title=S01E02 Imprudencias letales", "artist=La casa de papel",
                    "album_artist=La casa de papel", "album=La casa de papel S01",
                    "track=2", "disc=1", "genre=Beeline", "grouping=Spanish"]
    assert cmd[cmd.index("-b:a") + 1] == "128k" and cmd[cmd.index("-c:a") + 1] == "aac"
    assert "attached_pic" in cmd and "/tmp/cover.jpg" in cmd
    assert cmd[-1] == "/out/x.m4a"


def test_the_encode_command_without_a_cover_has_no_picture():
    cmd = bl.encode_cmd("ffmpeg", 44100, 1, {"title": "x", "genre": "Beeline"}, "/out/x.m4a")
    assert "attached_pic" not in cmd and cmd.count("-i") == 1
    assert cmd[cmd.index("-ac") + 1] == "1"


def test_rule_31a_the_frame_is_square():
    cmd = bl.frame_cmd("ffmpeg", "/v/a.mp4", 584454, "/tmp/c.jpg")
    assert cmd[cmd.index("-ss") + 1] == "584.454"
    assert "scale=600:600" in cmd[cmd.index("-vf") + 1]


def test_settings_are_filled_in_and_kept_within_bounds():
    s = bl.clean_settings({"padding_ms": "250", "min_gap_ms": -5, "bitrate_kbps": 9999,
                           "skip_sung": 0, "language": "fr", "junk": 1})
    assert s["padding_ms"] == 250 and s["min_gap_ms"] == 0 and s["bitrate_kbps"] == 320
    assert s["skip_sung"] is False and s["language"] == "fr" and "junk" not in s
    assert bl.clean_settings(None) == bl.DEFAULT_SETTINGS
    assert bl.clean_settings({"padding_ms": "abc"})["padding_ms"] == 500


def test_settings_are_saved_and_read_back():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "sub", "beeline-settings.json")
        assert bl.load_settings(path) == bl.DEFAULT_SETTINGS
        bl.save_settings(dict(bl.DEFAULT_SETTINGS, language="fr", shift_ms=-400), path)
        got = bl.load_settings(path)
        assert got["language"] == "fr" and got["shift_ms"] == -400
        with open(path, "w") as f:
            f.write("not json")
        assert bl.load_settings(path) == bl.DEFAULT_SETTINGS


def test_rule_23_the_output_folder_is_beside_the_videos_unless_set():
    s = bl.clean_settings({})
    assert bl.output_folder_for("/v/Show/a.mp4", s) == os.path.join("/v/Show", "Beeline")
    assert bl.output_folder_for("/v/Show/a.mp4", dict(s, output_folder="/out")) == "/out"


def test_rule_32_musics_folder_is_found_under_the_home_folder():
    with tempfile.TemporaryDirectory() as home:
        assert bl.find_music_folder("", home)[0] == ""
        folder = os.path.join(home, "Music", "Music", "Media.localized",
                              "Automatically Add to Music.localized")
        os.makedirs(folder)
        assert bl.find_music_folder("", home) == (folder, "")


def test_rule_35_a_missing_folder_gives_a_reason():
    with tempfile.TemporaryDirectory() as home:
        path, reason = bl.find_music_folder("", home)
        assert path == "" and "not found" in reason
        path, reason = bl.find_music_folder(os.path.join(home, "nope"), home)
        assert path == "" and "does not exist" in reason
        assert bl.find_music_folder(home, home) == (home, "")


def test_rules_32_and_33_a_copy_goes_to_music_and_the_file_stays():
    with tempfile.TemporaryDirectory() as d:
        out, music, staging = (os.path.join(d, n) for n in ("out", "music", "staging"))
        os.makedirs(out)
        os.makedirs(music)
        src = os.path.join(out, "Show_S01E01_Title.m4a")
        with open(src, "wb") as f:
            f.write(b"audio")
        target = bl.send_to_music(src, music, staging)
        assert target == os.path.join(music, "Show_S01E01_Title.m4a")
        assert open(target, "rb").read() == b"audio"
        assert os.path.exists(src) and os.listdir(staging) == []


def test_the_file_chooser_lists_folders_and_one_kind_of_file():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "Season"))
        for name in ("b.mp4", "A.mkv", "a.srt", ".hidden.mp4", "._b.mp4", "notes.txt"):
            open(os.path.join(d, name), "w").close()
        got = bl.list_dir(d, "video")
        assert got["dirs"] == ["Season"] and got["files"] == ["A.mkv", "b.mp4"]
        assert bl.list_dir(d, "subs")["files"] == ["a.srt"]
        assert bl.list_dir(os.path.join(d, "b.mp4"), "video")["path"] == os.path.realpath(d) or \
            bl.list_dir(os.path.join(d, "b.mp4"), "video")["path"] == d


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
