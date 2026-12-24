#!/usr/bin/env python3
"""PathToFluent Beeline: an episode's audio cut down to the spoken stretches.

Stage 1 holds the logic only: reading subtitles, choosing which lines count as
speech, making and merging the spans to keep, and working out names and tags
from file names. There is no page yet and nothing here cuts audio.

Try it on a subtitle file:  python3 beeline.py --check "Show_S01E02_Title.srt"

Rule numbers in the comments refer to section 3 of SPEC.md.

Copyright (C) 2026 PathToFluent
Licensed under the GNU Affero General Public License, version 3 or later.
"""
import argparse
import os
import re
import sys

__version__ = "0.1.0"

DEFAULT_PADDING_MS = 500
DEFAULT_MIN_GAP_MS = 300
GENRE = "Beeline"
MUSIC_SYMBOLS = "♩♪♫♬～"

LANGUAGE_NAMES = {
    "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
    "pt": "Portuguese", "nl": "Dutch", "ja": "Japanese", "ko": "Korean",
    "zh": "Chinese", "ru": "Russian", "en": "English",
    "spa": "Spanish", "fra": "French", "fre": "French",
}


# ---------------------------------------------------------------- subtitles

def read_text(path):
    """A subtitle file's text, whatever common encoding it was saved in."""
    with open(path, "rb") as f:
        data = f.read()
    return decode_text(data)


def decode_text(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("latin-1")


_ARROW = re.compile(
    r"(?:(\d+):)?(\d{1,2}):(\d{1,2})[.,](\d{1,3})\s*-->\s*"
    r"(?:(\d+):)?(\d{1,2}):(\d{1,2})[.,](\d{1,3})")


def _clock_ms(h, m, s, frac):
    frac = (frac + "00")[:3]
    return ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int(frac)


def parse_srt_vtt(text):
    """Cues from SubRip or WebVTT text, as (start_ms, end_ms, text)."""
    cues = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    while i < len(lines):
        m = _ARROW.search(lines[i])
        i += 1
        if not m:
            continue
        g = m.groups()
        body = []
        while i < len(lines) and lines[i].strip():
            # A file with no blank line between cues: stop at the next timing.
            if _ARROW.search(lines[i]):
                if body and body[-1].strip().isdigit():
                    body.pop()
                break
            body.append(lines[i])
            i += 1
        cues.append((_clock_ms(*g[0:4]), _clock_ms(*g[4:8]), "\n".join(body)))
    return cues


def _ass_ms(stamp):
    m = re.match(r"\s*(\d+):(\d{1,2}):(\d{1,2})(?:[.:](\d{1,3}))?\s*$", stamp)
    if not m:
        return None
    return _clock_ms(m.group(1), m.group(2), m.group(3), m.group(4) or "0")


def parse_ass(text):
    """Cues from Advanced SubStation text, as (start_ms, end_ms, text)."""
    cues = []
    fields = None
    in_events = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("["):
            in_events = line.lower() == "[events]"
            continue
        if not in_events:
            continue
        if line.lower().startswith("format:"):
            fields = [f.strip().lower() for f in line.split(":", 1)[1].split(",")]
            continue
        if not line.lower().startswith("dialogue:") or not fields:
            continue
        parts = line.split(":", 1)[1].split(",", len(fields) - 1)
        if len(parts) < len(fields):
            continue
        row = dict(zip(fields, parts))
        start, end = _ass_ms(row.get("start", "")), _ass_ms(row.get("end", ""))
        if start is None or end is None:
            continue
        body = row.get("text", "")
        body = re.sub(r"\\[Nn]", "\n", body).replace("\\h", " ")
        cues.append((start, end, body))
    return cues


def parse_subs(text, ext=""):
    """Cues from subtitle text. The extension decides; failing that, the text."""
    ext = ext.lower().lstrip(".")
    if ext in ("ass", "ssa") or (ext not in ("srt", "vtt") and "[Events]" in text):
        return parse_ass(text)
    return parse_srt_vtt(text)


# ------------------------------------------------------- which lines count

_TAGS = re.compile(r"<[^>]*>|\{\\[^}]*\}")
_BRACKETED = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}|（[^（）]*）|［[^［］]*］")
_SPEAKER = re.compile(r"^\s*[-–—]?\s*(?:[^\W\d_][\w .'’-]{0,30}:\s+)?", re.UNICODE)


