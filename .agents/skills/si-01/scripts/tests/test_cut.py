"""The cut, measured from the files it writes.

A board cut where one shot has no picture (it gets a card), the cut refusing that same board, then the full cut: a take
from frame 0, a sung take entered 3 frames in, a still held, and a 30 fps portrait take entered 2 frames in that runs
out early and keeps its own sound. For both cuts: the total frame count, every shot's first frame coming from that
shot and the frame before it from the shot before, and the shot list. Also: the take's sound over the song, faded in
and out over 15 ms and measured sample by sample with the song untouched around it, a mono take's sound laid on both
sides at its own level, the review copy, and the checks that run before any frame is made (overlap, gap, an enter
past a take's end).
"""

from __future__ import annotations

import json
import math
import shutil
import sys
import wave
from array import array
from pathlib import Path

import fixtures

W, H = 160, 90  # every picture comparison is made on frames scaled to this size
COLOURS = {"s01": (70, 130, 180), "s02": (139, 0, 0), "s03": (46, 139, 87), "s04": (218, 165, 32)}  # the stills


class Args:
    def __init__(self, **kw):
        self.film, self.board, self.review = None, False, False
        self.__dict__.update(kw)


def decode(path, vf: str = "") -> list:
    """Every frame of a file, scaled small, as RGB bytes. Video is read as BT.709, as the cut treats it."""
    from si01kit import media

    chain = (vf + "," if vf else "") + f"scale={W}:{H}:flags=area:in_color_matrix=bt709:in_range=tv,format=rgb24"
    res = media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(path), "-map", "0:v:0",
                     "-vf", chain, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], what="decoding for the test")
    size = W * H * 3
    return [res.stdout[i:i + size] for i in range(0, len(res.stdout) - size + 1, size)]


def mad(a: bytes, b: bytes, box=None) -> float:
    """Mean absolute difference of two small frames, over the whole frame or a box (x0, y0, x1, y1)."""
    if box is None:
        return sum(abs(x - y) for x, y in zip(a, b)) / len(a)
    x0, y0, x1, y1 = box
    total = n = 0
    for y in range(y0, y1):
        row = (y * W + x0) * 3, (y * W + x1) * 3
        total += sum(abs(p - q) for p, q in zip(a[row[0]:row[1]], b[row[0]:row[1]]))
        n += row[1] - row[0]
    return total / n


def mean_rgb(frame: bytes) -> tuple:
    n = len(frame) // 3
    return tuple(sum(frame[c::3]) / n for c in range(3))


def near(frame: bytes, rgb: tuple, tol: float = 10.0) -> bool:
    return all(abs(m - c) <= tol for m, c in zip(mean_rgb(frame), rgb))


def best(frame: bytes, source: list, want: int, around: int = 1) -> None:
    """The frame must match source[want] better than any neighbouring source frame, and clearly."""
    span = range(max(0, want - around), min(len(source), want + around + 1))
    scores = sorted((mad(frame, source[i]), i) for i in span)
    assert scores[0][1] == want, f"wanted source frame {want}, matched {scores}"
    if len(scores) > 1:
        assert scores[0][0] < 0.7 * scores[1][0], f"source frame {want} is not a clear match: {scores}"


def tone(samples, rate: int, freq: float) -> float:
    """Power at one frequency (Goertzel), per sample."""
    k = 2 * math.cos(2 * math.pi * freq / rate)
    s1 = s2 = 0.0
    for x in samples:
        s1, s2 = x + k * s1 - s2, s1
    return (s1 * s1 + s2 * s2 - k * s1 * s2) / max(1, len(samples)) ** 2


def wav_samples(path) -> array:
    """Every sample of a 48 kHz 16-bit stereo WAV, both sides interleaved."""
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (2, 2, 48000), path
        out = array("h")
        out.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        out.byteswap()
    return out


