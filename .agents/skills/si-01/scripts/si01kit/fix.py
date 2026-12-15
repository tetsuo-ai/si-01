"""Fix one shot in the delivered master: its frames replaced by a new take or still, every other frame proven
untouched.

`si01.py fix SHOT FILE` finds the shot's frames in out/master.mp4 from cut/cut.json (checked against what deliver
recorded when it made the master). It encodes again only the frames from the keyframe at or before the shot's
first frame to the keyframe at or after its end, with the master's own x264 settings read back from its stream,
and copies every other packet as it is, the sound too. A master made by deliver has a keyframe on every shot's
first frame, so the range encoded again is the shot itself.

Before anything replaces the master, both files are decoded and every frame hashed (framemd5). Every frame outside
the range must hash the same as before, the sound packets must be the same, and the H.264 parameter sets must be
byte for byte the master's. Only then does the new master take its place; the old one is kept as
out/master-before-SHOT.mp4. A take is entered the shot's "enter" frames in, as the cut does, or where its own order
says (film.take_entry); a take too short for the shot holds its last frame, and the line says for how many frames.
When the master carries the words, they are drawn on the new frames from cut/words.ass.

The fix becomes the shot's pick (a fixed still drops the "source" that told how the old still was made), and the
line names the deliver that makes again whatever still shows the old shot: the vertical, a teaser or the vertical
teaser whose span meets the frames encoded again (a --teaser auto teaser is named auto again, so it keeps its frames
and its sound fades), and the poster when it was taken from those frames, asked for the way it was.
"""

from __future__ import annotations

import os
import re
import shutil
import struct
import tempfile
from fractions import Fraction
from pathlib import Path

from . import deliver, film, media
from .out import Problem, arg, done, now, read_json, replace

PROFILES = {66: "baseline", 77: "main", 88: "main", 100: "high", 110: "high10", 122: "high422", 244: "high444"}
FONTS = Path(__file__).resolve().parents[1] / "fonts"
# Every decoded picture as itself, none added or dropped: ffmpeg 5.1 and newer call this -fps_mode, older builds -vsync.
PASS_FRAMES = (["-fps_mode", "passthrough"], ["-vsync", "passthrough"])


# ------------------------------------------------------------------ what the master's stream holds

def packets(path) -> list:
    """The video packets in the order they are decoded: (pts, dts, keyframe)."""
    res = media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,dts,flags",
                     "-of", "csv=p=0", str(path)], what=f"reading the packets of {Path(path).name}")
    out = []
    for line in (res.stdout or b"").decode("utf-8", "replace").splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) < 3:
            continue
        pts = int(f[0]) if f[0].lstrip("-").isdigit() else None
        dts = int(f[1]) if f[1].lstrip("-").isdigit() else None
        out.append((pts, dts, "K" in f[2]))
    return out


def clean_cuts(pk: list) -> list:
    """Frame numbers where the stream can be cut and joined without touching either side: keyframes where every
    packet decoded before shows before them and none decoded after shows before them. There the decode order and
    the display order agree, so the packet's index is its frame number."""
    n = len(pk)
    if any(p[0] is None for p in pk):
        return [0] if n else []
    pts = [p[0] for p in pk]
    low_after = [0] * n
    low = None
    for i in range(n - 1, -1, -1):
        low = pts[i] if low is None else min(low, pts[i])
        low_after[i] = low
    cuts, high = [], None
    for i in range(n):
        if pk[i][2] and (high is None or high < pts[i]) and low_after[i] == pts[i]:
            cuts.append(i)
        high = pts[i] if high is None else max(high, pts[i])
    return cuts


