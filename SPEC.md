---
project: Beeline
status: testing
owner: PathToFluent
type: Local browser app (Python)
created: 2026-12-24
updated: 2026-12-24
---

# Beeline

## 1. Goal
An episode I have already watched is good listening practice, but half of it is silence, music and car chases. Beeline cuts an episode's audio down to the stretches where someone is speaking, using the subtitle timings, and gives me one tagged audio file per episode that Apple Music can take to my phone. "Working" means I point it at a season, press one button, and the episodes turn up in Apple Music in order, each noticeably shorter than the original.

## 2. How I'll use it
1. I start Beeline and my browser opens its page.
2. I choose **One episode** and pick a video, or **Whole folder** and pick a season's folder.
3. I pick the language I'm learning.
4. Beeline lists what it found: episode, video, subtitles, audio track, and whether it has been condensed before. Episodes already done and episodes with no subtitles start unticked.
5. I check the list, untick anything I don't want, and press **Condense**.
6. A progress bar runs through the episodes. Each finished row shows the length before and after, for example "52 min to 31 min".
7. With **Add to Apple Music** ticked, the files appear in Music by themselves, under the show's name, in episode order. From there they reach my phone the way the rest of my library does.

## 3. Rules

Finding episodes and subtitles
1. Whole-folder mode reads the folder chosen and nothing beneath it.
2. Any video or audio file ffmpeg can read counts as an episode: `.mp4`, `.mkv`, `.avi`, `.mov`, `.webm`, `.m4v`, `.mp3`, `.m4a`.
2a. A file whose name starts with a dot is never read. A Mac leaves `._` companions beside files on an external drive, and they are not subtitles.
3. A season and episode number are read from the file name, first match wins: `S01E03` / `s1e3`, then `1x03`, then `E03` / `Ep 3` / `Episode 3`. Case does not matter.
4. A subtitle file belongs to a video if its name starts with the video's name, or failing that, if it carries the same season and episode number. `.srt`, `.vtt` and `.ass` are read.
5. A subtitle file counts as the chosen language if its name carries the code or name (`.es.`, `.spa.`, `Spanish`, `español`). A file whose name carries no language is used when the episode has no file marked with it, and the row says so.
6. Text subtitles inside the video count too, matched by the track's language tag. A separate file wins over an embedded track.
7. An episode with no subtitles in the chosen language is listed unticked, marked "no subtitles", and cannot be ticked.
8. When the video has more than one audio track, the one tagged with the chosen language is used; if none is tagged with it, the first is used and the row names it. The track can be changed per row.

Which lines count as speech
9. A line that is empty once its formatting is removed is ignored.
10. A line made only of music symbols and spaces (`♩ ♪ ♫ ♬ ～`) is ignored.
11. A line wholly inside brackets, parentheses or braces, such as `[música]` or `(suspira)`, is ignored. A line with speech beside a bracketed part is kept.
12. A sung line, one that starts and ends with a music symbol, is ignored. This can be switched off in Settings.
13. A speaker's dash or name at the start of a line does not change whether it counts.

Cutting
14. Each line that counts becomes a span from its start time to its end time, widened by the padding at both ends. The padding is 500 ms unless changed.
15. A span never starts before 0 or ends after the end of the audio.
16. Spans that overlap or touch are merged into one.
17. Two spans less than the smallest gap apart are merged, keeping the audio between them. The smallest gap is 300 ms unless changed, so a cut is never shorter than a breath.
18. The spans are joined in order with nothing added between them.
19. A shift in milliseconds, 0 unless changed, moves every subtitle time before the spans are made, for subtitles that run early or late.
20. If no line counts, no file is written and the row says "no speech found in the subtitles".

