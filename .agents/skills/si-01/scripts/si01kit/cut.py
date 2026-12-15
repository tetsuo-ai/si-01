"""`si01.py cut`: the frame-exact cut of the film, and the board cut.

Each shot fills exactly round(end * fps) - round(start * fps) frames at the film's fps and size, in order, so no frame
is lost or doubled at any cut.

The picture for a shot
- In the cut, a moving shot (kind shot, sung or talk) plays its take from frame `enter` on. A moving shot with no take
  yet holds its still, and a still shot holds its still.
- In the board cut (--board) every shot holds one picture: its still, else its take's frame at `enter`, else a card: a
  dark frame with the shot's id, section, scene and sung line (a plain dark frame when ffmpeg cannot draw text).
Every picture is scaled to fill the frame, cropped at its centre and turned into BT.709; see-through parts become black,
as in deliver. A take's frame rate is brought to the film's before any frame is counted, so `enter` and every frame
number count frames at the film's fps. A take that runs out before its shot ends holds its last frame, and the cut
says so.

The sound is song/song.wav for the whole length. A take's own sound is dropped, except in a shot with keep_audio (in the
cut, not the board cut): its take's sound is laid over the song in that shot's range, placed to the sample, with a 15 ms
linear fade in and out at both ends of the sound it lays (fade_ends, which deliver uses for its cues too). A mono take's
sound goes to both sides at its own level, as deliver lays a mono cue. The song itself is never moved and never
changes level.

A long film never needs a big filter graph. One small ffmpeg process per shot decodes exactly that shot's frames, this
module pipes the raw frames in order into one encoder that also reads the song, and a held picture is decoded once and
written as often as its shot needs. The frame count is read back from the finished file: a count that differs fails
loudly and leaves the last good cut in place.

Files, in the film's cut/ folder
- cut.mp4 and cut.json (board.mp4 and board.json with --board): the film, and its shot list for a later fix: every
  shot's source file, enter, first frame and frame count.
- review.mp4 (board-review.mp4 with --board), with --review: the same frames with the shot id, the time and the frame
  number drawn at the top left.
"""

from __future__ import annotations

import array
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import wave
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from . import film, media
from .out import Problem, done, now, r3, read_json, replace, write_json

RATE = 48000             # the song's sample rate: start decodes it at 48 kHz
FADE = 0.015             # seconds: the linear fade at both ends of a sound laid over the song (a take's, a cue's)
SHORT = 6               # a shot under this many frames is named in the report (information, never a limit)
CARD_RGB = (17, 19, 24)  # a card's dark background
KINDS = ("still",) + tuple(film.TAKE_KINDS)
NTSC = (Fraction(24000, 1001), Fraction(30000, 1001), Fraction(60000, 1001))
# ffprobe's colour space names -> the scale filter's names for the same YCbCr matrix
MATRIX = {"bt709": "bt709", "smpte170m": "smpte170m", "bt470bg": "bt470", "fcc": "fcc", "smpte240m": "smpte240m",
          "bt2020nc": "bt2020", "bt2020c": "bt2020"}
RGB_LIKE = ("rgb", "bgr", "gbr", "argb", "abgr", "0rgb", "0bgr", "pal8", "gray", "ya8", "ya16", "monow", "monob")
# pictures that can be see-through (a palette PNG too): premultiplied first, so the see-through parts are black, as
# deliver and fix make them, and a palette's colours go through the same BT.709 conversion as any RGB picture's
ALPHA = ("yuva", "gbrap", "ya", "rgba", "bgra", "argb", "abgr", "pal8")


# ------------------------------------------------------------------ frames, the film's frame and the shot list

def frame_of(seconds, fps) -> int:
    """The film frame a time falls on: round(seconds * fps). Every module counts frames with this one rule."""
    return int(round(float(seconds) * float(fps)))


def frame_spec(data: dict) -> tuple:
    """(width, height, fps as film.json writes it, fps as an exact fraction, fps as ffmpeg reads it)."""
    fr = data.get("frame") or {}
    try:
        width, height = int(fr.get("width") or 1920), int(fr.get("height") or 1080)
    except (TypeError, ValueError):
        raise Problem("The frame width and height in film.json must be whole numbers of pixels.")
    if width < 16 or height < 16 or width % 2 or height % 2:
        raise Problem(f"The film's frame is {width} x {height}. Use even sizes of 16 pixels or more, such as "
                      "1920 x 1080: H.264 needs even sizes.")
    raw = fr.get("fps") or 24
    try:
        given = Fraction(str(raw).strip())
    except (ValueError, ZeroDivisionError):
        raise Problem(f"The film's fps is {raw!r}. Write a number such as 24, 25 or 30.")
    exact = next((n for n in NTSC if abs(given - n) < Fraction(1, 500)), given)
    if not 1 <= exact <= 240:
        raise Problem(f"The film's fps is {raw!r}. Write a number from 1 to 240, such as 24.")
    rate = str(exact.numerator) if exact.denominator == 1 else f"{exact.numerator}/{exact.denominator}"
    return width, height, float(given), exact, rate


def list_path(folder, board: bool = False) -> Path:
    """The shot list beside the cut (or the board cut): what a fix reads to find a shot's frames."""
    return Path(folder) / "cut" / ("board.json" if board else "cut.json")


