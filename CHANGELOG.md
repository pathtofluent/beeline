# Changelog

## Known gaps
- One episode at a time. Whole-folder mode is not built.
- Add to Apple Music has been tried only against an empty folder standing in for Music's own. It has not yet put a file into a real Music library.
- Nobody has listened to a condensed file yet. The cuts were checked by measurement, not by ear.
- Tried on two French episodes with a separate `.srt` each. Not tried: Spanish, subtitles inside the video, several audio tracks, a `cover.jpg` in the folder, a mono source, `.vtt` or `.ass` files other than the ones written for the tests.
- Condensing an episode again with Add to Apple Music ticked gives Music a second copy. Beeline does not look inside the Music library, so it cannot tell.
- There is no record of what has been condensed yet. Beeline only notices a file of the same name in the output folder.
- The cover is whatever frame falls one fifth of the way through, which may be an odd one. Put a `cover.jpg` in the show's folder for a proper one.
- A sung line is skipped only when it both starts and ends with a music symbol. A lyric marked at one end only is kept.
- Subtitles that drift out of time through an episode cannot be corrected; the shift moves every line by one amount.
- The page is not built for a phone.

## 0.2.0 - 2026-12-24 (not released)
Added
- **The page.** `python3 beeline.py` opens it in your browser. Choose a video and Beeline finds its subtitles and audio track, shows the length before and after, the tags and the file it will write, and condenses it on one press.
- **The file.** AAC in an `.m4a` at 128 kbps, written to a `Beeline` folder beside the videos unless you choose another. Each stretch is faded in and out over 8 ms.
- **Tags** for Apple Music: title, artist, album, track and disc number, the genre `Beeline`, and the language as the grouping.
- **Cover picture**: `cover.jpg` or `cover.png` from the video's folder, otherwise a frame from the episode.
- **Add to Apple Music** puts a copy in Music's "Automatically Add to Music" folder, which Music files by itself.
- Subtitles are found by name, then by episode number, then inside the video. **Other…** picks any subtitle file by hand.
- Settings, kept in `~/.pathtofluent/beeline-settings.json`: padding, smallest gap, shift, sung lines, bitrate, output folder, Music's folder.
- 96 tests.

Changed
- Surround sound is mixed down to stereo. The spec first said the file would keep the source's channels.

## 0.1.0 - 2026-12-24 (not released)
Added
- The logic, with no page: reading `.srt`, `.vtt` and `.ass` subtitles; choosing which lines count as speech; making and merging the stretches to keep; file names and tags from the video's name and its folder.
- `python3 beeline.py --check <subtitle file>` reads a subtitle file and reports the lines kept and ignored, the condensed length, and the name and tags the file would get. It cuts nothing.
- 56 tests in `tests/`.
