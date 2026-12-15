"""fix: one shot of a delivered master replaced; every frame outside the range encoded again is proven unchanged.

The film folder's path holds a quote and a colon, so the words file must survive ffmpeg's filter escaping. The
master carries words (cut/words.ass drawn on the cut), and a fixed shot gets them drawn again at their own times.
Two fixes in a row: a still over shot 2, then a short take over shot 3 that enters 2 frames in and runs out early.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import fixtures
from test_deliver import Args, colour, frames, make_cut

ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 640
PlayResY: 360
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Low,DejaVu Sans,48,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,2,10,10,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:04.50,0:00:07.00,Low,,0,0,0,,HELLO WORLD
"""


def hashes(path: Path) -> list:
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
                          "-f", "framemd5", "-"], capture_output=True, check=True)
    return [ln.split(",")[-1].strip() for ln in res.stdout.decode().splitlines() if ln and not ln.startswith("#")]


def sound(path: Path) -> str:
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a", "-c", "copy", "-f", "md5", "-"],
                         capture_output=True, check=True)
    return res.stdout.decode().strip()


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def band_peak(path: Path, index: int, top: float = 0.75, bottom: float = 1.0) -> int:
    """The brightest pixel in a band of one frame (by default its bottom quarter, where the words sit)."""
    vf = f"select='eq(n,{index})',crop=iw:ih*{bottom - top}:0:ih*{top},format=gray"
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", vf, "-frames:v", "1", "-f", "rawvideo",
                          "-"], capture_output=True, check=True)
    assert res.stdout, f"no frame {index} in {path}"
    return max(res.stdout)


def still_frame(src: Path, index: int, out: Path, select: bool = True, cover: str = "") -> Path:
    vf = (f"select='eq(n,{index})'," if select else "") + (cover or "null")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vf, "-frames:v", "1", str(out)],
                   capture_output=True, check=True)
    return out


def psnr(a: Path, b: Path) -> float:
    res = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(a), "-i", str(b), "-lavfi", "psnr", "-f", "null", "-"],
                         capture_output=True)
    text = res.stderr.decode()
    value = text.rsplit("average:", 1)[1].split()[0]
    return 99.0 if value == "inf" else float(value)


def drawtext_case():
    """An ffmpeg without libass: the words step draws with drawtext, and so do the fix and the vertical."""
    from si01kit import deliver, fix, media, words

    folder = fixtures.film("fix-drawtext", shots=4)
    extra = fixtures.workdir("fix-drawtext-new")
    real = media.filters
    try:
        make_cut(folder)
        no_libass = frozenset(real()) - {"subtitles", "ass"}
        media.filters = lambda: no_libass

        class Ask:
            film, style, renderer = str(folder), "", ""

        words.cmd_words(Ask)
        assert json.loads((folder / "cut" / "words.json").read_text())["drawn_with"] == "drawtext"
        deliver.cmd_deliver(Args(film=str(folder)))
        master = folder / "out" / "master.mp4"
        res = fix.cmd_fix(Args(film=str(folder), shot="s02", file=str(fixtures.still(extra, "navy.png", "navy"))))
        r = res["result"]
        assert r["words"] is True and "drawtext" in res["line"], res["line"]
        before, after = hashes(folder / r["kept"]), hashes(master)
        assert all(before[i] == after[i] for i in range(len(before)) if not 96 <= i <= 191)
        assert colour(master, 130) == "navy"
        assert band_peak(master, 100) > 150, "the song map's words are up at 4.2 s"
        assert band_peak(master, 130) < 100, "and gone by 5.4 s"
        v = deliver.cmd_deliver(Args(film=str(folder), vertical=True))
        assert v["result"]["vertical"]["words"] is True and "(drawtext)" in v["line"], v["line"]
        vertical = folder / "out" / "vertical.mp4"
        assert band_peak(vertical, 100, 0.8, 0.95) > 150 and band_peak(vertical, 130, 0.8, 0.95) < 100
    finally:
        media.filters = real
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(extra)


def run():
    from si01kit import deliver

    tall = deliver.VERTICAL
    deliver.VERTICAL = (270, 480)  # the vertical's own size is deliver's test; a small one keeps this test quick
    try:
        stale_case()
        older_case()
        counting_case()
        drawtext_case()
        main_case()
    finally:
        deliver.VERTICAL = tall


