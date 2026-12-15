"""deliver: the master with the person's own end card, the vertical placed per shot, a teaser, the post text, the
sound effect cues laid over the master's sound, and its loudness.

The cut is made in the test itself, the way the cut writes it: each shot holds its still for exactly its frames on
the song, and cut/cut.json gives every shot's first frame and frame count. Shots 1 and 2 hold a still that is red on
the left and blue on the right, so the vertical's per-shot position can be seen in its frames. The cues are tones at
their own frequencies, so each one's start and level can be measured in the master, the vertical and the teaser.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import types
import wave
from array import array
from pathlib import Path

import fixtures

FPS = 24
SIZE = (640, 360)
PALETTE = {"red": (255, 0, 0), "blue": (0, 0, 255), "seagreen": (46, 139, 87), "goldenrod": (218, 165, 32),
           "magenta": (255, 0, 255), "black": (0, 0, 0), "white": (255, 255, 255), "navy": (0, 0, 128),
           "steelblue": (70, 130, 180), "darkred": (139, 0, 0)}


class Args:
    def __init__(self, **kw):
        self.film = None
        self.vertical = False
        self.teaser = ""
        self.card = ""
        self.card_text = ""
        self.card_vertical = ""
        self.poster = ""
        self.__dict__.update(kw)


def split_still(folder: Path, name: str, left: str, right: str, size: str = "1920x1080") -> Path:
    w, h = (int(x) for x in size.split("x"))
    out = folder / name
    fixtures.ffmpeg("-f", "lavfi", "-i", f"color=c={left}:s={size}:d=1", "-f", "lavfi", "-i",
                    f"color=c={right}:s={w // 2}x{h}:d=1", "-filter_complex", f"[0:v][1:v]overlay={w // 2}:0",
                    "-frames:v", "1", out)
    return out


def card_png(folder: Path) -> Path:
    """An 800x800 card whose left half is see-through white and right half solid magenta."""
    out = folder / "card.png"
    fixtures.ffmpeg("-f", "lavfi", "-i", "color=c=white@0.0:s=400x800:d=1,format=rgba", "-f", "lavfi", "-i",
                    "color=c=magenta:s=400x800:d=1,format=rgba", "-filter_complex", "[0:v][1:v]hstack,format=rgba",
                    "-frames:v", "1", out)
    return out


def make_cut(folder: Path, size=SIZE, tags: bool = True) -> list:
    """cut/cut.mp4 and its shot list cut/cut.json, as the cut writes them, from the board's stills; returns the
    list's shot rows."""
    data = json.loads((folder / "film.json").read_text())
    fps = data["frame"]["fps"]
    w, h = size
    data["frame"].update({"width": w, "height": h})
    (folder / "film.json").write_text(json.dumps(data, indent=1))
    args, parts, labels, rows, first = [], [], [], [], 0
    for i, s in enumerate(data["shots"]):
        n = round(s["end"] * fps) - round(s["start"] * fps)
        args += ["-loop", "1", "-framerate", str(fps), "-i", str(folder / s["still"])]
        parts.append(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,"
                     f"format=yuv420p,trim=end_frame={n},setpts=N/{fps}/TB[v{i}]")
        labels.append(f"[v{i}]")
        rows.append({"id": s["id"], "kind": s["kind"], "use": "still", "source": s["still"], "enter": 0,
                     "first": first, "frames": n, "start": s["start"], "end": s["end"], "held": 0,
                     "keep_audio": False})
        first += n
    k = len(data["shots"])
    args += ["-i", str(folder / "song" / "song.wav")]
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={k}:v=1:a=0[v]"
    meta = ["-metadata", "title=a cut title", "-metadata", "comment=a tool note"] if tags else []
    (folder / "cut").mkdir(exist_ok=True)
    fixtures.ffmpeg(*args, "-filter_complex", graph, "-map", "[v]", "-map", f"{k}:a", "-c:v", "libx264", "-preset",
                    "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries",
                    "bt709", "-color_trc", "bt709", "-r", str(fps), "-c:a", "aac", "-ar", "48000", *meta,
                    folder / "cut" / "cut.mp4")
    video = folder / "cut" / "cut.mp4"
    (folder / "cut" / "cut.json").write_text(json.dumps(
        {"version": 1, "board": False, "video": "cut/cut.mp4", "bytes": video.stat().st_size, "width": w, "height": h,
         "fps": fps, "frames": first, "shots": rows, "gaps": []}, indent=1))
    return rows


def frame_rgb(path: Path, index: int, fx: float = 0.5, fy: float = 0.5) -> tuple:
    """The mean colour of a small patch of one frame, picked by its number."""
    vf = (f"select='eq(n,{index})',crop=8:8:(iw-8)*{fx}:(ih-8)*{fy},scale=1:1:flags=area,"
          "format=rgb24")
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"],
                         capture_output=True, check=True)
    assert len(res.stdout) >= 3, f"no frame {index} in {path}"
    return tuple(res.stdout[:3])


def colour(path: Path, index: int, fx: float = 0.5, fy: float = 0.5) -> str:
    rgb = frame_rgb(path, index, fx, fy)
    return min(PALETTE, key=lambda k: sum((a - b) ** 2 for a, b in zip(PALETTE[k], rgb)))


def probe(path: Path) -> dict:
    res = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                          str(path)], capture_output=True, check=True)
    return json.loads(res.stdout)


def frames(path: Path) -> int:
    res = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                          "stream=nb_read_frames", "-of", "csv=p=0", str(path)], capture_output=True, check=True)
    return int(res.stdout.decode().strip().split(",")[0])


def keyframes(path: Path) -> list:
    res = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,flags",
                          "-of", "csv=p=0", str(path)], capture_output=True, check=True)
    rows = [line.split(",") for line in res.stdout.decode().split() if line]
    order = sorted(range(len(rows)), key=lambda i: int(rows[i][0]))
    shown = {i: k for k, i in enumerate(order)}
    return sorted(shown[i] for i, r in enumerate(rows) if "K" in r[1])


def tags_left(path: Path) -> list:
    data = probe(path)
    left = [k for k in data["format"].get("tags", {}) if k not in ("major_brand", "minor_version", "compatible_brands")]
    for s in data["streams"]:
        left += [k for k in s.get("tags", {}) if k not in ("language", "handler_name", "vendor_id")]
    return left