def _boxes(data: bytes, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        head = 8
        if size == 1:
            size = struct.unpack(">Q", data[pos + 8:pos + 16])[0]
            head = 16
        elif size == 0:
            size = end - pos
        if size < head:
            return
        yield kind.decode("latin1"), pos + head, min(end, pos + size)
        pos += size


def _moov(path) -> bytes:
    """The MP4 index box, read without loading the media."""
    with open(path, "rb") as fh:
        pos = 0
        while True:
            fh.seek(pos)
            head = fh.read(16)
            if len(head) < 8:
                return b""
            size, kind = struct.unpack(">I4s", head[:8])
            body = 8
            if size == 1:
                size = struct.unpack(">Q", head[8:16])[0]
                body = 16
            elif size == 0:
                size = 1 << 62
            if kind == b"moov":
                fh.seek(pos + body)
                return fh.read(size - body)
            if size < body:
                return b""
            pos += size


def avc_config(path):
    """(profile, level, SPS list, PPS list) from the H.264 track's avcC box, or None."""
    data = _moov(path)

    def find(start, end, chain):
        for kind, body, stop in _boxes(data, start, end):
            if kind == chain[0]:
                if len(chain) == 1:
                    return data[body:stop]
                inner = body + 8 if kind == "stsd" else (body + 78 if kind in ("avc1", "avc3") else body)
                got = find(inner, stop, chain[1:])
                if got is not None:
                    return got
        return None

    for kind, body, stop in _boxes(data, 0, len(data)):
        if kind != "trak":
            continue
        for entry in ("avc1", "avc3"):
            b = find(body, stop, ["mdia", "minf", "stbl", "stsd", entry, "avcC"])
            if b is None or len(b) < 7:
                continue
            try:
                i, sps, pps = 6, [], []
                for _ in range(b[5] & 0x1F):
                    size = struct.unpack(">H", b[i:i + 2])[0]
                    sps.append(bytes(b[i + 2:i + 2 + size]))
                    i += 2 + size
                count = b[i]
                i += 1
                for _ in range(count):
                    size = struct.unpack(">H", b[i:i + 2])[0]
                    pps.append(bytes(b[i + 2:i + 2 + size]))
                    i += 2 + size
            except (IndexError, struct.error):
                return None
            return b[1], b[3], sps, pps
    return None


def x264_settings(path) -> dict | None:
    """The settings x264 wrote into the stream (its user-data SEI), as a dict, or None."""
    with open(path, "rb") as fh:
        data = fh.read(32 << 20)
    m = re.search(rb"x264 - core (\d+)[^\x00]*?options: ([^\x00]+)", data)
    if not m:
        return None
    found = {"core": m.group(1).decode()}
    for token in m.group(2).decode("latin1", "replace").split():
        if "=" in token:
            key, value = token.split("=", 1)
            found[key] = value
    return found


_SAME_NAME = {"cabac": "cabac", "ref": "ref", "me": "me", "subme": "subme", "psy": "psy", "mixed_ref": "mixed-refs",
              "me_range": "merange", "chroma_me": "chroma-me", "trellis": "trellis", "8x8dct": "8x8dct",
              "fast_pskip": "fast-pskip", "nr": "nr", "decimate": "dct-decimate", "bluray_compat": "bluray-compat",
              "constrained_intra": "constrained-intra", "bframes": "bframes", "b_adapt": "b-adapt",
              "b_bias": "b-bias", "weightb": "weightb", "open_gop": "open-gop", "weightp": "weightp",
              "keyint": "keyint", "keyint_min": "min-keyint", "scenecut": "scenecut", "intra_refresh": "intra-refresh",
              "rc_lookahead": "rc-lookahead", "mbtree": "mbtree", "qcomp": "qcomp", "qpmin": "qpmin", "qpmax": "qpmax",
              "qpstep": "qpstep", "ip_ratio": "ipratio", "pb_ratio": "pbratio", "vbv_maxrate": "vbv-maxrate",
              "vbv_bufsize": "vbv-bufsize", "crf_max": "crf-max", "filler": "filler", "stitchable": "stitchable",
              "slices": "slices", "slices_max": "slices-max", "slice_max_size": "slice-max-size",
              "slice_max_mbs": "slice-max-mbs", "slice_min_mbs": "slice-min-mbs"}


def x264_params(o: dict) -> str | None:
    """x264's own settings string turned back into -x264-params, or None when it cannot be rebuilt."""
    if o.get("cqm") not in (None, "0", "1") or o.get("interlaced") not in (None, "0"):
        return None
    p = [f"{_SAME_NAME[k]}={v}" for k, v in o.items() if k in _SAME_NAME]
    if o.get("cqm") == "1":
        p.append("cqm=jvt")
    if "b_pyramid" in o:
        p.append("b-pyramid=" + {"0": "none", "1": "strict", "2": "normal"}.get(o["b_pyramid"], o["b_pyramid"]))
    if "direct" in o:
        p.append("direct=" + {"0": "none", "1": "spatial", "2": "temporal", "3": "auto"}.get(o["direct"], o["direct"]))
    if "nal_hrd" in o:
        p.append("nal-hrd=" + {"0": "none", "1": "vbr", "2": "cbr"}.get(o["nal_hrd"], o["nal_hrd"]))
    if "deblock" in o:
        on, *ab = o["deblock"].split(":")
        p.append("deblock=" + ",".join(ab) if on == "1" and ab else "no-deblock=1")
    if "psy_rd" in o:
        p.append("psy-rd=" + o["psy_rd"].replace(":", ","))
    if "aq" in o:
        mode, *strength = o["aq"].split(":")
        p.append(f"aq-mode={mode}")
        if strength:
            p.append(f"aq-strength={strength[0]}")
    if "deadzone" in o and "," in o["deadzone"]:
        inter, intra = o["deadzone"].split(",", 1)
        p += [f"deadzone-inter={inter}", f"deadzone-intra={intra}"]
    if "analyse" in o and ":" in o["analyse"]:
        try:
            inter = int(o["analyse"].split(":")[1], 16)
        except ValueError:
            inter = None
        if inter is not None:
            names = [n for bit, n in ((0x1, "i4x4"), (0x2, "i8x8"), (0x10, "p8x8"), (0x20, "p4x4"), (0x100, "b8x8"))
                     if inter & bit]
            p.append("partitions=" + (",".join(names) if names else "none"))
    if o.get("sliced_threads") == "1":
        p += ["sliced-threads=1", f"threads={o.get('threads', '0')}"]
    rc = o.get("rc", "crf")
    if rc == "crf" and "crf" in o:
        p.append(f"crf={o['crf']}")
    elif rc == "cqp" and "qp" in o:
        p.append(f"qp={o['qp']}")
    elif "bitrate" in o:
        p.append(f"bitrate={o['bitrate']}")
    else:
        return None
    if "chroma_qp_offset" in o:  # x264 writes the offset after its psy settings lowered it; undo that share
        lowered = 0
        try:
            rd, trellis_psy = (float(x) for x in (o.get("psy_rd", "0:0").split(":") + ["0"])[:2])
        except ValueError:
            rd = trellis_psy = 0.0
        if o.get("psy") == "1":
            if rd > 0 and int(o.get("subme", "7")) >= 6:
                lowered += 1 if rd < 0.25 else 2
            if trellis_psy > 0 and int(o.get("trellis", "1")) > 0:
                lowered += 1 if trellis_psy < 0.25 else 2
        p.append(f"chroma-qp-offset={int(o['chroma_qp_offset']) + lowered}")
    return ":".join(p)


def _level_text(level: int) -> str:
    return f"{level // 10}.{level % 10}" if level % 10 else f"{level // 10}"


def encoder_choices(master: Path, video: dict, rec: dict, fps: Fraction) -> list:
    """[(what, ffmpeg video encoder arguments)], the master's own settings first."""
    cfg = avc_config(master)
    if not cfg:
        raise Problem("The master's H.264 settings cannot be read (its avcC box is missing). Make the master again "
                      "with: si01.py deliver")
    profile = PROFILES.get(cfg[0])
    colour = []
    for flag, key in (("-colorspace", "color_space"), ("-color_primaries", "color_primaries"),
                      ("-color_trc", "color_transfer"), ("-color_range", "color_range")):
        if video.get(key) and video.get(key) != "unknown":
            colour += [flag, video[key]]
    tail = ["-pix_fmt", video.get("pix_fmt") or "yuv420p"] + colour + (["-profile:v", profile] if profile else []) \
        + ["-r", deliver.rate_text(fps)]
    choices = []
    sei = x264_settings(master)
    params = x264_params(sei) if sei else None
    if params:
        choices.append(("the master's own x264 settings, read from its stream",
                        ["-c:v", "libx264", "-preset", "slow", "-x264-params", f"{params}:level={_level_text(cfg[1])}"]
                        + tail))
    recorded = [a for a in rec.get("video_args") or [] if a not in ("-movflags", "+faststart")]
    if recorded:
        choices.append(("the settings deliver recorded for this master", recorded + tail))
    choices.append(("the kit's own x264 settings",
                    [a for a in media.x264() if a not in ("-movflags", "+faststart")] + tail))
    unique, seen = [], set()
    for what, args in choices:
        if tuple(args) not in seen:
            seen.add(tuple(args))
            unique.append((what, args))
    return unique


# ------------------------------------------------------------------ hashing, for the proof

def _framemd5(src: list, what: str) -> bytes:
    """ffmpeg's framemd5 lines for every picture `src` (input and filter options) decodes to, on any ffmpeg."""
    for k, keep in enumerate(PASS_FRAMES):
        try:
            res = media.run(["ffmpeg", "-hide_banner", "-loglevel", "error"] + src + keep + ["-f", "framemd5", "-"],
                            what=what)
            return res.stdout or b""
        except Problem as exc:
            if "Unrecognized option" not in str(exc) or k + 1 == len(PASS_FRAMES):
                raise
    return b""


def frame_hashes(path) -> list:
    """(pts, md5) of every decoded picture, in order, decoded from the first frame."""
    text = _framemd5(["-i", str(path), "-map", "0:v:0"], f"hashing the frames of {Path(path).name}")
    out = []
    for line in text.decode("utf-8", "replace").splitlines():
        if not line or line.startswith("#"):
            continue
        f = [x.strip() for x in line.split(",")]
        if len(f) >= 6:
            out.append((f[2], f[-1]))
    return out


def sound_hash(path) -> str:
    _v, audio, _f = deliver.streams(path)
    if not audio:
        return ""
    res = media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-map", "0:a", "-c", "copy",
                     "-f", "md5", "-"], what=f"hashing the sound of {Path(path).name}")
    return (res.stdout or b"").decode().strip()