def counting_case():
    """The frames a take gives a shot are counted as the cut counts them: brought to the film's rate first, then
    `enter` of those frames skipped. And the frames are hashed and counted on an ffmpeg older than 5.1, which knows
    -vsync but not -fps_mode."""
    from fractions import Fraction

    from si01kit import fix, media
    from si01kit.out import Problem

    extra = fixtures.workdir("fix-count")
    real = media.run
    try:
        thirty = fixtures.take(extra, "thirty.mp4", seconds=3.0, fps=30, size="320x180")
        film_fps = Fraction(24)
        assert fix._usable_frames(thirty, 0, film_fps) == 72
        assert fix._usable_frames(thirty, 3, film_fps) == 69, "enter counts frames at the film's rate, as in the cut"
        assert fix._usable_frames(thirty, 7, film_fps) == 65
        new_hashes = fix.frame_hashes(thirty)
        assert len(new_hashes) == 90, len(new_hashes)

        def old_run(cmd, *args, **kw):
            if "-fps_mode" in [str(c) for c in cmd]:
                raise Problem("ffmpeg could not finish hashing the frames: Unrecognized option 'fps_mode'. / Error "
                              "splitting the argument list: Option not found")
            return real(cmd, *args, **kw)

        media.run = old_run
        assert fix.frame_hashes(thirty) == new_hashes
        assert fix._usable_frames(thirty, 3, film_fps) == 69
    finally:
        media.run = real
        fixtures.cleanup(extra)


def stale_case():
    """What a fix leaves showing the old shot, and the deliver that makes it again as it was: the vertical always; a
    teaser and the vertical teaser when their span meets the frames encoded again, a --teaser auto teaser named auto
    again; the poster when it came from those frames, asked the same way, else brought up to date in the record.
    And a fixed still loses the "source" that told how the old still was made."""
    from si01kit import film, fix

    work = fixtures.workdir("fix-stale")
    try:
        out = work / "out"
        out.mkdir()
        for name in ("vertical.mp4", "teaser.mp4", "teaser-vertical.mp4", "poster.jpg"):
            (out / name).write_bytes(b"x")

        def rec(**more):
            base = {"master_sha": "new", "teaser": {"frames": [100, 400], "from": 4.167, "to": 16.667,
                                                    "fades": [0.02, 0.5], "auto": {"hook": {"how": "hook"}}},
                    "teaser_vertical": {"frames": [100, 400]},
                    "poster": {"frame": 150, "asked": "auto", "master_sha": "old"}}
            base.update(more)
            return base

        r = rec()
        stale, flags = fix._stale(out, r, 96, 192)
        assert stale == ["vertical.mp4", "teaser.mp4", "teaser-vertical.mp4", "poster.jpg"], stale
        assert flags == " --vertical --teaser auto --poster auto", flags
        assert r["poster"]["master_sha"] == "old", "a poster from the fixed frames is made again, not relabelled"
        r = rec()
        stale, flags = fix._stale(out, r, 400, 480)  # after the teaser: only the vertical shows the old shot
        assert stale == ["vertical.mp4"] and flags == " --vertical", (stale, flags)
        assert r["poster"]["master_sha"] == "new", "a poster from elsewhere is the fixed master's too"
        r = rec(teaser={"frames": [100, 400], "from": 4.0, "to": 16.5, "fades": [0.25, 0.5]},
                poster={"frame": 120, "asked": 5.0, "master_sha": "old"})
        stale, flags = fix._stale(out, r, 96, 192)
        assert flags == " --vertical --teaser 4-16.5 --poster 5", flags
        (out / "vertical.mp4").unlink()
        (out / "teaser.mp4").unlink()
        stale, flags = fix._stale(out, rec(), 96, 192)  # the vertical teaser alone still needs both options
        assert stale == ["teaser-vertical.mp4", "poster.jpg"] and flags == " --vertical --teaser auto --poster auto"
        assert fix._names(["a.mp4", "b.mp4", "c.jpg"]) == "out/a.mp4, out/b.mp4 and out/c.jpg"
    finally:
        fixtures.cleanup(work)

    folder = fixtures.film("fix-source", shots=2)
    try:
        data = film.load(folder)
        s = data["shots"][0]
        s.update(kind="still", source={"file": "stills/s02.png", "crop": [0, 0, 960, 540], "size": [1920, 1080]})
        film.save(folder, data)
        new = fixtures.still(folder / "stills", "s01-fix-1.png", "purple")
        where, slot, _note = fix._pick(folder, data, s, new)
        shot = film.load(folder)["shots"][0]
        assert (where, slot) == ("stills/s01-fix-1.png", "still") and shot["still"] == where, shot
        assert "source" not in shot, f"the fixed still keeps a stale source: {shot.get('source')}"
    finally:
        fixtures.cleanup(folder.parent)