def first_click(path: Path, after: float) -> float:
    """The time of the first click louder than a third of full scale after `after` seconds."""
    from si01kit import media
    pcm = media.pcm(path, rate=8000)
    start = int(after * 8000)
    for i in range(start, len(pcm)):
        if abs(pcm[i]) > 11000:
            return i / 8000
    raise AssertionError(f"no click after {after} s in {path}")


RATE = 48000
FRAME = 1 / FPS  # one frame, in seconds


def write_wav(path: Path, samples: list, channels: int = 2) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(RATE)
        data = array("h", samples)
        if sys.byteorder == "big":
            data.byteswap()
        w.writeframes(data.tobytes())
    return path


def read_wav(path: Path) -> array:
    with wave.open(str(path), "rb") as w:
        data = array("h")
        data.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        data.byteswap()
    return data


def sides(path: Path) -> tuple:
    """Both sides of a file's whole sound at 48 kHz, as 16-bit samples: (left, right). A mono file gives its one
    side twice."""
    from si01kit import media
    mono = next(s for s in probe(path)["streams"] if s["codec_type"] == "audio")["channels"] == 1
    res = media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(path), "-map", "0:a:0",
                     "-ac", "1" if mono else "2", "-ar", str(RATE), "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"])
    data = array("h")
    data.frombytes(res.stdout[:len(res.stdout) // 2 * 2])
    return (data, data) if mono else (data[0::2], data[1::2])


def amplitude(x, start: float, seconds: float, freq: float) -> float:
    """The amplitude of one frequency in x (samples at 48 kHz) from `start` for `seconds`, through a Hann window."""
    n, i0 = int(seconds * RATE), int(round(start * RATE))
    c = s = total = 0.0
    for k in range(n):
        w = 0.5 - 0.5 * math.cos(2 * math.pi * k / (n - 1))
        v = x[i0 + k] * w
        c += v * math.cos(2 * math.pi * freq * k / RATE)
        s += v * math.sin(2 * math.pi * freq * k / RATE)
        total += w
    return 2 * math.hypot(c, s) / total


def onset(x, freq: float, near: float) -> float:
    """When a tone at freq starts in x, looked for from half a second before `near`: the middle of the first 10 ms
    window, in 1 ms steps, whose amplitude passes half the tone's level 0.2 s after `near`."""
    level = amplitude(x, near + 0.2, 0.1, freq)
    assert level > 300, f"no tone at {freq:g} Hz after {near:g} s"
    n = 480
    win = [0.5 - 0.5 * math.cos(2 * math.pi * k / (n - 1)) for k in range(n)]
    wc = [w * math.cos(2 * math.pi * freq * k / RATE) for k, w in enumerate(win)]
    ws = [w * math.sin(2 * math.pi * freq * k / RATE) for k, w in enumerate(win)]
    total = sum(win)
    for step in range(1000):
        i0 = int(round((near - 0.5) * RATE)) + step * 48
        seg = x[i0:i0 + n]
        amp = 2 * math.hypot(sum(a * b for a, b in zip(seg, wc)), sum(a * b for a, b in zip(seg, ws))) / total
        if amp > 0.5 * level:
            return (i0 + n / 2) / RATE
    raise AssertionError(f"the tone at {freq:g} Hz never starts near {near:g} s")


def level_db(x, start: float, seconds: float) -> float:
    i0, i1 = int(round(start * RATE)), int(round((start + seconds) * RATE))
    rms = math.sqrt(sum(v * v for v in x[i0:i1]) / (i1 - i0))
    return 20 * math.log10(max(rms, 1e-9))


def best_lag(a, b, at: float, reach: int = 16) -> int:
    """The shift of b against a, in samples, that lines up 40 ms of sound from `at` best."""
    i0, n = int(round(at * RATE)), 1920
    seg = a[i0:i0 + n]
    return max(range(-reach, reach + 1), key=lambda lag: sum(p * q for p, q in zip(seg, b[i0 + lag:i0 + lag + n])))


def lay_unit(deliver, work: Path) -> None:
    """lay_cues on made-up sounds, sample by sample: the song comes back untouched outside the cues; inside, each
    cue is added at its gain, faded in and out over 15 ms; a mono cue goes to both sides at its own level; cues that
    overlap add up; a cue past the end stops there; a sum past full scale is clipped and named."""
    total = RATE // 2
    song = [((i * 37) % 4001) - 2000 for i in range(2 * total)]
    write_wav(work / "song.wav", song)
    write_wav(work / "a.wav", [8000, -8000] * 4800)  # 0.1 s, stereo
    write_wav(work / "m.wav", [6000] * 2400, channels=1)  # 0.05 s, mono
    write_wav(work / "z.wav", [3000, 3000] * 4800)  # 0.1 s, laid 1000 samples before the end
    cue = {"a": {"id": "a", "file": "a.wav", "path": work / "a.wav", "sample": 4800, "gain": -6.0, "channels": 2},
           "m": {"id": "m", "file": "m.wav", "path": work / "m.wav", "sample": 7200, "gain": 0.0, "channels": 1},
           "z": {"id": "z", "file": "z.wav", "path": work / "z.wav", "sample": total - 1000, "gain": 0.0,
                 "channels": 2}}
    laid, notes = deliver.lay_cues(work / "song.wav", list(cue.values()), total, work / "out.wav")
    out = read_wav(work / "out.wav")
    assert len(out) == 2 * total, len(out)
    rows = {c["id"]: c for c in laid}
    assert [rows[k]["samples"] for k in "amz"] == [4800, 2400, 1000], laid
    assert [rows[k]["trimmed"] for k in "amz"] == [False, False, True], laid
    assert any("z runs past the end" in n for n in notes) and not any("full scale" in n for n in notes), notes

    def fade(k: int, n: int) -> float:
        return min(1.0, k / 720, (n - 1 - k) / 720)

    want = list(song)
    for name, n, gain in (("a", 4800, 10 ** (-6.0 / 20)), ("m", 2400, 1.0), ("z", 1000, 1.0)):
        first = cue[name]["sample"]
        src = {"a": (8000, -8000), "m": (6000, 6000), "z": (3000, 3000)}[name]
        for k in range(n):
            for side in (0, 1):
                want[2 * (first + k) + side] += round(round(src[side] * fade(k, n)) * gain)
    wrong = [i for i in range(2 * total) if abs(out[i] - want[i]) > 1]
    assert not wrong, (f"{len(wrong)} samples are off, the first at frame {wrong[0] // 2}: {out[wrong[0]]}, "
                       f"not {want[wrong[0]]}")
    spans = [(4800, 9600), (total - 1000, total)]
    outside = [i for i in range(2 * total) if not any(a <= i // 2 < b for a, b in spans)]
    assert all(out[i] == song[i] for i in outside), "the song changed outside the cues"
    k, half = 8000, round(8000 * 10 ** (-6.0 / 20))  # frame 8000 is inside a and m, past both fades
    added = (out[2 * k] - song[2 * k], out[2 * k + 1] - song[2 * k + 1])
    assert abs(added[0] - (half + 6000)) <= 1 and abs(added[1] - (6000 - half)) <= 1, \
        f"a at -6 dB and the mono m at its own level on both sides must add up: {added}"
    loud = dict(cue["a"], id="loud", gain=20.0)
    laid, notes = deliver.lay_cues(work / "song.wav", [loud], total, work / "loud.wav")
    out = read_wav(work / "loud.wav")
    assert out[2 * 7000] == 32767 and out[2 * 7000 + 1] == -32768, (out[2 * 7000], out[2 * 7000 + 1])
    assert laid[0]["clipped"] > 0 and any("loud laid over the song reaches full scale" in n for n in notes), notes


def png_rgb(path: Path) -> tuple:
    """(width, height, rgb24 bytes) of a picture."""
    v = next(s for s in probe(path)["streams"] if s["codec_type"] == "video")
    w, h = int(v["width"]), int(v["height"])
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
                          "rgb24", "-"], capture_output=True, check=True)
    return w, h, res.stdout


def small_rgb(path: Path, index: int = 0, size: str = "270x480") -> bytes:
    """One frame of a picture or a video, scaled down, as rgb24 bytes."""
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf",
                          f"select='eq(n,{index})',scale={size.replace('x', ':')}:flags=area,format=rgb24", "-frames:v",
                          "1", "-f", "rawvideo", "-"], capture_output=True, check=True)
    return res.stdout


