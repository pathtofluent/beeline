# Changelog

## Known gaps
- There is no page and nothing cuts audio yet. Beeline can only read a subtitle file and say what it would keep.
- Tried on three real French subtitle files (`.srt`). Spanish files, and `.vtt` and `.ass` files other than the ones written for the tests, have not been tried.
- A sung line is skipped only when it both starts and ends with a music symbol. A lyric marked at one end only is kept.
- Subtitles that drift out of time through an episode cannot be corrected; the shift moves every line by one amount.

## 0.1.0 - 2026-12-24 (not released)
Added
- The logic, with no page: reading `.srt`, `.vtt` and `.ass` subtitles; choosing which lines count as speech; making and merging the stretches to keep; file names and tags from the video's name and its folder.
- `python3 beeline.py --check <subtitle file>` reads a subtitle file and reports the lines kept and ignored, the condensed length, and the name and tags the file would get. It cuts nothing.
- 56 tests in `tests/`.