def older_case():
    """After a fix, only the files that show the fixed shot are called older: by fix, by deliver and on the page."""
    from si01kit import deliver, film, fix, studio

    folder = fixtures.film("fix-older", shots=4)
    extra = fixtures.workdir("fix-older-new")
    try:
        make_cut(folder)
        shutil.copy(folder / "cut" / "cut.mp4", folder / "cut" / "words.mp4")
        f = str(folder)
        deliver.cmd_deliver(Args(film=f, vertical=True, teaser="1-3", poster="2"))  # all of it in shot 1
        page = studio.Studio(folder)

        def marked() -> dict:
            media = page._media(film.load(folder))
            return {k: media[k].get("stale", "") for k in ("cut", "words", "vertical", "teaser", "teaser_vertical",
                                                           "poster") if media[k].get("stale")}

        assert marked() == {}, marked()
        res = fix.cmd_fix(Args(film=f, shot="s02", file=str(fixtures.still(extra, "navy.png", "navy"))))
        assert res["result"]["stale"] == ["vertical.mp4"], res["result"]
        assert deliver.stale_files(deliver.read_record(folder)) == {"vertical.mp4": "fix"}, deliver.read_record(folder)
        found = marked()
        assert "before its fix" in found["vertical"] and not {"teaser", "teaser_vertical", "poster"} & set(found), found
        assert ("cut" in found) == ("words" in found), f"the words are drawn on that cut: {found}"
        res = deliver.cmd_deliver(Args(film=f, vertical=True))
        assert "teaser" not in res["line"] and deliver.stale_files(deliver.read_record(folder)) == {}, res["line"]
        assert not {"vertical", "teaser", "teaser_vertical", "poster"} & set(marked()), marked()
        # a fix of the shot they all show, and a deliver that makes one of them again: the rest are still named
        res = fix.cmd_fix(Args(film=f, shot="s01", file=str(fixtures.still(extra, "olive.png", "olive"))))
        assert res["result"]["stale"] == ["vertical.mp4", "teaser.mp4", "teaser-vertical.mp4", "poster.jpg"], res
        res = deliver.cmd_deliver(Args(film=f, poster="2"))
        assert ("out/vertical.mp4, out/teaser.mp4 and out/teaser-vertical.mp4 still show a shot as it was before its "
                "fix: make them again with --vertical, --teaser auto (or A-B) and --vertical with the teaser"
                in res["line"]), res["line"]
        found = marked()
        assert "poster" not in found and {"vertical", "teaser", "teaser_vertical"} <= set(found), found
        # a pick newer than the cut: the words are drawn on that cut, so both are older
        os.utime(folder / film.load(folder)["shots"][2]["take"])
        found = marked()
        assert "picked after this cut" in found["cut"] and "older than a pick" in found["words"], found
    finally:
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(extra)


