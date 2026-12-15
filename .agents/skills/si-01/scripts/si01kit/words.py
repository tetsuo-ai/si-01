"""The words: the sung words from the song map, drawn on the cut.

`si01.py words [--style low|center|karaoke]` reads song/map.json and cut/cut.mp4 and writes three files:

- cut/words.mp4: the cut with the words drawn in. Same frames, same length, the cut's own sound.
- cut/words.json: every word with its time and its first drawn frame, and every row with the frames it is up.
- cut/words.ass: the same words as an ASS subtitle file, for an editor or a player.

The styles:

- low: low on the left, short rows of a few words. Each word appears on its own start and the row clears at the
  end of its line.
- center: one large line in the middle. Each word appears on its own start.
- karaoke: the whole line low in the middle from its first word on. Each word lights up on its own start.

In a tall frame, such as the vertical, the low and karaoke rows sit lower than in a wide one: two rows fill about 84
to 90 percent of the height. At 70 to 76 percent they crossed her mouth in a close shot.

Every style is white type with a soft dark shadow, sized for a phone. No word is ever drawn before its start: a
word's first drawn frame is the first frame at or after its start time. Every word in the map is drawn exactly once,
and the kit proves it by reading the words back out of the ASS file before it draws anything.

The words are drawn by libass through ffmpeg's subtitles filter, with the kit's own fonts (fonts/, Archivo under the
SIL Open Font License). An ffmpeg without libass gets the same layout drawn with drawtext.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import struct
import tempfile
from fractions import Fraction
from pathlib import Path

from . import film, media
from .out import Problem, arg, done, r3, read_json, replace, sha256_files, write_json

FONTS = Path(__file__).resolve().parents[1] / "fonts"
FACES = {  # kind: (file, the family name libass looks for, the ASS Bold field)
    "semibold": ("Archivo-SemiBold.ttf", "Archivo SemiBold", 0),
    "bold": ("Archivo-Bold.ttf", "Archivo", -1),
    "mono": ("JetBrainsMono-Regular.ttf", "JetBrains Mono", 0),
}
FALLBACK_FAMILY = "Sans"  # fontconfig's common sans, used only when the kit's fonts folder is missing

# em: the type size as a share of the frame's short side. words: most words in a row. width: the widest row as a
# share of the frame width. rows: most rows up at once. step: the distance between baselines, in ems.
STYLES = {
    "low": {"face": "semibold", "em": 0.065, "align": "left", "words": 4, "width": 0.62, "rows": 2, "step": 1.2},
    "center": {"face": "bold", "em": 0.095, "align": "center", "words": 7, "width": 0.86, "rows": 2, "step": 1.08},
    "karaoke": {"face": "semibold", "em": 0.06, "align": "center", "words": 8, "width": 0.84, "rows": 2, "step": 1.2},
}
DEFAULT_STYLE = "low"
# The last row's baseline of the low and karaoke styles, as a share of the frame height above its bottom edge. A wide
# frame keeps its rows low on the left, clear of a face in the middle. A tall frame (the vertical) puts two rows at
# about 84 to 90 percent of the height; at 0.24 they sat at 70 to 76 percent, across her mouth in a close shot.
FLOOR = {"wide": 0.09, "tall": 0.095}

# Alphas in ASS order (00 is solid, FF is clear): the fill, the soft halo, the shadow.
SHOWN = ("00", "A0", "78")
DIM = ("8C", "E0", "D8")       # karaoke: a word that is up but not sung yet
GONE = ("FF", "FF", "FF")
HALO = 0.05                     # the halo's width, in ems (blurred, so it reads as shade, not a stroke)
DROP = 0.045                    # the shadow's offset down and right, in ems
BLUR = 0.09                     # the blur on the halo and the shadow, in ems

FADE_OUT = 0.16                 # seconds a row takes to clear
BRIDGE = 0.5                    # a gap this short between lines is bridged: the row stays until the next line
SPLIT_GAP = 2.5                 # a pause this long inside one line starts a new row group
LOOSE_GAP = 0.8                 # with no line numbers in the map, a pause this long starts a new line

FUNCTION_WORDS = frozenset(
    "a an the and or but nor of to in on at by for with from into onto upon as than that if so my your our their "
    "his her its i i'm i'll i've i'd".split())
PUNCT_END = tuple(",.;:!?") + ("\u2026", "\u2014", "\u2013", ")")


# ------------------------------------------------------------------ fonts

def font_file(kind: str = "semibold") -> Path:
    """The kit's font file for a kind: semibold, bold or mono. Other parts of the kit may draw with these too."""
    return FONTS / FACES[kind][0]