# ------------------------------------------------------------------ the words over the shot

def _ass_time(text: str) -> float:
    h, m, s = text.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _words_over(ass: Path, start: float, end: float) -> int:
    count = 0
    for line in ass.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("Dialogue:"):
            parts = line.split(":", 1)[1].split(",", 3)
            try:
                a, b = _ass_time(parts[1]), _ass_time(parts[2])
            except (IndexError, ValueError):
                continue
            if a < end and b > start:
                count += 1
    return count


def words_parts(folder: Path, data: dict, rec: dict, a: int, b: int, fps: Fraction, width: int, height: int,
                work: Path) -> tuple:
    """Graph parts that draw the master's words on the new frames, from [nw] into [new], at the film's own times and
    the way the words step drew them: from cut/words.ass with libass, or laid out again and drawn with drawtext.
    Returns (parts, what to tell the person); no parts when the master has no words or none are up in the shot."""
    carries = rec.get("words") if "words" in rec else (Path(folder) / "cut" / "words.mp4").exists()
    if not carries:
        return [], ""
    info = read_json(Path(folder) / "cut" / "words.json", default={})
    drawn_with = str(info.get("drawn_with") or "libass")
    t0 = float((info.get("frame") or {}).get("first_frame_at") or 0.0)
    start, end = float(Fraction(a) / fps) + t0, float(Fraction(b) / fps) + t0
    fps_s = deliver.rate_text(fps)
    into = [f"[nw]setpts=(N+{a})/({fps_s})/TB" + (f"+{t0:.6f}/TB" if t0 else "") + "[nws]"]
    back = [f"[nwd]setpts=N/({fps_s})/TB[new]"]
    ass = Path(folder) / "cut" / "words.ass"
    if drawn_with != "drawtext" and ass.exists() and "subtitles" in media.filters():
        if not _words_over(ass, start, end):
            return [], "No words are sung over this shot."
        # ffmpeg runs inside work: the ASS file and the fonts are there under short ASCII names
        shutil.copyfile(ass, work / "words.ass")
        sub = media.fonts_in(work, FONTS) if FONTS.is_dir() else ""
        fonts = f":fontsdir={sub}" if sub else ""
        return (into + [f"[nws]subtitles=filename=words.ass{fonts}[nwd]"] + back,
                "The words are drawn on the new frames from cut/words.ass, as the words step drew them.")
    try:
        lay = deliver.words_layout(folder, data, width, height)
        parts, drawer = deliver.draw_words(lay, "[nws]", "[nwd]", work / "words.ass", frames=(a, b),
                                           drawer="drawtext" if drawn_with == "drawtext" else "", work=work)
    except Problem as exc:
        raise Problem(f"The master carries the words, but they cannot be drawn on the new frames: {exc}")
    except Exception as exc:  # noqa: BLE001 - the words part of the kit failed: say so, change nothing
        raise Problem(f"The master carries the words, but they cannot be laid out again ({type(exc).__name__}: "
                      f"{exc}). The master was not changed.")
    if drawer == "none":
        return [], "No words are sung over this shot."
    same = drawer == drawn_with
    return into + parts + back, ("The words are drawn on the new frames with " + drawer
                   + (", as the words step drew them." if same else
                      f"; the words step drew the rest with {drawn_with}, so this shot's words can look a little different."))