The file
21. One audio file per episode: AAC in an `.m4a` file at 128 kbps, in stereo. A mono source stays mono.
22. The file is named after the video with `.m4a` in place of its extension: `Show Name_S01E02_Title.m4a`.
23. Files are written to an output folder. Unless I choose another, it is a folder named `Beeline` beside the videos.
24. An existing file of the same name is not replaced unless I tick **Condense again** for that row.
24a. Each stretch is faded in and out over 8 ms, so a cut never clicks.
24b. In One episode mode I can pick any subtitle file by hand with **Other…**, whatever it is called.
25. The video and its subtitles are only read. Beeline never changes, moves or deletes them.

Tags
26. Title: `S01E02 Title` when the name has both, otherwise the file's name without its extension.
27. Artist and album artist: the show's name, taken from the file name before the episode number, or from the folder's name if the file name has none. A leading list number on the folder, as in `004. Show Name`, is dropped.
28. Album: the show's name and season, `Show Name S01`. With no season number, the show's name alone.
29. Track number: the episode number. Disc number: the season number.
30. Genre: `Beeline`, so one smart playlist can gather everything Beeline made.
30a. Grouping: the language's name in English, `Spanish` or `French`, so a smart playlist can be kept to one language.
31. The show's name can be corrected on the page before condensing, once for the whole folder.
31a. Each file carries a cover picture. If the video folder holds `cover.jpg` or `cover.png`, that is used for every episode; otherwise it is a frame from the episode, one fifth of the way through, cropped square.
31b. If the picture cannot be made, the file is written without one and the row says so.

Apple Music
32. With **Add to Apple Music** ticked, a copy of each finished file is put in Music's "Automatically Add to Music" folder. Music moves it into the library by itself.
33. The copy in the output folder stays where it is.
34. Beeline never opens, reads or changes the Music library itself.
35. If the "Automatically Add to Music" folder cannot be found, the tick box is greyed out with the reason, and condensing still works.

The record
36. Each condensed episode is written to `beeline_done.json` in the video folder: the video's name, the date, the length before and after, and whether it was sent to Apple Music. One episode mode writes it too.
37. An episode in the record starts unticked and is marked "done" with its date.
37a. An episode not in the record whose file is already in the output folder also starts unticked, marked "file already there".
37b. Ticking a done episode condenses it again and replaces its file. The row says so.
38. If an episode fails, the others carry on, and the failure is listed at the end with its reason.

## 4. Examples

Padding 500 ms and smallest gap 300 ms unless stated.

| # | Given | Expected |
|---|-------|----------|
| 1 | Lines at 10.0-12.0 s and 20.0-21.0 s | Two spans: 9.5-12.5 and 19.5-21.5. 5.0 s of audio. |
| 2 | Lines at 10.0-12.0 s and 12.8-14.0 s | Padded spans 9.5-12.5 and 12.3-14.5 overlap: one span, 9.5-14.5. |
| 3 | Lines at 10.0-12.0 s and 13.2-14.0 s | Padded spans 9.5-12.5 and 12.7-14.5 are 200 ms apart, under the smallest gap: one span, 9.5-14.5. |
| 4 | Lines at 10.0-12.0 s and 13.4-14.0 s | Padded spans are 400 ms apart: two spans, 9.5-12.5 and 12.9-14.5. |
| 5 | First line at 0.2-1.5 s | Span 0.0-2.0, not -0.3. |
| 6 | Last line ends at 3119.8 s in audio 3120.0 s long | Span ends at 3120.0. |
| 7 | Line `♪♪` | Ignored. |
| 8 | Line `[música tensa]` | Ignored. |
| 9 | Line `(suspira) No lo sé.` | Kept. |
| 10 | Line `♪ Bella ciao, bella ciao ♪` | Ignored. Kept if sung lines are switched on. |
| 11 | Line `<i>- ¿Qué?</i>` | Kept. |
| 12 | Line `<i></i>` | Ignored. |
| 13 | Subtitles with only `[música]` lines | No file. Row says "no speech found in the subtitles". |
| 14 | `La casa de papel_S01E02_Imprudencias letales.mp4` in folder `004. La casa de papel` | File `La casa de papel_S01E02_Imprudencias letales.m4a`; title `S01E02 Imprudencias letales`; artist `La casa de papel`; album `La casa de papel S01`; track 2; disc 1; genre `Beeline`; grouping `Spanish`. |
| 15 | `holiday video.mp4` in folder `012. Entrevías` | Title `holiday video`; artist and album `Entrevías`; no track or disc number. |
| 16 | A folder of 10 episodes, 3 in `beeline_done.json` | 7 ticked, 3 unticked and marked "done" with their dates. |
| 17 | Episode with `Show_S01E03.srt` only, language Spanish | Used, and the row says "language not marked in file name". |
| 18 | Episode with a French audio track and a Spanish one, language Spanish | The Spanish track is used. |
| 19 | Shift of -400 ms, line at 10.0-12.0 s | Span 9.1-12.1. |
| 20 | A video folder holding `cover.jpg` | Every episode's file carries that picture, not a frame. |

