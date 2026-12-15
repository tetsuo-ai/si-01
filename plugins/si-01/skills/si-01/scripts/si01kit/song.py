"""The song map and the slices.

`si01.py map` writes song/map.json (beats, bars, sections, lines and the start and end of every sung word, on the
clock of song/song.wav) and song/words.txt (every sung word with its time, for the person to check by listening). It
reads what the person has:

  suno        files saved from Suno's tools in one folder: the lyric alignment, the beat and section map, stems
  elevenlabs  ElevenLabs forced alignment of the song (or its vocal stem) against song/lyrics.txt (billed per second)
  whisper     faster-whisper on the CPU, when it is installed, matched to the lyric sheet
  grid        a beat grid from --bpm and --offset, or estimated from the song itself
  manual      a map, a word list (song/words.txt after a fix), an LRC, SRT or VTT file, or JSON from any aligner

With no --from it takes the best of these the folder and the profile allow, and never one that is billed. Parts a
source does not give are kept from the last map of the same song, or filled in: beats estimated from the song,
sections from the tags in the lyric sheet ([Verse 1], [Chorus]). Words are matched to the sheet in order, so the map
carries the sheet's own words; a sheet word with no time of its own is placed between its neighbours and marked.
When no source times any word but the film has a lyric sheet, every sheet word goes in as a guess (marked ? in
song/words.txt), the lines spread over the stretches where the vocal stem is heard (else from the first beat to the
last), so the words layer, the pictures and plan have rows to work with while the person fixes the times by ear.

`si01.py stems` makes the vocal stem the map and the sung shots hear best: with Demucs already installed, a two-stem
split of song/song.wav on the CPU, saved as song/stems/vocals.wav and song/stems/no_vocals.wav (48 kHz stereo WAV,
to the sample as long as the song). Without Demucs it names the other ways: Suno's own stems, then map --from suno.
It never writes over a stem that is there. When it makes no stem (Demucs missing, or failing), it says why in
song/stems/split.json, and where goes on to the map from the full mix. map --from whisper and --from elevenlabs hear
song/stems/vocals.wav when it is there.

Demucs and faster-whisper download their models on their first run. When the model is on this computer already,
they run with nothing reaching the network (Demucs with the Hugging Face hub told to stay offline, faster-whisper
with local files only); when it is not, the command says the first run downloads it.

`si01.py map --pictures` also draws song/map/01.png and on, one picture per sung line, and song/map.html with them
all: the vocal stem's waveform (else the mix's) with a red line where each word starts, labelled with the word and its
time, a guess dashed in brass, a bar for how long each word lasts, the beats and a time ruler. So an agent that can
see pictures, or a person, checks the times by eye: a line sits at the left edge of its word's sound. With a vocal
stem, a word that starts where the stem is silent is named and its label sits in a red box: its time is likely wrong.

`si01.py slice SHOT` cuts the audio a sung or talking shot is made from: the vocal stem (else the mix, and it says
so) from 0.2 s before the shot to 0.2 s after it, on the film's frame grid, and says where the first sung word falls.
With --from FILE (a voice line, say) the slice has the same handles and length, and holds that file instead: silence
until the shot's first frame, then the file from its start, cut where the slice ends. So a talking shot's line plays
where the shot sits, and the slice says where its sound is heard and what of the file did not fit.

Standard library only. The beat estimate reads the song through ffmpeg at 8 kHz, takes the rise in energy of every
10 ms, finds the tempo by autocorrelation between 60 and 200 BPM and the beats by dynamic programming, then fits one
steady grid when the song keeps its tempo. faster-whisper is used only when it is already installed
(SI01_WHISPER_MODEL picks its size, default small; SI01_WHISPER_LANGUAGE its language, default found by itself).
"""

from __future__ import annotations

import array
import bisect
import hashlib
import http.client
import importlib.util
import json
import math
import operator
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
import wave
from difflib import SequenceMatcher
from itertools import accumulate
from pathlib import Path

from . import film, keys, media, profile
from .out import Problem, arg, done, now, pip, r3, read_json, read_text, replace, sha256_files, write_json

SOURCES = ("suno", "elevenlabs", "whisper", "grid", "manual")
HANDLE = 0.2                 # seconds kept before and after a sung or talking shot
SLICE_RATE = 48000
LIP_SYNC_MIN = 5.0           # seconds of audio MiniMax H3 Max Lip Sync needs (manual page 03)
ELEVENLABS_ALIGN = "https://api.elevenlabs.io/v1/forced-alignment"
WORDS_FROM = {"suno": "from Suno's lyric alignment", "elevenlabs": "from ElevenLabs alignment",
              "whisper": "heard by faster-whisper", "manual": "from your file", "grid": "from the last map",
              "sheet": "guessed from the lyric sheet"}
BEATS_FROM = {"suno": "from Suno's beat map", "manual": "from your file", "elevenlabs": "from the last map",
              "whisper": "from the last map", "grid": "from the tempo given", "estimate": "estimated from the song"}
SECTIONS_FROM = {"suno": "Suno's section map", "manual": "your file", "sheet": "the lyric sheet's tags",
                 "grid": "the last map", "elevenlabs": "the last map", "whisper": "the last map"}


# ------------------------------------------------------------------ small helpers: words, times

_EDGE = "\"\u201c\u201d\u201e\u201f\u00ab\u00bb\u2039\u203a()[]{}<>.,;:!?\u00a1\u00bf\u2026\u2014\u2013-_*~/\\|"


def _norm(text: str) -> str:
    """A word reduced for matching: lower case, no accents, letters and digits only."""
    t = unicodedata.normalize("NFKD", str(text).casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "", t)


def _display(token: str) -> str:
    return str(token).strip().strip(_EDGE)


def clock(t: float) -> str:
    """Seconds as m:ss.mmm, the way a player shows them."""
    t = round(max(0.0, float(t)), 3)
    m = int(t // 60)
    return f"{m}:{t - 60 * m:06.3f}"


def parse_clock(text) -> float | None:
    """Seconds from 83.4, 1:23.4, 1:23,400 or 0:01:23.4. None when it is not a time."""
    parts = str(text).strip().replace(",", ".").split(":")
    if not 1 <= len(parts) <= 3:
        return None
    total = 0.0
    for p in parts:
        if not re.fullmatch(r"\d+(?:\.\d+)?", p):
            return None
        total = total * 60 + float(p)
    return total


def _num(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str):
        return parse_clock(v)
    return None


# ------------------------------------------------------------------ the lyric sheet

_BRACKET_LINE = re.compile(r"^\s*\[([^\]]*)\]\s*$")
_TAG_LINE = re.compile(r"^\s*\(?\s*((?:intro|verse|pre-?\s?chorus|chorus|post-?\s?chorus|bridge|outro|hook|refrain|"
                       r"interlude|breakdown|drop|instrumental|solo)(?:\s*\d+)?)\s*\)?\s*:?\s*$", re.I)


def _section_name(tag: str) -> str:
    return " ".join(tag.split(":", 1)[0].split()).lower()


def read_sheet(path) -> dict:
    """The lyric sheet: its sung lines in order, their words, and the section tags between them."""
    p = Path(path)
    lines, tokens, tags = [], [], []
    if not p.is_file():
        return {"lines": lines, "tokens": tokens, "tags": tags}
    for raw in read_text(p).splitlines():  # UTF-8, UTF-16 or Windows-1252, as the person's editor saved it
        s = raw.strip().lstrip("\ufeff")
        if not s:
            continue
        m = _BRACKET_LINE.match(s) or _TAG_LINE.match(s)
        if m:
            tags.append({"name": _section_name(m.group(1)), "first_line": len(lines)})
            continue
        sung = " ".join(re.sub(r"\[[^\]]*\]", " ", s).split())
        words = [(_display(t), _norm(t)) for t in sung.split()]
        words = [(d, n) for d, n in words if n]
        if not words:
            continue
        li = len(lines)
        lines.append({"text": sung, "words": [d for d, _ in words]})
        tokens += [{"line": li, "w": d, "n": n} for d, n in words]
    return {"lines": lines, "tokens": tokens, "tags": tags}


def _sheet_text(sheet: dict) -> str:
    return "\n".join(" ".join(line["words"]) for line in sheet["lines"])


# ------------------------------------------------------------------ reading timing from any JSON

_UNIT = r"(?:_?(?P<unit>s|sec|secs|second|seconds|ms|msec|msecs|millis|millisecond|milliseconds))?"
_KEYS = {
    "start": re.compile(r"^(?:start|begin|from|onset|t0|timestamp|time|ts|t)(?:_?time)?" + _UNIT + r"$"),
    "end": re.compile(r"^(?:end|stop|finish|to|t1)(?:_?time)?" + _UNIT + r"$"),
    "dur": re.compile(r"^(?:duration|dur|length|len)" + _UNIT + r"$"),
}
_TEXT_KEYS = ("punctuated_word", "word", "w", "text", "token", "value", "lyric", "content")
_NAME_KEYS = ("label", "name", "section", "type", "title", "tag", "kind", "part")
_POS_KEYS = ("bar_position", "barposition", "beat_in_bar", "beatinbar", "beat_position", "position", "index_in_bar",
             "pos", "beat", "count")


def _span(item: dict) -> tuple:
    """(start, end, unit) of a timed object, from whatever keys it uses; unit is 's', 'ms' or '' (not said)."""
    found = {}
    for k, v in item.items():
        kk = str(k).replace("-", "_")
        kk = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", kk).lower()
        for part, rx in _KEYS.items():
            m = rx.match(kk)
            if not m or part in found:
                continue
            if isinstance(v, dict):
                a, b, unit = _span(v)
                if a is not None:
                    found.setdefault("start", (a, unit))
                    if b is not None:
                        found.setdefault("end", (b, unit))
                continue
            if isinstance(v, (list, tuple)) and len(v) == 2 and part == "start":
                a, b = _num(v[0]), _num(v[1])
                if a is not None:
                    unit = "ms" if (m.group("unit") or "").startswith("m") else ("s" if m.group("unit") else "")
                    found["start"] = (a, unit)
                    if b is not None:
                        found.setdefault("end", (b, unit))
                continue
            x = _num(v)
            if x is None:
                continue
            u = m.group("unit") or ""
            found[part] = (x, "ms" if u.startswith("m") else ("s" if u else ""))
    if "start" not in found:
        return None, None, ""
    start, unit = found["start"]
    end = None
    if "end" in found:
        end = found["end"][0] * (1000.0 if found["end"][1] == "s" and unit == "ms" else 1.0)
    elif "dur" in found:
        d, du = found["dur"]
        end = start + d * (1000.0 if du == "s" and unit == "ms" else 1.0)
    return start, end, unit


def _text_of(item: dict) -> str:
    for k in _TEXT_KEYS:
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            return v
    return ""


def _name_of(item: dict) -> str:
    for k in _NAME_KEYS:
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            return v
    return ""


def _timed_groups(obj) -> list:
    """Every list of objects in a JSON tree, grouped by the key path that leads to it, in document order."""
    groups, order = {}, []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, (dict, list)):
                    walk(v, path + (str(k).lower(),))
        elif isinstance(node, list):
            dicts = [x for x in node if isinstance(x, dict)]
            if dicts:
                if path not in groups:
                    groups[path] = []
                    order.append(path)
                groups[path].extend(dicts)
                for x in dicts:
                    for k, v in x.items():
                        if isinstance(v, (dict, list)):
                            walk(v, path + (str(k).lower(),))
            else:
                for x in node:
                    if isinstance(x, list):
                        walk(x, path)

    walk(obj, ())
    return [(p, groups[p]) for p in order]


def _number_lists(obj, path=()) -> list:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += _number_lists(v, path + (str(k).lower(),))
    elif isinstance(obj, list):
        nums = [_num(x) for x in obj if not isinstance(x, (dict, list))]
        if len(obj) >= 2 and len(nums) == len(obj) and all(n is not None for n in nums):
            out.append((path, nums))
        else:
            for x in obj:
                if isinstance(x, (dict, list)):
                    out += _number_lists(x, path)
    return out


def _scalars(obj, depth=0) -> list:
    """(key, value) for every scalar in the tree, shallow ones first."""
    out = []
    if depth > 6:
        return out
    if isinstance(obj, dict):
        nested = []
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                nested.append(v)
            else:
                out.append((str(k).lower(), v))
        for v in nested:
            out += _scalars(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:50]:
            if isinstance(v, (dict, list)):
                out += _scalars(v, depth + 1)
    return out


def _pieces(raw: str) -> tuple:
    """A timed text as Suno's alignment writes it ('[Verse 1]\\nhello'): its words, tags, and line breaks."""
    tags = [_section_name(t) for t in re.findall(r"\[([^\]]*)\]", raw)]
    text = re.sub(r"\[[^\]]*\]", " ", raw)
    parts = text.split("\n")
    toks = []
    for i, part in enumerate(parts):
        for k, tok in enumerate(part.split()):
            if _norm(tok):
                toks.append([tok, i > 0 and k == 0])
    ends_line = bool(parts) and len(parts) > 1 and not parts[-1].strip()
    return toks, tags, ends_line


def read_timing(obj, duration: float) -> dict:
    """Words, lines, beats, downbeats, sections, tempo, beats per bar and key from JSON of any word or beat timing.

    It accepts the shapes aligners and music tools write: words with start and end in seconds or milliseconds under
    any common key, nested word lists inside segments, beats as numbers or objects with a bar position, sections with
    a label and a start (and an end or a duration).
    """
    res = {"words": [], "beats": [], "downbeats": [], "sections": [], "bpm": None, "per_bar": None, "key": None,
           "tags": [], "lyrics": None}
    word_pick, line_pick = None, None
    for path, items in _timed_groups(obj):
        leaf = path[-1] if path else ""
        if any(w in leaf for w in ("char", "phoneme", "letter", "syllable")):
            continue
        spans = [(it, _span(it)) for it in items]
        timed = [(it, sp) for it, sp in spans if sp[0] is not None]
        if not timed or len(timed) < len(items) / 2:
            continue
        units = {sp[2] for _, sp in timed}
        biggest = max(sp[0] for _, sp in timed)
        scale = 0.001 if ("ms" in units or (units == {""} and duration > 0 and biggest > 2 * duration + 5)) else 1.0
        named = sum(1 for it, _ in timed if _name_of(it)) >= 0.8 * len(timed)
        texts = [_text_of(it) for it, _ in timed]
        if any(w in leaf for w in ("section", "structure", "part")) and named:
            secs = []
            for it, (a, b, _) in timed:
                secs.append({"name": _section_name(_name_of(it)), "start": a * scale,
                             "end": None if b is None else b * scale})
            res["sections"] = secs
            continue
        if "downbeat" in leaf or leaf in ("bars", "bar_starts"):
            res["downbeats"] = res["downbeats"] or sorted(a * scale for _, (a, _, _) in timed)
            continue
        if "beat" in leaf or (not any(texts) and any(k in it for it, _ in timed for k in _POS_KEYS + ("downbeat",))):
            if res["beats"] and "beat" not in leaf:
                continue
            beats = sorted(((a * scale, it) for it, (a, _, _) in timed), key=lambda b: b[0])
            res["beats"] = [t for t, _ in beats]
            flags = [it.get("downbeat", it.get("is_downbeat")) for _, it in beats]
            if sum(1 for f in flags if isinstance(f, bool)) >= len(flags) / 2:
                res["downbeats"] = [t for (t, _), f in zip(beats, flags) if f is True]
            else:
                for k in _POS_KEYS:
                    pos = [it.get(k) for _, it in beats]
                    if sum(1 for p in pos if isinstance(p, int) and not isinstance(p, bool)) >= len(pos) * 0.8:
                        first = min(p for p in pos if isinstance(p, int))
                        res["downbeats"] = [t for (t, _), p in zip(beats, pos) if p == first]
                        res["per_bar"] = res["per_bar"] or (max(p for p in pos if isinstance(p, int)) - first + 1)
                        break
            continue
        if sum(1 for t in texts if t) < 0.8 * len(timed):
            continue
        mean_tokens = statistics.mean(len(t.split()) for t in texts if t)
        rank = (2 if "word" in leaf else 1 if mean_tokens <= 1.6 else 0, len(timed))
        if rank[0] == 0:
            if line_pick is None or len(timed) > len(line_pick[1]):
                line_pick = (scale, timed)
        elif word_pick is None or rank > word_pick[0]:
            word_pick = (rank, scale, timed)
    if word_pick:
        _, scale, timed = word_pick
        res["words"], res["tags"] = _heard(timed, scale)
    elif line_pick:
        scale, timed = line_pick
        for it, (a, b, _) in sorted(timed, key=lambda x: x[1][0]):
            a = a * scale
            b = (b * scale) if b is not None else a + 0.5 * len(_text_of(it).split()) + 0.4
            res["words"] += _spread(_text_of(it), a, max(a, b))
    for path, nums in _number_lists(obj):
        leaf = path[-1] if path else ""
        scale = 0.001 if ("ms" in leaf or (duration > 0 and max(nums) > 2 * duration + 5)) else 1.0
        if "downbeat" in leaf or leaf in ("bars", "bar_starts", "bar_times"):
            res["downbeats"] = sorted(x * scale for x in nums)
        elif "beat" in leaf and not res["beats"]:
            res["beats"] = sorted(x * scale for x in nums)
    for k, v in _scalars(obj):
        if res["bpm"] is None and k in ("bpm", "tempo", "beats_per_minute", "tempo_bpm") and _num(v):
            if 30 <= _num(v) <= 300:
                res["bpm"] = _num(v)
        elif res["per_bar"] is None and k in ("time_signature", "timesignature", "time_sig", "beats_per_bar"):
            m = re.match(r"^\s*(\d+)", str(v))
            if m and 1 < int(m.group(1)) <= 12:
                res["per_bar"] = int(m.group(1))
        elif res["key"] is None and k in ("key", "key_name", "musical_key", "scale") and isinstance(v, str):
            if re.fullmatch(r"\s*[A-Ga-g][#b\u266f\u266d]?\s*(major|minor|maj|min|m)?\s*", v):
                res["key"] = " ".join(v.split())
        elif res["lyrics"] is None and k == "lyrics" and isinstance(v, str) and v.count("\n") >= 1:
            res["lyrics"] = v
    if res["key"] is None:
        for k, v in _scalars(obj):
            if k in ("tonic", "root") and isinstance(v, str) and re.fullmatch(r"[A-Ga-g][#b]?", v.strip()):
                mode = next((str(x) for kk, x in _scalars(obj) if kk in ("mode", "quality")), "")
                res["key"] = f"{v.strip()} {mode}".strip()
                break
    return res


