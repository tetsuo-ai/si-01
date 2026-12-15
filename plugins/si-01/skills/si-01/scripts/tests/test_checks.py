"""The media checks: a frozen tail and a choppy take are found, a 120 ms lag against a slice is measured and the mouth
strip lands on the sung words, a cut's frames, black and sound offset are counted, a delivery file with a comment
tag or a late index fails and a clean one passes, and stills, sounds and jolts are read. Every take gets its take
strip (0, 25, 50, 75 percent and the last frame, the frames the cut does not use marked), wide or tall, inside a
film or beside a loose take, and still without labels when ffmpeg cannot draw text."""

import json
import os
import subprocess
from pathlib import Path

import fixtures

# Sung words in s02 (4.0 to 8.0 s): uneven times and pitches, so their sound lines up in one place only.
WORDS = [("we", 4.10, 0.22, 330), ("run", 4.57, 0.15, 392), ("the", 4.83, 0.10, 262), ("lights", 5.37, 0.40, 440),
         ("out", 6.02, 0.18, 349), ("of", 6.40, 0.12, 294), ("the", 6.71, 0.09, 247), ("night", 7.12, 0.55, 370)]
HANDLE = 0.5   # the slice reaches this far past each end of the shot
LAG = 0.12     # the sung take's sound comes this late against its slice
CUT_LAG = 0.08  # the test cut's sound comes this late against the song


class Args:
    def __init__(self, **kw):
        self.film = None
        self.kind = None
        self.shot = None
        self.__dict__.update(kw)


def _levels(res: dict, level: str, words: str) -> list:
    return [f for f in res["result"]["findings"] if f["level"] == level and words in f["message"]]


def _song(path: Path, seconds: float) -> None:
    """The fixture's beat with a tone on every sung word, as one 48 kHz stereo file."""
    beat = 60.0 / fixtures.BPM
    bursts = "+".join(f"0.5*sin(2*PI*{f}*t)*between(t,{s},{s + d})" for _, s, d, f in WORDS)
    expr = f"if(lt(mod(t,{beat}),0.02),0.4*sin(2*PI*1500*t),0)+0.05*sin(2*PI*220*t)+{bursts}"
    fixtures.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='{expr}':s=48000:d={seconds}", "-ac", "2", "-c:a", "pcm_s16le", path)