def strip_markup(text):
    """The words of a line with its formatting removed."""
    return _TAGS.sub("", text).replace("\u200b", "").replace("\ufeff", "")


def is_sung(text):
    """Rule 12: a line that starts and ends with a music symbol."""
    t = strip_markup(text).strip()
    return len(t) >= 2 and t[0] in MUSIC_SYMBOLS and t[-1] in MUSIC_SYMBOLS


def counts_as_speech(text, skip_sung=True):
    """Rules 9 to 13: whether a subtitle line is someone speaking."""
    t = strip_markup(text)
    if not t.strip():
        return False                                    # rule 9
    if skip_sung and is_sung(t):
        return False                                    # rule 12
    previous = None
    while previous != t:                                # nested brackets
        previous = t
        t = _BRACKETED.sub(" ", t)                      # rule 11
    for line in t.split("\n"):
        line = _SPEAKER.sub("", line, count=1)          # rule 13
        if any(ch.isalnum() for ch in line):
            return True
    return False                                        # rules 10 and 11


# -------------------------------------------------------------------- spans

def make_spans(cues, padding_ms=DEFAULT_PADDING_MS, min_gap_ms=DEFAULT_MIN_GAP_MS,
               shift_ms=0, duration_ms=None, skip_sung=True):
    """Rules 14 to 19: the stretches of audio to keep, as [start_ms, end_ms]."""
    padded = []
    for start, end, text in cues:
        if end <= start or not counts_as_speech(text, skip_sung):
            continue
        a = max(0, start + shift_ms - padding_ms)                    # rule 15
        b = end + shift_ms + padding_ms
        if duration_ms is not None:
            b = min(b, duration_ms)
        if b > a:
            padded.append([a, b])
    padded.sort()
    spans = []
    for a, b in padded:
        if spans:
            gap = a - spans[-1][1]
            if gap <= 0 or gap < min_gap_ms:                         # rules 16, 17
                spans[-1][1] = max(spans[-1][1], b)
                continue
        spans.append([a, b])
    return spans


def total_ms(spans):
    return sum(b - a for a, b in spans)


def minutes(ms):
    """A length for the page: whole minutes, never less than one."""
    return "%d min" % max(1, int(round(ms / 60000.0)))


# ------------------------------------------------------------ names and tags

_EPISODE_PATTERNS = [
    re.compile(r"(?<![a-z0-9])s(\d{1,2})[ ._-]?e(\d{1,3})(?!\d)", re.I),
    re.compile(r"(?<![a-z0-9])(\d{1,2})x(\d{2,3})(?!\d)", re.I),
    re.compile(r"(?<![a-z])(?:episode|ep|e)[ ._-]?(\d{1,3})(?!\d)", re.I),
]


def find_episode(name):
    """Rule 3: (season, episode, start, end) from a file name, or None.
    Season is None when the name gives only an episode number."""
    stem = os.path.splitext(os.path.basename(name))[0]
    for n, pattern in enumerate(_EPISODE_PATTERNS):
        m = pattern.search(stem)
        if m:
            if n < 2:
                return int(m.group(1)), int(m.group(2)), m.start(), m.end()
            return None, int(m.group(1)), m.start(), m.end()
    return None


def episode_key(name):
    found = find_episode(name)
    return (found[0], found[1]) if found else None


def _tidy(part):
    part = part.strip(" _-.")
    # A colon cannot be in a file name; "Show_ Part" is how one is usually saved.
    part = re.sub(r"(?<=\w)_ +", ": ", part)
    if " " not in part:
        part = re.sub(r"[._]+", " ", part)
    return re.sub(r"\s+", " ", part).strip()