def _raw_text(item: dict) -> str:
    for k in _TEXT_KEYS:
        v = item.get(k)
        if isinstance(v, str):
            return v
    return ""


def _join_pieces(rows: list, scale: float):
    """Suno's lyric alignment cuts words into pieces and keeps the spaces and line breaks inside them ('Tra',
    'ining', ' complete', '\\nI', 's'). When some texts hold spaces and others carry on the word before them, the
    pieces are joined into whole words: a word starts after a space or a line break and runs from the start of the
    piece holding its first letter to the end of the piece holding its last. None when each item is a word."""
    texts = [_raw_text(it) for it, _ in rows]
    spaced = sum(1 for t in texts if re.search(r"\s", t))
    glued = sum(1 for k in range(1, len(texts)) if texts[k][:1].isalnum() and not re.search(r"\s", texts[k])
                and not texts[k - 1][-1:].isspace())
    if len(texts) < 2 or spaced < 0.2 * len(texts) or not glued:
        return None
    text, owner = "", []
    for k, t in enumerate(texts):
        text += t
        owner += [k] * len(t)
    tags = [(_section_name(m.group(1)), rows[owner[m.start()]][1][0] * scale)
            for m in re.finditer(r"\[([^\]]*)\]", text)]
    plain = re.sub(r"\[[^\]]*\]", lambda m: " " * len(m.group()), text)
    words, after = [], 0
    for m in re.finditer(r"\S+", plain):
        marks = [i for i in range(m.start(), m.end()) if plain[i].isalnum()]
        if not marks:
            continue
        first, last = owner[marks[0]], owner[marks[-1]]
        a = rows[first][1][0] * scale
        b = rows[last][1][1]
        b = a if b is None else max(a, b * scale)
        guess = any(rows[k][0].get("success") is False or rows[k][0].get("guess") is True
                    for k in range(first, last + 1))
        words.append({"w": m.group(), "start": a, "end": b, "guess": guess,
                      "nl": bool(words) and "\n" in plain[after:m.start()]})
        after = m.end()
    return words, tags


def _heard(timed: list, scale: float) -> tuple:
    """Timed word objects as heard words; Suno's tags and line breaks inside the text are read as well, and Suno's
    word pieces are joined into whole words."""
    words, tags = [], []
    rows = sorted(timed, key=lambda x: x[1][0])
    joined = _join_pieces(rows, scale)
    if joined is not None:
        return joined
    line_key = next((k for k in ("line", "line_index", "line_idx") if all(isinstance(it.get(k), int) for it, _ in rows)), None)
    pending_break, last_line = False, None
    for it, (a, b, _) in rows:
        a = a * scale
        b = a if b is None else max(a, b * scale)
        toks, found_tags, ends_line = _pieces(_text_of(it))
        for t in found_tags:
            tags.append((t, a))
        guess = it.get("success") is False or it.get("guess") is True
        if not toks:
            pending_break = pending_break or ends_line or bool(found_tags)
            continue
        step = (b - a) / len(toks)
        for k, (tok, nl) in enumerate(toks):
            brk = nl or (k == 0 and (pending_break or bool(found_tags)))
            if line_key is not None and k == 0:
                brk = it[line_key] != last_line and last_line is not None
            words.append({"w": tok, "start": a + k * step, "end": a + (k + 1) * step, "guess": guess, "nl": brk})
        pending_break = ends_line
        if line_key is not None:
            last_line = it[line_key]
    return words, tags


def _spread(text: str, start: float, end: float, guess: bool = True) -> list:
    """The words of one timed line spread over its span by their length (a guess, marked as one)."""
    toks = [t for t in text.split() if _norm(t)]
    if not toks:
        return []
    weights = [max(1, len(_norm(t))) for t in toks]
    total, t, out = sum(weights), start, []
    for k, (tok, w) in enumerate(zip(toks, weights)):
        d = (end - start) * w / total
        out.append({"w": tok, "start": t, "end": t + d, "guess": guess, "nl": k == 0})
        t += d
    return out


# ------------------------------------------------------------------ other files a person brings

def _word_list(text: str) -> list:
    """song/words.txt or any 'time  word' list: one word per line, # for comments, a trailing ? for a guess."""
    words = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        guess = len(parts) >= 3 and parts[-1] == "?"
        if guess:
            parts = parts[:-1]
        if len(parts) < 2:
            continue
        field, word = parts[0], " ".join(parts[1:])
        start = end = None
        if "-" in field[1:]:
            a, b = field.split("-", 1)
            start, end = parse_clock(a), parse_clock(b)
        else:
            start = parse_clock(field)
        if start is None or not _norm(word):
            continue
        words.append({"w": word, "start": start, "end": end, "guess": guess, "nl": False})
    words.sort(key=lambda w: w["start"])
    return words


def _lrc(text: str, duration: float) -> list:
    """Words from an LRC file: word times when it has them (<mm:ss.xx>), else each line's words spread over it."""
    offset, rows = 0.0, []
    stamp = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
    for raw in text.splitlines():
        m = re.match(r"^\s*\[offset:\s*([+-]?\d+)\s*\]", raw, re.I)
        if m:
            offset = int(m.group(1)) / 1000.0
            continue
        times = [int(a) * 60 + float(b.replace(":", ".")) for a, b in stamp.findall(raw)]
        if not times:
            continue
        body = stamp.sub("", raw).strip()
        for t in times:
            rows.append((t, body))
    rows.sort(key=lambda r: r[0])
    words = []
    for i, (t, body) in enumerate(rows):
        t = max(0.0, t - offset)
        if not _norm(body):
            continue
        nxt = rows[i + 1][0] - offset if i + 1 < len(rows) else duration
        inner = re.findall(r"<(\d+):(\d+(?:\.\d+)?)>\s*([^<]*)", body)
        if inner:
            stamps = [(int(a) * 60 + float(b) - offset, w.strip()) for a, b, w in inner if _norm(w)]
            for k, (ws, w) in enumerate(stamps):
                we = stamps[k + 1][0] if k + 1 < len(stamps) else min(nxt, ws + 0.6)
                words.append({"w": w, "start": ws, "end": max(ws, we), "guess": False, "nl": k == 0})
            continue
        n = len(body.split())
        end = min(nxt, t + max(1.0, 0.45 * n + 0.4))
        words += _spread(body, t, max(t, end))
    return words


def _captions(text: str) -> list:
    """Words from SRT or VTT captions: each cue's words spread over the cue (a guess, marked as one)."""
    words = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        rows = [r for r in block.split("\n") if r.strip()]
        for i, row in enumerate(rows):
            m = re.match(r"^\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", row)
            if not m:
                continue
            a, b = parse_clock(m.group(1)), parse_clock(m.group(2))
            body = re.sub(r"<[^>]+>|\{[^}]+\}", "", " ".join(rows[i + 1:])).strip()
            if a is not None and b is not None and _norm(body):
                words += _spread(body, a, max(a, b))
            break
    return words


def read_file(path: Path, duration: float) -> dict:
    """Any timing file a person brings: JSON, a word list, LRC, SRT or VTT."""
    text = read_text(path)
    ext = path.suffix.lower()
    if ext == ".json" or (ext not in (".lrc", ".srt", ".vtt", ".txt") and text.lstrip()[:1] in ("{", "[")):
        try:
            return read_timing(json.loads(text), duration)
        except json.JSONDecodeError as exc:
            raise Problem(f"{path.name} is not valid JSON (line {exc.lineno}): {exc.msg}.")
    empty = {"words": [], "beats": [], "downbeats": [], "sections": [], "bpm": None, "per_bar": None, "key": None,
             "tags": [], "lyrics": None}
    if ext in (".srt", ".vtt") or "-->" in text:
        return dict(empty, words=_captions(text))
    if ext == ".lrc" or re.search(r"^\s*\[\d+:\d", text, re.M):
        return dict(empty, words=_lrc(text, duration))
    words = _word_list(text)
    for w in words:
        w["end_given"] = w["end"] is not None
    return dict(empty, words=words)


# ------------------------------------------------------------------ Suno's files

_STEMS = [
    ("backing-vocals", r"backing ?vocals?|backing|bgv"),
    ("instrumental", r"instrumental|inst|karaoke|accompaniment|no ?vocals?|minus ?one"),
    ("vocals", r"vocals?|vox|acapella|a ?cappella|voice"),
    ("drums", r"drums?"), ("bass", r"bass"), ("guitar", r"guitars?"), ("keyboard", r"keyboards?|keys|piano"),
    ("percussion", r"percussion|perc"), ("strings", r"strings?"), ("synth", r"synths?"),
    ("fx", r"fx|sfx|effects"), ("brass", r"brass"), ("woodwinds", r"woodwinds?"), ("other", r"other"),
]


def stem_name(path: Path, title: str = "") -> str | None:
    """Which stem a file is, from its name (the song's own title words are ignored), or None."""
    words = [w for w in re.split(r"[^a-z0-9]+", Path(path).stem.lower()) if w]
    drop = {w for w in re.split(r"[^a-z0-9]+", title.lower()) if w}
    rest = " ".join(w for w in words if w not in drop)
    for name, rx in _STEMS:
        if re.search(r"\b(?:%s)\b" % rx, rest):
            return name
    return None


def _suno_files(d: Path, title: str, duration: float) -> dict:
    """What a folder of files saved from Suno holds: timing from its JSON files, stems from its audio files."""
    got = {"words": [], "beats": [], "downbeats": [], "sections": [], "bpm": None, "per_bar": None, "key": None,
           "tags": [], "lyrics": None, "stems": [], "read": [], "skipped": []}
    for p in sorted(d.iterdir()):
        if not p.is_file() or p.name.startswith("."):  # ._NAME: what macOS writes beside a file on exFAT and network drives
            continue
        ext = p.suffix.lower()
        if ext == ".json":
            try:
                t = read_timing(json.loads(read_text(p)), duration)
            except json.JSONDecodeError:
                got["skipped"].append(p.name)
                continue
            useful = False
            for part in ("words", "beats", "sections"):
                if t[part] and not got[part]:
                    got[part] = t[part]
                    useful = True
                    if part == "words":
                        got["tags"] = t["tags"]
                    if part == "beats":
                        got["downbeats"] = t["downbeats"]
            for part in ("bpm", "per_bar", "key", "lyrics"):
                if t[part] and not got[part]:
                    got[part] = t[part]
            (got["read"] if useful else got["skipped"]).append(p.name)
        elif ext in media.AUDIO_EXT:
            name = stem_name(p, title)
            if name:
                got["stems"].append((name, p))
    return got


def _suno_folder(folder: Path, given) -> Path | None:
    if given:
        d = Path(given).expanduser()
        if not d.is_absolute() and (folder / d).is_dir():
            d = folder / d
        if not d.is_dir():
            raise Problem(f"{d} is not a folder. Give the folder that holds Suno's files with --dir DIR.")
        return d.resolve()
    d = folder / "song" / "suno"
    return d if d.is_dir() and any(d.iterdir()) else None


def _decode_stems(stems: list, folder: Path, duration: float) -> tuple:
    out_dir = folder / "song" / "stems"
    out_dir.mkdir(parents=True, exist_ok=True)
    names, notes, files, used = [], [], [], {}
    for name, src in stems:
        used[name] = used.get(name, 0) + 1
        target = out_dir / (f"{name}.wav" if used[name] == 1 else f"{name}-{used[name]}.wav")
        media.ffmpeg(["-i", str(src), "-map", "a:0", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le"]
                     + media.strip_meta() + [str(target)], what=f"decoding the stem {src.name}")
        length = media.info(target)["duration"]
        if abs(length - duration) > 0.25:
            notes.append(f"The stem {target.name} runs {length:.2f} s and the song {duration:.2f} s, so it may be "
                         "from another version of the song.")
        names.append(target.stem)
        files.append(target)
    return names, notes, files


def stem_file(folder: Path, name: str) -> Path | None:
    """song/stems/NAME.* (a .wav first), or None."""
    d = Path(folder) / "song" / "stems"
    if not d.is_dir():
        return None
    aliases = {"vocal": "vocals", "voice": "vocals", "vox": "vocals", "inst": "instrumental"}
    name = aliases.get(name, name)
    hits = [p for p in d.iterdir() if p.is_file() and not p.name.startswith(".")
            and p.suffix.lower() in media.AUDIO_EXT and p.stem.lower() == name]
    hits.sort(key=lambda p: (p.suffix.lower() != ".wav", p.name))
    return hits[0] if hits else None


# ------------------------------------------------------------------ ElevenLabs forced alignment

def _elevenlabs_body(audio: Path, text: str, boundary: str | None = None) -> tuple:
    """The multipart form ElevenLabs forced alignment takes: the audio as `file`, the lyric text as `text`."""
    boundary = boundary or "si01-" + uuid.uuid4().hex
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"text\"\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n\r\n").encode()
    filehead = (f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"song.wav\"\r\n"
                "Content-Type: audio/wav\r\n\r\n").encode()
    body = head + text.encode("utf-8") + filehead + Path(audio).read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def _error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        data = json.loads(exc.read().decode("utf-8", "replace") or "{}")
    except (ValueError, OSError):
        return exc.reason or "no detail"
    detail = data.get("detail", data) if isinstance(data, dict) else data
    if isinstance(detail, dict):
        return str(detail.get("message") or detail.get("status") or detail)[:300]
    if isinstance(detail, list) and detail and isinstance(detail[0], dict):
        return str(detail[0].get("msg") or detail[0])[:300]
    return str(detail)[:300]


