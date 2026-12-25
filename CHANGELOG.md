# Changelog

## Known gaps
- Quit closing the tab has been tried in one Chromium browser, not in Chrome itself. A browser refuses when the tab has been used to visit other pages first; the "has stopped" message then stays.
- Quitting while Beeline is condensing loses the episode it is on and may leave a `.part` file beside the output. That has not been tried.
- Add to Apple Music has been tried only against an empty folder standing in for Music's own. It has not yet put a file into a real Music library.
- Nobody has listened to a condensed file yet. The cuts were checked by measurement, not by ear.
- Whole folder mode was tried on a trial folder of four French episodes, not on a whole season on the drive itself.
- Not tried: Spanish, subtitles inside the video, several audio tracks and choosing one per row, a mono source, `.vtt` or `.ass` files other than the ones written for the tests.
- Condensing an episode again with Add to Apple Music ticked gives Music a second copy. Beeline does not look inside the Music library, so it cannot tell.
- In Whole folder mode the subtitles are whichever Beeline finds. To pick a subtitle file by hand, use One episode.
- A subtitle file with no language in its name gets the note "Language not marked in file name" on its row. If all your files are named that way, every row says it.
- The cover, without a `cover.jpg` in the show's folder, is whatever frame falls one fifth of the way through, which may be an odd one.
- A sung line is skipped only when it both starts and ends with a music symbol. A lyric marked at one end only is kept.
- Subtitles that drift out of time through an episode cannot be corrected; the shift moves every line by one amount.
- The page is not built for a phone.

## 0.4.0 - 2026-12-25 (not released)
Added
- **Quit.** A button on the page stops Beeline and closes the tab. Until now it could only be stopped with Ctrl-C in Terminal. If Beeline is condensing, it says so before it quits.
- 6 more tests, 113 in all.

## 0.3.1 - 2026-12-25
Changed
- The page, its tab and the line printed at start-up now say "PathToFluent Beeline", as Trailblazer and Logbook say theirs.

## 0.3.0 - 2026-12-24
Added
- **Whole folder.** Choose a show's folder and Beeline lists every episode in order with its length before and after. Episodes already done and episodes with no subtitles start unticked. One press condenses everything ticked, with a progress bar.
- **The record.** Each condensed episode is written to `beeline_done.json` in the video folder, so a second visit shows what is done and when. Ticking a done episode condenses it again.
- If one episode fails the rest carry on, and the failures are listed at the end with their reasons.
- The show's name can be corrected once for the whole folder.
- 107 tests.

Changed
- A file that is not video or audio now says so plainly instead of quoting ffprobe.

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
