"""Tests for whole-folder mode: the record, which episodes start ticked, and
carrying on when one fails. No ffmpeg needed.
Run:  python3 tests/test_folder.py
Example numbers refer to section 4 of SPEC.md."""
import json, os, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import beeline as bl


def row(name, **more):
    r = {"name": name, "problem": "", "exists": False, "show": "Show"}
    r.update(more)
    return r


def result(name="Show_S01E01_Uno.m4a", music="added"):
    return {"name": name, "before_ms": 3120000, "after_ms": 1860000, "music": music}


def test_rule_36_the_record_keeps_what_was_condensed():
    with tempfile.TemporaryDirectory() as d:
        assert bl.read_record(d) == {}
        bl.write_record(d, "Show_S01E01_Uno.mp4", bl.record_entry(result(), "2026-12-24"))
        bl.write_record(d, "Show_S01E02_Dos.mp4",
                        bl.record_entry(result("Show_S01E02_Dos.m4a", ""), "2026-12-25"))
        got = bl.read_record(d)
        assert got["Show_S01E01_Uno.mp4"] == {
            "date": "2026-12-24", "file": "Show_S01E01_Uno.m4a",
            "before_ms": 3120000, "after_ms": 1860000, "music": True}
        assert got["Show_S01E02_Dos.mp4"]["music"] is False
        with open(os.path.join(d, "beeline_done.json"), encoding="utf-8") as f:
            assert json.load(f)["format"] == 1
        assert sorted(os.listdir(d)) == ["beeline_done.json"]


def test_condensing_an_episode_again_replaces_its_line_in_the_record():
    with tempfile.TemporaryDirectory() as d:
        bl.write_record(d, "a.mp4", bl.record_entry(result(), "2026-12-24"))
        bl.write_record(d, "a.mp4", bl.record_entry(result(), "2026-12-30"))
        assert bl.read_record(d) == {"a.mp4": bl.record_entry(result(), "2026-12-30")}


def test_a_damaged_record_reads_as_empty():
    with tempfile.TemporaryDirectory() as d:
        for text in ("not json", "[1, 2]", '{"episodes": 5}'):
            with open(os.path.join(d, "beeline_done.json"), "w") as f:
                f.write(text)
            assert bl.read_record(d) == {}


def test_rules_2_and_2a_the_episodes_in_a_folder():
    names = ["b_S01E02.mp4", "A_S01E01.MKV", "._b_S01E02.mp4", ".DS_Store", "b_S01E02.srt",
             "cover.jpg", "beeline_done.json", "song.mp3", "notes.txt"]
    assert bl.folder_videos(names) == ["A_S01E01.MKV", "b_S01E02.mp4", "song.mp3"]


def test_example_16_done_episodes_start_unticked_with_their_dates():
    names = ["Show_S01E%02d_T.mp4" % n for n in range(1, 11)]
    record = {names[0]: {"date": "2026-12-20"}, names[4]: {"date": "2026-12-21"},
              names[9]: {"date": "2026-12-22"}}
    rows = bl.arrange_rows([row(n) for n in names], record)
    assert sum(r["ticked"] for r in rows) == 7
    done = [r for r in rows if not r["ticked"]]
    assert [r["status"] for r in done] == ["done 2026-12-20", "done 2026-12-21", "done 2026-12-22"]
    assert all(r["again"] and r["can_tick"] for r in done)


def test_rule_7_an_episode_with_no_subtitles_cannot_be_ticked():
    rows = bl.arrange_rows([row("Show_S01E01_T.mp4", problem="no subtitles")], {})
    assert rows[0]["ticked"] is False and rows[0]["can_tick"] is False


def test_rule_24_a_file_already_there_starts_unticked_without_a_record():
    rows = bl.arrange_rows([row("Show_S01E01_T.mp4", exists=True)], {})
    assert rows[0]["ticked"] is False and rows[0]["again"] is True
    assert rows[0]["status"] == "file already there" and rows[0]["can_tick"] is True


def test_episodes_are_listed_in_order_with_unnumbered_files_last():
    names = ["Show_S02E01_T.mp4", "extras.mp4", "Show_S01E10_T.mp4", "Show_S01E02_T.mp4", "Bonus.mp4"]
    rows = bl.arrange_rows([row(n) for n in names], {})
    assert [r["name"] for r in rows] == ["Show_S01E02_T.mp4", "Show_S01E10_T.mp4",
                                         "Show_S02E01_T.mp4", "Bonus.mp4", "extras.mp4"]
    assert rows[0]["season"] == 1 and rows[0]["episode"] == 2 and rows[3]["episode"] is None


def test_the_show_most_episodes_agree_on_names_the_folder():
    rows = [row("a", show="Lupin"), row("b", show="Lupin"), row("c", show="Extras"), row("d", show="")]
    assert bl.common_show(rows) == "Lupin"
    assert bl.common_show([]) == ""


def test_rule_38_one_failure_does_not_stop_the_others():
    real = bl.condense
    calls = []

    def fake(video, settings, source, audio_index, show, again, add_to_music, progress, staging):
        calls.append((video, again, show))
        if "E02" in video:
            raise bl.Problem("No speech found in the subtitles.")
        if "E03" in video:
            raise RuntimeError("boom")
        progress(0.5)
        return {"name": os.path.basename(video)[:-4] + ".m4a", "notes": [], "music": "added"}
    bl.condense = fake
    try:
        bl.JOB.update(state="running", results=[])
        episodes = [{"video": "/v/S_S01E0%d_T.mp4" % n, "again": n == 4, "show": "S"} for n in (1, 2, 3, 4)]
        bl._run_job(episodes, bl.clean_settings({}), True, "/tmp/x/settings.json")
    finally:
        bl.condense = real
    assert bl.JOB["state"] == "done" and bl.JOB["progress"] == 1.0
    assert [r["ok"] for r in bl.JOB["results"]] == [True, False, False, True]
    assert bl.JOB["results"][1]["error"] == "No speech found in the subtitles."
    assert "boom" in bl.JOB["results"][2]["error"]
    assert calls[3] == ("/v/S_S01E04_T.mp4", True, "S")
    bl.JOB.update(state="idle", results=[])


def test_nothing_ticked_is_refused():
    try:
        bl.start_job([], bl.clean_settings({}), False)
    except bl.Problem as e:
        assert "Nothing is ticked" in str(e)
    else:
        raise AssertionError("an empty job was started")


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