# ------------------------------------------------------------------ the new frames

def _usable_frames(new: Path, enter: int, fps: Fraction) -> int:
    """How many frames a take gives the shot at the film's rate after its first `enter` frames, counted by
    decoding it. As in the cut, the take is brought to the film's rate first, so `enter` counts frames at that rate."""
    text = _framemd5(["-i", str(new), "-map", "0:v:0", "-vf",
                      f"fps={deliver.rate_text(fps)},trim=start_frame={enter},setpts=PTS-STARTPTS"],
                     f"counting the frames of {new.name}")
    return sum(1 for line in text.decode("utf-8", "replace").splitlines() if line and not line.startswith("#"))


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    k = 2
    while path.with_name(f"{path.stem}-{k}{path.suffix}").exists():
        k += 1
    return path.with_name(f"{path.stem}-{k}{path.suffix}")


def _copy_in(folder: Path, sid: str, new: Path) -> Path:
    """The new file inside the film folder: where it is when it is already there, else a copy in takes/ or
    stills/ that never replaces another file."""
    try:
        new.resolve().relative_to(folder.resolve())
        return new.resolve()
    except ValueError:
        target = _unique(folder / ("takes" if new.suffix.lower() in media.VIDEO_EXT else "stills") / f"{sid}-{new.name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(new, target)  # a fresh file time, so the film's state sees a pick newer than the cut
        return target


def _pick(folder: Path, data: dict, s: dict, target: Path, enter: int = 0) -> tuple:
    """Make the fix the shot's pick when a new cut would use it, entered `enter` frames in as the fix entered it.
    Returns (its path in the folder, the slot it was picked in or '', what to tell the person)."""
    is_video = target.suffix.lower() in media.VIDEO_EXT
    where = film.rel(folder, target)
    kind = s.get("kind") or "shot"
    if is_video and kind not in film.TAKE_KINDS:
        return where, "", (f"{s['id']} is a {kind} shot on the board, so a new cut would hold its still. To keep this "
                           f"take in a new cut, make the shot a moving one and pick {where} for it.")
    if not is_video and kind in film.TAKE_KINDS and s.get("take"):
        return where, "", (f"{s['id']} keeps its take {s['take']}, so a new cut would show the take, not this still. "
                           f"To keep the still in a new cut, make {s['id']} a still shot and pick {where} for it.")
    slot = "take" if is_video else "still"
    if slot == "still" and s.get("still") != where:
        s.pop("source", None)  # "source" told how the old still was made; the fix is a file used as it is
    s[slot] = where
    if is_video and enter != int(s.get("enter") or 0):
        s["enter"] = enter  # the fix's own entry, so a new cut enters it where the fix did
    film.save(folder, data)
    return where, slot, f"{s['id']} now uses {where} as its {slot}, so a new cut keeps this fix."


# ------------------------------------------------------------------ fix

def cmd_fix(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    s = film.shot(data, args.shot)
    sid = s["id"]
    new = deliver.resolve(folder, args.file)
    ext = new.suffix.lower()
    if ext not in media.IMAGE_EXT + media.VIDEO_EXT:
        raise Problem(f"{new.name} is neither a picture nor a video. Give a take ({', '.join(media.VIDEO_EXT)}) or a "
                      f"still ({', '.join(media.IMAGE_EXT)}).")
    is_still = ext in media.IMAGE_EXT
    out_dir = folder / "out"
    master = out_dir / "master.mp4"
    if not master.exists():
        raise Problem(f"There is no master yet. Make it with: si01.py deliver --film {arg(folder)}")
    rec = deliver.read_record(folder)
    if rec.get("master_sha") and rec["master_sha"] != deliver.file_sha(master):
        raise Problem("out/master.mp4 changed since deliver made it, so its shots may not be where the record says. "
                      f"Make it again with: si01.py deliver --film {arg(folder)}")
    video, _audio, _fmt = deliver.streams(master)
    if not video or video.get("codec_name") != "h264":
        raise Problem("out/master.mp4 is not H.264, so its frames cannot be replaced one shot at a time. Make it "
                      f"again with: si01.py deliver --film {arg(folder)}")
    fps = deliver.rate(video)
    width, height = int(video["width"]), int(video["height"])
    pk = packets(master)
    total = len(pk)
    film_n = (rec.get("frames") or {}).get("film") or total

    shots, _gaps, shots_from = deliver.shot_map(folder, data, fps, (rec.get("frames") or {}).get("film"))
    here = next((x for x in shots if x["id"] == sid), None)
    made = next((x for x in rec.get("shots") or [] if x.get("id") == sid), None)
    if here is None and made is None:
        raise Problem(f"{sid} is not in the cut ({shots_from}). Make the cut again with: si01.py cut --film {arg(folder)}")
    if here and made and (here["first"], here["frames"]) != (made["first"], made["frames"]):
        raise Problem(f"The cut changed after the master was made: {shots_from} puts {sid} at frames {here['first']} "
                      f"to {here['first'] + here['frames'] - 1}, the master has it at {made['first']} to "
                      f"{made['first'] + made['frames'] - 1}. Deliver again first: si01.py deliver --film {arg(folder)}")
    shot_rng = made or here
    a, b = shot_rng["first"], shot_rng["first"] + shot_rng["frames"]
    if not (0 <= a < b <= film_n <= total):
        raise Problem(f"{sid} is frames {a} to {b - 1}, outside the master's film (frames 0 to {film_n - 1}). Deliver "
                      f"again first: si01.py deliver --film {arg(folder)}")
    cuts = clean_cuts(pk)
    k0 = max(c for c in cuts if c <= a) if any(c <= a for c in cuts) else 0
    k1 = next((c for c in cuts if c >= b), total)
    n_new = b - a
    fps_s = deliver.rate_text(fps)

    # the new frames
    nvideo, _na, _nf = deliver.streams(new)
    if not nvideo:
        raise Problem(f"{new.name} has no picture in it.")
    enter = 0 if is_still else max(0, film.take_entry(folder, s, new))
    held = 0
    if not is_still:
        usable = _usable_frames(new, enter, fps)
        if usable <= 0:
            raise Problem(f"{new.name} has no frames left after the shot's first {enter} (its enter).")
        held = max(0, n_new - usable)
    new_inputs, chain = deliver.frames_from(new, nvideo, width, height, fps, n_new, enter)

    work = Path(tempfile.mkdtemp(prefix=f".fix-{sid}-", dir=out_dir))
    try:
        # 1. the master's video, split by stream copy at the two keyframes
        bounds = [x for x in (k0, k1) if 0 < x < total]
        split = ["-i", str(master), "-map", "0:v:0", "-c", "copy"] + media.strip_meta()
        if bounds:
            # the segment muxer reads every % in the name it is given: a folder such as "100% Hits" is doubled
            pattern = str(work).replace("%", "%%") + os.sep + "part%d.mp4"
            media.ffmpeg(split + ["-f", "segment", "-segment_frames", ",".join(map(str, bounds)), "-reset_timestamps",
                                  "1", "-segment_format", "mp4", pattern], what="splitting the master")
        else:
            media.ffmpeg(split + [str(work / "part0.mp4")], what="splitting the master")
        edges = [0] + bounds + [total]
        parts = [work / f"part{i}.mp4" for i in range(len(edges) - 1)]
        for i, part in enumerate(parts):
            got = len(packets(part)) if part.exists() else 0
            if got != edges[i + 1] - edges[i]:
                raise Problem(f"Splitting the master gave {got} frames where {edges[i + 1] - edges[i]} were due. "
                              "The master was not changed.")
        mid_at = edges.index(k0)
        old_mid = parts[mid_at]

        # 2. frames k0 to k1, encoded again: the master's own frames around the new ones
        need_old = a > k0 or b < k1
        inputs = (["-i", str(old_mid)] if need_old else []) + new_inputs
        new_at = 1 if need_old else 0
        graph, segs = [], []
        if a > k0 and b < k1:
            graph.append("[0:v]split=2[o1][o2]")
            before, after = "[o1]", "[o2]"
        else:
            before = after = "[0:v]"
        if a > k0:
            graph.append(f"{before}trim=end_frame={a - k0},setpts=N/({fps_s})/TB[pre]")
            segs.append("[pre]")
        word_parts, words_note = words_parts(folder, data, rec, a, b, fps, width, height, work)
        graph.append(f"[{new_at}:v]{chain}" + ("[nw]" if word_parts else "[new]"))
        graph += word_parts
        segs.append("[new]")
        if b < k1:
            graph.append(f"{after}trim=start_frame={b - k0},setpts=N/({fps_s})/TB[post]")
            segs.append("[post]")
        if len(segs) > 1:
            graph.append("".join(segs) + f"concat=n={len(segs)}:v=1:a=0,setpts=N/({fps_s})/TB[v]")
            label = "[v]"
        else:
            label = "[new]"
        ref = avc_config(master)
        mid = work / "mid.mp4"
        chosen = None
        for what, enc in encoder_choices(master, video, rec, fps):
            probe = work / "probe.mp4"
            try:
                deliver.run_graph(inputs, graph, ["-map", label, "-an"] + enc + ["-frames:v", "4"]
                                  + media.strip_meta() + ["-fflags", "+bitexact", str(probe)],
                                  "trying the master's settings", work / "graph.txt", cwd=work)
            except Problem:
                continue
            got = avc_config(probe)
            if got and ref and got[2] == ref[2] and got[3] == ref[3]:
                chosen = (what, enc)
                break
        if chosen is None:
            raise Problem("No x264 setting on this computer gives the master's exact H.264 parameter sets, so the "
                          "shot cannot be spliced in frame for frame. Make the master again with: si01.py deliver "
                          f"--film {arg(folder)}, then run the fix. The master was not changed.")
        deliver.run_graph(inputs, graph, ["-map", label, "-an"] + chosen[1] + ["-frames:v", str(k1 - k0)]
                          + media.strip_meta() + ["-fflags", "+bitexact", str(mid)], "encoding the shot",
                          work / "graph.txt", cwd=work)
        if len(packets(mid)) != k1 - k0:
            raise Problem(f"The shot came out {len(packets(mid))} frames long where {k1 - k0} were due. The master "
                          "was not changed.")

        # 3. joined by stream copy, the master's sound under it
        media.write_text(work / "list.txt",
                         "".join(f"file '{p.name}'\n" for p in parts[:mid_at] + [mid] + parts[mid_at + 1:]))
        joined = work / "master.mp4"
        media.ffmpeg(["-f", "concat", "-safe", "0", "-auto_convert", "0", "-i", str(work / "list.txt"),
                      "-i", str(master), "-map", "0:v:0", "-map", "1:a?", "-c", "copy"] + media.strip_meta()
                     + ["-fflags", "+bitexact", "-movflags", "+faststart", str(joined)], what="joining the master")

        # 4. the proof, on the decoded frames of both files
        before_h, after_h = frame_hashes(master), frame_hashes(joined)
        wrong = []
        if len(before_h) != total or len(after_h) != total:
            wrong.append(f"the master decodes to {len(before_h)} frames and the new one to {len(after_h)}, "
                         f"not {total}")
        span = min(len(before_h), len(after_h))
        outside = [i for i in range(span) if i < k0 or i >= k1]
        moved = [i for i in outside if before_h[i] != after_h[i]]
        if moved:
            wrong.append(f"{len(moved)} frames outside {k0} to {k1 - 1} changed (the first is {moved[0]})")
        changed = sum(1 for i in range(a, min(b, span)) if before_h[i][1] != after_h[i][1])
        neighbours = sum(1 for i in list(range(k0, a)) + list(range(b, k1)) if i < span and before_h[i][1] != after_h[i][1])
        mid_h = [h for _p, h in frame_hashes(mid)]
        if [h for _p, h in after_h[k0:k1]] != mid_h:
            wrong.append("the new frames in the master are not the ones encoded for the shot")
        if sound_hash(master) != sound_hash(joined):
            wrong.append("the sound changed")
        got = avc_config(joined)
        if not got or not ref or got[2:] != ref[2:]:
            wrong.append("the H.264 parameter sets differ from the master's")
        wrong += deliver.check_written(joined, width, height, fps, total)
        if wrong:
            raise Problem("The fix did not pass its proof: " + "; ".join(wrong) + ". The master was not changed.")

        # 5. the new master takes its place; the old one is kept. A move refused here (a player holding the master
        # open on Windows, a folder not ours to write in) puts the master back and takes the fix's copy away again.
        try:
            copy = _copy_in(folder, sid, new)
        except OSError as exc:
            raise Problem(f"{new} cannot be copied into the film folder ({exc.strerror or exc}). Check that the "
                          "folder is yours to write in, then run the fix again. The master was not changed.")
        kept = _unique(out_dir / f"master-before-{sid}.mp4")
        aside = False  # the old master moved aside to `kept`
        try:
            replace(master, kept)
            aside = True
            replace(joined, master)
        except Problem:
            if copy != new.resolve():
                copy.unlink(missing_ok=True)
            if aside:
                try:
                    replace(kept, master)
                except Problem:
                    raise Problem(f"The fixed master could not take the place of {film.rel(folder, master)}, and "
                                  f"the master could not be put back either: it is {film.rel(folder, kept)} now. "
                                  "Close any program that has a file in out/ open, rename it to master.mp4, then run "
                                  "the fix again.")
            raise Problem(f"{film.rel(folder, master)} cannot be replaced: it is open in another program (a player, "
                          "or the studio page playing it), or the folder is not yours to write in. Close it, then "
                          "run the fix again. The master was not changed.")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    entry_by = "shot's enter" if enter == int(s.get("enter") or 0) else "take's order"
    where, slot, pick_note = _pick(folder, data, s, copy, enter)
    rec = deliver.read_record(folder) or {"made": "", "source": "", "frames": {"film": film_n, "card": total - film_n,
                                                                             "all": total}}
    rec["master_sha"] = deliver.file_sha(master)
    encoded = {"first": k0, "last": k1 - 1, "count": k1 - k0, "start": deliver.seconds(k0, fps),
               "end": deliver.seconds(k1, fps)}
    shot_frames = {"first": a, "last": b - 1, "count": n_new, "start": deliver.seconds(a, fps),
                   "end": deliver.seconds(b, fps)}
    rec.setdefault("fixes", []).append({"shot": sid, "file": where, "slot": slot, "at": now(), "shot_frames": shot_frames,
                                        "encoded": encoded, "kept": film.rel(folder, kept), "enter": enter,
                                        "held": held, "words": bool(word_parts), "settings": chosen[0]})
    stale, flags = _stale(out_dir, rec, k0, k1)  # before the record is written: it brings an unchanged poster up to date
    for name in stale:
        deliver.older(rec, name, "fix")  # until deliver makes it again
    rec.setdefault("stale", {})
    deliver.write_record(folder, rec)

    copied = total - (k1 - k0)
    lines = [f"Fixed {sid} in out/master.mp4 with {where}. The shot is frames {a} to {b - 1} "
             f"({shot_frames['start']:.3f} s to {shot_frames['end']:.3f} s).",
             f"Encoded again: frames {k0} to {k1 - 1} ({encoded['start']:.3f} s to {encoded['end']:.3f} s, "
             f"{k1 - k0} frames) with {chosen[0]}; the other {copied} frames and the sound were copied as they were.",
             f"The proof: all {copied} frames outside {k0} to {k1 - 1} hash the same as before (framemd5), the sound "
             f"packets are the same, and {changed} of the shot's {n_new} frames changed."]
    if neighbours:
        lines.append(f"{neighbours} frames next to the shot, inside the range encoded again, were encoded again "
                     "from the master's own frames.")
    if held:
        lines.append(f"The take runs out {held} frames before the shot ends, so its last frame holds for those "
                     f"{held} frames ({held / float(fps):.2f} s).")
    if enter:
        lines.append(f"The take was entered {enter} frames in, as the {entry_by} says.")
    if words_note:
        lines.append(words_note)
    if s.get("keep_audio"):
        lines.append(f"{sid} keeps its take's sound in the cut. The master's sound is unchanged, so it still has the "
                     "old take's sound there; make the cut and the master again to change it.")
    lines.append(pick_note)
    lines.append(f"The old master is {film.rel(folder, kept)}.")
    command = ""
    if stale:
        lines.append(f"{_names(stale)} still show{'s' if len(stale) == 1 else ''} the old {sid}; deliver makes "
                     f"{'it' if len(stale) == 1 else 'them'} again from the fixed master"
                     + (", the teaser over the same frames with the same sound fades" if "--teaser" in flags else "")
                     + ".")
        command = f"si01.py deliver{flags} --film {arg(folder)}"
    note = deliver.log(folder, f"Fixed {sid} in out/master.mp4 with {where}: frames {k0} to {k1 - 1} encoded again, "
                               f"{copied} copied and proven the same; the old master is {film.rel(folder, kept)}.")
    if note:
        lines.append(note)
    result = {"shot": sid, "file": where, "picked": slot, "shot_frames": shot_frames, "encoded": encoded,
              "copied_frames": copied, "unchanged_outside": len(outside) - len(moved), "changed_in_shot": changed,
              "neighbours_encoded": neighbours, "held_frames": held, "enter": enter, "words": bool(word_parts),
              "settings": chosen[0], "kept": film.rel(folder, kept), "sound": "copied", "stale": stale}
    return done(result, "\n".join(lines), command, [master, kept])


def _stale(out_dir: Path, rec: dict, k0: int, k1: int) -> tuple:
    """(the delivered files that show frames encoded again by the fix, the deliver options that make them again as
    they were made). The vertical holds every frame; a teaser and the vertical teaser only when their span meets the
    frames encoded again; the poster only when it was taken from one of them. A teaser made by --teaser auto is named
    auto again, so it keeps its frames and its sound fades (the fix leaves the map, the words and the sound as they
    were); a poster keeps the way it was asked for. A poster from elsewhere in the film is unchanged, and its record
    now names the fixed master."""
    teaser, tall, poster = (rec.get(k) or {} for k in ("teaser", "teaser_vertical", "poster"))

    def meets(frames) -> bool:
        if not (isinstance(frames, list) and len(frames) == 2):
            return True  # an older record: be safe and make it again
        return frames[0] < k1 and frames[1] > k0

    stale = ["vertical.mp4"] if (out_dir / "vertical.mp4").exists() else []
    if (out_dir / "teaser.mp4").exists() and meets(teaser.get("frames")):
        stale.append("teaser.mp4")
    if (out_dir / "teaser-vertical.mp4").exists() and meets(tall.get("frames") or teaser.get("frames")):
        stale.append("teaser-vertical.mp4")
    at = poster.get("frame")
    poster_old = (out_dir / "poster.jpg").exists() and (not isinstance(at, int) or k0 <= at < k1)
    if poster_old:
        stale.append("poster.jpg")
    elif poster and (out_dir / "poster.jpg").exists():
        poster["master_sha"] = rec.get("master_sha", "")
    flags = ""
    if "vertical.mp4" in stale or "teaser-vertical.mp4" in stale:
        flags += " --vertical"
    if ("teaser.mp4" in stale or "teaser-vertical.mp4" in stale) and teaser:
        again = "auto" if teaser.get("auto") else f"{float(teaser.get('from', 0)):g}-{float(teaser.get('to', 0)):g}"
        flags += f" --teaser {again}"
    if poster_old:
        asked = poster.get("asked")
        flags += " --poster " + ("auto" if asked == "auto" or not isinstance(asked, (int, float))
                                 else format(float(asked), "g"))
    return stale, flags


def _names(files: list) -> str:
    names = [f"out/{f}" for f in files]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