def read_list(folder, board: bool = False) -> dict:
    path = list_path(folder, board)
    if not path.exists():
        raise Problem(f"There is no {path.name} yet. Make the cut first with: si01.py cut"
                      + (" --board" if board else ""))
    return read_json(path)


@dataclass
class Piece:
    """One run of frames in the cut: a shot, or a gap of frames that belong to no shot."""
    id: str
    kind: str
    use: str                 # take, still, take-frame (a take's frame, held), card or gap
    first: int               # the cut's frame where it starts
    frames: int
    source: str = ""         # the picture's file, relative to the film folder ("" for a card or a gap)
    enter: int = 0           # frames skipped at the start of the take, at the film's fps
    start: float = 0.0
    end: float = 0.0
    keep_audio: bool = False
    section: str = ""
    scene: str = ""
    line: str = ""
    after: str = ""          # a gap: the shot before it ("" at the start)
    before: str = ""         # a gap: the shot after it
    held: int = 0            # a take that ran out: how many frames its last frame was held
    why: str = ""            # what ffmpeg said when a take stopped early
    facts: dict = field(default_factory=dict, repr=False)
    path: Path | None = None


def _float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _facts(path: Path) -> dict:
    """What the cut needs to know about a still or a take."""
    data = media.probe(path)
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise Problem(f"{path.name} has no picture in it, so it cannot be a still or a take.")
    origin = _float(fmt.get("start_time"))
    return {"width": int(v.get("width") or 0), "height": int(v.get("height") or 0), "pix_fmt": v.get("pix_fmt") or "",
            "codec": v.get("codec_name") or "", "color_space": v.get("color_space") or "",
            "color_range": v.get("color_range") or "",
            "duration": _float(v.get("duration")) or _float(fmt.get("duration")),
            "origin": origin, "v_start": _float(v.get("start_time", origin)),
            "a_start": _float(a.get("start_time", origin)) if a else 0.0, "has_audio": a is not None,
            "channels": int(a.get("channels") or 0) if a else 0}


def _enter(shot: dict, sid: str) -> int:
    raw = shot.get("enter") or 0
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = -1.0
    if not 0 <= value < float("inf") or value != int(value):
        raise Problem(f"{sid} has enter {raw!r}. It is a whole number of frames to skip at the start of its take, "
                      "0 or more (3 for a Seedance first-frame take).")
    return int(value)