def fade_unit(cut) -> None:
    """fade_ends on made-up samples: straight lines from 0 to full over 15 ms and back to 0, both sides alike,
    nothing outside the range touched."""
    ramp = round(cut.FADE * cut.RATE)
    assert ramp == 720, ramp
    a = array("h", [10000, -10000] * 2000)
    cut.fade_ends(a, 0, 2000)
    left = a[0::2]
    assert left[0] == 0 and left[1999] == 0, (left[0], left[1999])
    assert all(abs(left[k] - 10000 * k / 720) <= 0.5 for k in range(720)), "the fade in is not a straight line"
    assert all(abs(left[1999 - k] - 10000 * k / 720) <= 0.5 for k in range(720)), "the fade out is not a straight line"
    assert set(left[720:1280]) == {10000}, "the middle is not at full level"
    assert all(a[2 * k + 1] == -a[2 * k] for k in range(2000)), "the two sides are not faded alike"
    short = array("h", [9000] * 2000)  # 1000 frames, under 30 ms: it rises and falls without reaching full level
    cut.fade_ends(short, 0, 1000)
    assert short[0] == 0 and short[-1] == 0 and 6000 < max(short) <= 6250, max(short)
    part = array("h", [1000] * 6000)
    cut.fade_ends(part, 1000, 2500)
    assert set(part[:2000]) == {1000} and set(part[5000:]) == {1000}, "frames outside the range were changed"
    assert part[2000] == part[2001] == 0 and part[4998] == part[4999] == 0, "the range does not start and end at 0"


def take_sound_fades(cut, folder, data, work) -> None:
    """s04 keeps its take's sound: what the cut encodes is the song with the take's own samples added, faded in over
    15 ms where s04 starts and out over 15 ms where the take's sound runs out, and the song untouched to the sample
    everywhere else."""
    pieces, _notes = cut.plan(folder, data)
    exact = cut.frame_spec(data)[3]
    p4 = next(p for p in pieces if p.id == "s04")
    a0, n = 288 * 2000, 96 * 2000  # s04's first frame and its length, in samples at 48 kHz
    raw, first, last = cut._take_part(p4, n, exact)
    faded = cut._take_sound(p4, n, exact)
    assert first == 0 and abs((a0 + last) / 48000 - 14.917) < 0.02, (first, last)  # its sound runs out at 14.92 s
    for k in range(n):
        gain = min(1.0, (k - first) / 720, (last - 1 - k) / 720) if first <= k < last else 0.0
        for i in (2 * k, 2 * k + 1):
            assert faded[i] == int(round(raw[i] * gain)), (k, raw[i], faded[i], gain)
    full = max(abs(x) for x in raw[0:2 * 4000])
    assert full > 1000, "the take's tone is not in its sound"
    assert max(abs(x) for x in raw[0:2 * 96]) > 0.5 * full, "the take's sound does not start at full level"
    assert max(abs(x) for x in faded[0:2 * 96]) < 0.2 * full, "no fade in where s04 starts"
    assert max(abs(x) for x in faded[2 * (last - 96):2 * last]) < 0.2 * full, "no fade out where its sound ends"
    sound, _said = cut._sound(folder / "song" / "song.wav", pieces, 768000, exact, work)
    song, mixed = wav_samples(cut._plain_wav(folder / "song" / "song.wav", work)), wav_samples(sound)
    assert len(mixed) == 2 * 768000 and mixed[:2 * a0] == song[:2 * a0], "the song changed before s04"
    assert max(abs(x) for x in mixed) < 32767, "the test film should not reach full scale"
    assert all(mixed[2 * a0 + i] == song[2 * a0 + i] + faded[i] for i in range(2 * n)), \
        "s04's sound is not the song plus the take's faded sound"


def mono_take_level(cut, media, folder, data, work) -> None:
    """A mono take that keeps its sound (s03 here, in a copy of the board): each of its samples goes to both sides at
    its own level. ffmpeg's own step from mono to stereo (-ac 2) would lay it 3 dB lower, at 0.71 times."""
    tone_wav = work / "mono-tone.wav"
    fixtures.ffmpeg("-f", "lavfi", "-i", "sine=frequency=500:sample_rate=48000:duration=3", "-ac", "1", tone_wav)
    fixtures.take(folder / "takes", "s03-mono.mp4", seconds=3.0, audio_from=tone_wav)
    trial = json.loads(json.dumps(data))
    next(s for s in trial["shots"] if s["id"] == "s03").update(kind="shot", take="takes/s03-mono.mp4", enter=0,
                                                                 keep_audio=True)
    pieces, _notes = cut.plan(folder, trial)
    p3 = next(p for p in pieces if p.id == "s03")
    assert p3.use == "take" and p3.facts["channels"] == 1, (p3.use, p3.facts)
    exact = cut.frame_spec(trial)[3]
    a0, n = 192 * 2000, 96 * 2000  # s03's first frame and its length, in samples at 48 kHz
    raw, first, last = cut._take_part(p3, n, exact)
    assert first == 0 and abs(last - 3 * 48000) < 2400, (first, last)  # the take's 3 s of sound, then silence
    assert raw[0::2] == raw[1::2], "a mono take's sound is not the same on both sides"
    own = media.pcm(folder / "takes" / "s03-mono.mp4", 48000)  # the take's own mono samples
    mid = slice(4800, last - 4800)
    laid_peak, own_peak = max(abs(x) for x in raw[0::2][mid]), max(abs(x) for x in own[mid])
    assert own_peak > 3000 and abs(laid_peak - own_peak) <= 1, (laid_peak, own_peak)  # its own level, not 0.71 times
    faded = cut._take_sound(p3, n, exact)
    sound, _said = cut._sound(folder / "song" / "song.wav", pieces, 768000, exact, work)
    song, mixed = wav_samples(cut._plain_wav(folder / "song" / "song.wav", work)), wav_samples(sound)
    assert mixed[:2 * a0] == song[:2 * a0], "the song changed before s03"
    assert all(mixed[2 * a0 + i] == song[2 * a0 + i] + faded[i] for i in range(2 * n)), \
        "s03's sound is not the song plus its mono take's sound on both sides"