## 5. Not doing

- Finding speech without subtitles. No subtitles, no file.
- Video. The output is audio only.
- Downloading videos or subtitles.
- Fixing subtitles that drift out of time through an episode. The shift moves all of them by one amount.
- Reading or changing the Music library, making playlists, or syncing the phone. Beeline's part ends when the file is in Music's folder. The README says how to make the smart playlist once by hand and how the library reaches the phone.
- Writing to Logbook. Counting condensed listening as passive immersion is a later question.
- Changing playback speed.

## 6. Inputs and outputs

- **Reads:** the video and subtitle files chosen; `cover.jpg` or `cover.png` in the video folder; `beeline_done.json` in the video folder; its settings file.
- **Writes:** `.m4a` files in the output folder; copies in Music's "Automatically Add to Music" folder when ticked; `beeline_done.json` in the video folder; its settings file.
- **Settings file:** `~/.pathtofluent/beeline-settings.json`, outside the repository.
- **Settings I can change:** language; padding (500 ms); smallest gap (300 ms); shift (0 ms); skip sung lines (on); bitrate (128 kbps); output folder; the path of Music's "Automatically Add to Music" folder (found by itself under `~/Music`, and changeable); Add to Apple Music (on).

## 7. Where it runs

- A Mac with Python 3 and nothing else to install from Python's side: the standard library only.
- `ffmpeg` and `ffprobe` on the path. If either is missing, the page says so and how to get it.
- Apple's Music app, only for rule 32.
- Started with `python3 beeline.py`; the page opens at `http://localhost:8779`.

## 8. Decisions made

