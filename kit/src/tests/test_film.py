"""The film folder: start, plan, lock (and a stale lock), hold, pick, where; the board's slots on bars clear of the
sung lines, the shot command, where's steps for the stem, the look's test stills and the yeses on the cut; pick --crop
and --frame (a new still with its source, the warnings, the refusals and their fixes); and every command film.py
names is one the command line has."""

import contextlib
import io
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import fixtures

# A newcomer's song map (Eight Billion Hearts, 40 s): its bars and its sung lines. The old plan cut s06 to s07 on the
# bar at 26.399 s, 0.36 s into "I saw the worst of you".
REAL_BARS = [1.232, 2.713, 4.193, 5.674, 7.154, 8.634, 10.115, 11.595, 13.075, 14.556, 16.036, 17.517, 18.997, 20.477,
             21.958, 23.438, 24.919, 26.399, 27.879, 29.36, 30.84, 32.32, 33.801, 35.281, 36.762, 38.242]
REAL_LINES = [(0.0, 1.98), (2.26, 4.78), (4.78, 7.98), (8.1, 11.0), (11.0, 13.9), (14.14, 17.04), (17.04, 19.82),
              (20.08, 24.32), (26.04, 32.22), (32.36, 38.34), (38.66, 39.92)]


class Args:
    def __init__(self, **kw):
        self.film = None
        self.__dict__.update(kw)


def run():
    from si01kit import film
    from si01kit.out import Problem

    folder = fixtures.film("film-test", shots=4)
    try:
        data = film.load(folder)
        assert (folder / "song" / "song.wav").exists()
        assert abs(data["song"]["duration"] - fixtures.SONG_SECONDS) < 0.1
        # plan on bars replaces the board only with --replace
        try:
            film.cmd_plan(Args(film=str(folder), shots=None, length=None, replace=False))
            raise AssertionError("plan should refuse to replace a board without --replace")
        except Problem:
            pass
        res = film.cmd_plan(Args(film=str(folder), shots=4, length=None, replace=True))
        assert res["result"]["shots"] == 4 and len(film.load(folder)["shots"]) == 4, res
        data = film.load(folder)
        for s in data["shots"]:
            s["scene"] = "a test scene"
        film.save(folder, data)
        film.cmd_lock(Args(film=str(folder), name="board"))
        assert film.lock_state(folder, film.load(folder), "board") == "locked"
        data = film.load(folder)
        data["shots"][0]["scene"] = "changed"
        film.save(folder, data)
        assert film.lock_state(folder, film.load(folder), "board") == "stale"
        # hold
        film.cmd_hold(Args(film=str(folder), off=False))
        assert film.load(folder)["held"] is True
        film.cmd_hold(Args(film=str(folder), off=True))
        assert film.load(folder)["held"] is False
        # pick a still from outside the folder: it is copied in
        pick_dir = Path(fixtures.workdir("pick"))
        outside = fixtures.still(pick_dir, "outside.png")
        film.cmd_pick(Args(film=str(folder), shot="s01", file=str(outside)))
        s01 = film.shot(film.load(folder), "s01")
        assert s01["still"].startswith("stills/") and (folder / s01["still"]).exists()
        # where always names one next command while anything is left
        res = film.cmd_where(Args(film=str(folder)))
        assert res["command"], res
        assert json.loads((folder / "film.json").read_text())["version"] == 1
        assert "## Log" in (folder / "notes.md").read_text()
        assert not {"voice lines", "sound effects"} & {s["name"] for s in res["result"]["stages"]}

        picks_and_where(folder, pick_dir)
    finally:
        fixtures.cleanup(folder.parent)
        if "pick_dir" in locals():
            fixtures.cleanup(pick_dir)
    plan_cuts()
    board = fixtures.film("board-test", shots=4)
    try:
        plan_and_shot(board)
        where_steps(board)
    finally:
        fixtures.cleanup(board.parent)
    parts = fixtures.film("parts-test", shots=4)
    away = Path(fixtures.workdir("parts-away"))
    try:
        pick_parts(parts, away)
        pick_spellings_and_check(parts, away)
        take_entries(parts, away)
    finally:
        fixtures.cleanup(parts.parent)
        fixtures.cleanup(away)
    commands_named()
    text_and_paths()
    start_sheets_and_spaces()
    bad_input_and_kept_work()
    later = fixtures.film("later-test", shots=4)
    try:
        locks_fixes_and_deliver(later)
        plan_says_every_split(later)
    finally:
        fixtures.cleanup(later.parent)
    keys_and_have()


def plan_cuts() -> None:
    """Exactly N slots, on bars, clear of the sung lines where a bar near a line's start or end will do."""
    from si01kit import film

    lines = [{"text": f"line {i}", "start": a, "end": b} for i, (a, b) in enumerate(REAL_LINES)]
    cuts, grids = film.plan_cuts(40.0, 8, 24, REAL_BARS, [], lines)
    assert len(cuts) == 7 and set(grids) == {"bar"} and all(c in REAL_BARS for c in cuts), (cuts, grids)
    assert 26.399 not in cuts and not any(26.04 < c < 32.22 for c in cuts), cuts  # the line stays in one shot
    assert 24.919 in cuts and 32.32 in cuts, cuts  # the clean bars before it and just before the next line
    for n in (1, 2, 5, 9, 13, 26, 27, 40):  # always exactly n slots, on beats or evenly once the bars run out
        cuts, grids = film.plan_cuts(40.0, n, 24, REAL_BARS, [round(1.232 + 0.37 * i, 3) for i in range(104)], lines)
        frames = [round(c * 24) for c in cuts]
        assert len(cuts) == n - 1 and frames == sorted(set(frames)) and all(0 < f < 960 for f in frames), (n, cuts)
        assert (n <= 27) == ("beat" not in grids), (n, grids)
    cuts, grids = film.plan_cuts(10.0, 4, 24, [], [], [])  # no beats at all: even slots
    assert [round(c, 3) for c in cuts] == [2.5, 5.0, 7.5] and set(grids) == {"even"}, cuts
    # the same song mapped on its vocal stem: the line ends 0.06 s after the bar at 32.32, inside a map's own error,
    # so that bar still keeps the line whole, and the shot after it does not carry the line
    stem = [{"text": "I saw the worst of you", "start": 25.92, "end": 32.38},
            {"text": "And I still chose you", "start": 32.38, "end": 38.56}]
    cuts, _ = film.plan_cuts(40.0, 8, 24, REAL_BARS, [], stem)
    assert 32.32 in cuts and not any(25.95 < c < 32.2 for c in cuts), cuts
    assert film.sung_over(stem, 32.32, 40.0) == "And I still chose you", film.sung_over(stem, 32.32, 40.0)
    assert film.sung_over(stem, 24.919, 32.32) == "I saw the worst of you"
    # a line that starts less than a frame before a cut is the next shot's, in the plan and in the words on its card
    near = [{"text": "first line", "start": 1.0, "end": 3.9}, {"text": "next line", "start": 3.98, "end": 6.0}]
    assert film.sung_over(near, 0.0, 4.0, 1 / 24) == "first line", film.sung_over(near, 0.0, 4.0, 1 / 24)
    assert film.sung_over(near, 4.0, 8.0, 1 / 24) == "next line"
    assert film.sung_over(near, 0.0, 4.0) == "first line / next line"  # without the frame, both
    assert not film.starts_in(3.98, 0.0, 4.0, 1 / 24) and film.starts_in(3.98, 4.0, 8.0, 1 / 24)
    assert film.starts_in(3.9, 0.0, 4.0, 1 / 24) and not film.starts_in(3.9, 4.0, 8.0, 1 / 24)