def plan(folder, data: dict, board: bool = False) -> tuple:
    """Check the board and choose every shot's picture, without making a single frame.

    Returns (pieces, notes): the shots and the gaps in frame order, and plain sentences for the person. Raises a Problem
    for anything that would make a wrong cut: overlapping shots, and in the cut a broken pick or a shot with no picture.
    """
    folder = Path(folder)
    _, _, fps, exact, _ = frame_spec(data)
    shots = data.get("shots") or []
    if not shots:
        raise Problem("The board is empty. Make the slots with: si01.py plan")
    rows, seen = [], set()
    for i, s in enumerate(shots):
        sid = str(s.get("id") or "").strip()
        if not sid:
            raise Problem(f"Shot {i + 1} in film.json has no id. Give every shot one, such as s{i + 1:02d}.")
        if sid in seen:
            raise Problem(f"Two shots are called {sid}. Give each shot its own id.")
        seen.add(sid)
        try:
            start, end = float(s.get("start")), float(s.get("end"))
        except (TypeError, ValueError):
            raise Problem(f"{sid} needs a start and an end, in seconds.")
        if not 0 <= start < end < float("inf"):  # also nan and inf, which JSON readers let through
            raise Problem(f"{sid} runs from {start:.3f} s to {end:.3f} s. A shot starts at 0 or later and ends after "
                          "it starts.")
        rows.append((start, i, sid, end, s))
    rows.sort(key=lambda r: (r[0], r[1]))

    pieces, notes, unknown, gone, empty = [], [], [], [], []
    cursor, prev, prev_end = 0, "", 0.0
    for start, _, sid, end, s in rows:
        first, last = frame_of(start, fps), frame_of(end, fps)
        if first < cursor:
            raise Problem(f"{sid} starts at {start:.3f} s, before {prev} ends at {prev_end:.3f} s. Make each shot "
                          "start where the one before it ends.")
        if first > cursor:
            pieces.append(Piece(id="", kind="", use="gap", first=cursor, frames=first - cursor, after=prev, before=sid))
        kind = str(s.get("kind") or "shot").strip()
        p = Piece(id=sid, kind=kind, use="", first=first, frames=last - first, enter=_enter(s, sid), start=r3(start),
                  end=r3(end), keep_audio=bool(s.get("keep_audio")), section=str(s.get("section") or ""),
                  scene=str(s.get("scene") or ""), line=str(s.get("line") or ""))
        take, still = str(s.get("take") or "").strip(), str(s.get("still") or "").strip()
        has_take = bool(take) and (folder / take).is_file()
        has_still = bool(still) and (folder / still).is_file()
        gone += [f"{sid} {name} {path}" for name, path, ok in (("take", take, has_take), ("still", still, has_still))
                 if path and not ok]
        if board:
            if has_still:
                p.use, p.source = "still", still
            elif has_take:
                p.use, p.source = "take-frame", take
            else:
                p.use = "card"
        else:
            moving = kind in film.TAKE_KINDS
            if kind not in KINDS:
                unknown.append(f"{sid} ({kind})")
            if moving and has_take:
                p.use, p.source = "take", take
            elif has_still:
                p.use, p.source = "still", still
                if moving and not take:
                    notes.append(f"{sid} has no take yet, so its still is held.")
            elif has_take:
                p.use, p.source = "take-frame", take
                notes.append(f"{sid} is a still shot with no still, so its take's frame {p.enter} is held.")
            elif not (take or still):
                empty.append(sid)
        pieces.append(p)
        cursor, prev, prev_end = last, sid, end

    if not board:
        problems = []
        if unknown:
            problems.append(f"Unknown kinds: {', '.join(unknown)}. A shot's kind is one of {', '.join(KINDS)}.")
        if gone:
            problems.append("These picks point at files that are not there: " + "; ".join(gone)
                            + ". Pick them again with: si01.py pick SHOT FILE")
        if empty:
            names = ", ".join(empty[:12]) + (f" and {len(empty) - 12} more" if len(empty) > 12 else "")
            have = "shot has" if len(empty) == 1 else "shots have"
            problems.append(f"{len(empty)} {have} no still or take yet: {names}. "
                            "Pick them with: si01.py pick SHOT FILE\nor preview the board with a card for each "
                            "shot that has no picture: si01.py cut --board")
        if problems:
            raise Problem("\n".join(problems))
    elif gone:
        notes.append("These picks point at files that are not there, so the board shows what else each shot has: "
                     + "; ".join(gone) + ".")

    known: dict = {}
    for p in pieces:
        if not p.source:
            continue
        p.path = folder / p.source
        if p.source not in known:
            known[p.source] = _facts(p.path)
        p.facts = known[p.source]
        if p.use in ("take", "take-frame") and p.facts["duration"]:
            length = int(round(p.facts["duration"] * exact))
            if length and p.enter >= length:
                if p.use == "take":
                    raise Problem(f"{p.id} enters its take at frame {p.enter}, but {p.source} has only {length} frames "
                                  f"at {fps:g} fps. Lower its enter in film.json.")
                notes.append(f"{p.id} enters its take at frame {p.enter}, past its {length} frames, so its last frame "
                             "is held.")
                p.enter = length - 1

    keeps = [p for p in pieces if p.keep_audio and p.frames > 0]
    if board and keeps:
        notes.append("The board cut plays the song alone; a take's own sound (keep_audio) is laid in by the cut.")
    elif keeps:
        for p in keeps:
            if p.use != "take":
                notes.append(f"{p.id} keeps its take's sound, but it shows a {p.use.replace('-', ' ')}, so only the "
                             "song plays there.")
            elif not p.facts.get("has_audio"):
                notes.append(f"{p.id} keeps its take's sound, but {p.source} has no sound.")

    for p in pieces:
        secs = float(p.frames / exact)
        if p.use == "gap":
            where = f"between {p.after} and {p.before}" if p.after else f"before {p.before}"
            notes.append(f"The {p.frames} frame{'s' if p.frames != 1 else ''} ({secs:.2f} s) {where} have no shot, "
                         "so they are black.")
        elif p.frames == 0:
            notes.append(f"{p.id} is shorter than one frame at {fps:g} fps, so it is not in the cut.")
        elif p.frames < SHORT:
            notes.append(f"{p.id} is {p.frames} frame{'s' if p.frames != 1 else ''} long ({secs:.2f} s). A shot that "
                         "short reads as a flash.")
    return pieces, notes


# ------------------------------------------------------------------ pictures, frame by frame