| Decision | Why |
|----------|-----|
| A tool of its own, not a Trailblazer mode | Trailblazer makes cards; this makes listening files. One page, one job. |
| One file, standard library only | Same shape as Trailblazer and Logbook; nothing to install. |
| AAC in `.m4a` at 128 kbps | Apple Music's own format; smaller than MP3 at the same quality. |
| Files reach Music through its "Automatically Add to Music" folder | No scripting of the Music app, and Beeline never touches the library. |
| Music moves what is put in that folder, so Beeline sends a copy and keeps its own record | The output folder stays whole, and "done" does not depend on Music. |
| Genre `Beeline` | One smart playlist finds every file, whatever the show. |
| The language goes in the Grouping tag | Two languages share the genre; a playlist per language needs something to tell them apart. |
| Playlists are smart playlists made once in Music, not by Beeline | A smart playlist fills itself from the tags and syncs to the phone; Beeline stays out of the library. |
| Cover art is a frame from the episode unless the folder holds a cover file | Asked for by the owner, 2026-12-24. A frame costs nothing; a cover file looks better where one exists. |
| Seasons sit together in the show's folder, so sub-folders are not read | Confirmed by the owner, 2026-12-24. |
| A smallest gap of 300 ms on top of the padding | Without it, lines a fraction apart are cut with an audible hiccup. |
| Sung lines skipped by default | Theme songs repeat every episode and are not conversation. |
| The folder chosen is read, not its sub-folders | The same rule as Trailblazer; no surprises from stray folders. |
| A line counts as speech only if a letter or a digit is left once brackets, a leading dash and a leading speaker's name are removed | One test covers rules 9, 10, 11 and 13, and punctuation alone (`...`) is not speech. |
| `{\an8}` and the like are formatting; any other braces are a bracketed part | Position marks start with a backslash; sound effects do not. |
| In a file name, an underscore followed by a space is read as a colon: `Criminal_ France` is tagged `Criminal: France` | A colon cannot be in a file name and this is how one is usually saved. Rule 31 corrects it if wrong. |
| A name with no spaces has its dots and underscores read as spaces | `La.casa.de.papel` is a show, not a word. |
| An episode with a number but no season is titled `E07 Title` | Rule 26 gives `S01E02 Title`; this is the same without a season to show. |
| A gap exactly as long as the smallest gap is cut, not merged | Rule 17 says "less than". |
| `python3 beeline.py --check <subtitle file>` reads a subtitle file and says what would be kept, cutting nothing | Stage 1 has no page; this gives something to try, and stays useful for seeing why an episode came out short. |
| Surround sound is mixed down to stereo (rule 21, changed 2026-12-24) | The first real episode had six channels. At 128 kbps that sounds poor, and a phone plays two. |
| The audio is decoded once, cut in Python by sample, and encoded once | One ffmpeg command listing every stretch was refused on a real episode with 202 of them. This way is exact to the sample and took 9 seconds for a 49-minute episode. Settles the open question. |
| The decoder pads or trims so the first sample stands at time 0 | A track that starts late or early would otherwise put every cut out by that much. |
| Apple's AAC encoder (`aac_at`) where ffmpeg has it, ffmpeg's own otherwise | Better sound at the same bitrate on a Mac; still works elsewhere. |
| A small picture stuck to the video file is not used as the cover | The one found was 350 pixels wide. A frame at 600 is sharper. |
| The copy for Music is finished in a staging folder beside the settings file, then moved in whole | Music must never pick up half a file. |
| The page answers only to this machine: `localhost`, and no other site's requests | It can list folders and write files, so nothing else should be able to ask it to. |
| In Whole folder mode, ticking a done row is the "Condense again" of rule 24 | One tick per row is enough; a second box on every row would be clutter. |
| A damaged or missing record reads as empty and is never an error | The record is a convenience. The files in the output folder still stop a silent overwrite. |
| If the record cannot be written, the episode still counts as condensed and the result says so | A read-only drive with a separate output folder should still work. |
| A folder is read four episodes at a time, and what ffprobe said about a file is remembered while the file is unchanged | Reading a season takes a second or two, and changing a setting does not start again from nothing. |
| Episodes are listed by season and episode; files with no number come last | The order they will play in. |
| The folder chooser shows a folder's videos greyed out | So it is plain which folder is the show's before pressing Use this folder. |
| AGPL-3.0 or later, public repository | The owner's choice, 2026-12-24, as for the other tools. |
| A Quit button on the page stops Beeline and closes the tab; while condensing it warns first | The owner asked for a way to quit on 2026-12-24, and on 2026-12-25 for quitting to close the tab. |
| The page and its tab are headed "PathToFluent Beeline" | The owner's wish, 2026-12-25: every tool's page names itself the same way. |

## 9. Open questions

- [ ] Me: is Sync Library on in Music? It needs an Apple Music or iTunes Match subscription. With it, files reach the phone by themselves; without it, they go by Finder sync. It changes only the README's last step.
- [x] Me: do any shows keep their seasons in sub-folders? No. Rule 1 stands.
- [x] Me: do I want cover art? Yes. Rules 31a and 31b.
- [x] Claude: whether one ffmpeg pass can cut several hundred spans. It cannot; see Decisions made.

## 10. Build stages

- [x] **Stage 1:** the logic with tests and no page: reading subtitles, choosing which lines count, making and merging spans, names and tags from file names. Examples 1 to 15 and 19 as tests.
- [x] **Stage 2:** one episode from the page: pick a video, condense, tagged file with its cover picture written, Add to Apple Music. The first thing to try on a real episode.
- [x] **Stage 3:** whole folder: the list, pairing, the record, progress, failures listed at the end. Examples 16 to 18.
- [ ] **Later:** telling Logbook the minutes.