def bright_box(w: int, h: int, rgb: bytes, level: int = 150) -> tuple:
    """(left, top, right, bottom) of the pixels brighter than level in every channel, or None."""
    xs, ys = [], []
    for y in range(h):
        row = rgb[y * w * 3:(y + 1) * w * 3]
        for x in range(w):
            if row[3 * x] > level and row[3 * x + 1] > level and row[3 * x + 2] > level:
                xs.append(x)
                ys.append(y)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


R5_LINES = [("we walk the empty city", 1.0), ("hello world", 5.0), ("the lights answer her", 8.0),
            ("hello world", 13.5), ("she keeps on walking", 16.5), ("hello world", 20.0)]
R5_SECONDS = 24.0


def r5_film() -> Path:
    """A 24 s film for round 5: six lines, "hello world" sung three times (the second time loudest in the vocal
    stem, in the middle of shot 4), six 4 s shots on flat colours but shot 4, which holds a detailed test picture with
    words across its middle, and the words drawn by the kit's own words step."""
    from si01kit import film as film_mod, words
    base = fixtures.workdir("deliver-r5")
    src = fixtures.song(base, seconds=R5_SECONDS)

    class Start:
        title, song, lyrics, dir, film = "Round five", str(src), None, str(base), None

    folder = Path(film_mod.cmd_start(Start)["result"]["folder"])
    lines, ws = [], []
    for i, (text, start) in enumerate(R5_LINES):
        t = start
        for w in text.split():
            ws.append({"w": w, "start": round(t, 3), "end": round(t + 0.4, 3), "line": i})
            t += 0.6 if len(text.split()) > 2 else 0.8
        lines.append({"text": text, "start": start, "end": ws[-1]["end"]})
    beats = [round(i * 0.5, 3) for i in range(int(R5_SECONDS / 0.5))]
    (folder / "song" / "map.json").write_text(json.dumps(
        {"source": "manual", "duration": R5_SECONDS, "bpm": 120.0, "beats": beats, "downbeats": beats[::4],
         "sections": [], "lines": lines, "words": ws}), encoding="utf-8")
    # the vocal stem: a tone under every word, three times louder in the second "hello world"
    tone = "+".join(f"between(t,{w['start']},{w['end']})*{0.6 if w['line'] == 3 else 0.2}" for w in ws)
    (folder / "song" / "stems").mkdir(parents=True, exist_ok=True)
    fixtures.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='({tone})*sin(2*PI*440*t)':s=48000:d={R5_SECONDS}", "-ac", "2",
                    folder / "song" / "stems" / "vocals.wav")
    data = json.loads((folder / "film.json").read_text())
    data["shots"] = []
    for i, colour in enumerate(("steelblue", "darkred", "seagreen", "", "goldenrod", "navy")):
        sid = f"s{i + 1:02d}"
        if colour:
            fixtures.still(folder / "stills", f"{sid}.png", colour, size="640x360")
        else:
            fixtures.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=640x360:d=1", "-frames:v", "1", folder / "stills" / f"{sid}.png")
        data["shots"].append({"id": sid, "start": i * 4.0, "end": (i + 1) * 4.0, "kind": "still", "section": "",
                              "scene": "", "action": "", "camera": "hold", "line": "", "cast": ["si01"], "place": "",
                              "still": f"stills/{sid}.png", "take": "", "enter": 0, "keep_audio": False})
    (folder / "film.json").write_text(json.dumps(data, indent=1))
    make_cut(folder, tags=False)
    words.cmd_words(types.SimpleNamespace(film=str(folder), style=""))
    return folder