def folder_show(folder_name):
    """Rule 27: a folder's name as a show, without a leading list number."""
    name = os.path.basename(folder_name.rstrip("/\\")) or folder_name
    return _tidy(re.sub(r"^\s*\d+\s*[.)_-]\s*", "", name))


def language_name(code):
    """Rule 30a: the language's name in English."""
    code = (code or "").strip()
    return LANGUAGE_NAMES.get(code.lower(), code)


def make_tags(video_name, folder_name="", language="", show=None):
    """Rules 26 to 30a: the tags for one episode's file.
    `show`, when given, is the name corrected on the page (rule 31)."""
    stem = os.path.splitext(os.path.basename(video_name))[0]
    found = find_episode(video_name)
    name_show = title = ""
    season = episode = None
    if found:
        season, episode, start, end = found
        name_show, title = _tidy(stem[:start]), _tidy(stem[end:])
    show = (show or "").strip() or name_show or folder_show(folder_name)

    tags = {"genre": GENRE}
    if found and title:
        number = "E%02d" % episode if season is None else "S%02dE%02d" % (season, episode)
        tags["title"] = "%s %s" % (number, title)
    else:
        tags["title"] = stem
    if show:
        tags["artist"] = tags["album_artist"] = show
        tags["album"] = show if season is None else "%s S%02d" % (show, season)
    if episode is not None:
        tags["track"] = episode
    if season is not None:
        tags["disc"] = season
    if language:
        tags["grouping"] = language_name(language)
    return tags


def output_name(video_name):
    """Rule 22: the audio file's name."""
    return os.path.splitext(os.path.basename(video_name))[0] + ".m4a"


# ---------------------------------------------------------------- a dry run

def check(path, padding_ms, min_gap_ms, shift_ms, skip_sung, language):
    """Read a subtitle file and say what Beeline would keep. Cuts nothing."""
    cues = parse_subs(read_text(path), os.path.splitext(path)[1])
    kept = [c for c in cues if c[1] > c[0] and counts_as_speech(c[2], skip_sung)]
    spans = make_spans(cues, padding_ms, min_gap_ms, shift_ms, None, skip_sung)
    print("Subtitle lines:     %d" % len(cues))
    print("Count as speech:    %d" % len(kept))
    print("Ignored:            %d" % (len(cues) - len(kept)))
    if not spans:
        print("No speech found in the subtitles.")
        return 1
    last = max(c[1] for c in cues)
    print("Stretches to keep:  %d" % len(spans))
    print("Speech runs to:     %s (the last subtitle; the episode may run longer)" % minutes(last))
    print("Condensed length:   %s" % minutes(total_ms(spans)))
    print("File:               %s" % output_name(path))
    folder = os.path.basename(os.path.dirname(os.path.abspath(path)))
    for key, value in make_tags(path, folder, language).items():
        print("  %-13s %s" % (key, value))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="PathToFluent Beeline %s" % __version__)
    ap.add_argument("--check", metavar="SUBTITLES",
                    help="read a subtitle file and say what would be kept; cuts nothing")
    ap.add_argument("--padding", type=int, default=DEFAULT_PADDING_MS, help="ms, default 500")
    ap.add_argument("--min-gap", type=int, default=DEFAULT_MIN_GAP_MS, help="ms, default 300")
    ap.add_argument("--shift", type=int, default=0, help="ms, default 0")
    ap.add_argument("--keep-sung", action="store_true", help="keep sung lines")
    ap.add_argument("--language", default="", help="for the grouping tag, e.g. es")
    ap.add_argument("--version", action="version", version=__version__)
    args = ap.parse_args(argv)
    if not args.check:
        print("Beeline %s has no page yet. Try:  python3 beeline.py --check <subtitle file>"
              % __version__)
        return 0
    if not os.path.isfile(args.check):
        print("No such file: %s" % args.check)
        return 1
    return check(args.check, args.padding, args.min_gap, args.shift,
                 not args.keep_sung, args.language)


if __name__ == "__main__":
    sys.exit(main())