## 11. How to check it works

- `python3 tests/test_spans.py` and the other files in `tests/` pass.
- Condense one episode I know well. The file should be clearly shorter, start on the first spoken line, and have no clipped words or hiccups between lines.
- In Music, the file sits under the show's name with the right episode number, a cover picture, the genre `Beeline` and the language as its grouping.
- A smart playlist with the rules "Genre is Beeline" and "Grouping is Spanish" lists it without being touched.
- Run the same folder twice. The second time, everything is unticked and marked "done".
- Stage 3, 2026-12-24: 107 tests pass; examples 16 to 18 and 20 are among them. Tried from the page on a trial folder of links to four real French episodes plus one unreadable file: the list, the ticks, a three-episode run with its progress, the record, a second visit showing them done, condensing again, a `cover.jpg` from the folder, and an episode made to fail first while the next carried on and the failure was listed. One episode mode was run again afterwards. Not tested: a whole real season on the drive itself; Apple Music itself; listening by ear; Spanish; subtitles inside a video; several audio tracks and the per-row track choice; a mono source.
- Stage 2, 2026-12-24: 96 tests pass. Two real French episodes were condensed, one from Python and one from the page in a browser: 49 minutes to 24 and 54 to 23, about 9 seconds each. The file's tags and cover picture were read back and are right. The audio was compared with the source at five cuts and lines up to the sample. A made-up clip whose audio starts 1.5 s late decodes with 1.5 s of silence in front, as it should. Not tested: Apple Music itself, since the trial pointed Add to Apple Music at an empty folder, not the real one; listening by ear; a Spanish episode; subtitles inside a video; a video with several audio tracks; a `cover.jpg` in the folder; a mono source.
- Stage 1, 2026-12-24: 56 tests pass. Examples 1 to 15 and 19 are tests and pass. `--check` was run on three real French subtitle files and gave sensible lines, lengths and tags. Not tested: anything with audio, since nothing cuts audio yet; `.vtt` and `.ass` files other than the ones written for the tests; Spanish files.

## 12. Instructions for Claude

- Read this whole file before writing anything.
- Build only the next unchecked stage, then stop and tell me what to test.
- If a rule is unclear or two rules conflict, ask me before building. For small details not covered here, decide, and record the choice under "Decisions made".
- Check the examples in section 4 against the code and tell me which pass.
- Tell me plainly what you could not test.
- Write original code. Other tools may be read for ideas, never copied.
- When done, update: status, the stage checkboxes, "Decisions made", and the log.

## 13. Log

- 2026-12-25: 0.4.0: a Quit button that stops Beeline and closes the tab. 113 tests. Next: unchanged.
- 2026-12-25: 0.3.1: the page is headed "PathToFluent Beeline", to match the other tools. Nothing else changed.
- 2026-12-24: Stage 3 built, 0.3.0: Whole folder mode, the record, progress, failures listed. Rules 37a and 37b added. All three stages are done. Next: the owner runs a real season into Apple Music.
- 2026-12-24: Stage 2 built, 0.2.0: the page, one episode, tagged `.m4a` with a cover picture, Add to Apple Music. Rule 21 changed to stereo; rules 24a and 24b added. Next: the owner tries a real episode into Apple Music, then stage 3.
- 2026-12-24: Stage 1 built: the logic and 56 tests, no page. A dry run on real files found two faults, both fixed: tags went wrong when given a full path, and a colon saved as an underscore came through in the show's name. Rule 2a added for a Mac's `._` files. Next: stage 2, one episode from the page.
- 2026-12-24: The owner answered the open questions: no sub-folders, cover art wanted, sync by itself preferred. Added the Grouping tag for the language (30a) and cover art (31a, 31b). Next: stage 1.
- 2026-12-24: Spec written after reading the README of Condenser by Ercan Serteli, whose idea this is. Nothing built. Next: the owner's agreement, then stage 1.