class Face:
    """The few numbers the layout needs from a TrueType or OpenType font, read with the standard library."""

    def __init__(self, path):
        self.path = Path(path)
        data = self.path.read_bytes()
        if data[:4] not in (b"\x00\x01\x00\x00", b"true", b"OTTO"):
            raise Problem(f"{self.path.name} is not a TrueType or OpenType font.")
        tables = {}
        for k in range(struct.unpack_from(">H", data, 4)[0]):
            tag, _, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * k)
            tables[tag.decode("latin-1")] = offset
        for need in ("head", "hhea", "hmtx", "cmap"):
            if need not in tables:
                raise Problem(f"The font {self.path.name} has no {need} table.")
        self.upm = struct.unpack_from(">H", data, tables["head"] + 18)[0] or 1000
        self.ascender, self.descender = struct.unpack_from(">hh", data, tables["hhea"] + 4)
        metrics = struct.unpack_from(">H", data, tables["hhea"] + 34)[0]
        self.win_ascent, self.win_descent = self.ascender, -self.descender
        self.cap_height = int(self.ascender * 0.7)
        if "OS/2" in tables:
            o = tables["OS/2"]
            self.win_ascent, self.win_descent = struct.unpack_from(">HH", data, o + 74)
            if struct.unpack_from(">H", data, o)[0] >= 2:
                self.cap_height = struct.unpack_from(">h", data, o + 88)[0] or self.cap_height
        self.advances = struct.unpack_from(f">{metrics * 2}H", data, tables["hmtx"])[0::2]
        self.cmap = _cmap(data, tables["cmap"])

    def has(self, ch: str) -> bool:
        return ord(ch) in self.cmap

    def width(self, text: str, em: float) -> float:
        """The advance width of text at an em size in pixels (kerning left out: a pixel or two per word)."""
        last = len(self.advances) - 1
        units = sum(self.advances[min(self.cmap.get(ord(c), 0), last)] for c in text)
        return units * em / self.upm

    def ass_size(self, em: float) -> float:
        """The ASS font size that gives this em: libass scales a font so its win ascent plus descent is the size."""
        return em * (self.win_ascent + self.win_descent) / self.upm

    def ass_descent(self) -> float:
        """The share of the ASS font size that libass puts under the baseline."""
        return self.win_descent / max(1, self.win_ascent + self.win_descent)


def _cmap(data: bytes, base: int) -> dict:
    """Code point to glyph, from the best Unicode subtable (format 12, else format 4)."""
    found = {}
    for k in range(struct.unpack_from(">H", data, base + 2)[0]):
        platform, encoding, offset = struct.unpack_from(">HHI", data, base + 4 + 8 * k)
        if platform not in (0, 3):
            continue
        fmt = struct.unpack_from(">H", data, base + offset)[0]
        found.setdefault(fmt, base + offset)
    cmap = {}
    if 12 in found:
        o = found[12]
        for k in range(struct.unpack_from(">I", data, o + 12)[0]):
            first, last, glyph = struct.unpack_from(">III", data, o + 16 + 12 * k)
            if last - first <= 70000:
                for c in range(first, last + 1):
                    cmap[c] = glyph + c - first
    elif 4 in found:
        o = found[4]
        seg2 = struct.unpack_from(">H", data, o + 6)[0]
        seg = seg2 // 2
        ends = struct.unpack_from(f">{seg}H", data, o + 14)
        starts = struct.unpack_from(f">{seg}H", data, o + 16 + seg2)
        deltas = struct.unpack_from(f">{seg}h", data, o + 16 + 2 * seg2)
        ranges_at = o + 16 + 3 * seg2
        ranges = struct.unpack_from(f">{seg}H", data, ranges_at)
        for k in range(seg):
            if starts[k] == 0xFFFF:
                continue
            for c in range(starts[k], ends[k] + 1):
                if ranges[k] == 0:
                    glyph = (c + deltas[k]) & 0xFFFF
                else:
                    glyph = struct.unpack_from(">H", data, ranges_at + 2 * k + ranges[k] + 2 * (c - starts[k]))[0]
                    glyph = (glyph + deltas[k]) & 0xFFFF if glyph else 0
                if glyph:
                    cmap[c] = glyph
    return cmap


# ------------------------------------------------------------------ the cut's clock

class Clock:
    """Frame times of the cut as exact fractions. Frame f shows at t0 + f / fps, the time ffmpeg's filters see."""

    def __init__(self, fps: Fraction, t0: Fraction, frames: int):
        self.fps, self.t0, self.frames = fps, t0, frames

    def time(self, f: int) -> Fraction:
        return self.t0 + Fraction(f) / self.fps

    def first_at(self, t: Fraction) -> int:
        """The first frame that shows at or after time t."""
        return max(0, math.ceil((t - self.t0) * self.fps))

    def edge_ms(self, f: int) -> int:
        """Half way between frames f - 1 and f, in milliseconds: a switch there lands exactly on frame f."""
        return round((self.t0 + Fraction(2 * f - 1, 2) / self.fps) * 1000)

    def edge_s(self, f: int) -> float:
        return float(self.t0 + Fraction(2 * f - 1, 2) / self.fps)


def _ms(t) -> Fraction:
    """A map time as exact milliseconds, rounded up, so a word is never placed before its start."""
    return Fraction(math.ceil(float(t) * 1000 - 1e-6), 1000)


def _clock(cut: Path) -> tuple[Clock, dict]:
    data = media.probe(cut)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video:
        raise Problem(f"{cut.name} has no picture.")
    fps = Fraction(0)
    for key in ("avg_frame_rate", "r_frame_rate"):
        try:
            fps = Fraction(video.get(key) or "0/1")
        except (ValueError, ZeroDivisionError):
            fps = Fraction(0)
        if fps > 0:
            break
    if fps <= 0:
        raise Problem(f"{cut.name} has no frame rate ffprobe can read. Make the cut again with: si01.py cut")
    try:
        t0 = Fraction(video.get("start_time") or "0") - Fraction(data.get("format", {}).get("start_time") or "0")
    except ValueError:
        t0 = Fraction(0)
    t0 = max(Fraction(0), t0)
    facts = media.info(cut)
    frames = facts.get("frames") or media.count_frames(cut)
    if frames <= 0:
        raise Problem(f"{cut.name} holds no frames ffprobe can count.")
    return Clock(fps, t0, frames), facts


