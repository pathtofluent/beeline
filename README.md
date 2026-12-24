# PathToFluent Beeline

Turn an episode you have already watched into a shorter audio file with only the speech in it, cut by its subtitle timings and tagged for Apple Music.

A 50-minute episode usually comes out at 20 to 30 minutes: the silences, the music and the car chases are gone, and what is left is people talking.

Part of the [PathToFluent](https://github.com/pathtofluent) tools. It works on its own.

## What it does today (0.2.0)

- Condenses **one episode at a time** from a page in your browser. Whole-folder mode is next.
- Finds the episode's subtitles by itself: a file with the same name, or the same episode number, or a text track inside the video. `.srt`, `.vtt` and `.ass` are read.
- Skips lines that are not speech: `[music]`, `(sighs)`, `♪♪`, and sung lines such as the theme song.
- Keeps half a second around each line, and never makes a cut shorter than 300 ms. Both can be changed.
- Writes an `.m4a` named after the video into a `Beeline` folder beside it.
- Tags the file so Apple Music lists it under the show, in episode order, with a cover picture.
- Can put a copy straight into Apple Music.
- Only ever reads your videos and subtitles.

See [CHANGELOG.md](CHANGELOG.md) for what is not done or not tried yet.

## What you need

- A Mac with Python 3.
- [ffmpeg](https://ffmpeg.org), for example `brew install ffmpeg`.

Nothing else. Beeline is one file and uses only what comes with Python.

## Run it

```
python3 beeline.py
```

A page opens at `http://localhost:8779`. Choose a video, check what it found, press **Condense**. Stop it with Ctrl-C.

To see what would be kept from an episode without cutting anything:

```
python3 beeline.py --check "Show Name_S01E02_Title.srt" --language es
```

## Naming your files

Beeline reads the show, season, episode and title from the video's name. This form works best:

```
Show Name_S01E02_Episode title.mp4
Show Name_S01E02_Episode title.srt
```

A leading list number on the folder, as in `004. Show Name`, is ignored. Put a `cover.jpg` in the show's folder if you want a proper cover; otherwise Beeline takes a frame from the episode.

## Apple Music

With **Add to Apple Music** ticked, Beeline puts a copy of each file into Music's "Automatically Add to Music" folder, and Music files it by itself. Beeline never opens or changes the Music library.

Every file has the genre `Beeline` and the language as its grouping. Make a smart playlist once and it fills itself from then on: in Music on the Mac, File, New, Smart Playlist, with the rules

- Genre is `Beeline`
- Grouping is `Spanish` (or whichever language)

and Live updating ticked. Add "Plays is 0" for a list of only what you have not heard yet. Sort it by album to play episodes in order.

To reach your phone:

- With an Apple Music or iTunes Match subscription, turn on **Sync Library** in Music's settings on the Mac and in the Music settings on the phone. New files and the smart playlist appear on the phone by themselves.
- Without one, connect the phone, select it in Finder, and sync Music. Ticking "Show this iPhone when on Wi-Fi" lets it sync without the cable afterwards.

## Tests

```
python3 tests/test_spans.py
python3 tests/test_lines.py
python3 tests/test_names.py
python3 tests/test_subs.py
python3 tests/test_find.py
python3 tests/test_cut.py
```

No ffmpeg is needed for the tests.

## Credit

The idea comes from [Condenser](https://ercanserteli.com/condenser) by Ercan Serteli. Beeline's code is its own.

## Licence

AGPL-3.0 or later. See [LICENSE](LICENSE).