def plan_and_shot(folder: Path) -> None:
    from si01kit import film
    from si01kit.out import Problem

    f = str(folder)

    def refused(call, *words):
        try:
            call()
        except Problem as exc:
            for w in words:
                assert w in str(exc), (w, str(exc))
            assert "—" not in str(exc), str(exc)
            return str(exc)
        raise AssertionError(f"should have been refused: {words}")

    def plan(**kw):
        opts = {"film": f, "shots": None, "length": None, "replace": True, "kind": "shot"}
        opts.update(kw)
        return film.cmd_plan(Args(**opts))

    def shot(sid, *pairs):
        return film.cmd_shot(Args(film=f, shot=sid, pairs=list(pairs)))

    # plan: exactly the slots asked for, on the bars, no cut inside the sung line (1.0 to 4.9 s), kind as asked
    res = plan(shots=4)
    shots = film.load(folder)["shots"]
    downbeats = fixtures.song_map()["downbeats"]
    cuts = [s["start"] for s in shots[1:]]
    assert len(shots) == 4 and all(c in downbeats for c in cuts) and not any(1.0 < c < 4.9 for c in cuts), cuts
    assert [s["end"] for s in shots[:-1]] == cuts and shots[-1]["end"] == fixtures.SONG_SECONDS
    assert all(s["kind"] == "shot" and s["camera"] == "hold" for s in shots) and shots[0]["line"], shots
    assert "No cut falls inside a sung line" in res["line"] and "si01.py shot" in res["line"], res["line"]
    assert "lock board" not in res["command"], res["command"]  # where's next step, not the board's lock
    # the hint for a first film: fewer shots, and never given when it would make more
    assert "fewer and longer shots" not in res["line"], res["line"]  # 4 slots
    res = plan(shots=10)
    assert "fewer and longer shots ask for less: si01.py plan --length 6" in res["line"] and \
        "--kind still makes held pictures" in res["line"], res["line"]
    length = film.load(folder)["song"]["duration"]
    data = film.load(folder)
    data["song"]["duration"] = 90.0  # 5 slots of 18 s: six seconds each would be 15
    film.save(folder, data)
    assert "fewer" not in plan(shots=5)["line"]
    data = film.load(folder)
    data["song"]["duration"] = length
    film.save(folder, data)
    res = plan(shots=10, kind="still")  # more slots than the song has bars: the rest on its beats
    assert "fewer and longer shots" in res["line"] and "--kind still" not in res["line"], res["line"]
    shots = film.load(folder)["shots"]
    beats = fixtures.song_map()["beats"]
    assert len(shots) == 10 and all(s["kind"] == "still" for s in shots), [s["kind"] for s in shots]
    assert all(s["start"] in beats for s in shots[1:]) and "on its beats" in res["line"], res["line"]
    res = film.cmd_plan(Args(film=f, shots=None, length=4.0, replace=True))  # --length: about that long each
    assert res["result"]["shots"] == 4 == len(film.load(folder)["shots"]), res["result"]
    res = plan(shots=1)
    assert [(s["start"], s["end"]) for s in film.load(folder)["shots"]] == [(0.0, 16.0)] and "the whole song" in \
        res["line"], res["line"]
    refused(lambda: plan(shots=4, kind="sung"), "still", "shot s07 kind=sung")
    refused(lambda: plan(shots=0), "1 or more")
    refused(lambda: plan(shots=100000), "frames")
    refused(lambda: film.cmd_plan(Args(film=f, shots=4, length=None, replace=False)), "--replace")
    plan(shots=4)
    first = film.load(folder)["shots"]
    s1, s2 = first[0], first[1]

    # shot: every field, checked and saved
    res = shot("s02", "kind=still", "camera=push", "scene=SI-01 at the  rail, at dawn.", "framing=close",
               "katana=none", "light=low gold sun from the left", "vx=0.25", "enter=3", "keep_audio=true",
               "cast=si01", "place=", "action=0-2 s: she turns.")
    s = film.shot(film.load(folder), "s02")
    assert (s["kind"], s["camera"], s["scene"], s["framing"], s["katana"], s["vx"], s["enter"], s["keep_audio"]) == \
        ("still", "push", "SI-01 at the rail, at dawn.", "close", "none", 0.25, 3, True), s
    assert s["light"] == "low gold sun from the left" and s["cast"] == ["si01"] and s["place"] == "", s
    assert res["line"].startswith("s02 now has kind \"still\"") and "9:16 band" in res["line"], res["line"]
    assert set(res["result"]["changed"]) >= {"kind", "scene", "framing", "vx"} and res["command"], res
    assert "Set s02:" in (folder / "notes.md").read_text(encoding="utf-8")
    res = shot("s02", "framing=", "vx=")  # empty clears a choice
    s = film.shot(film.load(folder), "s02")
    assert "framing" not in s and "vx" not in s and "framing (none)" in res["line"], (s, res["line"])
    res = shot("s02", "camera=push")
    assert "nothing changed" in res["line"] and res["result"]["changed"] == [], res
    res = shot("s02", "kind=sung", "camera=orbit")
    assert "offer the camera" in res["line"], res["line"]
    data = film.load(folder)
    data["places"] = [{"id": "deck", "name": "The watch deck", "description": "a glass deck", "sheets": []}]
    data["cast"].append({"id": "maya", "name": "Maya", "description": "a pilot", "sheets": []})
    film.save(folder, data)
    shot("s03", "cast=si01, maya", "place=deck")
    s = film.shot(film.load(folder), "s03")
    assert s["cast"] == ["si01", "maya"] and s["place"] == "deck", s
    refused(lambda: shot("s02"), "FIELD=VALUE")
    refused(lambda: shot("s02", "kind"), "is not FIELD=VALUE")
    refused(lambda: shot("s02", "colour=red"), "no field 'colour'", "kind, scene")
    refused(lambda: shot("s02", "still=stills/x.png"), "si01.py pick")
    refused(lambda: shot("s02", "kind=still", "kind=shot"), "given twice")
    refused(lambda: shot("s02", "kind=dance"), "kind is still")
    refused(lambda: shot("s02", "camera=spin"), "camera is one of", "orbit")
    refused(lambda: shot("s02", "framing=huge"), "framing is one of", "close")
    refused(lambda: shot("s02", "katana=drawn"), "katana is one of")
    refused(lambda: shot("s02", "cast=si01,nobody"), "nobody with the id nobody", "maya")
    refused(lambda: shot("s02", "place=moon"), "no place with the id 'moon'", "deck")
    refused(lambda: shot("s02", "vx=1.5"), "from 0 to 1")
    refused(lambda: shot("s02", "vx=left"), "from 0 to 1")
    refused(lambda: shot("s02", "enter=-1"), "whole number")
    refused(lambda: shot("s02", "enter=2.5"), "whole number")
    refused(lambda: shot("s02", "keep_audio=maybe"), "true or false")
    refused(lambda: shot("s02", "start=soon"), "a time in seconds")
    refused(lambda: shot("s04", "end=99"), "16.000 s long")
    refused(lambda: shot("s02", f"end={s2['start']}"), "at least a frame")
    refused(lambda: shot("s09", "kind=still"), "No shot 's09'", "s01")

    # start and end move the cut a shot shares with its neighbour; the words sung over each follow
    line_text = fixtures.song_map()["lines"][0]["text"]
    res = shot("s01", "end=3.0")
    s1, s2 = film.shot(film.load(folder), "s01"), film.shot(film.load(folder), "s02")
    assert s1["end"] == 3.0 and s2["start"] == 3.0 and "s02 now starts at 3.000 s too" in res["line"], res["line"]
    assert s1["line"] == line_text and s2["line"] == line_text and "follow the new times" in res["line"], (s1, s2)
    res = shot("s02", "start=0:01.5")
    s1, s2 = film.shot(film.load(folder), "s01"), film.shot(film.load(folder), "s02")
    assert s1["end"] == 1.5 and s2["start"] == 1.5 and res["result"]["moved"] == {"s01": {"end": 1.5}}, res
    refused(lambda: shot("s02", f"end={film.shot(film.load(folder), 's03')['end']}"), "leave it no frames")
    refused(lambda: shot("s02", "start=0"), "leave it no frames")
    shot("s02", "end=6.0")
    assert film.shot(film.load(folder), "s03")["start"] == 6.0 and not film.shot(film.load(folder), "s03")["line"]
    res = shot("s03", "start=4.0")  # its own words follow it into the line
    s3 = film.shot(film.load(folder), "s03")
    assert s3["line"] == line_text and film.shot(film.load(folder), "s02")["end"] == 4.0, s3
    assert "The words sung over s03 follow the new times" in res["line"], res["line"]
    shot("s03", "line=my own words")  # words written by hand stay when the times move
    shot("s03", "start=5.0")
    assert film.shot(film.load(folder), "s03")["line"] == "my own words"
    shot("s03", "start=6.0", f"line={''}")
    assert film.shot(film.load(folder), "s03")["line"] == ""

    # a change to a locked board says the board's yes no longer covers it; a change outside the board does not
    for s in film.load(folder)["shots"]:
        shot(s["id"], f"scene=test scene {s['id']}")
    film.cmd_lock(Args(film=f, name="board"))
    res = shot("s03", "framing=wide")
    assert res["result"]["board"] == "locked" and "no longer covers" not in res["line"], res
    res = shot("s03", "scene=a new scene")
    assert res["result"]["board"] == "stale" and "no longer covers it" in res["line"], res["line"]
    (folder / "cut").mkdir(exist_ok=True)
    (folder / "cut" / "cut.mp4").write_bytes(b"not a real cut")
    res = shot("s03", "enter=2")
    assert "cut again" in res["line"], res["line"]
    (folder / "cut" / "cut.mp4").unlink()

    # the command line: the parser, the dispatch and the plain refusal
    import si01
    with contextlib.redirect_stderr(io.StringIO()):
        args = si01.parser().parse_args(["shot", "s01", "kind=still", "scene=a b", "--film", f])
        assert (args.cmd, args.shot, args.pairs, args.film) == ("shot", "s01", ["kind=still", "scene=a b"], f), args
        assert si01.parser().parse_args(["plan", "--shots", "8"]).kind == "shot"
        assert si01.parser().parse_args(["plan", "--kind", "still"]).kind == "still"
        try:
            si01.parser().parse_args(["plan", "--kind", "sung"])
            raise AssertionError("plan --kind sung must be refused")
        except SystemExit as exc:
            assert exc.code == 2
    script = Path(si01.__file__)
    ran = subprocess.run([sys.executable, "-I", str(script), "shot", "s04", "kind=still", "camera=hold", "--film", f],
                         capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0 and "s04 now has kind \"still\"" in ran.stdout and "next: " in ran.stdout, ran
    ran = subprocess.run([sys.executable, "-I", str(script), "shot", "s04", "kind=dance", "--film", f],
                         capture_output=True, text=True, timeout=60)
    assert ran.returncode == 2 and ran.stderr.startswith("si01: kind is still"), (ran.returncode, ran.stderr)


def where_steps(folder: Path) -> None:
    """The vocal stem before the map, the look on test stills, and the yeses on the picks and the cut before the
    words."""
    from si01kit import film

    f = str(folder)

    def stage(name):
        return next(s for s in film.stages(folder, film.load(folder)) if s["name"] == name)

    def order(oid, target, status, results=()):
        (folder / "orders" / f"{oid}.json").write_text(json.dumps(
            {"id": oid, "stage": "still", "shot": target, "target": target, "status": status, "requests": [],
             "results": list(results), "fields": {}}), encoding="utf-8")

    # no map and no vocal stem: the stem comes first; with a stem, the map
    smap = folder / "song" / "map.json"
    kept = smap.read_text(encoding="utf-8")
    smap.unlink()
    st = stage("song map")
    assert not st["done"] and st["command"] == f"si01.py stems --film {folder}" and "vocal stem" in st["detail"], st
    stem = folder / "song" / "stems" / "vocals.wav"
    fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=440:d=1", stem)
    assert stage("song map")["command"] == f"si01.py map --film {folder}", stage("song map")
    stem.unlink()
    # words.txt changed by hand since the map: the map has the old times, so where sends the film back to it
    words_txt = folder / "song" / "words.txt"
    words_txt.write_text("1.00 1.40 hello\n", encoding="utf-8")
    made = dict(json.loads(kept), made={"words_txt_sha256": film._file_sha(words_txt)})
    smap.write_text(json.dumps(made), encoding="utf-8")
    assert stage("song map")["done"], stage("song map")
    words_txt.write_text("1.20 1.60 hello\n", encoding="utf-8")
    st = stage("song map")
    assert not st["done"] and st["command"] == f"si01.py map --film {folder}" and "changed by hand" in st["detail"], st
    words_txt.unlink()
    smap.unlink()
    smap.write_text(kept, encoding="utf-8")
    assert stage("song map")["done"]

    # the look is agreed on pictures: no picked still, so frame 0 and two key shots are ordered first
    film.cmd_plan(Args(film=f, shots=8, length=None, replace=True))
    st = stage("look")
    assert not st["done"] and st["command"].startswith("Write the scene of s01"), st
    assert f'(si01.py shot s01 scene="..." --film {folder}), then: ' in st["command"], st
    ids = st["command"].split("--shots ", 1)[1].split()[0].split(",")
    assert ids[0] == "s01" and len(ids) == 3 and len(set(ids)) == 3, ids
    for sid in ids:
        film.cmd_shot(Args(film=f, shot=sid, pairs=[f"scene=the test scene of {sid}"]))
    assert stage("look")["command"] == f"si01.py order still --shots {','.join(ids)} --film {folder}", stage("look")
    order("st-s01-01", "s01", "draft")
    assert stage("look")["command"] == f"si01.py lock orders:still --film {folder}", stage("look")
    order("st-s01-01", "s01", "sent")
    assert stage("look")["command"] == f"si01.py make --film {folder}", stage("look")
    fixtures.still(folder / "stills", "st-s01-01-1.png")
    order("st-s01-01", "s01", "done", ["stills/st-s01-01-1.png"])
    assert stage("look")["command"] == f"si01.py pick s01 stills/st-s01-01-1.png --film {folder}", stage("look")
    order(f"st-{ids[1]}-01", ids[1], "sent")  # a second test still on its way: it is collected first
    film.cmd_pick(Args(film=f, shot="s01", file="stills/st-s01-01-1.png"))
    assert stage("look")["command"] == f"si01.py make --film {folder}", stage("look")
    order(f"st-{ids[1]}-01", ids[1], "failed")  # it failed: the look is judged on what came
    st = stage("look")
    assert "lock look" in st["command"] and "1 still to judge it on (s01)" in st["detail"], st
    film.cmd_lock(Args(film=f, name="look"))
    assert stage("look")["done"]
    # a retake of a shot that has its still: no stage counts it, so where names it, and a lock on it leads to make
    order("st-s01-02", "s01", "draft")
    res = film.cmd_where(Args(film=f))
    assert f"open  st-s01-02 (still): a draft for the person's yes: si01.py lock orders:still --film {folder}" in \
        res["line"] and res["result"]["open_orders"] == [{"id": "st-s01-02", "stage": "still", "status": "draft"}], res
    assert film.cmd_lock(Args(film=f, name="orders:still"))["command"] == f"si01.py make --film {folder}"
    res = film.cmd_where(Args(film=f))
    assert f"open  st-s01-02 (still): locked: si01.py make --film {folder}" in res["line"], res["line"]
    order("st-s01-02", "s01", "failed")
    assert film.cmd_where(Args(film=f))["result"]["open_orders"] == []

    # the cut, then the person's yes on the picks, then on the cut, and only then the words
    names = [s["name"] for s in film.stages(folder, film.load(folder))]
    assert names.index("cut") < names.index("picks") < names.index("cut lock") < names.index("words"), names
    (folder / "cut" / "cut.mp4").write_bytes(b"a cut")
    (folder / "cut" / "review.mp4").write_bytes(b"its review copy")
    assert stage("cut")["done"], stage("cut")
    st = stage("picks")
    assert not st["done"] and "cut/review.mp4" in st["command"] and "si01.py lock picks" in st["command"], st
    film.cmd_lock(Args(film=f, name="picks"))
    st = stage("cut lock")
    assert stage("picks")["done"] and not st["done"] and "si01.py lock cut" in st["command"], st
    film.cmd_lock(Args(film=f, name="cut"))
    assert stage("cut lock")["done"] and not stage("words")["done"]
    rest = [s for s in film.stages(folder, film.load(folder)) if not s["done"]]
    assert all(s["command"] for s in rest) and "—" not in json.dumps(rest), rest


def picks_and_where(folder: Path, pick_dir: Path) -> None:
    """Sheets, voice lines, cues and the film's voice: each picked by its id, and where walks each step."""
    from si01kit import film
    from si01kit.out import Problem

    f = str(folder)

    def pick(ident, file):
        return film.cmd_pick(Args(film=f, shot=ident, file=str(file)))

    def refused(ident, file, *words):
        try:
            pick(ident, file)
        except Problem as exc:
            for w in words:
                assert w in str(exc), (w, str(exc))
            return str(exc)
        raise AssertionError(f"pick {ident} {file} should have been refused")

    def stage(name):
        return next(s for s in film.stages(folder, film.load(folder)) if s["name"] == name)

    def order(oid, stage_name, target, status, results=(), **extra):
        (folder / "orders" / f"{oid}.json").write_text(json.dumps(dict(
            {"id": oid, "stage": stage_name, "shot": "", "target": target, "status": status,
             "requests": [], "results": list(results), "fields": {}}, **extra)), encoding="utf-8")

    def tone(path: Path, seconds: float = 0.5) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        fixtures.ffmpeg("-f", "lavfi", "-i", f"sine=f=440:d={seconds}", "-ac", "1", path)
        return path

    # a sheet for a person: copied into sheets/ and added once, however often it is picked
    sheet = fixtures.still(pick_dir, "her sheet.png", "white")
    res = pick("si01", sheet)
    her = next(c for c in film.load(folder)["cast"] if c["id"] == "si01")
    assert "sheets/si01-her-sheet.png" in her["sheets"] and (folder / "sheets" / "si01-her-sheet.png").exists(), her
    count = len(her["sheets"])
    res = pick("si01", sheet)
    her = next(c for c in film.load(folder)["cast"] if c["id"] == "si01")
    assert len(her["sheets"]) == count and "already" in res["line"], (her, res["line"])
    assert sorted(p.name for p in (folder / "sheets").glob("si01-her-sheet*")) == ["si01-her-sheet.png"]
    assert stage("sheets")["done"], stage("sheets")

    # a place with no sheet: where orders it, then points at the pick of what the order made
    data = film.load(folder)
    data["places"] = [{"id": "p01", "name": "the bunker", "description": "a concrete bunker", "sheets": []}]
    film.save(folder, data)
    st = stage("sheets")
    assert not st["done"] and st["command"].startswith("si01.py order sheet") and "the bunker" in st["detail"], st
    made = fixtures.still(folder / "sheets", "sh-p01-01-1.png", "gray")
    order("sh-p01-01", "sheet", "p01", "done", ["sheets/sh-p01-01-1.png"])
    assert stage("sheets")["command"] == f"si01.py pick p01 sheets/sh-p01-01-1.png --film {folder}", stage("sheets")
    res = pick("p01", "sheets/sh-p01-01-1.png")  # already in sheets/: used where it is
    assert film.load(folder)["places"][0]["sheets"] == ["sheets/sh-p01-01-1.png"] and made.exists(), res
    assert res["files"] == [str(folder / "film.json")] and stage("sheets")["done"]
    refused("p01", tone(pick_dir / "noise.wav"), "is not a picture")

    # a talking shot with a voice line, and a cue: where walks them between the takes and the cut
    data = film.load(folder)
    for s in data["shots"]:  # plan --replace above left every take empty: the fixture's takes are still there
        s["take"] = f"takes/{s['id']}.mp4" if s["id"] != "s04" else ""
    s04 = next(s for s in data["shots"] if s["id"] == "s04")
    s04.update(kind="talk")
    data["lines"] = [{"id": "l01", "line": "Stand down.", "direction": "calm, close", "voice": "", "shot": "s04"}]
    data["cues"] = [{"id": "fx01", "sound": "a steel door unlocks", "duration": 1.0, "shot": "s02"}]
    data["voice"] = {"id": "", "describe": "a soft, warm, unhurried alto"}
    film.save(folder, data)
    names = [s["name"] for s in film.stages(folder, film.load(folder))]
    assert names.index("takes") < names.index("voice lines") < names.index("sound effects") < names.index("cut"), names
    want = f"si01.py order voice --shots l01 --film {folder}"
    assert stage("voice lines")["command"] == want, stage("voice lines")
    assert stage("takes")["command"] == want and "waits for its voice line l01" in stage("takes")["detail"], stage("takes")

    # a voice design came back: its previews wait for the film's voice to be picked
    for n in (1, 2, 3):
        tone(folder / "voice" / f"vo-l01-01-{n}.wav")
    order("vo-l01-01", "voice", "l01", "done", [f"voice/vo-l01-01-{n}.wav" for n in (1, 2, 3)],
          fields={"mode": "voice-design"})
    first = f"si01.py pick voice voice/vo-l01-01-1.wav --film {folder}"
    assert stage("voice lines")["command"] == first and stage("takes")["command"] == first, stage("voice lines")
    assert "voice/vo-l01-01-1.wav, voice/vo-l01-01-2.wav, voice/vo-l01-01-3.wav)" in stage("voice lines")["detail"]
    side = {"order": "vo-l01-01", "stage": "voice", "file": "voice/vo-l01-01-2.wav", "request": "el-1"}
    (folder / "voice" / "vo-l01-01-2.json").write_text(json.dumps(side), encoding="utf-8")
    text = refused("voice", "voice/vo-l01-01-2.wav", "holds no generated voice id", "not set")
    assert "—" not in text
    refused("voice", "voice/vo-l01-01-3.wav", "has no sidecar")
    (folder / "voice" / "vo-l01-01-2.json").write_text(json.dumps(dict(side, meta={"previews": [
        {"preview": 1, "generated_voice_id": "gen-a"}, {"preview": 2, "generated_voice_id": "gen-b"}]})), encoding="utf-8")
    refused("voice", "voice/vo-l01-01-2.wav", "does not say which one")
    assert film.load(folder)["voice"]["id"] == "", film.load(folder)["voice"]
    assert film._generated_id({"meta": {"preview": 2, "previews": [{"preview": 1, "generated_voice_id": "gen-a"},
                                                                  {"preview": 2, "generated_voice_id": "gen-b"}]}}) == ("gen-b", "")
    (folder / "voice" / "vo-l01-01-1.json").write_text(json.dumps(dict(
        side, file="voice/vo-l01-01-1.wav", meta={"preview": 1, "generated_voice_id": "gen-abc123", "seconds": 4.2})),
        encoding="utf-8")
    res = pick("voice", "voice/vo-l01-01-1.wav")
    voice = film.load(folder)["voice"]
    assert voice == {"id": "gen-abc123", "describe": "a soft, warm, unhurried alto", "generated": "gen-abc123",
                     "preview": "voice/vo-l01-01-1.wav"}, voice
    assert "keep_voice()" in res["line"] and "gen-abc123" in res["line"], res["line"]

    # the line's own order: written, locked, made, then its take picked
    assert stage("voice lines")["command"] == want, stage("voice lines")
    order("vo-l01-02", "voice", "l01", "draft")
    assert stage("voice lines")["command"] == f"si01.py lock orders:voice --film {folder}", stage("voice lines")
    order("vo-l01-02", "voice", "l01", "sent")
    assert stage("voice lines")["command"] == f"si01.py make --film {folder}", stage("voice lines")
    for n in (1, 2):
        tone(folder / "voice" / f"vo-l01-02-{n}.wav")
    order("vo-l01-02", "voice", "l01", "done", ["voice/vo-l01-02-1.wav", "voice/vo-l01-02-2.wav"])
    st = stage("voice lines")  # two takes of the line: both named, and the command picks the first
    assert st["command"] == f"si01.py pick l01 voice/vo-l01-02-1.wav --film {folder}", st
    assert "(l01: voice/vo-l01-02-1.wav, voice/vo-l01-02-2.wav)" in st["detail"], st
    take = tone(pick_dir / "stand down.wav", 1.2)
    res = pick("l01", take)
    line = film.load(folder)["lines"][0]
    assert line["file"] == "voice/l01-stand-down.wav" and (folder / line["file"]).exists(), line
    assert res["command"] == f"si01.py slice s04 --from voice/l01-stand-down.wav --film {folder}", res["command"]
    assert stage("voice lines")["done"], stage("voice lines")

    # the talking shot: first its slice from the line's take, then its talking take
    assert stage("takes")["command"] == res["command"], stage("takes")
    (folder / "song" / "slices" / "s04.json").write_text(json.dumps({"shot": "s04", "from": "voice/l01-stand-down.wav"}),
                                                          encoding="utf-8")
    assert stage("takes")["command"] == f"si01.py order talk --film {folder}", stage("takes")
    data = film.load(folder)
    next(s for s in data["shots"] if s["id"] == "s03").update(kind="sung", take="")
    film.save(folder, data)
    assert stage("takes")["command"] == f"si01.py order sung --film {folder}", stage("takes")

    # the cue: ordered, then picked; deliver needs its time too
    st = stage("sound effects")
    assert not st["done"] and st["command"] == f"si01.py order sfx --film {folder}", st
    res = pick("fx01", tone(pick_dir / "door.wav"))
    cue = film.load(folder)["cues"][0]
    assert cue["file"] == "sfx/fx01-door.wav" and (folder / cue["file"]).exists() and "\"at\"" in res["line"], res
    st = stage("sound effects")
    assert not st["done"] and "fx01" in st["detail"] and "\"at\" time" in st["command"], st
    data = film.load(folder)
    data["cues"][0]["at"] = 5.25
    film.save(folder, data)
    assert stage("sound effects")["done"], stage("sound effects")

    # ids that name nothing, or two things, and a sound given to a shot
    refused("s09", sheet, "Nothing in this film has the id", "shots s01", "lines l01", "cues fx01")
    data = film.load(folder)
    data["cues"].append({"id": "s01", "sound": "a click", "duration": 0.5})
    film.save(folder, data)
    refused("s01", sheet, "is the id of a shot and of a cue")
    data["cues"].pop()
    film.save(folder, data)
    refused("s04", take, "neither a picture nor a video", "si01.py pick l01 FILE")
    refused("l01", sheet, "is not a sound file")
    refused("l01", pick_dir / "missing.wav", "does not exist")
    res = film.cmd_where(Args(film=f))
    assert res["command"] and "—" not in res["line"], res


def _ff(*args) -> bytes:
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *map(str, args)],
                          capture_output=True, check=True).stdout


