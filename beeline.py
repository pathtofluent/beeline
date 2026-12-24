#!/usr/bin/env python3
"""PathToFluent Beeline: an episode's audio cut down to the spoken stretches.

Start it with  python3 beeline.py  and a page opens in your browser. Pick an
episode you have already watched; Beeline finds its subtitles, keeps only the
stretches where someone speaks, and writes one tagged .m4a for Apple Music.

It needs Python 3 and ffmpeg, and nothing else. It only ever reads your videos
and subtitles.

See what would be kept without cutting anything:
    python3 beeline.py --check "Show_S01E02_Title.srt"

Rule numbers in the comments refer to section 3 of SPEC.md.

Copyright (C) 2026 PathToFluent
Licensed under the GNU Affero General Public License, version 3 or later.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

__version__ = "0.2.0"

DEFAULT_PADDING_MS = 500
DEFAULT_MIN_GAP_MS = 300
GENRE = "Beeline"
MUSIC_SYMBOLS = "♩♪♫♬～"

DEFAULT_BITRATE_KBPS = 128
DEFAULT_PORT = 8779
FADE_MS = 8
COVER_SIZE = 600

VIDEO_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".mp3", ".m4a")
SUB_EXTS = (".srt", ".vtt", ".ass")
COVER_NAMES = ("cover.jpg", "cover.jpeg", "cover.png")
TEXT_SUB_CODECS = ("subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text")

LANGUAGE_ALIASES = {
    "es": ("es", "spa", "esp", "spanish", "español", "espanol", "castellano",
           "es-es", "es-419", "es-mx", "latino"),
    "fr": ("fr", "fra", "fre", "french", "français", "francais", "fr-fr", "fr-ca"),
    "de": ("de", "deu", "ger", "german", "deutsch"),
    "it": ("it", "ita", "italian", "italiano"),
    "pt": ("pt", "por", "portuguese", "português", "portugues", "pt-br", "pt-pt"),
    "nl": ("nl", "nld", "dut", "dutch", "nederlands"),
    "ja": ("ja", "jpn", "japanese"),
    "ko": ("ko", "kor", "korean"),
    "zh": ("zh", "zho", "chi", "chinese"),
    "ru": ("ru", "rus", "russian"),
    "en": ("en", "eng", "english", "en-us", "en-gb"),
}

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


# ------------------------------------------------- finding the subtitles

def language_of(token):
    """The language code a name's token or a track's tag stands for, or ""."""
    token = (token or "").strip().lower()
    for code, aliases in LANGUAGE_ALIASES.items():
        if token in aliases:
            return code
    return ""


def _name_tokens(text):
    tokens = set()
    for part in re.split(r"[\s._\[\](),+]+", text.lower()):
        if part:
            tokens.add(part)
            tokens.update(p for p in part.split("-") if p)
    return tokens


def subtitle_language(sub_name, video_name):
    """Rule 5: the language a subtitle file's name carries, or "" if none.
    Only the part of the name after the video's own name is read, so a word
    in the show's title ("de", "it") is never taken for a language."""
    stem = os.path.splitext(sub_name)[0]
    video_stem = os.path.splitext(os.path.basename(video_name))[0]
    if stem.lower().startswith(video_stem.lower()):
        tail = stem[len(video_stem):]
    else:
        tail = ".".join(stem.split(".")[1:][-2:])
    found = [language_of(t) for t in sorted(_name_tokens(tail))]
    found = [f for f in found if f]
    return found[0] if found else ""


def _belongs(sub_name, video_name):
    """Rule 4: "name" if the subtitle's name starts with the video's,
    "episode" if it carries the same season and episode, else ""."""
    stem = os.path.splitext(sub_name)[0].lower()
    video_stem = os.path.splitext(os.path.basename(video_name))[0].lower()
    if stem.startswith(video_stem):
        rest = stem[len(video_stem):]
        if not rest or not rest[0].isalnum():
            return "name"
    key = episode_key(video_name)
    if key and episode_key(sub_name) == key:
        return "episode"
    return ""


def find_subtitle_files(video_name, names, language):
    """Rules 2a, 4 and 5: the subtitle files in a folder that belong to a
    video, best first. Each is {"name", "language", "match"}."""
    found = []
    for name in names:
        if name.startswith(".") or not name.lower().endswith(SUB_EXTS):
            continue                                                  # rule 2a
        match = _belongs(name, video_name)
        if match:
            found.append({"name": name, "match": match,
                          "language": subtitle_language(name, video_name)})

    def order(c):
        wanted = 0 if c["language"] == language else 1 if not c["language"] else 2
        return (wanted, 0 if c["match"] == "name" else 1, c["name"].lower())
    return sorted(found, key=order)


def subtitle_tracks(streams):
    """Rule 6: the text subtitle tracks inside a video."""
    tracks = []
    n = -1
    for s in streams:
        if s.get("codec_type") != "subtitle":
            continue
        n += 1
        tags = s.get("tags") or {}
        tracks.append({"index": n, "codec": s.get("codec_name", ""),
                       "language": language_of(tags.get("language")),
                       "tag": tags.get("language", ""), "title": tags.get("title", ""),
                       "text": s.get("codec_name") in TEXT_SUB_CODECS})
    return tracks


def choose_subtitles(files, tracks, language):
    """Rules 5 and 6: which subtitles to use. Returns (source id, note).
    A marked file, then an unmarked file, then a track inside the video."""
    for f in files:
        if f["language"] == language:
            return "file:" + f["name"], ""
    for f in files:
        if not f["language"]:
            return "file:" + f["name"], "language not marked in file name"
    for t in tracks:
        if t["text"] and t["language"] == language:
            return "embedded:%d" % t["index"], "subtitles inside the video"
    return "", "no subtitles"