def round5(deliver, Problem) -> None:
    """The end card from the person's words in both shapes, the vertical's own card, the poster with no words on
    screen, and the teaser around the hook."""
    # the card's words: lines from new lines or \n, and plain refusals
    assert deliver.card_lines("Made by Maya\\n@maya") == ["Made by Maya", "@maya"]
    assert deliver.card_lines("  one \n\n two  three ") == ["one", "two three"]
    for bad in ("", "   ", "\n".join(f"line {i}" for i in range(7)), "x" * 300):
        try:
            deliver.card_lines(bad)
            raise AssertionError(f"card_lines should refuse {bad[:20]!r}")
        except Problem:
            pass
    for bad in ("soon", "-3"):
        try:
            deliver.parse_poster(bad)
            raise AssertionError(f"parse_poster should refuse {bad!r}")
        except Problem:
            pass
    assert deliver.parse_poster("AUTO") == "auto" and deliver.parse_poster("1:02.5") == 62.5
    # a long first line wraps into rows of even width: no word left alone on the last row
    from si01kit import words as wm
    bold = wm.Face(wm.font_file("bold"))
    lay = deliver.card_layout(["A film by Maya Okafor and the night shift"], 1080, 1920, bold, bold)
    assert len(lay["rows"]) >= 2 and all(len(r["text"].split()) > 1 for r in lay["rows"]), lay["rows"]
    assert lay["rule"] is None, "one line of words has no rule under it"

    # the teaser's window on made-up marks: a clean start in a gap beats a row already up, a start never lands on a
    # fading row or inside a word, a dense song starts on a line's first frame, the end never inside a word
    from fractions import Fraction
    fps = Fraction(24)
    rows = [(24, 70, 4), (100, 150, 4), (300, 360, 4)]  # 1.0-2.9 s, 4.2-6.25 s, 12.5-15 s
    spans = [(1.0, 2.8), (4.2, 6.2), (12.5, 14.9)]
    marks = deliver.teaser_marks(600, fps, rows, spans, [96, 192, 288, 384], [], [], spans)
    win = deliver.teaser_window(fps, (12.5, 14.9), marks)
    f, g = win["frames"]
    assert win["start_kind"] in ("clear", "line") and not marks["fading"][f] and not marks["inside"][g], win
    assert 240 <= g - f <= 360 and f <= 300 and g >= 358, win
    dense_rows = [(a, a + 48, 4) for a in range(24, 560, 48)]  # rows end to end, no gap anywhere
    dense_spans = [(a / 24 + 0.05 * k, a / 24 + 0.05 * k + 0.3) for a in range(24, 560, 48) for k in range(0, 40, 8)]
    dense_lines = [(a / 24, a / 24 + 1.9) for a in range(24, 560, 48)]
    marks = deliver.teaser_marks(600, fps, dense_rows, dense_spans, [], [], [], dense_lines)
    win = deliver.teaser_window(fps, (13.0, 14.9), marks)
    f, g = win["frames"]
    assert win["start_kind"] == "line" and marks["page_start"][f] and not marks["fading"][f], win
    assert not marks["inside"][g] and 240 <= g - f <= 360, win
    assert deliver.teaser_fades(f, g, fps, dense_spans)[0] < 0.25, "a cut on a line starts with a short fade"
    # the guarantees hold even where the best-looking start fades and the best-looking end is inside a word
    n = 600
    marks = {"n": n, "up": bytearray(b"\x01" * (n + 1)), "fading": bytearray(n + 1), "inside": bytearray(n + 1),
             "hit_in": bytearray(n + 1), "hit_out": bytearray(n + 1), "page_start": bytearray(n + 1),
             "mid_line": bytearray(b"\x01" * (n + 1)), "after_line": bytearray(n + 1), "cuts": {0, n, 264, 540},
             "beats": set(), "downbeats": {264, 540}}
    marks["fading"][264] = marks["inside"][540] = 1
    win = deliver.teaser_window(fps, (12.0, 12.5), marks)
    f, g = win["frames"]
    assert not marks["fading"][f] and not marks["inside"][g] and 240 <= g - f <= 360, win

    folder = r5_film()
    extra = fixtures.workdir("deliver-r5-cards")
    try:
        film_n = round(R5_SECONDS * FPS)
        res = deliver.cmd_deliver(Args(film=str(folder), card_text="Made by Maya\n@maya", vertical=True,
                                       teaser="auto", poster="auto", card_vertical=""))
        r, line = res["result"], res["line"]
        out = folder / "out"
        # the card from the words: both shapes, her site's navy, the words centred
        for name, size in (("card.png", SIZE), ("card-vertical.png", (1080, 1920))):
            w, h, rgb = png_rgb(out / name)
            assert (w, h) == size, (name, w, h)
            assert tuple(rgb[:3]) == (0x14, 0x15, 0x1E), (name, tuple(rgb[:3]))
            box = bright_box(w, h, rgb)
            assert box, f"{name} has no words on it"
            assert abs((box[0] + box[2]) / 2 - w / 2) <= 3, (name, box)
            assert abs((box[1] + box[3]) / 2 - h / 2) <= 0.12 * h, (name, box)
        assert r["card"] == "out/card.png" and r["frames"]["card"] == 96, r
        assert "end card from your words in both shapes" in line, line
        # the master ends on the wide card; the vertical on the tall one, not the wide one fitted
        got = frame_rgb(out / "master.mp4", film_n + 10, 0.02, 0.02)
        assert all(abs(a - b) <= 6 for a, b in zip(got, (0x14, 0x15, 0x1E))), f"the master's card ground: {got}"
        want = bright_box(270, 480, small_rgb(out / "card-vertical.png"))
        seen = bright_box(270, 480, small_rgb(out / "vertical.mp4", film_n + 10))
        assert want and seen and all(abs(a - b) <= 3 for a, b in zip(want, seen)), \
            f"the vertical's card should be the tall card: its words at {seen}, the tall card's at {want}"
        assert "your words set for the tall frame" in line, line
        # the teaser: around the hook, "hello world", sung three times, at its loudest (the second, at 12 s)
        t = r["teaser"]
        hook = t["auto"]["hook"]
        assert hook["how"] == "hook" and hook["text"] == "hello world" and hook["times"] == 3, hook
        assert abs(hook["start"] - 13.5) < 0.01, hook
        fa, fb = t["frames"]
        assert 240 <= fb - fa <= 360 and fa <= 13.5 * FPS and fb >= 14.7 * FPS, t
        info = json.loads((folder / "cut" / "words.json").read_text())
        fading = [(row["until"] - 4, row["until"]) for row in info["rows"]]
        assert not any(a <= fa < b for a, b in fading), f"the teaser starts on a fading row at frame {fa}"
        heard = [(w["start"], w["end"]) for w in info["words"]]
        assert not any(s < fb / FPS < e for s, e in heard), f"the teaser ends inside a word at frame {fb}"
        assert frames(out / "teaser.mp4") == fb - fa and "around the hook" in line, line
        # --vertical with --teaser: the same teaser in the tall shape, its frames and sound fades from the vertical
        tv = r["teaser_vertical"]
        assert tv["file"] == "out/teaser-vertical.mp4" and tv["frames"] == t["frames"] and tv["fades"] == t["fades"], tv
        vt = next(s for s in probe(out / "teaser-vertical.mp4")["streams"] if s["codec_type"] == "video")
        assert (int(vt["width"]), int(vt["height"])) == (1080, 1920) and frames(out / "teaser-vertical.mp4") == fb - fa
        tall_a, tall_b = small_rgb(out / "teaser-vertical.mp4", 5), small_rgb(out / "vertical.mp4", fa + 5)
        assert len(tall_a) == len(tall_b) and sum(abs(x - y) for x, y in zip(tall_a, tall_b)) / len(tall_a) < 6, \
            "the vertical teaser should be the vertical's own frames over the teaser's span"
        assert "Made out/teaser-vertical.mp4: the teaser in the tall shape" in line, line
        assert json.loads((out / "deliver.json").read_text())["teaser_vertical"]["frames"] == t["frames"]
        # the poster: the detailed last shot, a frame with no words on screen
        p = r["poster"]
        assert p["shot"] == "s04" and p["source"] == "master", p  # the detailed shot, beside its words
        assert not any(row["from"] <= p["frame"] < row["until"] for row in info["rows"]), p
        pw, ph, prgb = png_rgb(out / "poster.jpg")
        assert (pw, ph) == (1920, 1080), (pw, ph)
        assert "Made out/poster.jpg (1920x1080)" in line and "middle, scaled to cover" not in line, line
        # a poster at a second with words on screen there: the same frame from the plain cut, without the words
        word_at = next(row for row in info["rows"] if row["text"].startswith("we walk"))
        sec = (word_at["from"] + 6) / FPS
        res2 = deliver.cmd_deliver(Args(film=str(folder), poster=f"{sec:.3f}"))
        p2 = res2["result"]["poster"]
        assert "cut" in p2["source"] and p2["frame"] == word_at["from"] + 6, p2
        pw, ph, prgb = png_rgb(out / "poster.jpg")
        assert bright_box(pw, ph, prgb, 200) is None, "the poster from the cut should carry no white words"
        try:
            deliver.cmd_deliver(Args(film=str(folder), poster="999"))
            raise AssertionError("a poster past the end should be refused")
        except Problem as exc:
            assert "past the end" in str(exc)
        # the vertical teaser is cut from the teaser's span of the vertical: a teaser moved alone names it as stale,
        # and the same span again does not
        res_t = deliver.cmd_deliver(Args(film=str(folder), teaser="1-11"))
        assert "out/teaser-vertical.mp4 is from an earlier teaser" in res_t["line"], res_t["line"]
        deliver.cmd_deliver(Args(film=str(folder), teaser="1-11", vertical=True))
        res_t = deliver.cmd_deliver(Args(film=str(folder), teaser="1-11"))
        assert "teaser-vertical" not in res_t["line"], res_t["line"]
        assert not json.loads((out / "deliver.json").read_text()).get("stale")
        # the vertical's own card: given, kept, and dropped when the master's card changes
        own = extra / "tall.png"
        fixtures.ffmpeg("-f", "lavfi", "-i", "color=c=magenta:s=1080x1920:d=1", "-frames:v", "1", own)
        res3 = deliver.cmd_deliver(Args(film=str(folder), card_vertical=str(own)))
        assert res3["result"]["vertical"] and colour(out / "vertical.mp4", film_n + 10) == "magenta", res3["result"]
        assert "your vertical card" in res3["line"] and colour(out / "master.mp4", film_n + 10, 0.02, 0.02) != "magenta"
        assert "out/teaser-vertical.mp4 is from an earlier vertical" in res3["line"], res3["line"]
        rec = json.loads((out / "deliver.json").read_text())
        assert rec["stale"] == {"teaser-vertical.mp4": "vertical"}, rec.get("stale")
        assert rec["card_vertical"]["made"] == "yours" and rec["card_vertical"]["for"] == rec["card"]["sha"], rec
        res4 = deliver.cmd_deliver(Args(film=str(folder), vertical=True))
        assert res4["result"]["vertical"]["reused"] and "the one you gave before" in res4["line"], res4["line"]
        wide = extra / "wide.png"
        fixtures.ffmpeg("-f", "lavfi", "-i", "color=c=seagreen:s=640x360:d=1", "-frames:v", "1", wide)
        res5 = deliver.cmd_deliver(Args(film=str(folder), card=str(wide), vertical=True))
        assert "given for your earlier end card" in res5["line"], res5["line"]
        assert colour(out / "vertical.mp4", film_n + 10) == "seagreen", "the new card is fitted into the vertical"
        assert "card_vertical" not in json.loads((out / "deliver.json").read_text())
        assert ("out/teaser.mp4, out/teaser-vertical.mp4 and out/poster.jpg are from an earlier master: make them "
                "again with --teaser auto (or A-B), --poster auto (or SECONDS) and --vertical with the teaser"
                in res5["line"]), res5["line"]
        for bad in (dict(card_text="x", card=str(wide)), dict(card="none", card_vertical=str(own))):
            try:
                deliver.cmd_deliver(Args(film=str(folder), **bad))
                raise AssertionError(f"deliver should refuse {bad}")
            except Problem:
                pass
        # the master's card dropped: the vertical card given for it is not used, and no line speaks of fitting a card
        # the master no longer has
        deliver.cmd_deliver(Args(film=str(folder), card_vertical=str(own)))
        res6 = deliver.cmd_deliver(Args(film=str(folder), card="none"))
        assert res6["result"]["frames"]["card"] == 0, res6["result"]
        assert "your vertical card, given for the earlier one, is not used" in res6["line"], res6["line"]
        assert "fits this one whole" not in res6["line"], res6["line"]
    finally:
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(extra)