# ------------------------------------------------------------------ the plan: rows, pages and frames

def _text(word: str) -> str:
    """A word as ASS and drawtext can draw it: one line, no override braces, no backslash."""
    text = " ".join(str(word).split())
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def _words(song_map: dict) -> tuple[list, int]:
    lines = song_map.get("lines") or []
    out, empty = [], 0
    for i, w in enumerate(song_map.get("words") or []):
        if not isinstance(w, dict):
            raise Problem(f"Word {i + 1} in song/map.json is not a word entry ({w!r}). Each word is "
                          '{"w": "word", "start": 0.0, "end": 0.0, "line": 0}. Fix the map, or make it again with: '
                          "si01.py map")
        text = _text(w.get("w", ""))
        if not text:
            empty += 1
            continue
        try:
            start = _ms(w["start"])
            end = _ms(w["start"] if w.get("end") is None else w["end"])  # no end, or an empty one: it ends as it starts
        except (KeyError, TypeError, ValueError):
            raise Problem(f"Word {i + 1} in song/map.json ({w.get('w', '')!r}) has no start time. Fix the map, or "
                          "make it again with: si01.py map")
        if start < 0:
            raise Problem(f"Word {i + 1} in song/map.json ({text!r}) starts before the song does. Fix the map.")
        line = w.get("line")
        line = line if isinstance(line, int) and 0 <= line < len(lines) else None
        out.append({"i": i, "w": text, "src": w.get("w", ""), "start": start, "end": max(start, end), "line": line})
    out.sort(key=lambda x: (x["start"], x["i"]))
    return out, empty


def _groups(words: list, lines: list, clock: Clock) -> list:
    """Words in time order, cut into the map's lines (a new group where the line changes or the singer pauses long)."""
    groups = []
    for w in words:
        w["frame"] = clock.first_at(w["start"])
        g = groups[-1] if groups else None
        if g:
            last = g["words"][-1]
            gap = w["start"] - last["end"]
            if w["line"] is not None and g["line"] is not None:
                same = w["line"] == g["line"] and gap < SPLIT_GAP
            else:
                same = w["line"] is None and g["line"] is None and gap < LOOSE_GAP
            if same or w["frame"] <= last["frame"]:  # a word that lands on the last one's frame shares its row group
                g["words"].append(w)
                continue
        groups.append({"line": w["line"], "words": [w]})
    for k, g in enumerate(groups):
        last = g["words"][-1]
        end = last["end"]
        line = lines[g["line"]] if g["line"] is not None else None
        if line is not None and (k + 1 == len(groups) or groups[k + 1]["line"] != g["line"]):
            try:
                end = max(end, _ms(line.get("end", 0)))
            except (TypeError, ValueError):
                pass
        g["end"] = end
    return groups


def _break_cost(word: dict, gap: float) -> float:
    """What it costs to end a row on this word: function words are bad ends, punctuation and pauses are good ones."""
    bare = word["w"].lower().strip("\"'()[]" + "".join(PUNCT_END))
    cost = 1.2 if bare in FUNCTION_WORDS else 0.0
    if word["w"].endswith(PUNCT_END):
        cost -= 0.8
    if gap > 0.2:
        cost -= min(gap, 1.0)
    return cost


def _split(ws: list, widths: list, space: float, max_w: float, max_n: int) -> list:
    """Break one line into rows: the fewest rows that fit (or one more if it reads better), balanced, ending well."""
    n = len(ws)

    def row_w(i, j):
        return sum(widths[i:j]) + space * (j - i - 1)

    def fits(i, j):
        return j - i == 1 or (j - i <= max_n and row_w(i, j) <= max_w)

    fewest, i = 0, 0
    while i < n:
        j = i + 1
        while j < n and fits(i, j + 1):
            j += 1
        fewest, i = fewest + 1, j
    gaps = [float(ws[k + 1]["start"] - ws[k]["end"]) for k in range(n - 1)] + [0.0]
    best = None
    for rows in range(fewest, min(n, fewest + 1) + 1):
        target = (sum(widths) + space * (n - rows)) / rows
        inf = float("inf")
        cost = [[inf] * (n + 1) for _ in range(rows + 1)]
        back = [[0] * (n + 1) for _ in range(rows + 1)]
        cost[0][0] = 0.0
        for r in range(1, rows + 1):
            for j in range(1, n + 1):
                for i in range(j - 1, -1, -1):
                    if not fits(i, j):
                        break
                    if cost[r - 1][i] == inf:
                        continue
                    c = cost[r - 1][i] + 2.0 * ((row_w(i, j) - target) / max(target, 1.0)) ** 2
                    if j - i == 1 and n >= 3:
                        c += 0.6
                    if j < n:
                        c += _break_cost(ws[j - 1], gaps[j - 1])
                    if c < cost[r][j]:
                        cost[r][j], back[r][j] = c, i
        if cost[rows][n] == inf:
            continue
        total = cost[rows][n] + 0.9 * (rows - fewest)  # one more row needs more than one good break to pay
        if best is None or total < best[0]:
            cuts, j = [], n
            for r in range(rows, 0, -1):
                cuts.append((back[r][j], j))
                j = back[r][j]
            best = (total, list(reversed(cuts)))
    return [list(range(i, j)) for i, j in best[1]]