def _ff(*args) -> list:
    return [media.tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", *[str(a) for a in args]]


def _run_in(folder: Path, cmd: list, what: str) -> None:
    """Run ffmpeg inside the work folder, so a filter names its files (fonts, text, commands) with no escaping."""
    try:
        res = subprocess.run(cmd, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True)
    except OSError as exc:
        raise Problem(f"{what} failed: {exc}")
    if res.returncode != 0:
        tail = (res.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-4:]
        raise Problem(f"{what} failed: " + " / ".join(tail))


def _colour(facts: dict) -> str:
    """The scale options that turn a picture into BT.709 video range."""
    out = ":out_color_matrix=bt709:out_range=tv"
    pix = facts.get("pix_fmt", "")
    if not pix or pix.startswith(RGB_LIKE):
        return out
    matrix = MATRIX.get(facts.get("color_space", ""))
    if not matrix:  # untagged: JPEG and WebP pictures are BT.601, and so is video under 720 lines
        small = facts.get("height", 0) < 720
        matrix = "bt601" if pix.startswith("yuvj") or facts.get("codec") == "webp" or small else "bt709"
    full = pix.startswith("yuvj") or facts.get("color_range") in ("pc", "jpeg")
    return f":in_color_matrix={matrix}:in_range={'pc' if full else 'tv'}" + out


def clear_black(facts: dict) -> list:
    """The filter that turns a picture's see-through parts black, as the cut shows them; [] for a picture that cannot
    be see-through. The board and the studio draw their small pictures with it too, so a still looks the same there."""
    return ["premultiply=inplace=1"] if str((facts or {}).get("pix_fmt") or "").startswith(ALPHA) else []


def _vf(facts: dict, width: int, height: int, rate: str | None = None, enter: int = 0) -> str:
    """The filters for one picture: the film's frame rate first (a take), then the frames to skip, then the scale that
    fills the frame and the crop at its centre. A picture that can be see-through is premultiplied first, so its clear
    parts are black, as in deliver."""
    chain = []
    if rate:
        chain.append(f"fps={rate}")
        if enter:
            chain.append(f"trim=start_frame={enter}")
        # Start the shot at time 0. A trimmed take otherwise keeps its later timestamps, and ffmpeg's constant-rate
        # output repeats the first frame to fill the gap (measured on a take that carries sound): a doubled frame.
        chain.append("setpts=PTS-STARTPTS")
    chain += clear_black(facts)
    chain += ["scale=iw*sar:ih", "setsar=1",
              f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos{_colour(facts)}",
              f"crop={width}:{height}", "setsar=1", "format=yuv420p"]
    return ",".join(chain)


def _solid(width: int, height: int, rgb: tuple) -> bytes:
    """One raw yuv420p frame of one colour, BT.709 video range."""
    r, g, b = rgb
    y = 16 + 219 * (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
    u = 128 + 224 * (-0.1146 * r - 0.3854 * g + 0.5 * b) / 255
    v = 128 + 224 * (0.5 * r - 0.4542 * g - 0.0458 * b) / 255
    luma, chroma = width * height, (width // 2) * (height // 2)
    return bytes([round(y)]) * luma + bytes([round(u)]) * chroma + bytes([round(v)]) * chroma


class _Feed:
    """One ffmpeg process that decodes one shot's frames as raw yuv420p on its standard output."""

    def __init__(self, cmd: list):
        self.err = tempfile.TemporaryFile()
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=self.err)
        except OSError as exc:
            self.err.close()
            raise Problem(f"ffmpeg could not start: {exc}")

    def read(self, size: int) -> bytes | None:
        buf = self.proc.stdout.read(size)
        return buf if len(buf) == size else None

    def finish(self) -> str:
        """Wait for the process to end. Returns the end of its error output when it failed."""
        if self.err.closed:
            return ""
        try:
            self.proc.stdout.close()
        except OSError:
            pass
        code = self.proc.wait()
        self.err.seek(0)
        text = self.err.read().decode("utf-8", "replace").strip()
        self.err.close()
        return "" if code == 0 else (" / ".join(text.splitlines()[-3:]) or f"ffmpeg stopped with code {code}")

    def kill(self) -> None:
        try:
            self.proc.kill()
        except OSError:
            pass
        self.finish()


def _open(p: Piece, width: int, height: int, rate: str) -> _Feed | None:
    if p.use == "gap" or p.frames <= 0:
        return None
    if p.use in ("take", "take-frame"):
        vf, count = _vf(p.facts, width, height, rate, p.enter), (p.frames if p.use == "take" else 1)
    else:  # a still or a card: one picture, held
        vf, count = _vf(p.facts, width, height), 1
    return _Feed(_ff("-i", p.path, "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", vf, "-frames:v", count,
                     "-f", "rawvideo", "-pix_fmt", "yuv420p", "pipe:1"))


def _stream(p: Piece, feed: _Feed, sink, size: int) -> None:
    """Write exactly p.frames frames of one shot into the encoder."""
    if p.use == "take":
        got, last = 0, None
        while got < p.frames:
            buf = feed.read(size)
            if buf is None:
                break
            sink.write(buf)
            got, last = got + 1, buf
        why = feed.finish()
        if last is None:
            raise Problem(f"No frame could be read from {p.source} for {p.id} (entered at frame {p.enter})."
                          + (f" ffmpeg said: {why}" if why else ""))
        p.held, p.why = p.frames - got, why
        for _ in range(p.held):
            sink.write(last)
        return
    buf = feed.read(size)
    why = feed.finish()
    if buf is None:
        raise Problem(f"The picture for {p.id} ({p.source or 'its card'}) could not be read."
                      + (f" ffmpeg said: {why}" if why else ""))
    for _ in range(p.frames):
        sink.write(buf)


def _render(pieces: list, width: int, height: int, rate: str, sound: Path, samples: int, out: Path) -> int:
    """Encode the whole film: every shot's frames, in order, through one pipe, with the sound. Returns frames sent."""
    size = width * height * 3 // 2
    err = tempfile.TemporaryFile()
    cmd = [media.tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{width}x{height}", "-framerate", rate, "-i", "pipe:0",
           "-i", str(sound), "-map", "0:v:0", "-map", "1:a:0",
           "-af", f"aresample={RATE},apad=whole_len={samples},atrim=end_sample={samples}",
           *media.x264(), *media.aac(), *media.strip_meta(), str(out)]
    try:
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)
    except OSError as exc:
        err.close()
        raise Problem(f"ffmpeg could not start: {exc}")
    shown = [p for p in pieces if p.frames > 0]
    total = sum(p.frames for p in shown)
    feeds: dict = {}
    sent, black = 0, b""
    tty, said = sys.stderr.isatty(), time.monotonic()
    try:
        for i, p in enumerate(shown):
            for j in (i, i + 1):  # the next shot's decoder starts while this one streams
                if j < len(shown) and j not in feeds:
                    feeds[j] = _open(shown[j], width, height, rate)
            feed = feeds.pop(i)
            if p.use == "gap":
                black = black or _solid(width, height, (0, 0, 0))
                for _ in range(p.frames):
                    enc.stdin.write(black)
            else:
                _stream(p, feed, enc.stdin, size)
            sent += p.frames
            if tty and time.monotonic() - said > 2:
                sys.stderr.write(f"\rcutting: {sent} of {total} frames ")
                sys.stderr.flush()
                said = time.monotonic()
        enc.stdin.close()
        code = enc.wait()
    except OSError as exc:  # most often the encoder stopped and closed its end of the pipe
        try:
            enc.stdin.close()
        except OSError:
            pass
        code = enc.wait()
        if code == 0:
            raise Problem(f"The cut stopped: {exc}")
    except BaseException:
        enc.kill()
        enc.wait()
        raise
    finally:
        for f in feeds.values():
            if f is not None:
                f.kill()
        if tty:
            sys.stderr.write("\r" + " " * 40 + "\r")
        err.seek(0)
        tail = err.read().decode("utf-8", "replace").strip().splitlines()[-4:]
        err.close()
    if code != 0:
        raise Problem("ffmpeg could not encode the cut: " + (" / ".join(tail) or f"it stopped with code {code}"))
    return sent


def _count(path: Path) -> int:
    """Frames in a finished file: the container's count, or a full decode when it has none."""
    frames = media.info(path).get("frames") or 0
    return frames if frames else media.count_frames(path)


# ------------------------------------------------------------------ text: cards and the review copy

def _font_files(kind: str) -> list:
    """Font files to try: the kit's own fonts first, then common system fonts."""
    files = []
    kit = Path(__file__).resolve().parents[1] / "fonts"
    if kit.is_dir():
        own = [p for p in sorted(kit.iterdir()) if p.suffix.lower() in (".ttf", ".otf", ".ttc", ".woff2", ".woff")]
        mono = [p for p in own if "mono" in p.name.lower()]
        files += mono if kind == "mono" else [p for p in own if p not in mono]
    system = {
        "sans": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf",
                 "/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                 "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
                 "/System/Library/Fonts/Helvetica.ttc"],
        "mono": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
                 "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
                 "/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Monaco.ttf"],
    }[kind]
    windows = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windows:
        system += [f"{windows}/Fonts/{n}" for n in (("arial.ttf", "segoeui.ttf") if kind == "sans"
                                                     else ("consola.ttf", "cour.ttf"))]
    return files + [Path(p) for p in system if Path(p).is_file()]


