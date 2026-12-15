"""The delivery: the master, the vertical, a teaser, the person's own end card and a post text draft.

`si01.py deliver` makes out/master.mp4 from the cut with its words drawn on (cut/words.mp4), or from the plain cut
(cut/cut.mp4) when no words are drawn: H.264 High at 4:2:0, tagged BT.709, AAC at 48 kHz, the index at the front of
the file and no tags at all. Every shot starts on a keyframe, so `si01.py fix` can later replace one shot and copy
every other frame untouched.

The master's sound is the cut's, with every film.json cue that has a file and an "at" time laid over it: placed to the
sample at its "at" second, at its "gain" in dB (0 when it has none), faded in and out over 15 ms at both ends (cut.py's
fade_ends, the same fades a keep_audio take gets in the cut), and stopped at the film's end. A mono effect goes to both
sides at its own level. The song itself is never moved and never changes level; a sum that reaches full scale is
clipped there and named. The vertical and the teaser are made from the master, so they carry the same sound.
Deliver reads the loudness of the master and the teaser with ffmpeg's ebur128 filter (the integrated loudness in LUFS
and the true peak in dBTP), prints it and records it in out/deliver.json. It never changes the level.

--card FILE joins the person's own end card after the film: a picture held 4 s, or a short video with its own sound,
fitted whole into the frame on black. The card is remembered, so a later deliver keeps it; --card none drops it.
--card-text TEXT makes the end card from the person's words instead, in both shapes: out/card.png at the film's
frame and out/card-vertical.png at 1080x1920, on her site's navy in the kit's Archivo, the first line large in bone
and any further lines (a new line, or \\n, starts one) smaller under a short brass rule, every row centred and long
lines wrapped evenly. The same words give the same picture, so the master is kept.
--card-vertical FILE gives the vertical its own version of the end card (it makes the vertical): held as long as
the master's card, with the master card's sound under it. It is remembered for the card it was given with;
--card-vertical none drops it. Without one, the vertical fits the master's card whole (or uses the tall card made
by --card-text).
--vertical makes out/vertical.mp4 at 1080x1920: each shot cropped at its "vx" in film.json (0 the left edge, 0.5
the centre, 1 the right edge), the sung words laid out again for the tall frame by the kit's words part, and the
card fitted whole. Its picture is the plain cut with every fix put back in, so no word is cut in half by the crop;
only when the cut has changed since the master was made is it cropped from the master itself.
--teaser A-B makes out/teaser.mp4 from the master between A and B seconds, with short sound fades.
--teaser auto picks the 10 to 15 s itself, around the hook: the line sung most often (at its loudest time in the
vocal stem, else in the master's sound), else the loudest sung line. It never starts on a row of words that is
fading out, nor inside a sung word except where a new page of words shows with a line's first word (a cut on the
line, with a 20 ms sound fade), and it never ends inside a word. Of the starts and ends allowed, it likes no words
on screen at the start, a cut between shots or a bar's first beat, the hook about a second in, and an end just
after a line; each sound fade is shortened where it would dim a sung word. With --vertical too, out/teaser-vertical.mp4
is the same teaser in the tall shape: the vertical's frames over the teaser's own span, with its sound fades.
--poster SECONDS or auto makes out/poster.jpg, 1920x1080 (the film's frame scaled to cover it), with no words on
screen: at a second where the master shows words, the same frame is taken from the plain cut (or a fixed shot's
file); auto weighs one frame per shot, from the longest run with no words on screen, for detail, contrast, colour and
a good light, the shots she is in first, and names the next best ones. When words are on screen all through every
shot of hers, her frame is taken from the plain cut without them.
out/post.txt is a plain draft for the people who watch, which the person edits: the title, the first line of the
story, and what in the video was generated and with which tools ("The pictures in this video were generated with
..."), from the files the cut and the master actually use, each traced to the order that made it. It ends on a line
naming the AI agent the film was built with, when the kit can tell, and linking the kit, so the next person can make
one too: the person keeps it or deletes it. It is written again only while nobody has edited it.

What was delivered is recorded in out/deliver.json. A deliver with nothing changed reuses the master (and keeps any
fix made to it); fix reads the record and adds to it. When the master is made again, deliver says which of
out/vertical.mp4, out/teaser.mp4, out/teaser-vertical.mp4 and out/poster.jpg are left from the earlier one.
"""

from __future__ import annotations

import array
import datetime as _dt
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import wave
from collections import Counter
from fractions import Fraction
from pathlib import Path

from . import film, media
from .cut import FADE, fade_ends, frame_spec
from .out import Problem, arg, done, now, r3, read_json, read_text, replace, write_json

RECORD = "out/deliver.json"
# What deliver makes beside the master, by its name in the record and in what deliver says
OUT_FILES = {"vertical": "out/vertical.mp4", "teaser": "out/teaser.mp4", "teaser_vertical": "out/teaser-vertical.mp4",
             "poster": "out/poster.jpg"}
RECORD_VERSION = 1
CARD_SECONDS = 4
VERTICAL = (1080, 1920)
RATE = 48000
FADE_IN, FADE_OUT = 0.25, 0.5
BRANDS = {"major_brand", "minor_version", "compatible_brands"}
STREAM_TAGS_OK = {"language", "handler_name", "vendor_id"}
STAGE_ORDER = ("song", "sheet", "still", "edit", "take", "sung", "talk", "voice", "sfx")
IMAGE_CODECS = ("png", "mjpeg", "jpeg2000", "webp", "bmp", "tiff", "gif", "apng", "jpegls")


# ------------------------------------------------------------------ small helpers fix.py shares