def main_case():
    from si01kit import deliver, fix
    from si01kit.out import Problem

    folder = fixtures.film("fix-it's:here-100%", shots=4)
    extra = fixtures.workdir("fix-new")
    try:
        assert "'" in str(folder) and ":" in str(folder) and "%" in str(folder)  # the segment muxer reads every %
        make_cut(folder)
        # the words layer, drawn on the cut the way the words step does it
        cut = folder / "cut"
        (cut / "words.ass").write_text(ASS, encoding="utf-8")
        fixtures.ffmpeg("-i", cut / "cut.mp4", "-vf", f"subtitles=filename={deliver.filter_value(cut / 'words.ass')}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
                        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "copy",
                        cut / "words.mp4")
        card = fixtures.still(extra, "card.png", "white", "1280x720")
        res = deliver.cmd_deliver(Args(film=str(folder), card=str(card)))
        assert res["result"]["words"] is True and res["result"]["frames"]["all"] == 480, res["result"]
        master = folder / "out" / "master.mp4"
        assert band_peak(master, 130) > 150, "the master should carry the words at 5.4 s"
        old_sha = sha(master)

        # 0. a master that cannot be replaced (on Windows, a player holding it open): a Problem, not a traceback,
        # whether the old master or the new one is refused; the master stays as it was, and no copy is left behind
        navy = fixtures.still(extra, "navy.png", "navy")
        real_replace = os.replace
        for refused in ("the old master", "the new master"):
            def held_open(src, dst, refused=refused):
                if (Path(src) == master if refused == "the old master"
                        else Path(dst) == master and Path(src).parent.name.startswith(".fix-")):
                    raise PermissionError(13, "The process cannot access the file because it is being used by "
                                              "another process")
                return real_replace(src, dst)

            os.replace = held_open
            try:
                fix.cmd_fix(Args(film=str(folder), shot="s02", file=str(navy)))
                raise AssertionError(f"fix should stop when {refused} cannot be moved")
            except Problem as exc:
                assert "The master was not changed" in str(exc) and "out/master.mp4" in str(exc), exc
            finally:
                os.replace = real_replace
            assert sha(master) == old_sha, f"{refused} refused: the master changed"
            assert sorted(p.name for p in (folder / "out").iterdir()) == ["deliver.json", "master.mp4", "post.txt"], \
                sorted(p.name for p in (folder / "out").iterdir())
            assert not list((folder / "stills").glob("s02-navy*")), "a copy of the fix was left in stills/"
        # and when the old master cannot be put back either, the message says where it is, never that it is unchanged
        def stuck(src, dst):
            if Path(dst) == master:
                raise PermissionError(13, "in use")
            return real_replace(src, dst)

        os.replace = stuck
        try:
            fix.cmd_fix(Args(film=str(folder), shot="s02", file=str(navy)))
            raise AssertionError("fix should stop when nothing can be moved onto the master")
        except Problem as exc:
            assert "out/master-before-s02.mp4 now" in str(exc) and "not changed" not in str(exc), exc
        finally:
            os.replace = real_replace
        assert sha(folder / "out" / "master-before-s02.mp4") == old_sha
        (folder / "out" / "master-before-s02.mp4").replace(master)
        # a fix file that cannot be copied into the film folder (a full disk): a Problem, the master as it was
        real_copy = shutil.copy

        def full_disk(*args, **kw):
            raise OSError(28, "No space left on device")

        shutil.copy = full_disk
        try:
            fix.cmd_fix(Args(film=str(folder), shot="s02", file=str(navy)))
            raise AssertionError("fix should stop when its file cannot be copied in")
        except Problem as exc:
            assert "cannot be copied" in str(exc) and "The master was not changed" in str(exc), exc
        finally:
            shutil.copy = real_copy
        assert sha(master) == old_sha and not (folder / "out" / "master-before-s02.mp4").exists()

        # 1. a still over shot 2 (frames 96 to 191); the words over it are drawn again at their own times
        r1 = fix.cmd_fix(Args(film=str(folder), shot="s02", file=str(navy)))["result"]
        assert (r1["encoded"]["first"], r1["encoded"]["last"]) == (96, 191), r1["encoded"]
        assert (r1["shot_frames"]["first"], r1["shot_frames"]["last"]) == (96, 191), r1["shot_frames"]
        assert r1["encoded"]["start"] == 4.0 and r1["encoded"]["end"] == 8.0, r1["encoded"]
        kept1 = folder / r1["kept"]
        assert kept1.name == "master-before-s02.mp4" and sha(kept1) == old_sha
        before, after = hashes(kept1), hashes(master)
        assert len(before) == len(after) == 480 == frames(master)
        assert all(before[i] == after[i] for i in range(480) if not 96 <= i <= 191), "a frame outside the range changed"
        assert all(before[i] != after[i] for i in range(96, 192)), "a frame of the shot did not change"
        assert r1["unchanged_outside"] == 480 - 96 and r1["changed_in_shot"] == 96, r1
        assert sound(kept1) == sound(master), "the sound changed"
        assert (colour(master, 95), colour(master, 100), colour(master, 192)) == ("steelblue", "navy", "seagreen"), \
            (colour(master, 95), colour(master, 100), colour(master, 192))
        assert r1["words"] is True
        assert band_peak(master, 100) < 100, "no words before 4.5 s"
        assert band_peak(master, 130) > 150, "the words should be drawn on the new frames at 5.4 s"
        assert band_peak(master, 180) < 100, "no words after 7.0 s"
        assert r1["picked"] == "", "a still over a shot that keeps its take is not picked"
        assert (folder / r1["file"]).exists() and r1["file"].startswith("stills/")
        assert deliver.check_written(master, 640, 360, deliver.rate({"r_frame_rate": "24/1"}), 480) == []

        # 2. a 2 s take over shot 3 (frames 192 to 287), entered 2 frames in: 46 frames, the last held for 50
        data = json.loads((folder / "film.json").read_text())
        data["shots"][2]["enter"] = 2
        (folder / "film.json").write_text(json.dumps(data, indent=1))
        take = fixtures.take(extra, "short.mp4", seconds=2.0, size="1280x720")
        sha_before2 = sha(master)
        r2 = fix.cmd_fix(Args(film=str(folder), shot="s03", file=str(take)))["result"]
        assert (r2["encoded"]["first"], r2["encoded"]["last"]) == (192, 287), r2["encoded"]
        assert r2["held_frames"] == 50 and r2["enter"] == 2, r2
        kept2 = folder / r2["kept"]
        assert kept2.name == "master-before-s03.mp4" and sha(kept2) == sha_before2
        before, after = hashes(kept2), hashes(master)
        assert all(before[i] == after[i] for i in range(480) if not 192 <= i <= 287)
        assert all(before[i] != after[i] for i in range(192, 288))
        assert sound(kept2) == sound(master)
        # the first new frame is the take's third frame (its enter), not one early or late
        cover = "scale=640:360:force_original_aspect_ratio=increase,crop=640:360"
        got = still_frame(master, 192, extra / "got.png")
        near = {k: psnr(got, still_frame(take, k, extra / f"take{k}.png", cover=cover)) for k in (1, 2, 3)}
        assert near[2] > near[1] + 3 and near[2] > near[3] + 3, near
        assert r2["picked"] == "take"
        data = json.loads((folder / "film.json").read_text())
        assert data["shots"][2]["take"] == r2["file"] and (folder / r2["file"]).exists()

        # a deliver with nothing changed keeps the fixed master; a new card would lose the fix, so it is refused
        fixed_sha = sha(master)
        again = deliver.cmd_deliver(Args(film=str(folder)))["result"]
        assert again["reused"] is True and again["fixes"] == ["s02", "s03"], again
        assert sha(master) == fixed_sha, "a deliver with nothing changed must not touch the fixed master"
        # the vertical made after the fixes: the plain cut with both fixes put back in, the song map's words laid
        # out again for the tall frame (low on the left, above the phone's buttons), and the card
        vres = deliver.cmd_deliver(Args(film=str(folder), vertical=True))["result"]["vertical"]
        vertical = folder / "out" / "vertical.mp4"
        assert vres["from"] == "cut" and vres["words"] is True, vres
        assert frames(vertical) == 480 and sha(master) == fixed_sha
        assert colour(vertical, 150) == "navy" and colour(vertical, 40) == "steelblue", colour(vertical, 150)
        assert colour(vertical, 300) == "goldenrod" and colour(vertical, 420) == "white"
        assert band_peak(vertical, 100, 0.8, 0.95) > 150, "the words sung at 4.2 s should show in the vertical"
        assert band_peak(vertical, 130, 0.8, 0.95) < 100, "no words are sung at 5.4 s"
        # with a fix's file gone, the vertical is cropped from the master instead, and says why
        (folder / r1["file"]).unlink()
        vres = deliver.cmd_deliver(Args(film=str(folder), vertical=True))
        assert vres["result"]["vertical"]["from"] == "master" and frames(vertical) == 480
        assert "is missing" in vres["line"], vres["line"]
        assert colour(vertical, 150) == "navy"
        try:
            deliver.cmd_deliver(Args(film=str(folder), card="none"))
            raise AssertionError("deliver should refuse to drop the fixes")
        except Problem as exc:
            assert "fix of s02 and s03" in str(exc), exc
        # a new cut made after the fixes holds the fix that became a pick (s03), never the one that could not (s02)
        make_cut(folder, tags=False)
        fixtures.ffmpeg("-i", cut / "cut.mp4", "-vf", f"subtitles=filename={deliver.filter_value(cut / 'words.ass')}",
                        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "copy", cut / "words.mp4")
        try:
            deliver.cmd_deliver(Args(film=str(folder)))
            raise AssertionError("deliver should refuse to drop the fix of s02")
        except Problem as exc:
            assert "fix of s02 that" in str(exc), exc
        for bad in (dict(shot="s09", file=str(navy)), dict(shot="s02", file=str(extra / "nothing.mp4"))):
            try:
                fix.cmd_fix(Args(film=str(folder), **bad))
                raise AssertionError(f"fix should refuse {bad}")
            except Problem:
                pass
    finally:
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(extra)