def _font_works(work: Path, font: str) -> bool:
    opts = ":".join(x for x in (font, "text=Ag", "fontsize=20") if x)
    try:
        res = subprocess.run(_ff("-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1", "-vf", f"drawtext={opts}",
                                 "-frames:v", "1", "-f", "null", "-"),
                             cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return res.returncode == 0


def _fonts(work: Path) -> dict | None:
    """The drawtext font option for words ("sans") and for the clock ("mono"), each copied into the work folder.
    None when this ffmpeg cannot draw text. "" means fontconfig's default font."""
    if "drawtext" not in media.filters():
        return None
    chosen = {}
    for kind in ("sans", "mono"):
        for i, path in enumerate(_font_files(kind)):
            name = f"{kind}{i}{path.suffix.lower()}"
            try:
                shutil.copyfile(path, work / name)
            except OSError:
                continue
            if _font_works(work, f"fontfile={name}"):
                chosen[kind] = f"fontfile={name}"
                break
        else:
            if _font_works(work, ""):
                chosen[kind] = ""
    if "sans" not in chosen:
        return None
    chosen.setdefault("mono", chosen["sans"])
    return chosen


def _opts(*parts) -> str:
    return ":".join(p for p in parts if p)


def _draw_card(work: Path, number: int, p: Piece, width: int, height: int, font: str | None) -> Path:
    """One card as a PNG in the work folder: the shot's id, section, scene and sung line on a dark frame."""
    out = work / f"card-{number:04d}.png"
    chain = ["format=rgb24"]
    if font is not None:
        unit = min(width, height) / 1080
        margin, y = round(width * 0.075), round(height * 0.14)
        blocks = ((p.id, 120, "white", 1), (p.section, 42, "0x9aa3b2", 1), (p.scene, 50, "0xe6e8ee", 7),
                  (p.line, 46, "0xf0c060", 4))
        for k, (words, size, ink, most) in enumerate(blocks):
            words = " ".join(str(words or "").split())
            if not words:
                continue
            fs = max(12, round(size * unit))
            lines = textwrap.wrap(words, max(8, int((width - 2 * margin) / (fs * 0.56)))) or [words]
            if len(lines) > most:
                lines = lines[:most]
                lines[-1] = lines[-1].rstrip(" ,.;:") + "..."
            name = f"card-{number:04d}-{k}.txt"
            media.write_text(work / name, "\n".join(lines))  # \r\n would break each line twice
            spacing = round(fs * 0.28)
            chain.append("drawtext=" + _opts(font, f"textfile={name}", "expansion=none", f"x={margin}", f"y={y}",
                                             f"fontsize={fs}", f"fontcolor={ink}", f"line_spacing={spacing}"))
            y += round(len(lines) * (fs * 1.2 + spacing) + fs * 0.6)
    background = "0x%02x%02x%02x" % CARD_RGB
    _run_in(work, _ff("-y", "-f", "lavfi", "-i", f"color=c={background}:s={width}x{height}:d=1", "-frames:v", "1",
                      "-vf", ",".join(chain), *media.strip_meta(), out.name), f"drawing the card for {p.id}")
    return out


def _label(p: Piece) -> str:
    """A shot id safe to pass through ffmpeg's command file (letters, digits, - _ and . only)."""
    raw = p.id if p.use != "gap" else "gap"
    clean = "".join(c if c.isascii() and (c.isalnum() or c in "-_.") else "_" for c in raw)[:24]
    return clean or "shot"


def _review(src: Path, out: Path, pieces: list, exact: Fraction, width: int, height: int, work: Path,
            fonts: dict) -> None:
    """The review copy: every frame of src with its shot id, time and frame number at the top left."""
    shown = [p for p in pieces if p.frames > 0]
    lines = []
    for p in shown:  # each label switches half a frame before its shot's first frame, so rounding never moves it
        a = max(0.0, float((p.first - Fraction(1, 2)) / exact))
        b = float((p.first + p.frames - Fraction(1, 2)) / exact)
        lines.append(f"{a:.6f}-{b:.6f} [enter] drawtext@label reinit text={_label(p)};")
    media.write_text(work / "labels.txt", "\n".join(lines) + "\n")
    media.write_text(work / "clock.txt", "%{pts:hms}  frame %{frame_num}")
    unit = min(width, height) / 1080
    margin, big, small = max(6, round(24 * unit)), max(12, round(46 * unit)), max(10, round(28 * unit))
    box = "box=1:boxcolor=black@0.62"
    label = _opts(fonts["sans"], f"text={_label(shown[0])}", "expansion=none", f"x={margin}", f"y={margin}",
                  f"fontsize={big}", "fontcolor=white", box, f"boxborderw={max(2, round(big * 0.22))}")
    clock = _opts(fonts["mono"], "textfile=clock.txt", f"x={margin}", f"y={margin + round(big * 1.6)}",
                  f"fontsize={small}", "fontcolor=white", box, f"boxborderw={max(2, round(small * 0.3))}")
    vf = f"sendcmd=f=labels.txt,drawtext@label={label},drawtext@clock={clock}"
    _run_in(work, _ff("-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-vf", vf,
                      *media.x264(crf=20, preset="veryfast"), "-c:a", "copy", *media.strip_meta(), out),
            "drawing the review copy")


# ------------------------------------------------------------------ the sound

def _plain_wav(song: Path, work: Path) -> Path:
    """The song as 48 kHz 16-bit stereo PCM: the file itself when it already is, else a copy in the work folder."""
    try:
        with wave.open(str(song), "rb") as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) == (2, 2, RATE, "NONE"):
                return song
    except (wave.Error, EOFError, OSError):
        pass
    out = work / "song-48k.wav"
    media.ffmpeg(["-i", str(song), "-map", "a:0", "-ac", "2", "-ar", str(RATE), "-c:a", "pcm_s16le",
                  *media.strip_meta(), str(out)], what="reading the song")
    return out