def run():
    from si01kit import checks, film, media
    from si01kit.out import Problem, arg

    folder = fixtures.film("checks-test", shots=4)
    try:
        data = film.load(folder)
        fps = int(data["frame"]["fps"])
        seconds = float(data["song"]["duration"])
        song = folder / "song" / "song.wav"
        _song(song, seconds)
        smap = fixtures.song_map()
        smap["words"] = [{"w": w, "start": s, "end": round(s + d, 3), "line": 0} for w, s, d, _ in WORDS]
        smap["lines"] = [{"text": " ".join(w for w, *_ in WORDS), "start": WORDS[0][1], "end": 7.67}]
        (folder / "song" / "map.json").write_text(json.dumps(smap), encoding="utf-8")
        s02 = film.shot(data, "s02")
        s02["kind"] = "sung"
        film.save(folder, data)
        slices = folder / "song" / "slices"
        slices.mkdir(parents=True, exist_ok=True)
        slice_start = s02["start"] - HANDLE
        fixtures.ffmpeg("-ss", slice_start, "-t", s02["end"] - s02["start"] + 2 * HANDLE, "-i", song,
                        "-c:a", "pcm_s16le", slices / "s02.wav")

        # 1. a sung take whose sound is 120 ms late against its slice
        sung = fixtures.take(folder / "takes", "s02-sung.mp4", seconds=5.0, audio_from=slices / "s02.wav",
                             audio_lag=LAG, size="640x360")
        res = checks.cmd_check(Args(file=str(sung), film=str(folder), shot="s02"))
        r, f = res["result"], res["result"]["facts"]
        assert r["kind"] == "sung" and r["shot"] == "s02", r
        assert abs(f["lag_ms"] - LAG * 1000) <= 25, f
        assert f["lag_frames"] == round(LAG * fps), f
        assert f["match"] >= 0.9, f
        assert _levels(res, "warn", "late against the slice"), r["findings"]
        assert abs(f["slice_start"] - slice_start) <= 0.01, f
        assert abs(f["shot_start_in_take"] - (HANDLE + LAG)) <= 0.025, f
        strip = folder / "takes" / "s02-mouth.jpg"
        assert f["strip"] == "takes/s02-mouth.jpg" and strip.exists() and str(strip) in res["files"], (f, res["files"])
        assert strip.read_bytes()[:3] == b"\xff\xd8\xff", "the mouth strip is not a JPEG"
        expect = [int(round((s - slice_start + LAG) * fps)) for _, s, _, _ in WORDS]
        got = [t["frame"] for t in f["strip_tiles"]]
        assert len(got) == len(WORDS) and all(abs(a - b) <= 1 for a, b in zip(got, expect)), (got, expect)
        assert [t["label"].split()[0] for t in f["strip_tiles"]] == [w for w, *_ in WORDS], f["strip_tiles"]
        sheet = media.info(strip)
        assert (sheet["width"], sheet["height"]) == (4 * 480 + 3 * 4, 2 * 270 + 4), sheet
        assert _levels(res, "info", "found by its sound in song/song.wav"), r["findings"]
        # a sung take keeps its mouth strip and gets its take strip as well
        assert f["take_strip"] == "takes/s02-sung-strip.jpg" and str(folder / f["take_strip"]) in res["files"], f
        # the same take found by its name, with no shot given, is still checked as s02's sung take; this time the
        # record the slice command writes beside a slice says where the slice starts
        (slices / "s02.json").write_text(json.dumps({"shot": "s02", "file": "song/slices/s02.wav", "from": "song/song.wav",
                                                     "start": slice_start, "end": s02["end"] + HANDLE}), encoding="utf-8")
        res = checks.cmd_check(Args(file=str(sung), film=str(folder)))
        assert res["result"]["kind"] == "sung" and res["result"]["shot"] == "s02", res["result"]
        assert abs(res["result"]["facts"]["lag_ms"] - LAG * 1000) <= 25
        assert res["result"]["facts"]["slice_start"] == slice_start and _levels(res, "info", "s02.json records")

        # 2. a frozen tail: from frame 60 one picture holds to the end (48 frames), 36 of them inside s03
        frozen = fixtures.take(folder / "takes", "s03-frozen.mp4", seconds=4.5, held_from=60, size="640x360")
        res = checks.cmd_check(Args(file=str(frozen), film=str(folder), shot="s03"))
        r, f = res["result"], res["result"]["facts"]
        assert r["kind"] == "take" and f["frames"] == 108, f
        lf = f["longest_frozen"]
        assert abs(lf["frame"] - 60) <= 1 and abs(lf["frames"] - 48) <= 1 and abs(lf["start"] - 2.5) <= 0.05, lf
        assert f["held_frames"] >= 46, f
        assert _levels(res, "fail", "freezes"), r["findings"]
        assert res["command"].startswith("si01.py order take --shots s03"), res["command"]
        # its take strip: 0, 25, 50 and 75 percent and the last frame, three over two with the facts in the sixth
        # cell; the cut uses frames 0 to 95 of s03, so the last tile is marked
        strip = folder / "takes" / "s03-frozen-strip.jpg"
        assert f["take_strip"] == "takes/s03-frozen-strip.jpg" and str(strip) in res["files"], (f, res["files"])
        assert strip.read_bytes()[:3] == b"\xff\xd8\xff", "the take strip is not a JPEG"
        tiles = f["take_strip_tiles"]
        assert [t["frame"] for t in tiles] == [0, 27, 54, 80, 107], tiles
        assert [t["label"] for t in tiles] == ["0%", "25%", "50%", "75%", "last"], tiles
        assert [t["inside"] for t in tiles] == [True, True, True, True, False], tiles
        assert tiles[1]["at"] == 1.125 and tiles[4]["at"] == round(107 / 24, 3), tiles
        tw = (checks.STRIP_WIDTH - 4 * checks.STRIP_PAD) // 3 // 2 * 2
        th = round(tw * 360 / 640 / 2) * 2
        sheet = media.info(strip)
        assert (sheet["width"], sheet["height"]) == (3 * tw + 4 * checks.STRIP_PAD, 2 * th + 3 * checks.STRIP_PAD), sheet
        assert _levels(res, "info", "The take strip takes/s03-frozen-strip.jpg"), r["findings"]
        assert _levels(res, "info", "1 tile the cut does not use is marked so"), r["findings"]

        # 3. a choppy take: 12 pictures a second, each shown twice at 24 fps
        twos = folder / "takes" / "loose-twos.mp4"
        media.ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=640x360:r=12:d=3", "-vf", "fps=24"]
                     + media.x264(crf=23, preset="veryfast") + media.strip_meta() + [str(twos)])
        res = checks.cmd_check(Args(file=str(twos), film=str(folder)))
        f = res["result"]["facts"]
        assert 10 <= f["moves_at_fps"] <= 14 and not f.get("longest_frozen", {}).get("frames", 0) > 3, f
        assert _levels(res, "fail", "choppy"), res["result"]["findings"]
        assert "jolt_after_frame" not in f, f  # repeated frames are not a jolt

        # 4. a jolt: a white first frame, then motion. Information only, never a fail.
        jolt = folder / "takes" / "loose-jolt.mp4"
        media.ffmpeg(["-f", "lavfi", "-i", "color=c=white:s=640x360:r=24:d=1", "-f", "lavfi", "-i",
                      "testsrc2=s=640x360:r=24:d=3", "-filter_complex",
                      "[0:v]trim=end_frame=1,setpts=PTS-STARTPTS[a];[1:v]setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1[v]",
                      "-map", "[v]"] + media.x264(crf=23, preset="veryfast") + media.strip_meta() + [str(jolt)])
        res = checks.cmd_check(Args(file=str(jolt), film=str(folder)))
        assert res["result"]["facts"].get("jolt_after_frame") == 0, res["result"]["facts"]
        assert _levels(res, "info", "jolts") and not [x for x in res["result"]["findings"]
                                                      if "jolt" in x["message"] and x["level"] != "info"]
        assert _levels(res, "info", "(enter 1)"), res["result"]["findings"]
        # the same jolt in a 12 fps take: enter counts the film's 24 fps frames, so skipping its first frame takes 2
        slow = folder / "takes" / "loose-jolt12.mp4"
        media.ffmpeg(["-f", "lavfi", "-i", "color=c=white:s=640x360:r=12:d=1", "-f", "lavfi", "-i",
                      "testsrc2=s=640x360:r=12:d=3", "-filter_complex",
                      "[0:v]trim=end_frame=1,setpts=PTS-STARTPTS[a];[1:v]setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1[v]",
                      "-map", "[v]"] + media.x264(crf=23, preset="veryfast") + media.strip_meta() + [str(slow)])
        res = checks.cmd_check(Args(file=str(slow), film=str(folder)))
        assert res["result"]["facts"].get("jolt_after_frame") == 0, res["result"]["facts"]
        assert _levels(res, "info", "(enter 2)"), res["result"]["findings"]

        # 4b. a tall take's strip is one row: five tiles and the facts at its end; with no shot every tile counts
        tall = fixtures.take(folder / "takes", "loose-tall.mp4", seconds=2.0, size="360x640")
        res = checks.cmd_check(Args(file=str(tall), film=str(folder)))
        f = res["result"]["facts"]
        tw = (checks.STRIP_WIDTH - 7 * checks.STRIP_PAD) // 6 // 2 * 2
        th = round(tw * 640 / 360 / 2) * 2
        sheet = media.info(folder / f["take_strip"])
        assert (sheet["width"], sheet["height"]) == (6 * tw + 7 * checks.STRIP_PAD, th + 2 * checks.STRIP_PAD), sheet
        assert len(f["take_strip_tiles"]) == 5 and all(t["inside"] for t in f["take_strip_tiles"]), f["take_strip_tiles"]
        # a take outside any film gets its strip beside it; an ffmpeg that cannot draw text still draws the strip
        away = fixtures.workdir("loose-take")
        real_filters = checks.media.filters
        try:
            loose = fixtures.take(away, "my take.mp4", seconds=1.0, size="320x180")
            res = checks.cmd_check(Args(file=str(loose)))
            beside = away / "my take-strip.jpg"
            assert res["result"]["facts"]["take_strip"] == str(beside) and beside.exists(), res["result"]["facts"]
            assert all(t["labelled"] for t in res["result"]["facts"]["take_strip_tiles"])
            assert not _levels(res, "info", "has no labels"), res["result"]["findings"]
            beside.unlink()
            checks.media.filters = lambda: frozenset()
            res = checks.cmd_check(Args(file=str(loose)))
            assert beside.exists() and beside.read_bytes()[:3] == b"\xff\xd8\xff", "no drawtext: a strip without labels"
            assert not any(t["labelled"] for t in res["result"]["facts"]["take_strip_tiles"])
            said = _levels(res, "info", "the take strip has no labels")  # said plainly, not left silent
            assert said and "built without libass and freetype" in said[0]["message"], res["result"]["findings"]
        finally:
            checks.media.filters = real_filters
            fixtures.cleanup(away)

        # labels drawn from a folder named with an apostrophe, brackets and other letters (a user folder such as
        # C:\\Users\\O'Brien or José): ffmpeg runs inside it and names the text and a copy of the font there
        odd = fixtures.workdir("labels-o'brien")
        try:
            inside = odd / "it's [José], one; two"
            inside.mkdir()
            labels = checks.Labels(inside)
            labels.add("LABEL", 10, 20, 48, checks.colour("bone"), kind="bold")
            picture = odd / "Tom's label.png"
            assert checks.draw(["-f", "lavfi", "-i", "color=c=black:s=320x120:d=1"], [labels], picture, "a label")
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(picture), "-vf", "format=gray", "-f", "rawvideo",
                                  "-"], capture_output=True, check=True).stdout
            assert sum(1 for v in raw if v > 128) > 200, "the label should be drawn"
        finally:
            fixtures.cleanup(odd)

        # 5. stills: the fixture's flat colour is blank, a detailed one at the film's frame passes, a square crops
        res = checks.cmd_check(Args(file=str(folder / "stills" / "s01.png"), film=str(folder)))
        assert res["result"]["kind"] == "still" and _levels(res, "fail", "flat colour"), res["result"]
        detail = folder / "stills" / "detail.png"
        fixtures.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=1920x1080:d=1", "-frames:v", "1", detail)
        res = checks.cmd_check(Args(file=str(detail), film=str(folder)))
        assert res["result"]["fails"] == 0 and res["result"]["warnings"] == 0, res["result"]["findings"]
        # a PNG with an alpha layer, as apps save them, is fine while every pixel is opaque; see-through ones are said
        for alpha, said in ((255, 0), (128, 1)):
            layered = folder / "stills" / f"alpha-{alpha}.png"
            fixtures.ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=1920x1080:d=1:alpha={alpha},format=rgba", "-frames:v",
                            "1", layered)
            res = checks.cmd_check(Args(file=str(layered), film=str(folder)))
            assert res["result"]["facts"]["alpha_min"] == alpha, res["result"]["facts"]
            assert len(_levels(res, "warn", "see-through")) == said, (alpha, res["result"]["findings"])
        square = folder / "stills" / "square.png"
        fixtures.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=1024x1024:d=1", "-frames:v", "1", square)
        res = checks.cmd_check(Args(file=str(square), film=str(folder)))
        assert _levels(res, "fail", "crops away"), res["result"]["findings"]

        # 6. a cut: 384 frames as the board says, 12 black frames in s02, its sound 80 ms late against the song
        cut = folder / "cut" / "cut.mp4"
        media.ffmpeg(["-f", "lavfi", "-i", f"testsrc2=s=640x360:r={fps}:d={seconds}", "-i", str(song),
                      "-filter_complex", f"[0:v]drawbox=c=black:t=fill:enable='between(n,144,155)'[v];"
                                         f"[1:a]adelay={int(CUT_LAG * 1000)}|{int(CUT_LAG * 1000)},atrim=0:{seconds}[a]",
                      "-map", "[v]", "-map", "[a]"] + media.x264(preset="veryfast") + media.aac() + media.strip_meta()
                     + ["-t", str(seconds), str(cut)])
        res = checks.cmd_check(Args(file=str(cut), film=str(folder)))
        r, f = res["result"], res["result"]["facts"]
        assert r["kind"] == "cut", r
        assert f["frames"] == f["expected_frames"] == int(seconds * fps), f
        assert abs(f["sound_offset_ms"] - CUT_LAG * 1000) <= 25, f
        assert _levels(res, "fail", "late against the song"), r["findings"]
        assert f["black"] == [{"start": 6.0, "frames": 12}], f["black"]
        assert _levels(res, "warn", "in s02") and not f["frozen"], (r["findings"], f["frozen"])

        # 6b. a board whose first shot starts at 1.5 s: the cut still starts at the song's start, black until s01, so
        # its frames, its sound and its shots are counted from 0, not from s01's start
        late_cut = folder / "cut" / "cut-late.mp4"
        media.ffmpeg(["-f", "lavfi", "-i", f"testsrc2=s=640x360:r={fps}:d={seconds}", "-i", str(song),
                      "-vf", "drawbox=c=black:t=fill:enable='lt(n,36)'", "-map", "0:v", "-map", "1:a"]
                     + media.x264(preset="veryfast") + media.aac() + media.strip_meta() + ["-t", str(seconds), str(late_cut)])
        data = film.load(folder)
        film.shot(data, "s01")["start"] = 1.5
        film.save(folder, data)
        try:
            res = checks.cmd_check(Args(file=str(late_cut), film=str(folder)))
        finally:
            data = film.load(folder)
            film.shot(data, "s01")["start"] = 0.0
            film.save(folder, data)
        r, f = res["result"], res["result"]["facts"]
        assert f["frames"] == f["expected_frames"] == int(seconds * fps), f
        assert abs(f["sound_offset_ms"]) <= 25, f
        assert r["fails"] == 0, r["findings"]
        assert f["black"] == [{"start": 0.0, "frames": 36}] and not _levels(res, "warn", "in s01"), r["findings"]

        # 6c. a take that runs out 2 s before its shot ends: cutting again would hold the same frame, so the fail and
        # the next step name a longer take; the cut's own list says which take ran out
        ran_out = folder / "cut" / "cut-short.mp4"
        media.ffmpeg(["-f", "lavfi", "-i", f"testsrc2=s=640x360:r={fps}:d=10", "-f", "lavfi", "-i",
                      f"testsrc2=s=640x360:r={fps}:d=4", "-i", str(song), "-filter_complex",
                      "[0:v]tpad=stop_mode=clone:stop_duration=2[a];[a][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-map",
                      "2:a"] + media.x264(preset="veryfast") + media.aac() + media.strip_meta()
                     + ["-t", str(seconds), str(ran_out)])
        ran_out.with_suffix(".json").write_text(json.dumps({"shots": [{"id": "s03", "held": 48}]}), encoding="utf-8")
        res = checks.cmd_check(Args(file=str(ran_out), film=str(folder)))
        said = _levels(res, "fail", "freezes in the moving shot s03")
        assert said and "Its take runs out 48 frames early" in said[0]["message"], res["result"]["findings"]
        assert res["command"].startswith("si01.py order take --shots s03 --film"), res["command"]
        ran_out.with_suffix(".json").unlink()  # with no list, the fail stands and the next step is the cut, as before
        res = checks.cmd_check(Args(file=str(ran_out), film=str(folder)))
        said = _levels(res, "fail", "freezes in the moving shot s03")
        assert said and "runs out" not in said[0]["message"], res["result"]["findings"]
        assert res["command"].startswith("si01.py cut "), res["command"]

        # 7. delivery: a clean master passes; a comment tag fails; an index at the end fails
        out = folder / "out"
        src = ["-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=2", "-f", "lavfi", "-i", "sine=f=440:d=2:sample_rate=48000"]
        enc = media.x264(preset="veryfast") + media.aac() + media.strip_meta()
        clean, tagged, late = out / "master.mp4", out / "master-tagged.mp4", out / "master-late.mp4"
        media.ffmpeg(src + enc + ["-shortest", str(clean)])
        media.ffmpeg(src + enc + ["-metadata", "comment=made with a tool note", "-shortest", str(tagged)])
        fixtures.ffmpeg("-i", clean, "-map", "0", "-c", "copy", "-map_metadata", "-1", late)
        res = checks.cmd_check(Args(file=str(clean), film=str(folder)))
        assert res["result"]["kind"] == "delivery" and res["result"]["fails"] == 0, res["result"]["findings"]
        assert res["result"]["facts"]["index"] == "front" and not res["result"]["facts"]["leftovers"]
        res = checks.cmd_check(Args(file=str(tagged), film=str(folder)))
        assert _levels(res, "fail", "comment"), res["result"]["findings"]
        res = checks.cmd_check(Args(file=str(late), film=str(folder)))
        assert res["result"]["facts"]["index"] == "end" and _levels(res, "fail", "index"), res["result"]["findings"]
        # the line that moves the index names the files in full, so it works pasted in any folder
        line = _levels(res, "fail", "index")[0]["message"].split("without a new encode: ", 1)[1]
        clean_copy = late.with_name("master-late-clean.mp4")
        assert arg(late) in line and arg(clean_copy) in line, line
        if os.name != "nt":
            away = fixtures.workdir("remux-elsewhere")
            try:
                subprocess.run(line, shell=True, cwd=away, check=True, capture_output=True)
            finally:
                fixtures.cleanup(away)
            assert checks.cmd_check(Args(file=str(clean_copy), film=str(folder)))["result"]["facts"]["index"] == "front"
            clean_copy.unlink()

        # 8. a sound: the slice is read, and its length is right
        res = checks.cmd_check(Args(file=str(slices / "s02.wav"), film=str(folder)))
        assert res["result"]["kind"] == "sound" and res["result"]["fails"] == 0, res["result"]["findings"]
        assert abs(res["result"]["facts"]["seconds"] - (s02["end"] - s02["start"] + 2 * HANDLE)) < 0.01

        # 9. an expired link's error saved as a take, and an empty file, are named for what they are
        page = folder / "drop" / "tk-s01-01.mp4"
        page.write_text("<?xml version='1.0'?><Error><Code>AccessDenied</Code></Error>", encoding="utf-8")
        res = checks.cmd_check(Args(file=str(page), film=str(folder)))
        assert res["result"]["shot"] == "s01" and _levels(res, "fail", "error message"), res["result"]
        empty = folder / "drop" / "st-s01-01.png"
        empty.write_bytes(b"")
        res = checks.cmd_check(Args(file=str(empty), film=str(folder)))
        assert _levels(res, "fail", "empty"), res["result"]["findings"]

        # 10. a missing file is a mistake to act on, and every check was logged in the film's notes
        try:
            checks.cmd_check(Args(file=str(folder / "takes" / "missing.mp4"), film=str(folder)))
            raise AssertionError("a missing file should be a Problem")
        except Problem:
            pass
        assert (folder / "notes.md").read_text(encoding="utf-8").count("Checked ") >= 10
    finally:
        fixtures.cleanup(folder.parent)
