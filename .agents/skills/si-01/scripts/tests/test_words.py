"""The words: drawn on a fixture cut in every style, every word once, never before its start, the cut's frames and
length kept. The film sits in a folder whose name holds a space, a comma, a quote, brackets, a semicolon and a colon,
so the filter escaping is tested on every run. Four added map words carry an apostrophe, a comma, a percent sign and
braces."""

import json
from fractions import Fraction

import fixtures

FPS = 24
SECONDS = 9  # the cut ends after the map's last word; shorter than the song keeps the test quick
FRAMES = FPS * SECONDS
CHANGED = 40  # a pixel that moved more than this many levels between two pictures counts as drawn on


class Args:
    def __init__(self, **kw):
        self.film = None
        self.style = ""
        self.__dict__.update(kw)


def make_cut(folder):
    """cut/cut.mp4 from the fixture takes, made with ffmpeg here: each shot's take trimmed to the shot, the song under."""
    data = json.loads((folder / "film.json").read_text())
    inputs, chains, labels = [], [], []
    for k, s in enumerate(data["shots"]):
        frames = round((s["end"] - s["start"]) * FPS)
        inputs += ["-i", folder / s["take"]]
        chains.append(f"[{k}:v]trim=end_frame={frames},setpts=PTS-STARTPTS[v{k}]")
        labels.append(f"[v{k}]")
    n = len(data["shots"])
    graph = ";".join(chains) + ";" + "".join(labels) + f"concat=n={n}:v=1:a=0,scale=960:540[v]"
    cut = folder / "cut" / "cut.mp4"
    fixtures.ffmpeg(*inputs, "-i", folder / "song" / "song.wav", "-filter_complex", graph, "-map", "[v]",
                    "-map", f"{n}:a", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", FPS,
                    "-c:a", "aac", "-t", SECONDS, cut)
    return cut


def grey(media, path, frame, box):
    x, y, w, h = box
    res = media.ffmpeg(["-i", str(path), "-vf", f"select=eq(n\\,{frame}),crop={w}:{h}:{x}:{y},format=gray",
                        "-frames:v", "1", "-f", "rawvideo", "-"], what="grabbing a frame")
    assert len(res.stdout) == w * h, (path, frame, len(res.stdout))
    return res.stdout


def changed(a, b):
    return sum(1 for p, q in zip(a, b) if abs(p - q) > CHANGED)


def drawn(media, words_mp4, cut, frame, box):
    """How many pixels in the box the words layer changed on this frame, against the cut itself."""
    return changed(grey(media, words_mp4, frame, box), grey(media, cut, frame, box))