def run():
    from si01kit import deliver
    from si01kit.out import Problem

    round5(deliver, Problem)

    work = fixtures.workdir("lay")
    try:
        lay_unit(deliver, work)
    finally:
        fixtures.cleanup(work)
    blank = "Integrated loudness:\n    I:         -70.0 LUFS\n  True peak:\n    Peak:       -inf dBFS\n"
    assert deliver.read_loudness("I: -5.0 LUFS\n[x] Summary:\n" + blank) == \
        {"integrated_lufs": -70.0, "true_peak_dbtp": None}, "a silent sound has no true peak"
    folder = fixtures.film("deliver-test", shots=4)
    card_dir = fixtures.workdir("card")
    try:
        split_still(folder / "stills", "s01.png", "red", "blue")
        split_still(folder / "stills", "s02.png", "red", "blue")
        data = json.loads((folder / "film.json").read_text())
        data["shots"][0]["vx"] = 0.0
        data["shots"][1]["vx"] = 1.0
        (folder / "film.json").write_text(json.dumps(data, indent=1))
        rows = make_cut(folder)
        cut = folder / "cut" / "cut.mp4"
        film_frames = sum(r["frames"] for r in rows)
        assert film_frames == 384 and frames(cut) == 384
        # the shot list: the cut's own cut/cut.json, and never a list that belongs to another cut
        from fractions import Fraction
        listing = folder / "cut" / "cut.json"
        want = [{"id": r["id"], "first": r["first"], "frames": r["frames"]} for r in rows]
        assert deliver.shot_map(folder, json.loads((folder / "film.json").read_text()), Fraction(24), 384) == \
            (want, [], "cut/cut.json")
        other = json.loads(listing.read_text())
        listing.write_text(json.dumps(dict(other, bytes=other["bytes"] + 1)))
        got = deliver.shot_map(folder, json.loads((folder / "film.json").read_text()), Fraction(24), 384)
        assert got[0] == want and got[2].startswith("film.json") and "another cut" in got[2], got
        listing.write_text(json.dumps(other))
        (folder / "story.md").write_text("# The story\n\nSI-01 walks the empty city until the lights answer her.\n\n"
                                         "She keeps walking.\n", encoding="utf-8")
        orders = folder / "orders"
        for oid, stage, tool, status in (("st-s01-01", "still", "seedream-5-pro", "done"),
                                         ("tk-s02-01", "take", "seedance-2.5", "done"),
                                         ("sg-s03-01", "sung", "h3-max-lip-sync", "draft")):
            (orders / f"{oid}.json").write_text(json.dumps({"id": oid, "stage": stage, "tool": tool, "route": "paste",
                                                            "count": 2, "unit": "image", "quantity": 2,
                                                            "status": status, "results": []}))
        # make's record beside a file it saved: s01's still came from the Seedream order; the other stills were
        # picked from files the kit did not make, and the Seedance take is not in the cut at all
        (folder / "stills" / "s01.json").write_text(json.dumps(
            {"order": "st-s01-01", "stage": "still", "shot": "s01", "tool": "seedream-5-pro", "route": "paste",
             "file": "stills/s01.png"}), encoding="utf-8")
        card = card_png(card_dir)

        # the master, the vertical and a teaser in one go
        res = deliver.cmd_deliver(Args(film=str(folder), card=str(card), vertical=True, teaser="8-12.5"))
        master, vertical, teaser = (folder / "out" / n for n in ("master.mp4", "vertical.mp4", "teaser.mp4"))
        assert res["result"]["frames"] == {"film": 384, "card": 96, "all": 480}, res["result"]
        assert frames(master) == 384 + 96, frames(master)
        info = probe(master)
        assert abs(float(info["format"]["duration"]) - 20.0) < 0.05, info["format"]["duration"]
        assert tags_left(master) == [], tags_left(master)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        a = next(s for s in info["streams"] if s["codec_type"] == "audio")
        assert (v["codec_name"], v["profile"], v["pix_fmt"]) == ("h264", "High", "yuv420p"), v
        assert (v["color_space"], v["color_primaries"], v["color_transfer"]) == ("bt709", "bt709", "bt709"), v
        assert (a["codec_name"], a["sample_rate"]) == ("aac", "48000"), a
        assert deliver.index_at_front(master)
        assert {0, 96, 192, 288, 384} <= set(keyframes(master)), keyframes(master)
        # the shots land on their frames, and the card comes right after the film, whole, see-through parts black
        assert colour(master, 95, 0.25) == "red" and colour(master, 96, 0.75) == "blue"
        assert colour(master, 191, 0.75) == "blue" and colour(master, 192) == "seagreen"
        assert colour(master, 383) == "goldenrod" and colour(master, 384, 0.6) == "magenta", colour(master, 384, 0.6)
        assert colour(master, 384, 0.35) == "black", colour(master, 384, 0.35)
        assert colour(master, 479, 0.6) == "magenta"
        # the sound sits where the song puts it, and the card is silent
        assert abs(first_click(master, 0.2) - 0.5) < 0.01
        assert abs(first_click(master, 15.2) - 15.5) < 0.01
        from si01kit import media
        tail = media.pcm(master, rate=8000, start=16.2, duration=3.6)
        assert max(abs(x) for x in tail) < 200, "the card should be silent"
        # the vertical: 1080x1920, every frame, shot 1 at the left edge (red), shot 2 at the right (blue)
        vinfo = next(s for s in probe(vertical)["streams"] if s["codec_type"] == "video")
        assert (int(vinfo["width"]), int(vinfo["height"])) == (1080, 1920), vinfo
        assert frames(vertical) == 480
        assert colour(vertical, 40) == "red" and colour(vertical, 140) == "blue", (colour(vertical, 40), colour(vertical, 140))
        assert colour(vertical, 250) == "seagreen" and colour(vertical, 400, 0.75) == "magenta"
        assert tags_left(vertical) == [] and deliver.index_at_front(vertical)
        assert res["result"]["vertical"]["placed"] == 2 and res["result"]["vertical"]["from"] == "cut"
        # the teaser: frames 192 to 299 of the master, starting on shot 3's first frame, the sound in step
        assert res["result"]["teaser"]["frames"] == [192, 300], res["result"]["teaser"]
        assert frames(teaser) == 108
        assert colour(teaser, 0) == "seagreen" and colour(teaser, 107) == "goldenrod"
        assert abs(first_click(teaser, 0.3) - 0.5) < 0.01, first_click(teaser, 0.3)
        assert tags_left(teaser) == []
        # the post text, for the people who watch: the title, the story's first line, and what the cut uses that a
        # tool made: s01's still traced to its Seedream order, the other stills picked from elsewhere, and nothing of
        # the Seedance order, whose take the cut does not use
        post = (folder / "out" / "post.txt").read_text(encoding="utf-8").splitlines()
        assert post[0] == "deliver-test", post
        assert "SI-01 walks the empty city until the lights answer her." in post, post
        names = deliver._tool_names()
        seedream = names.get("seedream-5-pro") or deliver._plain_name("seedream-5-pro")
        assert post[-3] == f"Some of the pictures in this video were generated with {seedream}.", post
        # the last line names the AI agent the film was built with, when the kit can tell, and links the kit
        assert post[-2] == "" and post[-1] == deliver.kit_line() and "the SI-01 kit by AgenC" in post[-1], post
        assert not any("Seedance" in x or "say so where you post" in x for x in post), post
        assert "Say where you post it that the video was generated" in res["line"], res["line"]
        assert "cannot tell what made the picture of s02, s03 and s04" in res["line"], res["line"]
        # a take that starts on a still names both tools; a fix's file counts in place of the cut's; a voice line and a
        # cue the master uses are named; a file with no record of its order is not
        made, unknown = deliver.made_with(folder, {"shots": [{"id": "s01", "still": "stills/s01.png"},
                                                            {"id": "s02", "still": "stills/s01.png"}],
                                                   "lines": [{"id": "l01", "shot": "s02", "file": "voice/l01.mp3"}]},
                                          {"cues": [{"id": "fx01", "file": "sfx/fx01.wav"}],
                                           "fixes": [{"shot": "s03", "file": "stills/s01.png",
                                                      "shot_frames": {"first": 192, "count": 96}}]})
        assert made == {"pictures": [seedream]} and unknown == {"pictures": ["s02", "s04"]}, (made, unknown)
        assert deliver.generated_line({"pictures": ["A"], "moving shots": ["B"]}, {}) == \
            "The pictures in this video were generated with A, and the moving shots with B."
        assert deliver.generated_line({}, {"pictures": ["s01"]}) == \
            "The pictures in this video were generated with [the tool you made them with]."
        assert deliver.generated_line({"pictures": ["A"], "voices": ["C"], "song": ["D"]}, {"pictures": ["s1"]}) == \
            "Some of the pictures in this video were generated with A, the voices with C, and the song with D."

        # again with nothing changed: the master is reused and keeps the card
        res2 = deliver.cmd_deliver(Args(film=str(folder)))
        assert res2["result"]["reused"] is True and res2["result"]["frames"]["card"] == 96, res2["result"]
        # an edited post text is left alone
        (folder / "out" / "post.txt").write_text("my own words\n", encoding="utf-8")
        deliver.cmd_deliver(Args(film=str(folder)))
        assert (folder / "out" / "post.txt").read_text(encoding="utf-8") == "my own words\n"
        # --card none: the master is made again without one
        res3 = deliver.cmd_deliver(Args(film=str(folder), card="none"))
        assert res3["result"]["reused"] is False and frames(master) == 384, res3["result"]
        # mistakes are plain Problems
        for bad in (dict(teaser="9-3"), dict(teaser="soon"), dict(card=str(folder / "nothing.png"))):
            try:
                deliver.cmd_deliver(Args(film=str(folder), **bad))
                raise AssertionError(f"deliver should refuse {bad}")
            except Problem:
                pass

        # ---- sound effect cues over the master's sound: each at its time, at its gain, faded in and out; the song
        # untouched outside them; the vertical and the teaser carry the same sound; the loudness read, never changed
        before = sides(master)  # the master as it was, with no cue
        sfx = folder / "sfx"
        both = "aevalsrc='0.25*sin(2*PI*{f}*t)|0.25*sin(2*PI*{f}*t)':s=48000:d=1"
        fixtures.ffmpeg("-f", "lavfi", "-i", both.format(f=3000), sfx / "fx01.wav")
        fixtures.ffmpeg("-f", "lavfi", "-i", "aevalsrc='0.2*sin(2*PI*2000*t)':s=48000:d=1", sfx / "fx02.wav")  # mono
        fixtures.ffmpeg("-f", "lavfi", "-i", both.format(f=4000), sfx / "fx06.wav")
        data = json.loads((folder / "film.json").read_text())
        data["cues"] = [
            {"id": "fx01", "sound": "a high tone", "duration": 1.0, "at": 6.3, "gain": -6.0, "file": "sfx/fx01.wav"},
            {"id": "fx02", "sound": "a mono tone", "duration": 1.0, "at": 9.25, "file": "sfx/fx02.wav"},
            {"id": "fx03", "sound": "not made yet", "duration": 2.0, "at": 3.0},
            {"id": "fx04", "sound": "made, not placed", "duration": 1.0, "file": "sfx/fx01.wav"},
            {"id": "fx05", "sound": "after the end", "duration": 1.0, "at": 30.0, "file": "sfx/fx01.wav"},
            {"id": "fx06", "sound": "over the end, loud", "duration": 1.0, "at": 15.5, "gain": 12,
             "file": "sfx/fx06.wav"}]
        (folder / "film.json").write_text(json.dumps(data, indent=1))
        res4 = deliver.cmd_deliver(Args(film=str(folder), vertical=True, teaser="5-10"))
        r4, line = res4["result"], res4["line"]
        assert r4["reused"] is False, "new cues make the master again"
        assert [c["id"] for c in r4["cues"]] == ["fx01", "fx02", "fx06"], r4["cues"]
        assert "Laid 3 sound effect cues over the song" in line and "15 ms" in line, line
        for cid, why in (("fx03", "no picked sound"), ("fx04", 'no "at" time'), ("fx05", "after the film ends"),
                         ("fx06", "runs past the end of the film"), ("fx06", "reaches full scale")):
            assert any(cid in x and why in x for x in line.splitlines()), (cid, why, line)
        rec = json.loads((folder / "out" / "deliver.json").read_text())
        six = next(c for c in rec["cues"] if c["id"] == "fx06")
        assert six["trimmed"] is True and six["clipped"] > 0 and six["end"] == 16.0, six
        assert frames(master) == 384, "the cues change no frame"
        song_l, song_r = sides(folder / "song" / "song.wav")
        left, right = sides(master)
        # each cue starts at its time, to within one frame
        for freq, at in ((3000, 6.3), (2000, 9.25)):
            found = onset(left, freq, at)
            assert abs(found - at) < FRAME, f"the cue at {at} s starts at {found:.4f} s in the master"
        # at its gain: fx01 6 dB under its file, fx02 (mono, no gain) at its file's own level on both sides
        fx1, _ = sides(sfx / "fx01.wav")
        fx2, _ = sides(sfx / "fx02.wav")
        got = 20 * math.log10(amplitude(left, 6.6, 0.4, 3000) / amplitude(fx1, 0.3, 0.4, 3000))
        assert abs(got + 6.0) < 0.2, f"fx01 is {got:.2f} dB against its file, not -6"
        for side in (left, right):
            got = 20 * math.log10(amplitude(side, 9.55, 0.4, 2000) / amplitude(fx2, 0.3, 0.4, 2000))
            assert abs(got) < 0.2, f"the mono fx02 is {got:.2f} dB against its file, not at its own level"
        # the song outside the cues: its level to 0.1 dB against the sound deliver was given (the cut's) and against
        # the master made before the cues, and not moved by a single sample against song/song.wav. (The cut made
        # above encodes the song at ffmpeg's default AAC rate, and that alone moved some of these click windows by up
        # to 0.46 dB against song.wav when we measured it, so the cut is the reference for what deliver does.)
        given = sides(cut)
        for a, b in ((0.25, 6.2), (7.4, 9.2), (10.35, 15.45)):
            t = a
            while t + 0.5 <= b:
                for side, mine in enumerate((left, right)):
                    for name, ref in (("the cut", given[side]), ("the master before the cues", before[side])):
                        diff = level_db(mine, t, 0.5) - level_db(ref, t, 0.5)
                        assert abs(diff) < 0.1, f"the song is {diff:+.3f} dB off {name} at {t:.2f} s"
                t += 0.5
        for at in (2.0, 8.0, 12.0):  # loud clicks on the first beat of a bar, away from every cue
            assert best_lag(song_l, left, at) == 0 and best_lag(song_r, right, at) == 0, f"the song moved near {at} s"
        # the vertical carries the master's sound as it is, and the teaser the same sound from its start
        assert sides(vertical) == (left, right), "the vertical's sound is not the master's"
        heard, _ = sides(teaser)
        for freq, at in ((3000, 6.3 - 5.0), (2000, 9.25 - 5.0)):
            found = onset(heard, freq, at)
            assert abs(found - at) < FRAME, f"the cue at {at} s of the teaser starts at {found:.4f} s"
        # the loudness: read, printed and recorded; never changed (the level checks above)
        loud = r4["loudness"]
        assert -40 < loud["integrated_lufs"] < 0 and -20 < loud["true_peak_dbtp"] < 3, loud
        assert f"{loud['integrated_lufs']:.1f} LUFS integrated" in line and "dBTP" in line, line
        assert rec["loudness"]["sha"] == deliver.file_sha(master) and rec["loudness"]["file"] == "out/master.mp4"
        own = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(master), "-map", "0:a:0", "-af",
                              "ebur128=peak=true", "-f", "null", "-"],
                             capture_output=True, text=True, check=True).stderr
        summary = own[own.rfind("Summary:"):]
        assert float(re.search(r"I:\s*(-?[\d.]+) LUFS", summary).group(1)) == loud["integrated_lufs"], summary
        assert rec["teaser"]["loudness"]["integrated_lufs"] is not None and "Its loudness:" in line, rec["teaser"]
        # nothing changed: the master is kept with its cues and its reading; a new gain makes it again
        again = deliver.cmd_deliver(Args(film=str(folder)))
        assert again["result"]["reused"] is True, again["result"]
        assert "Its sound carries 3 sound effect cues" in again["line"], again["line"]
        assert again["result"]["loudness"] == loud
        data["cues"][0]["gain"] = -12.0
        (folder / "film.json").write_text(json.dumps(data, indent=1))
        res5 = deliver.cmd_deliver(Args(film=str(folder), card=str(card)))  # with the end card after the cues
        assert res5["result"]["reused"] is False and res5["result"]["frames"]["all"] == 480, res5["result"]
        assert frames(master) == 480 and colour(master, 479, 0.6) == "magenta"
        left, right = sides(master)
        got = 20 * math.log10(amplitude(left, 6.6, 0.4, 3000) / amplitude(fx1, 0.3, 0.4, 3000))
        assert abs(got + 12.0) < 0.2, f"fx01 is {got:.2f} dB against its file, not -12"
        assert abs(onset(left, 2000, 9.25) - 9.25) < FRAME
        card_part = left[int(16.2 * RATE):] + right[int(16.2 * RATE):]
        assert max(abs(x) for x in card_part) < 200, "the card should be silent"
        # a cue that cannot be laid as written is a plain Problem, before anything is made
        for change in ({"at": "soon"}, {"at": -1}, {"gain": "loud"}, {"file": "sfx/gone.wav"}):
            bad = json.loads(json.dumps(data))
            bad["cues"][0].update(change)
            (folder / "film.json").write_text(json.dumps(bad, indent=1))
            try:
                deliver.cmd_deliver(Args(film=str(folder)))
                raise AssertionError(f"deliver should refuse the cue {change}")
            except Problem as exc:
                assert "fx01" in str(exc), exc
        # a frame in film.json that cannot be read is a plain Problem, as the cut gives it, never a traceback
        for change in ({"fps": "twenty-four"}, {"fps": "24/0"}, {"width": "wide"}, {"height": None}):
            bad = json.loads(json.dumps(data))
            bad["frame"].update(change)
            (folder / "film.json").write_text(json.dumps(bad, indent=1))
            try:
                deliver.cmd_deliver(Args(film=str(folder)))
                raise AssertionError(f"deliver should refuse the frame {change}")
            except Problem as exc:
                assert "fps" in str(exc) or "frame" in str(exc), exc
        (folder / "film.json").write_text(json.dumps(data, indent=1))

        # a filter graph too long for a command line goes through a file
        long = ["[0:v]" + ",".join(["null"] * 4000) + "[v]"]
        out_long = folder / "out" / "long.mp4"
        deliver.run_graph(["-i", str(cut)], long, ["-map", "[v]", "-frames:v", "3", str(out_long)], "a long graph",
                          folder / "out" / "long-graph.txt")
        assert frames(out_long) == 3 and (folder / "out" / "long-graph.txt").exists()
        words = folder / "cut" / "words.mp4"
        words.write_bytes(cut.read_bytes())
        old = cut.stat().st_mtime - 60
        os.utime(words, (old, old))
        try:
            deliver.cmd_deliver(Args(film=str(folder)))
            raise AssertionError("deliver should refuse words drawn on an older cut")
        except Problem as exc:
            assert "older cut" in str(exc)
    finally:
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(card_dir)