def _colour(path: Path) -> tuple:
    """The colour of a picture's middle pixel: (r, g, b), 0 to 255, read without scaling."""
    return tuple(_ff("-i", path, "-vf", "format=rgb24,crop=1:1:iw/2:ih/2", "-f", "rawvideo", "-")[:3])


def _pixels(path: Path, vf: str = "format=rgb24") -> str:
    """The md5 of a picture's first frame as RGB, after the filters in vf."""
    rows = [r for r in _ff("-i", path, "-vf", vf, "-frames:v", "1", "-f", "framemd5", "-").decode().splitlines()
            if r and not r.startswith("#")]
    return rows[0].split(",")[-1].strip()


def _wh(path: Path) -> tuple:
    from si01kit import media
    v = next(s for s in media.probe(path)["streams"] if s.get("codec_type") == "video")
    return int(v["width"]), int(v["height"])


def pick_parts(folder: Path, away: Path) -> None:
    """pick --crop and --frame: a new still in stills/ named after the shot (never its id twice), "source" in the
    shot, the soft and shape notes, refusals that leave nothing behind and give the exact fix, the same options for a
    place's sheet, and where naming the board sheet."""
    from si01kit import film, media
    from si01kit.out import Problem

    f = str(folder)

    def pick(ident, file, crop="", frame=None):
        return film.cmd_pick(Args(film=f, shot=ident, file=str(file), crop=crop, frame=frame))

    def shot(sid):
        return film.shot(film.load(folder), sid)

    import si01

    def parses(command: str) -> None:
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                si01.parser().parse_args(shlex.split(command)[1:])
        except SystemExit:
            raise AssertionError(f"the command line cannot run: {command}")

    def refused(ident, file, *words, **kw):
        before = (folder / "film.json").read_text(encoding="utf-8")
        listing = sorted(str(p.relative_to(folder)) for p in folder.rglob("*"))
        try:
            pick(ident, file, **kw)
        except Problem as exc:
            text = str(exc)
            for w in words:
                assert w in text, (w, text)
            assert "—" not in text, text
            assert (folder / "film.json").read_text(encoding="utf-8") == before, "a refusal changed film.json"
            assert sorted(str(p.relative_to(folder)) for p in folder.rglob("*")) == listing, "a refusal left files"
            for command in re.findall(r"si01\.py pick \S+ \S+(?: --frame -?\d+)?(?: --crop \S+)? --film \S+", text):
                assert not command.endswith((",", ".", ")")), (command, text)
                parses(command)  # every fix it offers is a command the person can run as it stands
            return text
        raise AssertionError(f"pick {ident} {file} {kw} should have been refused")

    # a picture with one colour in each quarter: red, lime / blue, white
    quad = folder / "stills" / "quad.png"
    fixtures.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=960x540", "-f", "lavfi", "-i", "color=c=lime:s=960x540",
                    "-f", "lavfi", "-i", "color=c=blue:s=960x540", "-f", "lavfi", "-i", "color=c=white:s=960x540",
                    "-filter_complex", "[0][1]hstack[t];[2][3]hstack[b];[t][b]vstack", "-frames:v", "1", quad)

    # a crop in fractions: the top right quarter, as a new still named after the shot, its source in the shot
    res = pick("s01", "stills/quad.png", crop="0.5,0,0.5,0.5")
    s = shot("s01")
    assert s["still"] == "stills/s01-quad-crop.png" and s["source"] == {
        "file": "stills/quad.png", "crop": [960, 0, 960, 540], "size": [1920, 1080]}, s
    r, g, b = _colour(folder / s["still"])
    assert g > 240 and r < 15 and b < 15 and _wh(folder / s["still"]) == (960, 540), (r, g, b)
    assert "a 960 x 540 crop of stills/quad.png, 960 pixels from its left edge and 0 from its top" in res["line"], res
    assert "scales it up 2.0 times" in res["line"] and "look soft" in res["line"], res["line"]
    assert "the cut shows that take" in res["line"] and "si01.py order take --shots s01" in res["line"], res["line"]
    assert res["result"]["scale"] == 2.0 and str(folder / s["still"]) in res["files"], res
    assert res["command"] == f"si01.py where --film {folder}", res["command"]
    assert "Picked stills/s01-quad-crop.png as the still of s01" in (folder / "notes.md").read_text(encoding="utf-8")
    # the same crop in pixels is the same picture: the file is used again, not doubled
    pick("s01", "stills/quad.png", crop="960,0,960,540")
    assert sorted(p.name for p in (folder / "stills").glob("s01-quad*")) == ["s01-quad-crop.png"]
    # a crop of the shot's own s01.png is s01-crop.png, never s01-s01; a crop of that crop is numbered, not crop-crop
    res = pick("s01", "stills/s01.png", crop="0,0,0.75,0.75")
    assert shot("s01")["still"] == "stills/s01-crop.png" and _wh(folder / "stills" / "s01-crop.png") == (1440, 810)
    assert "look soft" not in res["line"] and "shape" not in res["line"], res["line"]  # 1.33 times, the frame's shape
    pick("s01", "stills/s01-crop.png", crop="0,0,0.5,0.5")
    assert shot("s01")["still"] == "stills/s01-crop-2.png" and shot("s01")["source"]["file"] == "stills/s01-crop.png"
    assert not list((folder / "stills").glob("*s01-s01*")) and not list((folder / "stills").glob("*crop-crop*"))

    # a crop of another shape: the cut keeps its middle, and the crop of the frame's shape around it is offered
    res = pick("s02", "stills/quad.png", crop="0,0,0.25,0.5")
    assert "keeps 50 % of its height" in res["line"] and "--crop 0,0,0.5,0.5 --film" in res["line"], res["line"]
    res = pick("s02", "stills/quad.png", crop="0,0,480,540")
    assert "--crop 0,0,960,540 --film" in res["line"] and shot("s02")["source"]["crop"] == [0, 0, 480, 540], res

    # crops that do not fit, or are not written as a crop: refused with the crop that is, and nothing written
    text = refused("s01", "stills/quad.png", "past the right and bottom edges", "--crop 0.4,0.4,0.6,0.6 --film",
                   crop="0.5,0.5,0.6,0.6")
    assert "corners" not in text, text
    refused("s01", "stills/quad.png", "past the right edge", "--crop 0,0,1920,540 --film", "two corners",
            "--crop 960,0,960,540 --film", crop="960,0,1920,540")
    refused("s01", "stills/quad.png", "past the left edge", "--crop 0,0,0.5,0.5 --film", crop="-0.1,0,0.5,0.5")
    refused("s01", "stills/quad.png", "As much of it as fits", "--crop 0,0,1,0.5 --film", crop="0,0,1.5,0.5")
    refused("s01", "stills/quad.png", "mixes fractions and pixels", "480,270,960,540", crop="100,50,0.5,0.5")
    refused("s01", "stills/quad.png", "four numbers", "0.25,0.25,0.5,0.5", crop="0.1,0.2,0.3")
    refused("s01", "stills/quad.png", "four numbers", crop="left,top,wide,high")
    refused("s01", "stills/quad.png", "has no size", crop="0,0,0,0.5")
    refused("s01", "stills/quad.png", "less than a pixel", crop="0,0,0.0001,0.5")

    # a frame of a take, at the film's fps: exactly that frame, its colours read the way the cut reads them
    take = folder / "takes" / "s01.mp4"
    count = media.count_frames(take)  # made at the film's 24 fps, so its own frames are the film's
    res = pick("s02", "takes/s01.mp4", frame=10)
    s = shot("s02")
    assert s["still"] == "stills/s02-s01-frame-10.png" and s["source"] == {"file": "takes/s01.mp4", "frame": 10}, s
    assert "frame 10 of takes/s01.mp4 (0.417 s in, at the film's 24 fps)" in res["line"], res["line"]
    assert "look soft" not in res["line"] and _wh(folder / s["still"]) == (1280, 720), res["line"]  # 1.5 times
    mine = _pixels(folder / s["still"])
    read = "scale=in_color_matrix=bt709:in_range=tv,format=rgb24"  # the cut reads an untagged 720-line take as BT.709
    assert mine == _pixels(take, f"fps=24,select=eq(n\\,10),{read}"), "not frame 10 as the cut shows it"
    assert mine != _pixels(take, f"fps=24,select=eq(n\\,11),{read}"), "frames 10 and 11 should differ"
    assert mine != _pixels(take, "fps=24,select=eq(n\\,10),scale=in_color_matrix=bt601:in_range=tv,format=rgb24"), \
        "the colours should be read as BT.709, not BT.601"
    res = pick("s02", "takes/s01.mp4", frame=-1)
    assert shot("s02")["still"] == f"stills/s02-s01-frame-{count - 1}.png", shot("s02")
    assert shot("s02")["source"]["frame"] == count - 1 and f"the last frame of takes/s01.mp4, frame {count - 1}" in \
        res["line"], res["line"]
    t30 = fixtures.take(folder / "takes", "t30.mp4", seconds=2.0, fps=30)  # 60 frames of its own, 48 at the film's 24
    pick("s02", "takes/t30.mp4", frame=-1)
    assert shot("s02")["source"] == {"file": "takes/t30.mp4", "frame": 47}, shot("s02")
    assert _pixels(folder / shot("s02")["still"]) == _pixels(t30, f"fps=24,select=eq(n\\,47),{read}")
    refused("s02", "takes/t30.mp4", "has 48 frames at the film's 24 fps, 0 to 47", "--frame 47 --film", frame=48)
    refused("s02", "takes/s01.mp4", f"has {count} frames at the film's 24 fps, 0 to {count - 1}",
            f"--frame {count - 1} --film", frame=count)
    refused("s02", "takes/s01.mp4", "counts back past its first frame", f"-{count} its first", "--frame 0 --film",
            frame=-(count + 1))
    refused("s02", "takes/s01.mp4", "is a take", "--frame 0 --crop 0,0,0.5,0.5 --film", crop="0,0,0.5,0.5")
    refused("s02", "stills/quad.png", "--frame takes one frame of a take", "si01.py pick s02 stills/quad.png --film",
            frame=3)
    refused("s02", folder / "song" / "song.wav", "neither a picture nor a take", frame=3)
    # part of a frame
    res = pick("s03", "takes/s01.mp4", frame=5, crop="0,0,0.5,0.5")
    assert shot("s03")["still"] == "stills/s03-s01-frame-5-crop.png" and shot("s03")["source"] == {
        "file": "takes/s01.mp4", "frame": 5, "crop": [0, 0, 640, 360], "size": [1280, 720]}, shot("s03")
    assert "scales it up 3.0 times" in res["line"] and "a 640 x 360 crop of frame 5 of takes/s01.mp4" in res["line"]
    # a plain pick of a take keeps the still's source; a plain pick of another still drops it
    pick("s03", "takes/s03.mp4")
    assert shot("s03")["source"]["frame"] == 5
    pick("s03", "stills/s03.png")
    assert "source" not in shot("s03") and shot("s03")["still"] == "stills/s03.png", shot("s03")

    # a take from outside the film: copied in beside the still made from it; a still shot gets no note on takes
    fixtures.take(away, "far take.mp4", seconds=1.0)
    data = film.load(folder)
    film.shot(data, "s04")["kind"] = "still"
    film.save(folder, data)
    res = pick("s04", away / "far take.mp4", frame=0)
    s = shot("s04")
    assert s["source"] == {"file": "takes/s04-far-take.mp4", "frame": 0} and (folder / s["source"]["file"]).exists(), s
    assert s["still"] == "stills/s04-far-take-frame-0.png" and "far take.mp4 came from outside the film, so a copy " \
        "of it is in takes/s04-far-take.mp4." in res["line"], res
    assert "the cut shows that take" not in res["line"] and str(folder / "takes" / "s04-far-take.mp4") in res["files"]

    # a place's sheet takes the same options; a line, a cue and the film's voice take a sound, so they refuse them
    data = film.load(folder)
    data["places"] = [{"id": "p01", "name": "the bunker", "description": "a concrete bunker", "sheets": []}]
    data["lines"] = [{"id": "l01", "line": "Stand down.", "shot": "s04"}]
    data["cues"] = [{"id": "fx01", "sound": "a steel door unlocks", "duration": 1.0}]
    film.save(folder, data)
    res = pick("p01", "takes/s01.mp4", frame=3, crop="0,0,0.5,0.5")
    assert film.load(folder)["places"][0]["sheets"] == ["sheets/p01-s01-frame-3-crop.png"], film.load(folder)["places"]
    assert res["line"].startswith("Made sheets/p01-s01-frame-3-crop.png from a 640 x 360 crop of frame 3"), res
    assert res["result"]["source"]["crop"] == [0, 0, 640, 360] and _wh(folder / "sheets" / "p01-s01-frame-3-crop.png") \
        == (640, 360) and shot("s03")["still"] == "stills/s03.png", res
    refused("l01", quad, "takes a sound", "si01.py pick l01 FILE", crop="0,0,0.5,0.5")
    refused("fx01", quad, "takes a sound", frame=0)
    refused("voice", quad, "without --crop or --frame", frame=0)
    for bad in ("2.5", "last", True):
        try:
            film._frame_arg(bad)
            raise AssertionError(f"--frame {bad!r} should be refused")
        except Problem as exc:
            assert "whole number" in str(exc), str(exc)
    given = (film._frame_arg(None), film._frame_arg(""), film._frame_arg("-3"), film._frame_arg(7))
    assert given == (None, None, -3, 7), given
    assert not [p for p in folder.rglob(".pick-*")], "a work folder was left behind"

    # the command line takes a negative frame (s01's own take, so the name holds s01 once), and a refusal is a plain
    # line with exit 2
    script = Path(si01.__file__)
    ran = subprocess.run([sys.executable, "-I", str(script), "pick", "s01", "takes/s01.mp4", "--frame", "-1",
                          "--film", f], capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0 and f"now uses stills/s01-frame-{count - 1}.png" in ran.stdout, ran
    from si01kit import out  # the next line is a command to paste in any folder: python3 and this si01.py's full path
    assert f"next: {out.script()} where --film {out.arg(folder)}\n" in ran.stdout, ran.stdout
    assert out.script() == f"python3 {out.arg(script.resolve())}", out.script()
    ran = subprocess.run([sys.executable, "-I", str(script), "pick", "s01", "takes/s01.mp4", "--frame", "9999",
                          "--film", f], capture_output=True, text=True, timeout=60)
    assert ran.returncode == 2 and ran.stderr.startswith(f"si01: s01.mp4 has {count} frames"), ran

    # where shows the board as a sheet too, and every command it gives on its own parses
    stages = film.stages(folder, film.load(folder))
    board = next(st for st in stages if st["name"] == "board")
    here = f"--film {film.arg(folder)}"  # a person may run any of them from another folder
    for words in ("si01.py board", "si01.py cut --board --review", "si01.py lock board"):
        assert f"{words} {here}" in board["command"], (words, board)
    assert f"si01.py shot SHOT FIELD=VALUE ... {here}" in board["command"], board
    for st in stages:
        if st["command"].startswith("si01.py "):
            parses(st["command"])


def pick_spellings_and_check(folder: Path, away: Path) -> None:
    """A film's file named by another path (a hard link: two names, one file, as a Mac's or Windows's disk gives for
    another case) is never copied onto itself; a path spelled another way that the file system says is the film's is
    read as the film's; and a picked still is checked, its fails said with the crop and the order that fix them."""
    import os
    from si01kit import film

    f = str(folder)
    inside = folder / "stills" / "s01-linked.png"
    _picture(inside, "1920x1080")
    twin = away / "s01-linked.png"
    os.link(inside, twin)
    res = film.cmd_pick(Args(film=f, shot="s01", file=str(twin)))
    assert film.shot(film.load(folder), "s01")["still"] == "stills/s01-linked.png", res
    assert sorted(p.name for p in (folder / "stills").glob("s01-linked*")) == ["s01-linked.png"]

    # a path the file system says is the film's, spelled another way (here, through a stand-in for os.stat)
    fake, real = str(away.resolve() / "OTHER-SPELLING"), str(folder.resolve())
    real_os = film.os

    class Spelled:
        path = os.path

        def __getattr__(self, name):
            return getattr(os, name)

        @staticmethod
        def stat(p, *a, **k):
            p = str(p)
            return os.stat(real + p[len(fake):] if p.startswith(fake) else p, *a, **k)

    film.os = Spelled()
    try:
        got = film._in_film(folder, Path(fake) / "stills" / "s01-linked.png")
        assert got == folder.resolve() / "stills" / "s01-linked.png", got
        assert film._inside(folder, Path(fake) / "sheets" / "x.png", "sheets")
        assert not film._inside(folder, away / "s01-linked.png")
    finally:
        film.os = real_os

    # a square still in a 16:9 film: the check's fail is said, then the crop of the frame's shape, then the order
    square = away / "square.png"
    _picture(square, "1024x1024")
    res = film.cmd_pick(Args(film=f, shot="s02", file=str(square)))
    line = res["line"]
    assert "The still check fails it:" in line and "crops away 44%" in line and "scales it up 1.9 times" in line, line
    assert "--crop 0,224,1024,576 --film" in line and "si01.py order still --shots s02" in line, line
    assert res["result"]["check"]["fails"] == 1 and "The pick stands" in line, res["result"]
    assert film.shot(film.load(folder), "s02")["still"] == "stills/s02-square.png"
    crop = re.search(r"si01\.py pick s02 \S+ --crop \S+ --film \S+", line).group(0)
    with contextlib.redirect_stderr(io.StringIO()):
        import si01
        si01.parser().parse_args(shlex.split(crop)[1:])
    res = film.cmd_pick(Args(film=f, shot="s02", file="stills/s02-square.png", crop="0,224,1024,576"))
    assert "The still check" not in res["line"] and "keeps" not in res["line"], res["line"]
    # a full-size still says nothing more
    res = film.cmd_pick(Args(film=f, shot="s03", file="stills/s01-linked.png"))
    assert res["line"] == "s03 now uses stills/s01-linked.png as its still.", res["line"]


def take_entries(folder: Path, away: Path) -> None:
    """The cut's entry into a take follows the take: the frames its order says its model springs in over, the frames of
    sound a sung take got before its shot, 0 for any other take; and an entry set by hand is kept."""
    from si01kit import film

    f = str(folder)

    def saved(order_id: str, info) -> str:  # a take as make files it: the video, its sidecar, and the order's file
        video = fixtures.take(folder / "takes", f"{order_id}-1.mp4", seconds=0.5, size="320x180")
        video.with_suffix(".json").write_text(json.dumps({"order": order_id}), encoding="utf-8")
        if info is not None:
            (folder / "orders" / f"{order_id}.json").write_text(json.dumps({"id": order_id, "info": info}), encoding="utf-8")
        return film.rel(folder, video)

    def pick(file: str) -> tuple:
        line = film.cmd_pick(Args(film=f, shot="s04", file=str(folder / file)))["line"]
        return film.shot(film.load(folder), "s04")["enter"], line

    def by_hand(enter: int) -> None:
        data = film.load(folder)
        film.shot(data, "s04")["enter"] = enter
        film.save(folder, data)

    (folder / "orders").mkdir(exist_ok=True)
    springs, plain = saved("tk-s04-91", {"enter": 3}), saved("tk-s04-92", {})
    by_hand(0)
    enter, line = pick(springs)
    assert enter == 3 and "enters it 3 frames in" in line and "shot s04 enter=0" in line, (enter, line)
    enter, line = pick(plain)  # back to a take that starts clean: its first frames are not cut off
    assert enter == 0 and "from its first frame" in line, (enter, line)
    assert pick(springs)[0] == 3
    by_hand(0)
    assert pick(springs) == (0, f"s04 now uses {springs} as its take."), "the same take again keeps the person's entry"
    by_hand(12)
    enter, line = pick(plain)
    assert enter == 12 and "frame" not in line, (enter, line)
    # a sung or talking take follows a slice that starts before its shot, so the cut enters it where the shot starts
    by_hand(0)
    enter, line = pick(saved("sg-s04-94", {"lead_frames": 5}))
    assert enter == 5 and "5 frames in: the sound it was sent starts" in line and "--shot s04" in line, (enter, line)
    assert pick(plain)[0] == 0 and pick(saved("sg-s04-95", {"lead_frames": 0}))[0] == 0
    # a repaired take starts as the one it was made from, and keeps the entry the person gave that one
    assert pick(springs)[0] == 3
    repair = saved("ed-s04-96", {"edits": "take"})
    order = folder / "orders" / "ed-s04-96.json"
    order.write_text(json.dumps(dict(json.loads(order.read_text(encoding="utf-8")),
                                     attach=[{"file": springs, "role": "source"}])), encoding="utf-8")
    assert pick(repair) == (3, f"s04 now uses {repair} as its take.")
    assert pick(plain)[0] == 0 and pick(repair)[0] == 3
    assert pick(springs)[0] == 3
    by_hand(1)
    assert pick(repair)[0] == 1
    # no order, no sidecar, or a sidecar that is not one: frame 0, and never an error
    by_hand(0)
    lost = saved("tk-s04-93", None)
    assert pick(lost)[0] == 0
    (folder / lost).with_suffix(".json").write_text("[1, 2]", encoding="utf-8")
    assert pick(springs)[0] == 3 and pick(lost)[0] == 0
    outside = fixtures.take(away, "made-elsewhere.mp4", seconds=0.5, size="320x180")
    assert pick(springs)[0] == 3
    film.cmd_pick(Args(film=f, shot="s04", file=str(outside)))
    assert film.shot(film.load(folder), "s04")["enter"] == 0


def _picture(path: Path, size: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fixtures.ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={size}:d=1", "-frames:v", "1", path)
    return path


def text_and_paths() -> None:
    """The files people's editors save (UTF-8 with or without a byte order mark, UTF-16, Windows-1252), a path quoted
    so a printed command runs as it stands, and the next command printed in full for any folder."""
    import os
    import si01
    from si01kit import out
    from si01kit.out import Problem

    d = Path(fixtures.workdir("text"))
    try:
        cases = {"utf8.txt": "it\u2019s here\n".encode("utf-8"), "bom.txt": b"\xef\xbb\xbfit\xe2\x80\x99s here\n",
                 "u16le.txt": "it\u2019s here\r\n".encode("utf-16"), "u16be.txt": b"\xfe\xff" + "it\u2019s here\n".encode(
                     "utf-16-be"), "cp1252.txt": b"it\x92s here\r\n", "crlf.txt": b"it\xe2\x80\x99s here\r\n"}
        for name, raw in cases.items():
            (d / name).write_bytes(raw)
            notes = []
            assert out.read_text(d / name, notes) == "it\u2019s here\n", (name, out.read_text(d / name))
            assert bool(notes) == (name == "cp1252.txt") and "\u2014" not in " ".join(notes), (name, notes)
        for name, raw in (("bom.json", b"\xef\xbb\xbf{\"a\": 1}"), ("u16.json", "{\"a\": 1}".encode("utf-16"))):
            (d / name).write_bytes(raw)
            assert out.read_json(d / name) == {"a": 1}, name
        (d / "ansi.json").write_bytes(b"{\"a\": \"caf\xe9\"}")
        try:
            out.read_json(d / "ansi.json")
            raise AssertionError("a film.json that is not UTF-8 must be refused plainly")
        except Problem as exc:
            assert "Save it again as UTF-8" in str(exc), str(exc)
        out.write_json(d / "w.json", {"b": "\u2019"})
        assert out.read_json(d / "w.json") == {"b": "\u2019"} and [p.name for p in d.iterdir() if "w.json" in p.name] \
            == ["w.json"], "no temporary file is left beside it"
        # notes.md written with Windows line ends keeps its log when the next command adds a line
        from si01kit import film
        (d / "notes.md").write_bytes(b"# x\r\n\r\n## State\r\n\r\n- x\r\n\r\n## Log\r\n- 2026-11-28 first\r\n")
        film.log(d, "second")
        log = (d / "notes.md").read_text(encoding="utf-8").split("## Log\n", 1)[1]
        assert log.count("\n- ") == 1 and "first" in log and "second" in log, log

        # a path as one argument: as it is when no shell reads it, else quoted, and read back whole by a shell
        for path in ("/Users/ann/films/hold-the-line", "/Users/ann/My Films (2026)/x", "/tmp/Tom's songs/a",
                     "/tmp/100% Hits/a", "/tmp/a$HOME/b", "/tmp/x!y/z", "/tmp/[brackets]/z", "C:/Users/a b"):
            quoted = out.arg(path)
            assert shlex.split(quoted) == [path], (path, quoted)
            assert (quoted == path) == (path == "/Users/ann/films/hold-the-line"), quoted
        assert out.arg("/Users/ann/My Films/x") == '"/Users/ann/My Films/x"', out.arg("/Users/ann/My Films/x")
        real_windows = out._windows
        out._windows = lambda: True  # the Windows form: cmd and PowerShell take double quotes, and \ is a plain letter
        try:
            assert out.arg("C:\\Users\\ann\\films\\x") == "C:\\Users\\ann\\films\\x"
            assert out.arg("C:\\Users\\Ann Smith\\OneDrive - Co\\x") == '"C:\\Users\\Ann Smith\\OneDrive - Co\\x"'
            assert out.script().startswith("py "), out.script()
        finally:
            out._windows = real_windows
        # the next command, printed in full: python3 and this si01.py's path, then the command as the kit names it
        script = Path(si01.__file__).resolve()
        assert out.script() == f"python3 {out.arg(script)}" and os.name != "nt"
        assert out.runnable("si01.py where --film /f") == f"{out.script()} where --film /f"
        said = out.runnable("Write story.md, then: si01.py lock story --film /f (see si01.py where)")
        assert said.count(out.script()) == 2 and "story.md" in said, said
        assert out.runnable("") == "" and out.runnable("look at /x/si01.py.bak") == "look at /x/si01.py.bak"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            out.emit(out.done({}, "a line", "si01.py where --film /f"), False)
        assert buf.getvalue() == f"a line\nnext: {out.script()} where --film /f\n", buf.getvalue()
        # a command named in the line itself keeps its short form, and what that stands for is said once, before next:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            out.emit(out.done({}, "Cut again (si01.py cut), then look (si01.py check X).", "si01.py where"), False)
        lines = buf.getvalue().splitlines()
        assert len(lines) == 3 and f"Type si01.py here as {out.script()}," in lines[1], lines
        assert lines[2] == f"next: {out.script()} where" and not out.short_form("the folder beside si01.py"), lines
        assert not out.short_form(out.runnable("Then: si01.py cut")), "a full command needs no explaining"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            out.emit(out.done({}, "a line", "si01.py where --film /f"), True)
        assert json.loads(buf.getvalue())["command"] == "si01.py where --film /f"  # agents read the short form
    finally:
        fixtures.cleanup(d)


def start_sheets_and_spaces() -> None:
    """start with a lyric sheet saved as Windows-1252 or UTF-16 makes the film, with the sheet saved as UTF-8; a film
    under a folder with spaces and brackets gives next commands that run as they stand; a title Windows keeps for a
    device gets a folder it can make."""
    from si01kit import film

    base = Path(fixtures.workdir("start")) / "My Films (2026)"
    base.mkdir()
    try:
        src = fixtures.song(base, seconds=4.0)
        for name, raw, said in (("ansi", b"I don\x92t know\nwhere you go\n", "Windows-1252"),
                                ("wide", "I don\u2019t know\nwhere you go\n".encode("utf-16"), "")):
            sheet = base / f"{name}.txt"
            sheet.write_bytes(raw.replace(b"\n", b"\r\n") if name == "ansi" else raw)
            res = film.cmd_start(Args(title=f"Test {name}", song=str(src), lyrics=str(sheet), dir=str(base)))
            folder = Path(res["result"]["folder"])
            text = (folder / "song" / "lyrics.txt").read_bytes()
            assert text.decode("utf-8") == "I don\u2019t know\nwhere you go\n", text
            assert (said in res["line"]) if said else "Windows-1252" not in res["line"], res["line"]
            where = film.cmd_where(Args(film=str(folder)))
            assert "todo  lyrics" not in where["line"], where["line"]
            for command in (where["command"], res["command"]):
                tokens = shlex.split(command)
                assert tokens[0] == "si01.py", command
                with contextlib.redirect_stderr(io.StringIO()):
                    import si01
                    parsed = si01.parser().parse_args(tokens[1:])
                assert Path(parsed.film) == folder, (command, parsed.film)
        assert film.slugify("CON") == "con-film" and film.slugify("Com1!") == "com1-film", film.slugify("CON")
        assert film.slugify("Hold the Line") == "hold-the-line" and film.slugify("!!!") == "film"
    finally:
        fixtures.cleanup(base.parent)


def bad_input_and_kept_work() -> None:
    """A wrong file is a plain si01: line, never a traceback, and a refused start leaves no half-made folder. A picks
    yes goes stale when two shots swap their picks; orders: alone locks nothing; a pick from drop/ is copied, so make's
    filing cannot take it away; a fractional fps works; plan --replace keeps the written board; an accented title
    keeps its letters and titles with no Latin letter get numbered folders."""
    import os
    import si01
    from si01kit import film, make
    from si01kit.out import Problem

    base = Path(fixtures.workdir("bad-input"))
    folder = fixtures.film("kept-test", shots=4)
    script, f = Path(si01.__file__), str(folder)
    try:
        song = fixtures.song(base, seconds=4.0)
        (base / "a folder").mkdir()
        for kw in ({"song": str(base / "a folder")}, {"song": str(song), "lyrics": str(base / "a folder")}):
            try:
                film.cmd_start(Args(**{"title": "Bad One", "lyrics": None, "dir": str(base), **kw}))
                raise AssertionError(f"start must refuse a folder: {kw}")
            except Problem as exc:
                assert "is a folder" in str(exc), str(exc)
        if os.name != "nt" and os.geteuid() != 0:  # files nobody may read (root reads everything)
            shut_txt, shut_png = base / "shut.txt", fixtures.still(base, "shut.png")
            shut_txt.write_text("hello\n")
            for p in (shut_txt, shut_png):
                p.chmod(0)
            for argv in (["start", "Bad Two", "--song", str(song), "--lyrics", str(shut_txt), "--dir", str(base)],
                         ["pick", "s01", str(shut_png), "--film", f],
                         ["map", "--from", "manual", "--file", str(shut_txt), "--film", f]):
                ran = subprocess.run([sys.executable, "-I", str(script), *argv], capture_output=True, text=True,
                                     timeout=120)
                assert ran.returncode == 2 and ran.stderr.startswith("si01: ") and "Traceback" not in ran.stderr, \
                    (argv, ran.returncode, ran.stderr)
            assert not (base / "bad-two").exists(), "a refused start leaves no half-made folder"
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in (["start", "T", "--song", "s.wav", "--film", f], ["key", "list", "--film", f]):
                try:
                    si01.parser().parse_args(argv)
                    raise AssertionError(f"{argv[0]} takes no --film: it would be ignored")
                except SystemExit as exc:
                    assert exc.code == 2
        try:
            film.cmd_plan(Args(film=f, shots=None, length=float("nan"), replace=True))
            raise AssertionError("plan --length nan must be refused")
        except Problem as exc:
            assert "--length" in str(exc), str(exc)
        try:
            film.cmd_lock(Args(film=f, name="orders:"))
            raise AssertionError("orders: alone must lock nothing")
        except Problem as exc:
            assert "orders:all" in str(exc), str(exc)
        # two shots that swap their picks after the yes send it back
        film.cmd_lock(Args(film=f, name="picks"))
        data = film.load(folder)
        a, b = data["shots"][0], data["shots"][1]
        a["still"], b["still"] = b["still"], a["still"]
        film.save(folder, data)
        assert film.lock_state(folder, film.load(folder), "picks") == "stale"
        # a still saved in drop/ under its order's name is copied when picked: make files the one in drop/ away
        dropped = fixtures.still(folder / "drop", "st-s03-01.png", "orchid")
        film.cmd_pick(Args(film=f, shot="s03", file=str(dropped)))
        order = {"id": "st-s03-01", "stage": "still", "shot": "s03", "target": "s03", "tool": "gpt-image",
                 "route": "paste", "prompt": "p", "fields": {}, "attach": [], "count": 1, "status": "locked",
                 "requests": [], "results": []}
        (folder / "orders" / "st-s03-01.json").write_text(json.dumps(order))
        make._file_drops(folder, film.load(folder), [order], make.Report(), False)
        still = film.shot(film.load(folder), "s03")["still"]
        assert still.startswith("stills/") and (folder / still).exists() and not dropped.exists(), still
        # a new file with an earlier pick's name never writes over it: s04 uses the copy s01 picked first
        (base / "one").mkdir()
        (base / "two").mkdir()
        film.cmd_pick(Args(film=f, shot="s01", file=str(fixtures.still(base / "one", "x.png", "steelblue"))))
        film.cmd_pick(Args(film=f, shot="s04", file=str(folder / film.shot(film.load(folder), "s01")["still"])))
        first = (folder / "stills" / "s01-x.png").read_bytes()
        film.cmd_pick(Args(film=f, shot="s01", file=str(fixtures.still(base / "two", "x.png", "darkred"))))
        data = film.load(folder)
        assert film.shot(data, "s04")["still"] == "stills/s01-x.png" and film.shot(data, "s01")["still"] == "stills/s01-x-2.png"
        assert (folder / "stills" / "s01-x.png").read_bytes() == first, "s04's picture changed without a pick"
        # a fractional fps, as the cut reads it; plan --replace keeps the written board in set-aside/
        data = film.load(folder)
        data["frame"]["fps"] = "30000/1001"
        film.save(folder, data)
        assert abs(film.frame_rate(data) - 29.97) < 0.01
        res = film.cmd_plan(Args(film=f, shots=3, length=None, replace=True))
        kept = res["result"]["set_aside"]
        assert kept.startswith("set-aside/board-") and len(film.load(folder)["shots"]) == 3, res["result"]
        assert [s["scene"] for s in json.loads((folder / kept).read_text())["shots"]][0] == "test scene 1"
        assert film.slugify("Café Night") == "cafe-night", film.slugify("Café Night")
        made = [Path(film.cmd_start(Args(title=t, song=str(song), lyrics=None, dir=str(base)))["result"]["folder"]).name
                for t in ("夜のうた", "日本の夜")]
        assert made == ["film", "film-2"], made
    finally:
        for p in base.glob("shut.*"):
            p.chmod(0o644)
        fixtures.cleanup(base)
        fixtures.cleanup(folder.parent)


def locks_fixes_and_deliver(folder: Path) -> None:
    """The look's yes leaves the sheets out (and a yes recorded before still counts); a fix in the master does not
    send the person back to the cut, only to the yes on the picks, shown on the master; deliver is done only while
    out/master.mp4 was made from the cut as it is; orders' ._NAME companions are not read as orders."""
    import hashlib
    import os
    import time
    from si01kit import film
    from si01kit.out import sha256_data

    f = str(folder)

    def stage(name):
        return next(s for s in film.stages(folder, film.load(folder)) if s["name"] == name)

    (folder / "orders" / "._st-s01-01.json").write_bytes(b"\x00\x05\x16\x07 not json")  # what macOS writes beside
    film.cmd_lock(Args(film=f, name="look"))
    data = film.load(folder)
    her = next(c for c in data["cast"] if c["id"] == "si01")
    her["sheets"] = list(her.get("sheets") or []) + ["sheets/new-sheet.jpg"]
    data["cast"].append({"id": "c01", "name": "Mara", "description": "the harbour master", "sheets": []})
    film.save(folder, data)
    assert film.lock_state(folder, film.load(folder), "look") == "stale", "a new person changes the look"
    data["cast"].pop()
    film.save(folder, data)
    assert film.lock_state(folder, film.load(folder), "look") == "locked", "a sheet picked after the yes keeps it"
    data["locks"]["look"]["hash"] = sha256_data({"look": data["look"], "frame": data["frame"], "cast": data["cast"]})
    film.save(folder, data)
    assert film.lock_state(folder, film.load(folder), "look") == "locked", "a yes recorded the earlier way"
    data["look"]["outfit"] = "promo"
    film.save(folder, data)
    assert film.lock_state(folder, film.load(folder), "look") == "stale"

    # a cut, its words and a master made from them, then a fix of s01 in the master
    for rel in ("cut/cut.mp4", "cut/review.mp4", "cut/words.mp4", "out/master.mp4"):
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(rel.encode())
        time.sleep(0.01)
    sha = hashlib.sha256((folder / "cut" / "words.mp4").read_bytes()).hexdigest()
    rec = {"version": 1, "source": "cut/words.mp4", "source_sha": sha, "fixes": []}
    (folder / "out" / "deliver.json").write_text(json.dumps(rec), encoding="utf-8")
    old = time.time() - 100
    for s in film.load(folder)["shots"]:
        for k in ("still", "take"):
            os.utime(folder / s[k], (old, old))
    assert stage("cut")["done"] and stage("deliver")["done"], (stage("cut"), stage("deliver"))
    fixed = folder / "takes" / "s01-fix-1.mp4"
    fixed.write_bytes(b"the fixed take")
    data = film.load(folder)
    film.shot(data, "s01")["take"] = "takes/s01-fix-1.mp4"
    film.save(folder, data)
    os.utime(folder / "out" / "master.mp4", None)  # fix writes the master after the pick
    assert stage("cut")["detail"] == "older than a pick" and not stage("cut")["done"], "a pick newer than the cut"
    rec["fixes"] = [{"shot": "s01", "file": "takes/s01-fix-1.mp4"}]
    (folder / "out" / "deliver.json").write_text(json.dumps(rec), encoding="utf-8")
    assert stage("cut")["done"], stage("cut")  # the master holds that pick already
    film.cmd_lock(Args(film=f, name="picks"))
    film.cmd_lock(Args(film=f, name="cut"))
    data = film.load(folder)
    film.shot(data, "s02")["still"] = "stills/s01.png"  # any other change sends the yes on the picks back
    film.save(folder, data)
    st = stage("picks")
    assert not st["done"] and "out/master.mp4 (it holds the fix of s01)" in st["command"], st
    assert stage("deliver")["done"], stage("deliver")
    # the words drawn again, after the master: deliver is named until the master is made from them
    time.sleep(0.01)
    (folder / "cut" / "words.mp4").write_bytes(b"words drawn again")
    st = stage("deliver")
    assert not st["done"] and st["detail"] == "out/master.mp4 was made from an older cut/words.mp4", st
    assert st["command"] == f"si01.py deliver --film {folder}", st
    rec["source_sha"] = hashlib.sha256(b"words drawn again").hexdigest()  # deliver made it from these bytes
    (folder / "out" / "deliver.json").write_text(json.dumps(rec), encoding="utf-8")
    assert stage("deliver")["done"], stage("deliver")
    for rel in ("cut/cut.mp4", "cut/review.mp4", "cut/words.mp4", "out/master.mp4", "out/deliver.json"):
        (folder / rel).unlink()


def plan_says_every_split(folder: Path) -> None:
    """plan names every cut that falls inside a sung line, each with the command that moves it, and says how many
    stills and takes the board asks for and which way each goes."""
    import si01
    from si01kit import film

    f = str(folder)
    smap = fixtures.song_map()
    smap["lines"] = [{"text": f"line {i}", "start": 2.0 * i - 0.5, "end": 2.0 * i + 0.8} for i in range(1, 8)]
    smap["words"] = [{"w": f"w{i}", "start": 2.0 * i - 0.5, "end": 2.0 * i + 0.8, "line": i - 1} for i in range(1, 8)]
    (folder / "song" / "map.json").write_text(json.dumps(smap), encoding="utf-8")
    res = film.cmd_plan(Args(film=f, shots=8, length=None, replace=True, kind="shot"))
    split = res["result"]["split"]
    assert len(split) == 7 and len(res["result"]["moves"]) == 7, res["result"]
    listed = [x for x in res["line"].splitlines() if x.startswith("- s")]
    assert len(listed) == 7 and "And " not in res["line"], res["line"]
    for command in res["result"]["moves"]:
        assert command in res["line"], command
        with contextlib.redirect_stderr(io.StringIO()):
            args = si01.parser().parse_args(shlex.split(command)[1:])
        assert args.cmd == "shot" and Path(args.film) == folder, command
    asks = res["result"]["asks"]
    assert (asks["stills"], asks["takes"]) == (8, 8) and "This board asks for 8 stills and 8 takes" in res["line"], asks
    assert "plan --length 6" in res["line"], res["line"]
    res = film.cmd_plan(Args(film=f, shots=2, length=None, replace=True, kind="still"))
    assert res["result"]["asks"]["takes"] == 0 and "This board asks for 2 stills" in res["line"], res["line"]
    assert "plan --length 6" not in res["line"], res["line"]


def keys_and_have() -> None:
    """key set refuses plainly without a person's terminal, with the whole command to type; on a Mac the key goes to
    the security tool's own input, never its command line; have tries only the ComfyUI it is given, says plainly when
    it does not answer, and keeps the address for the next run."""
    import http.server
    import os
    import threading
    import types
    import si01
    from si01kit import keys, out, profile
    from si01kit.out import Problem

    script = Path(si01.__file__)
    ran = subprocess.run([sys.executable, "-I", str(script), "key", "set", "COMFY_API_KEY"], stdin=subprocess.DEVNULL,
                         capture_output=True, text=True, timeout=60)
    assert ran.returncode == 2 and "Traceback" not in ran.stderr and "GetPassWarning" not in ran.stderr, ran.stderr
    assert "your own terminal" in ran.stderr and out.runnable("si01.py key set COMFY_API_KEY") in ran.stderr, ran.stderr
    saved = keys.platform, keys.shutil, keys._run, keys._store_get
    keys._store_get = lambda name: None  # never this computer's own secret store
    try:
        keys.need("SI01_TEST_KEY_NOT_SET", "A test")
        raise AssertionError("need must refuse a key that is nowhere")
    except Problem as exc:
        assert out.runnable("si01.py key set SI01_TEST_KEY_NOT_SET") in str(exc), str(exc)
    finally:
        keys._store_get = saved[3]

    sent = []
    try:
        keys.platform = types.SimpleNamespace(system=lambda: "Darwin")
        keys.shutil = types.SimpleNamespace(which=lambda name: "/usr/bin/" + name)
        keys._run = lambda cmd, stdin=None: sent.append((cmd, stdin)) or ""
        keys._store_get = lambda name: "fal-id:sec.ret_1/2+3="
        assert keys._store_set("FAL_KEY", "fal-id:sec.ret_1/2+3=") is True
        assert sent == [(["security", "-i"], "add-generic-password -U -s si01 -a FAL_KEY -w fal-id:sec.ret_1/2+3=\n")]
        try:
            keys._store_set("FAL_KEY", "two words")
            raise AssertionError("a key with a space must be refused")
        except Problem as exc:
            assert "paste only the key" in str(exc)
        keys._store_get = lambda name: None  # the Keychain did not take it: said, never "no store"
        try:
            keys._store_set("FAL_KEY", "fal-id:sec.ret_1/2+3=")
            raise AssertionError("a key the Keychain did not take must be said")
        except Problem as exc:
            assert "Keychain did not take the key" in str(exc), str(exc)
        keys.platform = types.SimpleNamespace(system=lambda: "Windows")  # Git Bash's own window has no console
        assert "winpty " in str(keys._needs_terminal("FAL_KEY")), str(keys._needs_terminal("FAL_KEY"))
    finally:
        keys.platform, keys.shutil, keys._run, keys._store_get = saved

    cfg = Path(fixtures.workdir("have"))
    keep = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "SI01_COMFYUI")}
    real_open, real_store = profile.urllib.request.urlopen, keys._store_get
    tried = []

    def closed(url, timeout=None):
        tried.append(url)
        raise OSError("nothing listens there")

    try:
        os.environ["XDG_CONFIG_HOME"] = str(cfg)
        os.environ.pop("SI01_COMFYUI", None)
        keys._store_get = lambda name: None  # never this computer's own secret store
        profile.urllib.request.urlopen = closed
        named = "http://127.0.0.1:9"
        res = profile.cmd_have(Args(film=None, comfyui=named, apps=""))
        assert tried == [named + "/system_stats"], tried  # the address given, and no other in its place
        assert res["result"]["comfyui"] == "" and res["result"]["comfyui_named"] == named, res["result"]
        assert f"No ComfyUI answered at {named}" in res["line"] and \
            out.runnable(f"si01.py have --comfyui {named}") in res["line"], res["line"]
        tried.clear()
        profile.cmd_have(Args(film=None, comfyui=None, apps=""))
        assert tried == [named + "/system_stats"], tried  # the address named last time, not the usual local one
        tried.clear()
        os.environ["SI01_COMFYUI"] = "http://127.0.0.1:10, http://127.0.0.1:11/"  # the connector takes several
        res = profile.cmd_have(Args(film=None, comfyui=None, apps=""))
        assert tried == ["http://127.0.0.1:10/system_stats", "http://127.0.0.1:11/system_stats"], tried
        assert "No ComfyUI answered at http://127.0.0.1:10 or http://127.0.0.1:11," in res["line"], res["line"]
        os.environ.pop("SI01_COMFYUI")
        tried.clear()
        res = profile.cmd_have(Args(film=None, comfyui="none", apps=""))
        assert tried == [f"http://127.0.0.1:{p}/system_stats" for p in profile.LOCAL_PORTS] \
            and res["result"]["comfyui_named"] == "", tried  # none named: every usual port on this computer, in order
        assert "No ComfyUI answered" not in res["line"], res["line"]

        # none named and two answering: the first usual port that answers is used, and the other is named
        class Answer:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def read(self):
                return b'{"system": {}}'

        def two(url, timeout=None):
            tried.append(url)
            if url.startswith(("http://127.0.0.1:8188/", "http://127.0.0.1:8000/")):
                return Answer()
            raise OSError("nothing listens there")

        profile.urllib.request.urlopen = two
        res = profile.cmd_have(Args(film=None, comfyui=None, apps=""))
        assert res["result"]["comfyui"] == "http://127.0.0.1:8188", res["result"]
        assert "also answers at http://127.0.0.1:8000" in res["line"] and \
            "have --comfyui http://127.0.0.1:8000" in res["line"], res["line"]
        profile.urllib.request.urlopen = closed

        # a server that answers is the one kept (a stand-in on a free local port, not a ComfyUI)
        class Stats(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 - the standard library's name
                body = b'{"system": {"os": "test"}}'
                self.send_response(200 if self.path == "/system_stats" else 404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Stats)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        profile.urllib.request.urlopen = real_open
        try:
            address = f"http://127.0.0.1:{server.server_address[1]}"
            if not any(os.environ.get(k) for k in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY")):
                res = profile.cmd_have(Args(film=None, comfyui=address + "/", apps=""))
                assert res["result"]["comfyui"] == address and "No ComfyUI answered" not in res["line"], res["result"]
        finally:
            server.shutdown()
            server.server_close()
        # the agent: only a sign an agent sets on the commands it runs counts, never an install or a setting of the
        # person's (CODEX_MANAGED_BY_NPM, GROK_HOME); any other agent names itself once with have --agent
        marks = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith(("CLAUDE", "CODEX", "GROK"))}
        try:
            os.environ.update({"CODEX_MANAGED_BY_NPM": "1", "GROK_HOME": str(cfg)})
            res = profile.cmd_have(Args(film=None, comfyui=None, apps="", agent=""))
            assert res["result"]["agent"] == "" and profile.agent_name(res["result"]) == "", res["result"]
            res = profile.cmd_have(Args(film=None, comfyui=None, apps="", agent="grok  build"))
            assert (res["result"]["agent"], profile.agent_name(res["result"])) == ("grok-build", "Grok Build"), \
                res["result"]
            assert "agent: Grok Build" in res["line"], res["line"]
            res = profile.cmd_have(Args(film=None, comfyui=None, apps="", agent=""))  # kept for the next run
            assert res["result"]["agent_named"] == "grok build", res["result"]
            os.environ["CODEX_SANDBOX_NETWORK_DISABLED"] = "1"  # a command Codex runs in its sandbox
            assert profile._agent() == "codex" and profile.agent_name(res["result"]) == "Codex"
            os.environ["CLAUDECODE"] = "1"
            assert profile._agent() == "claude-code" and profile.agent_name({}) == "Claude Code"
            for k in ("CLAUDECODE", "CODEX_SANDBOX_NETWORK_DISABLED"):
                os.environ.pop(k)
            assert profile.agent_name({"agent_named": "my  studio\nbot"}) == "my studio bot"
            res = profile.cmd_have(Args(film=None, comfyui=None, apps="", agent="none"))
            assert (res["result"]["agent"], res["result"]["agent_named"]) == ("", ""), res["result"]
        finally:
            for k in [k for k in os.environ if k.startswith(("CLAUDE", "CODEX", "GROK"))]:
                del os.environ[k]
            os.environ.update(marks)
    finally:
        profile.urllib.request.urlopen, keys._store_get = real_open, real_store
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(cfg)


def commands_named() -> None:
    """Every si01.py command that film.py names in a message is a command the command line has."""
    import si01
    from si01kit import film

    sub = next(a for a in si01.parser()._actions if isinstance(a, __import__("argparse")._SubParsersAction))
    named = set(re.findall(r"si01\.py ([a-z]+)", Path(film.__file__).read_text(encoding="utf-8")))
    assert named and named <= set(sub.choices), sorted(named - set(sub.choices))
    assert "board" in named, named