def fade_ends(samples, first: int, last: int, channels: int = 2, rate: int = RATE) -> None:
    """Fade frames first to last - 1 of interleaved samples in place, in straight lines: the gain climbs from 0 at the
    first frame to 1 after FADE (15 ms), and falls the same way to 0 at the last frame. A sound shorter than two fades
    rises and falls without reaching 1. Frames outside the range are left as they are."""
    ramp = int(round(FADE * rate))
    length = last - first
    if ramp <= 0 or length <= 0:
        return
    head = min(ramp, length)
    for k in list(range(head)) + list(range(max(head, length - ramp), length)):
        gain = min(1.0, k / ramp, (length - 1 - k) / ramp)
        at = (first + k) * channels
        for i in range(at, at + channels):
            samples[i] = int(round(samples[i] * gain))


def _take_part(p: Piece, count: int, exact: Fraction) -> tuple:
    """A take's own sound from its shot's first frame on, as the file holds it: (exactly `count` stereo samples in this
    computer's byte order with silence where it has none, the first frame its sound covers, the frame after its
    last). A mono take is read as mono and each of its samples is laid on both sides, so it keeps its own level:
    ffmpeg's own step from mono to stereo (-ac 2) lowers it by 3 dB."""
    f = p.facts
    width = 1 if f.get("channels") == 1 else 2  # samples in each frame as it is read
    enters = max(0.0, f["v_start"] - f["origin"]) + float(Fraction(p.enter) / exact)  # seconds into the file
    skip = round((enters - max(0.0, f["a_start"] - f["origin"])) * RATE)  # samples of its sound before that frame
    lead = min(count, max(0, -skip))  # its sound starts after the shot's first frame: silence first
    skip = max(0, skip)
    res = media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(p.path), "-map", "0:a:0",
                     "-vn", "-ac", str(width), "-ar", str(RATE), "-t", f"{(skip + count) / RATE + 0.25:.3f}",
                     "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"], what=f"reading the sound of {p.source}")
    size = 2 * width  # bytes in each frame as it is read
    own = res.stdout[skip * size:(skip + count) * size]
    covered = max(0, min(len(own) // size, count - lead))  # frames of the shot its sound reaches
    own = own[:covered * size]
    if width == 1:  # each mono sample to both sides, as it is (its bytes are copied, so byte order does not matter)
        mono = array.array("h", own)
        both = array.array("h", bytes(4 * covered))
        both[0::2] = mono
        both[1::2] = mono
        own = both.tobytes()
    body = bytes(lead * 4) + own
    out = array.array("h")
    out.frombytes(body + bytes(count * 4 - len(body)))
    if sys.byteorder == "big":  # s16le samples are little-endian
        out.byteswap()
    return out, lead, lead + covered


def _take_sound(p: Piece, count: int, exact: Fraction) -> array.array:
    """What the cut lays over the song for a keep_audio shot: the take's sound as _take_part reads it, faded in and out
    over 15 ms at both ends of the part its sound covers."""
    out, first, last = _take_part(p, count, exact)
    fade_ends(out, first, last)
    return out


def _sound(song: Path, pieces: list, samples: int, exact: Fraction, work: Path) -> tuple:
    """The sound under the cut: the song, with each keep_audio take's sound laid over it in its shot's range, faded in
    and out over 15 ms at both ends; the song's own samples are copied as they are. Returns (file, notes). With no such
    shot the file is the song itself; the encoder pads or trims it to length."""
    keeps = [p for p in pieces if p.keep_audio and p.use == "take" and p.frames > 0 and p.facts.get("has_audio")]
    if not keeps:
        return song, []
    src, out, notes = _plain_wav(song, work), work / "sound.wav", []
    swap = sys.byteorder == "big"  # WAV samples are little-endian
    with wave.open(str(src), "rb") as rd, wave.open(str(out), "wb") as wr:
        wr.setnchannels(2)
        wr.setsampwidth(2)
        wr.setframerate(RATE)
        pos = 0

        def song_until(end: int) -> None:
            nonlocal pos
            while pos < end:
                n = min(end - pos, RATE * 5)
                chunk = rd.readframes(n)
                wr.writeframes(chunk + bytes(n * 4 - len(chunk)))
                pos += n

        for p in keeps:
            a0 = round(Fraction(p.first * RATE) / exact)
            a1 = round(Fraction((p.first + p.frames) * RATE) / exact)
            song_until(a0)
            n = a1 - a0
            chunk = rd.readframes(n)
            base = array.array("h")
            base.frombytes(chunk + bytes(n * 4 - len(chunk)))
            if swap:
                base.byteswap()
            over = _take_sound(p, n, exact)  # already in this computer's byte order
            mixed = array.array("h", [min(32767, max(-32768, a + b)) for a, b in zip(base, over)])
            clipped = sum(1 for a, b in zip(base, over) if not -32768 <= a + b <= 32767)
            if swap:
                mixed.byteswap()
            wr.writeframes(mixed.tobytes())
            pos = a1
            if clipped:
                notes.append(f"{p.id}'s take sound laid over the song hits full scale on {clipped} samples, so it can "
                             "sound harsh there.")
        song_until(samples)
    return out, notes


# ------------------------------------------------------------------ the command

def _words(counts: Counter) -> str:
    names = (("take", "take", "takes"), ("still", "still held", "stills held"),
             ("take-frame", "take frame held", "take frames held"), ("card", "card", "cards"))
    parts = [f"{counts[k]} {one if counts[k] == 1 else many}" for k, one, many in names if counts[k]]
    if len(parts) < 2:
        return parts[0] if parts else "no pictures"
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def cmd_cut(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    board = bool(getattr(args, "board", False))
    review = bool(getattr(args, "review", False))
    width, height, fps, exact, rate = frame_spec(data)
    song = folder / ((data.get("song") or {}).get("file") or "song/song.wav")
    if not song.is_file():
        raise Problem(f"The song {film.rel(folder, song)} is missing, and the cut plays it under the picture. Put the "
                      "decoded song back, or start the film again from the song file.")
    pieces, notes = plan(folder, data, board)
    total = max((p.first + p.frames for p in pieces), default=0)
    if total <= 0:
        raise Problem("Every shot is shorter than one frame, so there is nothing to cut.")
    have = media.encoders()
    if "libx264" not in have or "aac" not in have:
        raise Problem("This ffmpeg has no " + ("libx264" if "libx264" not in have else "aac encoder")
                      + ", so the cut cannot be encoded. Install a full build. " + media.install_hint())
    samples = round(Fraction(total * RATE) / exact)
    seconds = float(total / exact)
    name = "board" if board else "cut"
    cut_dir = folder / "cut"
    cut_dir.mkdir(parents=True, exist_ok=True)
    video, listing = cut_dir / f"{name}.mp4", list_path(folder, board)
    review_out = cut_dir / f"{'board-' if board else ''}review.mp4"
    files, made_review = [], False
    for old in cut_dir.glob(".work-*"):  # left by a cut that was killed; a running cut's folder is never this old
        try:
            if time.time() - old.stat().st_mtime > 6 * 3600:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    work = Path(tempfile.mkdtemp(prefix=".work-", dir=cut_dir))
    try:
        cards = [p for p in pieces if p.use == "card" and p.frames > 0]
        fonts = _fonts(work) if (cards or review) else None
        if fonts is None and (cards or review):
            lost = " and ".join(x for x in ("the cards are plain dark frames" if cards else "",
                                            "the review copy was not made" if review else "") if x)
            notes.append(media.no_text(lost, need="drawtext"))
        for number, p in enumerate(cards, 1):
            try:
                p.path = _draw_card(work, number, p, width, height, fonts["sans"] if fonts else None)
            except Problem as exc:
                notes.append(f"The card for {p.id} has no words ({exc}).")
                p.path = _draw_card(work, number, p, width, height, None)
            p.facts = {"pix_fmt": "rgb24", "width": width, "height": height}

        sound, said = (song, []) if board else _sound(song, pieces, samples, exact, work)
        notes += said
        made = work / video.name
        sent = _render(pieces, width, height, rate, sound, samples, made)
        got = _count(made)
        if sent != total or got != total:
            raise Problem(f"The {name} came out with {got} frames, but its shots add up to {total}. Nothing was "
                          f"replaced: {film.rel(folder, video)} is as it was. Run the cut again; if it repeats, "
                          "check the takes with: si01.py check FILE")
        replace(made, video)  # on Windows a player holding the old cut open is waited for, then named
        files.append(video)
        for p in pieces:
            if p.held:
                notes.append(f"{p.id}'s take runs out {p.held} frame{'s' if p.held != 1 else ''} early, so its last "
                             f"frame is held for {float(p.held / exact):.2f} s."
                             + (f" ffmpeg said: {p.why}" if p.why else ""))
        song_seconds = _float((data.get("song") or {}).get("duration"))
        if song_seconds and seconds < song_seconds - 1 / fps:
            notes.append(f"The shots end at {seconds:.2f} s and the song runs to {song_seconds:.2f} s, so the {name} "
                         f"stops at {seconds:.2f} s.")
        elif song_seconds and seconds > song_seconds + 1 / fps:
            notes.append(f"The shots run {seconds - song_seconds:.2f} s past the end of the song; that part is silent.")

        listing_data = {
            "version": 1, "made": now(), "board": board, "video": film.rel(folder, video),
            "bytes": video.stat().st_size,  # a fix can tell that this list belongs to this very file
            "song": film.rel(folder, song), "width": width, "height": height,
            "fps": (data.get("frame") or {}).get("fps", 24), "frames": total, "duration": r3(seconds),
            "rate": RATE, "samples": samples,
            "shots": [{"id": p.id, "kind": p.kind, "use": p.use, "source": p.source, "enter": p.enter,
                       "first": p.first, "frames": p.frames, "start": p.start, "end": p.end, "held": p.held,
                       "keep_audio": p.keep_audio} for p in pieces if p.use != "gap"],
            "gaps": [{"after": p.after, "before": p.before, "first": p.first, "frames": p.frames}
                     for p in pieces if p.use == "gap"],
        }
        write_json(listing, listing_data)
        files.append(listing)

        if review and fonts is not None:
            try:
                drawn = work / review_out.name
                _review(video, drawn, pieces, exact, width, height, work, fonts)
                shown = _count(drawn)
                if shown != total:
                    raise Problem(f"it has {shown} frames, not {total}")
                replace(drawn, review_out)
                files.append(review_out)
                made_review = True
            except Problem as exc:
                notes.append(f"The review copy could not be made: {exc}")
        if not made_review and review_out.exists():
            try:
                review_out.unlink()
                notes.append(f"The old {film.rel(folder, review_out)} no longer matched this {name}, so it was "
                             "removed." + ("" if review else " Add --review to make a new one."))
            except OSError:
                notes.append(f"The old {film.rel(folder, review_out)} no longer matches this {name}.")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    held = [p for p in pieces if p.held]
    shots = [p for p in pieces if p.use != "gap"]
    counts = Counter(p.use for p in shots if p.frames > 0)
    what = "board cut" if board else "cut"
    lines = [f"Made the {what}, {film.rel(folder, video)}: {len(shots)} shot{'s' if len(shots) != 1 else ''} in "
             f"{total} frames at {fps:g} fps ({seconds:.1f} s) on the song, with {_words(counts)}."]
    lines += notes
    if made_review:
        lines.append(f"The review copy, with each frame's shot id, time and frame number, is "
                     f"{film.rel(folder, review_out)}. Show it to the person.")
    lines.append(f"The shot list a fix uses is {film.rel(folder, listing)}.")
    film.log(folder, f"Made the {what}, {film.rel(folder, video)}: {len(shots)} shots, {total} frames "
                     f"({seconds:.1f} s)" + (", with a review copy" if made_review else "") + ".")
    try:
        nxt = next((st["command"] for st in film.stages(folder, film.load(folder)) if not st["done"]), "")
    except Problem:
        nxt = ""
    result = {"video": film.rel(folder, video), "list": film.rel(folder, listing),
              "review": film.rel(folder, review_out) if made_review else "", "board": board, "frames": total,
              "duration": r3(seconds), "fps": (data.get("frame") or {}).get("fps", 24), "width": width,
              "height": height, "shots": len(shots), "uses": dict(counts),
              "held": [{"id": p.id, "frames": p.held} for p in held],
              "gaps": [{"after": p.after, "before": p.before, "first": p.first, "frames": p.frames}
                       for p in pieces if p.use == "gap"],
              "notes": notes}
    return done(result, "\n".join(lines), nxt, files)