def plan(song_map: dict, style: str, width: int, height: int, clock: Clock, face: Face) -> dict:
    """Where and when every word is drawn. Both drawers (libass and drawtext) draw from this one plan."""
    if style not in STYLES:
        raise Problem(f"There is no words style called {style!r}. Pick one of: {', '.join(STYLES)}.")
    s = STYLES[style]
    words, empty = _words(song_map)
    if not words:
        raise Problem("The song map has no words with times. Make it with: si01.py map (from Suno, ElevenLabs or "
                      "whisper), or import word times with: si01.py map --from manual --file FILE")
    lines = song_map.get("lines") or []
    groups = _groups(words, lines, clock)
    late = [w for w in words if w["frame"] >= clock.frames]
    if late:
        end = float(clock.time(clock.frames - 1))
        names = ", ".join(f"{w['w']!r} at {float(w['start']):.3f} s" for w in late[:5])
        raise Problem(f"The cut's last frame is at {end:.3f} s, but {len(late)} words start later ({names}). Make the "
                      "cut as long as the song (si01.py cut), or take those words out of song/map.json.")

    W, H = width, height
    portrait = H > W
    em = s["em"] * min(W, H)
    side = (0.08 if portrait else 0.06) * W
    bottom = H - FLOOR["tall" if portrait else "wide"] * H
    max_w = min(s["width"] * W, W - 2 * side)
    if style == "low" and portrait:
        max_w = W - 2 * side
    space = face.width(" ", em)
    step = s["step"] * em
    cap = face.cap_height / face.upm * em
    fade = max(0, round(FADE_OUT * float(clock.fps)))

    pages = []
    for g in groups:
        ws = g["words"]
        rows = _split(ws, [face.width(w["w"], em) for w in ws], space, max_w, s["words"])
        chunk = []
        for r in rows:
            # a new page only where its first word lands after the last word up; otherwise the row joins the page
            if chunk and len(chunk) >= s["rows"] and ws[r[0]]["frame"] > ws[chunk[-1][-1]]["frame"]:
                pages.append({"group": g, "rows": chunk})
                chunk = []
            chunk.append(r)
        pages.append({"group": g, "rows": chunk})

    out_rows, out_words = [], []
    for p, page in enumerate(pages):
        ws = page["group"]["words"]
        members = [ws[k] for r in page["rows"] for k in r]
        first = members[0]["frame"]
        last = max(w["frame"] for w in members)
        nxt = pages[p + 1] if p + 1 < len(pages) else None
        nxt_first = None
        if nxt:
            nxt_first = nxt["group"]["words"][nxt["rows"][0][0]]["frame"]
        if nxt and nxt["group"] is page["group"]:
            clear = nxt_first
        else:
            end = page["group"]["end"]
            if nxt:
                nxt_start = nxt["group"]["words"][0]["start"]
                if nxt_start - end <= Fraction(BRIDGE):
                    end = nxt_start
            clear = clock.first_at(end)
            if nxt_first is not None:
                clear = min(clear, nxt_first)
        clear = max(clear, last + 1)
        fade_frames = max(0, min(fade, clear - last - 1))
        n_rows = len(page["rows"])
        for i, r in enumerate(page["rows"]):
            row_words = [ws[k] for k in r]
            texts = [w["w"] for w in row_words]
            row_w = sum(face.width(t, em) for t in texts) + space * (len(texts) - 1)
            scale = min(1.0, max_w / row_w) if row_w > 0 else 1.0
            if style == "center":
                base = H / 2 + (i - (n_rows - 1) / 2) * step + cap / 2
            else:
                base = bottom - (n_rows - 1 - i) * step
            x = side if s["align"] == "left" else W / 2
            left = side if s["align"] == "left" else W / 2 - row_w * scale / 2
            row = {"index": len(out_rows), "text": " ".join(texts), "line": page["group"]["line"], "page": p,
                   "align": s["align"], "x": x, "left": left, "baseline": base, "scale": scale,
                   "show": first if style == "karaoke" else row_words[0]["frame"], "clear": clear,
                   "fade": fade_frames, "words": []}
            offset = 0.0
            for w in row_words:
                w["row"] = row["index"]
                w["until"] = clear
                w["x"] = left + offset * scale
                offset += face.width(w["w"], em) + space
                row["words"].append(len(out_words))
                out_words.append(w)
            out_rows.append(row)
    missing = sorted({c for w in words for c in w["w"] if not c.isspace() and not face.has(c)})
    return {"style": style, "width": W, "height": H, "em": em, "space": space, "rows": out_rows, "words": out_words,
            "empty": empty, "missing": missing, "clock": clock}


# ------------------------------------------------------------------ the ASS file