def audio_tracks(streams):
    tracks = []
    n = -1
    for s in streams:
        if s.get("codec_type") != "audio":
            continue
        n += 1
        tags = s.get("tags") or {}
        tracks.append({"index": n, "codec": s.get("codec_name", ""),
                       "language": language_of(tags.get("language")),
                       "tag": tags.get("language", ""), "title": tags.get("title", ""),
                       "channels": int(s.get("channels") or 2),
                       "rate": int(s.get("sample_rate") or 48000)})
    return tracks


def choose_audio(tracks, language):
    """Rule 8: the track tagged with the language, else the first.
    Returns (index, note); index is None when there is no audio."""
    if not tracks:
        return None, "no audio"
    for t in tracks:
        if t["language"] == language:
            return t["index"], ""
    if len(tracks) == 1:
        return tracks[0]["index"], ""
    first = tracks[0]
    return first["index"], "no %s track; using the first (%s)" % (
        language_name(language), first["tag"] or "not marked")


def has_picture(streams):
    """Whether there is moving video to take a frame from."""
    for s in streams:
        if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic"):
            return True
    return False


def find_cover(names):
    """Rule 31a: a cover file in the video folder, or ""."""
    lower = {n.lower(): n for n in names if not n.startswith(".")}
    for wanted in COVER_NAMES:
        if wanted in lower:
            return lower[wanted]
    return ""


# ------------------------------------------------------ cutting the audio