def windows_lines(cut, media) -> None:
    """A card's lines reach drawtext with \\n line ends on every system: with Path.write_text made to write \\r\\n as
    Windows does (where newline is not given), the card is the same picture, and its lines are not spaced twice."""
    import tempfile
    real = Path.write_text

    def crlf(self, data, encoding=None, errors=None, newline=None):
        if newline is None:
            data = data.replace("\n", "\r\n")
        return real(self, data, encoding=encoding, errors=errors, newline=newline)

    if "drawtext" not in media.filters():
        return
    work = Path(tempfile.mkdtemp(prefix="si01-test-cut-lines-"))
    try:
        fonts = cut._fonts(work)
        if fonts is None:
            return
        p = cut.Piece(id="s07", kind="still", use="card", first=0, frames=1, section="chorus",
                      scene="She crosses the empty square at dawn, the lamps going out one by one behind her as she "
                            "walks toward the harbour wall and the sea beyond it.",
                      line="hello world I saw the worst of you, and I stayed")
        plain = cut._draw_card(work, 1, p, 640, 360, fonts["sans"]).read_bytes()
        Path.write_text = crlf
        try:
            windows = cut._draw_card(work, 2, p, 640, 360, fonts["sans"]).read_bytes()
        finally:
            Path.write_text = real
        assert windows == plain, "a card drawn with Windows line ends should be the same picture"
    finally:
        Path.write_text = real
        shutil.rmtree(work, ignore_errors=True)