def _cs(ms: int) -> str:
    cs = max(0, int(ms)) // 10
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _alphas(a: tuple) -> str:
    return f"\\1a&H{a[0]}&\\3a&H{a[1]}&\\4a&H{a[2]}&"


def ass_text(pl: dict, face_name: str, bold: int, face: Face, title: str = "") -> str:
    clock = pl["clock"]
    size = face.ass_size(pl["em"])
    blur = BLUR * pl["em"]
    head = [
        "[Script Info]",
        "; The sung words from the song map, drawn on the cut by the SI-01 kit (si01.py words).",
        f"Title: {' '.join((title or 'words').split())}",
        "ScriptType: v4.00+",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: None",
        f"PlayResX: {pl['width']}",
        f"PlayResY: {pl['height']}",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: words,{face_name},{size:.1f},&H00FFFFFF,&H00FFFFFF,&H{SHOWN[1]}000000,&H{SHOWN[2]}000000,{bold},0,0,0,"
        f"100,100,0,0,1,{HALO * pl['em']:.1f},{DROP * pl['em']:.1f},1,0,0,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events = []
    for row in pl["rows"]:
        words = [pl["words"][k] for k in row["words"]]
        begin = min([row["show"]] + [w["frame"] for w in words])
        start_ms = 0 if begin == 0 else max(0, (clock.edge_ms(begin) // 10 - 1) * 10)
        visible_to_end = row["clear"] >= clock.frames
        end_ms = (int(float(clock.time(clock.frames)) * 1000) + 1000) if visible_to_end else \
            (math.ceil(clock.edge_ms(row["clear"]) / 10) + 1) * 10
        anchor = 1 if row["align"] == "left" else 2
        y = row["baseline"] + face.ass_descent() * size * row["scale"]
        scale = "" if row["scale"] >= 0.999 else f"\\fscx{row['scale'] * 100:.0f}\\fscy{row['scale'] * 100:.0f}"
        text = [f"{{\\an{anchor}\\pos({row['x']:.1f},{y:.1f})\\blur{blur:.1f}{scale}}}"]

        def at(f):
            return max(0, clock.edge_ms(f) - start_ms)

        for k, w in enumerate(words):
            # A switch is a transform from t to the same t: the word is whole on its first frame, never half drawn.
            tags = []
            lit_from = at(w["frame"])
            if pl["style"] == "karaoke":
                show_from = at(row["show"])
                if show_from <= 0 and lit_from <= 0:
                    tags.append(_alphas(SHOWN))
                else:
                    tags.append(_alphas(GONE if show_from > 0 else DIM))
                    if show_from > 0:
                        tags.append(f"\\t({show_from},{show_from},{_alphas(DIM)})")
                    tags.append(f"\\t({lit_from},{lit_from},{_alphas(SHOWN)})")
            elif lit_from <= 0:
                tags.append(_alphas(SHOWN))
            else:
                tags.append(_alphas(GONE))
                tags.append(f"\\t({lit_from},{lit_from},{_alphas(SHOWN)})")
            if not visible_to_end:
                tags.append(f"\\t({at(row['clear'] - row['fade'])},{at(row['clear'])},{_alphas(GONE)})")
            text.append("{" + "".join(tags) + "}" + w["w"] + (" " if k + 1 < len(words) else ""))
        events.append(f"Dialogue: 0,{_cs(start_ms)},{_cs(end_ms)},words,,0,0,0,,{''.join(text)}")
    return "\n".join(head + events) + "\n"


_EVENT = re.compile(r"^Dialogue:\s*\d+,(\d+):(\d\d):(\d\d)\.(\d\d),[^,]*,([^,]*),(?:[^,]*,){5}(.*)$")
_SEGMENT = re.compile(r"\{([^}]*)\}([^{]*)")
_TRANSFORM = re.compile(r"\\t\((\d+),(\d+),((?:\\[^\\)]+)+)\)")


def count_back(ass: str, clock: Clock) -> list:
    """Read the words back out of an ASS file: each drawn word with the first frame it is fully lit on."""
    found = []
    for line in ass.splitlines():
        m = _EVENT.match(line.strip())
        if not m or m.group(5).strip() != "words":
            continue
        start_ms = ((int(m.group(1)) * 60 + int(m.group(2))) * 60 + int(m.group(3))) * 1000 + int(m.group(4)) * 10
        for tags, text in _SEGMENT.findall(m.group(6)):
            word = text.replace("\\N", " ").replace("\\h", " ").strip()
            if not word:
                continue
            lit = None
            for t1, _, inner in _TRANSFORM.findall(tags):
                if f"\\1a&H{SHOWN[0]}&" in inner:
                    lit = start_ms + int(t1)
                    break
            if lit is None:
                lit = start_ms
            frame = max(0, math.ceil((Fraction(lit, 1000) - clock.t0) * clock.fps))
            found.append({"w": word, "frame": frame})
    return found


def _prove(pl: dict, ass: str) -> None:
    """Every word in the map is in the ASS file exactly once, on its planned frame, never before its start."""
    back = count_back(ass, pl["clock"])
    want = pl["words"]
    if len(back) != len(want):
        raise Problem(f"The words file holds {len(back)} words but the song map has {len(want)}. Nothing was drawn. "
                      "This is a fault in the kit: keep song/map.json and report it.")
    clock = pl["clock"]
    for got, w in zip(back, want):
        if got["w"] != w["w"] or got["frame"] != w["frame"] or clock.time(got["frame"]) < w["start"]:
            raise Problem(f"The words file puts {got['w']!r} on frame {got['frame']}, but the plan has {w['w']!r} on "
                          f"frame {w['frame']} (start {float(w['start']):.3f} s). Nothing was drawn. This is a fault "
                          "in the kit: keep song/map.json and report it.")


# ------------------------------------------------------------------ drawing

def _value(text: str) -> str:
    """One filter option value, quoted for ffmpeg's option parser and escaped again for its filtergraph parser: the
    kit's one escaper, for any text."""
    return media.filter_value(text, path=False)


def _audio(facts: dict) -> list:
    if not facts.get("has_audio"):
        return []
    return ["-c:a", "copy"] if facts.get("acodec") == "aac" else media.aac()


# Every frame of the cut goes out as itself, at its own time: no frame added or dropped to even out the rate.
# ffmpeg 5.1 and newer call this -fps_mode; older builds call it -vsync.
PASS_FRAMES = (["-fps_mode", "passthrough"], ["-vsync", "passthrough"])


def _run_first(variants: list, what: str, cwd=None) -> None:
    """Run the first form of a command this ffmpeg understands (builds of different years name a few options
    differently). Any other failure is reported as it is."""
    for k, args in enumerate(variants):
        try:
            media.ffmpeg(args, what=what, cwd=cwd)
            return
        except Problem as exc:
            if "Unrecognized option" not in str(exc) or k + 1 == len(variants):
                raise


def _draw_libass(cut: Path, ass_path: Path, out: Path, facts: dict, fonts: Path | None, work: Path) -> None:
    """The words drawn by libass, with ffmpeg run inside work: the ASS file and the fonts are copied there under short
    ASCII names, so no path has to pass through the filter (a font under a user folder spelled in other letters
    would not open on Windows)."""
    shutil.copyfile(ass_path, work / "words.ass")
    opts = "filename=words.ass"
    sub = media.fonts_in(work, fonts) if fonts is not None else ""
    if sub:
        opts += f":fontsdir={sub}"
    head = ["-i", os.path.abspath(cut), "-map", "0:v:0", "-map", "0:a:0?", "-vf", f"subtitles={opts}"]
    tail = media.x264() + _audio(facts) + media.strip_meta() + [os.path.abspath(out)]
    _run_first([head + keep + tail for keep in PASS_FRAMES], "drawing the words with libass", cwd=work)


def drawtext_graph(pl: dict, font) -> tuple[str, int]:
    """The same plan as one drawtext filter graph: a blurred shadow layer under white words. Returns the graph and
    how many words it lights. font is a font file's path, or its name in the folder ffmpeg runs in, or None for the
    system's sans."""
    clock = pl["clock"]
    em = pl["em"]
    if isinstance(font, str) and font:
        face = f"fontfile={media.filter_value(font)}"
    else:
        face = f"fontfile={media.filter_value(Path(font).resolve())}" if font else f"font={_value(FALLBACK_FAMILY)}"
    dx = dy = max(1, round(DROP * em))
    halo = max(1, round(HALO * em))
    end_s = float(clock.time(clock.frames)) + 1.0
    shade, light, lit = [], [], 0
    for row in pl["rows"]:
        size = max(1, round(em * row["scale"]))
        gone = row["clear"] < clock.frames
        c1, c2 = clock.edge_s(row["clear"] - row["fade"]), clock.edge_s(row["clear"])
        for k in row["words"]:
            w = pl["words"][k]
            a1 = clock.edge_s(w["frame"])
            fade_out = f"if(lt(t,{c1:.6f}),1,max(0,({c2:.6f}-t)/{max(c2 - c1, 1e-6):.6f}))" if gone else "1"
            until = f"*lt(t,{c2:.6f})" if gone else ""
            spans = [(f"gte(t,{a1:.6f}){until}", fade_out, 1.0, True)]
            if pl["style"] == "karaoke" and row["show"] < w["frame"]:
                dim = (255 - int(DIM[0], 16)) / 255
                spans.append((f"gte(t,{clock.edge_s(row['show']):.6f})*lt(t,{a1:.6f})", "1", dim, False))
            for enable, alpha, strength, is_lit in spans:
                common = f"{face}:text={_value(w['w'])}:expansion=none:fontsize={size}"
                y = f"{row['baseline']:.1f}-ascent"
                shade.append(f"drawtext={common}:fontcolor=black:borderw={halo}:bordercolor=black:"
                             f"x={w['x'] + dx:.1f}:y={y}+{dy}:alpha='{strength * 0.6:.3f}*{alpha}':enable='{enable}'")
                light.append(f"drawtext={common}:fontcolor=white:x={w['x']:.1f}:y={y}:"
                             f"alpha='{strength:.3f}*{alpha}':enable='{enable}'")
                lit += 1 if is_lit else 0
    blur = max(1, round(BLUR * em))
    fps = f"{clock.fps.numerator}/{clock.fps.denominator}"
    graph = (f"color=c=black@0:s={pl['width']}x{pl['height']}:r={fps}:d={end_s:.3f},format=yuva420p,"
             + ",\n".join(shade) + f",\nboxblur=luma_radius=0:chroma_radius=0:alpha_radius={blur}:alpha_power=2[shade];\n"
             "[0:v][shade]overlay=x=0:y=0:shortest=1,\n" + ",\n".join(light) + "[v]\n")
    return graph, lit


def _draw_drawtext(cut: Path, pl: dict, out: Path, facts: dict, font: Path | None, work: Path) -> None:
    """The words drawn by drawtext, with ffmpeg run inside work: the font and the graph are there under short ASCII
    names."""
    name = media.font_in(work, font) if font else ""
    graph, lit = drawtext_graph(pl, name or font)  # its copy in work, else its own path
    if lit != len(pl["words"]):
        raise Problem(f"The drawtext graph lights {lit} words but the song map has {len(pl['words'])}. Nothing was "
                      "drawn. This is a fault in the kit: keep song/map.json and report it.")
    media.write_text(work / "graph.txt", graph)
    maps = ["-map", "[v]", "-map", "0:a:0?"]
    cut_in = os.path.abspath(cut)
    tail = media.x264() + _audio(facts) + media.strip_meta() + [os.path.abspath(out)]
    # ffmpeg 7 and newer read a graph from a file with -/filter_complex; older builds with -filter_complex_script
    _run_first([["-i", cut_in, "-/filter_complex", "graph.txt"] + maps + PASS_FRAMES[0] + tail,
                ["-i", cut_in, "-filter_complex_script", "graph.txt"] + maps + PASS_FRAMES[0] + tail,
                ["-i", cut_in, "-filter_complex_script", "graph.txt"] + maps + PASS_FRAMES[1] + tail],
               "drawing the words with drawtext", cwd=work)


# ------------------------------------------------------------------ the command

def cmd_words(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    saved = data.get("words") if isinstance(data.get("words"), dict) else {}
    style = str(getattr(args, "style", "") or saved.get("style") or DEFAULT_STYLE).strip().lower()
    if style not in STYLES:
        raise Problem(f"There is no words style called {style!r}. Pick one of: {', '.join(STYLES)}.")
    cut = folder / "cut" / "cut.mp4"
    if not cut.exists():
        raise Problem(f"There is no cut to draw the words on. Make it first with: si01.py cut --film {arg(folder)}")
    map_path = folder / (data.get("song", {}).get("map") or "song/map.json")
    if not map_path.exists():
        raise Problem(f"There is no song map yet. Make it with: si01.py map --film {arg(folder)}")
    song_map = read_json(map_path)

    have = media.filters()
    renderer = (getattr(args, "renderer", "") or "").strip().lower()
    if renderer not in ("", "libass", "drawtext"):
        raise Problem(f"There is no words drawer called {renderer!r}. Use libass or drawtext.")
    if not renderer:
        renderer = "libass" if "subtitles" in have else "drawtext"
    if renderer == "libass" and "subtitles" not in have:
        raise Problem(f"This ffmpeg has no libass (the subtitles filter), so it cannot draw the words that way. "
                      f"{media.install_hint()}")
    if renderer == "drawtext" and "drawtext" not in have:
        raise Problem(media.no_text("the words cannot be drawn"))

    kind = STYLES[style]["face"]
    font = font_file(kind)
    fonts_dir: Path | None = FONTS
    notes = []
    if not font.exists():
        font, fonts_dir = None, None
        notes.append(f"The kit's fonts folder is missing, so the words use the system's {FALLBACK_FAMILY} font.")
    face_name, bold = (FACES[kind][1], FACES[kind][2]) if font else (FALLBACK_FAMILY, 0)
    face = Face(font) if font else _system_face()

    clock, facts = _clock(cut)
    if facts.get("vduration") and abs(clock.frames - facts["vduration"] * float(clock.fps)) > 1.5:
        notes.append(f"The cut's frames are not evenly spaced ({clock.frames} frames in {facts['vduration']:.3f} s at "
                     f"{float(clock.fps):.3f} fps), so a word's frame number in words.json can be a frame off. A cut "
                     "made with si01.py cut is evenly spaced.")
    pl = plan(song_map, style, int(facts["width"]), int(facts["height"]), clock, face)
    ass = ass_text(pl, face_name, bold, face, data.get("title", ""))
    _prove(pl, ass)

    out_dir = folder / "cut"
    ass_new, mp4_new = out_dir / "words.new.ass", out_dir / "words.new.mp4"
    final = {"ass": out_dir / "words.ass", "mp4": out_dir / "words.mp4", "json": out_dir / "words.json"}
    media.write_text(ass_new, ass)
    work = Path(tempfile.mkdtemp(prefix="si01-words-"))  # ffmpeg runs in here, on short ASCII names
    keep_new = False
    try:
        if renderer == "libass":
            try:
                _draw_libass(cut, ass_new, mp4_new, facts, fonts_dir, work)
            except Problem as exc:
                if "drawtext" not in have:
                    raise
                notes.append(f"libass failed ({exc}), so the words were drawn with drawtext.")
                renderer = "drawtext"
        if renderer == "drawtext":
            _draw_drawtext(cut, pl, mp4_new, facts, font, work)
            if "subtitles" not in have:
                notes.append("This ffmpeg has no libass, so the words were drawn with drawtext. words.ass is still "
                             "written for editors and players.")
        got = media.info(mp4_new)
        frames = got.get("frames") or media.count_frames(mp4_new)
        if frames != clock.frames:
            raise Problem(f"The words came out with {frames} frames, but the cut has {clock.frames}. Nothing was "
                          "replaced. Make the cut again (si01.py cut), then draw the words again.")
        if abs(got["duration"] - facts["duration"]) > 0.5 / float(clock.fps):
            raise Problem(f"The words came out {got['duration']:.3f} s long, but the cut is {facts['duration']:.3f} s. "
                          "Nothing was replaced.")
        try:
            replace(mp4_new, final["mp4"])
        except Problem as exc:  # the old words are held open (a player, the studio page): keep the new ones
            keep_new = True
            raise Problem(f"{exc} The new words are kept in {film.rel(folder, mp4_new)} meanwhile, and words makes "
                          f"them again: si01.py words --film {arg(folder)}")
        replace(ass_new, final["ass"])
    finally:
        for p in ((ass_new,) if keep_new else (mp4_new, ass_new)):
            if p.exists():
                p.unlink()
        shutil.rmtree(work, ignore_errors=True)

    if pl["missing"]:
        letters = "".join(pl["missing"][:12])
        notes.append(f"The font has no {letters}; libass drew those letters from a system font."
                     if renderer == "libass" else f"The font has no {letters}, and drawtext cannot borrow them from "
                     "another font, so those letters may show as boxes.")
    if pl["empty"]:
        notes.append(f"{pl['empty']} entries in the song map have no text and were left out.")
    if getattr(args, "style", "") and saved.get("style") != style:
        data["words"] = dict(saved, style=style)  # the film's style from now on, so a later run draws the same
        film.save(folder, data)
    fps = clock.fps
    record = {
        "style": style, "drawn_with": renderer, "font": face_name, "em": r3(pl["em"]),
        "frame": {"width": pl["width"], "height": pl["height"], "fps": r3(float(fps)), "frames": clock.frames,
                  "first_frame_at": r3(float(clock.t0))},
        "cut": {"file": "cut/cut.mp4", "sha256": sha256_files([cut]), "duration": r3(facts["duration"])},
        "map": {"file": film.rel(folder, map_path), "sha256": sha256_files([map_path]), "words": len(pl["words"]),
                "empty_words_left_out": pl["empty"]},
        "count": {"map": len(pl["words"]), "drawn": len(count_back(ass, clock))},
        "words": [{"w": " ".join(str(w["src"]).split()), "i": w["i"], "start": r3(float(w["start"])),
                   "end": r3(float(w["end"])), "line": w["line"], "row": w["row"], "frame": w["frame"],
                   "frame_time": r3(float(clock.time(w["frame"]))), "until": w["until"]}
                  | ({"drawn": w["w"]} if w["w"] != " ".join(str(w["src"]).split()) else {})
                  | ({"shown": pl["rows"][w["row"]]["show"]} if style == "karaoke" else {})
                  for w in pl["words"]],
        "rows": [{"text": r["text"], "line": r["line"], "page": r["page"], "from": r["show"] if style == "karaoke"
                  else pl["words"][r["words"][0]]["frame"], "until": r["clear"], "words": r["words"]}
                 for r in pl["rows"]],
        "missing_glyphs": pl["missing"],
        "notes": notes,
    }
    write_json(final["json"], record)

    first = pl["words"][0]
    film.log(folder, f"Drew {len(pl['words'])} words on the cut in the {style} style ({renderer}): cut/words.mp4.")
    line = (f"Drew {len(pl['words'])} words on the cut in the {style} style, in {len(pl['rows'])} rows: "
            f"cut/words.mp4 has the cut's {clock.frames} frames and {facts['duration']:.3f} s. The first word, "
            f"{first['w']!r}, shows on frame {first['frame']} ({float(clock.time(first['frame'])):.3f} s, its start "
            f"is {float(first['start']):.3f} s). No word shows before its start; cut/words.json lists every word's "
            "first frame. Watch it once with the sound on.")
    if notes:
        line += " " + " ".join(notes)
    return done({"style": style, "drawn_with": renderer, "words": len(pl["words"]), "rows": len(pl["rows"]),
                 "frames": clock.frames, "duration": r3(facts["duration"]), "font": face_name,
                 "first": {"w": first["w"], "start": r3(float(first["start"])), "frame": first["frame"]},
                 "missing_glyphs": pl["missing"], "notes": notes,
                 "files": {"video": "cut/words.mp4", "list": "cut/words.json", "ass": "cut/words.ass"}},
                line, f"si01.py check {arg(final['mp4'])}", [final["mp4"], final["json"], final["ass"]])


def _system_face() -> Face:
    """Widths for the system sans when the kit's fonts are missing: the first common sans file found, else a stand-in
    with average widths."""
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if Path(p).exists():
            try:
                return Face(p)
            except Problem:
                pass
    return _AverageFace()


class _AverageFace(Face):
    def __init__(self):  # noqa: D401 - a stand-in that needs no file
        self.path = Path("average")
        self.upm, self.ascender, self.descender = 1000, 900, -220
        self.win_ascent, self.win_descent, self.cap_height = 1000, 250, 700
        self.advances, self.cmap = (560,), {}

    def has(self, ch: str) -> bool:
        return True
