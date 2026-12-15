"""Checks one still, take, sung or talking take, cut, delivery file or sound, and says what is wrong in plain words.

`si01.py check FILE` sends pictures, videos and sounds here; prompts go to the word check in si01.py. The kind comes
from --kind when given, else from where the file sits in the film folder (out/ is delivery, cut/ is a cut, takes/
and drop/ hold takes) and from the shot film.json names for it. --shot and --film are read when the command line
passes them.

Every finding is {"level": "fail" | "warn" | "info", "message": "..."}. A fail will look or sound wrong in the film,
a warn needs a look, and info is a measured fact. Flashes and jolts are reported as information and never fail.

How the measures work (standard library and ffmpeg, no GPU):
- Pictures are read as small grey frames (ffmpeg's format=gray, 0 to 255). A frame that repeats the one before it
  differs by under 0.15 on average and by 8 levels at most. Real motion, even a slow push in, differs by 0.25 or
  more on average and by 10 levels or more somewhere. Two frozen stretches split by one keyframe refresh count as one.
- Sound is read as a loudness envelope at 1 kHz: the square root of the mean level in each millisecond, decoded at
  8 kHz. Two envelopes are lined up by normalised cross-correlation, first in 10 ms steps over the whole range, then
  in 1 ms steps around the best fit. The match (0 to 1) says how alike they are at that lag.
- A sung take's lag is its own sound against the shot's slice (song/slices/SHOT.wav). The slice is found in the song
  the same way, so the words in song/map.json land on the take's own frames for the mouth strip.

Every take checked also gets a take strip, takes/NAME-strip.jpg (beside the take when no film holds it): the take at
0, 25, 50 and 75 percent of its frames and at its last frame, each tile labelled with its time and frame number and
marked when the cut does not use it, plus a cell with the take's facts. An agent that can see pictures, or a person,
judges her look across the take from it. Sung and talking takes get their mouth strip as well. The labels are drawn
by an ffmpeg that runs inside a temporary folder holding the text and a copy of the font under short ASCII names, so
a user folder spelled in other letters draws them too; an ffmpeg that cannot draw text gives the strips without
labels, and the check says so.

Other modules may import frame_stats, held_runs, black_runs, flashes, envelope, find_lag, offset_against, locate,
mouth_strip, take_strip, mp4_boxes, and the drawing helpers COLOURS, colour, rgb, font_file, Labels and draw.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import struct
import tempfile
import textwrap
from itertools import accumulate
from operator import mul, sub
from pathlib import Path

from . import film as film_mod
from . import media
from .out import Problem, arg, done, r3, read_json

# What the measures call the same, black, frozen or a flash. Levels are grey levels from 0 to 255.
SAME_MEAN = 0.15        # a repeated frame: mean difference from the frame before under this...
SAME_PEAK = 8           # ...and no pixel off by more than this
BLIP_MEAN = 1.0         # a keyframe refresh between two frozen stretches measures under this
DARK_LEVEL = 24         # a pixel under this level counts as black
BLACK_SHARE = 0.98      # a frame with this share of black pixels is a black frame
FLASH_STEP = 40.0       # a flash: the mean level jumps up by this much and falls back within a third of a second
FREEZE_FAIL = 0.5       # seconds of one held picture, inside the part the cut uses, that fail a take
FREEZE_WARN = 0.15      # seconds that need a look
PIXELS = 14400          # grey pixels per frame for the frame measures (160x90 at 16:9)...
MIN_PIXELS = 2304       # ...never fewer than this...
BUDGET = 64_000_000     # ...and about this many bytes of grey frames in all, so a long cut stays light
MATCH_TRUST = 0.6       # a lag with a weaker match than this is not trusted
STRIP_WIDTH = 1920      # the mouth strip's width in pixels, and the take strip's
STRIP_MAX = 36          # the most tiles a mouth strip shows
STRIP_AT = (0.0, 0.25, 0.5, 0.75)  # the take strip's frames: at these shares of the take, then its last frame
STRIP_PAD = 6           # pixels between and around the take strip's tiles
ENV_RATE = 1000         # envelope values per second
MOVING = ("shot", "sung", "talk")
KINDS = {"still": "still", "sheet": "still", "picture": "still", "shot": "take", "take": "take", "sung": "sung", "talk": "sung",
         "cut": "cut", "deliver": "delivery", "delivery": "delivery", "master": "delivery", "sound": "sound",
         "audio": "sound"}

_ABS = [i if i < 256 else 511 - i for i in range(511)]          # |d| for d from -255 to 255, by list index
_DARK = bytes(1 if v < DARK_LEVEL else 0 for v in range(256))
_PASSTHROUGH: list = []                                          # the ffmpeg option that keeps every frame as is


# ------------------------------------------------------------------ small helpers

def _plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def _ratio(w: int, h: int) -> str:
    g = math.gcd(int(w), int(h)) or 1
    a, b = int(w) // g, int(h) // g
    return f"{a}:{b}" if max(a, b) <= 32 else f"{w / h:.2f}:1"


def _median(values) -> float:
    v = sorted(values)
    if not v:
        return 0.0
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def _quote(text: str, limit: int = 60) -> str:
    t = " ".join(str(text).split())
    return '"' + (t if len(t) <= limit else t[: limit - 3] + "...") + '"'


def _filter_path(p: Path) -> str:
    """A path written so ffmpeg's filter graph reads it whole, on any system: the kit's one escaper."""
    return media.filter_value(Path(p).resolve())


def _fps_of(text: str) -> float:
    try:
        num, _, den = str(text or "0/0").partition("/")
        return float(num) / float(den or 1) if float(den or 1) else 0.0
    except ValueError:
        return 0.0


def _arg(p) -> str:
    """A path as one argument a person can paste into a shell (out.arg)."""
    return arg(p)


# ------------------------------------------------------------------ frames

def _analysis_size(width: int, height: int, frames_hint: int = 0) -> tuple[int, int]:
    px = PIXELS if frames_hint <= 0 else max(MIN_PIXELS, min(PIXELS, int(BUDGET / frames_hint)))
    aspect = (width / height) if width and height else 16 / 9
    w = max(16, int(round(math.sqrt(px * aspect))))
    h = max(16, int(round(px / w)))
    return w, h


def _raw_frames(path, w: int, h: int, frames: int | None = None) -> bytes:
    """Every decoded frame of the first video stream as w x h grey bytes, none added and none dropped."""
    base = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(path), "-map", "0:v:0"]
    if frames:
        base += ["-frames:v", str(int(frames))]
    base += ["-vf", f"scale={w}:{h}:flags=area,format=gray"]
    options = _PASSTHROUGH[:1] or [["-fps_mode", "passthrough"], ["-vsync", "passthrough"]]
    for i, opt in enumerate(options):
        try:
            res = media.run(base + opt + ["-f", "rawvideo", "-"], what=f"reading the frames of {Path(path).name}")
        except Problem as exc:
            if i + 1 < len(options) and "fps_mode" in str(exc):  # ffmpeg before 5.1 knows only -vsync
                continue
            raise
        if not _PASSTHROUGH:
            _PASSTHROUGH.append(opt)
        return res.stdout or b""
    return b""


def frame_stats(path, width: int, height: int, frames_hint: int = 0) -> dict:
    """Per frame: the mean grey level and the share of black pixels. Per pair of neighbouring frames: the mean and
    the largest difference. diff[i] and peak[i] compare frame i with frame i + 1."""
    w, h = _analysis_size(width, height, frames_hint)
    raw = _raw_frames(path, w, h)
    n = w * h
    count = len(raw) // n
    means, dark, diffs, peaks = [], [], [], []
    prev = None
    for i in range(count):
        fr = raw[i * n:(i + 1) * n]
        means.append(sum(fr) / n)
        dark.append(fr.translate(_DARK).count(1) / n)
        if prev is not None:
            d = bytes(map(_ABS.__getitem__, map(sub, fr, prev)))
            diffs.append(sum(d) / n)
            peaks.append(max(d))
        prev = fr
    return {"frames": count, "size": [w, h], "mean": means, "dark": dark, "diff": diffs, "peak": peaks}


def held_runs(stats: dict) -> list:
    """Stretches that show one picture: [(first frame, frames)], longest stretches whole even across a keyframe."""
    same = [d < SAME_MEAN and p <= SAME_PEAK for d, p in zip(stats["diff"], stats["peak"])]
    runs, i = [], 0
    while i < len(same):
        if same[i]:
            j = i
            while j < len(same) and same[j]:
                j += 1
            runs.append([i, j - i])  # pairs i .. j-1, so frames i .. j show one picture
            i = j
        else:
            i += 1
    merged: list = []
    for r in runs:
        if merged:
            p = merged[-1]
            if r[0] == p[0] + p[1] + 1 and p[1] >= 3 and r[1] >= 3 and stats["diff"][r[0] - 1] < BLIP_MEAN:
                p[1] += 1 + r[1]
                continue
        merged.append(r)
    return [(s, c + 1) for s, c in merged]


def black_runs(stats: dict) -> list:
    runs, start = [], None
    for i, share in enumerate(stats["dark"]):
        if share >= BLACK_SHARE:
            if start is None:
                start = i
        elif start is not None:
            runs.append((start, i - start))
            start = None
    if start is not None:
        runs.append((start, len(stats["dark"]) - start))
    return runs


def flashes(stats: dict, fps: float) -> list:
    """Frames where the picture jumps brighter and falls back within a third of a second."""
    means, out, span = stats["mean"], [], max(2, int(round(fps / 3)))
    i = 1
    while i < len(means):
        if means[i] - means[i - 1] >= FLASH_STEP:
            ahead = means[i:i + span + 1]
            top = max(ahead)
            if min(ahead[ahead.index(top):]) <= top - FLASH_STEP:
                out.append(i)
                i += span
                continue
        i += 1
    return out


def _cadence(runs: list, pairs: int, fps: float) -> tuple[int, int, float]:
    """(frames that repeat the one before in short holds of two or three, frame pairs outside long frozen
    stretches, how many times a second the picture really changes there)."""
    short = sum(c - 1 for _, c in runs if c <= 3)
    moving = pairs - sum(c - 1 for _, c in runs if c > 3)
    rate = fps * (moving - short) / moving if moving > 0 else 0.0
    return short, moving, rate


def _first_frames(stats: dict) -> tuple[int | None, list, float]:
    """A jolt in the first frames: (the pair that jumps or None, the first three changes, the usual change after)."""
    d, p = stats["diff"], stats["peak"]
    if len(d) < 4:  # too short to say what the usual change is
        return None, [], 0.0
    moving = [x for x, pk in zip(d[3:27], p[3:27]) if not (x < SAME_MEAN and pk <= SAME_PEAK)]
    ref = _median(moving)  # the usual change over the next second, repeated frames left out
    first = d[:3]
    for k, v in enumerate(first):
        if v >= 2 * ref and v - ref >= 1.5:
            return k, first, ref
    return None, first, ref


# ------------------------------------------------------------------ sound

def envelope(path, start: float | None = None, duration: float | None = None) -> list:
    """The loudness envelope at 1 kHz: the square root of the mean level of each millisecond, decoded at 8 kHz."""
    s = media.pcm(path, rate=8000, start=start, duration=duration)
    return [math.sqrt(sum(map(abs, s[i:i + 8])) * 0.125) for i in range(0, len(s) - 7, 8)]


def _pool(x: list, k: int) -> list:
    return [sum(x[i:i + k]) / k for i in range(0, len(x) - k + 1, k)]


def _scores(a: list, b: list, lags, min_overlap: int) -> list:
    """Normalised cross-correlation of a[i] with b[i - lag] over their overlap, for each lag: [(score, lag)]."""
    pa, qa = [0.0, *accumulate(a)], [0.0, *accumulate(map(mul, a, a))]
    pb, qb = [0.0, *accumulate(b)], [0.0, *accumulate(map(mul, b, b))]
    na, nb, out = len(a), len(b), []
    for lag in lags:
        i0, i1 = max(0, lag), min(na, nb + lag)
        m = i1 - i0
        if m < min_overlap:
            continue
        j0 = i0 - lag
        sa, sb = pa[i1] - pa[i0], pb[j0 + m] - pb[j0]
        va = (qa[i1] - qa[i0]) - sa * sa / m
        vb = (qb[j0 + m] - qb[j0]) - sb * sb / m
        if va <= 1e-9 or vb <= 1e-9:
            out.append((0.0, lag))
            continue
        dot = sum(map(mul, a[i0:i1], b[j0:j0 + m]))
        out.append(((dot - sa * sb / m) / math.sqrt(va * vb), lag))
    return out


def find_lag(a: list, b: list, lo: float = -1.0, hi: float = 1.0, min_overlap: float = 0.5,
             rate: int = ENV_RATE, prior: float | None = None, pull: float = 0.1) -> dict | None:
    """The shift in seconds that lines envelope a up with envelope b: a at time t sounds like b at time t - lag, so
    a positive lag means a is late. Searched from lo to hi; the overlap must span min_overlap of the shorter one.

    Where the sound repeats in step (a bare beat), fits a beat apart score alike. Then the fit nearest `prior` wins:
    each second away from it takes `pull` off the match, too little to beat a fit that is clearly better.
    Returns {"lag", "match", "second": the best other fit 60 ms or more away as {"lag", "match"}, "even": true when
    that other fit scores within 0.01 of the best}, or None."""
    k = max(1, rate // 100)
    ca, cb = _pool(a, k), _pool(b, k)
    if not ca or not cb:
        return None
    mo = max(5, int(min_overlap * min(len(ca), len(cb))))
    coarse = _scores(ca, cb, range(math.floor(lo * rate / k), math.ceil(hi * rate / k) + 1), mo)
    if not coarse:
        return None

    def weighed(s, step):
        return s[0] - (pull * abs(s[1] * step / rate - prior) if prior is not None else 0.0)

    best = max(coarse, key=lambda s: weighed(s, k))
    far = [s for s in coarse if abs(s[1] - best[1]) * k * 1000 >= 60 * rate]
    second = max(far) if far else None
    centre = best[1] * k
    fine = _scores(a, b, range(max(math.floor(lo * rate), centre - 2 * k), min(math.ceil(hi * rate), centre + 2 * k) + 1),
                   mo * k)
    top = max(fine, key=lambda s: weighed(s, 1)) if fine else (best[0], centre)
    return {"lag": round(top[1] / rate, 3), "match": round(max(0.0, top[0]), 3),
            "second": {"lag": round(second[1] * k / rate, 3), "match": round(max(0.0, second[0]), 3)} if second else None,
            "even": bool(second and second[0] >= best[0] - 0.01)}


def offset_against(a_path, b_path, a_start: float = 0.0, b_start: float = 0.0, duration: float | None = None,
                   max_lag: float = 1.5, min_overlap: float = 0.6, prior: float = 0.0, pull: float = 0.1) -> dict | None:
    """How late the sound of a_path from a_start is against b_path from b_start, in seconds (find_lag's shape).
    Among fits that score alike, the one nearest `prior` seconds wins."""
    a = envelope(a_path, start=a_start or None, duration=duration)
    if not a:
        return None
    b0 = max(0.0, b_start - max_lag)
    off = b_start - b0
    b = envelope(b_path, start=b0 or None, duration=len(a) / ENV_RATE + off + max_lag)
    r = find_lag(a, b, lo=-max_lag - off, hi=max_lag - off, min_overlap=min_overlap, prior=prior - off, pull=pull)
    if not r:
        return None
    r["lag"] = round(r["lag"] + off, 3)
    if r["second"]:
        r["second"]["lag"] = round(r["second"]["lag"] + off, 3)
    return r


def locate(piece: list, ref, around: float, before: float = 3.0, after: float = 0.5,
           expect: float | None = None) -> dict | None:
    """Where an envelope sits in a longer sound, searched from `before` seconds ahead of `around` to `after` past
    it: {"start": seconds in ref, "match", "even"}. Among fits that score alike, the one nearest `expect` wins."""
    w0 = max(0.0, around - before)
    win = envelope(ref, start=w0 or None, duration=(around + after - w0) + len(piece) / ENV_RATE)
    r = find_lag(win, piece, lo=-0.5, hi=around + after - w0, min_overlap=0.7,
                 prior=(around if expect is None else expect) - w0)
    if not r:
        return None
    return {"start": round(w0 + r["lag"], 3), "match": r["match"], "even": r["even"]}


def _onsets(env: list, limit: int = 16) -> list:
    """Times where sound starts after a quieter moment, from an envelope: at most `limit`, 150 ms apart or more."""
    coarse = _pool(env, 10)
    if not coarse:
        return []
    top = max(coarse)
    if top <= 0:
        return []
    level = top * 0.35
    out, last = [], -1.0
    for i in range(1, len(coarse)):
        t = i / 100
        if coarse[i] >= level > coarse[i - 1] and t - last >= 0.15:
            out.append(t)
            last = t
    if len(out) > limit:
        step = len(out) / limit
        out = [out[int(i * step)] for i in range(limit)]
    return out


# ------------------------------------------------------------------ the mouth strip

def _fonts() -> list:
    here = Path(__file__).resolve().parent.parent / "fonts"
    kit = sorted((p for p in here.glob("*") if p.suffix.lower() in (".ttf", ".otf", ".woff2", ".woff")),
                 key=lambda p: (p.suffix.lower() not in (".ttf", ".otf"), "mono" in p.name.lower(), p.name)) \
        if here.is_dir() else []
    system = [Path(p) for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                                "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
                                "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf")]
    return kit + [p for p in system if p.exists()]


def mouth_strip(take, out_path, picks: list, fps: float, frames: int, width: int, height: int) -> list:
    """A contact sheet of the take at given moments. picks: [(label, take seconds)]. Writes out_path (JPEG) and
    returns the tiles drawn: [{"label", "frame", "labelled"}]. Two picks on one frame share a tile. ffmpeg runs
    inside a temporary folder that holds the labels and a copy of the font under short ASCII names."""
    tiles: list = []
    for label, t in picks:
        k = int(round(t * fps))
        if 0 <= k < frames:
            if tiles and tiles[-1]["frame"] == k:
                tiles[-1]["label"] += " / " + label
            else:
                tiles.append({"label": label, "frame": k})
    if not tiles:
        return []
    if len(tiles) > STRIP_MAX:
        step = len(tiles) / STRIP_MAX
        tiles = [tiles[int(i * step)] for i in range(STRIP_MAX)]
    cols = len(tiles) if len(tiles) <= 4 else (4 if len(tiles) <= 16 else 6)
    rows = -(-len(tiles) // cols)
    tile_w = (STRIP_WIDTH // cols) // 2 * 2
    tile_h = max(2, int(round(tile_w * height / max(1, width) / 2)) * 2)
    size = max(14, tile_h // 11)
    pick = "+".join(f"eq(n,{t['frame']})" for t in tiles)
    head = [f"select='{pick}'", "setpts=N/TB", f"scale={tile_w}:{tile_h}:flags=bicubic"]
    tail = [f"tile={cols}x{rows}:padding=4:color=0x202020"]
    out_path = Path(os.path.abspath(out_path))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="si01-strip-"))
    labelled = False
    try:
        for i, t in enumerate(tiles):
            media.write_text(tmp / f"l{i:02d}.txt", t["label"])
        tries: list = []
        if "drawtext" in media.filters():
            fonts = _fonts()
            name = media.font_in(tmp, fonts[0], "label" + fonts[0].suffix) if fonts else ""
            if name:
                tries.append(f"fontfile={name}:")
            tries.append("")  # the system's default font, where ffmpeg was built with fontconfig
        tries.append(None)  # no labels
        last = None
        for font in tries:
            labels = [] if font is None else [
                f"drawtext={font}textfile=l{i:02d}.txt:expansion=none:enable='eq(n,{i})'"
                f":x=10:y=h-th-12:fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw={max(4, size // 3)}"
                for i in range(len(tiles))]
            try:
                media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i",
                           os.path.abspath(take), "-vf", ",".join(head + labels + tail), "-frames:v", "1", "-q:v", "3",
                           "-update", "1"] + media.strip_meta() + [str(out_path)], what="drawing the mouth strip",
                          cwd=tmp)
                labelled = font is not None
                break
            except Problem as exc:
                last = exc
        else:
            raise last or Problem("ffmpeg could not draw the mouth strip.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for t in tiles:
        t["labelled"] = labelled
    return tiles


# ------------------------------------------------------------------ drawn pictures: the site's colours and fonts

# The site's colours: her navy for the ground, bone for the words, brass and the red signal for marks.
COLOURS = {"navy": "14151e", "deep": "0b0c12", "line": "2a2c3f", "rule": "4a4d68", "bone": "f4eee4",
           "bone2": "b5ab9b", "bone3": "8a8172", "brass": "c4956b", "signal": "ff4d5e", "crimson": "a32433",
           "dark": "140d04"}
MONO_EM = 0.6           # JetBrains Mono's advance in ems, so a mono label's width is known before it is drawn
BOLD_EM = 0.56          # Archivo Bold's average advance in ems, with room to spare (measured 0.52 on mixed text)
_KIT_FONTS = {"bold": ("Archivo-Bold.ttf",), "semibold": ("Archivo-SemiBold.ttf", "Archivo-Bold.ttf"),
              "mono": ("JetBrainsMono-Regular.ttf",)}
_SYSTEM_FONTS = {
    "bold": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
             "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    "mono": ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf",
             "/System/Library/Fonts/Supplemental/Courier New.ttf", "/Library/Fonts/Courier New.ttf",
             "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/cour.ttf"),
}
_SYSTEM_FONTS["semibold"] = _SYSTEM_FONTS["bold"]


def colour(name: str, alpha: float | None = None) -> str:
    """A site colour as ffmpeg writes it (0xRRGGBB), with @alpha when given."""
    return "0x" + COLOURS.get(name, name).lstrip("#") + (f"@{alpha:g}" if alpha is not None else "")


def rgb(name: str) -> bytes:
    """A site colour as three bytes, for pictures drawn pixel by pixel."""
    return bytes.fromhex(COLOURS.get(name, name).lstrip("#"))


def font_file(kind: str = "mono") -> Path | None:
    """A font for drawn labels: the kit's own (Archivo Bold or SemiBold, JetBrains Mono), else a system font of the
    same kind, else None (ffmpeg's own default font)."""
    here = Path(__file__).resolve().parent.parent / "fonts"
    for name in _KIT_FONTS.get(kind, _KIT_FONTS["mono"]):
        if (here / name).is_file():
            return here / name
    return next((Path(p) for p in _SYSTEM_FONTS.get(kind, ()) if Path(p).is_file()), None)


class Labels:
    """Text for ffmpeg's drawtext. Each text is written to its own file, so no text needs escaping. draw() runs ffmpeg
    inside the Labels' folder, where the text files and a copy of each font have short ASCII names: a font opened by
    its full path through a user folder spelled in other letters fails on Windows."""

    def __init__(self, tmp: Path):
        self.tmp = Path(tmp)
        self.rows: list = []

    def add(self, text, x, y, size: float, fill: str, kind: str = "mono", box: str = "", border: int = 0,
            enable: str = "") -> None:
        """One text at x, y (numbers, or drawtext expressions without commas), size in pixels, fill and box as
        colour() gives them; enable draws it on one frame only, such as eq(n,3)."""
        text = " ".join(str(text).split())
        if not text:
            return
        path = self.tmp / f"label-{id(self)}-{len(self.rows):04d}.txt"
        media.write_text(path, text)
        self.rows.append((path, x, y, max(6, int(size)), fill, kind, box, int(border), enable))

    def filters(self, mode: str, work=None) -> list:
        """The drawtext filters in mode "kit" (the kit's fonts, else the system's), "default" (ffmpeg's own font) or
        "none" (no text at all). With work, the folder ffmpeg runs in, files there are named by their short names and
        each font is copied in; else every file is named by its full path."""
        if mode == "none":
            return []
        here = Path(work) if work is not None else None
        out = []
        for path, x, y, size, fill, kind, box, border, enable in self.rows:
            font = font_file(kind) if mode == "kit" else None
            if font is not None and here is not None:
                name = media.font_in(here, font, f"label-{kind}{font.suffix}")
                face = [f"fontfile={name}"] if name else []
            else:
                face = [f"fontfile={_filter_path(font)}"] if font else []
            inside = here is not None and path.parent == here
            text = f"textfile={path.name}" if inside else f"textfile={_filter_path(path)}"
            opts = face + [text, "expansion=none", f"x={x}", f"y={y}", f"fontsize={size}", f"fontcolor={fill}"]
            if box:
                opts += ["box=1", f"boxcolor={box}", f"boxborderw={max(0, border)}"]
            if enable:
                opts.append(f"enable='{enable}'")
            out.append("drawtext=" + ":".join(opts))
        return out


def _full_inputs(inputs: list) -> list:
    """Input options with every file a full path, so ffmpeg finds it from inside a work folder. A lavfi source (a
    colour, a graph) is not a file and stays as it is."""
    out, fmt = [], None
    items = [str(x) for x in inputs]
    for i, x in enumerate(items):
        before = items[i - 1] if i else ""
        if before == "-f":
            fmt = x
        elif before == "-i":
            if fmt != "lavfi" and not Path(x).is_absolute():
                x = os.path.abspath(x)
            fmt = None
        out.append(x)
    return out


def draw(inputs: list, chain: list, out_path, what: str, extra: list | tuple = ()) -> bool:
    """One picture from ffmpeg: `inputs` are its input options, `chain` its filters in order, where a Labels stands
    for its text. The text is drawn in the kit's fonts, else in ffmpeg's default font, else left out when this ffmpeg
    cannot draw text. ffmpeg runs inside the first Labels' folder, with its inputs and out_path as full paths. True
    when the text was drawn."""
    labels = [x for x in chain if isinstance(x, Labels)]
    has_text = any(x.rows for x in labels)
    work = labels[0].tmp if labels else None
    modes = (["kit", "default"] if has_text and "drawtext" in media.filters() else []) + ["none"]
    inputs = _full_inputs(inputs) if work is not None else [str(x) for x in inputs]
    dest = os.path.abspath(out_path) if work is not None else str(out_path)
    last = None
    for mode in modes:
        parts: list = []
        for x in chain:
            parts += x.filters(mode, work) if isinstance(x, Labels) else ([x] if x else [])
        try:
            # -update 1: one picture under the name as given, so a %d in a folder's name is never read as a pattern
            media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"] + inputs
                      + (["-vf", ",".join(parts)] if parts else []) + ["-frames:v", "1", "-update", "1"] + list(extra)
                      + media.strip_meta() + [dest], what=what, cwd=work)
            return mode != "none" and has_text
        except Problem as exc:
            last = exc
    raise last or Problem(f"ffmpeg could not finish {what}.")


def take_strip(take, out_path, frames: int, fps: float, width: int, height: int, used: tuple | None = None,
               info: list | tuple = ()) -> list:
    """The take strip: the take at 0, 25, 50 and 75 percent of its frames and at its last frame. Each tile is
    labelled with its share, time and frame number, and marked "not in the cut" when it falls outside `used`, the
    first frame the cut uses and the frame after its last. A wide take's tiles sit three over two with `info` (lines
    of text, or (text, colour name) pairs; the first is the title) in the sixth cell, at the largest size that fits;
    a tall take's sit in one row with the info at its end. Writes out_path (JPEG) and returns the tiles:
    [{"label", "frame", "at", "inside"}]."""
    if frames <= 0:
        return []
    tiles: list = []
    for label, k in [(f"{round(s * 100)}%", int(round(s * (frames - 1)))) for s in STRIP_AT] + [("last", frames - 1)]:
        if tiles and tiles[-1]["frame"] == k:
            tiles[-1]["label"] += " / " + label
        else:
            tiles.append({"label": label, "frame": k})
    for t in tiles:
        t["at"] = r3(t["frame"] / fps) if fps else 0.0
        t["inside"] = used is None or used[0] <= t["frame"] < used[1]
    cols, rows = (3, 2) if width >= 0.9 * max(1, height) else (6, 1)
    pad = STRIP_PAD
    tile_w = (STRIP_WIDTH - (cols + 1) * pad) // cols // 2 * 2
    tile_h = max(2, int(round(tile_w * height / max(1, width) / 2)) * 2)
    for t in tiles:
        t["text"] = f"{t['label']} · {t['at']:.2f} s · frame {t['frame']}"
    longest = max(len(t["text"]) for t in tiles)
    size = max(12, min(int(tile_h / 12), int((tile_w - 40) / (MONO_EM * longest))))
    border = max(4, size // 3)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="si01-strip-"))
    try:
        on_tiles, in_cell = Labels(tmp), Labels(tmp)
        for i, t in enumerate(tiles):
            on_tiles.add(t.pop("text"), 10 + border, f"h-th-{10 + border}", size, colour("bone"),
                         box=colour("navy", 0.82), border=border, enable=f"eq(n,{i})")
            if not t["inside"]:
                on_tiles.add("not in the cut", 10 + border, 10 + border, size, colour("dark"), box=colour("brass"),
                             border=border, enable=f"eq(n,{i})")
        cell_x = pad + (5 % cols) * (tile_w + pad)
        cell_y = pad + (5 // cols) * (tile_h + pad)
        # the info: each line a text, or (text, colour name); the first is the title
        lines = [(x, "") if isinstance(x, str) else (str(x[0]), str(x[1])) for x in info]
        rows_of: list = []
        for cell_size in range(max(12, size), 11, -1):  # the largest size at which every line of the info fits
            per_line = max(8, int((tile_w - 2 * 18) / (MONO_EM * cell_size)))
            rows_of = [(n, part) for n, (text, _) in enumerate(lines) for part in (textwrap.wrap(text, per_line) or [""])]
            if 18 + len(rows_of) * cell_size * 1.45 + len(lines) * cell_size * 0.35 <= tile_h - 8:
                break
        y, last = cell_y + 18, 0
        for n, part in rows_of:
            if n != last:
                y += int(cell_size * 0.35)
                last = n
            if y + cell_size > cell_y + tile_h - 6:
                break
            fill = lines[n][1] or ("signal" if n == 0 else "bone2" if n > 1 else "bone")
            in_cell.add(part, cell_x + 18, y, cell_size, colour(fill), kind="bold" if n == 0 else "mono")
            y += int(cell_size * 1.45)
        pick = "+".join(f"eq(n,{t['frame']})" for t in tiles)
        labelled = draw(["-i", str(take), "-map", "0:v:0"],
             [f"select='{pick}'", "setpts=N/TB", f"scale={tile_w}:{tile_h}:flags=bicubic", "setsar=1", on_tiles,
              f"tile={cols}x{rows}:padding={pad}:margin={pad}:color={colour('navy')}", in_cell],
             out_path, "drawing the take strip", ["-q:v", "3"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for t in tiles:
        t["labelled"] = labelled
    return tiles


# ------------------------------------------------------------------ MP4 boxes

XMP_UUID = bytes.fromhex("BE7ACFCB97A942E89C71999491E3AFAC")


def mp4_boxes(path, limit: int = 256) -> list:
    """The top-level boxes of an MP4 or MOV file, in file order: [(type, offset, size)]. Empty when it is not one."""
    p = Path(path)
    total = p.stat().st_size
    out = []
    with p.open("rb") as fh:
        pos = 0
        while pos + 8 <= total and len(out) < limit:
            fh.seek(pos)
            n, kind = struct.unpack(">I4s", fh.read(8))
            head = 8
            if n == 1:
                n = struct.unpack(">Q", fh.read(8))[0]
                head = 16
            elif n == 0:
                n = total - pos
            if n < head or not re.fullmatch(rb"[\x20-\x7e\xa9]{4}", kind):
                break
            out.append((kind.decode("latin-1"), pos, n))
            pos += n
    if not out or out[0][0] not in ("ftyp", "wide", "free", "skip", "moov", "mdat"):
        return []
    return out


# ------------------------------------------------------------------ one check

class _Check:
    def __init__(self, path: Path, folder: Path | None, data: dict | None, rel: str, shot: dict | None):
        self.path, self.folder, self.data, self.rel, self.shot = path, folder, data, rel, shot
        frame = (data or {}).get("frame") or {}
        self.frame = (int(frame.get("width") or 1920), int(frame.get("height") or 1080))
        self.fps = film_mod.frame_rate({"frame": frame})  # 24, 29.97 or a fraction such as "30000/1001"
        self.findings: list = []
        self.facts: dict = {}
        self.files: list = []

    def add(self, level: str, message: str) -> None:
        self.findings.append({"level": level, "message": message})

    def fails(self) -> int:
        return sum(1 for f in self.findings if f["level"] == "fail")

    def frame_fit(self, w: int, h: int, soft_size: bool) -> None:
        """The picture's shape and size against the film's frame."""
        fw, fh = self.frame
        if not (w and h):
            return
        a, fa = w / h, fw / fh
        loss = 1 - min(a, fa) / max(a, fa)
        if loss > 0.02:
            self.add("fail", f"It is {_ratio(w, h)} ({w}x{h}) and the film is {_ratio(fw, fh)} ({fw}x{fh}): filling "
                             f"the frame crops away {loss:.0%} of the picture. Make it again at {_ratio(fw, fh)}.")
        elif loss > 0.005:
            self.add("warn", f"It is {w}x{h}, a little off the film's {_ratio(fw, fh)}: filling the frame crops "
                             f"{loss:.1%} of the picture.")
        scale = max(fw / w, fh / h)
        if scale >= 2:
            self.add("warn",
                     f"It is {w}x{h}, under half the film's {fw}x{fh}: scaled up {scale:.1f} times it will look soft.")
        elif scale > 1.5:
            self.add("warn", f"It is {w}x{h}: the cut scales it up {scale:.1f} times to {fw}x{fh}, which softens it.")
        elif scale > 1.01:
            self.add("info", f"The cut scales it up {scale:.2f} times to {fw}x{fh}.")


# ------------------------------------------------------------------ stills

def _alpha_min(path) -> int | None:
    """The lowest alpha value of a picture's first frame (255: every pixel is opaque), or None when ffmpeg cannot
    measure it."""
    try:
        res = media.ffmpeg(["-i", str(path), "-frames:v", "1", "-vf", "alphaextract,format=gray", "-f", "rawvideo",
                            "-"], timeout=120, what="the see-through check")
    except Problem:
        return None
    return min(res.stdout) if res.stdout else None


def _check_still(c: _Check) -> None:
    size = c.path.stat().st_size
    try:
        inf = media.info(c.path)
    except Problem:
        c.add("fail", "ffmpeg cannot read it as a picture. It may be a web page or an error message saved with a "
                      "picture's name. Save the picture again from the app.")
        return
    if not inf["has_video"] or not inf.get("width"):
        c.add("fail", "It holds no picture.")
        return
    w, h = inf["width"], inf["height"]
    c.facts.update({"width": w, "height": h, "bytes": size, "pix_fmt": inf.get("pix_fmt", "")})
    tw, th = 128, 72
    raw = _raw_frames(c.path, tw, th, frames=1)[: tw * th]
    if len(raw) < tw * th:
        c.add("fail", "ffmpeg could not decode the picture.")
        return
    n = len(raw)
    hist = [raw.count(v) for v in range(256)]
    mean = sum(v * k for v, k in enumerate(hist)) / n
    std = math.sqrt(max(0.0, sum(k * (v - mean) ** 2 for v, k in enumerate(hist)) / n))
    dark = sum(hist[:DARK_LEVEL]) / n
    flat = 0
    for by in range(0, th, 8):
        for bx in range(0, tw, 8):
            rows = [raw[y * tw + bx:y * tw + bx + 8] for y in range(by, by + 8)]
            if max(max(r) for r in rows) - min(min(r) for r in rows) <= 4:
                flat += 1
    flat_share = flat / ((tw // 8) * (th // 8))
    c.facts.update({"mean_level": round(mean, 1), "spread": round(std, 1), "dark_share": round(dark, 3),
                    "flat_share": round(flat_share, 3)})
    if dark >= BLACK_SHARE:
        c.add("fail", "It is black.")
    elif std < 2.0:
        c.add("fail", f"It is one flat colour (grey level {mean:.0f}): a blank picture.")
    else:
        if dark >= 0.85:
            c.add("warn", f"It is mostly black ({dark:.0%} of the picture).")
        if flat_share >= 0.9:
            c.add("warn", f"Most of it is blank: {flat_share:.0%} of the picture has no detail.")
    per_px = size / max(1, w * h)
    if size < 4096:
        c.add("fail", f"The file is tiny ({size} bytes): it is likely a placeholder or a broken download.")
    elif per_px < 0.01:
        c.add("warn", f"The file is small for its size ({size // 1024} KB for {w}x{h}): little detail, or heavy "
                      "compression.")
    if any(x in (inf.get("pix_fmt") or "") for x in ("rgba", "bgra", "argb", "abgr", "ya8", "ya16", "yuva", "gbrap")):
        low = _alpha_min(c.path)  # an alpha channel alone is common (PNGs saved by apps); see-through pixels matter
        c.facts["alpha_min"] = low
        if low is None:
            c.add("warn", "It has a see-through layer: a video model or the cut can show the see-through parts as "
                          "black.")
        elif low < 255:
            c.add("warn", "It has see-through parts: a video model or the cut can show them as black.")
    if c.data is None:
        c.add("info", f"{w}x{h}. No film was found, so its shape is not compared with a film's frame.")
    elif c.rel.startswith(("sheets/", "out/")):
        c.add("info", f"{w}x{h}. It is {'a sheet' if c.rel.startswith('sheets/') else 'a delivery picture'}, so its "
                      "shape is not compared with the film's frame.")
    else:
        c.add("info", f"{w}x{h}, {size // 1024} KB.")
        c.frame_fit(w, h, soft_size=False)


# ------------------------------------------------------------------ takes

def _slice_start(c: _Check, shot: dict, slice_path: Path, slice_env: list) -> tuple[float, str]:
    """Where the slice begins in the song: from the record the slice command writes beside it (SHOT.json) when that
    still matches the slice's length, else found by its sound in the song, else assumed from even handles."""
    seconds = len(slice_env) / ENV_RATE
    side = slice_path.with_suffix(".json")
    rec: dict = {}
    if side.exists():
        try:
            rec = read_json(side, default={})
        except Problem:
            rec = {}
        start, end = rec.get("start"), rec.get("end")
        if (isinstance(start, (int, float)) and isinstance(end, (int, float)) and rec.get("shot", shot["id"]) == shot["id"]
                and abs((end - start) - seconds) <= 0.02):
            return float(start), f"as {film_mod.rel(c.folder, side)} records"
    length = float(shot["end"]) - float(shot["start"])
    handle = max(0.0, (seconds - length) / 2)
    even = float(shot["start"]) - handle  # where the slice starts if its handles are even
    refs = ([c.folder / rec["from"]] if isinstance(rec.get("from"), str) and rec["from"] else []) + \
        [c.folder / "song" / "stems" / "vocals.wav", c.folder / c.data["song"]["file"]]
    for ref in dict.fromkeys(refs):
        if ref.exists():
            found = locate(slice_env, ref, float(shot["start"]), expect=even)
            if found and found["match"] >= MATCH_TRUST:
                return found["start"], f"found by its sound in {film_mod.rel(c.folder, ref)}, match {found['match']:.2f}"
    return max(0.0, even), "not found in the song by its sound, so assumed from even handles"


def _sung_part(c: _Check, inf: dict, fps: float, frames: int) -> float | None:
    """The lag against the slice and the mouth strip. Returns the song time at the take's first frame, or None."""
    shot = c.shot
    if not (c.folder and shot):
        c.add("warn", "No shot is known for this take, so its lag and mouth strip cannot be made. Name it after "
                      "its shot (takes/s04.mp4) inside the film folder, or pass the shot.")
        return None
    sid = shot["id"]
    start, end = float(shot["start"]), float(shot["end"])
    slice_path = c.folder / "song" / "slices" / f"{sid}.wav"
    take_env = envelope(c.path) if inf["has_audio"] else []
    has_sound = bool(take_env) and max(take_env) >= 3.0
    if inf["has_audio"] and not has_sound:
        c.add("warn", "Its sound track is silent.")
    lag = None
    t0 = None
    if slice_path.exists():
        slice_env = envelope(slice_path)
        c.facts["slice"] = film_mod.rel(c.folder, slice_path)
        if not has_sound:
            c.add("warn", "It has no sound of its own, so its lag against the slice cannot be measured. Judge the "
                          "mouth by the strip.")
        else:
            r = find_lag(take_env, slice_env, lo=-1.5, hi=1.5, min_overlap=0.5, prior=0.0)
            if not r or r["match"] < MATCH_TRUST:
                c.add("warn", f"Its sound does not match the slice {c.facts['slice']} (match "
                              f"{(r or {}).get('match', 0):.2f}): the model may have made its own sound, so the lag "
                              "is unknown. Judge the mouth by the strip.")
            else:
                lag = r["lag"]
                ms, fr = int(round(lag * 1000)), int(round(lag * c.fps))
                c.facts.update({"lag_ms": ms, "lag_frames": fr, "match": r["match"]})
                if r["even"]:
                    c.add("warn", f"Two lags fit about equally well ({ms} ms and {int(round(r['second']['lag'] * 1000))}"
                                  f" ms), as the sound repeats in step. The one nearer zero was taken: check the mouth "
                                  "strip before trusting it.")
                if abs(lag) * c.fps <= 0.5:
                    c.add("info", f"Its sound is in step with the slice (lag {ms} ms, match {r['match']:.2f}).")
                else:
                    late = "late" if lag > 0 else "early"
                    level = "warn" if abs(lag) * c.fps > 1 else "info"
                    c.add(level, f"Its sound is {abs(ms)} ms ({_plural(abs(fr), 'frame')}) {late} against the slice "
                                 f"(match {r['match']:.2f}): the cut must take its picture from {abs(ms)} ms "
                                 f"{'further in' if lag > 0 else 'earlier'}, or the mouth runs {late}.")
        s0, how = _slice_start(c, shot, slice_path, slice_env)
        c.facts["slice_start"] = r3(s0)
        t0 = s0 - (lag or 0.0)
        c.add("info", f"The slice starts at {s0:.3f} s in the song: {how}.")
    else:
        c.add("warn", f"There is no slice for {sid} yet, so the lag cannot be measured. Make it with: "
                      f"si01.py slice {sid}")
        if has_sound:
            song = c.folder / c.data["song"]["file"]
            found = locate(take_env, song, start) if song.exists() else None
            if found and found["match"] >= MATCH_TRUST:
                t0 = found["start"]
                c.add("info", f"Its sound matches the song from {t0:.3f} s (match {found['match']:.2f}).")
    if t0 is None:
        enter = film_mod.take_entry(c.folder, shot, c.path)  # where the cut enters it, once it is picked
        t0 = start - enter / c.fps
        c.add("info", "Where the take sits in the song is not known, so the strip assumes the shot starts at its "
                      f"frame {enter}.")
    c.facts["take_start"] = r3(t0)
    c.facts["shot_start_in_take"] = r3(start - t0)
    if lag is not None:
        c.add("info", f"The shot's start ({start:.3f} s in the song) falls {start - t0:.3f} s into the take "
                      f"(frame {int(round((start - t0) * fps))}).")
        right, enter = int(round((start - t0) * c.fps)), film_mod.take_entry(c.folder, shot, c.path)
        if right >= 0 and right != enter:  # enter counts frames at the film's rate
            c.add("warn" if abs(right - enter) > 1 else "info",
                  f"The cut enters it {_plural(enter, 'frame')} in, so the mouth would run "
                  f"{_plural(abs(right - enter), 'frame')} {'late' if right > enter else 'early'}. Once it is picked: "
                  f"si01.py shot {sid} enter={right}")
    # the mouth strip: the take at the start of each sung word inside the shot
    smap = read_json(c.folder / c.data["song"]["map"], default={}) if c.data["song"].get("map") else {}
    words = sorted((w for w in smap.get("words", []) if film_mod.starts_in(float(w.get("start", -1)), start, end,
                                                                      1.0 / c.fps)), key=lambda w: float(w["start"]))
    look = "Look for open lips on every word."
    if words:
        picks = [(f"{w.get('w', '')}  {float(w['start']):.2f} s", float(w["start"]) - t0) for w in words]
        what = f"the start of each of the {_plural(len(words), 'sung word')} in {sid}"
    else:
        env = take_env if has_sound else (envelope(slice_path) if slice_path.exists() else [])
        shift = 0.0 if has_sound else (c.facts.get("slice_start", start) - t0)
        times = _onsets(env)
        picks = [(f"sound  {t + shift + t0:.2f} s", t + shift) for t in times
                 if start <= t + shift + t0 < end]
        what = f"each start of sound in {sid} (the song map has no words in it)"
        look = "Look for open lips at each one."
    if not picks:
        c.add("warn", f"There is nothing to show in a mouth strip: no sung words and no sound start inside {sid}.")
        return t0
    out = c.folder / "takes" / f"{sid}-mouth.jpg"
    outside = sum(1 for _, t in picks if not 0 <= int(round(t * fps)) < frames)
    tiles = mouth_strip(c.path, out, picks, fps, frames, inf.get("width") or 16, inf.get("height") or 9)
    if tiles:
        c.files.append(out)
        c.facts["strip"] = film_mod.rel(c.folder, out)
        c.facts["strip_tiles"] = tiles
        notes = []
        if outside:
            notes.append(f"{_plural(outside, 'moment')} fell outside the take.")
        if len(picks) - outside > STRIP_MAX:
            notes.append(f"It shows {STRIP_MAX} of them, evenly spread.")
        c.add("info", f"The mouth strip {c.facts['strip']} shows the take at {what}, one tile each, left to right "
                      f"and labelled with the song time. {look}" + "".join(" " + n for n in notes))
        if not tiles[0].get("labelled", True):
            c.add("info", media.no_text(need="drawtext", what="the mouth strip's tiles have no labels: read them left to right, in the "
                                        "order above"))
    else:
        c.add("warn", f"Every sung moment of {sid} falls outside the take, so the mouth strip is empty: the take does "
                      "not reach its shot.")
    return t0


def _check_take(c: _Check, sung: bool) -> None:
    try:
        inf = media.info(c.path)
    except Problem:
        c.add("fail", "ffmpeg cannot read it as a video. Download or save it again.")
        return
    if not inf["has_video"]:
        c.add("fail", "It holds no picture.")
        return
    w, h = inf.get("width") or 0, inf.get("height") or 0
    fps = float(inf.get("fps") or 0) or c.fps
    hint = int(round((inf.get("vduration") or inf["duration"] or 0) * fps))
    stats = frame_stats(c.path, w, h, hint)
    frames = stats["frames"]
    if frames == 0:
        c.add("fail", "No frame of it could be decoded.")
        return
    seconds = frames / fps
    if c.data is None:
        c.fps = fps  # no film: the take's own rate is the measure
    c.facts.update({"fps": round(fps, 3), "frames": frames, "seconds": r3(seconds), "width": w, "height": h,
                    "has_sound": bool(inf["has_audio"])})
    c.add("info", f"{fps:g} fps, {frames} frames, {seconds:.2f} s, {w}x{h}, "
                  f"{'with' if inf['has_audio'] else 'without'} sound.")
    shot = c.shot
    t0 = _sung_part(c, inf, fps, frames) if sung else None
    used = None  # the part of the take the cut shows, in take seconds
    if shot:
        length = float(shot["end"]) - float(shot["start"])
        if t0 is not None:
            used = (float(shot["start"]) - t0, float(shot["end"]) - t0)
        else:
            enter = film_mod.take_entry(c.folder, shot, c.path) / c.fps  # where the cut enters it, once it is picked
            used = (enter, enter + length)
        need = int(round(used[1] * c.fps))
        have = int(math.floor(seconds * c.fps + 1e-6))
        if used[0] < -0.5 / fps:
            c.add("fail", f"It starts {-used[0]:.2f} s after {shot['id']} starts in the song, so the first "
                          f"{_plural(int(round(-used[0] * c.fps)), 'frame')} of the shot have no picture.")
        if have < need:
            c.add("fail", f"It is {_plural(need - have, 'frame')} short: {shot['id']} needs {need} frames at "
                          f"{c.fps:g} fps from the take's start ({length:.2f} s from {used[0]:.2f} s), and the "
                          f"take has {have}.")
        else:
            c.add("info", f"It is long enough for {shot['id']} ({length:.2f} s from {used[0]:.2f} s into the take), with "
                          f"{seconds - used[1]:.2f} s to spare.")
        c.facts.update({"needs_frames": need, "has_frames": have, "used_from": r3(used[0]), "used_to": r3(used[1])})
        if shot.get("keep_audio") and not inf["has_audio"]:
            c.add("fail", f"{shot['id']} keeps the take's own sound, and the take has none.")
    elif c.data is not None and not sung:
        c.add("info", "No shot is known for this take, so the whole take is judged. Name it after its shot "
                      "(takes/s04.mp4) to check it against the board.")
    if c.data is not None:
        c.frame_fit(w, h, soft_size=True)
    if fps > c.fps + 0.01:
        c.add("info", f"It runs at {fps:g} fps and the film at {c.fps:g}: the cut drops frames to fit.")
    u0 = int(math.floor(used[0] * fps + 1e-6)) if used else 0
    u1 = int(math.ceil(used[1] * fps - 1e-6)) if used else frames
    where = "in the part the cut uses" if used else "in the take"

    def overlap(s: int, n: int) -> int:
        return max(0, min(s + n, u1) - max(s, u0))

    # frozen stretches and cadence
    runs = held_runs(stats)
    short, moving, rate = _cadence(runs, frames - 1, fps)
    c.facts["held_frames"] = sum(n - 1 for _, n in runs)
    lit = [r for r in runs if stats["dark"][r[0]] < BLACK_SHARE]  # black stretches are reported as black
    longest = max(lit, key=lambda r: r[1]) if lit else None
    if longest:
        c.facts["longest_frozen"] = {"frame": longest[0], "frames": longest[1], "start": r3(longest[0] / fps),
                                     "seconds": r3(longest[1] / fps)}
    judged = 0
    for s, n in sorted(lit, key=lambda r: -overlap(*r)):
        inside = overlap(s, n)
        if n < 4 or inside / fps < FREEZE_WARN or judged >= 3:
            continue
        judged += 1
        level = "fail" if inside / fps >= FREEZE_FAIL else "warn"
        to_end = " to the end" if s + n >= frames else ""
        part = (f"; {inside} of those frames are {where}" if used and inside < n else "")
        c.add(level, f"It freezes: one picture holds for {n} frames ({n / fps:.2f} s) from {s / fps:.3f} s "
                     f"(frame {s}){to_end}{part}.")
    if longest and not judged:
        s, n = longest
        if n >= 4:
            c.add("info", f"Its longest frozen stretch is {n} frames ({n / fps:.2f} s) from {s / fps:.3f} s"
                          + (", outside the part the cut uses." if used and not overlap(s, n) else "."))
    c.facts["moves_at_fps"] = round(rate, 1)
    if moving >= 8 and rate <= 0.85 * c.fps:
        why = []
        if short:
            why.append(f"{short} of {moving} frames {'repeats' if short == 1 else 'repeat'} the one before")
        if fps < c.fps - 0.01:
            why.append(f"it runs at {fps:g} fps")
        level = "fail" if rate <= 0.6 * c.fps else "warn"
        c.add(level, f"It is choppy: {' and '.join(why)}, so the picture changes {rate:.0f} times a second against "
                     f"the film's {c.fps:g}." + (" Make it again with motion on every frame." if level == "fail" else ""))
    elif short:
        c.add("info", f"{short} of {moving} frames {'repeats' if short == 1 else 'repeat'} the one before.")
    # black frames
    blacks = black_runs(stats)
    total_black = sum(n for _, n in blacks)
    c.facts["black_frames"] = total_black
    if total_black == frames:
        c.add("fail", "It is black from start to end.")
    else:
        used_black = sum(overlap(s, n) for s, n in blacks)
        if used and used_black >= 0.5 * max(1, u1 - u0):
            c.add("fail", f"It is black for {used_black} of the {u1 - u0} frames the cut uses.")
        for s, n in blacks[:4]:
            inside = overlap(s, n)
            c.add("warn" if inside else "info",
                  f"It is black for {_plural(n, 'frame')} from {s / fps:.3f} s (frame {s})"
                  + (f", {where}." if inside else ", outside the part the cut uses."))
    # a jolt in the first frames: information only
    k, first, ref = _first_frames(stats)
    if first:
        c.facts["first_changes"] = [round(x, 2) for x in first]
        nums = ", ".join(f"{x:.1f}" for x in first)
        if k is None:
            c.add("info", f"The first frames move like the rest (changes {nums} against {ref:.1f} after).")
        else:
            c.facts["jolt_after_frame"] = k
            skip = k + 1
            if used and u0 >= skip:
                tail = f" The part the cut uses starts at frame {u0}, after it."
            elif t0 is None:
                # enter counts frames at the film's rate, as the cut brings the take to that rate first: the take's
                # frame `skip` is the film's frame skip * film fps / take fps, rounded half up (measured on the cut)
                enter = int(math.floor(skip * c.fps / fps + 0.5))
                tail = (f" Starting the shot at the take's frame {skip} (enter {enter}) skips it." if enter else
                        f" At the film's {c.fps:g} fps the cut already starts after it.")
            else:
                tail = f" Starting the take at frame {skip} or later skips it."
            c.add("info", f"It jolts between frames {k} and {k + 1} (changes {nums} against {ref:.1f} after)."
                  + tail)
    if not sung:
        c.add("info", "It has its own sound." if inf["has_audio"] else "It has no sound.")
    _take_strip(c, inf, fps, frames, w, h, (u0, u1) if used else None, sung)


def _take_strip(c: _Check, inf: dict, fps: float, frames: int, w: int, h: int, used: tuple | None, sung: bool) -> None:
    """takes/NAME-strip.jpg (beside the take when no film holds it), and an info line that says how to read it."""
    out = (c.folder / "takes" if c.folder else c.path.parent) / f"{c.path.stem}-strip.jpg"
    shot = c.shot
    talk = (shot or {}).get("kind") == "talk"
    fails, warns = c.fails(), sum(1 for f in c.findings if f["level"] == "warn")
    verdict = ("no fails or warnings" if not (fails or warns) else
               ", ".join(x for x in (_plural(fails, "fail") if fails else "", _plural(warns, "warning") if warns else "")
                         if x))
    info = [c.path.name,
            (f"{'talking' if talk else 'sung'} take of {shot['id']}" if sung else f"take of {shot['id']}") if shot
            else "a take, no shot known",
            (f"check: {verdict}", "signal" if fails else "brass" if warns else "bone"),
            f"{fps:g} fps, {frames} frames, {frames / fps:.2f} s", f"{w}x{h}, {'with' if inf['has_audio'] else 'no'} sound"]
    if used:
        a, b = max(0, used[0]), min(frames, used[1])
        info.append(f"the cut uses frames {a} to {max(a, b - 1)} ({a / fps:.2f} to {b / fps:.2f} s)"
                    + ("; the take ends before its shot does" if used[1] > frames else ""))
    try:
        tiles = take_strip(c.path, out, frames, fps, w, h, used, info)
    except (Problem, OSError) as exc:
        c.add("warn", f"The take strip could not be drawn: {exc}")
        return
    if not tiles:
        return
    rel = film_mod.rel(c.folder, out) if c.folder else str(out)
    c.files.append(out)
    c.facts["take_strip"] = rel
    c.facts["take_strip_tiles"] = tiles
    outside = sum(1 for t in tiles if not t["inside"])
    her = shot is None or film_mod.HER in (shot.get("cast") or [])
    look = ("Look at her in every tile: the same face, hair and uniform from first to last, her cap on, her sword "
            "where her file puts it." if her else
            "Look across the tiles: the same people, place and look from first to last.")
    c.add("info", f"The take strip {rel} shows it at 0, 25, 50 and 75 percent and at its last frame, each tile "
                  "labelled with its time and frame number"
                  + (f"; {_plural(outside, 'tile')} the cut does not use {'is' if outside == 1 else 'are'} marked so"
                     if outside else "") + f". {look}")
    if not tiles[0].get("labelled", True):
        c.add("info", media.no_text(need="drawtext", what="the take strip has no labels: its tiles are 0, 25, 50 and 75 percent and the "
                                    "last frame, left to right and top to bottom"))


# ------------------------------------------------------------------ cuts

def _check_cut(c: _Check) -> None:
    try:
        inf = media.info(c.path)
    except Problem:
        c.add("fail", "ffmpeg cannot read it as a video. Make the cut again with: si01.py cut")
        return
    if not inf["has_video"]:
        c.add("fail", "It holds no picture.")
        return
    w, h = inf.get("width") or 0, inf.get("height") or 0
    fps = float(inf.get("fps") or 0) or c.fps
    hint = int(round((inf.get("vduration") or inf["duration"] or 0) * fps))
    stats = frame_stats(c.path, w, h, hint)
    frames = stats["frames"]
    if frames == 0:
        c.add("fail", "No frame of it could be decoded.")
        return
    seconds = frames / fps
    c.facts.update({"fps": round(fps, 3), "frames": frames, "seconds": r3(seconds), "width": w, "height": h})
    c.add("info", f"{fps:g} fps, {frames} frames, {seconds:.2f} s, {w}x{h}.")
    if c.data is None:
        c.fps = fps
        c.add("info", "No film was found, so the frame count and the sound are not compared with a board or a song.")
    if c.data is not None and abs(fps - c.fps) > 0.01:
        c.add("fail", f"It runs at {fps:g} fps and the film at {c.fps:g}. Make the cut again with: si01.py cut")
    if c.data is not None and (w, h) != c.frame:
        c.add("warn", f"It is {w}x{h} and the film's frame is {c.frame[0]}x{c.frame[1]}.")
    # the cut starts at the song's start, whenever its first shot starts (frames before it are black), so a shot's
    # frames in the cut are its frames in the song
    shots = sorted((c.data or {}).get("shots", []), key=lambda s: float(s.get("start", 0)))
    bounds = [(s, int(round(float(s["start"]) * c.fps)), int(round(float(s["end"]) * c.fps))) for s in shots]
    if shots:
        expected = max(e for _s, _a, e in bounds)
        c.facts["expected_frames"] = expected
        diff = frames - expected
        if diff == 0:
            c.add("info", f"It has {frames} frames, as its {_plural(len(shots), 'shot')} add up to.")
        else:
            c.add("warn" if abs(diff) == 1 else "fail",
                  f"It has {frames} frames and its {_plural(len(shots), 'shot')} add up to {expected}: "
                  f"{_plural(abs(diff), 'frame')} too {'many' if diff > 0 else 'few'}.")
    elif c.data is not None:
        c.add("info", "The board has no shots yet, so the frame count is not compared.")

    def shots_at(a: int, b: int) -> list:
        """The shots frames a to b - 1 fall in: [(shot, frames inside it, first of those frames)]."""
        return [(s, min(b, e) - max(a, st), max(a, st)) for s, st, e in bounds if min(b, e) > max(a, st)]

    # sound against the song
    if not inf["has_audio"]:
        c.add("fail", "It has no sound: the cut should carry the song.")
    elif c.data is not None and (c.folder / c.data["song"]["file"]).exists():
        song = c.folder / c.data["song"]["file"]
        win = min(10.0, seconds / 3)
        offsets = []
        for share in (0.1, 0.5, 0.9):
            at = share * max(0.0, seconds - win)
            r = offset_against(c.path, song, a_start=at, b_start=at, duration=win)
            if r:
                offsets.append({"at": r3(at), "lag": r["lag"], "match": r["match"], "even": r["even"]})
        clear = [o["lag"] for o in offsets if o["match"] >= MATCH_TRUST and not o["even"]]
        if clear:  # a window where the song only repeats a beat is read again near what the clear windows say
            centre = _median(clear)
            for o in offsets:
                if o["even"]:
                    r = offset_against(c.path, song, a_start=o["at"], b_start=o["at"], duration=win,
                                       prior=centre, pull=1.0)
                    if r:
                        o.update({"lag": r["lag"], "match": r["match"]})
        elif offsets and all(o["even"] for o in offsets):
            c.add("info", "The song repeats in step in every part measured, so the offset read is the one nearest "
                          "zero; it could be a whole beat off.")
        trusted = [o for o in offsets if o["match"] >= MATCH_TRUST]
        c.facts["sound_offsets"] = offsets
        if not trusted:
            c.add("warn", "Its sound does not follow the song (best match "
                          f"{max((o['match'] for o in offsets), default=0):.2f}): is the song under it?")
        else:
            lags = [o["lag"] for o in trusted]
            mid = _median(lags)
            ms, fr = int(round(mid * 1000)), int(round(mid * c.fps))
            c.facts["sound_offset_ms"] = ms
            spread = max(lags) - min(lags)
            if spread > 0.02:
                c.add("fail", "Its sound drifts against the song: "
                              + ", ".join(f"{int(round(o['lag'] * 1000))} ms at {o['at']:.1f} s" for o in trusted)
                              + ". The cut's speed does not match the song's. Make the cut again with: si01.py cut")
            elif abs(mid) <= 0.012:
                c.add("info", f"Its sound is in step with the song (offset {ms} ms).")
            else:
                late = "late" if mid > 0 else "early"
                c.add("fail" if abs(mid) * c.fps >= 1 else "warn",
                      f"Its sound is {abs(ms)} ms ({_plural(abs(fr), 'frame')}) {late} against the song. Make the "
                      "cut again with: si01.py cut")
    # black and frozen stretches
    blacks = black_runs(stats)
    total_black = sum(n for _, n in blacks)
    c.facts["black"] = [{"start": r3(s / fps), "frames": n} for s, n in blacks]
    if total_black >= 0.5 * frames:
        c.add("fail", f"It is black for {total_black} of its {frames} frames.")
    for s, n in blacks[:6]:
        names = ", ".join(x["id"] for x, _, _ in shots_at(s, s + n))
        c.add("warn", f"Black for {_plural(n, 'frame')} ({n / fps:.2f} s) from {s / fps:.3f} s"
                      + (f", in {names}." if names else "."))
    runs = [r for r in held_runs(stats) if r[1] >= 4 and stats["dark"][r[0]] < BLACK_SHARE]
    moving = {x["id"] for x in shots if x.get("kind") in MOVING and x.get("take")}
    frozen_in = []
    for s, n in runs:
        for x, inside, first in shots_at(s, s + n):
            if x["id"] in moving and inside >= max(4, int(round(FREEZE_WARN * fps))):
                frozen_in.append((x["id"], first, inside))
    held_moving = {sid for sid, _, _ in frozen_in}
    board_like = "board" in c.path.stem.lower() or (len(moving) >= 2 and len(held_moving) >= 0.8 * len(moving))
    c.facts["frozen"] = [{"shot": sid, "start": r3(first / fps), "frames": inside} for sid, first, inside in frozen_in]
    if not shots and runs:
        s, n = max(runs, key=lambda r: r[1])
        c.add("info", f"Its longest held picture is {n} frames ({n / fps:.2f} s) from {s / fps:.3f} s. With no board, "
                      "it is not judged.")
    if board_like and frozen_in:
        c.add("info", "Its shots hold still pictures, as a board cut does, so held pictures are not faults here.")
    else:
        try:  # the cut's own list says which takes ran out before their shot ended, so their last frame was held
            listing = read_json(c.path.with_suffix(".json"), default={})
        except Problem:
            listing = {}
        held = {str(x.get("id")): int(x.get("held") or 0) for x in (listing.get("shots") or [])
                if isinstance(x, dict)} if isinstance(listing, dict) else {}
        kinds = {str(x.get("id")): x.get("kind") for x in shots}
        short = []
        for sid, first, inside in frozen_in[:6]:
            why = ""
            if held.get(sid):
                stage = kinds.get(sid) if kinds.get(sid) in ("sung", "talk") else "take"
                short.append((sid, stage))
                why = (f" Its take runs out {_plural(held[sid], 'frame')} early, and cutting again keeps that: order "
                       f"a longer take (si01.py order {stage} --shots {sid}).")
            c.add("fail" if inside / fps >= FREEZE_FAIL else "warn",
                  f"It freezes in the moving shot {sid}: one picture holds for {_plural(inside, 'frame')} "
                  f"({inside / fps:.2f} s) from {first / fps:.3f} s.{why}")
        c.facts["short_takes"] = [{"shot": sid, "stage": stage} for sid, stage in short]
    # flashes: information only
    fl = flashes(stats, fps)
    c.facts["flashes"] = [r3(i / fps) for i in fl]
    if fl:
        shown = ", ".join(f"{i / fps:.2f} s" for i in fl[:8]) + (" and more" if len(fl) > 8 else "")
        c.add("info", f"{_plural(len(fl), 'flash', 'flashes')} (the picture jumps bright and falls back): {shown}.")


# ------------------------------------------------------------------ delivery

HANDLERS = {"VideoHandler", "SoundHandler", "SubtitleHandler", "DataHandler"}
FORMAT_TAGS = {"major_brand", "minor_version", "compatible_brands"}
STREAM_TAGS = {"language", "vendor_id"}


def _leftover_tags(tags: dict, allowed: set, where: str) -> list:
    out = []
    for key, value in (tags or {}).items():
        k = key.lower()
        if k in allowed:
            continue
        if k == "encoder" and str(value).startswith(("Lavf", "Lavc")):
            continue
        if k == "handler_name" and str(value) in HANDLERS:
            continue
        out.append(f"{where}{key} {_quote(value)}")
    return out


def _check_delivery(c: _Check) -> None:
    try:
        data = media.probe(c.path)
    except Problem:
        c.add("fail", "ffmpeg cannot read it. Make it again with: si01.py deliver")
        return
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    pics = [s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")]
    attached = [s for s in streams if s.get("codec_type") == "video" and (s.get("disposition") or {}).get("attached_pic")]
    sounds = [s for s in streams if s.get("codec_type") == "audio"]
    others = [s for s in streams if s.get("codec_type") not in ("video", "audio")]
    v = pics[0] if pics else None
    a = sounds[0] if sounds else None
    remake = "Make it again with: si01.py deliver"
    # a line that works pasted in any folder: full paths, and the kit's own ffmpeg when PATH has none or another
    try:
        ff = media.tool("ffmpeg")
        ff = "ffmpeg" if shutil.which("ffmpeg") == ff else _arg(ff)
    except Problem:
        ff = "ffmpeg"
    remux = (f"{ff} -i {_arg(c.path)} -map 0:v:0{' -map 0:a:0' if a else ''} -c copy -map_metadata -1 "
             f"-map_chapters -1 -movflags +faststart {_arg(c.path.with_name(c.path.stem + '-clean.mp4'))}")
    if not v:
        c.add("fail", "It holds no picture.")
    else:
        codec, profile, pix = v.get("codec_name", ""), v.get("profile", ""), v.get("pix_fmt", "")
        c.facts.update({"vcodec": codec, "profile": profile, "pix_fmt": pix, "width": v.get("width"),
                        "height": v.get("height"), "fps": round(_fps_of(v.get("avg_frame_rate")), 3),
                        "color": {k: v.get(k, "") for k in ("color_space", "color_primaries", "color_transfer",
                                                          "color_range")}})
        if codec != "h264":
            c.add("fail", f"The picture is {codec or 'an unknown codec'}, not H.264. {remake}")
        elif profile != "High":
            c.add("fail", f"The picture is H.264 {profile or 'with no profile'}, not High. {remake}")
        if pix == "yuvj420p":
            c.add("fail", f"The picture is full range (yuvj420p), not the TV range players expect. {remake}")
        elif pix != "yuv420p":
            c.add("fail", f"The picture is {pix or 'an unknown format'}, not 4:2:0 at 8 bits (yuv420p). {remake}")
        wrong = [f"{label} {v.get(key) or 'untagged'}" for key, label in
                 (("color_space", "matrix"), ("color_primaries", "primaries"), ("color_transfer", "transfer"))
                 if v.get(key) != "bt709"]
        if wrong:
            c.add("fail", f"Its colour is not tagged BT.709 ({', '.join(wrong)}): players may show it too dark or "
                          f"too pale. {remake}")
        if v.get("color_range") == "pc":
            c.add("fail", f"It is tagged full range: players may crush its blacks and whites. {remake}")
    if not a:
        c.add("fail", f"It has no sound. {remake}")
    else:
        acodec, aprofile, rate = a.get("codec_name", ""), a.get("profile", ""), int(a.get("sample_rate") or 0)
        c.facts.update({"acodec": acodec, "aprofile": aprofile, "sample_rate": rate, "channels": a.get("channels")})
        if acodec != "aac" or aprofile != "LC":
            c.add("fail", f"The sound is {acodec or 'unknown'} {aprofile}".rstrip() + f", not AAC LC. {remake}")
        if rate != 48000:
            c.add("fail", f"The sound runs at {rate} Hz, not 48 kHz. {remake}")
    boxes = mp4_boxes(c.path)
    kinds = [b[0] for b in boxes]
    if not boxes or "ftyp" not in kinds:
        c.add("fail", f"It is not an MP4 file ({fmt.get('format_name', 'unknown format')}). {remake}")
    elif "moov" not in kinds or "mdat" not in kinds:
        c.add("fail", f"Its index (moov) or its media (mdat) is missing: the file is cut short. {remake}")
    else:
        front = kinds.index("moov") < kinds.index("mdat")
        c.facts["index"] = "front" if front else "end"
        if not front:
            c.add("fail", "Its index (moov) is at the end of the file, so a player must load the whole file before "
                          f"it plays. Move it to the front without a new encode: {remux}")
    if c.path.suffix.lower() != ".mp4":
        c.add("warn", f"It is named {c.path.suffix}: sites expect .mp4.")
    leftover = _leftover_tags(fmt.get("tags"), FORMAT_TAGS, "")
    for s in streams:
        leftover += _leftover_tags(s.get("tags"), STREAM_TAGS, f"{s.get('codec_type', 'stream')} ")
    try:
        chap = json.loads(media.run(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(c.path)],
                                    what=f"reading {c.path.name}").stdout or b"{}").get("chapters", [])
    except (Problem, ValueError):
        chap = []
    if chap:
        leftover.append(_plural(len(chap), "chapter mark"))
    xmp = _xmp(c.path, boxes)
    if xmp:
        leftover.append(xmp)
    if attached:
        leftover.append(_plural(len(attached), "attached picture"))
    data_tracks = [s for s in others if s.get("codec_type") == "data"]
    if data_tracks:
        leftover.append(_plural(len(data_tracks), "data track") + " (" + ", ".join(
            s.get("codec_tag_string") or s.get("codec_name") or "?" for s in data_tracks) + ")")
    c.facts["leftovers"] = leftover
    if leftover:
        c.add("fail", f"It carries leftover metadata: {'; '.join(leftover[:8])}"
                      + (f"; and {len(leftover) - 8} more" if len(leftover) > 8 else "")
                      + f". A delivery file carries none. {remake}, or strip it without a new encode: {remux}")
    extra = [s for s in others if s.get("codec_type") != "data"] + pics[1:] + sounds[1:]
    if extra:
        c.add("warn", f"It has {_plural(len(extra), 'extra track')} ("
                      + ", ".join(f"{s.get('codec_type')} {s.get('codec_name', '')}".strip() for s in extra)
                      + "): sites may reject the file or play the wrong one.")
    dur = float(fmt.get("duration") or 0)
    c.facts["seconds"] = r3(dur)
    if v:
        c.add("info", f"{v.get('width')}x{v.get('height')}, {c.facts['fps']:g} fps, {dur:.2f} s, "
                      f"{c.path.stat().st_size / 1e6:.1f} MB.")


def _xmp(path: Path, boxes: list) -> str:
    """An XMP packet or a tool's private box, which ffprobe does not list as tags."""
    with path.open("rb") as fh:
        for kind, pos, size in boxes:
            if kind == "uuid":
                fh.seek(pos + 8)
                ident = fh.read(16)
                return "an XMP packet" if ident == XMP_UUID else f"a private uuid box ({ident.hex()})"
            if kind in ("moov", "meta", "udta") and size <= 64_000_000:
                fh.seek(pos)
                body = fh.read(size)
                if b"x:xmpmeta" in body or XMP_UUID in body:
                    return "an XMP packet"
    return ""


# ------------------------------------------------------------------ sounds

def _check_sound(c: _Check) -> None:
    try:
        inf = media.info(c.path)
    except Problem:
        c.add("fail", "ffmpeg cannot read it as a sound file.")
        return
    if not inf["has_audio"]:
        c.add("fail", "It holds no sound.")
        return
    rate = min(48000, int(inf.get("sample_rate") or 48000))
    s = media.pcm(c.path, rate=rate)
    seconds = len(s) / rate
    c.facts.update({"seconds": r3(seconds), "sample_rate": inf.get("sample_rate"), "channels": inf.get("channels"),
                    "codec": inf.get("acodec")})
    peak = max(map(abs, s)) if s else 0
    peak_db = 20 * math.log10(peak / 32768) if peak else -120.0
    c.facts["peak_db"] = round(peak_db, 1)
    c.add("info", f"{seconds:.2f} s, {inf.get('sample_rate')} Hz, {_plural(int(inf.get('channels') or 0), 'channel')}, "
                  f"peak {peak_db:.1f} dB.")
    if peak_db <= -60:
        c.add("fail", "It is silent.")
        return
    if peak >= 32700:
        c.add("warn", "It reaches full scale, so it may distort.")
    n = max(1, rate // 20)  # 50 ms
    rms = [math.sqrt(sum(map(mul, s[i:i + n], s[i:i + n])) / n) for i in range(0, len(s) - n + 1, n)]
    if len(rms) >= 4:
        loud = sorted(rms)[int(0.95 * (len(rms) - 1))]
        tail = rms[-1]
        c.facts["end_level_db"] = round(20 * math.log10(tail / loud), 1) if tail > 0 and loud > 0 else -120.0
        if loud > 0 and tail >= 0.1 * loud:
            line = c.rel.startswith(("voice/", "sfx/")) or c.data is None
            c.add("warn" if line else "info",
                  "It is still sounding in its last 50 ms" + (": the last word or sound may be cut off. Make it "
                                                              "again, or check its end by ear." if line else "."))


# ------------------------------------------------------------------ the command

def _not_media(path: Path) -> str:
    """Why a file cannot be media at all (empty, or a saved web page or error message), else an empty string."""
    if path.stat().st_size == 0:
        return "The file is empty (0 bytes). Download or save it again."
    with path.open("rb") as fh:
        head = fh.read(1024)
    if head.lstrip()[:1] in (b"<", b"{", b"[") or b"<html" in head.lower():
        return ("It is a web page or an error message saved under a media file's name, not media. The link may have "
                "expired or needed a sign-in: download or save it again.")
    return ""


def _film_of(path: Path) -> Path | None:
    for folder in [path.parent] + list(path.parent.parents):
        if (folder / film_mod.FILE).exists():
            return folder
    try:
        return film_mod.find(None)
    except Problem:
        return None


def _shot_for(folder: Path, data: dict, path: Path) -> dict | None:
    """The shot a take belongs to: film.json's pick, then an order id in the name, then a shot id in the name."""
    shots = data.get("shots", [])
    for s in shots:
        if s.get("take") and (folder / s["take"]).resolve() == path:
            return s
    ids = {str(s.get("id", "")).lower(): s for s in shots if s.get("id")}
    stem = path.stem.lower()
    for cand in (stem, stem.rsplit("-", 1)[0]):
        order = folder / "orders" / f"{cand}.json"
        if order.exists():
            try:
                sid = str(read_json(order, default={}).get("shot", "")).lower()
            except Problem:
                sid = ""
            if sid in ids:
                return ids[sid]
    for token in re.split(r"[-_. ]+", stem):
        if token in ids:
            return ids[token]
    return None


def _next_command(c: _Check, kind: str) -> str:
    if not c.folder:
        return ""
    film = f"--film {arg(c.folder)}"
    shot = c.shot
    if kind == "delivery":
        return f"si01.py deliver {film}" if c.fails() else f"si01.py where {film}"
    if kind == "cut":
        short = c.facts.get("short_takes") or []
        if short:  # a take that runs out is fixed by a longer take, not by cutting again
            stage = short[0]["stage"]
            ids = ",".join(x["shot"] for x in short if x["stage"] == stage)
            return f"si01.py order {stage} --shots {ids} {film}"
        return f"si01.py cut {film}" if c.fails() else f"si01.py where {film}"
    if kind in ("still", "take", "sung") and shot:
        slot = "still" if kind == "still" else "take"
        if c.fails():
            stage = "still" if kind == "still" else (shot.get("kind") if shot.get("kind") in ("sung", "talk") else "take")
            return f"si01.py order {stage} --shots {shot['id']} {film}"
        picked = shot.get(slot) and (c.folder / shot[slot]).resolve() == c.path
        return f"si01.py where {film}" if picked else f"si01.py pick {shot['id']} {arg(c.rel)} {film}"
    return f"si01.py where {film}"


def cmd_check(args) -> dict:
    """Check one media file and say what is wrong. Reads args.file, and args.kind, args.film and args.shot if set."""
    raw = getattr(args, "file", None)
    if not raw:
        raise Problem("Give a file to check: si01.py check FILE")
    film_arg = getattr(args, "film", None)
    folder = film_mod.find(film_arg) if film_arg else None
    path = Path(raw).expanduser()
    if not path.exists() and folder and not path.is_absolute() and (folder / path).exists():
        path = folder / path
    if not path.exists():
        raise Problem(f"{raw} does not exist.")
    if not path.is_file():
        raise Problem(f"{raw} is a folder. Give one file.")
    path = path.resolve()
    if folder is None:
        folder = _film_of(path)
    data = film_mod.load(folder) if folder else None
    rel = film_mod.rel(folder, path) if folder else str(path)
    inside = bool(folder) and not Path(rel).is_absolute()
    top = rel.split("/", 1)[0] if inside else ""

    kind_arg = str(getattr(args, "kind", None) or "").strip().lower()
    if kind_arg and kind_arg not in KINDS:
        raise Problem(f"The check knows no kind {kind_arg!r}. Use one of: still, take, sung, talk, cut, deliver, sound.")
    kind = KINDS.get(kind_arg, "")
    shot_id = getattr(args, "shot", None)
    if shot_id and data is None:
        raise Problem("A shot needs its film: run the check inside the film folder, or pass --film PATH.")
    shot = film_mod.shot(data, shot_id) if shot_id else None
    ext = path.suffix.lower()
    broken = _not_media(path)
    if ext in media.IMAGE_EXT:  # --kind steers videos; a picture is always a still
        kind = "still"
        if shot is None and data is not None:
            shot = next((s for s in data.get("shots", []) if s.get("still")
                         and (folder / s["still"]).resolve() == path), None)
    elif ext in media.AUDIO_EXT:  # and a sound file is always a sound
        kind = "sound"
    elif ext in media.VIDEO_EXT:
        if kind in ("still", "sound"):
            raise Problem(f"{path.name} is a video. Check it as a take, sung, cut or deliver.")
        if shot is None and data is not None and kind in ("", "take", "sung"):
            shot = _shot_for(folder, data, path)
        if not kind and broken:
            kind = "take"
        elif not kind:
            if top == "out" or (not inside and path.parent.name == "out"):
                kind = "delivery"
            elif top == "cut" or (not inside and path.parent.name == "cut"):
                kind = "cut"
            elif shot is not None:
                kind = "take"
            else:
                try:
                    length = media.info(path)["duration"]
                except Problem:
                    length = 0.0
                song_len = float((data or {}).get("song", {}).get("duration") or 0)
                kind = ("cut" if data is not None and song_len and length >= 0.8 * song_len
                        else "delivery" if data is None and length >= 45 else "take")
    else:
        raise Problem(f"{path.name} is not a picture, video or sound file the check reads "
                      f"({', '.join(media.IMAGE_EXT + media.VIDEO_EXT + media.AUDIO_EXT)}).")

    c = _Check(path, folder if data is not None else None, data, rel, shot)
    sung = False
    if kind == "sung":
        sung = True
    elif kind == "take" and shot is not None:
        has_slice = bool(folder) and (folder / "song" / "slices" / f"{shot['id']}.wav").exists()
        sung = shot.get("kind") in ("sung", "talk") or (bool(shot_id) and has_slice)
    if broken:
        c.add("fail", broken)
    elif kind == "still":
        _check_still(c)
    elif kind in ("take", "sung"):
        _check_take(c, sung)
    elif kind == "cut":
        _check_cut(c)
    elif kind == "delivery":
        _check_delivery(c)
    else:
        _check_sound(c)

    order = {"fail": 0, "warn": 1, "info": 2}
    c.findings.sort(key=lambda f: order.get(f["level"], 3))
    fails = c.fails()
    warns = sum(1 for f in c.findings if f["level"] == "warn")
    label = {"still": "a still", "take": "a take", "cut": "a cut", "delivery": "a delivery file",
             "sound": "a sound"}.get(kind, "a take")
    if kind in ("take", "sung") and sung:
        label = f"a {'talking' if (shot or {}).get('kind') == 'talk' or kind_arg == 'talk' else 'sung'} take"
    if shot is not None and kind in ("still", "take", "sung"):
        label += f" of {shot['id']}"
    verdict = ("no fails or warnings" if not (fails or warns) else
               ", ".join(x for x in (_plural(fails, "fail") if fails else "", _plural(warns, "warning") if warns else "")
                         if x))
    line = "\n".join([f"{rel} ({label}): {verdict}."] + [f"[{f['level']}] {f['message']}" for f in c.findings])
    result = {"file": rel, "kind": "sung" if sung else kind,
              "shot": (shot or {}).get("id", ""), "findings": c.findings, "fails": fails, "warnings": warns,
              "facts": c.facts}
    if c.folder:
        film_mod.log(c.folder, f"Checked {rel} as {label}: {verdict}.")
    return done(result, line, _next_command(c, kind), c.files)