def run():
    from si01kit import media, words
    from si01kit.out import Problem

    folder = fixtures.film("words, it's [x]; y:z", shots=4)
    try:
        cut = make_cut(folder)
        assert media.count_frames(cut) == FRAMES
        map_path = folder / "song" / "map.json"
        smap = json.loads(map_path.read_text())
        extra = ["don't", "stop,", "100%", "{now}"]
        smap["words"] += [{"w": w, "start": round(6.0 + 0.45 * i, 3), "end": round(6.4 + 0.45 * i, 3), "line": 1}
                          for i, w in enumerate(extra)]
        smap["lines"].append({"text": " ".join(extra), "start": 6.0, "end": 8.0})
        map_path.write_text(json.dumps(smap), encoding="utf-8")
        first = smap["words"][0]
        f0 = Fraction(str(first["start"])) * FPS
        assert f0.denominator == 1, "the fixture's first word should start on a frame"
        f0 = int(f0)
        clock = words.Clock(Fraction(FPS), Fraction(0), FRAMES)

        # ---- the default style, drawn with libass
        res = words.cmd_words(Args(film=str(folder)))
        assert res["result"]["style"] == "low" and res["result"]["drawn_with"] == "libass", res["result"]
        out = folder / "cut" / "words.mp4"
        assert media.count_frames(out) == media.count_frames(cut) == FRAMES
        got, want = media.info(out), media.info(cut)
        assert abs(got["duration"] - want["duration"]) < 0.002, (got["duration"], want["duration"])
        assert got["has_audio"] and got["width"] == want["width"] and got["fps"] == want["fps"]
        assert not got["tags"].get("title") and not got["tags"].get("comment")

        record = json.loads((folder / "cut" / "words.json").read_text())
        assert [w["w"] for w in record["words"]] == [w["w"] for w in smap["words"]], record["words"]
        assert [w["start"] for w in record["words"]] == [w["start"] for w in smap["words"]]
        assert record["count"] == {"map": len(smap["words"]), "drawn": len(smap["words"])}
        for w in record["words"]:
            start = Fraction(str(w["start"]))
            assert Fraction(w["frame"], FPS) >= start > Fraction(w["frame"] - 1, FPS), w  # its first frame, never early
            assert w["until"] > w["frame"], w
        assert record["words"][0]["frame"] == f0
        assert next(w for w in record["words"] if w["w"] == "{now}")["drawn"] == "(now)"

        ass = (folder / "cut" / "words.ass").read_text(encoding="utf-8")
        back = words.count_back(ass, clock)
        assert [b["w"] for b in back] == [w.get("drawn", w["w"]) for w in record["words"]], back
        assert [b["frame"] for b in back] == [w["frame"] for w in record["words"]]

        W, H = got["width"], got["height"]
        low = (0, int(H * 0.6), int(W * 0.6), H - int(H * 0.6))
        before, after = grey(media, out, f0 - 1, low), grey(media, out, f0 + 1, low)
        moved = changed(grey(media, cut, f0 - 1, low), grey(media, cut, f0 + 1, low))
        assert changed(before, after) > moved + 500, (changed(before, after), moved)
        assert drawn(media, out, cut, f0 - 1, low) < 50, "something is drawn before the first word starts"
        assert drawn(media, out, cut, f0, low) > 300, "the first word is not drawn on its first frame"
        assert drawn(media, out, cut, f0 + 1, low) > 500
        clear = record["words"][7]["until"]  # the first line ends at 4.9 s; the next starts at 6.0 s
        assert clear == 118, record["words"][7]
        fade = round(words.FADE_OUT * FPS)  # the row fades over its last frames and is gone on its clear frame
        assert drawn(media, out, cut, clear - fade - 1, low) > 500
        assert drawn(media, out, cut, clear, low) < 50 and drawn(media, out, cut, clear + 5, low) < 50
        assert "Drew" in (folder / "notes.md").read_text()

        # ---- the other styles, and the drawtext drawer an ffmpeg without libass gets
        regions = {"center": (int(W * 0.1), int(H * 0.3), int(W * 0.8), int(H * 0.4)),
                   "karaoke": (int(W * 0.1), int(H * 0.6), int(W * 0.8), H - int(H * 0.6)), "low": low}
        for style, drawer in (("center", ""), ("karaoke", ""), ("low", "drawtext")):
            res = words.cmd_words(Args(film=str(folder), style=style, renderer=drawer))
            assert res["result"]["drawn_with"] == (drawer or "libass"), res["result"]
            assert media.count_frames(out) == FRAMES
            rec = json.loads((folder / "cut" / "words.json").read_text())
            assert rec["style"] == style and rec["count"]["drawn"] == len(smap["words"])
            assert [w["frame"] for w in rec["words"]] == [w["frame"] for w in record["words"]]
            box = regions[style]
            assert drawn(media, out, cut, f0 - 1, box) < 50, (style, drawer, "drawn before the first word")
            lit_first = drawn(media, out, cut, f0 + 1, box)
            assert lit_first > 500, (style, drawer, lit_first)
            if style == "karaoke":  # the whole line is up, and words light as they are sung
                assert rec["words"][1]["shown"] == f0 and rec["words"][1]["frame"] == f0 + 12
                assert drawn(media, out, cut, f0 + 13, box) > lit_first
        assert json.loads((folder / "film.json").read_text())["words"]["style"] == "low"  # a chosen style is kept

        # ---- a tall frame (the vertical): two rows at about 84 to 90 percent of the height, not across her face;
        # a wide frame keeps its rows where they were
        face = words.Face(words.font_file("semibold"))
        wide = words.plan(smap, "low", 1920, 1080, clock, face)
        assert max(r["baseline"] for r in wide["rows"]) == 1080 - 0.09 * 1080, "the 16:9 rows moved"
        for style in ("low", "karaoke"):
            tall = words.plan(smap, style, 1080, 1920, clock, face)
            cap = face.cap_height / face.upm * tall["em"]
            top = min(r["baseline"] for r in tall["rows"]) - cap
            last = max(r["baseline"] for r in tall["rows"])
            assert any(r["baseline"] < last for r in tall["rows"]), (style, "the test wants a page of two rows")
            assert 0.83 <= top / 1920 and last / 1920 <= 0.91, (style, top / 1920, last / 1920)
        # drawn on a tall cut: the first word lands in the band from 80 to 95 percent of the height, nothing above it
        tall_cut = folder / "cut" / "tall.mp4"
        fixtures.ffmpeg("-i", cut, "-vf", "scale=540:960", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt",
                        "yuv420p", "-c:a", "copy", tall_cut)
        tall_cut.replace(cut)
        res = words.cmd_words(Args(film=str(folder), style="low"))
        assert res["result"]["drawn_with"] == "libass" and media.count_frames(out) == FRAMES, res["result"]
        TW, TH = 540, 960
        assert (media.info(out)["width"], media.info(out)["height"]) == (TW, TH)
        under, above = (0, int(TH * 0.80), TW, int(TH * 0.15)), (0, int(TH * 0.40), TW, int(TH * 0.40))
        assert drawn(media, out, cut, f0 + 1, under) > 300, "the first word is not low in the tall frame"
        assert drawn(media, out, cut, f0 + 1, above) < 50, "a word is drawn above 80 percent of the tall frame"

        # ---- mistakes a person can act on
        try:
            words.cmd_words(Args(film=str(folder), style="fancy"))
            raise AssertionError("words should refuse a style it does not have")
        except Problem as exc:
            assert "low, center, karaoke" in str(exc)
        late = dict(smap, words=smap["words"] + [{"w": "late", "start": 17.5, "end": 17.9, "line": 1}])
        map_path.write_text(json.dumps(late), encoding="utf-8")
        try:
            words.cmd_words(Args(film=str(folder)))
            raise AssertionError("words should refuse a word that starts after the cut ends")
        except Problem as exc:
            assert "late" in str(exc)
        map_path.write_text(json.dumps(dict(smap, words=[])), encoding="utf-8")
        try:
            words.cmd_words(Args(film=str(folder)))
            raise AssertionError("words should refuse a map with no words")
        except Problem:
            pass
        # a word whose end is empty (null) is read like one with no end, not called a word with no start
        null_end = [dict(smap["words"][0], end=None)] + smap["words"][1:]
        got = words._words(dict(smap, words=null_end))[0][0]
        assert got["start"] == got["end"] == Fraction(str(smap["words"][0]["start"])), got
        try:
            words._words(dict(smap, words=[{"w": "x", "end": 1.0, "line": 0}]))
            raise AssertionError("a word with no start should be refused")
        except Problem as exc:
            assert "no start time" in str(exc), exc
    finally:
        fixtures.cleanup(folder.parent)