def picture_formats(cut) -> None:
    """A palette PNG keeps its colours (swscale reads a palette with its own matrix unless it is unpacked first), and
    a see-through PNG's see-through part is black, as deliver and fix make it, whatever colour the file stores there."""
    work = fixtures.workdir("cut-formats")
    try:
        palette = work / "palette.png"
        fixtures.ffmpeg("-f", "lavfi", "-i", "color=c=0x1ec83c:s=320x180:d=1", "-frames:v", "1", "-pix_fmt", "pal8",
                        palette)
        frame = decode(palette, cut._vf(cut._facts(palette), W, H))[0]
        assert near(frame, (30, 200, 60), 8), mean_rgb(frame)
        see = work / "see-through.png"  # the left half dark red, the right half white under a fully clear alpha
        fixtures.ffmpeg("-f", "lavfi", "-i", "color=c=white:s=320x180:d=1", "-vf",
                        "format=rgba,geq=r='if(lt(X,160),139,255)':g='if(lt(X,160),0,255)':b='if(lt(X,160),0,255)'"
                        ":a='if(lt(X,160),255,0)'", "-frames:v", "1", see)
        frame = decode(see, cut._vf(cut._facts(see), W, H))[0]
        left, right = (mean_rgb(b"".join(frame[(y * W + x0) * 3:(y * W + x0 + W // 2 - 4) * 3] for y in range(H)))
                       for x0 in (0, W // 2 + 4))
        assert all(abs(a - b) <= 8 for a, b in zip(left, (139, 0, 0))), left
        assert max(right) < 20, f"the see-through half should be black, not the colour stored under it: {right}"
    finally:
        fixtures.cleanup(work)


def run():
    from si01kit import cut, film, media
    from si01kit.out import Problem

    fade_unit(cut)
    windows_lines(cut, media)
    picture_formats(cut)
    folder = fixtures.film("cut-test", shots=4)  # 16 s at 24 fps: four shots of 96 frames
    try:
        # ---------------------------------------------------------------- the board cut: s03 has no picture
        data = film.load(folder)
        s03 = film.shot(data, "s03")
        s03.update(still="", take="", section="chorus", scene="She turns to the window as the city lights come up.",
                   line="hello world I saw the worst of you")
        film.save(folder, data)
        res = cut.cmd_cut(Args(film=str(folder), board=True))
        board = folder / "cut" / "board.mp4"
        assert res["result"]["frames"] == 384 and board.exists(), res
        assert media.info(board)["frames"] == 384, media.info(board)
        assert media.count_frames(board) == 384
        shots = json.loads((folder / "cut" / "board.json").read_text())["shots"]
        assert [s["use"] for s in shots] == ["still", "still", "card", "still"], shots
        assert [(s["first"], s["frames"]) for s in shots] == [(0, 96), (96, 96), (192, 96), (288, 96)], shots
        assert not (folder / "cut" / "cut.mp4").exists(), "the board cut must not write the cut"
        frames = decode(board)
        assert len(frames) == 384, len(frames)
        for sid, first in (("s01", 0), ("s02", 96), ("s04", 288)):
            assert near(frames[first], COLOURS[sid]), (sid, mean_rgb(frames[first]))
            assert near(frames[first + 95], COLOURS[sid]), (sid, mean_rgb(frames[first + 95]))
        card = frames[192]
        assert max(mean_rgb(card)) < 40, f"the card is not dark: {mean_rgb(card)}"
        assert mad(card, frames[287]) < 1.0, "the card changes inside its shot"
        if "drawtext" in media.filters():
            assert max(card) > 150, "the card has no words on it"
        assert near(frames[95], COLOURS["s01"]) and near(frames[191], COLOURS["s02"]), "a frame before a cut is wrong"
        assert max(mean_rgb(frames[287])) < 40 and near(frames[288], COLOURS["s04"]), "the cut after the card moved"

        # ---------------------------------------------------------------- the cut refuses a shot with no picture
        try:
            cut.cmd_cut(Args(film=str(folder)))
            raise AssertionError("the cut must refuse a shot with no still or take")
        except Problem as exc:
            assert "s03" in str(exc) and "--board" in str(exc), exc

        # ---------------------------------------------------------------- the full cut
        sine = folder / "sfx" / "tone.wav"
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000:duration=3", "-ac", "2", sine)
        fixtures.take(folder / "takes", "s04-portrait.mp4", seconds=3.0, fps=30, audio_from=sine, size="1080x1920")
        data = film.load(folder)
        by_id = {s["id"]: s for s in data["shots"]}
        by_id["s02"].update(kind="sung", enter=3)
        by_id["s03"].update(kind="still", still="stills/s03.png")
        by_id["s04"].update(kind="shot", take="takes/s04-portrait.mp4", enter=2, keep_audio=True)
        film.save(folder, data)
        res = cut.cmd_cut(Args(film=str(folder), review=True))
        video, review = folder / "cut" / "cut.mp4", folder / "cut" / "review.mp4"
        assert res["result"]["frames"] == 384 and video.exists() and review.exists(), res
        info = media.info(video)
        assert info["frames"] == 384 and media.count_frames(video) == 384, info
        assert (info["width"], info["height"], info["fps"]) == (1920, 1080, 24.0), info
        assert info["vcodec"] == "h264" and info["acodec"] == "aac" and info["color_space"] == "bt709", info
        assert abs(info["aduration"] - 16.0) < 0.05, f"the sound is {info['aduration']} s, the picture 16 s"
        assert not info["tags"].get("title") and not info["tags"].get("comment"), info["tags"]

        listing = json.loads((folder / "cut" / "cut.json").read_text())
        rows = {s["id"]: s for s in listing["shots"]}
        assert listing["frames"] == 384 and listing["video"] == "cut/cut.mp4", listing
        assert [rows[k]["use"] for k in ("s01", "s02", "s03", "s04")] == ["take", "take", "still", "take"], rows
        assert [rows[k]["enter"] for k in ("s01", "s02", "s04")] == [0, 3, 2], rows
        spans = [(rows[k]["first"], rows[k]["frames"]) for k in sorted(rows)]
        assert spans == [(0, 96), (96, 96), (192, 96), (288, 96)], spans
        assert rows["s04"]["source"] == "takes/s04-portrait.mp4" and rows["s04"]["keep_audio"] is True, rows["s04"]

        take = decode(folder / "takes" / "s01.mp4", "fps=24")  # s01 and s02 use the same made-up take
        portrait = decode(folder / "takes" / "s04-portrait.mp4", "fps=24,crop=iw:iw*9/16")
        assert len(take) == 108 and len(portrait) == 72, (len(take), len(portrait))
        held = 96 - (len(portrait) - 2)
        assert rows["s04"]["held"] == held == 26, rows["s04"]
        assert any("s04" in n and "held" in n for n in res["result"]["notes"]), res["result"]["notes"]
        frames = decode(video)
        assert len(frames) == 384, len(frames)
        best(frames[0], take, 0)              # s01 from its take's frame 0
        best(frames[95], take, 95)            # s01's last frame, just before the cut
        best(frames[96], take, 3)             # s02 entered 3 frames in
        best(frames[191], take, 98)           # s02's last frame
        assert near(frames[192], COLOURS["s03"]) and near(frames[287], COLOURS["s03"]), mean_rgb(frames[192])
        best(frames[288], portrait, 2)        # s04 entered 2 frames in, after the rate change
        best(frames[288 + 69], portrait, 71)  # its last real frame
        best(frames[383], portrait, 71)       # then held to the end
        assert mad(frames[358], frames[383]) < 1.0, "the held frame changes"

        # the take's own sound is over the song in s04's range only (its sound runs out at 14.92 s)
        inside = tone(media.pcm(video, 8000, 12.5, 0.5), 8000, 1000)
        before = tone(media.pcm(video, 8000, 10.0, 0.5), 8000, 1000)
        after = tone(media.pcm(video, 8000, 15.3, 0.5), 8000, 1000)
        assert inside > 50 * max(before, after, 1e-9), (inside, before, after)
        work = fixtures.workdir("cut-sound")
        try:
            take_sound_fades(cut, folder, film.load(folder), work)
            mono_take_level(cut, media, folder, film.load(folder), work)
        finally:
            fixtures.cleanup(work)

        # the review copy: the same frames, with words at the top left only
        seen = decode(review)
        assert len(seen) == 384 and media.info(review)["frames"] == 384, len(seen)
        assert media.info(review)["has_audio"], "the review copy has no sound"
        for i in (10, 100, 300):
            assert mad(seen[i], frames[i], (0, 0, 40, 18)) > 8, f"no words at the top left of review frame {i}"
            assert mad(seen[i], frames[i], (80, 45, 160, 90)) < 4, f"review frame {i} differs from the cut"

        # the state and the log
        assert res["files"] and all(p.endswith(("cut.mp4", "cut.json", "review.mp4")) for p in res["files"]), res
        assert "Made the cut, cut/cut.mp4" in (folder / "notes.md").read_text()
        assert listing["bytes"] == video.stat().st_size, listing["bytes"]
        assert not list((folder / "cut").glob(".work-*")), "the work folder was left behind"

        # --review given and the review copy fails: the old one goes, and the person is not told to add --review
        def no_review(*args, **kw):
            raise Problem("the drawing stopped")

        real_review = cut._review
        cut._review = no_review
        try:
            notes = cut.cmd_cut(Args(film=str(folder), review=True))["result"]["notes"]
        finally:
            cut._review = real_review
        assert not review.exists() and any("could not be made: the drawing stopped" in n for n in notes), notes
        assert not any("Add --review" in n for n in notes), notes

        # ---------------------------------------------------------------- checks before anything renders
        data = film.load(folder)
        overlap = json.loads(json.dumps(data))
        overlap["shots"][1]["start"] = 3.5
        try:
            cut.plan(folder, overlap)
            raise AssertionError("overlapping shots must be refused")
        except Problem as exc:
            assert "s02" in str(exc) and "s01" in str(exc), exc
        gap = json.loads(json.dumps(data))
        gap["shots"][1]["start"] = 4.5
        pieces, notes = cut.plan(folder, gap)
        gaps = [p for p in pieces if p.use == "gap"]
        assert [(p.first, p.frames, p.after, p.before) for p in gaps] == [(96, 12, "s01", "s02")], gaps
        assert any("black" in n for n in notes), notes
        for broken in (float("nan"), float("inf"), "1e999"):  # a hand edit JSON readers let through: a Problem
            for field, said in (("end", "s02 runs from"), ("enter", "s02 has enter")):
                odd = json.loads(json.dumps(data))
                odd["shots"][1][field] = broken
                try:
                    cut.plan(folder, odd)
                    raise AssertionError(f"{field} {broken!r} must be refused")
                except Problem as exc:
                    assert said in str(exc), exc
        late = json.loads(json.dumps(data))
        late["shots"][0]["enter"] = 500
        try:
            cut.plan(folder, late)
            raise AssertionError("an enter past the take's end must be refused")
        except Problem as exc:
            assert "enter" in str(exc), exc
        assert cut.frame_of(4.0, 24) == 96 and cut.frame_of(0.02, 24) == 0
    finally:
        fixtures.cleanup(folder.parent)