def _elevenlabs_request(audio: Path, text: str, timeout: float = 600.0) -> dict:
    """The one network call in this module: ElevenLabs forced alignment of the audio against the lyric text."""
    key = keys.need("ELEVENLABS_API_KEY", "Word timing from ElevenLabs")
    body, ctype = _elevenlabs_body(audio, text)
    for attempt in range(4):
        req = urllib.request.Request(ELEVENLABS_ALIGN, data=body, method="POST",
                                     headers={"xi-api-key": key, "Content-Type": ctype, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = _error_detail(exc)
            if exc.code == 429 and attempt < 3:
                wait = _num(exc.headers.get("Retry-After")) if exc.headers else None
                time.sleep(min(60.0, wait or 5.0 * 2 ** attempt))
                continue
            if "quota" in (detail or "").lower() or "credit" in (detail or "").lower():
                raise Problem(f"ElevenLabs refused: the account has too few credits for this alignment ({detail}). "
                              "Add credits there, or map the song another way: si01.py map --from suno, whisper or grid.")
            if exc.code in (401, 403):
                raise Problem(f"ElevenLabs refused the key ({exc.code}: {detail}). Store a working one with: "
                              "si01.py key set ELEVENLABS_API_KEY")
            if exc.code == 429:
                raise Problem("ElevenLabs is busy (HTTP 429) after four tries. Wait a minute, then run the map again.")
            raise Problem(f"ElevenLabs answered {exc.code}: {detail}")
        except urllib.error.URLError as exc:
            reason = str(getattr(exc, "reason", exc))
            hint = (" On a Mac with Python from python.org, run Install Certificates.command once."
                    if "CERTIFICATE" in reason.upper() else "")
            raise Problem(f"Could not reach ElevenLabs: {reason}.{hint}")
        except (TimeoutError, OSError, http.client.HTTPException) as exc:
            raise Problem(f"The request to ElevenLabs failed ({exc}). Try again.")
        except ValueError:
            raise Problem("ElevenLabs answered with something that is not JSON. Try again in a minute.")
    raise Problem("ElevenLabs is busy (HTTP 429) after four tries. Wait a minute, then run the map again.")


def elevenlabs_words(resp) -> list:
    """The words of an ElevenLabs forced-alignment answer ({"words": [{"text", "start", "end", "loss"}]})."""
    if not isinstance(resp, dict) or not isinstance(resp.get("words"), list):
        raise Problem("The ElevenLabs answer holds no word list, so nothing was timed. Run the map again; if it "
                      "happens twice, use another source (--from grid for the beat alone).")
    out = []
    for w in resp["words"]:
        if not isinstance(w, dict) or w.get("type") in ("spacing", "audio_event"):
            continue
        text, a, b = str(w.get("text") or "").strip(), _num(w.get("start")), _num(w.get("end"))
        if not _norm(text) or a is None:
            continue
        out.append({"w": text, "start": a, "end": max(a, b if b is not None else a), "guess": False, "nl": False})
    return sorted(out, key=lambda x: x["start"])


# ------------------------------------------------------------------ faster-whisper (only when installed)

def whisper_ready() -> bool:
    if "faster_whisper" in sys.modules:
        return True
    try:
        return importlib.util.find_spec("faster_whisper") is not None
    except (ImportError, ValueError):
        return False


NET_WORDS = re.compile(r"URLError|urlopen|HTTP ?Error|getaddrinfo|Name or service|Temporary failure in name|"
                       r"Connection ?(refused|reset|aborted|Error)|timed out|ProxyError|MaxRetry|Max retries|"
                       r"LocalEntryNotFound|OfflineModeIsEnabled|internet connection|Network is unreachable|"
                       r"No route to host|cannot find the requested files|snapshot folder", re.I)
CERT_WORDS = re.compile(r"CERTIFICATE_VERIFY_FAILED|certificate verify failed", re.I)
NO_CERTS = ("this Python has no root certificates to check the download with. With Python from python.org, run "
            "Install Certificates.command once (in its folder under Applications)")


def _no_download(tool: str, text: str, again: str) -> str:
    """The sentence for a model the tool could not download, or '' when text says something else went wrong."""
    if CERT_WORDS.search(text):
        return f"{tool} could not download its model: {NO_CERTS}, then {again}."
    if NET_WORDS.search(text):
        return (f"{tool} could not download its model: its first run fetches it from the internet once, and this "
                f"computer did not reach it. Connect, then {again}.")
    return ""


def _whisper_model():
    """faster-whisper's model, from this computer when it is there already (nothing reaches the network), else
    downloaded from Hugging Face on this first run, which is said. Returns (model, downloaded)."""
    from faster_whisper import WhisperModel  # optional: used only when the person installed it
    name = os.environ.get("SI01_WHISPER_MODEL") or "small"
    try:
        return WhisperModel(name, device="cpu", compute_type="int8", local_files_only=True), False
    except TypeError:  # a faster-whisper too old to be told: it looks for its model itself
        return WhisperModel(name, device="cpu", compute_type="int8"), False
    except Exception as exc:  # noqa: BLE001 - not on this computer yet, or another failure
        missing = isinstance(exc, FileNotFoundError) or re.search(r"cache|snapshot|local_files_only|not found|offline",
                                                                   str(exc), re.I)
        if not missing:  # the model is here and failed for another reason: trying the Hub would not help
            raise
        if sys.stderr.isatty():
            sys.stderr.write(f"faster-whisper's {name} model is not on this computer yet, so this first run "
                             "downloads it from Hugging Face (once)...\n")
            sys.stderr.flush()
        return WhisperModel(name, device="cpu", compute_type="int8"), True


def _whisper_words(audio: Path, said: list | None = None, hear: bool = False) -> list:
    """The words faster-whisper hears in the audio. A sentence goes into said when its model was downloaded. hear:
    for si01.py hear, whose failures name that command and not the map's sources."""
    try:
        model, downloaded = _whisper_model()
        if downloaded and said is not None:
            said.append("faster-whisper downloaded its model from Hugging Face on this first run; it is on this "
                        "computer now, so the next map needs no network.")
        segments, _ = model.transcribe(str(audio), language=os.environ.get("SI01_WHISPER_LANGUAGE") or None,
                                       word_timestamps=True, condition_on_previous_text=False, vad_filter=False)
        out = []
        for seg in segments:
            for w in getattr(seg, "words", None) or []:
                text = (getattr(w, "word", "") or "").strip()
                a, b = getattr(w, "start", None), getattr(w, "end", None)
                if _norm(text) and a is not None:
                    out.append({"w": text, "start": float(a), "end": float(max(a, b if b is not None else a)),
                                "guess": False, "nl": False})
    except Problem:
        raise
    except Exception as exc:  # noqa: BLE001 - a third-party failure becomes a plain message
        why = _no_download("faster-whisper", f"{type(exc).__name__} {exc}", "run hear again" if hear else "run the map again")
        if why:
            raise Problem(f"{why} Or give the lyric sheet." if hear else f"{why} Or use another source (--from grid for "
                          "the beat alone).")
        said = " ".join(str(exc).split())[:300].rstrip(". ") or type(exc).__name__
        if hear:
            raise Problem(f"faster-whisper failed: {said}. Check that {audio.name} plays and is yours to read, then run "
                          "si01.py hear again; or give the lyric sheet.")
        raise Problem(f"faster-whisper failed: {said}. Run the map again; if it fails twice, use another source "
                      "(--from grid for the beat alone).")
    return sorted(out, key=lambda x: x["start"])


# ------------------------------------------------------------------ the vocal stem, with Demucs (only when installed)

STEMS = ("vocals", "no_vocals")  # what a two-stem split writes: the vocal, and everything else


def demucs_ready() -> bool:
    if "demucs" in sys.modules:
        return True
    try:
        return importlib.util.find_spec("demucs") is not None
    except (ImportError, ValueError):
        return False


DEMUCS_MODEL = "htdemucs"  # the model Demucs splits with when none is named
OFFLINE = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1",
           "HF_HUB_DISABLE_TELEMETRY": "1"}


def _cache_home() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")


def _demucs_signatures() -> list:
    """The signatures of the models in Demucs's default bag, from the yaml file in its own package."""
    try:
        spec = importlib.util.find_spec("demucs")
        roots = list(spec.submodule_search_locations or []) if spec else []
    except (ImportError, ValueError):
        roots = []
    for root in roots:
        try:
            text = (Path(root) / "remote" / f"{DEMUCS_MODEL}.yaml").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        sigs = re.findall(r"\b[0-9a-f]{8}\b", text)
        if sigs:
            return list(dict.fromkeys(sigs))
    return ["955717e8"]


def _demucs_cached() -> bool:
    """Demucs's default model is on this computer already: in the Hugging Face cache, where Demucs 4.1 looks first
    (models--adefossez--HTDemucs, its bag's yaml and every model's safetensors), or in PyTorch's hub cache, where
    earlier versions keep it (SIG-*.th)."""
    sigs = _demucs_signatures()
    hub = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    hub = Path(hub) if hub else Path(os.environ.get("HF_HOME") or _cache_home() / "huggingface") / "hub"
    snaps = hub / "models--adefossez--HTDemucs" / "snapshots"
    try:
        for snap in (snaps.iterdir() if snaps.is_dir() else []):
            if (snap / f"{DEMUCS_MODEL}.yaml").is_file() and all((snap / f"{s}.safetensors").is_file() for s in sigs):
                return True
    except OSError:
        pass
    torch_home = Path(os.environ.get("TORCH_HOME") or _cache_home() / "torch")
    checkpoints = torch_home / "hub" / "checkpoints"
    try:
        return checkpoints.is_dir() and all(any(checkpoints.glob(f"{s}-*.th")) for s in sigs)
    except OSError:
        return False


def _plain_failure(stderr: bytes, code: int) -> Problem:
    """Demucs's error output as plain sentences: Python's traceback (each File "..." line and the code under it) and
    the progress bars are left out, and a model it could not download is said as that."""
    lines = (stderr or b"").decode("utf-8", "replace").replace("\r", "\n").splitlines()
    plain, frame = [], False
    for x in lines:
        s = x.strip()
        if frame or s.startswith('File "'):
            frame = s.startswith('File "')
            continue
        if s and "%|" not in s and not s.startswith(("Traceback", "^", "~", "During handling", "The above exception")):
            plain.append(s)
    why = _no_download("Demucs", "\n".join(plain[-4:]), "run si01.py stems again")
    if why:
        return Problem(why)
    last = plain[-1] if plain else f"exit code {code}"
    return Problem(f"Demucs failed: {last[:300].rstrip('. ')}.")


def _demucs(song: Path, out_dir: Path) -> None:
    """Demucs's own command on the CPU: a two-stem split of the song (the vocal, and the rest) into out_dir. It runs
    in this same Python, from out_dir, so nothing in the film folder or the current folder is read as code. With its
    model on this computer already, it runs with the Hugging Face hub told to stay offline, so nothing reaches the
    network; without it, its first run downloads the model, which is said first."""
    cmd = [sys.executable] + (["-I"] if sys.flags.isolated else []) + [
        "-m", "demucs", "--two-stems=vocals", "-d", "cpu", "-o", str(out_dir), str(song)]
    cached = _demucs_cached()
    env = dict(os.environ, **OFFLINE) if cached else dict(os.environ)
    if not cached and sys.stderr.isatty():
        sys.stderr.write("Demucs's model is not on this computer yet, so this first split downloads it from the "
                         "internet (once)...\n")
        sys.stderr.flush()
    try:
        res = subprocess.run(cmd, cwd=str(out_dir), capture_output=True, env=env)
    except OSError as exc:
        raise Problem(f"Demucs could not start: {exc}.")
    if res.returncode != 0:
        raise _plain_failure(res.stderr, res.returncode)


def cmd_stems(args) -> dict:
    """The vocal stem. With Demucs installed, a two-stem split of song/song.wav on the CPU, saved as 48 kHz stereo
    WAV exactly as long as the song: song/stems/vocals.wav and song/stems/no_vocals.wav. Without it, the other ways."""
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    song = folder / data["song"]["file"]
    if not song.exists():
        raise Problem(f"The song {song} is missing. Start the film from the song file: si01.py start TITLE --song FILE")
    out_dir = folder / "song" / "stems"
    there = [film.rel(folder, p) for p in [out_dir / f"{n}.wav" for n in STEMS] if p.exists()]
    vocal = stem_file(folder, "vocals")
    if vocal is not None and film.rel(folder, vocal) not in there:
        there.insert(0, film.rel(folder, vocal))
    if there:
        raise Problem(f"{' and '.join(there)} {'is' if len(there) == 1 else 'are'} there already, so nothing was "
                      f"split. To split the song again with Demucs, move {'it' if len(there) == 1 else 'them'} to "
                      "set-aside/ first.")
    map_path = folder / (data["song"].get("map") or "song/map.json")
    film_arg = arg(folder)
    record = out_dir / SPLIT_RECORD
    if not demucs_ready():
        line = ("Demucs is not installed here, so the kit cannot split the song on this computer. Other ways to the "
                "vocal stem: a song made on Suno has its own stems, through Suno's tools (Pro and Premier split a song "
                "into vocals and instrumental); save them in song/suno/ and run si01.py map --from suno, which decodes "
                "them into song/stems/. A vocal stem from anywhere else works too, saved as song/stems/vocals.wav "
                f"(48 kHz stereo WAV, as long as the song). To split it here, install Demucs ({pip('demucs')}, with "
                "PyTorch from its CPU-only index, https://download.pytorch.org/whl/cpu) and run si01.py stems again. "
                "Without a stem, the map hears the full mix, and the slices for sung shots are cut from it.")
        _note_split(folder, record, False, "Demucs is not installed here")
        return done({"made": False, "demucs": False, "stems": [], "record": film.rel(folder, record)}, line,
                    f"si01.py map --film {film_arg}", [record])
    duration = float(data["song"].get("duration") or 0.0) or media.info(song)["duration"]
    total = _wav_samples(song)
    if sys.stderr.isatty():
        sys.stderr.write(f"Splitting the song ({duration:.0f} s) with Demucs on the CPU...\n")
        sys.stderr.flush()
    out_dir.mkdir(parents=True, exist_ok=True)
    had_model = _demucs_cached()
    began = time.time()
    made = []
    with tempfile.TemporaryDirectory(prefix=".si01-split-", dir=str(out_dir), ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        try:
            _demucs(song.resolve(), work)
        except Problem as exc:  # recorded, so where goes on to the map from the full mix instead of naming stems again
            _note_split(folder, record, True, str(exc))
            raise Problem(f"{exc} The film goes on without a vocal stem: the map hears the full mix, and where names "
                          f"it next: si01.py map --film {film_arg}")
        took = time.time() - began
        found = {}
        for name in STEMS:
            hits = sorted(p for p in work.rglob(f"{name}.*") if p.is_file() and p.suffix.lower() in media.AUDIO_EXT)
            if not hits:
                raise Problem(f"Demucs ran but wrote no {name} file, so nothing was saved. Run si01.py stems again; if "
                              "it happens twice, save a vocal stem made another way as song/stems/vocals.wav.")
            found[name] = hits[0]
        ready = []
        for name, src in found.items():  # both are saved, or neither
            part = work / f"{name}.48k.wav"
            media.ffmpeg(["-i", str(src), "-map", "a:0", "-af",
                          f"aresample={SLICE_RATE},asetpts=N/SR/TB,atrim=end_sample={total},apad=whole_len={total}",
                          "-ac", "2", "-ar", str(SLICE_RATE), "-c:a", "pcm_s16le"] + media.strip_meta() + [str(part)],
                         what=f"saving the {name} stem")
            if _wav_samples(part) != total:
                raise Problem(f"The {name} stem came out {_wav_samples(part)} samples long instead of the song's "
                              f"{total}. Run si01.py stems again.")
            ready.append((part, out_dir / f"{name}.wav"))
        for part, target in ready:
            replace(part, target)
            made.append(target)
    record.unlink(missing_ok=True)  # the stem is here now: an earlier attempt's record says nothing any more
    x = media.pcm(out_dir / "vocals.wav", rate=8000)
    flags = _loud(x, 400)  # 50 ms steps
    heard = round(sum(flags) / len(flags), 3) if flags else 0.0
    line = [f"Demucs split the song on the CPU in {took:.0f} s. Saved song/stems/vocals.wav (the vocal) and "
            "song/stems/no_vocals.wav (everything else), each 48 kHz stereo WAV as long as the song.",
            f"The vocal stem is louder than -45 dBFS in {heard * 100:.0f} % of the song. Listen to it by itself before "
            "you mark a shot sung: sung shots are cut from it."]
    if heard < 0.05:
        line.append("Almost nothing in it is that loud: the song may have no vocal, or the split lost it.")
    if not had_model and _demucs_cached():
        line.append("Demucs downloaded its model from the internet on this first split; it is on this computer now, "
                    "so the next split needs no network.")
    smap = read_json(map_path, default={}) if map_path.exists() else {}
    made_from = ((smap.get("made") or {}).get("from") or {}) if isinstance(smap, dict) else {}
    if made_from.get("words") == "whisper" and whisper_ready():
        line.append("The song map's words were heard on the full mix: map them again on the vocal alone.")
        nxt = f"si01.py map --from whisper --film {film_arg}"
    elif made_from.get("words") == "sheet":
        line.append("The song map's word times are guesses from the lyric sheet: map again, and they are spread over "
                    "the stretches where the vocal is heard.")
        nxt = f"si01.py map --film {film_arg}"
    elif not smap:
        nxt = f"si01.py map --film {film_arg}"
    else:
        nxt = film.next_command(folder)
    film.log(folder, f"Split the song with Demucs on the CPU in {took:.0f} s: song/stems/vocals.wav and "
                     "song/stems/no_vocals.wav.")
    return done({"made": True, "demucs": True, "stems": [film.rel(folder, p) for p in made], "seconds": round(took, 1),
                 "samples": total, "sample_rate": SLICE_RATE, "vocal_heard": heard}, " ".join(line), nxt, made)


SPLIT_RECORD = "split.json"  # song/stems/split.json: why stems made no vocal stem here, so where goes on to the map


def _note_split(folder: Path, record: Path, demucs: bool, why: str) -> None:
    """Record that stems made no vocal stem on this computer, and why, in song/stems/split.json and the log."""
    write_json(record, {"made": False, "demucs": demucs, "why": " ".join(str(why).split())[:400], "at": now()})
    film.log(folder, f"Stems: no vocal stem was made ({' '.join(str(why).split())[:200]}).")


# ------------------------------------------------------------------ the beat estimate

ENV_RATE = 8000              # the song is read at 8 kHz for the estimate
ENV_HOP = 80                 # 10 ms frames
ENV_FPS = ENV_RATE / ENV_HOP  # 100 frames a second


def onset_envelope(path) -> tuple:
    """Onset strength at 100 frames a second, and its plain part alone (which leans toward the bass and kick).

    Each 10 ms frame's energy is taken of the signal and of its first difference (which leans toward the highs), in
    decibels above a floor 50 dB under the song's average. Onset strength is how much each rose since the frame
    before, summed.
    """
    x = media.pcm(path, rate=ENV_RATE)
    n = len(x) // ENV_HOP
    if n < 200:
        raise Problem("The song is under 2 seconds long, too short to find a beat in.")
    diff = array.array("i", map(operator.sub, x[1:], x[:-1]))
    diff.append(0)
    mul = operator.mul
    plain, high = [0.0] * n, [0.0] * n
    for k in range(n):
        a = k * ENV_HOP
        s = x[a:a + ENV_HOP]
        plain[k] = sum(map(mul, s, s)) / ENV_HOP
        s = diff[a:a + ENV_HOP]
        high[k] = sum(map(mul, s, s)) / ENV_HOP
    low = _rise(plain)
    return list(map(operator.add, low, _rise(high))), low


def _rise(energy: list) -> list:
    floor = sum(energy) / len(energy) * 1e-5 + 1e-3
    prev = 10.0 * math.log10(floor)
    out = [0.0] * len(energy)
    for k, e in enumerate(energy):
        level = 10.0 * math.log10(e + floor)
        if level > prev:
            out[k] = level - prev
        prev = level
    return out


def _smooth(v: list, sigma: float) -> list:
    r = max(1, int(math.ceil(3 * sigma)))
    kern = [math.exp(-0.5 * (i / sigma) ** 2) for i in range(-r, r + 1)]
    total = sum(kern)
    kern = [w / total for w in kern]
    pad = [v[0]] * r + list(v) + [v[-1]] * r
    mul = operator.mul
    return [sum(map(mul, kern, pad[i:i + 2 * r + 1])) for i in range(len(v))]


def _tempo_scores(onset: list) -> dict:
    """For each lag from 60 to 200 BPM: the autocorrelation at the lag, half of it, twice it and four times it (a
    bar), weighted toward 120 BPM. The extra lags keep a dotted rhythm from passing for the beat."""
    n = len(onset)
    mean = sum(onset) / n
    c = [v - mean for v in onset]
    top = min(n - 2, 4 * 101 + 1)
    r = [0.0] * (top + 2)
    mul = operator.mul
    for lag in range(1, top + 1):
        r[lag] = sum(map(mul, c[:n - lag], c[lag:])) / (n - lag)

    def at(x):
        i = int(x)
        if i + 1 > top:
            return 0.0
        f = x - i
        return r[i] * (1 - f) + r[i + 1] * f

    scores = {}
    for lag in range(29, 102):
        bpm = 60 * ENV_FPS / lag
        scores[lag] = math.exp(-0.5 * math.log2(bpm / 120.0) ** 2) * (r[lag] + at(lag / 2) + at(2 * lag) + at(4 * lag))
    return scores


def _pick_period(scores: dict) -> tuple:
    best = max(range(30, 101), key=scores.__getitem__)
    a, b, c = scores[best - 1], scores[best], scores[best + 1]
    den = a - 2 * b + c
    shift = 0.5 * (a - c) / den if den < 0 else 0.0
    period = best + max(-0.5, min(0.5, shift))
    peaks = [lag for lag in range(30, 101) if scores[lag] > 0 and scores[lag] >= scores[lag - 1]
             and scores[lag] >= scores[lag + 1]]
    peaks.sort(key=scores.__getitem__, reverse=True)
    return period, [60 * ENV_FPS / lag for lag in peaks]


def _track(onset: list, period: float, tightness: float = 100.0) -> tuple:
    """Beats by dynamic programming: each beat adds its onset strength and pays for straying from the period."""
    n = len(onset)
    sd = statistics.pstdev(onset) or 1.0
    local = _smooth([v / sd for v in onset], max(1.0, period / 32.0))
    dmin = max(1, int(round(period / 2)))
    dmax = max(dmin + 1, int(round(period * 2)))
    weights = [-tightness * math.log(d / period) ** 2 for d in range(dmax, dmin - 1, -1)]
    total, back = [0.0] * n, [-1] * n
    add = operator.add
    for i in range(n):
        hi = i - dmin + 1
        if hi <= 0:
            total[i] = local[i]
            continue
        lo = i - dmax
        if lo < 0:
            cand, base = list(map(add, weights[-lo:], total[:hi])), 0
        else:
            cand, base = list(map(add, weights, total[lo:hi])), lo
        best = max(cand)
        total[i] = local[i] + best
        back[i] = base + cand.index(best)
    beat = max(range(max(0, n - int(round(2 * period))), n), key=total.__getitem__)
    beats = [beat]
    while back[beats[-1]] >= 0:
        beats.append(back[beats[-1]])
    beats.reverse()
    if len(beats) >= 3:  # drop the weak beats at both ends (silence before and after the song)
        v = [local[b] for b in beats]
        sm = [(v[max(0, i - 1)] + 2 * v[i] + v[min(len(v) - 1, i + 1)]) / 4 for i in range(len(v))]
        cut = 0.5 * math.sqrt(sum(x * x for x in sm) / len(sm))
        a, b = 0, len(beats)
        while a < b and sm[a] < cut:
            a += 1
        while b > a and sm[b - 1] < cut:
            b -= 1
        beats = beats[a:b]
    return beats, local


def _refine(beats: list, period: float) -> float:
    iv = [b - a for a, b in zip(beats, beats[1:])]
    if len(iv) < 4:
        return period
    med = statistics.median(iv)
    kept = [x for x in iv if 0.8 * med <= x <= 1.2 * med]
    return sum(kept) / len(kept) if kept else period


def _phase(points: list, p: float, bins: int = 64) -> tuple:
    hist = [0.0] * bins
    for i, v in points:
        hist[int(i % p / p * bins) % bins] += v
    sm = [hist[b - 1] + 2 * hist[b] + hist[(b + 1) % bins] for b in range(bins)]
    b = max(range(bins), key=sm.__getitem__)
    return sm[b], (b + 0.5) / bins * p


def _strong(local: list, share: float = 0.15) -> list:
    n = len(local)
    cut = sorted(local)[int((1 - share) * n)]
    return [(i, v) for i, v in enumerate(local) if v > cut]


def _peaks_near(local: list, p: float, phase: float) -> list:
    """(beat number, sub-frame position, strength) of the strongest onset within 30 ms of each grid beat."""
    n, out, k = len(local), [], 0
    while phase + k * p < n - 1:
        c = int(round(phase + k * p))
        lo, hi = max(0, c - 3), min(n - 1, c + 3)
        if hi > lo:
            i = max(range(lo, hi + 1), key=local.__getitem__)
            frac = 0.0
            if 0 < i < n - 1:
                a, b, d = local[i - 1], local[i], local[i + 1]
                den = a - 2 * b + d
                frac = 0.5 * (a - d) / den if den < 0 else 0.0
            out.append((k, i + max(-0.5, min(0.5, frac)), local[i]))
        k += 1
    return out


def _grid_fit(local: list, period: float) -> tuple:
    """One steady grid (period and phase in frames) that lands the most onset strength, refined by least squares."""
    pts = _strong(local)
    if len(pts) < 8:
        return period, 0.0
    best = (-1.0, period, 0.0)
    for s in range(-120, 121):
        p = period * (1 + 0.012 * s / 120)
        score, ph = _phase(pts, p)
        if score > best[0]:
            best = (score, p, ph)
    _, p, phase = best
    peaks = sorted(_peaks_near(local, p, phase), key=lambda t: t[2], reverse=True)
    peaks = peaks[: max(8, len(peaks) // 2)]
    slope, icpt = p, phase
    for _ in range(2):
        if len(peaks) < 8:
            break
        ks, xs = [t[0] for t in peaks], [t[1] for t in peaks]
        mk, mx = sum(ks) / len(ks), sum(xs) / len(xs)
        sxx = sum((a - mk) ** 2 for a in ks)
        if sxx <= 0:
            break
        slope = sum((a - mk) * (b - mx) for a, b in zip(ks, xs)) / sxx
        icpt = mx - slope * mk
        peaks = [t for t in peaks if abs(t[1] - (icpt + slope * t[0])) <= 1.5]
    if abs(slope / p - 1) > 0.005:
        return p, phase
    return slope, icpt % slope


def _steady(beats: list, p: float, phase: float, stretch: int = 32) -> bool:
    """True when the tracked beats sit on the grid, or exactly half a beat off it, in at least one stretch of 32
    beats in five. A song whose tempo moves strays from any one grid almost everywhere."""
    dist = []
    for b in beats:
        f = ((b - phase) / p) % 1.0
        f = min(f, 1 - f)
        dist.append(min(f, abs(f - 0.5)))
    meds = [statistics.median(dist[k:k + stretch]) for k in range(0, max(1, len(dist) - stretch // 2), stretch)]
    return sum(1 for m in meds if m > 0.08) <= 0.8 * len(meds)


def downbeats_by_strength(times: list, low: list, per_bar: int = 4) -> list:
    """Every per_bar-th beat, from the phase whose beats carry the strongest onsets."""
    if len(times) <= per_bar:
        return times[:1]
    n, best, best_ph = len(low), -1.0, 0
    for ph in range(per_bar):
        vals = [max(low[max(0, int(t * ENV_FPS) - 2):int(t * ENV_FPS) + 3] or [0.0]) for t in times[ph::per_bar]
                if 0 <= int(t * ENV_FPS) < n]
        s = sum(vals) / len(vals) if vals else 0.0
        if s > best:
            best, best_ph = s, ph
    return times[best_ph::per_bar]


def band_levels(path) -> list:
    """Each 10 ms frame's level in five bands (under 200 Hz, to 500 Hz, to 1 kHz, to 2 kHz, to 4 kHz), in dB.
    The song is read at five low rates; a band's energy is what one rate holds that the rate below does not."""
    energy = []
    mul = operator.mul
    for rate in (400, 1000, 2000, 4000, 8000):
        x = media.pcm(path, rate=rate)
        hop = rate // 100
        frames = []
        for k in range(len(x) // hop):
            s = x[k * hop:(k + 1) * hop]
            frames.append(sum(map(mul, s, s)) / hop)
        energy.append(frames)
    n = min(map(len, energy))
    bands = [energy[0][:n]] + [[max(0.0, energy[i][k] - energy[i - 1][k]) for k in range(n)] for i in range(1, 5)]
    out = []
    for b in bands:
        floor = sum(b) / max(1, n) * 1e-3 + 1e-3
        out.append([10.0 * math.log10(v + floor) for v in b])
    return out


def _bar_change(times: list, levels: list, per_bar: int) -> list:
    """For each phase of the bar: how much the five band levels change, on average, from the beat before a beat of
    that phase to the beat after it. Bars start where the harmony and the bass move."""
    n = len(levels[0])
    sums = []
    for lv in levels:
        acc, run = [0.0], 0.0
        for v in lv:
            run += v
            acc.append(run)
        sums.append(acc)

    def mean(bi, a, b):
        a = max(0, min(n - 1, a))
        b = max(a + 1, min(n, b))
        return (sums[bi][b] - sums[bi][a]) / (b - a)

    idx = [int(t * ENV_FPS) for t in times]
    per = [[] for _ in range(per_bar)]
    for i in range(1, len(idx) - 1):
        d = sum((mean(bi, idx[i], idx[i + 1]) - mean(bi, idx[i - 1], idx[i])) ** 2 for bi in range(len(levels)))
        per[i % per_bar].append(math.sqrt(d))
    return [sum(v) / len(v) if v else 0.0 for v in per]


def downbeats_estimate(path, times: list, low: list, per_bar: int = 4) -> list:
    """The first beat of every bar: where the band levels change most, or, in a song whose bars all sound alike
    (the phases differ by under 1 dB), the beats with the strongest onsets."""
    if len(times) <= 2 * per_bar:
        return downbeats_by_strength(times, low, per_bar)
    change = _bar_change(times, band_levels(path), per_bar)
    if max(change) - min(change) < 1.0:
        return downbeats_by_strength(times, low, per_bar)
    return times[max(range(per_bar), key=change.__getitem__)::per_bar]


def estimate_beats(path, duration: float, envelope=None) -> dict:
    """The tempo and beats of a song from its sound alone (pure Python)."""
    onset, low = envelope or onset_envelope(path)
    if max(onset) <= 0:
        raise Problem("The song is silent, so it has no beat to find.")
    period, peaks = _pick_period(_tempo_scores(onset))
    beats, local = _track(onset, period)
    period = _refine(beats, period)
    beats, local = _track(onset, period)
    if len(beats) < 4:
        raise Problem("No steady beat was found in the song. Give the tempo: si01.py map --from grid --bpm N "
                      "--offset S (the first beat, in seconds).")
    p, phase = _grid_fit(local, period)
    steady = len(beats) >= 8 and _steady(beats, p, phase)
    if steady:
        k0 = math.ceil((beats[0] - 2 - phase) / p)
        k1 = math.floor((beats[-1] + 2 - phase) / p)
        frames = [phase + k * p for k in range(k0, k1 + 1)]
        bpm = 60 * ENV_FPS / p
    else:
        frames = [float(b) for b in beats]
        bpm = 60 * ENV_FPS / _refine(beats, period)
    times = [(f + 0.5) / ENV_FPS for f in frames]
    times = [max(0.0, t) for t in times if -0.01 <= t < duration]
    others = []
    for x in peaks:
        if all(abs(x / y - 1) > 0.04 for y in [bpm] + others):
            others.append(x)
        if len(others) == 2:
            break
    return {"bpm": bpm, "beats": times, "steady": steady, "others": others, "low": low, "local": local}


def grid_beats(path, duration: float, bpm: float, offset: float | None = None, envelope=None) -> dict:
    """A strict grid at the given tempo from the given first beat; with offset None, the first beat is found from
    the song's onsets."""
    period = 60.0 / bpm
    onset, low = envelope or onset_envelope(path)
    found = offset is None
    if found:
        sd = statistics.pstdev(onset) or 1.0
        local = _smooth([v / sd for v in onset], 1.0)
        p = period * ENV_FPS
        _, ph = _phase(_strong(local), p)
        peaks = sorted(_peaks_near(local, p, ph), key=lambda t: t[2], reverse=True)[: max(8, len(onset) // int(2 * p))]
        if len(peaks) >= 4:
            ph += statistics.median(t[1] - (ph + t[0] * p) for t in peaks)
        offset = ((ph + 0.5) / ENV_FPS) % period
        if offset > period - 0.01:  # a hair before the next beat is a beat at the very start
            offset = max(0.0, offset - period)
    times = []
    k = 0
    while offset + k * period < duration:
        times.append(offset + k * period)
        k += 1
    return {"bpm": bpm, "beats": times, "first": offset, "found": found, "low": low, "onset": onset}


# ------------------------------------------------------------------ matching words to the lyric sheet

def _similar(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b or abs(len(a) - len(b)) > max(len(a), len(b)) // 2 + 1:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _align(heard: list, sheet: list) -> list:
    """For each sheet token, the index of the heard token it matches (or None), keeping both in order: exact runs
    first, then close spellings inside the gaps between them."""
    out = [None] * len(sheet)
    ia = ib = 0
    for ma, mb, size in SequenceMatcher(None, heard, sheet, autojunk=False).get_matching_blocks():
        _close(heard, sheet, ia, ma, ib, mb, out)
        for k in range(size):
            out[mb + k] = ma + k
        ia, ib = ma + size, mb + size
    return out


def _close(a, b, a0, a1, b0, b1, out) -> None:
    n, m = a1 - a0, b1 - b0
    if n <= 0 or m <= 0 or n * m > 40000:
        return
    sim = {}

    def s(i, j):
        key = (i, j)
        if key not in sim:
            sim[key] = _similar(a[a0 + i], b[b0 + j])
        return sim[key]

    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        row, prev = score[i], score[i - 1]
        for j in range(1, m + 1):
            best = max(prev[j], row[j - 1])
            x = s(i - 1, j - 1)
            if x >= 0.7:
                best = max(best, prev[j - 1] + x)
            row[j] = best
    i, j = n, m
    while i > 0 and j > 0:
        x = s(i - 1, j - 1)
        if x >= 0.7 and abs(score[i][j] - (score[i - 1][j - 1] + x)) < 1e-9:
            out[b0 + j - 1] = a0 + i - 1
            i, j = i - 1, j - 1
        elif score[i][j] == score[i - 1][j]:
            i -= 1
        else:
            j -= 1


def _fill(ents: list, a: int, b: int, lo: float, hi: float) -> None:
    lo = min(lo, hi)
    step = (hi - lo) / max(1, b - a)
    for k in range(a, b):
        ents[k][1] = lo + (k - a) * step
        ents[k][2] = lo + (k - a + 1) * step
        ents[k][3] = True


def match_sheet(heard: list, sheet: dict, duration: float) -> dict | None:
    """The sheet's words timed by the heard words, matched in order. Sheet words with no time are placed between
    their neighbours and marked as guesses; sheet lines with no timed word at all are left out and listed. None when
    the sheet and the heard words barely agree."""
    toks = sheet["tokens"]
    hn = [_norm(h["w"]) for h in heard]
    pairs = _align(hn, [t["n"] for t in toks])
    matched = sum(1 for p in pairs if p is not None)
    if not toks or (matched < 0.3 * len(toks) and matched < 0.3 * max(1, len(heard))):
        return None
    durs = [heard[p]["end"] - heard[p]["start"] for p in pairs if p is not None and heard[p]["end"] > heard[p]["start"]]
    typical = min(0.6, max(0.12, statistics.median(durs))) if durs else 0.3
    by_line = [[] for _ in sheet["lines"]]
    for j, tok in enumerate(toks):
        p = pairs[j]
        h = heard[p] if p is not None else None
        by_line[tok["line"]].append([tok["w"], h["start"] if h else None, h["end"] if h else None,
                                     bool(h and h.get("guess")), j])
    timed = [li for li, ents in enumerate(by_line) if any(e[1] is not None for e in ents)]
    lines, words, spans, guessed, floor = [], [], {}, 0, 0.0
    for pos, li in enumerate(timed):
        ents = by_line[li]
        idx = [k for k, e in enumerate(ents) if e[1] is not None]
        nxt = min(e[1] for e in by_line[timed[pos + 1]] if e[1] is not None) if pos + 1 < len(timed) else duration
        before = sum(1 for k in range(len(ents)) if ents[k][1] is None)
        first, last = idx[0], idx[-1]
        if first > 0:
            _fill(ents, 0, first, max(floor, ents[first][1] - first * typical), ents[first][1])
        for a, b in zip(idx, idx[1:]):
            if b - a > 1:
                _fill(ents, a + 1, b, ents[a][2], ents[b][1])
        if last < len(ents) - 1:
            _fill(ents, last + 1, len(ents), ents[last][2], min(nxt, ents[last][2] + (len(ents) - 1 - last) * typical))
        guessed += before
        out_li = len(lines)
        for e in ents:
            start, end = r3(e[1]), r3(max(e[1], e[2]))
            word = {"w": e[0], "start": start, "end": end, "line": out_li}
            if e[3]:
                word["guess"] = True
            words.append(word)
        floor = max(floor, max(e[2] for e in ents))
        lines.append({"text": sheet["lines"][li]["text"], "start": words[-len(ents)]["start"], "end": max(w["end"] for w in words[-len(ents):])})
        spans[li] = (lines[-1]["start"], lines[-1]["end"])
    used = {p for p in pairs if p is not None}
    extra = [(r3(h["start"]), h["w"]) for i, h in enumerate(heard) if i not in used]
    untimed = [sheet["lines"][li]["text"] for li in range(len(sheet["lines"])) if li not in spans]
    return {"words": words, "lines": lines, "spans": spans, "matched": matched, "sheet_words": len(toks),
            "guessed": guessed, "extra": extra, "untimed": untimed}


def _sung_stretches(audio: Path, duration: float) -> list:
    """Where a vocal stem is heard: (start, end) runs of 50 ms steps louder than a tenth of its sung level (the level
    90 percent of its steps stay under) and than -45 dBFS, gaps under 0.6 s closed, runs under 0.4 s left out."""
    try:
        x = media.pcm(audio, rate=8000)
    except Problem:
        return []
    size = 400  # 50 ms
    levels = [math.sqrt(sum(map(operator.mul, x[i:i + size], x[i:i + size])) / size)
              for i in range(0, len(x) - size + 1, size)]
    if not levels:
        return []
    sung = sorted(levels)[int(0.9 * (len(levels) - 1))]
    floor = max(32768 * 10 ** (-45 / 20), 0.1 * sung)
    runs, start = [], None
    for i, v in enumerate(levels + [0.0]):
        if v > floor and start is None:
            start = i
        elif v <= floor and start is not None:
            runs.append((start * 0.05, i * 0.05))
            start = None
    merged = []
    for a, b in runs:
        if merged and a - merged[-1][1] < 0.6:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return [(a, min(b, duration)) for a, b in merged if min(b, duration) - a >= 0.4]


def guess_from_sheet(sheet: dict, stretches: list, duration: float) -> dict:
    """Every word of the lyric sheet as a guess, for a map no word source timed: the sheet's lines in order over the
    stretches where she is heard (a stretch takes the lines whose share of the sheet's letters falls in its share of
    the sung time), each line in its own part of its stretch (sung at a pace of at most 0.8 s a word), its words
    spread by their length. Returns {"words", "lines", "spans"} in the map's own form, every word marked a guess."""
    rows = [(i, ln) for i, ln in enumerate(sheet["lines"]) if ln["words"]]  # (its line in the sheet, the line)
    stretches = [(max(0.0, a), min(duration, b)) for a, b in stretches if min(duration, b) > max(0.0, a)]
    if not rows or not stretches:
        return {"words": [], "lines": [], "spans": {}}
    weights = [max(1, sum(len(_norm(w)) for w in ln["words"])) for _, ln in rows]
    total_w, ends = float(sum(weights)), list(accumulate(b - a for a, b in stretches))
    groups: list = [[] for _ in stretches]
    done_w = 0.0
    for k, w in enumerate(weights):
        middle = (done_w + w / 2) / total_w * ends[-1]
        groups[min(bisect.bisect_left(ends, middle), len(stretches) - 1)].append(k)
        done_w += w
    words, lines, spans = [], [], {}
    for (a, b), group in zip(stretches, groups):
        share = float(sum(weights[k] for k in group)) or 1.0
        t = a
        for k in group:
            sheet_line, row = rows[k]
            slot = (b - a) * weights[k] / share
            n = len(row["words"])
            end = max(t + 0.01 * n, t + min(slot - min(0.3, 0.15 * slot), max(1.0, 0.8 * n)))
            mine = []
            for w in _spread(" ".join(row["words"]), t, end):
                start = r3(max(0.0, min(duration, w["start"])))
                if words and start < words[-1]["start"]:
                    start = words[-1]["start"]
                mine.append({"w": w["w"], "start": start, "end": r3(max(start, min(duration, w["end"]))),
                             "line": len(lines), "guess": True})
                words.append(mine[-1])
            t += slot
            if mine:
                lines.append({"text": row["text"], "start": mine[0]["start"], "end": max(w["end"] for w in mine)})
                spans[sheet_line] = (lines[-1]["start"], lines[-1]["end"])
    return {"words": words, "lines": lines, "spans": spans}


def cmd_hear(args) -> dict:
    """si01.py hear SONG [--out FILE]: the words faster-whisper hears in a song, as a lyric sheet (one sung line per
    line), for a song that came with no sheet. It hears the whole song; a film's own song map hears the vocal stem
    and times the words again. Nothing reaches the network when the model is on this computer."""
    path = Path(str(getattr(args, "song", "") or "")).expanduser()
    if not path.is_file():
        raise Problem(f"There is no file at {path}.")
    if not whisper_ready():
        raise Problem("faster-whisper is not installed, so nothing here can hear the words. Install it with: "
                      f"{pip('faster-whisper')} (its first run downloads its model), or give the lyric sheet.")
    said, began = [], time.time()
    built = lines_from_heard(_whisper_words(path, said, hear=True))
    text = "\n".join(line["text"] for line in built["lines"])
    out = getattr(args, "out", None)
    files = []
    if out and text:
        p = Path(out).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
        files.append(p)
    if not text:
        return done({"text": "", "lines": 0, "words": 0}, "faster-whisper heard no words in this song.", "", files)
    line = (f"faster-whisper heard {_plural(len(built['words']), 'word')} in {_plural(len(built['lines']), 'line')} "
            f"({time.time() - began:.0f} s). Whisper mishears sung words: read them against the song and fix any "
            "wrong word." + (" " + " ".join(said) if said else ""))
    if not out:
        line += "\n\n" + text
    return done({"text": text, "lines": len(built["lines"]), "words": len(built["words"])}, line, "", files)


def lines_from_heard(heard: list, gap: float = 0.75, most: int = 14) -> dict:
    """Lines from the heard words alone: at the line breaks the source marks, else at pauses."""
    marked = any(h.get("nl") for h in heard[1:])
    groups = []
    for h in heard:
        if groups:
            cur = groups[-1]
            brk = h.get("nl") if marked else (h["start"] - cur[-1]["end"] > gap or len(cur) >= most)
            if not brk:
                cur.append(h)
                continue
        groups.append([h])
    words, lines = [], []
    for li, g in enumerate(groups):
        for h in g:
            word = {"w": _display(h["w"]) or h["w"], "start": r3(h["start"]), "end": r3(max(h["start"], h["end"])), "line": li}
            if h.get("guess"):
                word["guess"] = True
            words.append(word)
        lines.append({"text": " ".join(_display(h["w"]) or h["w"] for h in g), "start": r3(g[0]["start"]),
                      "end": max(w["end"] for w in words[-len(g):])})
    return {"words": words, "lines": lines}


def sections_from_marks(marks: list, duration: float) -> list:
    """Sections from (name, start) marks in song order; the first starts at 0, each ends where the next starts."""
    marks = sorted(((n, max(0.0, min(duration, s))) for n, s in marks), key=lambda m: m[1])
    if not marks:
        return []
    if marks[0][1] > 2.0 and "intro" not in marks[0][0]:
        marks.insert(0, ("intro", 0.0))
    else:
        marks[0] = (marks[0][0], 0.0)
    out = []
    for i, (name, start) in enumerate(marks):
        end = marks[i + 1][1] if i + 1 < len(marks) else duration
        if end - start > 0.05:
            out.append({"name": name, "start": r3(start), "end": r3(end)})
    return out


def sections_from_sheet(sheet: dict, spans: dict, duration: float) -> list:
    """Sections from the sheet's tags, each starting at its first timed line (or where the last one ended)."""
    tags = sheet["tags"]
    if not tags or not spans:
        return []
    marks = []
    lead = [spans[li][0] for li in range(tags[0]["first_line"]) if li in spans]
    if lead:
        marks.append(("", min(lead)))
    for i, tag in enumerate(tags):
        a = tag["first_line"]
        b = tags[i + 1]["first_line"] if i + 1 < len(tags) else len(sheet["lines"])
        starts = [spans[li][0] for li in range(a, b) if li in spans]
        if starts:
            marks.append((tag["name"], min(starts)))
        else:
            ends = [spans[li][1] for li in range(a) if li in spans]
            marks.append((tag["name"], max(ends) if ends else 0.0))
    return sections_from_marks(marks, duration)


# ------------------------------------------------------------------ the map

def validate(m) -> list:
    """What is wrong with a song map, as plain sentences (an empty list when it is sound)."""
    errs = []
    if not isinstance(m, dict):
        return ["The map is not a JSON object."]
    if m.get("source") not in SOURCES:
        errs.append(f"source is {m.get('source')!r}, not one of {', '.join(SOURCES)}.")
    dur = m.get("duration")
    if not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur <= 0:
        return errs + ["duration must be a positive number of seconds."]
    if not isinstance(m.get("bpm"), (int, float)) or m["bpm"] < 0:
        errs.append("bpm must be a number (0 when unknown).")
    for key in ("beats", "downbeats"):
        v = m.get(key)
        if not isinstance(v, list) or not all(isinstance(t, (int, float)) and not isinstance(t, bool) for t in v):
            errs.append(f"{key} must be a list of times in seconds.")
            continue
        if any(b < a for a, b in zip(v, v[1:])):
            errs.append(f"{key} are not in order.")
        if v and (v[0] < 0 or v[-1] > dur + 0.001):
            errs.append(f"{key} run outside the song (0 to {dur} s).")
    beats = m.get("beats") if isinstance(m.get("beats"), list) else []
    if beats and isinstance(m.get("downbeats"), list):
        bs = sorted(beats)
        for t in m["downbeats"]:
            i = bisect.bisect_left(bs, t - 0.002)
            if i >= len(bs) or abs(bs[i] - t) > 0.002:
                errs.append(f"the downbeat at {t} s is not one of the beats.")
                break
    sections = m.get("sections")
    if not isinstance(sections, list):
        errs.append("sections must be a list.")
        sections = []
    for i, s in enumerate(sections):
        if not (isinstance(s, dict) and isinstance(s.get("name"), str) and isinstance(s.get("start"), (int, float))
                and isinstance(s.get("end"), (int, float)) and 0 <= s["start"] < s["end"] <= dur + 0.001):
            errs.append(f"section {i + 1} needs a name and a start before its end, inside the song.")
            break
        if i and s["start"] < sections[i - 1]["start"]:
            errs.append("sections are not in order.")
            break
    lines = m.get("lines")
    if not isinstance(lines, list):
        errs.append("lines must be a list.")
        lines = []
    for i, ln in enumerate(lines):
        if not (isinstance(ln, dict) and isinstance(ln.get("text"), str) and isinstance(ln.get("start"), (int, float))
                and isinstance(ln.get("end"), (int, float)) and 0 <= ln["start"] <= ln["end"] <= dur + 0.001):
            errs.append(f"line {i + 1} needs its text and a start no later than its end, inside the song.")
            break
        if i and ln["start"] < lines[i - 1]["start"]:
            errs.append("lines are not in order.")
            break
    words = m.get("words")
    if not isinstance(words, list):
        return errs + ["words must be a list."]
    for i, w in enumerate(words):
        if not (isinstance(w, dict) and isinstance(w.get("w"), str) and w["w"].strip()
                and isinstance(w.get("start"), (int, float)) and isinstance(w.get("end"), (int, float))
                and 0 <= w["start"] <= w["end"] <= dur + 0.001):
            errs.append(f"word {i + 1} needs its text and a start no later than its end, inside the song.")
            break
        if not (isinstance(w.get("line"), int) and 0 <= w["line"] < len(lines)):
            errs.append(f"word {i + 1} ({w['w']!r}) points at line {w.get('line')!r}, which is not in lines.")
            break
        ln = lines[w["line"]]
        if w["start"] < ln["start"] - 0.001 or w["end"] > ln["end"] + 0.001:
            errs.append(f"word {i + 1} ({w['w']!r}) falls outside its line's time.")
            break
        if i and w["start"] < words[i - 1]["start"] - 0.001:
            errs.append(f"words are not in order at word {i + 1} ({w['w']!r}).")
            break
    return errs


def _old_map(path: Path, song_hash: str, duration: float) -> dict:
    """The last map, when it belongs to this same song."""
    try:
        old = read_json(path, default={})
    except Problem:
        return {}
    if not isinstance(old, dict) or not old:
        return {}
    made = old.get("made") if isinstance(old.get("made"), dict) else {}
    if made.get("song_sha256"):
        return old if made["song_sha256"] == song_hash else {}
    try:
        return old if abs(float(old.get("duration") or 0) - duration) < 0.05 else {}
    except (TypeError, ValueError):
        return {}


def _old_from(old: dict, part: str) -> str:
    made = old.get("made") if isinstance(old.get("made"), dict) else {}
    return str((made.get("from") or {}).get(part) or old.get("source") or "manual")


def _old_words(old: dict) -> list:
    out, last = [], None
    for w in old.get("words") or []:
        if not isinstance(w, dict) or _num(w.get("start")) is None or not _norm(w.get("w", "")):
            continue
        a = _num(w["start"])
        b = _num(w.get("end"))
        out.append({"w": str(w["w"]), "start": a, "end": max(a, b if b is not None else a),
                    "guess": bool(w.get("guess")), "nl": last is not None and w.get("line") != last})
        last = w.get("line")
    return sorted(out, key=lambda x: x["start"])


def _sha_text(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def _ends(words: list, old_words: list) -> None:
    """Ends for a word list that gave only starts: each word keeps its length from the last map when the words are
    the same, else it lasts until the next word (at most 0.6 s)."""
    same = [_norm(w["w"]) for w in words] == [_norm(w["w"]) for w in old_words]
    for i, w in enumerate(words):
        if w.get("end_given"):
            continue
        nxt = words[i + 1]["start"] if i + 1 < len(words) else w["start"] + 0.6
        length = (old_words[i]["end"] - old_words[i]["start"]) if same else 0.6
        w["end"] = max(w["start"], min(nxt, w["start"] + length) if nxt > w["start"] else w["start"] + min(length, 0.6))


def word_list_text(m: dict, title: str, said: str, extra: list, untimed: list, guessed_over: str = "") -> str:
    """song/words.txt: every sung word and when it starts, grouped by line, to check by listening. guessed_over says
    where the words were spread when every one of them is a guess from the lyric sheet."""
    out = [f"# The sung words of {title}, {said}.",
           "# Play the song and check each time. Fix a time here, then run: si01.py map --from manual --file song/words.txt",
           "# A ? at the end of a row marks a guess: no time came for that word, so it sits between its neighbours.",
           ""]
    if guessed_over:
        out[3:3] = ["# No word source gave times yet, so every word here is a guess: the lyric sheet's lines spread over "
                    f"{guessed_over}.",
                    "# Fix each line's first word at least, by ear (or by eye: si01.py map --pictures), and take the ? "
                    "off the rows you fixed."]
    if not m["words"]:
        out.append("# No sung words yet. Give the map a word source (see si01.py map --help).")
    by_line = {}
    for w in m["words"]:
        by_line.setdefault(w["line"], []).append(w)
    sections = list(m.get("sections") or [])
    for li, line in enumerate(m["lines"]):
        while sections and sections[0]["start"] <= line["start"] + 0.001:
            s = sections.pop(0)
            if s["name"]:
                out.append(f"# [{s['name']}] from {clock(s['start'])}")
        out.append(f"# {line['text']}")
        for w in by_line.get(li, []):
            out.append(f"{clock(w['start'])}  {w['w']}" + ("  ?" if w.get("guess") else ""))
        out.append("")
    if extra:
        out.append("# Heard but not on the lyric sheet, so left out of the map:")
        out += [f"#   {clock(t)}  {w}" for t, w in extra[:300]]
        out.append("")
    if untimed:
        out.append("# Lines of the sheet that got no time, so they are left out of the map:")
        out += [f"#   {t}" for t in untimed]
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _profile_hints() -> tuple:
    try:
        prof = profile.load()
    except Problem:
        prof = {}
    found = {k for k, v in (prof.get("keys") or {}).items() if v in ("env", "store")}
    if (os.environ.get("ELEVENLABS_API_KEY") or "").strip():
        found.add("ELEVENLABS_API_KEY")
    return found, {str(a).lower() for a in prof.get("apps") or []}


def _bars(n: int) -> str:
    return f"{n} bar{'s' if n != 1 else ''}"


def cmd_map(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    song = folder / data["song"]["file"]
    if not song.exists():
        raise Problem(f"The song {song} is missing. Start the film from the song file: si01.py start TITLE --song FILE")
    duration = float(data["song"].get("duration") or 0.0) or media.info(song)["duration"]
    map_path = folder / (data["song"].get("map") or "song/map.json")
    words_path = map_path.with_name("words.txt")
    sheet_path = folder / (data["song"].get("lyrics") or "song/lyrics.txt")
    source = (getattr(args, "source", "") or "").strip().lower()
    if source and source not in SOURCES:
        raise Problem(f"Unknown source {source!r}. Use one of {', '.join(SOURCES)}, or leave --from out and the kit picks.")
    bpm = getattr(args, "bpm", None)
    offset = float(getattr(args, "offset", 0.0) or 0.0)
    # --offset 0 given on the command line is a first beat at 0; left out, the first beat is found from the song
    offset_given = offset > 0 or any(a == "--offset" or a.startswith("--offset=") for a in sys.argv[1:])
    file_arg, dir_arg = getattr(args, "file", None), getattr(args, "dir", None)
    if bpm is not None and not 30 <= float(bpm) <= 300:
        raise Problem("Give a tempo between 30 and 300 BPM with --bpm.")
    if not 0 <= offset < duration:
        raise Problem(f"--offset is the first beat in seconds, from 0 to the song's length ({duration:.1f} s).")
    sheet = read_sheet(sheet_path)
    song_hash = sha256_files([song])
    old = _old_map(map_path, song_hash, duration)
    old_made = old.get("made") if isinstance(old.get("made"), dict) else {}
    edited = bool(words_path.exists() and old_made.get("words_txt_sha256")
                  and _sha_text(words_path) != old_made["words_txt_sha256"])
    said, hints, files = [], [], []
    keys_found, apps = _profile_hints()

    if not source:
        suno_dir = _suno_folder(folder, dir_arg)
        if file_arg:
            source = "manual"
        elif edited:
            source, file_arg = "manual", str(words_path)
            said.append("song/words.txt was changed by hand since the last map, so the map takes its times.")
        elif suno_dir:
            source = "suno"
            said.append(f"With no --from, the map reads Suno's files in {film.rel(folder, suno_dir)}.")
        elif bpm is not None:
            source = "grid"
        elif old.get("words") and _old_from(old, "words") != "sheet":  # guesses from the sheet are made again
            source = "keep"
        elif whisper_ready():
            source = "whisper"
            said.append("With no --from and no Suno files, the words come from faster-whisper, which is installed."
                        if sheet["tokens"] else "With no lyric sheet and no Suno files, faster-whisper hears the "
                        "words, and the map writes the lyric sheet from them.")
        else:
            source = "grid"
            said.append("With no --from and no word timing at hand (no Suno files, no faster-whisper"
                        + (", no lyric sheet" if not sheet["tokens"] else "") + "), the map holds the beat alone.")
        if source in ("grid", "keep", "whisper") and "ELEVENLABS_API_KEY" in keys_found and sheet["tokens"]:
            hints.append(f"With your ElevenLabs key, si01.py map --from elevenlabs times every sheet word against the "
                         f"song. It is billed by the second of audio: {duration:.0f} s here.")
        if source in ("grid", "keep", "whisper") and apps & {"suno", "suno-mcp"}:  # the app, or its MCP server
            hints.append("If this is a Suno song, save Suno's lyric alignment and its beat and section map as JSON in "
                         "song/suno/ (Suno's connector gives both, free), add its stems there if you have them, then "
                         "run si01.py map again.")

    got = {"words": [], "beats": [], "downbeats": [], "sections": [], "bpm": None, "per_bar": None, "key": None,
           "tags": [], "lyrics": None}
    stems, loss, label, imported = [], None, source, None
    if source in ("elevenlabs", "whisper") and bpm is None and not old.get("beats"):
        # the beats will come from the song alone: find them first, so a song with no beat to find stops here, not
        # after a billed alignment or a long listen whose words the unwritten map would lose
        estimate_beats(song, duration, onset_envelope(song))
    if source == "manual":
        if not file_arg:
            raise Problem("Give the file to bring in: si01.py map --from manual --file FILE (a map, a word list, an "
                          "LRC, SRT or VTT file, or JSON from any aligner).")
        path = Path(file_arg).expanduser()
        if not path.is_absolute():
            path = (folder / path) if (folder / path).exists() else path.resolve()
        if not path.is_file():
            raise Problem(f"{path} does not exist.")
        imported = path.resolve()
        got = read_file(path, duration)
        if not (got["words"] or got["beats"] or got["sections"]):
            raise Problem(f"{path.name} holds no word, beat or section times the kit can read.")
        said.append(f"Read {film.rel(folder, path)}.")
    elif source == "suno":
        suno_dir = _suno_folder(folder, dir_arg)
        if suno_dir is None:
            raise Problem("Give the folder with the files saved from Suno: si01.py map --from suno --dir DIR "
                          "(or put them in song/suno/). Suno's connector gives the lyric alignment and the beat and "
                          "section map as JSON; save each as a .json file, and the stems as audio files.")
        got = _suno_files(suno_dir, data.get("title", ""), duration)
        if not (got["words"] or got["beats"] or got["sections"] or got["stems"]):
            raise Problem(f"Nothing in {suno_dir} reads as Suno's timing or stems. Save the lyric alignment and the "
                          "beat and section map as .json files, and stems as audio files named for their part "
                          "(vocals, instrumental).")
        if got["stems"]:
            stems, notes, stem_files = _decode_stems(got["stems"], folder, duration)
            said += notes
            files += stem_files
        if got["lyrics"] and not sheet_path.exists():
            sheet_path.parent.mkdir(parents=True, exist_ok=True)
            sheet_path.write_text(got["lyrics"].strip() + "\n", encoding="utf-8")
            sheet = read_sheet(sheet_path)
            files.append(sheet_path)
            said.append(f"Saved Suno's lyrics as the lyric sheet ({film.rel(folder, sheet_path)}). Check it reads "
                        "as sung, with every repeat written out.")
    elif source == "elevenlabs":
        if data.get("held"):
            raise Problem("Hold is on, so nothing is sent, and ElevenLabs alignment is a billed request. Turn hold "
                          "off first: si01.py hold --off")
        if not sheet["tokens"]:
            raise Problem(f"ElevenLabs aligns the lyric sheet against the song, and there is none. Save it as "
                          f"{sheet_path} (as sung, one line per line, every repeat written out).")
        audio = stem_file(folder, "vocals") or song
        with tempfile.TemporaryDirectory(prefix="si01-align-", ignore_cleanup_errors=True) as tmp:
            upload = Path(tmp) / "align.wav"
            media.ffmpeg(["-i", str(audio), "-map", "a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"]
                         + media.strip_meta() + [str(upload)], what="preparing the audio for ElevenLabs")
            resp = _elevenlabs_request(upload, _sheet_text(sheet))
        got["words"] = elevenlabs_words(resp)
        loss = _num(resp.get("loss")) if isinstance(resp, dict) else None
        said.append(f"ElevenLabs aligned {duration:.0f} s of {'the vocal stem' if audio != song else 'the song'} "
                    "against the lyric sheet.")
    elif source == "whisper":
        if not whisper_ready():
            raise Problem(f"faster-whisper is not installed. Install it with: {pip('faster-whisper')} (no PyTorch "
                          "needed; its first run downloads its model). Or use another source: --from suno DIR for a "
                          "Suno song, --from elevenlabs with an ElevenLabs key, or --from grid for the beat alone.")
        audio = stem_file(folder, "vocals") or song
        began = time.time()
        fetched = []
        got["words"] = _whisper_words(audio, fetched)
        if not sheet["tokens"] and audio != song and got["words"]:
            # with no sheet to hold them to, words heard where nobody sings in the vocal stem go: Whisper fills a
            # quiet stretch with words nobody sang
            stretches = _sung_stretches(audio, duration)
            if stretches:
                kept = [w for w in got["words"]
                        if any(a - 0.3 <= (w["start"] + w["end"]) / 2 <= b + 0.3 for a, b in stretches)]
                n = len(got["words"]) - len(kept)
                if n:
                    said.append(f"{_plural(n, 'heard word', 'heard words')} fell where nobody sings in the vocal "
                                "stem and were left out: Whisper fills a quiet stretch with words nobody sang.")
                got["words"] = kept
        heard_on = (f"the vocal stem, {film.rel(folder, audio)}," if audio != song else
                    "the full mix (there is no vocal stem in song/stems/ yet; si01.py stems makes one)")
        said.append(f"faster-whisper listened to {heard_on} on the CPU ({time.time() - began:.0f} s). Whisper can "
                    "stretch a word over the music and place words late, so listen to the long ones.")
        said += fetched

    # ---- the words, matched to the sheet
    words_from = label if got["words"] else None
    heard = got["words"]
    if not heard and old.get("words") and _old_from(old, "words") != "sheet":  # guesses are made again below
        heard, words_from = _old_words(old), _old_from(old, "words")
    if source == "manual" and heard and any("end_given" in w for w in heard):
        _ends(heard, _old_words(old))
    heard = sorted((w for w in heard if w["end"] is not None), key=lambda w: w["start"])
    heard = [dict(w, start=max(0.0, min(duration, w["start"])), end=max(0.0, min(duration, w["end"]))) for w in heard]
    matched = None
    extra, untimed, spans = [], [], {}
    if heard and sheet["tokens"]:
        matched = match_sheet(heard, sheet, duration)
    if matched:
        words, lines, spans = matched["words"], matched["lines"], matched["spans"]
        extra, untimed = matched["extra"], matched["untimed"]
    elif heard:
        built = lines_from_heard(heard)
        words, lines = built["words"], built["lines"]
    else:
        words, lines = [], []
    heard_sheet = False
    if source == "whisper" and not sheet["tokens"] and lines and (
            not sheet_path.exists() or not read_text(sheet_path).strip()):
        # no lyric sheet: what faster-whisper heard becomes it, for the person to read over and fix; the map run
        # again keeps these times and matches them to the fixed sheet, with no second listen
        sheet_path.parent.mkdir(parents=True, exist_ok=True)
        with open(sheet_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(line["text"] for line in lines) + "\n")
        files.append(sheet_path)
        heard_sheet = True

    # ---- the beats
    envelope = None
    beats_from, others, first_found, steady = None, [], None, None
    per_bar = int(got.get("per_bar") or (old_made.get("beats_per_bar") if old else 0) or 4)
    downs = []
    bar_hint = None  # (where the bars start, where the strongest beats would start them, the tempo) when they differ
    if bpm is not None:
        envelope = onset_envelope(song)
        g = grid_beats(song, duration, float(bpm), offset if offset_given else None, envelope)
        beats, beat_bpm, beats_from = g["beats"], float(bpm), "grid"
        downs = g["beats"][::per_bar] if not g["found"] else downbeats_estimate(song, g["beats"], g["low"], per_bar)
        first_found = g["first"] if g["found"] else None
        if g["found"]:
            bar_hint = _bar_hint(g["beats"], g["low"], downs, per_bar, float(bpm))
        _, peaks = _pick_period(_tempo_scores(envelope[0]))
        if peaks and all(abs(peaks[0] / (float(bpm) * k) - 1) > 0.03 for k in (0.5, 1, 2)):
            hints.append(f"The song's own beat reads closer to {peaks[0]:.1f} BPM than to the {float(bpm):g} BPM given.")
    elif got["beats"]:
        beats, beats_from = sorted(t for t in got["beats"] if 0 <= t <= duration), label
        beat_bpm = got["bpm"] or 0.0
        downs = [t for t in got["downbeats"] if 0 <= t <= duration]
    elif source != "grid" and isinstance(old.get("beats"), list) and old.get("beats"):
        beats, beats_from = [float(t) for t in old["beats"]], _old_from(old, "beats")
        beat_bpm = float(old.get("bpm") or 0.0)
        downs = [float(t) for t in old.get("downbeats") or []]
    else:
        envelope = onset_envelope(song)
        est = estimate_beats(song, duration, envelope)
        beats, beat_bpm, beats_from = est["beats"], est["bpm"], "estimate"
        others, steady = est["others"], est["steady"]
        downs = downbeats_estimate(song, beats, est["low"], per_bar)
        bar_hint = _bar_hint(beats, est["low"], downs, per_bar, est["bpm"])
    beats = sorted(set(r3(t) for t in beats))
    if beats and not downs:
        if envelope is None:
            envelope = onset_envelope(song)
        downs = downbeats_estimate(song, beats, envelope[1], per_bar)
    snapped = set()
    for t in downs:  # every downbeat is one of the beats
        i = bisect.bisect_left(beats, t)
        near = min((b for b in beats[max(0, i - 1):i + 1]), key=lambda b: abs(b - t), default=None)
        if near is not None and abs(near - t) <= 0.05:
            snapped.add(near)
    downs = sorted(snapped)
    if beats and not beat_bpm:
        iv = [b - a for a, b in zip(beats, beats[1:])]
        beat_bpm = 60.0 / statistics.median(iv) if iv else 0.0

    # ---- no word source timed the words, but the film has a lyric sheet: its words go in as guesses, spread over the
    # stretches where she is heard, so the words layer, the pictures and the plan have rows to work with, and the
    # person fixes their times by ear or by eye in song/words.txt
    guessed_over = ""
    if not words and sheet["tokens"]:
        stem = stem_file(folder, "vocals")
        stretches = _sung_stretches(stem, duration) if stem is not None else []
        if stretches:
            guessed_over = f"the {_plural(len(stretches), 'stretch', 'stretches')} where the vocal stem is heard"
        else:
            beat = 60.0 / beat_bpm if beat_bpm else 0.0
            a, b = (beats[0], min(duration, beats[-1] + beat)) if len(beats) > 1 else (0.0, duration)
            stretches = [(a, b)] if b - a > 1.0 else [(0.0, duration)]
            guessed_over = ("the song from its first beat to its last" if len(beats) > 1 else "the whole song") + \
                (" (the vocal stem is near silent, so it cannot place them)" if stem is not None else
                 " (with a vocal stem, the guesses follow where she sings)")
        built = guess_from_sheet(sheet, stretches, duration)
        words, lines, spans = built["words"], built["lines"], built["spans"]
        words_from = "sheet"

    # ---- the sections
    sections, sections_from = [], None
    if got["sections"]:
        rows = sorted(got["sections"], key=lambda s: s["start"])
        sections = []
        for i, s in enumerate(rows):
            end = s["end"] if s["end"] is not None else (rows[i + 1]["start"] if i + 1 < len(rows) else duration)
            start, end = max(0.0, min(duration, s["start"])), max(0.0, min(duration, end))
            if end - start > 0.05 and (not sections or start >= sections[-1]["start"]):
                sections.append({"name": s["name"], "start": r3(start), "end": r3(end)})
        sections_from = label
    elif old.get("sections") and _old_from(old, "sections") != "sheet":
        sections, sections_from = list(old["sections"]), _old_from(old, "sections")
    elif spans and sheet["tags"]:
        sections, sections_from = sections_from_sheet(sheet, spans, duration), "sheet"
    elif got["tags"] and words:
        sections, sections_from = sections_from_marks(got["tags"], duration), label
    sections_from = sections_from if sections else None

    if source == "keep":
        label = words_from or "grid"
        said.append("Nothing new to read, so the map keeps its words and beats and rebuilds the lines from the sheet.")
    # guessed words are no source: the map is the beat's own then (a grid or an estimate, Suno's beat map, a file)
    top = words_from if words and words_from != "sheet" else ("grid" if beats_from in ("grid", "estimate") else beats_from)
    top = top if top in SOURCES else ("grid" if words_from == "sheet" and not beats_from else "manual")
    smap = {"source": top, "duration": r3(duration), "bpm": round(float(beat_bpm or 0.0), 2), "beats": beats,
            "downbeats": downs, "sections": sections, "lines": lines, "words": words}
    errs = validate(smap)
    if errs:
        raise Problem("The song map came out wrong, so nothing was written: " + " ".join(errs[:3]))

    # ---- write the word list first, so the map can hold its hash
    if edited and imported != words_path.resolve():  # never lose fixes made by hand in the word list
        backup = words_path.with_name("words.edited.txt")
        shutil.copy2(words_path, backup)
        files.append(backup)
        hints.append(f"{film.rel(folder, words_path)} had fixes made by hand, kept in {film.rel(folder, backup)}. Bring "
                     f"them in with: si01.py map --from manual --file {film.rel(folder, backup)}")
    said_from = WORDS_FROM.get(words_from or "", "") if words_from in ("suno", "elevenlabs", "whisper", "manual",
                                                                        "sheet") else ""
    title = data.get("title") or folder.name
    words_path.parent.mkdir(parents=True, exist_ok=True)
    words_path.write_text(word_list_text(smap, title, said_from or "from the song map", extra, untimed,
                                         guessed_over if guessed_over else ""), encoding="utf-8")
    smap["made"] = {"at": now(), "song_sha256": song_hash, "words_txt_sha256": _sha_text(words_path),
                    "from": {"words": words_from if words else None, "beats": beats_from if beats else None,
                             "sections": sections_from},
                    "beats_per_bar": per_bar, "key": got.get("key") or (old_made.get("key") if old else None),
                    "sheet": {"words": len(sheet["tokens"]), "matched": matched["matched"] if matched else 0,
                              "guessed": matched["guessed"] if matched else (len(words) if guessed_over else 0),
                              "extra": len(extra), "untimed_lines": untimed}}
    if heard_sheet:
        smap["made"]["sheet"]["written_from_heard"] = True
    if loss is not None:
        smap["made"]["loss"] = round(loss, 4)
    if steady is not None:
        smap["made"]["steady"] = steady
    if others:
        smap["made"]["other_tempi"] = [round(x, 1) for x in others]
    write_json(map_path, smap)
    files = [map_path, words_path] + files

    # ---- what to tell the person
    rel_words = film.rel(folder, words_path)
    if words and matched:
        part = (f"Words: {WORDS_FROM.get(words_from, 'from the last map')}, {matched['matched']} of "
                f"{matched['sheet_words']} sheet words matched")
        part += (f", {matched['guessed']} placed between their neighbours (marked ? in {rel_words})"
                 if matched["guessed"] else "")
        part += f", {len(extra)} heard words are not on the sheet" if extra else ""
        part += f", {len(untimed)} sheet lines got no time" if untimed else ""
        said.append(part + ".")
        if extra and len(extra) >= 4:
            hints.append("Words heard that are not on the sheet are either repeats the sheet leaves out (write every "
                         "repeat out in the lyric sheet and map again) or mishearings (leave the sheet, and fix the "
                         "marked times in words.txt by ear).")
    elif words and guessed_over:
        said.append(f"Words: no word source gave times, so all {len(words)} words of the lyric sheet are guesses in "
                    f"{rel_words} (each row ends in ?), its {_plural(len(lines), 'line')} spread over {guessed_over}. "
                    "Play the song and fix each time by ear, or by eye with si01.py map --pictures, then run: "
                    f"si01.py map --from manual --file {rel_words}")
        # faster-whisper is named only when it is not what just ran and gave no times
        hints.append(("Another word source times them all: " if source == "whisper" else
                      "A word source times them all: faster-whisper on this computer ("
                      + ("installed here: si01.py map --from whisper" if whisper_ready() else
                         f"{pip('faster-whisper')}, then si01.py map --from whisper") + "), ")
                     + "ElevenLabs alignment with its key (--from elevenlabs), or Suno's lyric alignment for a "
                       "Suno song (--from suno).")
    elif heard_sheet:
        said.append(f"Words: {len(words)} heard by faster-whisper. There was no lyric sheet, so what it heard is now "
                    f"the lyric sheet, {film.rel(folder, sheet_path)} ({_plural(len(lines), 'line', 'lines')}). "
                    "Whisper mishears sung words: show the lines to the person, fix any word they correct in that "
                    "file, and run si01.py map again. It times the fixed sheet from what was heard, with no second "
                    "listen.")
    elif words:
        why = ("there is no lyric sheet" if not sheet["tokens"] else "the lyric sheet and the heard words barely agree")
        said.append(f"Words: {len(words)} {WORDS_FROM.get(words_from, 'from the last map')}, kept as heard "
                    f"because {why}.")
        if not sheet["tokens"]:
            hints.append(f"Save the lyric sheet as {film.rel(folder, sheet_path)} (as sung, every repeat written out) "
                         "and run the map again, so the words are matched to it.")
    else:
        said.append("Words: none yet; the map holds the beat.")
        if not sheet["tokens"]:
            hints.append(f"With the lyric sheet saved as {film.rel(folder, sheet_path)} (as sung, every repeat written "
                         "out), the map puts every word in as a guess to fix by ear, until a word source times them.")
    if beats:
        bars = _bars(len(downs))
        if beats_from == "grid":
            first = beats[0]
            said.append(f"Beats: every {60 / beat_bpm:.3f} s at the {beat_bpm:g} BPM given, from {first:.3f} s"
                        + (" (found from the song's onsets; give --offset to set it yourself)" if first_found is not None else "")
                        + f", {len(beats)} beats in {bars}.")
        elif beats_from == "estimate":
            said.append(f"Beats: estimated from the song, {beat_bpm:.2f} BPM, {len(beats)} beats in {bars}"
                        + (f", first downbeat at {downs[0]:.3f} s" if downs else "")
                        + ("; the tempo seems to move, so the beats follow the song" if steady is False else "") + ".")
            if others:
                hints.append("Other tempo readings: " + ", ".join(f"{x:.1f}" for x in others) + " BPM. If the beat "
                             "feels off, give it: si01.py map --from grid --bpm N")
        else:
            said.append(f"Beats: {BEATS_FROM.get(beats_from, 'from the last map')}, {beat_bpm:.2f} BPM, "
                        f"{len(beats)} beats in {bars}.")
        if bar_hint:
            at, strong, tempo = bar_hint
            hints.append(f"The bars start where the song's sound changes most, at {at:.3f} s; its strongest beats would "
                         f"start them at {strong:.3f} s. If the first bar starts there, give it: si01.py map --from grid "
                         f"--bpm {round(tempo, 2):g} --offset {strong:.3f} --film {arg(folder)}")
    if sections:
        said.append(f"Sections: {len(sections)} from {SECTIONS_FROM.get(sections_from, 'the last map')} "
                    f"({', '.join(s['name'] or '(untitled)' for s in sections[:8])}{', ...' if len(sections) > 8 else ''}).")
    if stems:
        said.append(f"Stems: decoded {', '.join(stems)} into song/stems/.")
    if words and not guessed_over:
        hints.append(f"Play the song with {rel_words} open and check each time. Fix any there, then run: "
                     f"si01.py map --from manual --file {rel_words}")
    film.log(folder, f"Song map: {len(words)} words ({words_from or 'none'}), {len(beats)} beats ({beats_from or 'none'}), "
                     f"{len(sections)} sections ({sections_from or 'none'}).")
    result = {"map": film.rel(folder, map_path), "words_file": rel_words, "source": top,
              "from": smap["made"]["from"], "bpm": smap["bpm"], "beats": len(beats), "bars": len(downs),
              "sections": len(sections), "lines": len(lines), "words": len(words), "sheet": smap["made"]["sheet"],
              "stems": stems, "other_tempi": smap["made"].get("other_tempi", []), "guessed": bool(guessed_over)}
    if not sections and not any(s.startswith("Sections:") for s in said):
        hints.append("The lyric sheet's [Verse] and [Chorus] lines name the sections, and the sung words' times place "
                     "them: they follow once the map has word times that match the sheet." if sheet["tags"] else
                     "No sections were found: put [Verse], [Chorus] and [Bridge] lines in the lyric sheet to name them.")
    if getattr(args, "pictures", False):
        drawn = map_pictures(folder, data, smap)
        said.append(drawn["said"])
        files += drawn["files"]
        result["pictures"] = {k: drawn[k] for k in ("html", "pictures", "audio", "guessed", "quiet")}
    elif words:
        hints.append("To check the times by eye, si01.py map --pictures draws each sung line over the vocal's waveform.")
    return done(result, "\n".join(said + hints), f"si01.py where --film {arg(folder)}", files)


def _bar_hint(beats: list, low: list, downs: list, per_bar: int, tempo: float) -> tuple | None:
    """(where the bars start, where the beats with the strongest onsets would start them, the tempo) when the two
    disagree: the bars are placed where the song's sound changes most, and singing that starts just after a bar's
    first beat can pull that a beat early. None when they agree, or the song is too short to tell."""
    if len(beats) <= 2 * per_bar or not downs:
        return None
    strong = downbeats_by_strength(beats, low, per_bar)
    if strong and abs(strong[0] - downs[0]) > 0.01:
        return downs[0], strong[0], tempo
    return None


# ------------------------------------------------------------------ pictures of the map, to check the times by eye

PIC_W = 1560             # a line picture's width in pixels: a vision model sees it at full size
PIC_SIDE = 30            # the margin left and right of the waveform
PIC_HEAD = 124           # the band at the top: the line, its section and times, and how to read the picture
PIC_ROW = 50             # one row of word labels: the word, and its time under it
PIC_ROW_SHORT = 32       # a row with the word alone, for a crowded line
PIC_ROWS = 5             # the most rows of labels with times; past that the times are left out to make room
PIC_WAVE = 230           # the waveform's height
PIC_BAR = 16             # the bar under the waveform: how long each word lasts
PIC_RULER = 48           # the beats and the time ruler
PIC_RATE = 16000         # the audio is read at this rate for the pictures
PIC_WORD, PIC_TIME = 22, 15   # label sizes in pixels: the word, its time
# A word whose first 0.35 s (its length, if shorter, but at least 0.12 s) never reaches this share of the vocal stem's
# sung level (the loudness 90 percent of its 10 ms steps stay under) starts in silence. The softest word starts of a
# measured Suno song sat at 0.109 of that level and its silence near 0.002, so 0.03 leaves room on both sides.
QUIET = 0.03


def _loudness(samples, rate: int) -> list:
    """The loudness of every 10 ms of the samples (root mean square)."""
    step = max(1, rate // 100)
    return [math.sqrt(sum(map(operator.mul, b, b)) / len(b)) for b in
            (samples[i:i + step] for i in range(0, len(samples), step)) if len(b)]


def _quiet_starts(levels: list, words: list) -> list:
    """The words that start where the vocal stem is silent: their first 0.35 s never reach QUIET of its sung level."""
    if not levels:
        return []
    sung = sorted(levels)[int(0.9 * (len(levels) - 1))]
    if sung < 100:  # a silent stem says nothing about any word
        return []
    out = []
    for w in words:
        a = float(w["start"])
        d = min(0.35, max(0.12, float(w["end"]) - a))
        near = levels[int(a * 100):int((a + d) * 100) + 1]
        if near and max(near) < QUIET * sung:
            out.append(w)
    return out


def _short_clock(t: float) -> str:
    cs = int(round(max(0.0, float(t)) * 100))
    m, rest = divmod(cs, 6000)
    return f"{m}:{rest / 100:05.2f}"


def _label_rows(xs: list, widths: list, most: int) -> tuple:
    """Rows for labels that start at xs and are widths wide, none over another: row 0 sits on the waveform. Returns
    (the row of each, rows used, how many labels had to overlap one)."""
    ends: list = []
    rows, overlaps = [], 0
    for x, w in zip(xs, widths):
        r = next((i for i, e in enumerate(ends) if e <= x), None)
        if r is None:
            if len(ends) < most:
                ends.append(-1)
                r = len(ends) - 1
            else:
                r = min(range(len(ends)), key=lambda i: ends[i])
                overlaps += 1
        ends[r] = x + w
        rows.append(r)
    return rows, len(ends), overlaps


def _ruler_step(seconds: float, width: int) -> float:
    for step in (0.1, 0.2, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 30.0):
        if step / max(1e-6, seconds) * width >= 90:
            return step
    return 60.0


def _line_picture(out: Path, tmp: Path, samples, rate: int, number: int, total: int, line: dict, mine: list,
                  others: list, beats: list, downs: list, section: str, heard: str, duration: float,
                  quiet: set | None = None) -> None:
    """One sung line drawn over the audio. The waveform, the marks and the bars are drawn here pixel by pixel into a
    picture lying on its side (each row of the buffer is one column of the picture, so every vertical stroke is one
    slice), then ffmpeg stands it up and draws the words. quiet holds the id() of each word that starts in silence:
    its label sits in a red box."""
    quiet = quiet or set()
    from .checks import BOLD_EM, MONO_EM, Labels, colour, draw, rgb  # noqa: PLC0415 - only the pictures need it

    a = min([float(line["start"])] + [float(w["start"]) for w in mine])
    b = max([float(line["end"])] + [float(w["end"]) for w in mine])
    pad = min(1.0, max(0.4, 0.15 * (b - a)))
    t0, t1 = max(0.0, a - pad), min(duration, b + pad) if duration > b else b + pad
    if t1 - t0 < 1.2:
        grow = (1.2 - (t1 - t0)) / 2
        t0, t1 = max(0.0, t0 - grow), t1 + grow
    left, span = PIC_SIDE, PIC_W - 2 * PIC_SIDE

    def px(t: float) -> int:
        """The column whose stretch of sound holds the time t."""
        return left + max(0, min(span - 1, int(math.floor((t - t0) / (t1 - t0) * span))))

    # the labels: the word and its time, each to the right of its mark (or as far right as the picture allows), in
    # rows that never overlap
    texts = [str(w["w"]).strip() + ("?" if w.get("guess") else "") for w in mine]
    times = [_short_clock(float(w["start"])) for w in mine]

    def placed(widths: list) -> list:
        return [min(px(float(w["start"])) + 4, int(PIC_W - 6 - wd)) for w, wd in zip(mine, widths)]

    with_time = True
    wide = [max(len(t) * MONO_EM * PIC_WORD, len(c) * MONO_EM * PIC_TIME) + 14 for t, c in zip(texts, times)]
    xs = placed(wide)
    rows, used, over = _label_rows(xs, wide, PIC_ROWS)
    if over:
        narrow = [len(t) * MONO_EM * PIC_WORD + 12 for t in texts]
        rows2, used2, over2 = _label_rows(placed(narrow), narrow, PIC_ROWS + 3)
        if over2 < over:
            rows, used, with_time, xs = rows2, used2, False, placed(narrow)
    row_h = PIC_ROW if with_time else PIC_ROW_SHORT
    wave_top = PIC_HEAD + max(1, used) * row_h + 10
    wave_bot = wave_top + PIC_WAVE
    bar_top = wave_bot + 3
    ruler = bar_top + PIC_BAR
    height = ruler + PIC_RULER
    cy, half = (wave_top + wave_bot) // 2, PIC_WAVE // 2 - 8

    def label_y(r: int) -> int:
        return wave_top - 6 - (r + 1) * row_h

    # the column every column starts from: the bands, and the waveform's centre line
    navy, deep, line_c = rgb("navy"), rgb("deep"), rgb("line")
    column = bytearray(navy * height)
    column[wave_top * 3:bar_top * 3 + PIC_BAR * 3] = deep * (bar_top + PIC_BAR - wave_top)
    column[cy * 3:(cy + 1) * 3] = line_c
    column[(PIC_HEAD - 2) * 3:PIC_HEAD * 3] = line_c * 2
    column[(ruler - 1) * 3:ruler * 3] = line_c

    # the waveform: per column the peak (min to max), and brighter, the loudness over about 20 ms around it, so the
    # dips between sung words show even where the voice never stops
    s0 = int(t0 * rate)
    edges = [s0 + int(round(i * (t1 - t0) * rate / span)) for i in range(span + 1)]
    n = len(samples)
    reach = max(1, rate // 100)
    seg_lo, seg_hi = max(0, min(n, s0 - reach)), max(0, min(n, edges[-1] + reach))
    seg = samples[seg_lo:seg_hi]
    squares = [0, *accumulate(map(operator.mul, seg, seg))]
    peaks, louds = [], []
    for i in range(span):
        lo, hi = max(0, min(n, edges[i])), max(0, min(n, max(edges[i + 1], edges[i] + 1)))
        chunk = samples[lo:hi]
        peaks.append(max(max(chunk), -min(chunk)) if chunk else 0)
        mid = (edges[i] + edges[i + 1]) // 2
        a_, b_ = max(seg_lo, mid - reach) - seg_lo, min(seg_hi, mid + reach) - seg_lo
        louds.append(math.sqrt((squares[b_] - squares[a_]) / (b_ - a_)) if b_ > a_ else 0.0)
    ranked = sorted(peaks)
    norm = max(ranked[int(0.995 * (len(ranked) - 1))] if ranked else 0, 1)
    loud_top = max(sorted(louds)[int(0.995 * (len(louds) - 1))] if louds else 0.0, 1.0)
    silent = norm < 33  # under -60 dB of full scale: nothing is heard here
    beat_cols = {px(float(t)): 6 for t in beats if t0 <= float(t) <= t1}
    beat_cols.update({px(float(t)): 14 for t in downs if t0 <= float(t) <= t1})
    step = _ruler_step(t1 - t0, span)
    ticks = [k * step for k in range(int(math.ceil(t0 / step - 1e-9)), int(math.floor(t1 / step + 1e-9)) + 1)]
    tick_cols = {px(t) for t in ticks}
    owner = [-1] * PIC_W  # which word's bar each column shows
    for k, w in enumerate(mine):
        for x in range(px(float(w["start"])), max(px(float(w["start"])) + 2, px(float(w["end"])))):
            owner[x] = k
    peak_c, loud_c = rgb("rule"), rgb("bone2")
    bars = (rgb("brass"), rgb("bone3"))
    guess_c, tick_c, down_c = rgb("brass"), rgb("bone3"), rgb("brass")
    buf = bytearray()
    for x in range(PIC_W):
        col = bytearray(column)
        if left <= x < left + span and not silent:
            i = x - left
            hp = min(half, int(round(peaks[i] / norm * half)))
            hr = min(half, int(round(louds[i] / loud_top * half * 0.8)))
            col[(cy - hp) * 3:(cy + hp + 1) * 3] = peak_c * (2 * hp + 1)
            if hr:
                col[(cy - hr) * 3:(cy + hr + 1) * 3] = loud_c * (2 * hr + 1)
        k = owner[x]
        if k >= 0:
            w = mine[k]
            if not w.get("guess"):
                col[bar_top * 3:(bar_top + PIC_BAR - 4) * 3] = bars[k % 2] * (PIC_BAR - 4)
            elif (x // 5) % 2 == 0:
                col[bar_top * 3:(bar_top + PIC_BAR - 4) * 3] = guess_c * (PIC_BAR - 4)
        if x in beat_cols:
            tall = beat_cols[x]
            col[ruler * 3:(ruler + tall) * 3] = (down_c if tall > 6 else tick_c) * tall
        if x in tick_cols:
            col[(ruler + 16) * 3:(ruler + 23) * 3] = tick_c * 7
        buf += col

    def stroke(x: int, y0: int, y1: int, fill: bytes, dash: int = 0) -> None:
        if not 0 <= x < PIC_W:
            return
        base = x * height
        for y in range(max(0, y0), min(height, y1)):
            if not dash or (y // dash) % 2 == 0:
                buf[(base + y) * 3:(base + y + 1) * 3] = fill

    for w in others:  # the words of the lines before and after, for their place only
        if t0 <= float(w["start"]) <= t1:
            stroke(px(float(w["start"])), wave_top, wave_bot, rgb("bone3"), dash=3)
    signal = rgb("signal")
    for k, w in enumerate(mine):
        x = px(float(w["start"]))
        fill, dash = (guess_c, 6) if w.get("guess") else (signal, 0)
        stroke(x, label_y(rows[k]) + 2, wave_top, fill, dash)  # the leader up to its label
        stroke(x, wave_top, wave_bot, fill, dash)
        stroke(x + 1, wave_top, wave_bot, fill, dash)

    raw = tmp / f"line-{number}.rgb"
    raw.write_bytes(bytes(buf))
    text = Labels(tmp)
    pill = f"LINE {number} OF {total}"
    text.add(pill, left + 8, 20, 18, colour("bone"), box=colour("crimson"), border=8)
    x_after = left + 8 + int(len(pill) * MONO_EM * 18) + 30
    if section:
        text.add(section.upper(), x_after, 22, 17, colour("brass"))
    when = f"{clock(a)} to {clock(b)} · {b - a:.2f} s"
    text.add(when, f"w-tw-{left}", 21, 18, colour("bone2"))
    words_line = " ".join(str(line.get("text") or "").split())
    size = max(16, min(30, int(span / (BOLD_EM * max(1, len(words_line))))))
    if len(words_line) * BOLD_EM * size > span:
        words_line = words_line[: max(1, int(span / (BOLD_EM * size)) - 3)].rstrip() + "..."
    text.add(words_line, left, 52, size, colour("bone"), kind="bold")
    hushed = [w for w in mine if id(w) in quiet]
    legend = (f"{heard} · red: where a word starts · brass dashes: a guess · bar: how long it lasts · ticks: beats, "
              "brass on the bar" + (" · red box: silent where it starts" if hushed else ""))
    if silent:
        legend = f"{heard} is silent here · " + legend.split(" · ", 1)[1]
    text.add(legend, left, 96, min(14, int(span / (MONO_EM * len(legend)))),
             colour("signal") if silent or hushed else colour("bone3"))
    for k, w in enumerate(mine):
        y = label_y(rows[k])
        guess, hush = bool(w.get("guess")), id(w) in quiet
        text.add(texts[k], xs[k], y, PIC_WORD, colour("bone") if hush else colour("brass") if guess else colour("bone"),
                 box=colour("crimson") if hush else colour("navy", 0.88), border=3)
        if with_time:
            text.add(times[k], xs[k], y + PIC_WORD + 6, PIC_TIME, colour("bone3"), box=colour("navy", 0.88), border=2)
    for t in ticks:
        label = _short_clock(t) if step < 1 else f"{int(t // 60)}:{int(round(t % 60)):02d}"
        x = px(t) - int(len(label) * MONO_EM * 14 / 2)
        text.add(label, max(2, min(PIC_W - 2 - int(len(label) * MONO_EM * 14), x)), ruler + 26, 14, colour("bone3"))
    draw(["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{height}x{PIC_W}", "-i", str(raw)],
         ["transpose=0", text], out, f"drawing the picture of line {number}")
    raw.unlink()


_MAP_CSS = """
.how{margin-top:16px;max-width:92ch;color:var(--bone-2)}
.how ol{margin:8px 0 0;padding-left:20px}
.how li{margin:3px 0}
.how code,.how pre{color:var(--bone)}
.how pre{background:var(--band-line);padding:9px 12px;border-radius:3px;overflow-x:auto;margin:8px 0 0}
.jump{margin-top:14px;font-size:14px;color:var(--bone-2)}
.jump a{color:var(--bone)}
.part{margin:34px 0 10px;padding-bottom:6px;border-bottom:2px solid var(--ink);font-size:22px;text-transform:capitalize}
.part:first-child{margin-top:6px}
.part span{font:13px var(--mono);color:var(--ink-2);margin-left:10px;text-transform:none}
figure.line{margin:0 0 22px}
figure.line img{width:100%;border-radius:3px;border:1px solid var(--rule)}
figcaption{margin-top:6px;font-size:14px;color:var(--ink-2)}
figcaption b{color:var(--ink)}
figcaption ol{list-style:none;margin:6px 0 0;padding:0;display:flex;flex-wrap:wrap;gap:4px 12px;font:12.5px var(--mono)}
figcaption li.guess{color:var(--brass)}
figcaption li.hush{color:var(--signal);font-weight:600}
"""


def map_pictures(folder: Path, data: dict, smap: dict) -> dict:
    """song/map/NN.png for every sung line, and song/map.html with them all. Pictures of an earlier map that this one
    does not draw are removed. Returns {"html", "pictures", "audio", "guessed": [line numbers], "files", "said"}."""
    from . import board  # noqa: PLC0415 - the page every sheet shares

    folder = Path(folder)
    map_path = folder / (data["song"].get("map") or "song/map.json")
    pic_dir = map_path.with_name("map")
    html_path = map_path.with_suffix(".html")
    lines = [x for x in smap.get("lines") or [] if isinstance(x, dict)]
    words = [w for w in smap.get("words") or [] if isinstance(w, dict) and isinstance(w.get("line"), int)]
    old = {p for p in pic_dir.glob("*.png") if re.fullmatch(r"\d{2,4}\.png", p.name)} if pic_dir.is_dir() else set()
    if not (lines and words):
        for p in old:
            p.unlink()
        if html_path.exists():
            html_path.unlink()
        return {"html": "", "pictures": [], "audio": "", "guessed": [], "quiet": [], "files": [],
                "said": "Pictures: the map has no sung words yet, so there is no line to draw."}
    song_file = folder / data["song"]["file"]
    stem = stem_file(folder, "vocals")
    audio = stem or song_file
    heard = f"the vocal stem, {film.rel(folder, audio)}" if stem else f"the full mix, {film.rel(folder, audio)} (no vocal stem)"
    samples = media.pcm(audio, rate=PIC_RATE)
    quiet = {id(w) for w in _quiet_starts(_loudness(samples, PIC_RATE), words)} if stem else set()  # a mix never rests
    duration = float(smap.get("duration") or data["song"].get("duration") or len(samples) / PIC_RATE)
    sections = [x for x in smap.get("sections") or [] if isinstance(x, dict)]
    beats = [float(t) for t in smap.get("beats") or [] if isinstance(t, (int, float))]
    downs = [float(t) for t in smap.get("downbeats") or [] if isinstance(t, (int, float))]
    digits = max(2, len(str(len(lines))))
    pic_dir.mkdir(parents=True, exist_ok=True)
    made, guessed, hushed, figures, last_section = [], [], [], [], None
    by_line: dict = {}
    for w in words:
        by_line.setdefault(w["line"], []).append(w)
    with tempfile.TemporaryDirectory(prefix="si01-map-", ignore_cleanup_errors=True) as tmp:
        for li, line in enumerate(lines):
            mine = sorted(by_line.get(li, []), key=lambda w: float(w["start"]))
            if not mine:
                continue
            a, b = float(line["start"]), float(line["end"])
            part = next((s for s in sections if isinstance(s.get("start"), (int, float)) and isinstance(s.get("end"), (int, float))
                         and s["start"] <= a + 0.001 < s["end"]), None)
            section = str((part or {}).get("name") or "")
            near = [w for w in words if w["line"] != li and a - 1.0 <= float(w["start"]) <= b + 1.0]
            out = pic_dir / f"{li + 1:0{digits}d}.png"
            _line_picture(out, Path(tmp), samples, PIC_RATE, li + 1, len(lines), line, mine, near, beats, downs,
                          section, heard, duration, quiet)
            made.append(out)
            guesses = [w for w in mine if w.get("guess")]
            if guesses:
                guessed.append(li + 1)
            hushed += [(li + 1, w) for w in mine if id(w) in quiet]
            if part is not None and part is not last_section:
                figures.append(f'<h2 class="part">{board.esc(section or "untitled")}<span>from '
                               f'{clock(float(part["start"]))}</span></h2>')
            last_section = part
            chips = "".join(f'<li class="{"hush" if id(w) in quiet else "guess" if w.get("guess") else ""}">'
                            f'{_short_clock(float(w["start"]))} {board.esc(w["w"])}{"?" if w.get("guess") else ""}</li>'
                            for w in mine)
            silent_here = sum(1 for w in mine if id(w) in quiet)
            figures.append(f'<figure class="line" id="l{li + 1:0{digits}d}"><img src="{board.esc(pic_dir.name)}/'
                           f'{out.name}" alt="Line {li + 1}: {board.esc(line.get("text", ""))}" loading="lazy">'
                           f'<figcaption><b>{li + 1}</b> {board.esc(line.get("text", ""))} · {clock(a)} to {clock(b)}'
                           + (f' · {_plural(len(guesses), "guess", "guesses")}' if guesses else "")
                           + (f' · {_plural(silent_here, "word starts", "words start")} in silence' if silent_here else "")
                           + f"<ol>{chips}</ol></figcaption></figure>")
    for p in old - set(made):
        p.unlink()
    title = data.get("title") or folder.name
    rel_words = film.rel(folder, map_path.with_name("words.txt"))
    made_from = ((smap.get("made") or {}).get("from") or {}).get("words") or smap.get("source") or ""
    n_guess = sum(1 for w in words if w.get("guess"))
    jump = ""
    if hushed:
        jump += ('<p class="jump">Words that start where the vocal is silent, so their times are likely wrong: '
                 + "; ".join(f'<a href="#l{n:0{digits}d}">line {n}</a> &ldquo;{board.esc(w["w"])}&rdquo; at '
                             f'{_short_clock(float(w["start"]))}' for n, w in hushed[:40])
                 + (f"; and {len(hushed) - 40} more" if len(hushed) > 40 else "") + ".</p>")
    if guessed:
        jump += ('<p class="jump">Lines with guesses, to check first: '
                 + ", ".join(f'<a href="#l{n:0{digits}d}">{n}</a>' for n in guessed) + ".</p>")
    top = (f'<header class="top"><p class="kicker">Song map · SI-01</p><h1>{board.esc(title)}</h1>'
           f'<p class="lede">{_plural(len(made), "sung line")} and {_plural(len(words), "word")}'
           + (f" {WORDS_FROM.get(made_from, 'from the map')}" if made_from in WORDS_FROM else "")
           + (f", {_plural(n_guess, 'guess', 'guesses')}" if n_guess else "")
           + (f", {float(smap.get('bpm') or 0):g} BPM" if smap.get("bpm") else "")
           + f". Each picture shows {board.esc(heard)}.</p>"
           '<div class="how"><b>How to read a picture.</b><ol>'
           "<li>Each red line is where the map says a word starts, with the word and its time on its label. It should "
           "sit at the left edge of the word's sound: where the waveform rises.</li>"
           "<li>A brass dashed line is a guess: no time came for that word, so it sits between its neighbours.</li>"
           "<li>A word in a red box starts where the vocal stem is silent: its time is likely wrong.</li>"
           "<li>The bar under the waveform shows how long each word lasts. Grey dashes are words of the lines before "
           "and after. The ticks under it are the beats, brass on the first beat of each bar.</li>"
           f"<li>To move a word, change its time in <code>{board.esc(rel_words)}</code>, then draw the map again:</li>"
           f"</ol><pre>si01.py map --from manual --file {board.esc(rel_words)} --pictures</pre></div>{jump}</header>")
    html_path.write_text(board.page(f"Song map: {title}", top + "<main>" + "".join(figures) + "</main>", _MAP_CSS,
                                    night=True), encoding="utf-8")
    rel_pics = [film.rel(folder, p) for p in made]
    said = (f"Pictures: {film.rel(folder, html_path)} shows the {_plural(len(made), 'sung line')} over {heard}, one "
            f"picture each ({rel_pics[0]}" + (f" to {rel_pics[-1]}" if len(rel_pics) > 1 else "") + "), with a red "
            "line where each word starts. A line should sit at the left edge of its word's sound.")
    if hushed:
        said += (" These words start where the vocal stem is silent, so their times are likely wrong: "
                 + "; ".join(f'line {n} "{w["w"]}" at {_short_clock(float(w["start"]))}' for n, w in hushed[:12])
                 + (f"; and {len(hushed) - 12} more" if len(hushed) > 12 else "") + ".")
    if guessed:
        said += f" Look first at the lines with guesses: {', '.join(str(n) for n in guessed[:20])}" \
                + (" and more" if len(guessed) > 20 else "") + "."
    if not stem:
        said += " With a vocal stem (si01.py stems) the words stand out far better."
    return {"html": film.rel(folder, html_path), "pictures": rel_pics, "audio": film.rel(folder, audio),
            "guessed": guessed, "quiet": [{"line": n, "w": w["w"], "start": float(w["start"])} for n, w in hushed],
            "files": [html_path] + made, "said": said}


def _plural(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


# ------------------------------------------------------------------ the slice for a sung or talking shot

def _wav_samples(path: Path) -> int:
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes()
    except (wave.Error, EOFError, OSError):
        return int(round(media.info(path)["duration"] * SLICE_RATE))


def _lay(src: Path, out: Path, offset: int, total: int) -> tuple:
    """Write out as a 48 kHz stereo WAV of exactly total samples: offset samples of silence, then src from its first
    sample on, cut where the slice ends. Returns (the samples of src it holds, the samples of src read)."""
    offset = min(max(0, offset), total)
    keep = total - offset
    res = media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src), "-map", "a:0",
                     "-t", f"{keep / SLICE_RATE + 1.0:.6f}", "-ac", "2", "-ar", str(SLICE_RATE),
                     "-f", "s16le", "-acodec", "pcm_s16le", "-"], what=f"reading {src.name}")
    raw = res.stdout or b""
    read = len(raw) // 4
    used = min(read, keep)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SLICE_RATE)
        w.writeframes(bytes(offset * 4) + raw[: used * 4] + bytes((keep - used) * 4))
    return used, read


def _loud(x, size: int) -> list:
    """For each whole frame of size samples: is it louder than -45 dBFS."""
    floor = 32768 * 10 ** (-45 / 20)
    return [math.sqrt(sum(map(operator.mul, x[i:i + size], x[i:i + size])) / size) > floor
            for i in range(0, len(x) - size + 1, size)]


def cmd_slice(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    s = film.shot(data, args.shot)
    fps = film.frame_rate(data)
    song = folder / data["song"]["file"]
    if not song.exists():
        raise Problem(f"The song {song} is missing. Start the film from the song file: si01.py start TITLE --song FILE")
    duration = float(data["song"].get("duration") or 0.0) or media.info(song)["duration"]
    start, end = float(s.get("start") or 0.0), float(s.get("end") or 0.0)
    if end <= start:
        raise Problem(f"{s['id']} ends before it starts ({start} to {end} s). Fix its times in film.json.")
    want = (getattr(args, "stem", "") or "vocals").strip().lower()
    given = str(getattr(args, "source", "") or "").strip()  # --from: cut the slice from this file instead
    notes = []
    line_of = None
    if given:
        src = Path(given).expanduser()
        if not src.is_absolute():
            src = (folder / src) if (folder / src).exists() else src.resolve()
        if not src.is_file():
            raise Problem(f"{given} does not exist. Give the sound file to cut the slice from, such as a voice line "
                          "in voice/.")
        facts = media.info(src)
        if not facts.get("has_audio"):
            raise Problem(f"{src.name} has no sound in it.")
        what = film.rel(folder, src)
        line_of = next((x for x in data.get("lines") or [] if isinstance(x, dict) and isinstance(x.get("file"), str)
                        and x["file"] and (folder / x["file"]).resolve() == src.resolve()), None)
        if line_of is not None and str(line_of.get("shot") or s["id"]) != s["id"]:
            notes.append(f"{what} is the voice take of line {line_of.get('id')}, which film.json gives to "
                         f"{line_of.get('shot')}, not to {s['id']}.")
    elif want in ("mix", "song", "full"):
        src, what = song, "the full mix"
    else:
        src = stem_file(folder, want)
        if src is not None:
            what = f"the {src.stem} stem"
        elif want in ("vocals", "vocal", "voice", "vox"):
            src, what = song, "the full mix"
            notes.append("There is no vocal stem in song/stems/, so this slice is from the full mix. A lip-sync model "
                         "follows a clean vocal better: save the vocal stem as song/stems/vocals.wav (Suno's stems, or "
                         "a stem separator such as Demucs) and slice again.")
        else:
            d = folder / "song" / "stems"
            have = sorted(p.stem for p in d.iterdir() if p.suffix.lower() in media.AUDIO_EXT
                          and not p.name.startswith(".")) if d.is_dir() else []
            raise Problem(f"There is no {want} stem in song/stems/. "
                          + (f"Stems there: {', '.join(have)}." if have else "There are no stems yet."))
    if s.get("kind") not in ("sung", "talk"):
        notes.append(f"{s['id']} is not a sung or talking shot (its kind is {s.get('kind') or 'not set'}); slices "
                     "are for those, so check its kind in film.json.")
    f0 = max(0, math.floor((start - HANDLE) * fps + 1e-6))
    f1 = min(math.ceil((end + HANDLE) * fps - 1e-6), math.ceil(duration * fps - 1e-6))
    if f1 - f0 < 1:
        raise Problem(f"{s['id']} lies outside the song ({duration:.2f} s long).")
    t0, t1 = f0 / fps, f1 / fps
    s0, s1 = int(round(t0 * SLICE_RATE)), int(round(t1 * SLICE_RATE))
    n = s1 - s0
    out = folder / "song" / "slices" / f"{s['id']}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    lead = int(round(start * fps)) - f0
    tail = f1 - int(round(end * fps))
    if given:  # the file's first sample on the shot's first frame, on the slice's own sample grid
        used, read = _lay(src, out, int(round((f0 + lead) / fps * SLICE_RATE)) - s0, n)
    else:
        media.ffmpeg(["-i", str(src), "-map", "a:0", "-af",
                      f"aresample={SLICE_RATE},asetpts=N/SR/TB,atrim=start_sample={s0}:end_sample={s1},"
                      f"asetpts=PTS-STARTPTS,apad=whole_len={n}",
                      "-ac", "2", "-ar", str(SLICE_RATE), "-c:a", "pcm_s16le"] + media.strip_meta() + [str(out)],
                     what=f"cutting the slice for {s['id']}")
    got = _wav_samples(out)
    if got != n:
        raise Problem(f"The slice for {s['id']} came out {got} samples long instead of {n}. Run it again; if it "
                      "repeats, the stem file may be damaged.")
    smap = read_json(folder / (data["song"].get("map") or "song/map.json"), default={})
    inside = [] if given else \
        [w for w in (smap.get("words") or []) if isinstance(w, dict) and _num(w.get("end")) is not None
         and _num(w["end"]) > t0 and _num(w.get("start")) is not None and _num(w["start"]) < t1]
    first = None
    if inside:
        w = min(inside, key=lambda x: _num(x["start"]))
        first = {"w": w.get("w", ""), "at": r3(_num(w["start"]) - t0), "song_time": r3(_num(w["start"]))}
    heard, span = None, None
    if given or "vocal" in what:
        x = media.pcm(out, rate=8000)
        flags = _loud(x, 400)  # 50 ms steps
        heard = round(sum(flags) / len(flags), 3) if flags else 0.0
        if given:
            on = [i for i, f in enumerate(_loud(x, 80)) if f]  # 10 ms steps
            span = (on[0] * 0.01, (on[-1] + 1) * 0.01) if on else None
    record = {"shot": s["id"], "kind": s.get("kind", ""), "file": film.rel(folder, out), "from": film.rel(folder, src),
              "start": r3(t0), "end": r3(t1), "fps": fps, "start_frame": f0, "end_frame": f1, "frames": f1 - f0,
              "lead_frames": lead, "tail_frames": tail, "sample_rate": SLICE_RATE, "samples": n,
              "first_word": first, "vocal_heard": heard, "made": now()}
    at = lead / fps  # where the shot starts in the slice
    if given:
        whole = max(read, int(round(float(facts.get("duration") or 0.0) * SLICE_RATE)))
        record.update({"line": str(line_of.get("id") or "") if line_of else "", "laid_at": r3((f0 + lead) / fps),
                       "source_seconds": r3(whole / SLICE_RATE),
                       "left_out": r3((whole - used) / SLICE_RATE) if read > used else 0.0,
                       "sound": {"from": r3(max(0.0, span[0] - at)), "to": r3(span[1] - at)} if span else None})
    write_json(out.with_suffix(".json"), record)
    length = (f1 - f0) / fps
    if given:
        shot_len = (int(round(end * fps)) - int(round(start * fps))) / fps
        line = [f"Cut {record['file']} from {what}: the file starts on the shot's first frame, {record['laid_at']:.3f} s "
                f"in the song, in a slice from {t0:.3f} to {t1:.3f} s of the song, {f1 - f0} frames at {fps:g} fps "
                f"({lead} before the shot starts, {tail} after it ends)."] + notes
        if record["left_out"] > 0:
            line.append(f"The file runs {record['source_seconds']:.2f} s and {used / SLICE_RATE:.2f} s of it fits "
                        f"between the shot's start and the slice's end, so its last {record['left_out']:.2f} s is "
                        "left out: lengthen the shot, or shorten the line.")
        if record["sound"] is None:
            line.append("Nothing in the slice is louder than -45 dBFS, so a talking take has no line to follow.")
        else:
            line.append(f"Its sound is heard from {record['sound']['from']:.2f} s to {record['sound']['to']:.2f} s "
                        f"after the shot starts, and the shot is {shot_len:.2f} s long.")
            if record["sound"]["to"] > shot_len + 0.05:
                line.append("It is still heard after the shot ends, and the cut plays only the shot's frames: "
                            "lengthen the shot, or the end of the line is lost.")
    else:
        line = [f"Cut {record['file']} from {what}: {t0:.3f} to {t1:.3f} s of the song, {f1 - f0} frames at {fps:g} "
                f"fps ({lead} before the shot starts, {tail} after it ends)."] + notes
        if first is None:
            line.append("The song map has no sung word inside this slice." if smap.get("words") else
                        "The song map has no word times yet, so the first sung word is not known (si01.py map).")
        elif first["at"] < 0:
            line.append(f"The slice starts inside the word \"{first['w']}\", which began {-first['at']:.3f} s earlier.")
        else:
            line.append(f"The first sung word, \"{first['w']}\", comes {first['at']:.3f} s into the slice"
                        + (" (less than 0.1 s, so the model may start on the word)" if first["at"] < 0.1 else "") + ".")
    if heard is not None and heard < 0.1:
        line.append(f"The {'line' if given else 'vocal'} is heard in only {heard * 100:.0f} % of the slice, so a "
                    "lip-sync take has little to follow.")
    if length < LIP_SYNC_MIN:
        line.append(f"MiniMax H3 Max Lip Sync needs at least {LIP_SYNC_MIN:g} s of audio; this slice is {length:.2f} s.")
    line.append(f"A take made from it starts {lead} frames before the shot; the slice start is written in "
                f"{film.rel(folder, out.with_suffix('.json'))}.")
    film.log(folder, f"Sliced {s['id']}: {t0:.3f} to {t1:.3f} s from {what}.")
    kind = s.get("kind")
    film_arg = arg(folder)
    nxt = (f"si01.py order {kind} --shots {s['id']} --film {film_arg}" if kind in ("sung", "talk")
           else f"si01.py where --film {film_arg}")
    if not given and kind == "talk":  # a talking shot whose line is listed: its slice comes from the line's take
        x = next((x for x in data.get("lines") or [] if isinstance(x, dict) and str(x.get("shot") or "") == s["id"]), None)
        f = x.get("file") if x is not None else None
        if x is not None and isinstance(f, str) and f and (folder / f).exists():
            line.append(f"Line {x.get('id')} of this shot has its voice take picked, {f}: cut the slice from it, so "
                        "the talking take follows the line.")
            nxt = f"si01.py slice {s['id']} --from {arg(f)} --film {film_arg}"
        elif x is not None:
            line.append(f"Line {x.get('id')} of this shot has no voice take picked yet: make it and pick it, then cut "
                        "the slice from it with --from.")
            nxt = f"si01.py order voice --shots {x.get('id')} --film {film_arg}"
    return done(record, " ".join(line), nxt, [out, out.with_suffix(".json")])