def file_sha(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def streams(path) -> tuple:
    """(the first video stream, the first audio stream, the format) as ffprobe reports them."""
    data = media.probe(path)
    every = data.get("streams", [])
    video = next((s for s in every if s.get("codec_type") == "video"), None)
    audio = next((s for s in every if s.get("codec_type") == "audio"), None)
    return video, audio, data.get("format", {})


def rate(stream: dict) -> Fraction:
    for key in ("r_frame_rate", "avg_frame_rate"):
        try:
            value = Fraction(stream.get(key) or "0/1")
        except (ValueError, ZeroDivisionError):
            continue
        if value > 0:
            return value
    return Fraction(0)


def rate_text(fps: Fraction) -> str:
    return str(fps.numerator) if fps.denominator == 1 else f"{fps.numerator}/{fps.denominator}"


def frame_count(path, stream: dict | None = None) -> int:
    stream = stream if stream is not None else streams(path)[0]
    text = str((stream or {}).get("nb_frames") or "")
    return int(text) if text.isdigit() and int(text) > 0 else media.count_frames(path)


def samples(frames: int, fps: Fraction) -> int:
    """Audio samples at 48 kHz that last exactly as long as this many frames."""
    return round(Fraction(frames) * RATE / fps)


def even(x) -> int:
    return max(2, int(round(float(x) / 2.0)) * 2)


def seconds(frames: int, fps: Fraction) -> float:
    return r3(Fraction(frames) / fps)


def length_text(secs: float) -> str:
    secs = float(secs)
    if secs < 60:
        return f"{secs:.1f} s"
    return f"{int(secs // 60)} min {secs % 60:.1f} s"


def atoms(path) -> list:
    """The top-level boxes of an MP4 file, in file order."""
    out = []
    size_all = os.path.getsize(path)
    with open(path, "rb") as fh:
        pos = 0
        while pos + 8 <= size_all and len(out) < 64:
            fh.seek(pos)
            head = fh.read(16)
            size = int.from_bytes(head[:4], "big")
            kind = head[4:8].decode("latin1")
            if size == 1:
                size = int.from_bytes(head[8:16], "big")
            elif size == 0:
                size = size_all - pos
            if size < 8:
                break
            out.append(kind)
            pos += size
    return out


def index_at_front(path) -> bool:
    boxes = atoms(path)
    return "moov" in boxes and "mdat" in boxes and boxes.index("moov") < boxes.index("mdat")


def filter_value(value) -> str:
    """A path as one option value inside an ffmpeg filter graph, escaped for both of ffmpeg's levels: the kit's one
    escaper, media.filter_value."""
    return media.filter_value(value)


def log(folder: Path, text: str) -> str:
    """Add a line to the film's notes. Finished files are never undone by the notes file: a failure comes back as
    a sentence for the person instead."""
    try:
        film.log(folder, text)
        return ""
    except Exception as exc:  # noqa: BLE001
        return f"The log in notes.md could not be written ({type(exc).__name__}: {exc})."


def resolve(folder: Path, name: str) -> Path:
    """A file the person names: absolute, or relative to the film folder, or to where they are."""
    p = Path(name).expanduser()
    if not p.is_absolute():
        p = (folder / p) if (folder / p).exists() else p.resolve()
    if not p.exists():
        raise Problem(f"{name} does not exist.")
    return p


# ------------------------------------------------------------------ pictures into the frame

def _is_rgb(pix: str, codec: str) -> bool:
    return pix.startswith(("rgb", "bgr", "gbr", "argb", "abgr", "0rgb", "0bgr", "x2rgb", "x2bgr", "gray", "ya",
                           "pal8", "monob", "monow")) or codec in ("png", "apng", "bmp", "gif", "tiff")


def _has_alpha(pix: str) -> bool:
    return pix.startswith(("yuva", "gbrap", "ya", "rgba64", "bgra64")) or pix in ("rgba", "bgra", "argb", "abgr", "pal8")


def _matrix(stream: dict) -> str:
    known = {"bt709": "bt709", "smpte170m": "smpte170m", "bt470bg": "bt470", "fcc": "fcc", "smpte240m": "smpte240m",
             "bt2020nc": "bt2020", "bt2020c": "bt2020"}
    space = (stream.get("color_space") or "").lower()
    if space in known:
        return known[space]
    if (stream.get("codec_name") or "").lower() in IMAGE_CODECS:
        return "bt601"  # JPEG and WebP pictures are BT.601 by their own standards
    return "bt709" if int(stream.get("height") or 0) >= 720 else "bt601"  # how players read untagged video


def picture_chain(stream: dict, width: int, height: int, fit: bool = False) -> str:
    """Filters that put a picture or a take into the frame: scaled to cover it and centre-cropped, or with fit,
    fitted whole on black. Transparent parts become black. Colours become BT.709 at limited range, which is what
    every file the kit writes is tagged as."""
    pix = (stream.get("pix_fmt") or "").lower()
    codec = (stream.get("codec_name") or "").lower()
    steps = ["premultiply=inplace=1"] if _has_alpha(pix) else []
    colour = ["out_color_matrix=bt709", "out_range=tv"]
    if not _is_rgb(pix, codec):
        full = pix.startswith("yuvj") or (stream.get("color_range") or "") in ("pc", "full", "jpeg")
        colour += [f"in_color_matrix={_matrix(stream)}", f"in_range={'pc' if full else 'tv'}"]
    steps.append(f"scale={width}:{height}:force_original_aspect_ratio={'decrease' if fit else 'increase'}"
                 f":force_divisible_by=2:flags=lanczos+accurate_rnd+full_chroma_int:" + ":".join(colour))
    steps.append("format=yuv420p")
    steps.append(f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black" if fit else f"crop={width}:{height}")
    steps.append("setsar=1")
    return ",".join(steps)


def frames_from(new: Path, stream: dict, width: int, height: int, fps: Fraction, frames: int, enter: int = 0) -> tuple:
    """(ffmpeg inputs, a filter chain) that turn a still or a take into exactly `frames` frames of the film, as the
    cut does: a still held; a take entered `enter` frames in, at the film's rate, its last frame held if it runs out.
    Both scaled to cover the frame and centre-cropped."""
    fps_s = rate_text(fps)
    cover = picture_chain(stream, width, height)
    if Path(new).suffix.lower() in media.IMAGE_EXT:
        return (["-loop", "1", "-framerate", fps_s, "-i", str(new)],
                f"{cover},trim=end_frame={frames},setpts=N/({fps_s})/TB")
    # the film's rate first, then `enter`, in the cut's own order (cut._vf): enter counts frames at the film's rate
    return (["-i", str(new)],
            f"fps={fps_s},trim=start_frame={enter},setpts=PTS-STARTPTS,{cover},tpad=stop_mode=clone:stop=-1,"
            f"trim=end_frame={frames},setpts=N/({fps_s})/TB")


# ------------------------------------------------------------------ the shots' frames in the cut

_FIRST = ("first", "first_frame", "start_frame", "frame_start", "in_frame", "from_frame", "frame")
_COUNT = ("frames", "frame_count", "count", "nframes", "length")
_END = ("end_frame", "frame_end", "out_frame", "to_frame")
_LAST = ("last", "last_frame")


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _pick_int(row: dict, keys) -> int | None:
    for key in keys:
        value = _int(row.get(key))
        if value is not None:
            return value
    return None


def _row_frames(row: dict, fps: Fraction) -> tuple:
    first = _pick_int(row, _FIRST)
    count = _pick_int(row, _COUNT)
    if first is None and isinstance(row.get("start"), (int, float)):
        first = round(Fraction(str(row["start"])) * fps)
    if count is None and first is not None:
        end = _pick_int(row, _END)
        last = _pick_int(row, _LAST)
        if end is not None:
            count = end - first
        elif last is not None:
            count = last - first + 1
        elif isinstance(row.get("end"), (int, float)):
            count = round(Fraction(str(row["end"])) * fps) - first
    return first, count


LISTS = ("cut/cut.json",)  # the shot list the cut writes beside cut/cut.mp4


def shot_map(folder: Path, data: dict, fps: Fraction, frames: int | None = None) -> tuple:
    """Every shot's first frame and frame count in the cut, in order, and the first frames of the gaps between
    shots: from the shot list the cut writes beside cut/cut.mp4, or from the board's times when there is none or
    the list belongs to another cut. Returns (shots, gap starts, where they came from)."""
    folder = Path(folder)
    cut = folder / "cut" / "cut.mp4"
    skipped = ""
    for name in LISTS:
        path = folder / name
        if not path.exists():
            continue
        try:
            raw = read_json(path)
        except Problem:
            skipped = skipped or f"{name} is not valid JSON"
            continue
        meta = raw if isinstance(raw, dict) else {}
        if meta.get("board") or (meta.get("video") and meta["video"] != "cut/cut.mp4"):
            continue
        if (_int(meta.get("bytes")) and cut.exists() and meta["bytes"] != cut.stat().st_size) or \
                (frames and _int(meta.get("frames")) and meta["frames"] != frames):
            skipped = skipped or f"{name} belongs to another cut"
            continue
        rows = meta.get("shots") if meta else raw
        if isinstance(rows, dict):
            rows = [dict(v, id=k) for k, v in rows.items() if isinstance(v, dict)]
        shots = []
        for row in rows or []:
            if not isinstance(row, dict) or row.get("use") == "gap":
                continue
            ident = row.get("id") or row.get("shot")
            first, count = _row_frames(row, fps)
            if ident and first is not None and count:
                shots.append({"id": str(ident), "first": int(first), "frames": int(count)})
        gaps = sorted(g["first"] for g in meta.get("gaps") or [] if isinstance(g, dict) and _int(g.get("first")) is not None)
        if shots:
            return sorted(shots, key=lambda s: s["first"]), gaps, name
    shots = []
    for s in data.get("shots", []):
        first = round(Fraction(str(s.get("start", 0.0))) * fps)
        count = round(Fraction(str(s.get("end", 0.0))) * fps) - first
        if count > 0:
            shots.append({"id": s["id"], "first": first, "frames": count})
    return sorted(shots, key=lambda s: s["first"]), [], "film.json" + (f" ({skipped})" if skipped else "")


def keyframe_expr(frames) -> str:
    return "expr:" + "+".join(f"eq(n,{f})" for f in sorted(set(frames)))


# ------------------------------------------------------------------ the record

def read_record(folder: Path) -> dict:
    path = Path(folder) / RECORD
    if not path.exists():
        return {}
    try:
        rec = read_json(path)
    except Problem:
        return {}
    return rec if isinstance(rec, dict) and rec.get("version") == RECORD_VERSION else {}


def write_record(folder: Path, rec: dict) -> Path:
    rec["version"] = RECORD_VERSION
    return write_json(Path(folder) / RECORD, rec)


def words_source(folder: Path) -> tuple:
    """(the file the master is made from, whether it carries the words)."""
    words, cut = Path(folder) / "cut" / "words.mp4", Path(folder) / "cut" / "cut.mp4"
    if words.exists():
        if cut.exists() and words.stat().st_mtime < cut.stat().st_mtime:
            raise Problem("cut/words.mp4 was drawn on an older cut. Draw the words again with: "
                          f"si01.py words --film {arg(folder)}, or move cut/words.mp4 into set-aside/ to deliver the cut "
                          "without words.")
        return words, True
    if cut.exists():
        return cut, False
    raise Problem(f"There is no cut to deliver yet. Make it with: si01.py cut --film {arg(folder)}")


# ------------------------------------------------------------------ writing and checking files

def remux_clean(src: Path, dst: Path) -> None:
    """Copy every stream bit for bit into a new MP4 with no tags at all and the index at the front."""
    media.ffmpeg(["-i", str(src), "-map", "0", "-c", "copy"] + media.strip_meta()
                 + ["-fflags", "+bitexact", "-movflags", "+faststart", str(dst)], what="writing the file")


def leftover_tags(path) -> list:
    data = media.probe(path)
    found = [k for k in (data.get("format", {}).get("tags") or {}) if k not in BRANDS]
    for s in data.get("streams", []):
        found += [f"{s.get('codec_type')}:{k}" for k in (s.get("tags") or {}) if k not in STREAM_TAGS_OK]
    return found


def check_written(path: Path, width: int, height: int, fps: Fraction, frames: int) -> list:
    """What is wrong with a file deliver or fix wrote, measured on the file itself (empty when it is right)."""
    video, audio, _fmt = streams(path)
    wrong = []
    if not video or video.get("codec_name") != "h264":
        return [f"it has no H.264 picture ({(video or {}).get('codec_name', 'none')})"]
    if video.get("profile") != "High":
        wrong.append(f"the H.264 profile is {video.get('profile')}, not High")
    if video.get("pix_fmt") != "yuv420p":
        wrong.append(f"the pixel format is {video.get('pix_fmt')}, not yuv420p")
    if (int(video.get("width") or 0), int(video.get("height") or 0)) != (width, height):
        wrong.append(f"it is {video.get('width')}x{video.get('height')}, not {width}x{height}")
    tags = (video.get("color_space"), video.get("color_primaries"), video.get("color_transfer"))
    if tags != ("bt709", "bt709", "bt709"):
        wrong.append(f"its colour tags are {'/'.join(str(t) for t in tags)}, not BT.709")
    if rate(video) != fps:
        wrong.append(f"it runs at {float(rate(video)):.3f} fps, not {float(fps):g}")
    got = frame_count(path, video)
    if got != frames:
        wrong.append(f"it has {got} frames, not {frames}")
    if not audio or audio.get("codec_name") != "aac" or str(audio.get("sample_rate")) != str(RATE):
        wrong.append("its sound is not AAC at 48 kHz")
    if not index_at_front(path):
        wrong.append("its index is not at the front of the file")
    tags_left = leftover_tags(path)
    if tags_left:
        wrong.append("it still carries tags: " + ", ".join(tags_left))
    return wrong


def delivery_check(folder: Path, path: Path) -> tuple:
    """Run the kit's delivery check (checks.py) on a written file when that part of the kit is there.
    Returns (findings, how): how is 'ran', 'missing' or 'failed'."""
    try:
        from . import checks  # noqa: PLC0415 - optional part of the kit
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.endswith("checks"):
            return [], "missing"
        return [{"level": "warn", "message": f"The delivery check could not load: {exc}."}], "failed"
    except Exception as exc:  # noqa: BLE001 - a broken check must not undo a finished delivery
        return [{"level": "warn", "message": f"The delivery check could not load: {exc}."}], "failed"
    run = getattr(checks, "cmd_check", None)
    if run is None:
        return [], "missing"

    class Ask:
        pass

    ask = Ask()
    ask.film, ask.file, ask.kind, ask.shot, ask.json = str(folder), str(path), None, None, False
    try:
        res = run(ask)
    except Problem as exc:
        return [{"level": "warn", "message": f"The delivery check could not check {path.name}: {exc}"}], "failed"
    except Exception as exc:  # noqa: BLE001
        return [{"level": "warn", "message": f"The delivery check stopped on {path.name}: {type(exc).__name__}: {exc}"}], "failed"
    result = res.get("result") if isinstance(res, dict) else res
    if isinstance(result, dict):
        found = result.get("findings", result.get("checks", []))
    else:
        found = result if isinstance(result, list) else []
    findings = []
    for f in found or []:
        if isinstance(f, dict) and f.get("message"):
            findings.append({"level": str(f.get("level") or "info"), "message": str(f["message"])})
        elif isinstance(f, str):
            findings.append({"level": "info", "message": f})
    return findings, "ran"


# ------------------------------------------------------------------ the card

def _card_choice(folder: Path, given: str, rec: dict) -> tuple:
    """(card path or None, its sha or '', how): how is given, kept, changed, missing, dropped or none."""
    prev = rec.get("card") or {}
    if given and given.strip().lower() == "none":
        return None, "", "dropped"
    if given:
        p = resolve(folder, given)
        if p.suffix.lower() not in media.IMAGE_EXT + media.VIDEO_EXT:
            raise Problem(f"{p.name} is neither a picture nor a video. Give your end card as a picture "
                          f"({', '.join(media.IMAGE_EXT)}) or a short video ({', '.join(media.VIDEO_EXT)}).")
        return p, file_sha(p), "given"
    if prev.get("file"):
        p = Path(prev["file"])
        p = p if p.is_absolute() else Path(folder) / p
        if p.exists():
            sha = file_sha(p)
            return p, sha, "kept" if sha == prev.get("sha") else "changed"
        return None, prev.get("sha", ""), "missing"
    return None, "", "none"


def card_length(card: Path, fps: Fraction) -> tuple:
    """(frames the card lasts in the film, whether it is a picture): a picture is held 4 s, a video lasts as long as
    it runs."""
    video, _audio, fmt = streams(card)
    if not video:
        raise Problem(f"{card.name} has no picture in it.")
    if card.suffix.lower() in media.IMAGE_EXT or (video.get("codec_name") in IMAGE_CODECS
                                                  and frame_count(card, video) <= 1):
        return round(CARD_SECONDS * fps), True
    secs = float(video.get("duration") or fmt.get("duration") or 0.0)
    if secs <= 0 and rate(video):
        secs = frame_count(card, video) / float(rate(video))
    return max(1, round(Fraction(str(round(secs, 6))) * fps)), False


def _card_input(card: Path, fps: Fraction, width: int, height: int, index: int, frames: int | None = None) -> tuple:
    """(ffmpeg inputs, graph parts making [cv{index}] and [ca{index}], frames, what it is). With frames, the card
    lasts exactly that long: a picture is held for them, a video is cut there or holds its last frame."""
    video, audio, fmt = streams(card)
    if not video:
        raise Problem(f"{card.name} has no picture in it.")
    fps_s = rate_text(fps)
    own, is_still = card_length(card, fps)
    frames = own if frames is None else frames
    chain = picture_chain(video, width, height, fit=True)
    if is_still:
        inputs = ["-loop", "1", "-framerate", fps_s, "-i", str(card)]
        vpart = f"[{index}:v]{chain},trim=end_frame={frames},setpts=N/({fps_s})/TB[cv{index}]"
    else:
        inputs = ["-i", str(card)]
        vpart = (f"[{index}:v]setpts=PTS-STARTPTS,fps={fps_s},{chain},tpad=stop_mode=clone:stop=-1,"
                 f"trim=end_frame={frames},setpts=N/({fps_s})/TB[cv{index}]")
    n_samples = samples(frames, fps)
    if not is_still and audio:
        apart = (f"[{index}:a]aresample={RATE},aformat=sample_rates={RATE}:channel_layouts=stereo,apad,"
                 f"atrim=end_sample={n_samples},asetpts=N/SR/TB[ca{index}]")
    else:
        apart = f"anullsrc=channel_layout=stereo:sample_rate={RATE},atrim=end_sample={n_samples}[ca{index}]"
    return inputs, [vpart, apart], frames, ("a picture" if is_still else "a video")


# ------------------------------------------------------------------ the cues: sound effects over the master's sound

FADE_MS = f"{FADE * 1000:g} ms"


def _number(value):
    """A finite number from film.json (a number, or a number written as text), else None."""
    if isinstance(value, bool):
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def cue_plan(folder: Path, data: dict, total: int) -> tuple:
    """The cues deliver lays over the master's sound: every film.json cue with a file and an "at" time that starts
    inside the film, which is `total` samples long at 48 kHz. Returns (cues, sentences about the cues left out).
    Each cue is {"id", "file", "path", "sha", "at", "gain", "sample", "channels"}; "sample" is where it starts, at
    48 kHz. Raises a Problem for a cue that cannot be laid as written: an "at" or a gain that is not a number, an
    "at" before 0, or a file that is not there or holds no sound."""
    folder = Path(folder)
    rows = data.get("cues") or []
    if not isinstance(rows, list):
        raise Problem('The "cues" in film.json must be a list, each cue with an id, a file and an "at" time.')
    cues, notes, gone = [], [], []
    for i, c in enumerate(rows):
        if not isinstance(c, dict):
            raise Problem(f'Cue {i + 1} in film.json is not a cue: write each one with an id, a file and an "at" time.')
        cid = str(c.get("id") or "").strip() or f"cue {i + 1}"
        name = str(c.get("file") or "").strip()
        when = c.get("at")
        if not name:
            notes.append(f"{cid} has no picked sound yet, so it is not in the master. Pick one with: "
                         f"si01.py pick {cid} FILE")
            continue
        if when is None or (isinstance(when, str) and not when.strip()):
            notes.append(f'{cid} has no "at" time in film.json, so {name} is not laid in. Set its "at" to the second '
                         "of the film where the sound starts.")
            continue
        at = _number(when)
        if at is None or at < 0:
            raise Problem(f'{cid} has "at" {when!r} in film.json. It is the second of the film where its sound starts, '
                          "0 or more, such as 12.5.")
        gain = 0.0 if c.get("gain") is None or c.get("gain") == "" else _number(c.get("gain"))
        if gain is None:
            raise Problem(f'{cid} has "gain" {c.get("gain")!r} in film.json. It is the level of its sound in dB, '
                          "such as -6 for quieter or 3 for louder; with no gain it plays at its own level.")
        path = folder / name
        if not path.is_file():
            gone.append(f"{cid} {name}")
            continue
        sample = round(Fraction(str(at)) * RATE)
        if sample >= total:
            notes.append(f"{cid} starts at {at:.3f} s, after the film ends at {total / RATE:.3f} s, so it is not "
                         "laid in.")
            continue
        _video, audio, _fmt = streams(path)
        if not audio:
            raise Problem(f"{cid}'s file {name} holds no sound. Pick its sound effect again with: "
                          f"si01.py pick {cid} FILE")
        cues.append({"id": cid, "file": film.rel(folder, path), "path": path, "sha": file_sha(path), "at": r3(at),
                     "gain": r3(gain), "sample": sample, "channels": int(audio.get("channels") or 2)})
    if gone:
        raise Problem("These cues point at files that are not there: " + "; ".join(gone)
                      + ". Pick each one again with: si01.py pick CUE FILE")
    return cues, notes


def _cue_key(rows) -> list:
    """What makes two masters' cues the same: each cue's id, file, file hash, first sample and gain."""
    return [[c.get("id"), c.get("file"), c.get("sha"), c.get("sample"), c.get("gain")]
            for c in rows or [] if isinstance(c, dict)]


def _cue_sound(cue: dict, room: int) -> tuple:
    """A cue's sound as 48 kHz stereo samples in this computer's byte order: at most `room` frames, faded in and out
    over 15 ms at both ends of what is laid, then set to the cue's gain. A mono sound goes to both sides at its own
    level (ffmpeg's own step from mono to stereo lowers it by 3 dB). Returns (the samples as array('i'), whether the
    sound runs on past `room`)."""
    width = 1 if cue.get("channels") == 1 else 2
    res = media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(cue["path"]),
                     "-map", "0:a:0", "-vn", "-ac", str(width), "-ar", str(RATE), "-t", f"{room / RATE + 0.1:.3f}",
                     "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"], what=f"reading the sound of {cue['id']}")
    raw = array.array("h")
    raw.frombytes(res.stdout[:len(res.stdout) // (2 * width) * 2 * width])
    if sys.byteorder == "big":  # s16le samples are little-endian
        raw.byteswap()
    frames = min(len(raw) // width, room)
    longer = len(raw) // width > room
    del raw[frames * width:]
    fade_ends(raw, 0, frames, channels=width)
    gain = 10 ** (cue["gain"] / 20)
    top = 1 << 16  # a sample this far past full scale clips whatever the song does under it, so it is held here
    one = array.array("i", raw if gain == 1 else [max(-top, min(top, int(round(x * gain)))) for x in raw])
    if width == 2:
        return one, longer
    both = array.array("i", [0]) * (2 * frames)
    both[0::2] = one
    both[1::2] = one
    return both, longer


def lay_cues(song_wav: Path, cues: list, total: int, out_wav: Path) -> tuple:
    """Lay the cues over the film's sound. song_wav holds it as 48 kHz 16-bit stereo, `total` samples long; out_wav
    gets those samples back as they are, with each cue added inside its own span. The song is never moved and never
    changes level; a sum past full scale is clipped there and counted.
    Returns (each cue as laid, with "samples", "end", "trimmed" and "clipped"; sentences for the person)."""
    laid, notes = [], []
    for c in cues:
        sound, longer = _cue_sound(c, total - c["sample"])
        n = len(sound) // 2
        laid.append(dict(c, sound=sound, samples=n, end=r3((c["sample"] + n) / RATE), trimmed=longer, clipped=0))
        if longer:
            notes.append(f"{c['id']} runs past the end of the film, so it stops at {total / RATE:.3f} s, faded out "
                         f"over its last {FADE_MS}.")
        elif not n:
            notes.append(f"{c['id']}'s file {c['file']} gave no sound, so nothing of it is laid in.")
    spans = []  # cues whose sounds overlap are added up together
    for c in sorted((c for c in laid if c["samples"]), key=lambda c: c["sample"]):
        a, b = c["sample"], c["sample"] + c["samples"]
        if spans and a < spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], b)
            spans[-1][2].append(c)
        else:
            spans.append([a, b, [c]])
    swap = sys.byteorder == "big"  # WAV samples are little-endian
    with wave.open(str(song_wav), "rb") as rd, wave.open(str(out_wav), "wb") as wr:
        if (rd.getnchannels(), rd.getsampwidth(), rd.getframerate()) != (2, 2, RATE):
            raise Problem(f"{Path(song_wav).name} is not 48 kHz 16-bit stereo, so no cue can be laid over it.")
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

        for a, b, group in spans:
            song_until(a)
            chunk = rd.readframes(b - a)
            base = array.array("h")
            base.frombytes(chunk + bytes((b - a) * 4 - len(chunk)))
            if swap:
                base.byteswap()
            acc = array.array("i", base)
            for c in group:
                i = (c["sample"] - a) * 2
                j = i + len(c["sound"])
                acc[i:j] = array.array("i", [x + y for x, y in zip(acc[i:j], c["sound"])])
            clipped = sum(1 for x in acc if x > 32767 or x < -32768)
            mixed = array.array("h", [32767 if x > 32767 else -32768 if x < -32768 else x for x in acc]
                                if clipped else acc)
            if swap:
                mixed.byteswap()
            wr.writeframes(mixed.tobytes())
            pos = b
            if clipped:
                one = len(group) == 1
                for c in group:
                    c["clipped"] = clipped
                notes.append(f"{_join([c['id'] for c in group])} laid over the song reach{'es' if one else ''} full "
                             f"scale on {clipped} samples, so {'it' if one else 'they'} can sound harsh there. Lower "
                             f"{'its' if one else 'their'} gain in film.json to stay under it.")
        song_until(total)
    for c in laid:
        del c["sound"]
    return laid, notes


def _cues_line(rows: list, kept: bool) -> str:
    each = [f"{c['id']} at {c['at']:.3f} s ({c['gain']:+g} dB)" if c["gain"] else f"{c['id']} at {c['at']:.3f} s (0 dB)"
            for c in rows]
    many = "s" if len(rows) != 1 else ""
    if kept:
        return f"Its sound carries {len(rows)} sound effect cue{many} over the song: {_join(each)}."
    return (f"Laid {len(rows)} sound effect cue{many} over the song: {_join(each)}, each faded in and out over "
            f"{FADE_MS}. The song is not moved and its level is not changed.")


# ------------------------------------------------------------------ loudness, read and never changed

def read_loudness(text: str) -> dict:
    """The integrated loudness (LUFS) and the true peak (dBTP) from the summary ffmpeg's ebur128 filter prints at the
    end of its output. A value ffmpeg gives as minus infinity (a silent sound has no true peak) is None."""
    at = text.rfind("Summary:")
    tail = text[at:] if at >= 0 else ""
    found_i = re.search(r"Integrated loudness:\s*I:\s*(\S+)\s*LUFS", tail)
    found_p = re.search(r"True peak:\s*Peak:\s*(\S+)\s*dB", tail)
    if not found_i or not found_p:
        raise Problem("ffmpeg's ebur128 filter gave no loudness summary.")

    def value(word: str):
        try:
            x = float(word)
        except ValueError:
            return None
        return round(x, 1) if math.isfinite(x) else None

    return {"integrated_lufs": value(found_i.group(1)), "true_peak_dbtp": value(found_p.group(1))}


def loudness(path) -> dict:
    """The integrated loudness and true peak of a file's sound, read over the whole file with ffmpeg's ebur128 filter.
    It reads the sound and changes nothing."""
    res = media.run(["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-loglevel", "info", "-i", str(path),
                     "-map", "0:a:0", "-vn", "-sn", "-dn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                    what=f"reading the loudness of {Path(path).name}")
    return read_loudness((res.stderr or b"").decode("utf-8", "replace"))


def loudness_text(reading: dict) -> str:
    """'-14.2 LUFS integrated, true peak -1.1 dBTP', or what could not be read."""
    lufs, peak = reading.get("integrated_lufs"), reading.get("true_peak_dbtp")
    return ", ".join((f"{lufs:.1f} LUFS integrated" if lufs is not None else "no integrated loudness",
                      f"true peak {peak:.1f} dBTP" if peak is not None else "no true peak (the sound is silent)"))


# ------------------------------------------------------------------ the master

def master_video_args(fps: Fraction, keys) -> list:
    """The master's encoder settings: the kit's x264 setting, limited range, a keyframe on every shot's first
    frame and on the card's."""
    return media.x264(fps=rate_text(fps)) + ["-color_range", "tv", "-force_key_frames", keyframe_expr(keys)]


def _encode_master(folder: Path, src: Path, src_video: dict, film_n: int, fps: Fraction, card, keys: list,
                   tmp: Path, sound: Path | None = None) -> int:
    """Encode the master into tmp: the film's frames, its sound (src's own, or `sound`, the film's sound with the cues
    laid over it), then the card. Returns the card's frames."""
    fps_s = rate_text(fps)
    width, height = int(src_video["width"]), int(src_video["height"])
    inputs = ["-i", str(src)]
    heard = "0:a"
    if sound is not None:
        inputs += ["-i", str(sound)]
        heard = "1:a"
    parts = [f"[0:v]trim=end_frame={film_n},setpts=N/({fps_s})/TB,format=yuv420p,setsar=1[fv]",
             f"[{heard}]aformat=sample_rates={RATE}:channel_layouts=stereo,apad,"
             f"atrim=end_sample={samples(film_n, fps)},asetpts=N/SR/TB[fa]"]
    card_n = 0
    if card is not None:
        at = inputs.count("-i")
        card_inputs, card_parts, card_n, _what = _card_input(card, fps, width, height, at)
        inputs += card_inputs
        parts += card_parts + [f"[fv][fa][cv{at}][ca{at}]concat=n=2:v=1:a=1[v][a]"]
        maps = ["-map", "[v]", "-map", "[a]"]
    else:
        maps = ["-map", "[fv]", "-map", "[fa]"]
    media.ffmpeg(inputs + ["-filter_complex", ";".join(parts)] + maps + master_video_args(fps, keys)
                 + media.aac() + ["-ac", "2"] + media.strip_meta() + ["-fflags", "+bitexact", str(tmp)],
                 what="making the master")
    return card_n


def _lost_fixes(folder: Path, data: dict, rec: dict, src_sha: str) -> list:
    """Shots fixed in the current master that a master made again from the cut would not have."""
    fixes = rec.get("fixes") or []
    if not fixes:
        return []
    if rec.get("source_sha") == src_sha:
        return sorted({f["shot"] for f in fixes})
    cut = Path(folder) / "cut" / "cut.mp4"
    cut_time = cut.stat().st_mtime if cut.exists() else 0.0
    lost = []
    for f in fixes:  # a new cut holds a fix when the fix is the shot's pick and the cut was made after the fix
        s = next((x for x in data.get("shots", []) if x.get("id") == f.get("shot")), None)
        slot = f.get("slot") or ""
        try:
            fixed_at = _dt.datetime.fromisoformat(f.get("at") or "").timestamp()
        except ValueError:
            fixed_at = float("inf")
        if not s or not slot or s.get(slot) != f.get("file") or not (Path(folder) / f.get("file", "")).exists() \
                or cut_time <= fixed_at:
            lost.append(f["shot"])
    return sorted(set(lost))


def stale_files(rec: dict) -> dict:
    """{file name in out/: why} for the files that no longer show the film as it is: "fix" (a shot in it was fixed),
    "vertical" or "teaser" (what it is cut from was made again)."""
    found = (rec or {}).get("stale")
    return {str(k): str(v) for k, v in found.items()} if isinstance(found, dict) else {}


def older(rec: dict, name: str, why: str) -> None:
    """Write down that a file in out/ no longer shows the film as it is, and why; "" once it is made again."""
    rec["stale"] = {**{k: v for k, v in stale_files(rec).items() if k != name}, **({name: why} if why else {})}


def _stale_picks(folder: Path, data: dict) -> list:
    cut = Path(folder) / "cut" / "cut.mp4"
    if not cut.exists():
        return []
    when = cut.stat().st_mtime
    return [s["id"] for s in data.get("shots", []) for k in ("still", "take")
            if s.get(k) and (Path(folder) / s[k]).exists() and (Path(folder) / s[k]).stat().st_mtime > when]


# ------------------------------------------------------------------ the vertical and the teaser

def _crop(data: dict, shots: list, width: int, height: int) -> tuple:
    """The crop that cuts the vertical's shape out of the film's frame, slid across per shot by its vx:
    (the crop filter, how many shots a vx placed, the shots whose vx is not a number)."""
    tw, th = VERTICAL
    if width * th <= height * tw:  # as narrow as 9:16 or narrower: the middle band
        ch = min(height, even(width * th / tw))
        return f"crop={width}:{ch}:0:{(height - ch) // 2}", 0, []
    by_id = {s.get("id"): s for s in data.get("shots", [])}
    cw = min(width, even(height * tw / th))
    free = width - cw
    top = free - free % 2
    placed, odd, xs = 0, [], []
    for s in shots:
        vx = by_id.get(s["id"], {}).get("vx")
        if vx is None or vx == "":
            vx = 0.5
        else:
            try:
                vx = min(1.0, max(0.0, float(vx)))
                placed += 1
            except (TypeError, ValueError):
                odd.append(s["id"])
                vx = 0.5
        xs.append((s["first"], min(int(round(vx * free / 2.0)) * 2, top)))
    if not xs:
        xs = [(0, min(int(round(free / 4.0)) * 2, top))]
    expr = str(xs[0][1])
    for (first, x), (_f, prev) in zip(xs[1:], xs):
        if x != prev:
            expr += f"+({x - prev})*gte(n,{first})"
    return f"crop={cw}:{height}:'{expr}':0", placed, odd


def latest_fixes(rec: dict) -> list:
    """The fix in force for each fixed shot (the last one made), in film order."""
    last = {}
    for f in rec.get("fixes") or []:
        if f.get("shot") and isinstance(f.get("shot_frames"), dict):
            last[f["shot"]] = f
    return sorted(last.values(), key=lambda f: f["shot_frames"]["first"])


def words_layout(folder: Path, data: dict, width: int, height: int) -> dict:
    """The song's words laid out by the kit's words part for a frame of this size, the way the words step lays
    them out for the cut: its style and font, the cut's own clock."""
    from . import words as wm  # noqa: PLC0415 - the words part of the kit
    info = read_json(Path(folder) / "cut" / "words.json", default={})
    style = str(info.get("style") or (data.get("words") or {}).get("style") or wm.DEFAULT_STYLE)
    kind = wm.STYLES[style]["face"]
    font = wm.font_file(kind)
    if font.exists():
        face, name, bold, fonts = wm.Face(font), wm.FACES[kind][1], wm.FACES[kind][2], wm.FONTS
    else:
        font, face, name, bold, fonts = None, wm._system_face(), wm.FALLBACK_FAMILY, 0, None
    clock, _facts = wm._clock(Path(folder) / "cut" / "cut.mp4")
    song_map = read_json(Path(folder) / ((data.get("song") or {}).get("map") or "song/map.json"))
    return {"module": wm, "plan": wm.plan(song_map, style, width, height, clock, face), "name": name, "bold": bold,
            "face": face, "font": font, "fonts": fonts, "style": style, "t0": clock.t0,
            "drawn_with": str(info.get("drawn_with") or ""), "title": data.get("title", "")}


def draw_words(lay: dict, inp: str, out: str, ass_path: Path, frames: tuple | None = None,
               drawer: str = "", work: Path | None = None) -> tuple:
    """Graph parts drawing laid-out words on the frames labelled inp, whose times are the film's own, into out:
    with libass when this ffmpeg has it, else with drawtext, as the words step does. frames=(a, b) keeps only the
    rows that are up during those frames. With work, the folder ffmpeg will run in, the ASS file and the fonts go
    there under short ASCII names and the parts name them so; else ass_path is written and every file is named by
    its full path. Returns (parts, the drawer used)."""
    wm, layout = lay["module"], lay["plan"]
    if frames:
        a, b = frames
        rows = [r for r in layout["rows"]
                if min([r.get("show", 1 << 60)] + [layout["words"][k]["frame"] for k in r["words"]]) < b
                and r["clear"] > a]
        layout = dict(layout, rows=rows)
        if not rows:
            return [f"{inp}null{out}"], "none"
    have = media.filters()
    drawer = drawer or ("libass" if "subtitles" in have else "drawtext")
    if drawer == "libass" and "subtitles" in have:
        text = wm.ass_text(layout, lay["name"], lay["bold"], lay["face"], lay["title"])
        if work is not None:
            media.write_text(Path(work) / "words.ass", text)
            sub = media.fonts_in(work, lay["fonts"]) if lay["fonts"] else ""
            drawn = "subtitles=filename=words.ass" + (f":fontsdir={sub}" if sub else "")
        else:
            media.write_text(ass_path, text)
            drawn = f"subtitles=filename={filter_value(ass_path)}" + (
                f":fontsdir={filter_value(lay['fonts'])}" if lay["fonts"] else "")
        return [f"{inp}{drawn}{out}"], "libass"
    if "drawtext" not in have:
        raise Problem(media.no_text("the words cannot be drawn"))
    font = lay["font"]
    if work is not None and font:
        font = media.font_in(work, font) or font  # its copy in the work folder, else its own path
    graph, _lit = wm.drawtext_graph(layout, font)
    graph = graph.replace("[0:v][shade]", f"{inp}[shade]").rstrip()
    if not graph.endswith("[v]") or f"{inp}[shade]" not in graph:
        raise Problem("The words part of the kit gave a drawtext graph this step cannot read. Nothing was changed.")
    return [graph[:-3] + out], "drawtext"


def run_graph(before: list, parts: list, after: list, what: str, script: Path, cwd=None) -> None:
    """ffmpeg with a filter graph, run inside cwd when given. A long graph (one drawtext per word) goes in a file, as
    the words step does: ffmpeg 7 and newer read it with -/filter_complex, older builds with -filter_complex_script.
    Windows caps a whole command line at 32,767 characters, so there a graph goes in a file sooner."""
    graph = ";\n".join(parts)
    if len(graph) < (8000 if os.name == "nt" else 20000):
        media.ffmpeg(before + ["-filter_complex", graph] + after, what=what, cwd=cwd)
        return
    media.write_text(script, graph)
    last = None
    for option in (["-/filter_complex", os.path.abspath(script)], ["-filter_complex_script", os.path.abspath(script)]):
        try:
            media.ffmpeg(before + option + after, what=what, cwd=cwd)
            return
        except Problem as exc:
            if "nrecognized option" not in str(exc) and "not found" not in str(exc):
                raise
            last = exc
    raise last


def _vertical_words(folder: Path, data: dict, rec: dict, fps: Fraction, ass_path: Path,
                    work: Path | None = None) -> tuple:
    """(graph parts drawing the words laid out for the vertical frame from [fvc] into [fvw], a sentence for the
    person), or ([], why) when there are none to draw. With work, the folder ffmpeg runs in, its files go there."""
    if not rec.get("words"):
        return [], ""
    try:
        lay = words_layout(folder, data, VERTICAL[0], VERTICAL[1])
        fps_s = rate_text(fps)
        shift = f"+{float(lay['t0']):.6f}/TB" if lay["t0"] else ""
        parts, drawer = draw_words(lay, "[fvs]", "[fvd]", ass_path, work=work)
    except Exception as exc:  # noqa: BLE001 - the vertical is still made, and the line says why it has no words
        return [], f"The words could not be laid out for the vertical ({exc}), so it has no words; the master has them."
    return ([f"[fvc]setpts=N/({fps_s})/TB{shift}[fvs]"] + parts + [f"[fvd]setpts=N/({fps_s})/TB[fvw]"],
            f"The words are laid out again for the vertical frame, in the {lay['style']} style ({drawer}).")


def _vertical(folder: Path, data: dict, master: Path, rec: dict, fps: Fraction, card, tmp: Path, final: Path,
              ass_path: Path, vcard: Path | None = None) -> dict:
    """out/vertical.mp4: the film's picture cropped per shot and scaled to 1080x1920, with the words laid out again
    for the tall frame, then the card fitted whole: the vertical's own card (vcard) when there is one, held as long
    as the master's card, else the master's card. The picture comes from the plain cut with every fix put back in,
    so the master's words are not cut in half by the crop; it comes from the master itself only when the cut has
    changed since the master was made. ffmpeg runs inside a work folder that holds the words' files."""
    work = Path(tempfile.mkdtemp(prefix="si01-vertical-"))
    try:
        return _vertical_in(folder, data, master, rec, fps, card, tmp, final, ass_path, vcard, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _vertical_in(folder: Path, data: dict, master: Path, rec: dict, fps: Fraction, card, tmp: Path, final: Path,
                 ass_path: Path, vcard: Path | None, work: Path) -> dict:
    video, _audio, _fmt = streams(master)
    width, height = int(video["width"]), int(video["height"])
    tw, th = VERTICAL
    film_n, card_n = rec["frames"]["film"], rec["frames"]["card"]
    fps_s = rate_text(fps)
    shots = rec.get("shots") or []
    crop, placed, odd = _crop(data, shots, width, height)
    cut = Path(folder) / "cut" / "cut.mp4"
    fixes = latest_fixes(rec)
    missing = [f.get("file", "") for f in fixes if not (Path(folder) / f.get("file", "")).is_file()]
    cut_same = bool(rec.get("cut_sha")) and cut.exists() and file_sha(cut) == rec["cut_sha"]
    clean = cut_same and not missing
    word_parts, note = [], ""
    if clean:
        word_parts, note = _vertical_words(folder, data, rec, fps, ass_path, work)
    elif rec.get("words"):
        why = (f"the file of a fixed shot, {missing[0]}, is missing" if cut_same and missing
               else "the cut has changed since this master was made")
        note = (f"The vertical is cropped from the master because {why}, so it shows only the words inside its "
                "crop.")
    words_sha = hashlib.sha256(("\n".join(word_parts) + ((work / "words.ass").read_text(encoding="utf-8")
                                                          if (work / "words.ass").exists() else "")).encode()
                               ).hexdigest() if word_parts else ""
    recipe = hashlib.sha256(json.dumps({
        "master": rec.get("master_sha"), "card": (rec.get("card") or {}).get("sha", ""), "crop": crop,
        "vcard": file_sha(vcard) if vcard is not None and card_n else "",
        "size": VERTICAL, "from": "cut" if clean else "master", "cut": rec.get("cut_sha") if clean else "",
        "fixes": [[f["file"], f["shot_frames"], f.get("enter", 0)] for f in fixes] if clean else [],
        "words": words_sha}, sort_keys=True).encode()).hexdigest()
    # the same without what a fix changes: two verticals with one look differ only in the frames of the fixed shots
    plain = hashlib.sha256(json.dumps({
        "card": (rec.get("card") or {}).get("sha", ""), "crop": crop, "cut": rec.get("cut_sha"),
        "vcard": file_sha(vcard) if vcard is not None and card_n else "", "size": VERTICAL,
        "from": "cut" if clean else "master", "words": words_sha}, sort_keys=True).encode()).hexdigest()
    base = {"file": "out/vertical.mp4", "placed": placed, "odd": odd, "recipe": recipe, "words": bool(word_parts),
            "plain": plain,
            "from": "cut" if clean else "master", "note": note}
    old = rec.get("vertical") or {}
    if final.exists() and old.get("recipe") == recipe and old.get("sha") == file_sha(final):
        return dict(base, reused=True, sha=old["sha"])

    look = f"{crop},scale={tw}:{th}:flags=lanczos+accurate_rnd+full_chroma_int,format=yuv420p,setsar=1"
    film_out = "[fvc]" if word_parts else "[fv]"
    inputs, parts = [], []
    if clean:  # the plain cut, with each fixed shot's frames made again from its fix
        inputs += ["-i", str(cut)]
        pieces, pos = [], 0
        for f in fixes:
            a, n = f["shot_frames"]["first"], f["shot_frames"]["count"]
            if a > pos:
                pieces.append(("cut", pos, a))
            pieces.append(("fix", f))
            pos = a + n
        if pos < film_n:
            pieces.append(("cut", pos, film_n))
        n_cut = sum(1 for p in pieces if p[0] == "cut")
        if n_cut > 1:
            parts.append(f"[0:v]split={n_cut}" + "".join(f"[c{i}]" for i in range(n_cut)))
        cut_labels = iter([f"[c{i}]" for i in range(n_cut)] if n_cut > 1 else ["[0:v]"])
        labels = []
        for j, p in enumerate(pieces):
            if p[0] == "cut":
                parts.append(f"{next(cut_labels)}trim=start_frame={p[1]}:end_frame={p[2]},setpts=N/({fps_s})/TB[p{j}]")
            else:
                src = Path(folder) / p[1]["file"]
                fin, chain = frames_from(src, streams(src)[0] or {}, width, height, fps,
                                         p[1]["shot_frames"]["count"], int(p[1].get("enter") or 0))
                at = inputs.count("-i")
                inputs += fin
                parts.append(f"[{at}:v]{chain}[p{j}]")
            labels.append(f"[p{j}]")
        if len(labels) > 1:
            parts.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0,setpts=N/({fps_s})/TB,{look}{film_out}")
        else:
            parts.append(f"{labels[0]}setpts=N/({fps_s})/TB,{look}{film_out}")
        m = inputs.count("-i")
        inputs += ["-i", str(master)]
        card_src = f"[{m}:v]"
    else:  # the master's own frames
        m = 0
        inputs += ["-i", str(master)]
        if card_n and card is None and vcard is None:
            parts.append(f"[{m}:v]split=2[m0][m1]")
            film_src, card_src = "[m0]", "[m1]"
        else:
            film_src, card_src = f"[{m}:v]", ""
        parts.append(f"{film_src}trim=end_frame={film_n},setpts=N/({fps_s})/TB,{look}{film_out}")
    parts += word_parts
    film_label = "[fvw]" if word_parts else "[fv]"
    out_label = film_label
    if card_n:
        if vcard is not None:  # the vertical's own card, as long as the master's; the master card's sound under it
            at = inputs.count("-i")
            card_inputs, card_parts, _n, _what = _card_input(vcard, fps, tw, th, at, frames=card_n)
            inputs += card_inputs
            parts.append(card_parts[0])
            card_label = f"[cv{at}]"
        elif card is not None:
            at = inputs.count("-i")
            card_inputs, card_parts, n, _what = _card_input(card, fps, tw, th, at)
            if n != card_n:
                raise Problem(f"Your end card would last {n} frames in the vertical but {card_n} in the master. "
                              "Deliver again with the same card.")
            inputs += card_inputs
            parts.append(card_parts[0])
            card_label = f"[cv{at}]"
        else:  # the card file is gone: the master's own card frames, fitted whole
            parts.append(f"{card_src}trim=start_frame={film_n},setpts=N/({fps_s})/TB,"
                         + picture_chain(video, tw, th, fit=True) + "[cm]")
            card_label = "[cm]"
        parts.append(f"{film_label}{card_label}concat=n=2:v=1:a=0,setpts=N/({fps_s})/TB[v]")
        out_label = "[v]"
    keys = [0] + [s["first"] for s in shots if s["first"] < film_n] + list(rec.get("gaps") or []) \
        + ([film_n] if card_n else [])
    run_graph(inputs, parts, ["-map", out_label, "-map", f"{m}:a:0", "-c:a", "copy"] + master_video_args(fps, keys)
              + media.strip_meta() + ["-fflags", "+bitexact", os.path.abspath(tmp)], "making the vertical",
              tmp.with_name(".vertical-graph.txt"), cwd=work)
    return dict(base, reused=False)


_TIME = r"(?:\d+:)?(?:\d+:)?\d+(?:\.\d+)?s?"


def _seconds(text: str) -> float:
    text = text.strip().rstrip("s")
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def parse_teaser(text: str) -> tuple:
    m = re.fullmatch(rf"\s*({_TIME})\s*-\s*({_TIME})\s*", text or "")
    if not m:
        raise Problem(f"Give the teaser as A-B in seconds, for example --teaser 60-90 (or 1:00-1:30), not {text!r}.")
    return _seconds(m.group(1)), _seconds(m.group(2))


def _teaser(master: Path, a: float, b: float, fps: Fraction, total: int, tmp: Path, frames: tuple | None = None,
            fades: tuple | None = None) -> dict:
    fa = round(Fraction(str(a)) * fps) if frames is None else frames[0]
    fb = min(total, round(Fraction(str(b)) * fps) if frames is None else frames[1])
    if fa >= total:
        raise Problem(f"The teaser starts at {a:g} s, past the end of the master ({seconds(total, fps):.3f} s).")
    if fb <= fa:
        raise Problem(f"The teaser's end ({b:g} s) must come after its start ({a:g} s).")
    fps_s = rate_text(fps)
    n = fb - fa
    dur = Fraction(n) / fps
    fade_in = min(FADE_IN if fades is None else fades[0], float(dur) / 4)
    fade_out = min(FADE_OUT if fades is None else fades[1], float(dur) / 4)
    lead = max(0, fa - int(2 * fps))  # seek to two seconds before; the frames from there are counted exactly
    inputs = ["-i", str(master)]
    offset = Fraction(0)
    if lead > 0:
        offset = (Fraction(lead) - Fraction(1, 2)) / fps  # half a frame early, so frame `lead` is the first kept
        inputs = ["-ss", f"{float(offset):.6f}", "-i", str(master)]
        first_kept = lead
    else:
        first_kept = 0
    sa = round((Fraction(fa) / fps - offset) * RATE)
    sb = sa + samples(n, fps)
    parts = [f"[0:v]trim=start_frame={fa - first_kept}:end_frame={fb - first_kept},setpts=N/({fps_s})/TB[v]",
             f"[0:a]aformat=sample_rates={RATE}:channel_layouts=stereo,atrim=start_sample={sa}:end_sample={sb},"
             f"asetpts=N/SR/TB,afade=t=in:st=0:d={fade_in:.3f},"
             f"afade=t=out:st={float(dur) - fade_out:.3f}:d={fade_out:.3f}[a]"]
    media.ffmpeg(inputs + ["-filter_complex", ";".join(parts), "-map", "[v]", "-map", "[a]"]
                 + media.x264(fps=fps_s) + ["-color_range", "tv"] + media.aac() + ["-ac", "2"]
                 + media.strip_meta() + ["-fflags", "+bitexact", str(tmp)], what="making the teaser")
    return {"file": "out/teaser.mp4", "from": seconds(fa, fps), "to": seconds(fb, fps), "frames": [fa, fb],
            "fades": [r3(fade_in), r3(fade_out)], "asked": [r3(a), r3(b)]}


# ------------------------------------------------------------------ the words on screen in the master

def word_rows(folder: Path, data: dict, rec: dict, fps: Fraction, film_n: int, width: int, height: int) -> tuple:
    """The rows of words the master shows, each as (its first frame, the frame it is gone, the frames it fades out
    over): from the words step's own record, cut/words.json, else laid out again the way the words step lays them out.
    Returns (rows, how): how is "none" when the master carries no words, "drawn" (the record), "laid out" or
    "unknown"."""
    if not rec.get("words"):
        return [], "none"
    from . import words as wm  # noqa: PLC0415 - the words part of the kit
    info = read_json(Path(folder) / "cut" / "words.json", default={})
    info = info if isinstance(info, dict) else {}
    rows, said = info.get("rows"), info.get("words")
    frames = (info.get("frame") or {}).get("frames") if isinstance(info.get("frame"), dict) else None
    fade = max(0, round(wm.FADE_OUT * float(fps)))
    if isinstance(rows, list) and rows and (not frames or frames == film_n):
        last: dict = {}  # the last word to show on each page: a row fades over its last frames before it is gone
        for w in said if isinstance(said, list) else []:
            r = w.get("row") if isinstance(w, dict) else None
            if isinstance(r, int) and 0 <= r < len(rows) and isinstance(w.get("frame"), int):
                page = rows[r].get("page") if isinstance(rows[r], dict) else None
                last[page] = max(last.get(page, -1), w["frame"])
        out = []
        for r in rows:
            if isinstance(r, dict) and _int(r.get("from")) is not None and _int(r.get("until")) is not None:
                a, b = r["from"], r["until"]
                out.append((a, b, max(0, min(fade, b - last.get(r.get("page"), a) - 1))))
        if out:
            return out, "drawn"
    try:
        lay = words_layout(folder, data, width, height)
        plan = lay["plan"]
        return [(min([r["show"]] + [plan["words"][k]["frame"] for k in r["words"]]), r["clear"], r["fade"])
                for r in plan["rows"]], "laid out"
    except Exception:  # noqa: BLE001 - the poster and teaser are still made; the line says the rows are unknown
        return [], "unknown"


def _marks(rows: list, n: int) -> tuple:
    """(up, fading): one byte per frame of the film, 1 where a row of words is on screen, and where one is fading."""
    up, fading = bytearray(n + 1), bytearray(n + 1)
    for a, b, fd in rows:
        a2, b2 = max(0, a), min(n, b)
        if b2 > a2:
            up[a2:b2] = b"\x01" * (b2 - a2)
        c2 = max(a2, b - fd)
        if fd and b2 > c2:
            fading[c2:b2] = b"\x01" * (b2 - c2)
    return up, fading


# ------------------------------------------------------------------ an end card made from the person's words

# Her site's dark band: her navy ground, bone type, its second bone, and the lit brass of its labels (site.css
# --band, --bone, --bone-2 and --brass-lit).
GROUND, INK, INK_2, BRASS = "14151e", "f4eee4", "b5ab9b", "c4956b"
TEXT_CARDS = {"wide": "out/card.png", "tall": "out/card-vertical.png"}
CARD_LINES_MOST, CARD_CHARS_MOST = 6, 240


def card_lines(text: str) -> list:
    """The person's card words as lines: a new line wherever they typed one, or wrote \\n."""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\\n", "\n")
    lines = [" ".join(part.split()) for part in raw.split("\n")]
    lines = [x for x in lines if x]
    if not lines:
        raise Problem('--card-text needs words, such as --card-text "Made by Maya". A new line (or \\n) starts the '
                      "next line, set smaller under the first.")
    if len(lines) > CARD_LINES_MOST:
        raise Problem(f"--card-text has {len(lines)} lines, and an end card holds {CARD_LINES_MOST} at most. Keep the "
                      "card to a name and a line or two, or make your own and give it with --card FILE.")
    if sum(len(x) for x in lines) > CARD_CHARS_MOST:
        raise Problem(f"--card-text runs {sum(len(x) for x in lines)} characters, and an end card holds "
                      f"{CARD_CHARS_MOST} at most so it can be read in its 4 seconds. Shorten it, or make your own card "
                      "and give it with --card FILE.")
    return lines


def _wrap(text: str, face, em: float, room: float) -> list:
    """A line in as few rows as fit the room, the words shared out so the widest row is as narrow as it can be (no
    word left alone on the last row when it can be helped). A word wider than the room gets a row of its own."""
    words = text.split()
    rows, cur = [], []
    for word in words:
        if cur and face.width(" ".join(cur + [word]), em) > room:
            rows.append(" ".join(cur))
            cur = [word]
        else:
            cur.append(word)
    if cur:
        rows.append(" ".join(cur))
    k, n = len(rows), len(words)
    if k < 2:
        return rows
    width = {}  # (i, j) -> the width of words i to j - 1 on one row

    def row_w(i, j):
        if (i, j) not in width:
            width[(i, j)] = face.width(" ".join(words[i:j]), em)
        return width[(i, j)]

    inf = (float("inf"), float("inf"))
    best = [[inf] * (n + 1) for _ in range(k + 1)]
    back = [[0] * (n + 1) for _ in range(k + 1)]
    best[0][0] = (0.0, 0.0)
    for r in range(1, k + 1):
        for j in range(1, n + 1):
            for i in range(j - 1, -1, -1):
                w = row_w(i, j)
                if w > room and j - i > 1:
                    break
                prev = best[r - 1][i]
                if prev == inf:
                    continue
                cand = (max(prev[0], w), prev[1] + w * w)
                if cand < best[r][j]:
                    best[r][j], back[r][j] = cand, i
    if best[k][n] == inf:
        return rows
    out, j = [], n
    for r in range(k, 0, -1):
        i = back[r][j]
        out.append(" ".join(words[i:j]))
        j = i
    return out[::-1]


def card_layout(lines: list, width: int, height: int, lead_face, rest_face) -> dict:
    """Where the card's words sit: the first line large in her site's bone, the others smaller in its second bone
    under a short brass rule, every row centred, and the block centred on its capitals. Long lines wrap; a word too
    long for the frame, or too many rows, makes all the type smaller together."""
    short = min(width, height)
    room = (0.84 if height > width else 0.78) * width
    lead_em, rest_em = 0.085 * short, 0.044 * short
    for _ in range(10):
        lead = _wrap(lines[0], lead_face, lead_em, room)
        rest = [r for x in lines[1:] for r in _wrap(x, rest_face, rest_em, room)]
        widest = max([lead_face.width(r, lead_em) for r in lead] + [rest_face.width(r, rest_em) for r in rest])
        lead_cap = lead_face.cap_height / lead_face.upm * lead_em
        rest_cap = rest_face.cap_height / rest_face.upm * rest_em
        lead_step, rest_step = 1.1 * lead_em, 1.42 * rest_em
        gap = 1.25 * lead_em if rest else 0.0  # from the last large baseline to the first small capital
        tall = lead_cap + (len(lead) - 1) * lead_step + ((gap + rest_cap + (len(rest) - 1) * rest_step) if rest else 0)
        shrink = min(1.0, room / widest if widest else 1.0, 0.72 * height / tall if tall else 1.0)
        if shrink >= 0.999:
            break
        lead_em, rest_em = lead_em * shrink * 0.98, rest_em * shrink * 0.98
    top = (height - tall) / 2
    rows = [{"text": t, "em": lead_em, "face": "lead", "colour": INK, "baseline": top + lead_cap + i * lead_step}
            for i, t in enumerate(lead)]
    rule = None
    if rest:
        last = top + lead_cap + (len(lead) - 1) * lead_step
        thick = max(2, round(0.0042 * short))
        rule_w = even(0.08 * short)
        rule = {"x": (width - rule_w) // 2, "y": round(last + gap / 2 - thick / 2), "w": rule_w, "h": thick}
        rows += [{"text": t, "em": rest_em, "face": "rest", "colour": INK_2,
                  "baseline": last + gap + rest_cap + i * rest_step} for i, t in enumerate(rest)]
    return {"rows": rows, "rule": rule}


def _ass_colour(hexrgb: str) -> str:
    """An RGB colour as ASS writes it: &HBBGGRR&."""
    return "&H" + (hexrgb[4:6] + hexrgb[2:4] + hexrgb[0:2]).upper() + "&"


def _card_ass(lay: dict, width: int, height: int, faces: dict, names: dict) -> str:
    from . import words as wm  # noqa: PLC0415
    head = ["[Script Info]", "; An end card made from the person's words by the SI-01 kit (si01.py deliver --card-text).",
            "ScriptType: v4.00+", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: None",
            f"PlayResX: {width}", f"PlayResY: {height}", "", "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
            "MarginR, MarginV, Encoding"]
    for kind in ("lead", "rest"):
        name, bold = names[kind]
        head.append(f"Style: {kind},{name},40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,{bold},0,0,0,100,100,0,0,1,"
                    "0,0,2,0,0,0,1")
    head += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    events = []
    for row in lay["rows"]:
        face = faces[row["face"]]
        size = face.ass_size(row["em"])
        y = row["baseline"] + face.ass_descent() * size
        events.append(f"Dialogue: 0,0:00:00.00,0:00:10.00,{row['face']},,0,0,0,,{{\\an2\\pos({width / 2:.1f},{y:.1f})"
                      f"\\fs{size:.1f}\\c{_ass_colour(row['colour'])}}}{wm._text(row['text'])}")
    return "\n".join(head + events) + "\n"


def make_text_card(lines: list, width: int, height: int, dest: Path) -> dict:
    """Draw the card's words on her site's navy as a picture of width x height, with the kit's Archivo: with libass
    when this ffmpeg has it, else with drawtext. The file is replaced only when its picture changes, so the same words
    give the same card and a later deliver keeps the master. Returns what was drawn."""
    from . import words as wm  # noqa: PLC0415 - the words part of the kit draws with the same fonts
    have = media.filters()
    fonts = {"lead": wm.font_file("bold"), "rest": wm.font_file("semibold")}
    note = ""
    if all(p.exists() for p in fonts.values()):
        faces = {k: wm.Face(p) for k, p in fonts.items()}
        names = {"lead": wm.FACES["bold"][1:], "rest": wm.FACES["semibold"][1:]}
        fonts_dir = wm.FONTS
    else:
        face = wm._system_face()
        faces, fonts, fonts_dir = {"lead": face, "rest": face}, {"lead": None, "rest": None}, None
        names = {"lead": (wm.FALLBACK_FAMILY, -1), "rest": (wm.FALLBACK_FAMILY, 0)}
        note = f"The kit's fonts folder is missing, so the card is set in the system's {wm.FALLBACK_FAMILY}."
    lay = card_layout(lines, width, height, faces["lead"], faces["rest"])
    dest = Path(os.path.abspath(dest))
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.stem}-new.png")
    work = Path(tempfile.mkdtemp(prefix="si01-card-"))  # ffmpeg runs in here: the fonts and the words by short names
    chain = []
    try:
        if "subtitles" in have:
            media.write_text(work / "card.ass", _card_ass(lay, width, height, faces, names))
            sub = media.fonts_in(work, fonts_dir) if fonts_dir else ""
            chain.append("subtitles=filename=card.ass" + (f":fontsdir={sub}" if sub else ""))
            drawer = "libass"
        elif "drawtext" in have:
            for row in lay["rows"]:
                font = fonts[row["face"]]
                name = media.font_in(work, font) if font else ""
                face_opt = (f"fontfile={wm._value(name)}" if name else f"fontfile={filter_value(font.resolve())}"
                            if font else f"font={wm._value(wm.FALLBACK_FAMILY)}")
                chain.append(f"drawtext={face_opt}:text={wm._value(row['text'])}:expansion=none:"
                             f"fontsize={max(1, round(row['em']))}:fontcolor=0x{row['colour']}:x=(w-text_w)/2:"
                             f"y={row['baseline']:.1f}-ascent")
            drawer = "drawtext"
        else:
            raise Problem(media.no_text("--card-text cannot make a card. Give your own with --card FILE"))
        if lay["rule"] and "drawbox" in have:
            r = lay["rule"]
            chain.append(f"drawbox=x={r['x']}:y={r['y']}:w={r['w']}:h={r['h']}:color=0x{BRASS}:t=fill")
        media.ffmpeg(["-f", "lavfi", "-i", f"color=c=0x{GROUND}:s={width}x{height}:d=1:r=1,format=rgb24",
                      "-vf", ",".join(chain), "-frames:v", "1", "-update", "1"] + media.strip_meta()
                     + ["-fflags", "+bitexact", str(tmp)], what="drawing the end card", cwd=work)
        changed = not (dest.exists() and dest.read_bytes() == tmp.read_bytes())
        if changed:
            replace(tmp, dest)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
        shutil.rmtree(work, ignore_errors=True)
    return {"size": [width, height], "drawer": drawer, "rows": [r["text"] for r in lay["rows"]], "changed": changed,
            "note": note}


# ------------------------------------------------------------------ the vertical's own end card

def _vcard_choice(folder: Path, given: str, rec: dict, card_sha: str, text_tall: Path | None) -> tuple:
    """(the vertical's own card or None, its sha or '', how). how: given, text (made from --card-text), kept,
    changed, dropped (--card-vertical none), other (it was given for another end card), missing or none."""
    prev = rec.get("card_vertical") or {}
    if given and given.strip().lower() == "none":
        return None, "", "dropped"
    if given:
        p = resolve(folder, given)
        if p.suffix.lower() not in media.IMAGE_EXT + media.VIDEO_EXT:
            raise Problem(f"{p.name} is neither a picture nor a video. Give the vertical's end card as a picture "
                          f"({', '.join(media.IMAGE_EXT)}) or a short video ({', '.join(media.VIDEO_EXT)}).")
        return p, file_sha(p), "given"
    if text_tall is not None:
        return text_tall, file_sha(text_tall), "text"
    if prev.get("file"):
        if prev.get("for") != card_sha:
            return None, "", "other"
        p = Path(prev["file"])
        p = p if p.is_absolute() else Path(folder) / p
        if p.exists():
            sha = file_sha(p)
            return p, sha, "kept" if sha == prev.get("sha") else "changed"
        return None, prev.get("sha", ""), "missing"
    return None, "", "none"


# ------------------------------------------------------------------ the poster

POSTER = (1920, 1080)
POSTER_LOOKS = 48  # frames weighed at most for --poster auto


def _poster_chain() -> str:
    """Filters that make a frame of the film the poster: scaled to cover 1920x1080 and centre-cropped, from the
    film's BT.709 at limited range to the full-range BT.601 every JPEG viewer reads."""
    w, h = POSTER
    return (f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd+full_chroma_int:"
            f"in_color_matrix=bt709:in_range=tv:out_color_matrix=bt601:out_range=pc,format=yuvj420p,crop={w}:{h},"
            "setsar=1")


def _seek(path: Path, f: int, fps: Fraction) -> tuple:
    """(ffmpeg inputs, the frame's index after them) for frame f of a file: the input starts half a frame before a
    point two seconds early, so the frames from there are counted exactly, as the teaser does."""
    lead = max(0, f - int(2 * fps))
    if lead > 0:
        offset = (Fraction(lead) - Fraction(1, 2)) / fps
        return ["-ss", f"{float(offset):.6f}", "-i", str(path)], f - lead
    return ["-i", str(path)], f


def _write_poster(inputs: list, before: str, k: int, dest: Path) -> None:
    chain = (before + "," if before else "") + f"trim=start_frame={k}:end_frame={k + 1},setpts=PTS-STARTPTS," \
        + _poster_chain()
    media.ffmpeg(inputs + ["-vf", chain, "-frames:v", "1", "-q:v", "2", "-update", "1"] + media.strip_meta()
                 + ["-fflags", "+bitexact", str(dest)], what="making the poster")


def _plain_frame(folder: Path, rec: dict, f: int, fps: Fraction, width: int, height: int):
    """Where frame f of the film can be read without the words: the plain cut, or the file of a shot fixed in the
    master. Returns (inputs, filters before the frame is taken, its index, where) or None when neither is there as
    the master was made from it."""
    for fx in latest_fixes(rec):
        a, n = fx["shot_frames"]["first"], fx["shot_frames"]["count"]
        if a <= f < a + n:
            src = Path(folder) / fx.get("file", "")
            if not src.is_file():
                return None
            fin, chain = frames_from(src, streams(src)[0] or {}, width, height, fps, n, int(fx.get("enter") or 0))
            return fin, chain, f - a, f"the fix of {fx['shot']} ({fx['file']})"
    cut = Path(folder) / "cut" / "cut.mp4"
    if rec.get("cut_sha") and cut.exists() and file_sha(cut) == rec["cut_sha"]:
        inputs, k = _seek(cut, f, fps)
        return inputs, "", k, "the cut (cut/cut.mp4)"
    return None


def _shot_at(shots: list, f: int) -> str:
    return next((s["id"] for s in shots if s["first"] <= f < s["first"] + s["frames"]), "")


def _looks(master: Path, frames: list, size: tuple = (160, 90)) -> list:
    """Small pictures of the master's frames, as rgb24 bytes, in frame order: one pass through the file."""
    w, h = size
    pick = "+".join(f"eq(n,{f})" for f in frames)
    head = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(master), "-map", "0:v:0", "-vf",
            f"select='{pick}',scale={w}:{h}:flags=area,format=rgb24"]
    tail = ["-f", "rawvideo", "pipe:1"]
    res = None
    for keep in (["-fps_mode", "passthrough"], ["-vsync", "passthrough"]):
        try:
            res = media.run(head + keep + tail, what="looking at the master's frames")
            break
        except Problem as exc:
            if "nrecognized option" not in str(exc):
                raise
    if res is None:
        return []
    one = w * h * 3
    data = res.stdout or b""
    return [data[i * one:(i + 1) * one] for i in range(min(len(frames), len(data) // one))]


def _frame_facts(rgb: bytes, w: int = 160, h: int = 90) -> dict:
    """Light, contrast, detail and colour of a small rgb24 picture: what makes a frame read as a poster."""
    r, g, b = rgb[0::3], rgb[1::3], rgb[2::3]
    ys = [0.2126 * x + 0.7152 * y + 0.0722 * z for x, y, z in zip(r, g, b)]
    n = len(ys) or 1
    mean = sum(ys) / n
    contrast = math.sqrt(sum((v - mean) ** 2 for v in ys) / n)
    edges = 0.0
    for row in range(h):
        line = ys[row * w:(row + 1) * w]
        edges += sum(abs(line[i + 1] - line[i]) for i in range(len(line) - 1))
    for row in range(h - 1):
        a, c = ys[row * w:(row + 1) * w], ys[(row + 1) * w:(row + 2) * w]
        edges += sum(abs(p - q) for p, q in zip(a, c))
    rg = [x - y for x, y in zip(r, g)]
    yb = [0.5 * (x + y) - z for x, y, z in zip(r, g, b)]
    mrg, myb = sum(rg) / n, sum(yb) / n
    srg = math.sqrt(sum((v - mrg) ** 2 for v in rg) / n)
    syb = math.sqrt(sum((v - myb) ** 2 for v in yb) / n)
    return {"light": mean, "contrast": contrast, "detail": edges / n,
            "colour": math.hypot(srg, syb) + 0.3 * math.hypot(mrg, myb)}


def poster_candidates(shots: list, up: bytearray, film_n: int, fps: Fraction) -> list:
    """One frame per shot for --poster auto: the middle of the longest run of frames with no words on screen, away
    from the shot's first and last frames. A film with no shot list gets a frame every two seconds."""
    spans = [(s["first"], min(film_n, s["first"] + s["frames"]), s["id"]) for s in shots if s["first"] < film_n]
    if not spans:
        step = max(1, int(2 * fps))
        spans = [(a, min(film_n, a + step), "") for a in range(0, film_n, step)]
    found = []
    for a, b, sid in spans:
        n = b - a
        edge = min(max(3, n // 6), max(0, (n - 1) // 3))
        lo, hi = a + edge, b - edge
        best, run_a = (0, 0), None
        for f in range(lo, hi + 1):
            clear = f < hi and not up[f]
            if clear and run_a is None:
                run_a = f
            elif not clear and run_a is not None:
                if f - run_a > best[1] - best[0]:
                    best = (run_a, f)
                run_a = None
        if best[1] > best[0]:
            found.append({"frame": (best[0] + best[1] - 1) // 2, "shot": sid, "clear": best[1] - best[0]})
    if len(found) > POSTER_LOOKS:  # evenly through the film
        found = [found[round(i * (len(found) - 1) / (POSTER_LOOKS - 1))] for i in range(POSTER_LOOKS)]
    return found


def poster_rank(candidates: list, looks: list, her_shots: set) -> list:
    """The candidates scored as posters: detail, contrast, colour and a middling light, each against the best of the
    candidates. The frames of the shots she is in come first, best first, then the others; a frame near black or
    white comes last of all."""
    rows = [dict(c, **_frame_facts(rgb)) for c, rgb in zip(candidates, looks) if rgb]
    if not rows:
        return []
    top = {k: max(r[k] for r in rows) or 1.0 for k in ("detail", "contrast", "colour")}
    for r in rows:
        light = r["light"] / 255
        r["usable"] = 0.07 <= light <= 0.93
        r["her"] = r["shot"] in her_shots
        r["score"] = (0.35 * r["detail"] / top["detail"] + 0.25 * r["contrast"] / top["contrast"]
                      + 0.2 * r["colour"] / top["colour"] + 0.2 * max(0.0, 1 - abs(light - 0.42) / 0.42)
                      - (0.0 if r["usable"] else 1.0))
    return sorted(rows, key=lambda r: (not r["usable"], not r["her"], -r["score"], r["frame"]))


def _her_plain(folder: Path, rec: dict, shots: list, her: set, have: set, film_n: int, fps: Fraction) -> list:
    """For --poster auto when no frame of hers is free of words in the master: one frame from the middle of each of
    her shots, ranked from the plain cut (cut/cut.mp4, as the master was made from it), where no words are drawn.
    Shots fixed in the master since are left out: the cut no longer shows them."""
    cut = Path(folder) / "cut" / "cut.mp4"
    if not her or not (rec.get("cut_sha") and cut.exists() and file_sha(cut) == rec["cut_sha"]):
        return []
    fixed = {f["shot"] for f in latest_fixes(rec)}
    cands = []
    for s in shots:
        if s["id"] not in her or s["id"] in have or s["id"] in fixed or s["first"] >= film_n:
            continue
        n = min(film_n, s["first"] + s["frames"]) - s["first"]
        if n > 0:
            cands.append({"frame": s["first"] + n // 2, "shot": s["id"], "clear": 0, "plain": True})
    if not cands:
        return []
    return [r for r in poster_rank(cands, _looks(cut, [c["frame"] for c in cands]), her) if r["usable"]]


def parse_poster(text: str):
    """'auto', or the second of the master the poster is taken from."""
    t = str(text or "").strip().lower()
    if t == "auto":
        return "auto"
    if re.fullmatch(_TIME, t):
        return _seconds(t)
    raise Problem(f"Give the poster as a second of the master, such as --poster 42.5 (or 0:42.5), or --poster auto "
                  f"for a strong frame with no words on screen, not {text!r}.")


def make_poster(folder: Path, data: dict, rec: dict, master: Path, fps: Fraction, asked, rows_how: tuple,
                width: int, height: int, dest: Path) -> dict:
    """out/poster.jpg, 1920x1080: a frame of the master with no words on screen. With a second, that frame (taken
    from the plain cut, or a fixed shot's file, when words are on screen there in the master); with auto, the frame
    that scores best of one per shot."""
    film_n, total = rec["frames"]["film"], rec["frames"]["all"]
    rows, how_rows = rows_how
    up, _fading = _marks(rows, film_n)
    shots = rec.get("shots") or []
    tmp = dest.with_name(".poster-new.jpg")
    out = {"file": "out/poster.jpg", "size": list(POSTER), "asked": asked, "rows": how_rows, "others": []}
    try:
        if asked == "auto":
            cands = poster_candidates(shots, up, film_n, fps)
            her = {s["id"] for s in data.get("shots", []) if film.HER in (s.get("cast") or [])}
            ranked = poster_rank(cands, _looks(master, [c["frame"] for c in cands]), her) if cands else []
            if her and not any(r["her"] and r["usable"] for r in ranked):  # a film about her gets a poster of her
                ranked = _her_plain(folder, rec, shots, her, {r["shot"] for r in ranked}, film_n, fps) + ranked
            if ranked and ranked[0].get("plain"):
                f = ranked[0]["frame"]
                inputs, k = _seek(Path(folder) / "cut" / "cut.mp4", f, fps)
                _write_poster(inputs, "", k, tmp)
                out.update(frame=f, shot=ranked[0]["shot"], source="the cut (cut/cut.mp4)", her=True, plain=True,
                           others=[{"frame": r["frame"], "second": seconds(r["frame"], fps), "shot": r["shot"]}
                                   for r in ranked[1:4]])
            elif ranked:
                f = ranked[0]["frame"]
                inputs, k = _seek(master, f, fps)
                _write_poster(inputs, "", k, tmp)
                out.update(frame=f, shot=ranked[0]["shot"], source="master", her=bool(ranked[0].get("her")),
                           others=[{"frame": r["frame"], "second": seconds(r["frame"], fps), "shot": r["shot"]}
                                   for r in ranked[1:4]])
            else:  # words on screen all through: the plain picture of the longest shot, else the master as it is
                longest = max(shots, key=lambda s: s["frames"]) if shots else {"first": 0, "frames": film_n, "id": ""}
                f = longest["first"] + longest["frames"] // 2
                plain = _plain_frame(folder, rec, f, fps, width, height)
                if plain:
                    _write_poster(plain[0], plain[1], plain[2], tmp)
                    out.update(frame=f, shot=longest["id"], source=plain[3])
                else:
                    inputs, k = _seek(master, f, fps)
                    _write_poster(inputs, "", k, tmp)
                    out.update(frame=f, shot=longest["id"], source="master", words=True)
        else:
            f = round(Fraction(str(asked)) * fps)
            if f >= total:
                raise Problem(f"The poster's second, {asked:g} s, is past the end of the master "
                              f"({seconds(total, fps):.3f} s).")
            out.update(frame=f, shot=_shot_at(shots, f))
            if f < film_n and up[f]:
                plain = _plain_frame(folder, rec, f, fps, width, height)
                if plain:
                    _write_poster(plain[0], plain[1], plain[2], tmp)
                    out["source"] = plain[3]
                else:  # the nearest frame of the master with no words up, in the same shot first
                    s = next((x for x in shots if x["first"] <= f < x["first"] + x["frames"]), None)
                    near = [g for g in range(film_n) if not up[g]]
                    inside = [g for g in near if s and s["first"] <= g < s["first"] + s["frames"]]
                    pool = inside or near
                    if pool:
                        g = min(pool, key=lambda x: (abs(x - f), x))
                        out.update(frame=g, shot=_shot_at(shots, g), moved_from=f)
                    else:
                        out["words"] = True
                    inputs, k = _seek(master, out["frame"], fps)
                    _write_poster(inputs, "", k, tmp)
                    out["source"] = "master"
            else:
                inputs, k = _seek(master, f, fps)
                _write_poster(inputs, "", k, tmp)
                out["source"] = "master"
        video, _a, _f = streams(tmp)
        if not video or (int(video.get("width") or 0), int(video.get("height") or 0)) != POSTER:
            raise Problem("The poster did not come out at 1920x1080. Nothing was replaced.")
        replace(tmp, dest)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    out["second"] = seconds(out["frame"], fps)
    out["sha"] = file_sha(dest)
    out["master_sha"] = rec.get("master_sha", "")
    return out


# ------------------------------------------------------------------ the teaser around the hook

TEASER_SPAN = (10.0, 15.0)        # seconds a teaser made with --teaser auto lasts
LEAD_IN = (0.3, 4.0, 1.0)         # it starts this far before the hook: at least, at most, best
LOUD_RATE = 4000                  # samples a second the loudness is read at


def _norm_line(text: str) -> str:
    t = str(text or "").lower().replace("’", "'")
    return " ".join(re.sub(r"[^\w' ]+", " ", t).split())


def song_lines(song_map: dict) -> list:
    """The song's sung lines with their times: each map line from its first word's start to its last word's end
    (else the line's own times), or, in a map with no lines, the words grouped where the singer pauses."""
    words = [w for w in song_map.get("words") or [] if isinstance(w, dict) and _number(w.get("start")) is not None]
    by_line: dict = {}
    for w in words:
        if isinstance(w.get("line"), int) and not isinstance(w.get("line"), bool):
            s = _number(w["start"])
            e = _number(w.get("end"))
            by_line.setdefault(w["line"], []).append((s, max(s, e if e is not None else s)))
    out = []
    for i, ln in enumerate(song_map.get("lines") or []):
        if not isinstance(ln, dict) or not str(ln.get("text") or "").strip():
            continue
        ws = sorted(by_line.get(i, []))
        start = ws[0][0] if ws else _number(ln.get("start"))
        end = max(e for _, e in ws) if ws else _number(ln.get("end"))
        if start is None or end is None or end <= start:
            continue
        out.append({"text": " ".join(str(ln["text"]).split()), "norm": _norm_line(ln["text"]), "start": start,
                    "end": end})
    if out or not words:
        return out
    group: list = []
    for w in sorted(words, key=lambda x: _number(x["start"])):
        s = _number(w["start"])
        e = max(s, _number(w.get("end")) or s)
        if group and s - group[-1][1] >= 0.8:
            text = " ".join(x[2] for x in group)
            out.append({"text": text, "norm": _norm_line(text), "start": group[0][0], "end": group[-1][1]})
            group = []
        group.append((s, e, str(w.get("w") or "").strip()))
    if group:
        text = " ".join(x[2] for x in group)
        out.append({"text": text, "norm": _norm_line(text), "start": group[0][0], "end": group[-1][1]})
    return out


def loudness_curve(path: Path, fps: Fraction, n: int) -> list:
    """The level of a sound, one mean square per frame of the film for n frames (0 where it has ended)."""
    pcm = media.pcm(path, rate=LOUD_RATE)
    out = []
    for f in range(n):
        a = int(f * LOUD_RATE / fps)
        b = int((f + 1) * LOUD_RATE / fps)
        part = pcm[a:b]
        out.append(sum(x * x for x in part) / len(part) if part else 0.0)
    return out


def find_hook(lines: list, level) -> dict | None:
    """The hook: the line sung most often (two times or more; of equal counts, the longer line), at the loudest time it
    is sung. With no line sung twice, the loudest sung line. level(a, b) is the sound's mean level from a to b s."""
    counts = Counter(x["norm"] for x in lines if x["norm"])
    if counts:
        first = {}
        for x in lines:
            first.setdefault(x["norm"], x["start"])
        norm = max(counts, key=lambda k: (counts[k], len(k.split()), -first[k]))
        if counts[norm] >= 2:
            sung = [x for x in lines if x["norm"] == norm]
            pick = max(sung, key=lambda x: (level(x["start"], x["end"]), -x["start"]))
            return {"how": "hook", "text": pick["text"], "times": counts[norm], "start": pick["start"], "end": pick["end"]}
    if lines:
        pick = max(lines, key=lambda x: (level(x["start"], x["end"]), -x["start"]))
        return {"how": "loudest", "text": pick["text"], "times": 1, "start": pick["start"], "end": pick["end"]}
    return None


def teaser_marks(n: int, fps: Fraction, rows: list, spans: list, cuts, beats, downbeats, lines=()) -> dict:
    """What the teaser's ends are judged on, one entry per frame boundary 0 to n: a row of words on screen or fading
    out there; where a page of words first shows (the page before it is gone there); the time inside a sung word, or
    inside a sung line; just after a line ends; a word starting inside the 0.25 s fade in that follows; a word inside
    the 0.5 s fade out before it; a cut between shots; a beat or a bar's first beat. spans are the sung words and
    lines the sung lines, each (start s, end s)."""
    up, fading = _marks(rows, n)
    inside, hit_in, hit_out = bytearray(n + 1), bytearray(n + 1), bytearray(n + 1)
    mid_line, after_line, other_up = bytearray(n + 1), bytearray(n + 1), bytearray(n + 1)
    f_fps = float(fps)

    def mark(arr, lo_t, hi_t):  # every boundary f with lo_t < f / fps < hi_t
        lo = max(0, math.floor(lo_t * f_fps + 1e-9) + 1)
        hi = min(n, math.ceil(hi_t * f_fps - 1e-9) - 1)
        if hi >= lo:
            arr[lo:hi + 1] = b"\x01" * (hi - lo + 1)

    for s, e in spans:
        if e > s:
            mark(inside, s, e)
        mark(hit_in, s - FADE_IN, s)
        mark(hit_out, s, e + FADE_OUT)
    starts = sorted(s for s, _ in spans)
    for ls, le in lines:
        if le > ls:
            mark(mid_line, ls, le)
        nxt = next((s for s in starts if s > le + 1e-6), le + 0.7)
        mark(after_line, le - 1e-6, min(le + 0.7, nxt) + 1e-6)
    for a, b, _fd in rows:  # a row that was up before the frame and still is: the frame does not begin a page
        if b > a + 1:
            other_up[max(0, a + 1):min(n, b)] = b"\x01" * (min(n, b) - max(0, a + 1))
    line_begins = {max(0, math.ceil(ls * f_fps - 1e-9)) for ls, _le in lines}  # each line's first word's frame
    page_start = bytearray(n + 1)  # a new page of words shows with a line's first word, the page before it gone
    for a, _b, _fd in rows:
        if 0 <= a <= n and not other_up[a] and a in line_begins:
            page_start[a] = 1
    to_frames = lambda times: {round(Fraction(str(t)) * fps) for t in times if _number(t) is not None}  # noqa: E731
    return {"n": n, "up": up, "fading": fading, "inside": inside, "hit_in": hit_in, "hit_out": hit_out,
            "page_start": page_start, "mid_line": mid_line, "after_line": after_line,
            "cuts": set(cuts) | {0, n}, "beats": to_frames(beats), "downbeats": to_frames(downbeats)}


def teaser_window(fps: Fraction, hook: tuple, marks: dict) -> dict:
    """The teaser's first frame and end frame around hook = (start s, end s): 10 to 15 s long, the whole hook inside
    it. It never starts on a row of words that is fading out, nor inside a sung word except on the frame a new page of
    words first shows (a cut on the line: its first word, begun less than a frame before, appears with its sound), and
    it never ends inside a word. Of those, the best start is clear of words (else a cut on a line, else a row already
    up, never mid-line if it can help it), 0 to 4 s before the hook (1 s is best), on a cut between shots or a bar's
    first beat; the best end comes just after a line ends, on a cut or a beat, its fade clear of words, and longer."""
    n = marks["n"]
    lo_n, hi_n = round(TEASER_SPAN[0] * fps), round(TEASER_SPAN[1] * fps)
    if n <= lo_n:
        return {"frames": (0, n), "whole": True, "score": 0.0, "start_kind": "clear", "end_kind": "end"}
    hs, he = hook
    least, most, best_lead = LEAD_IN

    def start_kind(f):
        if marks["fading"][f]:
            return ""
        if marks["page_start"][f]:
            return "line"
        if marks["inside"][f]:
            return ""
        return "up" if marks["up"][f] else "clear"

    def start_score(f, kind):
        s = {"clear": 3.0, "line": 2.5, "up": -2.0}[kind] - (1.0 if kind != "line" and marks["mid_line"][f] else 0.0)
        s += 2.0 * (f in marks["cuts"]) + (1.0 if f in marks["downbeats"] else 0.5 if f in marks["beats"] else 0.0)
        s -= 0.5 * marks["hit_in"][f] if kind == "clear" else 0.0
        lead = float(hs - f / fps)
        return s - (0.5 * abs(lead - best_lead) if lead <= most else 0.5 * (most - best_lead) + (lead - most))

    def end_score(f, g):
        e = 2.0 * (g in marks["cuts"]) + (1.0 if g in marks["downbeats"] else 0.5 if g in marks["beats"] else 0.0)
        e += 1.5 * marks["after_line"][g] - 1.5 * marks["mid_line"][g] - 0.5 * marks["hit_out"][g]
        return e + 0.15 * (float((g - f) / fps) - TEASER_SPAN[0])

    def search(starts, strict):
        best = None
        hook_end = min(n, math.ceil(he * float(fps) - 1e-9))
        for f in starts:
            if f < 0 or f + lo_n > n:
                continue
            kind = start_kind(f)
            if strict and not kind:
                continue
            sf = start_score(f, kind or "up")
            for g in range(f + lo_n, min(n, f + hi_n) + 1):
                if strict and marks["inside"][g]:
                    continue
                if g < hook_end and hook_end - f <= hi_n:
                    continue  # the whole hook goes in when it can
                score = sf + end_score(f, g)
                if best is None or score > best[0]:
                    best = (score, f, g, kind)
        return best

    def frames_between(a_t, b_t):
        return range(max(0, math.floor(a_t * float(fps))), max(0, math.floor(b_t * float(fps))) + 1)

    # up to 6 s before the hook (past 4 s a start scores lower); a cut on the hook's own line may start on it
    starts = [0] if hs < least else list(frames_between(hs - most - 2.0, hs - least))
    starts += [f for f in frames_between(hs - least, hs + 0.1) if marks["page_start"][f]]
    fit = [f for f in starts if f + lo_n <= n]
    if not fit:  # the hook comes too late for 10 s after it: the last 10 to 15 s of the film
        fit = list(range(max(0, n - hi_n), n - lo_n + 1))
    found = search(fit, True)
    relaxed = ""
    if found is None:
        found = search(list(frames_between(max(0.0, hs - 3 * most), hs)), True)
    if found is None:
        found = search(fit, False)
        relaxed = "no start and end in reach are clear of the words, so it may cut a word or start on a fading row"
    score, f, g, kind = found
    end_kind = "line" if marks["after_line"][g] else "end" if g == n else "cut" if g in marks["cuts"] else "between"
    return {"frames": (f, g), "score": round(score, 3), "relaxed": relaxed, "start_kind": kind or "up",
            "end_kind": end_kind, "start_on_cut": f in marks["cuts"], "end_on_cut": g in marks["cuts"],
            "words_up": bool(marks["up"][f]) and kind != "line", "fading": bool(marks["fading"][f]),
            "start_inside": bool(marks["inside"][f]), "end_inside": bool(marks["inside"][g])}


def teaser_fades(f: int, g: int, fps: Fraction, spans: list) -> tuple:
    """(fade in, fade out) for a teaser from frame f to frame g: 0.25 s and 0.5 s, each made shorter where a sung word
    would be dimmed by it (never under 20 ms in or 50 ms out, so the sound never clicks)."""
    t0, t1 = float(f / fps), float(g / fps)
    first = min((s for s, _e in spans if s >= t0 - 1 / float(fps)), default=None)
    fade_in = FADE_IN if first is None or first - t0 >= FADE_IN else max(0.02, first - t0)
    last = max((e for _s, e in spans if t0 < e <= t1 + 1e-9), default=None)
    fade_out = FADE_OUT if last is None or t1 - last >= FADE_OUT else max(0.05, t1 - last)
    return round(fade_in, 3), round(fade_out, 3)


def auto_teaser(folder: Path, data: dict, rec: dict, master: Path, fps: Fraction, rows: list) -> dict:
    """Pick the teaser for --teaser auto: the hook (the most repeated sung line, at its loudest), else the loudest
    sung line, else the loudest stretch, and a 10 to 15 s window around it (teaser_window)."""
    film_n = rec["frames"]["film"]
    map_path = Path(folder) / ((data.get("song") or {}).get("map") or "song/map.json")
    song_map = read_json(map_path, default={}) if map_path.exists() else {}
    song_map = song_map if isinstance(song_map, dict) else {}
    from . import song as sm  # noqa: PLC0415 - the song part of the kit finds the vocal stem
    stem = sm.stem_file(folder, "vocals")
    heard = stem if stem is not None else master
    curve = loudness_curve(heard, fps, film_n)

    def level(a: float, b: float) -> float:
        fa, fb = max(0, int(a * float(fps))), min(film_n, max(int(a * float(fps)) + 1, math.ceil(b * float(fps))))
        part = curve[fa:fb]
        return sum(part) / len(part) if part else 0.0

    lines = song_lines(song_map)
    hook = find_hook(lines, level)
    if hook is None:  # no words in the map: the loudest two seconds
        k = max(1, int(2 * fps))
        sums = [sum(curve[i:i + k]) for i in range(0, max(1, film_n - k), max(1, k // 4))]
        at = sums.index(max(sums)) * max(1, k // 4) if sums else 0
        hook = {"how": "loudest stretch", "text": "", "times": 0, "start": at / float(fps), "end": (at + k) / float(fps)}
    spans = []  # every sung word, from its start to its end, in seconds of the film
    for w in song_map.get("words") or []:
        if isinstance(w, dict) and _number(w.get("start")) is not None:
            s, e = _number(w["start"]), _number(w.get("end"))
            spans.append((s, max(s, e if e is not None else s)))
    spans.sort()
    shots = rec.get("shots") or []
    cuts = [s["first"] for s in shots if 0 < s["first"] < film_n] + [g for g in rec.get("gaps") or [] if 0 < g < film_n]
    marks = teaser_marks(film_n, fps, rows, spans, cuts, song_map.get("beats") or [], song_map.get("downbeats") or [],
                         [(x["start"], x["end"]) for x in lines])
    win = teaser_window(fps, (hook["start"], hook["end"]), marks)
    f, g = win["frames"]
    line_at = next((x["text"] for x in lines if abs(x["start"] - float(f / fps)) <= 1.5 / float(fps)), "")
    win.update(hook=hook, heard=film.rel(folder, heard), shot=_shot_at(shots, f), line=line_at,
               fades=teaser_fades(f, g, fps, spans))
    return win


# ------------------------------------------------------------------ what deliver says about them

def _teaser_line(auto: dict, fps: Fraction, fa: int, fb: int) -> str:
    hook = auto.get("hook") or {}
    span = f"{seconds(fa, fps):.3f} s to {seconds(fb, fps):.3f} s of the master ({fb - fa} frames, {float((fb - fa) / fps):.1f} s)"
    if auto.get("whole"):
        return f"Made out/teaser.mp4 from the whole film, which is shorter than {TEASER_SPAN[0]:g} s: {span}"
    heard = "the vocal stem" if "stems/" in str(auto.get("heard") or "") else "the master's sound"
    if hook.get("how") == "hook":
        what = (f"around the hook, \"{hook['text']}\", sung {hook['times']} times; this is its loudest time in "
                f"{heard}, at {hook['start']:.1f} s")
    elif hook.get("how") == "loudest":
        what = f"around the loudest sung line in {heard}, \"{hook['text']}\" at {hook['start']:.1f} s (no line is sung twice)"
    else:
        what = f"around the loudest stretch of {heard}, at {hook.get('start', 0):.1f} s (the song map has no words)"
    kind, shot = auto.get("start_kind"), auto.get("shot") or ""
    where = (f" on the cut into {shot}" if auto.get("start_on_cut") and shot else f" in {shot}" if shot else "")
    if kind == "line":
        if auto.get("line") and auto["line"] == hook.get("text") and hook.get("how") == "hook":
            first = f"It starts{where} as the hook begins, its words fresh on screen"
        elif auto.get("line"):
            first = f"It starts{where} as the line \"{auto['line']}\" begins, its words fresh on screen"
        else:
            first = f"It starts{where} as a line begins, its words fresh on screen"
    elif kind == "clear":
        first = f"It starts{where} with no words on screen"
    else:
        first = f"It starts{where} with a row of words already up and none fading (the singing runs on with no gap)"
    end = {"line": "ends just after a line", "cut": "ends on a cut", "end": "ends where the film does"}.get(
        auto.get("end_kind"), "ends between words")
    said = f"Made out/teaser.mp4 {what}: {span}. {first}, and {end}"
    if auto.get("relaxed"):
        said += f". Look at it: {auto['relaxed']}"
    if auto.get("rows") == "unknown":
        said += ". The rows of words could not be read, so its start was chosen from the sung word times alone"
    return said


def _poster_line(poster: dict, width: int, height: int) -> str:
    at = f"{poster['second']:.3f} s (frame {poster['frame']}" + (f", in {poster['shot']})" if poster.get("shot") else ")")
    if poster.get("asked") == "auto" and poster.get("plain"):
        said = (f"Made out/poster.jpg ({POSTER[0]}x{POSTER[1]}) from {at}, a shot she is in: words are on screen all "
                f"through her shots in the master, so the picture is taken from {poster['source']} without them. Of "
                "one frame in each of her shots, it has the most detail, contrast and colour at a good light.")
        if poster.get("others"):
            said += " Others close behind: " + _join([f"{o['second']:.3f} s" + (f" ({o['shot']})" if o["shot"] else "")
                                                     for o in poster["others"]]) + "; choose one with --poster SECONDS."
    elif poster.get("asked") == "auto":
        said = f"Made out/poster.jpg ({POSTER[0]}x{POSTER[1]}) from {at}: of one frame per shot with no words on screen, " \
               + ("the shots she is in first, " if poster.get("her") else "") \
               + "it has the most detail, contrast and colour at a good light."
        if poster.get("others"):
            said += " Others close behind: " + _join([f"{o['second']:.3f} s" + (f" ({o['shot']})" if o["shot"] else "")
                                                     for o in poster["others"]]) + "; choose one with --poster SECONDS."
        if poster.get("source") != "master":
            said += f" Words are on screen through every shot, so it is taken from {poster['source']} without them."
    else:
        said = f"Made out/poster.jpg ({POSTER[0]}x{POSTER[1]}) from {at}."
        if poster.get("moved_from") is not None:
            said += (f" Words are on screen at frame {poster['moved_from']} in the master, and the cut has changed since "
                     "it was made, so the poster is the nearest frame with none.")
        elif poster.get("source") not in (None, "master"):
            said += f" Words are on screen there in the master, so the picture is taken from {poster['source']} without them."
    if poster.get("words"):
        said += " Words are on screen in every frame the kit could use, so the poster shows them."
    if abs(width / height - POSTER[0] / POSTER[1]) > 0.01:
        said += f" The film's frame is {width}x{height}, so the poster is its middle, scaled to cover {POSTER[0]}x{POSTER[1]}."
    return said + " Look at it before you post."


def _vcard_line(folder: Path, rec: dict, vcard, how: str, card_n: int, fps: Fraction, made: bool) -> str:
    if how == "other" and not card_n:  # the card it was given for is dropped, and no other took its place
        return "The master has no end card now, so your vertical card, given for the earlier one, is not used."
    if how == "other":
        return ("Your vertical card was given for your earlier end card, so the vertical fits this one whole. Give "
                "--card-vertical FILE to give the vertical its own again.")
    if how == "missing":
        return "Your vertical card is gone, so the vertical fits the master's end card whole."
    if how == "unused":
        return "The master has no end card, so your vertical card is not used."
    if vcard is None or not made or how in ("dropped", "none"):
        return "The vertical fits the master's end card whole (--card-vertical none)." if how == "dropped" and made else ""
    name = film.rel(folder, vcard)
    if how == "text" or (rec.get("card_vertical") or {}).get("made") == "from your words":
        return f"The vertical ends on {name}, your words set for the tall frame."
    own, still = card_length(vcard, fps)
    said = f"The vertical ends on your vertical card, {name}" + (", the one you gave before" if how == "kept" else "")
    if still:
        return said + f", held {float(card_n / fps):.1f} s like the master's card."
    _v, audio, _f = streams(vcard)
    if own > card_n:
        said += f": it runs {float(own / fps):.1f} s, so it is cut at the master card's {float(card_n / fps):.1f} s"
    elif own < card_n:
        said += f": it runs {float(own / fps):.1f} s and holds its last frame to the master card's {float(card_n / fps):.1f} s"
    return said + (". The vertical carries the master card's sound under it, so both files sound the same."
                   if audio else ".")


# ------------------------------------------------------------------ the post text

def _story_line(folder: Path) -> str:
    story = Path(folder) / "story.md"
    if not story.exists():
        return ""
    for line in read_text(story).splitlines():  # as the person's editor saved it
        line = line.strip()
        if not line or line.startswith(("#", "---", "<!--", "|")):
            continue
        line = re.sub(r"^([-*+]|\d+[.)])\s+", "", line)
        line = re.sub(r"[*_`]", "", line).strip()
        if line:
            return line
    return ""


def _tool_names() -> dict:
    """Tool ids to the names their makers use, from the kit's tool list when it is there."""
    try:
        from . import tools  # noqa: PLC0415 - optional part of the kit
        catalog = tools.load()
    except Exception:  # noqa: BLE001 - the post text works without it
        catalog = None
        for p in (film.SKILL_DIR / "data" / "tools.json", film.SKILL_DIR.parent / "catalog" / "tools.json"):
            if p.exists():
                try:
                    catalog = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    catalog = None
                break
    names = {}
    if isinstance(catalog, dict):
        rows = catalog.get("tools", catalog)
        rows = [dict(v, id=k) for k, v in rows.items() if isinstance(v, dict)] if isinstance(rows, dict) else rows
    else:
        rows = catalog if isinstance(catalog, list) else []
    for row in rows or []:
        if isinstance(row, dict) and row.get("id") and row.get("name"):
            names[str(row["id"])] = str(row["name"])
    return names


def _plain_name(ident: str) -> str:
    upper = {"gpt", "sfx", "tts", "cpu", "h3", "mj"}
    return " ".join(w.upper() if w in upper else (w[:1].upper() + w[1:]) for w in ident.replace("_", "-").split("-"))


def _tool_of(folder: Path, rel: str, names: dict) -> str:
    """The tool that made a file of the film, from the record make writes beside each file it saves (ID-N.json:
    the order, the tool, the route), or '' when the file came from anywhere else."""
    if not rel:
        return ""
    p = Path(rel) if Path(rel).is_absolute() else Path(folder) / rel
    side = p.with_suffix(".json")
    if side == p or not side.is_file():
        return ""
    try:
        made = read_json(side, default={})
    except Problem:
        return ""
    tool = str(made.get("tool") or "") if isinstance(made, dict) and made.get("order") else ""
    return (names.get(tool) or _plain_name(tool)) if tool else ""


SONG_EXT = (".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".aac")


def made_with(folder: Path, data: dict, rec: dict) -> tuple:
    """What the cut and the master actually use that a tool made, by kind ("pictures", "moving shots", "voices",
    "sound effects", "song"; each a list of tool names), and the shots whose picture came from a file the kit did not
    make (picked from outside, so the kit cannot say what made it). From cut/cut.json's shots with each fix of the
    master put in, every file traced to the order that made it; a still cut or taken from another file (its "source")
    is traced to that file; a take that starts on a still counts that still's tool for the pictures too."""
    names = _tool_names()
    listing = read_json(Path(folder) / "cut" / "cut.json", default={})
    rows = [r for r in (listing.get("shots") if isinstance(listing, dict) else None) or [] if isinstance(r, dict)]
    by_id = {s.get("id"): s for s in data.get("shots") or [] if isinstance(s, dict)}
    fixed = {f["shot"]: f for f in latest_fixes(rec or {})}
    found = {k: [] for k in ("pictures", "moving shots", "voices", "sound effects", "song")}
    unknown = {"pictures": [], "moving shots": []}

    def add(kind: str, name: str) -> None:
        if name and name not in found[kind]:
            found[kind].append(name)

    used = set()
    for row in rows:
        sid, use, src = row.get("id"), row.get("use"), str(row.get("source") or "")
        if sid in fixed:  # the master holds the fix, not the cut's file
            src = str(fixed[sid].get("file") or src)
            use = "take" if Path(src).suffix.lower() in media.VIDEO_EXT else "still"
        if use in ("card", "gap") or not src:
            continue
        used.add(sid)
        shot = by_id.get(sid) or {}
        kind = "moving shots" if use == "take" else "pictures"
        tool = _tool_of(folder, src, names)
        source = shot.get("source") if isinstance(shot.get("source"), dict) else {}
        if not tool and source.get("file") and shot.get("still") == src:
            tool = _tool_of(folder, str(source["file"]), names)
        if tool:
            add(kind, tool)
        elif sid not in unknown[kind]:
            unknown[kind].append(sid)
        if use == "take" and shot.get("still"):  # the picture the take starts on
            add("pictures", _tool_of(folder, str(shot["still"]), names))
    for line in data.get("lines") or []:
        if isinstance(line, dict) and line.get("file") and line.get("shot") in used:
            add("voices", _tool_of(folder, str(line["file"]), names))
    for cue in (rec or {}).get("cues") or []:
        if isinstance(cue, dict) and cue.get("file"):
            add("sound effects", _tool_of(folder, str(cue["file"]), names))
    song = next((p for p in sorted((Path(folder) / "song").glob("source.*")) if p.suffix.lower() in SONG_EXT), None)
    made_dir = Path(folder) / "song" / "made"
    if song is not None and made_dir.is_dir():
        sha = file_sha(song)
        for p in sorted(made_dir.iterdir()):
            if p.suffix.lower() in SONG_EXT and not p.name.startswith(".") and file_sha(p) == sha:
                add("song", _tool_of(folder, film.rel(folder, p), names))
    return {k: v for k, v in found.items() if v}, {k: v for k, v in unknown.items() if v}


def _join(items: list) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def generated_line(made: dict, unknown: dict) -> str:
    """The sentence a viewer reads about what in the video was generated, and with what: The pictures in this video
    were generated with GPT Image 2.6, and the moving shots with Seedance 2.5. Only what the cut uses is named; when
    some pictures came from files the kit did not make, it says some of them; when none can be traced, a bracket asks
    the person to name the tool."""
    parts = []
    for kind in ("pictures", "moving shots", "voices", "sound effects", "song"):
        if made.get(kind):
            parts.append((kind, _join(made[kind])))
        elif unknown.get(kind):
            parts.append((kind, "[the tool you made them with]"))
    if not parts:
        return ""
    kind, tools = parts[0]
    some = "Some of the " if made.get(kind) and unknown.get(kind) else "The "
    head = f"{some}{kind} in this video {'was' if kind == 'song' else 'were'} generated with {tools}"
    rest = [f"{'some of ' if made.get(k) and unknown.get(k) else ''}the {k} with {v}" for k, v in parts[1:]]
    if not rest:
        return head + "."
    return head + ", " + (", ".join(rest[:-1]) + ", and " if len(rest) > 1 else "and ") + rest[-1] + "."


def _site(path: str) -> str:
    """The public address of a site path, from the kit's own data through si01.py beside this package; '' when the
    kit cannot say."""
    try:
        import si01  # noqa: PLC0415 - the scripts folder holds si01.py beside si01kit
    except ImportError:
        scripts = str(Path(__file__).resolve().parents[1])
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        try:
            import si01  # noqa: PLC0415
        except ImportError:
            return ""
    try:
        return si01.site_url(path)
    except (SystemExit, KeyError, OSError, ValueError):
        return ""


def kit_line() -> str:
    """The post's last line: the AI agent the film was built with, when the kit can tell (the agent running this
    command, else the one named with have --agent), and where the kit is, so the next person can make one too. A
    request, never a rule: the person keeps it or deletes it like any line of the draft."""
    from . import profile  # noqa: PLC0415
    try:
        saved = profile.load()
    except Problem:
        saved = {}
    name = profile.agent_name(saved if isinstance(saved, dict) else {})
    url = _site("/kit/")
    who = f"{name} and " if name else ""
    return f"Made with {who}the SI-01 kit by AgenC" + (f": {url}" if url else ".")


def post_draft(folder: Path, data: dict, rec: dict | None = None) -> str:
    """out/post.txt, a draft for viewers: the title, the story's first line, what in the video was generated, and the
    line naming the AI it was built with and the kit."""
    lines = [data.get("title") or Path(folder).name, ""]
    story = _story_line(folder)
    if story:
        lines += [story, ""]
    said = generated_line(*made_with(folder, data, read_record(folder) if rec is None else rec))
    if said:
        lines += [said, ""]
    lines.append(kit_line())
    return "\n".join(lines).rstrip("\n") + "\n"


# ------------------------------------------------------------------ deliver

def cmd_deliver(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    out_dir = folder / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    rec = read_record(folder)
    src, has_words = words_source(folder)
    src_video, src_audio, _fmt = streams(src)
    if not src_video:
        raise Problem(f"{film.rel(folder, src)} has no picture in it. Make the cut again with: si01.py cut --film {arg(folder)}")
    if not src_audio:
        raise Problem(f"{film.rel(folder, src)} has no sound. A music video is delivered with its song: make the cut "
                      f"again with: si01.py cut --film {arg(folder)}")
    fps = rate(src_video)
    frame = data.get("frame") or {}
    want_w, want_h, _given, exact, _rate = frame_spec(data)  # read as the cut reads it: a Problem for one it cannot
    want_fps = exact if frame.get("fps") else Fraction(0)
    if not fps or (want_fps and abs(float(fps - want_fps)) > 0.01):
        raise Problem(f"{film.rel(folder, src)} runs at {float(fps):.3f} fps but the film is set to {frame.get('fps')} fps. "
                      f"Make the cut again with: si01.py cut --film {arg(folder)}")
    width, height = int(src_video.get("width") or 0), int(src_video.get("height") or 0)
    if frame.get("width") and (width, height) != (want_w, want_h):
        raise Problem(f"{film.rel(folder, src)} is {width}x{height} but the film's frame is "
                      f"{want_w}x{want_h}. Make the cut again with: si01.py cut --film {arg(folder)}")
    film_n = frame_count(src, src_video)
    shots, gaps, shots_from = shot_map(folder, data, fps, film_n)
    shots = [s for s in shots if s["first"] < film_n]
    gaps = [g for g in gaps if 0 < g < film_n]
    heard = samples(film_n, fps)  # the film's sound, in samples at 48 kHz
    cues, cue_notes = cue_plan(folder, data, heard)
    # what was asked, read before anything is made, so a mistake wastes no time
    card_arg = str(getattr(args, "card", "") or "").strip()
    card_text = str(getattr(args, "card_text", "") or "")
    vcard_arg = str(getattr(args, "card_vertical", "") or "").strip()
    teaser_arg = str(getattr(args, "teaser", "") or "").strip()
    teaser_auto = teaser_arg.lower() == "auto"
    teaser_ab = parse_teaser(teaser_arg) if teaser_arg and not teaser_auto else None
    poster_arg = str(getattr(args, "poster", "") or "").strip()
    poster_ask = parse_poster(poster_arg) if poster_arg else None
    lines_asked = card_lines(card_text) if card_text.strip() else None
    if lines_asked and card_arg:
        raise Problem("Give your end card one way: --card FILE (your own picture or video), or --card-text TEXT (a card "
                      "made from your words), not both." + (" --card none drops the card." if
                                                            card_arg.lower() == "none" else ""))
    if vcard_arg and vcard_arg.lower() != "none" and card_arg.lower() == "none":
        raise Problem("--card-vertical is the vertical's own version of your end card, and --card none drops the end "
                      "card. Give one or the other.")
    made_cards = {}
    if lines_asked:  # the card from the person's words, in both shapes
        made_cards["wide"] = make_text_card(lines_asked, width, height, folder / TEXT_CARDS["wide"])
        made_cards["tall"] = make_text_card(lines_asked, VERTICAL[0], VERTICAL[1], folder / TEXT_CARDS["tall"])
        card_arg = TEXT_CARDS["wide"]
    card, card_sha, card_how = _card_choice(folder, card_arg, rec)
    vcard, vcard_sha, vcard_how = _vcard_choice(folder, vcard_arg, rec, card_sha if card is not None else "",
                                                folder / TEXT_CARDS["tall"] if lines_asked else None)
    if vcard_how == "given" and card is None:
        raise Problem("--card-vertical gives the vertical its own version of your end card, and the master has none. "
                      "Give the master's card too, with --card FILE or --card-text TEXT.")
    want_vertical = bool(getattr(args, "vertical", False)) or vcard_how == "given"
    master = out_dir / "master.mp4"
    src_sha = file_sha(src)
    notes, cue_said = [], []
    files = [folder / TEXT_CARDS[k] for k, v in made_cards.items() if v["changed"]]
    earlier = [k for k, name in OUT_FILES.items() if (folder / name).exists()]
    reuse = bool(master.exists() and rec.get("source") == film.rel(folder, src) and rec.get("source_sha") == src_sha
                 and card_sha == (rec.get("card") or {}).get("sha", "")
                 and _cue_key(cues) == _cue_key(rec.get("cues"))
                 and rec.get("master_sha") and rec.get("master_sha") == file_sha(master))
    tmp_paths = []
    try:
        if not reuse:
            lost = _lost_fixes(folder, data, rec, src_sha)
            if lost:
                raise Problem(f"The master holds a fix of {_join(lost)} that a master made again from "
                              f"{film.rel(folder, src)} would not have. To keep it, make the fix the shot's pick and "
                              f"make the cut again (si01.py pick, then si01.py cut and si01.py words). To drop it, "
                              f"move out/master.mp4 into set-aside/ and deliver again.")
            if card_how == "missing":
                prev = (rec.get("card") or {}).get("file", "")
                raise Problem(f"Your end card {prev} is gone. Give it again with --card FILE, or deliver without "
                              "one with --card none.")
            stale = _stale_picks(folder, data)
            if stale:
                notes.append(f"Picked since the cut was made: {_join(sorted(set(stale)))}. This master is the cut "
                             f"as it was; make the cut again (si01.py cut) to put them in.")
            keys = [0] + [s["first"] for s in shots] + gaps + [film_n]
            tmp = out_dir / ".master-encode.mp4"
            final_tmp = out_dir / ".master-clean.mp4"
            tmp_paths += [tmp, final_tmp]
            sound, laid = None, []
            if cues:  # the film's sound, sample for sample, with the cues laid over it
                song_wav, sound = out_dir / ".master-song.wav", out_dir / ".master-sound.wav"
                tmp_paths += [song_wav, sound]
                media.ffmpeg(["-i", str(src), "-map", "0:a:0", "-vn", "-af",
                              f"aformat=sample_rates={RATE}:channel_layouts=stereo,apad,atrim=end_sample={heard}",
                              "-c:a", "pcm_s16le"] + media.strip_meta() + [str(song_wav)],
                             what=f"reading the sound of {film.rel(folder, src)}")
                laid, cue_said = lay_cues(song_wav, cues, heard, sound)
            card_n = _encode_master(folder, src, src_video, film_n, fps, card, keys, tmp, sound)
            remux_clean(tmp, final_tmp)
            wrong = check_written(final_tmp, width, height, fps, film_n + card_n)
            if wrong:
                raise Problem("The master did not come out right: " + "; ".join(wrong) + ". Nothing was replaced.")
            replace(final_tmp, master)
            card_rec = None
            if card is not None:
                card_rec = {"file": film.rel(folder, card), "sha": card_sha, "frames": card_n,
                            "kind": "picture" if card.suffix.lower() in media.IMAGE_EXT else "video"}
                if lines_asked or (card_how == "kept" and (rec.get("card") or {}).get("text")):
                    card_rec["text"] = "\n".join(lines_asked) if lines_asked else rec["card"]["text"]
            cut = folder / "cut" / "cut.mp4"
            rec = {"made": now(), "source": film.rel(folder, src), "source_sha": src_sha, "words": has_words,
                   "cut_sha": src_sha if src == cut else (file_sha(cut) if cut.exists() else ""),
                   "fps": rate_text(fps), "width": width, "height": height,
                   "frames": {"film": film_n, "card": card_n, "all": film_n + card_n},
                   "shots": shots, "gaps": gaps, "shots_from": shots_from, "card": card_rec,
                   "cues": [{k: c[k] for k in ("id", "file", "sha", "at", "gain", "sample", "samples", "end", "trimmed",
                                               "clipped")} for c in laid],
                   "video_args": [a for a in master_video_args(fps, [0]) if not a.startswith("expr:")
                                  and a != "-force_key_frames"],
                   "keyframes": sorted(set(keys)), "master_sha": file_sha(master), "fixes": [],
                   "post_sha": rec.get("post_sha", ""), "card_vertical": rec.get("card_vertical")}
            write_record(folder, rec)
            files.append(master)
        else:
            card_n = rec["frames"]["card"]
            if card_how == "missing":
                notes.append(f"Your end card {(rec.get('card') or {}).get('file')} is gone; the master keeps the one "
                             "it was made with.")
            elif card is not None and rec.get("card") and rec["card"].get("file") != film.rel(folder, card):
                rec["card"]["file"] = film.rel(folder, card)  # the same card, given from a new place
                write_record(folder, rec)
            if lines_asked and rec.get("card"):
                rec["card"]["text"] = "\n".join(lines_asked)
        total = rec["frames"]["all"]
        same_card = card if card is not None and card_sha == (rec.get("card") or {}).get("sha") else None
        # the vertical's own card: remembered for the master card it was given with
        if vcard is not None and card_n:
            before = (rec.get("card_vertical") or {}).get("made") if vcard_how in ("kept", "changed") else ""
            rec["card_vertical"] = {"file": film.rel(folder, vcard), "sha": vcard_sha, "for": card_sha,
                                    "made": "from your words" if vcard_how == "text" else (before or "yours"),
                                    "kind": "picture" if vcard.suffix.lower() in media.IMAGE_EXT else "video"}
        else:
            if vcard is not None:  # a vertical card with no card on the master (kept from an older one): unused
                vcard_how = "unused"
            vcard = None
            rec.pop("card_vertical", None)
        write_record(folder, rec)

        loud_note = ""  # the master's loudness: read once for each master, never changed
        reading = rec.get("loudness") or {}
        if reading.get("file") != "out/master.mp4" or reading.get("sha") != rec.get("master_sha"):
            try:
                rec["loudness"] = dict(loudness(master), file="out/master.mp4", sha=rec.get("master_sha", ""))
            except Problem as exc:
                rec.pop("loudness", None)  # a reading of another master would be wrong for this one
                loud_note = f"The loudness of out/master.mp4 could not be read: {exc}"
            write_record(folder, rec)

        vert = None
        if want_vertical:
            final = out_dir / "vertical.mp4"
            tmp = out_dir / ".vertical-encode.mp4"
            clean = out_dir / ".vertical-clean.mp4"
            ass = out_dir / ".vertical-words.ass"
            tmp_paths += [tmp, clean, ass, out_dir / ".vertical-graph.txt"]
            vert = _vertical(folder, data, master, rec, fps, same_card, tmp, final, ass, vcard)
            if not vert["reused"]:
                remux_clean(tmp, clean)
                wrong = check_written(clean, VERTICAL[0], VERTICAL[1], fps, total)
                if wrong:
                    raise Problem("The vertical did not come out right: " + "; ".join(wrong) + ".")
                replace(clean, final)
                vert["sha"] = file_sha(final)
                files.append(final)
            before = (rec.get("vertical") or {}).get("plain")
            if not vert["reused"] and (out_dir / "teaser-vertical.mp4").exists() and before != vert["plain"]:
                older(rec, "teaser-vertical.mp4", "vertical")  # cut from it as it was; a fix alone is fix's to say
            rec["vertical"] = {k: vert[k] for k in ("file", "recipe", "sha", "plain")}
            older(rec, "vertical.mp4", "")
            write_record(folder, rec)

        rows_how = None  # the rows of words on screen in the master, for the teaser and the poster
        if teaser_auto or poster_ask is not None:
            rows_how = word_rows(folder, data, rec, fps, rec["frames"]["film"], width, height)

        teaser = None
        if teaser_arg:
            final = out_dir / "teaser.mp4"
            tmp = out_dir / ".teaser-encode.mp4"
            clean = out_dir / ".teaser-clean.mp4"
            tmp_paths += [tmp, clean]
            if teaser_auto:
                pick = auto_teaser(folder, data, rec, master, fps, rows_how[0])
                fa, fb = pick["frames"]
                teaser = _teaser(master, fa / float(fps), fb / float(fps), fps, total, tmp, frames=(fa, fb),
                                 fades=pick["fades"])
                teaser["auto"] = {"hook": pick["hook"], "heard": pick["heard"], "shot": pick["shot"],
                                  "rows": rows_how[1], **{k: pick[k] for k in pick if k not in ("hook", "heard", "shot",
                                                                                                 "frames", "fades")}}
            else:
                teaser = _teaser(master, teaser_ab[0], teaser_ab[1], fps, total, tmp)
            remux_clean(tmp, clean)
            n = teaser["frames"][1] - teaser["frames"][0]
            wrong = check_written(clean, width, height, fps, n)
            if wrong:
                raise Problem("The teaser did not come out right: " + "; ".join(wrong) + ".")
            replace(clean, final)
            files.append(final)
            try:
                teaser["loudness"] = loudness(final)
            except Problem as exc:
                teaser["loudness"], teaser["loud_note"] = None, f"Its loudness could not be read: {exc}"
            rec["teaser"] = {k: teaser[k] for k in ("file", "from", "to", "frames", "fades", "loudness", "auto")
                             if k in teaser}
            older(rec, "teaser.mp4", "")
            if (out_dir / "teaser-vertical.mp4").exists() and [list(teaser[k]) for k in ("frames", "fades")] != [
                    list((rec.get("teaser_vertical") or {}).get(k) or []) for k in ("frames", "fades")]:
                older(rec, "teaser-vertical.mp4", "teaser")  # the teaser moved, and the tall one shows its old span
            write_record(folder, rec)

        teaser_v = None
        if teaser and vert:  # --vertical with --teaser: the teaser's own frames and sound fades, from the vertical
            final = out_dir / "teaser-vertical.mp4"
            tmp = out_dir / ".teaser-vertical-encode.mp4"
            clean = out_dir / ".teaser-vertical-clean.mp4"
            tmp_paths += [tmp, clean]
            fa, fb = teaser["frames"]
            teaser_v = _teaser(out_dir / "vertical.mp4", fa / float(fps), fb / float(fps), fps, total, tmp,
                               frames=(fa, fb), fades=tuple(teaser["fades"]))
            teaser_v["file"] = "out/teaser-vertical.mp4"
            remux_clean(tmp, clean)
            wrong = check_written(clean, VERTICAL[0], VERTICAL[1], fps, fb - fa)
            if wrong:
                raise Problem("The vertical teaser did not come out right: " + "; ".join(wrong) + ".")
            replace(clean, final)
            files.append(final)
            try:
                teaser_v["loudness"] = loudness(final)
            except Problem as exc:
                teaser_v["loudness"], teaser_v["loud_note"] = None, f"Its loudness could not be read: {exc}"
            rec["teaser_vertical"] = {k: teaser_v[k] for k in ("file", "from", "to", "frames", "fades", "loudness")
                                      if k in teaser_v}
            older(rec, "teaser-vertical.mp4", "")
            write_record(folder, rec)

        poster = None
        if poster_ask is not None:
            poster = make_poster(folder, data, rec, master, fps, poster_ask, rows_how, width, height,
                                 out_dir / "poster.jpg")
            files.append(out_dir / "poster.jpg")
            rec["poster"] = {k: poster[k] for k in ("file", "frame", "second", "shot", "source", "asked", "sha",
                                                    "master_sha", "moved_from", "words") if k in poster}
            older(rec, "poster.jpg", "")
            write_record(folder, rec)
    finally:
        for p in tmp_paths:
            try:
                p.unlink()
            except OSError:
                pass

    post = out_dir / "post.txt"
    draft = post_draft(folder, data, rec)
    untraced = sorted({s for shots_ in made_with(folder, data, rec)[1].values() for s in shots_})
    post_written = False
    if not post.exists() or file_sha(post) == rec.get("post_sha"):
        if not post.exists() or post.read_text(encoding="utf-8") != draft:
            post.write_text(draft, encoding="utf-8")
            files.append(post)
        post_written = True
        rec["post_sha"] = file_sha(post)
        write_record(folder, rec)

    findings = []
    how = "missing"
    for path in ([master] + [out_dir / "vertical.mp4"] * bool(vert) + [out_dir / "teaser.mp4"] * bool(teaser)
                 + [out_dir / "teaser-vertical.mp4"] * bool(teaser_v)):
        found, how = delivery_check(folder, path)
        findings += [dict(f, file=film.rel(folder, path)) for f in found]
        if how == "missing":
            break

    secs = seconds(total, fps)
    lines = []
    split = f"the film {rec['frames']['film']}, your end card {card_n}" if card_n else "no end card"
    lines.append(f"{'Kept' if reuse else 'Delivered'} out/master.mp4: {width}x{height} at {float(fps):g} fps, "
                 f"{length_text(secs)} ({total} frames: {split}), H.264 High and AAC at 48 kHz, with no tags."
                 + (" Nothing it is made from changed, so it was not made again." if reuse else ""))
    if rec.get("fixes"):
        lines.append(f"It holds the fixes of {_join(sorted({f['shot'] for f in rec['fixes']}))}.")
    if card_how == "dropped" and not card_n:
        lines.append("It has no end card (--card none).")
    elif made_cards:
        wide, tall = made_cards["wide"], made_cards["tall"]
        lines.append(f"{'Made' if wide['changed'] or tall['changed'] else 'Kept'} the end card from your words in both "
                     f"shapes, set in Archivo on her site's navy: {TEXT_CARDS['wide']} ({width}x{height}) and "
                     f"{TEXT_CARDS['tall']} ({VERTICAL[0]}x{VERTICAL[1]}), each held {CARD_SECONDS} s."
                     + (" Look at both before you post." if wide["changed"] or tall["changed"]
                        else " Your words did not change, so neither did the cards.")
                     + (" " + wide["note"] if wide["note"] else ""))
    elif card_n and card_how in ("given", "kept", "changed"):
        made = (rec.get("card") or {}).get("text")
        lines.append(f"The end card is {film.rel(folder, card)}"
                     + (" (made from your words)" if made and card_how == "kept" else "")
                     + (", the one you gave before." if card_how == "kept" else "."))
    if has_words:
        lines.append("It carries the words from cut/words.mp4.")
    if rec.get("cues"):
        lines.append(_cues_line(rec["cues"], reuse))
    lines += cue_said + cue_notes
    if rec.get("loudness"):
        lines.append(f"The master's loudness: {loudness_text(rec['loudness'])}, read with ffmpeg's ebur128. "
                     "Deliver never changes the level.")
    elif loud_note:
        lines.append(loud_note)
    lines += notes
    if vert:
        lines.append(f"{'Kept' if vert['reused'] else 'Made'} out/vertical.mp4: {VERTICAL[0]}x{VERTICAL[1]}, {total} frames, "
                     + (f"{vert['placed']} shot{'s' if vert['placed'] != 1 else ''} placed by vx and the rest centred."
                        if vert["placed"] else "every shot centred (set a shot's vx in film.json, 0 to 1, to move it).")
                     + (f" The vx of {_join(vert['odd'])} is not a number from 0 to 1, so they are centred." if vert["odd"] else ""))
        if vert.get("note"):
            lines.append(vert["note"])
    said = _vcard_line(folder, rec, vcard, vcard_how, card_n, fps, bool(vert))
    if said:
        lines.append(said)
    if teaser:
        fa, fb = teaser["frames"]
        auto = teaser.get("auto")
        head = (_teaser_line(auto, fps, fa, fb) if auto else
                f"Made out/teaser.mp4: {teaser['from']:.3f} s to {teaser['to']:.3f} s of the master ({fb - fa} frames)")
        lines.append(head + f", with a {teaser['fades'][0]:g} s sound fade in and {teaser['fades'][1]:g} s out."
                     + (f" The master ends at {secs:.3f} s, so it stops there."
                        if not auto and teaser["asked"][1] > teaser["to"] + 0.001 else "")
                     + (f" Its loudness: {loudness_text(teaser['loudness'])}." if teaser.get("loudness")
                        else " " + teaser.get("loud_note", "")).rstrip())
    if teaser_v:
        fa, fb = teaser_v["frames"]
        lines.append(f"Made out/teaser-vertical.mp4: the teaser in the tall shape, the same {fb - fa} frames of the "
                     f"vertical ({VERTICAL[0]}x{VERTICAL[1]}) with the same sound fades."
                     + (f" Its loudness: {loudness_text(teaser_v['loudness'])}." if teaser_v.get("loudness")
                        else " " + teaser_v.get("loud_note", "")).rstrip())
    if poster:
        lines.append(_poster_line(poster, width, height))
    made_now = {"vertical": bool(vert), "teaser": bool(teaser), "teaser_vertical": bool(teaser_v),
                "poster": bool(poster)}
    redo = {"vertical": "--vertical", "teaser": "--teaser auto (or A-B)", "poster": "--poster auto (or SECONDS)",
            "teaser_vertical": "--vertical with the teaser"}
    old = [k for k in earlier if not reuse and not made_now[k]]
    if old:
        hints = [redo[k] for k in redo if k in old]  # the vertical teaser's hint last: it needs the other two
        lines.append(f"{_join([OUT_FILES[k] for k in old])} {'are' if len(old) > 1 else 'is'} from an earlier "
                     f"master: make {'them' if len(old) > 1 else 'it'} again with {_join(hints)}.")
    why = {k: stale_files(rec).get(Path(OUT_FILES[k]).name, "") for k in earlier if reuse and not made_now[k]}
    if why.get("teaser_vertical") in ("vertical", "teaser"):
        # the master kept, but the vertical made again or the teaser moved: the vertical teaser is cut from both
        lines.append(f"{OUT_FILES['teaser_vertical']} is from an earlier {why['teaser_vertical']}: make it again with "
                     "--vertical and --teaser auto (or A-B).")
    late = [k for k, v in why.items() if v == "fix"]
    if late:  # a fix changed shots these show, and they were not asked for now
        lines.append(f"{_join([OUT_FILES[k] for k in late])} still show{'s' if len(late) == 1 else ''} a shot as it was "
                     f"before its fix: make {'it' if len(late) == 1 else 'them'} again with "
                     f"{_join([redo[k] for k in redo if k in late])}.")
    if post_written:
        lines.append("Say where you post it that the video was generated: the post text draft, out/post.txt, says "
                     "what in it was generated and with which tools, for the people who watch. Edit it before you "
                     "post.")
        if untraced:
            lines.append(f"The kit cannot tell what made the picture of {_join(untraced)}: "
                         f"{'their files were' if len(untraced) > 1 else 'its file was'} picked from outside the kit's "
                         "orders. Say in the post how they were made, where the draft leaves a bracket or says some.")
    else:
        lines.append("out/post.txt has your edits, so it was left as it is.")
    fails = [f for f in findings if f["level"] == "fail"]
    warns = [f for f in findings if f["level"] == "warn"]
    if how == "missing":
        lines.append("The delivery check is not in this kit yet; deliver measured the frames, length, format and "
                     "tags of every file itself.")
    elif not fails and not warns:
        lines.append("The delivery check found nothing to fix.")
    else:
        lines.append(f"The delivery check found {len(fails)} thing{'s' if len(fails) != 1 else ''} to fix and "
                     f"{len(warns)} warning{'s' if len(warns) != 1 else ''}:")
        lines += [f"  {f['level']}  {f['file']}: {f['message']}" for f in fails + warns]
    note = log(folder, f"Delivered out/master.mp4 ({total} frames{', reused' if reuse else ''})"
               + (", out/vertical.mp4" if vert else "")
               + (f", out/teaser.mp4 {teaser['from']:g}-{teaser['to']:g} s" if teaser else "")
               + (", out/teaser-vertical.mp4" if teaser_v else "")
               + (f", out/poster.jpg from {poster['second']:g} s" if poster else "")
               + (", the end card from the person's words" if made_cards else "") + ".")
    if note:
        lines.append(note)
    result = {"master": "out/master.mp4", "reused": reuse, "source": rec.get("source"), "words": has_words,
              "width": width, "height": height, "fps": rate_text(fps), "seconds": secs, "frames": rec["frames"],
              "card": (rec.get("card") or {}).get("file", "") if card_n else "", "shots_from": rec.get("shots_from"),
              "card_text": {k: dict(v, file=TEXT_CARDS[k]) for k, v in made_cards.items()} or None,
              "card_vertical": (rec.get("card_vertical") or {}).get("file", "") if vcard is not None else "",
              "vertical": vert and {k: vert[k] for k in ("file", "reused", "placed", "words", "from")},
              "teaser": teaser and {k: teaser[k] for k in ("file", "from", "to", "frames", "fades", "loudness", "auto")
                                    if k in teaser},
              "teaser_vertical": teaser_v and {k: teaser_v[k] for k in ("file", "from", "to", "frames", "fades",
                                                                        "loudness") if k in teaser_v},
              "poster": poster and {k: poster[k] for k in ("file", "frame", "second", "shot", "source", "asked", "others",
                                                           "moved_from", "words") if k in poster},
              "cues": rec.get("cues") or [],
              "loudness": {k: rec["loudness"][k] for k in ("integrated_lufs", "true_peak_dbtp")}
              if rec.get("loudness") else None,
              "post": "out/post.txt", "post_written": post_written, "check": how, "findings": findings,
              "fixes": [f["shot"] for f in rec.get("fixes") or []]}
    command = f"si01.py check {arg(master)} --film {arg(folder)}" if fails else ""
    return done(result, "\n".join(lines), command, files)