def fade_edges(pcm, channels, frames):
    """Fade the first and last `frames` of 16-bit audio, so a cut never clicks."""
    width = 2 * channels
    total = len(pcm) // width
    frames = min(frames, total // 2)
    if frames <= 0:
        return bytes(pcm)
    out = bytearray(pcm)
    head = array("h")
    head.frombytes(bytes(out[:frames * width]))
    tail = array("h")
    tail.frombytes(bytes(out[(total - frames) * width:total * width]))
    if sys.byteorder == "big":
        head.byteswap()
        tail.byteswap()
    for i in range(frames):
        gain = i / float(frames)
        for c in range(channels):
            head[i * channels + c] = int(head[i * channels + c] * gain)
            j = (frames - 1 - i) * channels + c
            tail[j] = int(tail[j] * gain)
    if sys.byteorder == "big":
        head.byteswap()
        tail.byteswap()
    out[:frames * width] = head.tobytes()
    out[(total - frames) * width:total * width] = tail.tobytes()
    return bytes(out)


def _read_exact(read, n):
    parts = []
    while n > 0:
        data = read(min(n, 1 << 20))
        if not data:
            break
        parts.append(data)
        n -= len(data)
    return b"".join(parts)


def cut_pcm(read, write, spans, rate, channels, fade_ms=FADE_MS, progress=None):
    """Rule 18: copy the spans of a stream of 16-bit audio, in order, with
    nothing between them. `read(n)` and `write(data)` are a decoder's output
    and an encoder's input. Returns the number of sample frames written."""
    width = 2 * channels
    fade = rate * fade_ms // 1000
    position = 0
    written = 0
    wanted = sum(b * rate // 1000 - a * rate // 1000 for a, b in spans) or 1
    for a_ms, b_ms in spans:
        a, b = a_ms * rate // 1000, b_ms * rate // 1000
        skip = (a - position) * width
        while skip > 0:
            gone = len(_read_exact(read, min(skip, 1 << 22)))
            if not gone:
                return written
            skip -= gone
        data = _read_exact(read, (b - a) * width)
        data = data[:len(data) - len(data) % width]
        position = a + len(data) // width
        if data:
            write(fade_edges(data, channels, fade))
            written += len(data) // width
            if progress:
                progress(min(1.0, written / float(wanted)))
        if position < b:
            break                                       # the audio ended early
    return written


def decode_cmd(ffmpeg, video, audio_index, rate, channels):
    """The ffmpeg command that turns one audio track into plain 16-bit samples.
    The filter makes the first sample stand at time 0 even when the track
    starts a little late or early, so subtitle times land where they should."""
    return [ffmpeg, "-v", "error", "-nostdin", "-i", video,
            "-map", "0:a:%d" % audio_index, "-vn", "-sn", "-dn",
            "-af", "aresample=async=1:first_pts=0",
            "-ac", str(channels), "-ar", str(rate), "-f", "s16le", "-"]


TAG_ORDER = ("title", "artist", "album_artist", "album", "track", "disc", "genre", "grouping")


def encode_cmd(ffmpeg, rate, channels, tags, out_path, cover="",
               bitrate_kbps=DEFAULT_BITRATE_KBPS, encoder="aac"):
    """Rule 21 and the tags: the ffmpeg command that writes the .m4a."""
    cmd = [ffmpeg, "-v", "error", "-nostdin", "-y",
           "-f", "s16le", "-ar", str(rate), "-ac", str(channels), "-i", "pipe:0"]
    if cover:
        cmd += ["-i", cover]
    cmd += ["-map", "0:a"]
    if cover:
        cmd += ["-map", "1:v", "-c:v", "copy", "-disposition:v:0", "attached_pic"]
    cmd += ["-c:a", encoder, "-b:a", "%dk" % bitrate_kbps]
    for key in TAG_ORDER:
        if key in tags:
            cmd += ["-metadata", "%s=%s" % (key, tags[key])]
    return cmd + ["-f", "ipod", out_path]


def frame_cmd(ffmpeg, video, at_ms, out_path, size=COVER_SIZE):
    """Rule 31a: one frame of the episode, cropped square."""
    return [ffmpeg, "-v", "error", "-nostdin", "-y", "-ss", "%.3f" % (at_ms / 1000.0),
            "-i", video, "-frames:v", "1", "-an", "-sn",
            "-vf", "crop='min(iw,ih)':'min(iw,ih)',scale=%d:%d" % (size, size),
            "-q:v", "3", out_path]


def output_channels(source_channels):
    """Rule 21: mono stays mono; anything else becomes stereo."""
    return 1 if source_channels == 1 else 2


# ------------------------------------------------------------- the machine

_TOOLS = {}


def find_tool(name):
    if name not in _TOOLS:
        path = shutil.which(name)
        if not path:
            for folder in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
                if os.path.isfile(os.path.join(folder, name)):
                    path = os.path.join(folder, name)
                    break
        _TOOLS[name] = path or ""
    return _TOOLS[name]


def aac_encoder():
    """Apple's own encoder where ffmpeg has it, otherwise ffmpeg's."""
    if "encoder" not in _TOOLS:
        try:
            listing = subprocess.run([find_tool("ffmpeg"), "-hide_banner", "-encoders"],
                                     capture_output=True, text=True, timeout=20).stdout
        except Exception:
            listing = ""
        _TOOLS["encoder"] = "aac_at" if re.search(r"\saac_at\s", listing) else "aac"
    return _TOOLS["encoder"]


def probe(path):
    """A file's length and streams, from ffprobe."""
    done = subprocess.run([find_tool("ffprobe"), "-v", "error", "-print_format", "json",
                           "-show_format", "-show_streams", path],
                          capture_output=True, text=True, timeout=60)
    if done.returncode != 0:
        raise Problem("ffprobe could not read this file: %s" % done.stderr.strip()[-300:])
    data = json.loads(done.stdout or "{}")
    try:
        duration = int(float(data["format"]["duration"]) * 1000)
    except (KeyError, ValueError, TypeError):
        duration = None
    return {"duration_ms": duration, "streams": data.get("streams") or []}


class Problem(Exception):
    """Something to tell the owner in plain words."""


def read_embedded(video, index):
    """A text subtitle track inside the video, as SubRip text."""
    done = subprocess.run([find_tool("ffmpeg"), "-v", "error", "-nostdin", "-i", video,
                           "-map", "0:s:%d" % index, "-f", "srt", "-"],
                          capture_output=True, timeout=300)
    if done.returncode != 0:
        raise Problem("The subtitles inside the video could not be read.")
    return decode_text(done.stdout)


def load_cues(video, source):
    """The cues for a source id: file:<name>, path:<path> or embedded:<n>."""
    kind, _, value = source.partition(":")
    if kind == "embedded":
        return parse_subs(read_embedded(video, int(value)), "srt")
    path = value if kind == "path" else os.path.join(os.path.dirname(video), value)
    if not os.path.isfile(path):
        raise Problem("Subtitle file not found: %s" % os.path.basename(path))
    return parse_subs(read_text(path), os.path.splitext(path)[1])


# ---------------------------------------------------------------- settings

DEFAULT_SETTINGS = {
    "language": "es",
    "padding_ms": DEFAULT_PADDING_MS,
    "min_gap_ms": DEFAULT_MIN_GAP_MS,
    "shift_ms": 0,
    "skip_sung": True,
    "bitrate_kbps": DEFAULT_BITRATE_KBPS,
    "output_folder": "",
    "music_folder": "",
    "add_to_music": True,
    "last_folder": "",
}
SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".pathtofluent", "beeline-settings.json")


def clean_settings(given):
    """Settings with every key present and of the right kind."""
    out = dict(DEFAULT_SETTINGS)
    for key, default in DEFAULT_SETTINGS.items():
        value = (given or {}).get(key, default)
        if isinstance(default, bool):
            out[key] = bool(value)
        elif isinstance(default, int):
            try:
                out[key] = int(value)
            except (TypeError, ValueError):
                out[key] = default
        else:
            out[key] = str(value or "")
    out["padding_ms"] = max(0, min(out["padding_ms"], 5000))
    out["min_gap_ms"] = max(0, min(out["min_gap_ms"], 10000))
    out["shift_ms"] = max(-600000, min(out["shift_ms"], 600000))
    out["bitrate_kbps"] = max(32, min(out["bitrate_kbps"], 320))
    return out


def load_settings(path=None):
    try:
        with open(path or SETTINGS_PATH, encoding="utf-8") as f:
            return clean_settings(json.load(f))
    except (OSError, ValueError):
        return clean_settings({})


def save_settings(settings, path=None):
    path = path or SETTINGS_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = path + ".part"
    with open(part, "w", encoding="utf-8") as f:
        json.dump(clean_settings(settings), f, indent=2, ensure_ascii=False)
    os.replace(part, path)


# ------------------------------------------------------------- Apple Music

MUSIC_FOLDER_NAMES = ("Automatically Add to Music.localized", "Automatically Add to Music",
                      "Automatically Add to iTunes.localized", "Automatically Add to iTunes")


def find_music_folder(setting="", home=None):
    """Rules 32 and 35: Music's "Automatically Add to Music" folder.
    Returns (path, "") or ("", the reason it cannot be used)."""
    if setting:
        if os.path.isdir(setting):
            return setting, ""
        return "", "The folder in Settings does not exist."
    home = home or os.path.expanduser("~")
    for media in (("Music", "Music", "Media.localized"), ("Music", "Music", "Media"),
                  ("Music", "iTunes", "iTunes Media"), ("Music", "iTunes", "iTunes Music")):
        for name in MUSIC_FOLDER_NAMES:
            path = os.path.join(home, *media, name)
            if os.path.isdir(path):
                return path, ""
    return "", "Music's \"Automatically Add to Music\" folder was not found. Set it in Settings."


def send_to_music(file_path, music_folder, staging_folder):
    """Rule 32: put a copy in Music's folder. The copy is finished elsewhere
    first and moved in whole, so Music never picks up half a file."""
    os.makedirs(staging_folder, exist_ok=True)
    name = os.path.basename(file_path)
    staged = os.path.join(staging_folder, name)
    shutil.copyfile(file_path, staged)
    target = os.path.join(music_folder, name)
    try:
        os.replace(staged, target)
    except OSError:
        shutil.move(staged, target)
    return target


# ------------------------------------------------------------- one episode

def output_folder_for(video, settings):
    """Rule 23."""
    return settings["output_folder"] or os.path.join(os.path.dirname(video), "Beeline")


def look(video, settings, source="", audio_index=None, show=""):
    """Everything the page shows about one episode before it is condensed."""
    if not os.path.isfile(video):
        raise Problem("No such file: %s" % video)
    if os.path.basename(video).startswith("."):
        raise Problem("Files whose names start with a dot are not read.")
    language = settings["language"]
    folder = os.path.dirname(video)
    names = sorted(os.listdir(folder))
    info = probe(video)
    files = find_subtitle_files(video, names, language)
    subs_inside = subtitle_tracks(info["streams"])
    tracks = audio_tracks(info["streams"])

    chosen, source_note = choose_subtitles(files, subs_inside, language)
    if source:
        chosen, source_note = source, ""
    picked_audio, audio_note = choose_audio(tracks, language)
    if audio_index is not None and any(t["index"] == audio_index for t in tracks):
        picked_audio, audio_note = audio_index, ""

    sources = [{"id": "file:" + f["name"], "label": f["name"]} for f in files]
    sources += [{"id": "embedded:%d" % t["index"],
                 "label": "Inside the video: %s" % (t["title"] or t["tag"] or "track %d" % (t["index"] + 1))}
                for t in subs_inside if t["text"]]
    if chosen.startswith("path:"):
        sources.append({"id": chosen, "label": os.path.basename(chosen[5:])})

    row = {
        "video": video, "name": os.path.basename(video), "folder": folder,
        "duration_ms": info["duration_ms"],
        "sources": sources, "source": chosen, "source_note": source_note,
        "audio": [{"index": t["index"],
                   "label": "%d: %s, %s" % (t["index"] + 1, t["title"] or t["tag"] or "not marked",
                                            "mono" if t["channels"] == 1 else
                                            "stereo" if t["channels"] == 2 else "%d channels" % t["channels"])}
                  for t in tracks],
        "audio_index": picked_audio, "audio_note": audio_note,
        "lines": 0, "kept": 0, "spans": 0, "condensed_ms": 0, "problem": "",
    }
    folder_name = os.path.basename(folder)
    row["tags"] = make_tags(video, folder_name, language, show)
    row["show"] = row["tags"].get("artist", "")
    out_path = os.path.join(output_folder_for(video, settings), output_name(video))
    row["out_path"] = out_path
    row["exists"] = os.path.exists(out_path)
    cover = find_cover(names)
    row["cover"] = ("%s from the folder" % cover if cover else
                    "A frame from the episode" if has_picture(info["streams"]) else "None")

    if picked_audio is None:
        row["problem"] = "This file has no audio."
    elif not chosen:
        row["problem"] = "no subtitles"                               # rule 7
    else:
        cues = load_cues(video, chosen)
        spans = make_spans(cues, settings["padding_ms"], settings["min_gap_ms"],
                           settings["shift_ms"], info["duration_ms"], settings["skip_sung"])
        row["lines"] = len(cues)
        row["kept"] = sum(1 for c in cues
                          if c[1] > c[0] and counts_as_speech(c[2], settings["skip_sung"]))
        row["spans"] = len(spans)
        row["condensed_ms"] = total_ms(spans)
        if not spans:
            row["problem"] = "no speech found in the subtitles"      # rule 20
    return row


def _stderr_tail(path):
    try:
        with open(path, "rb") as f:
            return decode_text(f.read()).strip()[-400:]
    except OSError:
        return ""


def condense(video, settings, source="", audio_index=None, show="", again=False,
             add_to_music=None, progress=None, staging_folder=None):
    """Condense one episode. Returns what happened, for the page."""
    ffmpeg = find_tool("ffmpeg")
    if not ffmpeg or not find_tool("ffprobe"):
        raise Problem("ffmpeg was not found. Install it, for example with: brew install ffmpeg")
    row = look(video, settings, source, audio_index, show)
    if row["problem"]:
        raise Problem(row["problem"][0].upper() + row["problem"][1:] + ".")
    out_path = row["out_path"]
    if row["exists"] and not again:
        raise Problem("Already condensed: %s. Tick Condense again to replace it."
                      % os.path.basename(out_path))                   # rule 24
    info = probe(video)
    track = [t for t in audio_tracks(info["streams"]) if t["index"] == row["audio_index"]][0]
    channels, rate = output_channels(track["channels"]), track["rate"]
    cues = load_cues(video, row["source"])
    spans = make_spans(cues, settings["padding_ms"], settings["min_gap_ms"],
                       settings["shift_ms"], info["duration_ms"], settings["skip_sung"])

    out_folder = os.path.dirname(out_path)
    os.makedirs(out_folder, exist_ok=True)
    notes = []
    with tempfile.TemporaryDirectory(prefix="beeline-") as work:
        cover = ""
        folder_cover = find_cover(os.listdir(row["folder"]))
        if folder_cover:
            cover = os.path.join(row["folder"], folder_cover)
        elif has_picture(info["streams"]) and info["duration_ms"]:
            frame = os.path.join(work, "cover.jpg")
            done = subprocess.run(frame_cmd(ffmpeg, video, info["duration_ms"] // 5, frame),
                                  capture_output=True, timeout=120)
            if done.returncode == 0 and os.path.isfile(frame) and os.path.getsize(frame):
                cover = frame
        if not cover:
            notes.append("no cover picture")                          # rule 31b

        part = os.path.join(out_folder, ".beeline-part-" + os.path.basename(out_path))
        dec_err, enc_err = os.path.join(work, "dec.txt"), os.path.join(work, "enc.txt")
        with open(dec_err, "wb") as de, open(enc_err, "wb") as ee:
            dec = subprocess.Popen(decode_cmd(ffmpeg, video, row["audio_index"], rate, channels),
                                   stdout=subprocess.PIPE, stderr=de)
            enc = subprocess.Popen(encode_cmd(ffmpeg, rate, channels, row["tags"], part, cover,
                                              settings["bitrate_kbps"], aac_encoder()),
                                   stdin=subprocess.PIPE, stderr=ee)
            frames = 0
            failure = ""
            try:
                frames = cut_pcm(dec.stdout.read, enc.stdin.write, spans, rate, channels,
                                 progress=progress)
            except (BrokenPipeError, OSError) as e:
                failure = "The audio could not be written (%s)." % e.__class__.__name__
            finally:
                dec.kill()
                dec.stdout.close()
                try:
                    enc.stdin.close()
                except OSError:
                    pass
                enc.wait()
                dec.wait()
        if enc.returncode != 0 or failure or not frames:
            if os.path.exists(part):
                os.remove(part)
            detail = _stderr_tail(enc_err) or _stderr_tail(dec_err)
            raise Problem((failure or "ffmpeg could not make the file.")
                          + (" " + detail if detail else ""))
        os.replace(part, out_path)

    result = {"out_path": out_path, "name": os.path.basename(out_path),
              "before_ms": info["duration_ms"], "after_ms": frames * 1000 // rate,
              "spans": len(spans), "tags": row["tags"], "notes": notes, "music": ""}
    wants_music = settings["add_to_music"] if add_to_music is None else add_to_music
    if wants_music:
        music, reason = find_music_folder(settings["music_folder"])
        if music:
            staging = staging_folder or os.path.join(os.path.dirname(SETTINGS_PATH), "beeline-staging")
            try:
                send_to_music(out_path, music, staging)
                result["music"] = "added"
            except OSError as e:
                notes.append("not added to Apple Music (%s)" % e.__class__.__name__)
        else:
            notes.append("not added to Apple Music: " + reason)
    return result


# ------------------------------------------------------------------ the job

JOB = {"state": "idle", "progress": 0.0, "name": "", "result": None, "error": ""}
JOB_LOCK = threading.Lock()


def _run_job(req, settings, settings_path=None):
    staging = os.path.join(os.path.dirname(os.path.abspath(settings_path or SETTINGS_PATH)),
                           "beeline-staging")

    def progress(p):
        JOB["progress"] = p
    try:
        result = condense(req["video"], settings, req.get("source", ""), req.get("audio_index"),
                          req.get("show", ""), bool(req.get("again")),
                          bool(req.get("add_to_music")), progress, staging)
        JOB.update(state="done", progress=1.0, result=result, error="")
    except Problem as e:
        JOB.update(state="failed", error=str(e), result=None)
    except Exception as e:                                # never leave the page waiting
        JOB.update(state="failed", error="Something went wrong: %r" % e, result=None)


def start_job(req, settings, settings_path=None):
    with JOB_LOCK:
        if JOB["state"] == "running":
            raise Problem("Beeline is already condensing an episode.")
        JOB.update(state="running", progress=0.0, name=os.path.basename(req["video"]),
                   result=None, error="")
    threading.Thread(target=_run_job, args=(req, settings, settings_path), daemon=True).start()


# --------------------------------------------------------------- the server

def list_dir(path, kind):
    """A folder's sub-folders and the files of one kind, for the file chooser."""
    path = os.path.abspath(os.path.expanduser(path or "~"))
    if not os.path.isdir(path):
        path = os.path.dirname(path) if os.path.isdir(os.path.dirname(path)) else os.path.expanduser("~")
    exts = SUB_EXTS if kind == "subs" else () if kind == "folder" else VIDEO_EXTS
    dirs, files = [], []
    try:
        entries = sorted(os.listdir(path), key=str.lower)
    except OSError:
        raise Problem("That folder cannot be opened.")
    for name in entries:
        if name.startswith("."):
            continue
        full = os.path.join(path, name)
        if os.path.isdir(full):
            dirs.append(name)
        elif exts and name.lower().endswith(exts):
            files.append(name)
    parent = os.path.dirname(path)
    return {"path": path, "parent": parent if parent != path else "", "dirs": dirs, "files": files}


def start_folder(settings):
    if settings["last_folder"] and os.path.isdir(settings["last_folder"]):
        return settings["last_folder"]
    return "/Volumes" if os.path.isdir("/Volumes") else os.path.expanduser("~")


class Handler(BaseHTTPRequestHandler):
    settings_path = None
    server_version = "Beeline/" + __version__

    def log_message(self, *args):
        pass

    def _local(self):
        """Only this machine's own browser, on this page's own address."""
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        if host not in ("localhost", "127.0.0.1"):
            return False
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).hostname not in ("localhost", "127.0.0.1"):
            return False
        return True

    def _send(self, code, body, kind="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _state(self):
        settings = load_settings(self.settings_path)
        music, reason = find_music_folder(settings["music_folder"])
        return {"version": __version__, "settings": settings,
                "ffmpeg": bool(find_tool("ffmpeg") and find_tool("ffprobe")),
                "music_folder": music, "music_reason": reason,
                "languages": [{"code": c, "name": LANGUAGE_NAMES[c]} for c in LANGUAGE_ALIASES],
                "start_folder": start_folder(settings)}

    def do_GET(self):
        if not self._local():
            return self._send(403, {"error": "Beeline answers only on this machine."})
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/":
                return self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            if url.path == "/api/state":
                return self._send(200, self._state())
            if url.path == "/api/list":
                return self._send(200, list_dir(query.get("path", ""), query.get("kind", "video")))
            if url.path == "/api/job":
                return self._send(200, dict(JOB))
            return self._send(404, {"error": "Not found."})
        except Problem as e:
            return self._send(400, {"error": str(e)})

    def do_POST(self):
        if not self._local():
            return self._send(403, {"error": "Beeline answers only on this machine."})
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(415, {"error": "JSON only."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except ValueError:
            return self._send(400, {"error": "That request could not be read."})
        url = urlparse(self.path)
        try:
            settings = clean_settings(dict(load_settings(self.settings_path),
                                           **(req.get("settings") or {})))
            if url.path == "/api/settings":
                save_settings(settings, self.settings_path)
                return self._send(200, self._state())
            if url.path == "/api/look":
                row = look(req.get("video", ""), settings, req.get("source", ""),
                           req.get("audio_index"), req.get("show", ""))
                settings["last_folder"] = row["folder"]
                save_settings(settings, self.settings_path)
                return self._send(200, row)
            if url.path == "/api/condense":
                save_settings(settings, self.settings_path)
                start_job(req, settings, self.settings_path)
                return self._send(200, dict(JOB))
            return self._send(404, {"error": "Not found."})
        except Problem as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": "Something went wrong: %r" % e})


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Beeline</title>
<style>
:root{--bg:#f4f4f1;--card:#fff;--ink:#1d1d1f;--mute:#6b6b70;--line:#e2e2dd;--acc:#2f6f5e;--acc2:#e7f1ee;--bad:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#161617;--card:#212123;--ink:#ececec;--mute:#9a9aa0;--line:#333336;--acc:#6fc3ab;--acc2:#23332f;--bad:#ff8a80}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:760px;margin:0 auto;padding:24px 16px 60px}
h1{font-size:24px;margin:0}
header{display:flex;align-items:baseline;gap:10px;margin-bottom:4px}
header span,.mute{color:var(--mute)}
.lead{color:var(--mute);margin:0 0 18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin-bottom:14px}
h2{font-size:15px;margin:0 0 10px}
label{display:block;font-size:13px;color:var(--mute);margin:10px 0 4px}
input[type=text],input[type=number],select{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:7px;background:var(--bg);color:var(--ink);font:inherit}
.row{display:flex;gap:8px;align-items:center}
.row>input,.row>select{flex:1;min-width:0}
.two{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}
@media(max-width:560px){.two{grid-template-columns:1fr}}
button{font:inherit;padding:8px 14px;border-radius:7px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer;white-space:nowrap}
button.go{background:var(--acc);border-color:var(--acc);color:#fff;font-weight:600;padding:10px 18px}
@media(prefers-color-scheme:dark){button.go{color:#10201c}}
button:disabled{opacity:.5;cursor:default}
.tick{display:flex;gap:8px;align-items:flex-start;margin:10px 0 0;color:var(--ink);font-size:15px}
.tick input{margin-top:4px}
.big{font-size:20px;font-weight:600;margin:4px 0}
.note{font-size:13px;color:var(--mute);margin:4px 0 0}
.bad{color:var(--bad)}
.good{background:var(--acc2);border-radius:8px;padding:12px;margin-top:12px}
table{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}
td{padding:3px 0;vertical-align:top}td:first-child{color:var(--mute);width:110px}
.bar{height:8px;background:var(--line);border-radius:4px;overflow:hidden;margin-top:12px}
.bar i{display:block;height:100%;width:0;background:var(--acc);transition:width .3s}
.path{font-size:13px;color:var(--mute);word-break:break-all}
details summary{cursor:pointer;font-weight:600}
dialog{border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);padding:0;width:min(640px,94vw)}
dialog::backdrop{background:rgba(0,0,0,.4)}
.dh{padding:12px 14px;border-bottom:1px solid var(--line)}
.dl{max-height:52vh;overflow:auto}
.dl div{padding:8px 14px;border-bottom:1px solid var(--line);cursor:pointer;word-break:break-word}
.dl div:hover{background:var(--acc2)}
.dl .d{font-weight:600}
.df{padding:10px 14px;text-align:right}
[hidden]{display:none!important}
</style></head><body><main>
<header><h1>Beeline</h1><span id="ver"></span></header>
<p class="lead">An episode you have watched, cut down to the talking, for Apple Music.</p>
<div class="card bad" id="noff" hidden>ffmpeg was not found, so Beeline cannot cut audio. Install it, for example with <b>brew install ffmpeg</b>, then start Beeline again.</div>

<div class="card">
  <h2>Episode</h2>
  <div class="row"><input type="text" id="video" placeholder="Choose a video you have subtitles for" spellcheck="false"><button id="pick">Choose…</button></div>
  <label for="lang">Language I'm learning</label>
  <select id="lang"></select>
  <p class="note bad" id="lookerr" hidden></p>
</div>

<div class="card" id="ep" hidden>
  <h2 id="epname"></h2>
  <div class="big" id="lengths"></div>
  <p class="note" id="counts"></p>
  <p class="note bad" id="problem" hidden></p>
  <div class="two">
    <div><label for="source">Subtitles</label>
      <div class="row"><select id="source"></select><button id="picksub">Other…</button></div>
      <p class="note" id="sourcenote"></p></div>
    <div><label for="audio">Audio track</label><select id="audio"></select>
      <p class="note" id="audionote"></p></div>
  </div>
  <label for="show">Show</label>
  <input type="text" id="show" spellcheck="false">
  <table id="tags"></table>
  <p class="path" id="out"></p>
  <label class="tick" id="againrow" hidden><input type="checkbox" id="again"><span>Condense again. A file of this name is already there and will be replaced.</span></label>
  <label class="tick"><input type="checkbox" id="music"><span>Add to Apple Music<br><span class="note" id="musicnote"></span></span></label>
  <p style="margin:14px 0 0"><button class="go" id="go">Condense</button></p>
  <div class="bar" id="bar" hidden><i></i></div>
  <p class="note" id="working" hidden></p>
  <p class="note bad" id="joberr" hidden></p>
  <div class="good" id="done" hidden></div>
</div>

<div class="card">
  <details><summary>Settings</summary>
  <div class="two">
    <div><label for="padding">Padding around each line (ms)</label><input type="number" id="padding" min="0" max="5000" step="50"></div>
    <div><label for="gap">Smallest gap worth cutting (ms)</label><input type="number" id="gap" min="0" max="10000" step="50"></div>
    <div><label for="shift">Shift the subtitles (ms, minus is earlier)</label><input type="number" id="shift" step="50"></div>
    <div><label for="bitrate">Bitrate (kbps)</label><input type="number" id="bitrate" min="32" max="320" step="16"></div>
  </div>
  <label class="tick"><input type="checkbox" id="sung"><span>Skip sung lines, such as the theme song</span></label>
  <label for="outfolder">Output folder</label>
  <input type="text" id="outfolder" placeholder="A folder named Beeline beside the videos" spellcheck="false">
  <label for="musicfolder">Music's "Automatically Add to Music" folder</label>
  <input type="text" id="musicfolder" placeholder="Found by itself" spellcheck="false">
  </details>
</div>
</main>

<dialog id="dlg"><div class="dh"><b id="dtitle"></b><div class="path" id="dpath"></div></div>
<div class="dl" id="dlist"></div><div class="df"><button id="dclose">Cancel</button></div></dialog>

<script>
const $=id=>document.getElementById(id);
let state=null,row=null,timer=null,pickKind="video";
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const mins=ms=>Math.max(1,Math.round(ms/60000))+" min";
async function api(path,body){
  const r=await fetch(path,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
  const j=await r.json();if(!r.ok)throw new Error(j.error||"Something went wrong.");return j;
}
function settings(){
  return {language:$("lang").value,padding_ms:+$("padding").value,min_gap_ms:+$("gap").value,
    shift_ms:+$("shift").value,bitrate_kbps:+$("bitrate").value,skip_sung:$("sung").checked,
    output_folder:$("outfolder").value.trim(),music_folder:$("musicfolder").value.trim(),
    add_to_music:$("music").checked};
}
function showState(s){
  state=s;$("ver").textContent=s.version;$("noff").hidden=s.ffmpeg;
  const t=s.settings;
  $("lang").innerHTML=s.languages.map(l=>`<option value="${l.code}">${esc(l.name)}</option>`).join("");
  $("lang").value=t.language;$("padding").value=t.padding_ms;$("gap").value=t.min_gap_ms;
  $("shift").value=t.shift_ms;$("bitrate").value=t.bitrate_kbps;$("sung").checked=t.skip_sung;
  $("outfolder").value=t.output_folder;$("musicfolder").value=t.music_folder;
  musicBox(s,t.add_to_music);
}
function musicBox(s,want){
  const ok=!!s.music_folder;
  $("music").disabled=!ok;$("music").checked=ok&&want;
  $("musicnote").textContent=ok?"A copy goes into Music's folder and Music files it by itself. The file here stays.":s.music_reason;
}
async function doLook(keep){
  const video=$("video").value.trim();$("lookerr").hidden=true;
  if(!video){$("ep").hidden=true;return;}
  const body={video,settings:settings()};
  if(keep&&row&&row.video===video){body.source=$("source").value;body.audio_index=+$("audio").value;body.show=$("show").value.trim();}
  try{row=await api("/api/look",body);showRow(keep);}
  catch(e){$("ep").hidden=true;$("lookerr").textContent=e.message;$("lookerr").hidden=false;}
}
function showRow(keep){
  const r=row;$("ep").hidden=false;$("epname").textContent=r.name;
  if(!keep){$("done").hidden=true;$("joberr").hidden=true;$("again").checked=false;}
  const bad=!!r.problem;
  $("problem").hidden=!bad;$("problem").textContent=bad?r.problem.charAt(0).toUpperCase()+r.problem.slice(1)+".":"";
  if(r.spans){
    $("lengths").textContent=(r.duration_ms?mins(r.duration_ms)+" to ":"")+mins(r.condensed_ms);
    $("counts").textContent=`${r.kept} of ${r.lines} subtitle lines count as speech, in ${r.spans} stretches.`;
  }else{$("lengths").textContent=r.duration_ms?mins(r.duration_ms):"";$("counts").textContent="";}
  $("source").innerHTML=(r.sources.length?"":`<option value="">None found</option>`)+r.sources.map(s=>`<option value="${esc(s.id)}">${esc(s.label)}</option>`).join("");
  $("source").value=r.source;$("sourcenote").textContent=r.source_note&&r.source_note!=="no subtitles"?r.source_note.charAt(0).toUpperCase()+r.source_note.slice(1)+".":"";
  $("audio").innerHTML=r.audio.map(a=>`<option value="${a.index}">${esc(a.label)}</option>`).join("");
  if(r.audio_index!==null)$("audio").value=r.audio_index;
  $("audionote").textContent=r.audio_note?r.audio_note.charAt(0).toUpperCase()+r.audio_note.slice(1)+".":"";
  if(document.activeElement!==$("show"))$("show").value=r.show;
  const t=r.tags,rows=[["Title",t.title],["Artist",t.artist],["Album",t.album],
    ["Track",t.track!==undefined?t.track+(t.disc!==undefined?", disc "+t.disc:""):""],
    ["Genre",t.genre],["Grouping",t.grouping],["Cover",r.cover]];
  $("tags").innerHTML=rows.filter(x=>x[1]!==undefined&&x[1]!=="").map(x=>`<tr><td>${x[0]}</td><td>${esc(x[1])}</td></tr>`).join("");
  $("out").textContent="File: "+r.out_path;
  $("againrow").hidden=!r.exists;
  $("go").disabled=bad||!state.ffmpeg;
}
function later(){clearTimeout(timer);timer=setTimeout(()=>doLook(true),350);}
async function go(){
  $("joberr").hidden=true;$("done").hidden=true;
  try{
    await api("/api/condense",{video:row.video,source:$("source").value,audio_index:+$("audio").value,
      show:$("show").value.trim(),again:$("again").checked,add_to_music:$("music").checked,settings:settings()});
    $("go").disabled=true;$("bar").hidden=false;$("working").hidden=false;poll();
  }catch(e){$("joberr").textContent=e.message;$("joberr").hidden=false;}
}
async function poll(){
  let j;try{j=await api("/api/job");}catch(e){setTimeout(poll,1000);return;}
  if(j.state==="running"){
    $("bar").hidden=false;$("working").hidden=false;$("go").disabled=true;
    $("bar").firstElementChild.style.width=Math.round(j.progress*100)+"%";
    $("working").textContent="Condensing "+j.name+"…";setTimeout(poll,500);return;
  }
  $("bar").hidden=true;$("working").hidden=true;$("bar").firstElementChild.style.width="0";
  if(j.state==="failed"){$("joberr").textContent=j.error;$("joberr").hidden=false;$("go").disabled=false;}
  if(j.state==="done"&&j.result){
    const r=j.result;
    $("done").innerHTML=`<b>${esc(r.name)}</b><br>${r.before_ms?mins(r.before_ms)+" to ":""}${mins(r.after_ms)}`+
      (r.music?"<br>Added to Apple Music. It will appear under "+esc(r.tags.artist||"the show")+".":"")+
      (r.notes.length?"<br>"+r.notes.map(n=>esc(n.charAt(0).toUpperCase()+n.slice(1))+".").join(" "):"")+
      `<div class="path">${esc(r.out_path)}</div>`;
    $("done").hidden=false;
    if(row){await doLook(true);}
  }
}
async function browse(path){
  let d;try{d=await api("/api/list?kind="+(pickKind==="subs"?"subs":"video")+"&path="+encodeURIComponent(path));}
  catch(e){$("dlist").innerHTML=`<div class="bad">${esc(e.message)}</div>`;return;}
  $("dpath").textContent=d.path;
  let h=d.parent?`<div class="d" data-d="${esc(d.parent)}">↑ Up</div>`:"";
  h+=d.dirs.map(n=>`<div class="d" data-d="${esc(d.path+"/"+n)}">${esc(n)}</div>`).join("");
  h+=d.files.map(n=>`<div data-f="${esc(d.path+"/"+n)}">${esc(n)}</div>`).join("");
  $("dlist").innerHTML=h||`<div class="mute">Nothing here.</div>`;$("dlist").scrollTop=0;
}
function openPicker(kind){
  pickKind=kind;$("dtitle").textContent=kind==="subs"?"Choose a subtitle file":"Choose a video";
  const v=$("video").value.trim();
  const start=v?v.slice(0,v.lastIndexOf("/")):state.start_folder;
  $("dlg").showModal();browse(start||state.start_folder);
}
$("dlist").onclick=e=>{
  const el=e.target.closest("div");if(!el)return;
  if(el.dataset.d){browse(el.dataset.d);return;}
  if(!el.dataset.f)return;
  $("dlg").close();
  if(pickKind==="subs"){
    const id="path:"+el.dataset.f;
    $("source").insertAdjacentHTML("beforeend",`<option value="${esc(id)}">${esc(el.dataset.f.split("/").pop())}</option>`);
    $("source").value=id;doLook(true);
  }else{$("video").value=el.dataset.f;row=null;doLook(false);}
};
$("dclose").onclick=()=>$("dlg").close();
$("pick").onclick=()=>openPicker("video");$("picksub").onclick=()=>openPicker("subs");
$("video").onchange=()=>{row=null;doLook(false);};
$("lang").onchange=()=>{row=null;doLook(false);};
["source","audio","sung"].forEach(i=>$(i).onchange=()=>doLook(true));
["padding","gap","shift","show","outfolder"].forEach(i=>$(i).oninput=later);
["bitrate","musicfolder","music"].forEach(i=>$(i).onchange=async()=>{
  try{const want=$("music").checked;const s=await api("/api/settings",{settings:settings()});state=s;
    musicBox(s,i==="music"?want:s.settings.add_to_music||want);}catch(e){}});
$("go").onclick=go;
api("/api/state").then(s=>{showState(s);return api("/api/job");}).then(j=>{if(j.state==="running")poll();});
</script></body></html>
"""


def serve(port, settings_path=None, open_browser=True):
    Handler.settings_path = settings_path
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://localhost:%d" % port
    print("Beeline %s is at %s  (Ctrl-C to stop)" % (__version__, url))
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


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
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true", help="do not open the page")
    ap.add_argument("--settings", metavar="FILE", help="use another settings file")
    ap.add_argument("--version", action="version", version=__version__)
    args = ap.parse_args(argv)
    if not args.check:
        try:
            return serve(args.port, args.settings, not args.no_browser)
        except OSError as e:
            print("Beeline could not start on port %d (%s). Is it already running? "
                  "Try --port with another number." % (args.port, e.strerror or e))
            return 1
    if not os.path.isfile(args.check):
        print("No such file: %s" % args.check)
        return 1
    return check(args.check, args.padding, args.min_gap, args.shift,
                 not args.keep_sung, args.language)


if __name__ == "__main__":
    sys.exit(main())
