"""The whole film through the real command line, offline.

One film made the way a person makes it, every step its own process (python3 -I si01.py ... --json): have, start,
stems, map (the beat from a tempo and the first bar, then word times brought in from a file, with pictures), the
story, plan, shot, the yeses (story, look, board, orders, picks, cut), the sheet of a second person, still and take
orders by paste with the files saved in drop/, make, pick (a crop of a still and a frame of a take too), check, the
board cut and the review cut, words, deliver (an end card from words, the vertical, a teaser and a poster the kit
chooses), fix (twice), the board sheet, and then every command where names until the film is done again.

After every step `where` must name a real next command: one this command line takes, for this film, with ids the
film has, until every stage is done. Each step's own next command is read the same way. At the end, the master must
have been made from the cut as it is.

Nothing can reach a network: no key in the environment, no secret store, a fresh config folder, and every web
address goes to a closed local port. The stems step runs Demucs only as far as this computer allows: without Demucs,
or without its model here, it is noted and the film goes on from the full mix.

What does not hold is collected and the test fails at the end with every one of them, so one run shows them all.
SI01_E2E_KEEP=1 keeps the work folder for a look afterwards.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path

import fixtures

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
SCRIPT = SCRIPTS / "si01.py"
BPM = 120.0
SECONDS = 24.0
FPS = 24
SHOTS = 6
TITLE = "Hold The Line"
CARD_TEXT = "Made by the e2e test\\nwith the SI-01 kit"
SHEET = """[Verse]
lights across the harbour
she keeps the signal on
[Chorus]
hold the line hold the line
we are not done yet
[Verse]
the radio hums at night
she answers every call
[Chorus]
hold the line hold the line
we are not done yet
"""
LINES = [x for x in SHEET.splitlines() if x.strip() and not x.startswith("[")]
LOUD_LINE = 6  # the second chorus is sung louder: the hook's loudest time
STORY = ("SI-01 keeps the signal tower of a small harbour lit through one long night. Ships call in out of the dark, "
         "and she answers every one of them from the lamp room while Mara, the harbour master, keeps watch at the "
         "window. When the first light comes up over the water, the last ship is home and she lets the lamp go out.\n")
MARA = {"id": "c01", "name": "Mara", "sheets": [],
        "description": "the harbour master: a tall woman in her sixties with short grey hair, a navy wool coat and a "
                       "brass whistle on a cord"}
SHOT_FIELDS = {
    "s01": ["kind=shot", "camera=push", "scene=SI-01 on the gallery of a harbour signal tower at dusk, the great lamp "
            "behind her and the sea below", "action=she turns from the rail to the lamp and opens its shutter"],
    "s02": ["kind=still", "framing=wide", "scene=the harbour from above at night, one lit signal tower on the pier "
            "and SI-01 small on its gallery", "light=the tower lamp, cool moonlight on the water"],
    "s03": ["kind=shot", "camera=track", "scene=SI-01 in the lamp room of the tower, a brass radio set on the desk, "
            "Mara the harbour master at the window", "action=she lifts the handset and listens, then answers",
            "cast=si01,c01"],
    "s04": ["kind=still", "framing=close", "scene=SI-01 at the radio desk in the lamp room, the dial lit",
            "light=the warm glow of the radio dial on her face"],
    "s05": ["kind=shot", "camera=orbit", "scene=SI-01 on the gallery of the tower in the last hour of the night",
            "action=she holds the signal lamp steady as the beam sweeps the water"],
    "s06": ["kind=still", "framing=full", "scene=SI-01 on the pier at dawn, the tower lamp out behind her",
            "light=the first sun low over the sea"],
}
FILM_COMMANDS = {"where", "map", "stems", "slice", "plan", "shot", "order", "lock", "make", "hold", "pick", "cut",
                 "words", "deliver", "fix", "studio", "board", "check"}
PLACEHOLDER = re.compile(r"(?:[A-Z][A-Z0-9_]*(?:=[A-Z][A-Z0-9_]*)?(?:\.[A-Za-z0-9]+)?|\.\.\.|\"\.\.\.\")")


# ------------------------------------------------------------------ media made here

def _sung_words() -> list:
    """Every sung word with its time: each line sung in the first 1.6 s of its own bar, from the second bar on."""
    out = []
    for i, text in enumerate(LINES):
        words = text.split()
        a, b = 2.2 + 2.0 * i, 3.8 + 2.0 * i
        step = (b - a) / len(words)
        for k, w in enumerate(words):
            s = a + k * step
            out.append({"word": w, "start": round(s, 3), "end": round(s + 0.8 * step, 3), "line": i})
    return out


def _song(path: Path, words: list) -> None:
    """A click on every beat (louder on each bar's first), a low hum, and a tone wherever a word is sung, as m4a."""
    beat = 60.0 / BPM
    click = (f"if(lt(mod(t,{beat}),0.02),(if(lt(mod(t,{beat * 4}),0.02),0.4,0.25))*sin(2*PI*1500*t),0)"
             f"+0.05*sin(2*PI*110*t)")
    voice = "+".join(f"{0.45 if w['line'] == LOUD_LINE else 0.3}*between(t,{w['start']},{w['end']})" for w in words)
    expr = f"{click}+({voice})*sin(2*PI*330*t)"
    fixtures.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='{expr}':s=48000:d={SECONDS}", "-ac", "2", "-c:a", "aac",
                    "-b:a", "192k", path)


def _picture(path: Path, hue: int) -> Path:
    fixtures.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=1920x1080:d=1", "-vf", f"hue=h={hue}", "-frames:v", "1", path)
    return path


def _clip(path: Path, seconds: float, hue: int, source: str = "testsrc2") -> Path:
    fixtures.ffmpeg("-f", "lavfi", "-i", f"{source}=s=1280x720:r={FPS}:d={seconds}", "-vf", f"hue=h={hue}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", str(seconds), path)
    return path


def _probe(path: Path) -> dict:
    res = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                          str(path)], capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), {})
    return {"width": int(v.get("width") or 0), "height": int(v.get("height") or 0), "codec": v.get("codec_name"),
            "fps": v.get("avg_frame_rate"), "frames": int(v.get("nb_frames") or 0), "has_audio": bool(a),
            "rate": int(a.get("sample_rate") or 0), "channels": int(a.get("channels") or 0),
            "duration": float(data["format"].get("duration") or 0.0)}


# ------------------------------------------------------------------ the next commands

def commands_in(text: str) -> list:
    """Every si01.py command a line of advice names, as argument lists: the words after si01.py up to where the
    command ends (a closing bracket, a semicolon, or a comma and a space, outside quotes; or the next si01.py)."""
    found = []
    marks = list(re.finditer(r"(?<![\w/.-])si01\.py\b", text))
    for i, m in enumerate(marks):
        seg = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        quote, end = "", len(seg)
        for k, ch in enumerate(seg):
            if quote:
                if ch == quote:
                    quote = ""
                continue
            if ch == '"' or (ch == "'" and (k == 0 or seg[k - 1] in " =")):
                quote = ch
            elif ch in ");" or (ch == "," and seg[k + 1:k + 2] in (" ", "")):
                end = k
                break
        seg = re.sub(r"(?:\s+(?:and|then|or))+\s*$", "", seg[:end].strip()).rstrip(" .:,")
        try:
            found.append(shlex.split(seg))
        except ValueError:
            found.append(["<unreadable>", seg])
    return found


def _ids(data: dict) -> set:
    out = set()
    for key in ("shots", "cast", "places", "lines", "cues"):
        out |= {str(x.get("id")) for x in data.get(key) or [] if isinstance(x, dict) and x.get("id")}
    return out


def _placeholder(token: str) -> bool:
    return bool(PLACEHOLDER.fullmatch(token))


def command_problem(tokens: list, folder: Path | None) -> str:
    """What makes one named command not a real next command for this film ('' when it is one): the command line
    refuses it, its --film is another folder, it names an id the film does not have, or a file that is not there."""
    import si01  # noqa: PLC0415 - the command line's own parser

    if not tokens or tokens[0] == "<unreadable>":
        return f"it cannot be read as a command ({' '.join(tokens[1:])!r})"
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            args = si01.parser().parse_args([t for t in tokens if t != "--json"])
    except SystemExit:
        said = [x for x in err.getvalue().strip().splitlines() if x.strip()]
        return "the command line refuses it: " + (said[-1] if said else "no reason given")
    if folder is None:
        return ""
    film_arg = getattr(args, "film", None)
    if film_arg and not _placeholder(film_arg) and Path(film_arg).expanduser().resolve() != folder.resolve():
        return f"its --film {film_arg} is not this film ({folder})"
    try:
        data = json.loads((folder / "film.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    ids = _ids(data)
    shots = {str(s.get("id")) for s in data.get("shots") or [] if isinstance(s, dict)}

    def there(name: str) -> bool:
        p = Path(name).expanduser()
        return p.exists() if p.is_absolute() else (folder / p).exists()

    if args.cmd == "pick":
        if not _placeholder(args.shot) and args.shot not in ids | {"voice"}:
            return f"pick names {args.shot!r}, and this film has no such id ({', '.join(sorted(ids))})"
        if not _placeholder(args.file) and not there(args.file):
            return f"pick names the file {args.file}, which is not there"
    if args.cmd in ("shot", "slice", "fix") and not _placeholder(args.shot) and args.shot not in shots:
        return f"{args.cmd} names the shot {args.shot!r}, and this film has no such shot"
    if args.cmd == "order" and args.shots:
        unknown = [x for x in args.shots.split(",") if x and not _placeholder(x) and x not in ids | {"design", "song"}]
        if unknown:
            return f"order --shots names {', '.join(unknown)}, which this film does not have"
    if args.cmd in ("check", "fix") and not _placeholder(args.file) and not there(args.file):
        return f"{args.cmd} names the file {args.file}, which is not there"
    return ""


# ------------------------------------------------------------------ the person, at the command line

def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _environment(work: Path, config: Path, data_dir: Path) -> dict:
    """The person's environment with no key in it, no secret store to ask, a fresh config folder, and every web
    address sent to a closed port on this computer, so nothing reaches a network."""
    from si01kit import keys

    secret = re.compile(r"(API_KEY|_TOKEN|_SECRET)$")
    env = {k: v for k, v in os.environ.items() if k not in keys.NAMES and not secret.search(k)
           and not k.startswith("SI01_") and k.lower() not in ("no_proxy", "http_proxy", "https_proxy", "all_proxy")}
    closed = f"http://127.0.0.1:{_free_port()}"
    for name in ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env[name] = closed
    env["XDG_CONFIG_HOME"] = env["APPDATA"] = str(config)
    env["SI01_DATA"] = str(data_dir)
    env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={work / 'no-session-bus'}"
    return env


class Person:
    """Runs si01.py as a person does and reads every answer, keeping what did not hold."""

    def __init__(self, work: Path, env: dict):
        self.work, self.env = work, env
        self.folder: Path | None = None
        self.problems: list = []
        self.times: list = []
        self.nexts: list = []
        self.notes: list = []
        self.lines: list = []

    def note(self, text: str) -> None:
        self.notes.append(text)

    def problem(self, text: str) -> None:
        self.problems.append(text)

    def run(self, *args, ok=(0,), step: str = "") -> dict:
        args = [str(a) for a in args]
        cmd = [sys.executable, "-I", str(SCRIPT), *args, "--json"]
        if self.folder is not None and args[0] in FILM_COMMANDS and "--film" not in args:
            cmd += ["--film", str(self.folder)]
        began = time.time()
        res = subprocess.run(cmd, cwd=self.work, env=self.env, capture_output=True, text=True, timeout=300)
        name = step or " ".join(args)[:90]
        self.times.append((name, round(time.time() - began, 2)))
        if res.returncode not in ok:
            raise AssertionError(f"si01.py {' '.join(args)} exited {res.returncode}, not {ok}.\nstderr: "
                                 f"{res.stderr.strip()[-3000:]}\nstdout: {res.stdout.strip()[-1500:]}")
        try:
            out = json.loads(res.stdout) if res.stdout.strip() else {}
        except ValueError:
            raise AssertionError(f"si01.py {' '.join(args)} --json printed something that is not JSON:\n"
                                 f"{res.stdout[:1500]}")
        line = out.get("line", "") if isinstance(out, dict) else ""
        self.lines.append((name, res.returncode, line or res.stderr.strip()))
        if isinstance(out, dict) and "command" in out and args[0] != "where":  # where's own is read by where()
            self.read_next(f"{name} (its own next)", out.get("command") or "", where=False)
        return {"code": res.returncode, "out": out, "stderr": res.stderr, "line": line}

    def read_next(self, step: str, command: str, where: bool, done: bool = False) -> None:
        """A next command must be a real one: every si01.py command it names is taken by the command line, for this
        film, with ids it has. where must always name one, until every stage is done."""
        self.nexts.append((step, command))
        if not command.strip():
            if where and not done:
                self.problem(f"after {step}: where names no next command, and not every stage is done")
            return
        named = commands_in(command)
        if not named:
            self.problem(f"after {step}: the next command names no si01.py command: {command!r}")
            return
        for tokens in named:
            why = command_problem(tokens, self.folder)
            if why:
                self.problem(f"after {step}: the next command {'si01.py ' + ' '.join(tokens)!r} is not real: {why}")

    def where(self, step: str) -> dict:
        res = self.run("where", step=f"where, after {step}")
        out = res["out"]
        stages = out["result"]["stages"]
        done = all(s["done"] for s in stages)
        self.read_next(step, out.get("command") or "", where=True, done=done)
        return {"command": out.get("command") or "", "stages": {s["name"]: s for s in stages}, "done": done,
                "next": next((s for s in stages if not s["done"]), None)}

    def after(self, step: str) -> dict:
        """where, after a step."""
        return self.where(step)


def _stage_next(w: dict, name: str) -> bool:
    return bool(w["next"]) and w["next"]["name"] == name


def _named(command: str, sub: str) -> list:
    """The commands of one kind (order, pick, lock...) a next command names, as argument lists."""
    return [t for t in commands_in(command) if t and t[0] == sub]


def _option(tokens: list, flag: str) -> str:
    return tokens[tokens.index(flag) + 1] if flag in tokens and tokens.index(flag) + 1 < len(tokens) else ""


# ------------------------------------------------------------------ the film

def run():
    keep = os.environ.get("SI01_E2E_KEEP") == "1"
    work = fixtures.workdir("e2e")
    began = time.time()
    data_dir = Path(os.environ.get("SI01_DATA") or SCRIPTS.parent / "data").resolve()
    assert (data_dir / "builder.json").is_file(), f"no kit data at {data_dir}: build the plugin first"
    config = work / "config"
    config.mkdir()
    me = Person(work, _environment(work, config, data_dir))
    try:
        _film(me, work, data_dir)
    finally:
        took = time.time() - began
        slow = sorted(me.times, key=lambda x: -x[1])[:6]
        print(f"      e2e: {len(me.times)} commands in {took:.0f} s; slowest: "
              + "; ".join(f"{n} {t:.1f} s" for n, t in slow))
        for n in me.notes:
            print(f"      e2e note: {n}")
        if keep:
            (work / "nexts.txt").write_text("".join(f"{s}\n    {c}\n" for s, c in me.nexts), encoding="utf-8")
            (work / "lines.txt").write_text("".join(f"== {s} (exit {c})\n{t}\n\n" for s, c, t in me.lines),
                                            encoding="utf-8")
            print(f"      e2e: kept {work} (every next command in nexts.txt, every answer in lines.txt)")
        else:
            fixtures.cleanup(work)
    assert not me.problems, "the whole film ran, but these did not hold:\n- " + "\n- ".join(me.problems)


def _film(me: Person, work: Path, data_dir: Path) -> None:
    words = _sung_words()
    song = work / "song.m4a"
    _song(song, words)
    (work / "lyrics.txt").write_text(SHEET, encoding="utf-8")
    (work / "words.json").write_text(json.dumps({"words": [{k: w[k] for k in ("word", "start", "end")}
                                                           for w in words]}, indent=1), encoding="utf-8")

    # ---- what this computer has: no key in the environment, no ComfyUI, nothing sent anywhere (a key kept in a Mac's
    # or Windows's own store may still be found; every order below goes by paste, so none is used)
    res = me.run("have", "--apps", "chatgpt")
    prof = json.loads((work / "config" / "si01" / "have.json").read_text(encoding="utf-8"))
    assert all(v in ("none", "store") for v in prof["keys"].values()), prof["keys"]
    assert prof["comfyui"] == "" and prof["apps"] == ["chatgpt"], prof
    assert res["out"]["command"].startswith("si01.py start"), res["out"]

    # ---- start
    res = me.run("start", TITLE, "--song", song, "--lyrics", work / "lyrics.txt", "--dir", work / "films")
    me.folder = folder = Path(res["out"]["result"]["folder"])
    data = json.loads((folder / "film.json").read_text(encoding="utf-8"))
    facts = _probe(folder / "song" / "song.wav")
    assert facts["rate"] == 48000 and facts["channels"] == 2, facts
    assert abs(data["song"]["duration"] - SECONDS) < 0.1, data["song"]
    w = me.after("start")
    assert _stage_next(w, "song map"), w["next"]

    # ---- the vocal stem: Demucs only as far as this computer goes without a network
    res = me.run("stems", ok=(0, 2))
    if res["code"] == 2:
        said = res["stderr"].strip()
        me.note("stems: Demucs is installed but could not split the song offline (its model is not on this "
                "computer): " + said[:300])
        assert "Demucs" in said, said
        if re.search(r'File "|Traceback|^\s*raise |\braise \w', said, re.M):
            me.problem(f"stems failed with Python's traceback lines in its message, not plain sentences: {said[:300]!r}")
        w = me.after("stems, which failed")
        if _named(w["command"], "stems"):
            me.problem("stems failed (Demucs could not get its model here), and where names si01.py stems again, so a "
                       "person who follows where never gets past the song map: " + w["command"])
    elif not res["out"]["result"].get("made"):
        me.note("stems: Demucs is not installed here, so the film goes on from the full mix.")
        me.after("stems")
    else:
        for name in ("vocals", "no_vocals"):
            f = _probe(folder / "song" / "stems" / f"{name}.wav")
            assert f["rate"] == 48000 and f["channels"] == 2, (name, f)
        me.after("stems")

    # ---- the song map: the beat from the tempo (the song starts on its first bar), then the word times from a file,
    # with a picture of every line
    res = me.run("map", "--from", "grid", "--bpm", BPM, "--offset", 0)
    if re.search(r"put \[Verse\]", res["line"]):
        me.problem("map --from grid tells the person to put [Verse] and [Chorus] lines in the lyric sheet, and the sheet "
                   "has them already (the map has no word times yet to place them): " + res["line"].splitlines()[-1])
    smap = json.loads((folder / "song" / "map.json").read_text(encoding="utf-8"))
    beat = 60.0 / BPM
    assert len(smap["beats"]) == int(SECONDS / beat), len(smap["beats"])
    off = [b for b in smap["beats"] if abs(b / beat - round(b / beat)) * beat > 0.03]
    assert not off, f"beats off the {BPM:g} BPM grid: {off[:5]}"
    bars = [round(i * 4 * beat, 3) for i in range(int(SECONDS / (4 * beat)))]
    assert smap["downbeats"] == bars, smap["downbeats"]
    me.after("map --from grid")
    res = me.run("map", "--from", "manual", "--file", work / "words.json", "--pictures")
    smap = json.loads((folder / "song" / "map.json").read_text(encoding="utf-8"))
    assert len(smap["words"]) == len(words) and len(smap["lines"]) == len(LINES), (len(smap["words"]), smap["lines"])
    assert len(smap["beats"]) == int(SECONDS / beat), "the word times dropped the beats"
    sung_parts = [s["name"].lower() for s in smap["sections"] if s["name"].lower() in ("verse", "chorus")]
    assert sung_parts == ["verse", "chorus", "verse", "chorus"], smap["sections"]
    pics = res["out"]["result"].get("pictures") or {}
    assert len(pics.get("pictures") or []) == len(LINES) and (folder / "song" / "map.html").is_file(), pics
    for p in pics["pictures"]:
        assert (folder / p).stat().st_size > 1000, p
    w = me.after("map --from manual --pictures")
    assert _stage_next(w, "story"), w["next"]

    # ---- the story, and the person's yes on it; the agent adds the story's second person to the cast
    (folder / "story.md").write_text(STORY, encoding="utf-8")
    data = json.loads((folder / "film.json").read_text(encoding="utf-8"))
    data["cast"].append(dict(MARA))
    (folder / "film.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert _named(w["command"], "lock"), w["command"]
    me.run("lock", "story")
    w = me.after("lock story")
    assert _stage_next(w, "look") and _named(w["command"], "plan"), w["next"]

    # ---- the board's slots, and every shot written
    res = me.run("plan", "--shots", SHOTS)
    data = json.loads((folder / "film.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in data["shots"]] == list(SHOT_FIELDS), [s["id"] for s in data["shots"]]
    assert abs(data["shots"][-1]["end"] - data["song"]["duration"]) < 0.001, data["shots"][-1]
    # every line is sung inside one bar, so cuts on the bars every two bars leave every line whole
    assert not res["out"]["result"]["split"], res["out"]["line"]
    assert all(t in bars for t in res["out"]["result"]["cuts"]), res["out"]["result"]["cuts"]
    w = me.after("plan")
    for sid, pairs in SHOT_FIELDS.items():
        me.run("shot", sid, *pairs)
        w = me.after(f"shot {sid}")
    data = json.loads((folder / "film.json").read_text(encoding="utf-8"))
    assert [s["kind"] for s in data["shots"]] == [p[0].split("=")[1] for p in SHOT_FIELDS.values()], data["shots"]

    # ---- the look, on test stills: ordered by paste, saved in drop/, made, picked, then the yes
    assert _stage_next(w, "look"), w["next"]
    orders = _named(w["command"], "order")
    assert orders and _option(orders[-1], "--shots"), w["command"]
    test_ids = _option(orders[-1], "--shots").split(",")
    res = me.run("order", "still", "--shots", ",".join(test_ids), "--route", "paste")
    made = res["out"]["result"]
    assert made["route"] == "paste" and len(made["orders"]) == len(test_ids), made
    for oid in made["orders"]:
        assert (folder / "orders" / "cards" / f"{oid}.md").is_file(), oid
    assert (folder / "orders" / "cards.html").is_file()
    me.after("order still (test stills)")
    me.run("make", "--dry-run")
    w = me.after("make --dry-run")
    assert _named(w["command"], "lock"), w["command"]
    me.run("lock", "orders:still")
    w = me.after("lock orders:still")
    res = me.run("make")
    assert set(res["out"]["result"]["paste_waiting"]) >= set(made["orders"]), res["out"]["result"]
    me.after("make, nothing in drop/ yet")
    _drop_pictures(folder, made["orders"])
    res = me.run("make")
    filed = res["out"]["result"]["filed"]
    assert len(filed) == len(made["orders"]), res["out"]["result"]
    w = me.after("make, with the test stills in drop/")
    for f in filed:
        me.run("pick", f["shot"], f["file"])
        w = me.after(f"pick {f['shot']}")
    assert _stage_next(w, "look") and _named(w["command"], "lock"), w["next"]
    me.run("lock", "look")
    w = me.after("lock look")

    # ---- the sheets, which where asks for after the look: hers where the kit's start had none to copy (the source
    # tree), then Mara's, ordered by paste. A sheet picked here must not undo the person's yes on the look.
    stale_look = []

    def look_held(after_what: str) -> dict:
        w_ = me.after(after_what)
        if _stage_next(w_, "look"):
            stale_look.append(f"{after_what} ({w_['next']['detail']})")
            me.run("lock", "look")
            w_ = me.after("lock look again")
        return w_

    assert _stage_next(w, "sheets"), w["next"]
    if _named(w["command"], "sheets"):
        me.run("sheets")
        me.run("pick", "si01", data_dir.parent / "sheets" / "si01-sheet.jpg")
        w = look_held("pick si01 (her sheet)")
    assert _stage_next(w, "sheets") and _named(w["command"], "order"), w["next"]
    res = me.run("order", "sheet", "--route", "paste")
    made = res["out"]["result"]
    assert made["route"] == "paste" and made["orders"] == ["sh-c01-01"], made
    me.after("order sheet")
    me.run("lock", "orders:sheet")
    me.after("lock orders:sheet")
    _drop_pictures(folder, made["orders"])
    res = me.run("make")
    filed = res["out"]["result"]["filed"]
    assert [f["file"] for f in filed] == ["sheets/sh-c01-01-1.png"], res["out"]["result"]
    w = me.after("make, Mara's sheet")
    assert _named(w["command"], "pick") and _named(w["command"], "pick")[0][1] == "c01", w["command"]
    me.run("pick", "c01", filed[0]["file"])
    w = look_held("pick c01 (Mara's sheet)")
    if stale_look:
        me.problem("a sheet picked at the sheets stage, which where asks for after the look's yes, made that yes "
                   "stale, and where went back to the look: after " + "; after ".join(stale_look))

    # ---- the board: the sheet, the board on the song, then the yes
    assert _stage_next(w, "board"), w["next"]
    res = me.run("board")
    assert (folder / "board.html").is_file() and res["out"]["result"]["shots"] == SHOTS, res["out"]["result"]
    me.after("board")
    res = me.run("cut", "--board", "--review")
    assert (folder / "cut" / "board.mp4").is_file() and (folder / "cut" / "board-review.mp4").is_file(), res["out"]
    _frames_are(folder / "cut" / "board.mp4", res["out"]["result"]["frames"])
    me.after("cut --board --review")
    me.run("lock", "board")
    w = me.after("lock board")

    # ---- the other stills, one of them a crop
    assert _stage_next(w, "stills") and _named(w["command"], "order"), w["next"]
    res = me.run("order", "still", "--route", "paste")
    made = res["out"]["result"]
    rest = [s for s in SHOT_FIELDS if s not in test_ids]
    assert sorted(o.split("-")[1] for o in made["orders"]) == rest, made
    for oid in made["orders"]:
        order = json.loads((folder / "orders" / f"{oid}.json").read_text(encoding="utf-8"))
        names_mara = "c01" in (_shot(folder, order["shot"]).get("cast") or [])
        has_mara = any(a["file"] == "sheets/sh-c01-01-1.png" for a in order["attach"])
        assert names_mara == has_mara, (oid, order["attach"])
    me.after("order still (the rest)")
    me.run("lock", "orders:still")
    me.after("lock orders:still (the rest)")
    _drop_pictures(folder, made["orders"])
    res = me.run("make")
    filed = res["out"]["result"]["filed"]
    assert len(filed) == len(made["orders"]), res["out"]["result"]
    me.after("make, the rest of the stills")
    crop_shot = next(f for f in filed if SHOT_FIELDS[f["shot"]][0] == "kind=still")
    for f in filed:
        if f is crop_shot:
            res = me.run("pick", f["shot"], f["file"], "--crop", "0.1,0.1,0.8,0.8")
            shot = _shot(folder, f["shot"])
            assert shot.get("source") == {"file": f["file"], "crop": [192, 108, 1536, 864], "size": [1920, 1080]}, shot
            assert _probe(folder / shot["still"])[("width")] == 1536, shot["still"]
        else:
            me.run("pick", f["shot"], f["file"])
        w = me.after(f"pick {f['shot']}" + (" --crop" if f is crop_shot else ""))

    # ---- the takes of the moving shots, then a frame of one as a still shot's picture
    assert _stage_next(w, "takes") and _named(w["command"], "order"), w["next"]
    res = me.run("order", "take", "--route", "paste")
    made = res["out"]["result"]
    moving = [s for s, p in SHOT_FIELDS.items() if p[0] == "kind=shot"]
    assert sorted(o.split("-")[1] for o in made["orders"]) == moving, made
    me.after("order take")
    me.run("lock", "orders:take")
    me.after("lock orders:take")
    for n, oid in enumerate(made["orders"]):
        order = json.loads((folder / "orders" / f"{oid}.json").read_text(encoding="utf-8"))
        assert order["attach"] and order["attach"][0]["role"] == "first_frame", order["attach"]
        _clip(folder / "drop" / f"{oid}.mp4", float(order["fields"]["duration"]), 40 * n)
    res = me.run("make")
    filed = res["out"]["result"]["filed"]
    assert len(filed) == len(made["orders"]), res["out"]["result"]
    w = me.after("make, the takes")
    for f in filed:
        me.run("pick", f["shot"], f["file"])
        w = me.after(f"pick {f['shot']} (its take)")
    take = filed[-1]["file"]
    still_shot = [s for s, p in SHOT_FIELDS.items() if p[0] == "kind=still" and s != crop_shot["shot"]][-1]
    me.run("pick", still_shot, take, "--frame", 12)
    shot = _shot(folder, still_shot)
    assert shot.get("source") == {"file": take, "frame": 12}, shot
    assert Path(shot["still"]).name.endswith("-frame-12.png"), shot["still"]
    w = me.after(f"pick {still_shot} --frame")

    # ---- the checks of a still and a take (the take's strip, for an agent that can see)
    first_still = _shot(folder, test_ids[0])["still"]
    res = me.run("check", first_still, ok=(0, 1))
    if res["out"]["result"]["fails"]:
        me.problem(f"check {first_still}: {res['out']['line']}")
    res = me.run("check", take, ok=(0, 1))
    if res["out"]["result"]["fails"]:
        me.problem(f"check {take}: {res['out']['line']}")
    strip = folder / "takes" / f"{Path(take).stem}-strip.jpg"
    assert strip.is_file() and res["out"]["result"]["facts"].get("take_strip"), res["out"]["result"]["facts"]
    w = me.after("check a still and a take")

    # ---- the cut, with its review copy, and the yeses on the picks and the cut
    assert _stage_next(w, "cut"), w["next"]
    res = me.run("cut", "--review")
    cut = res["out"]["result"]
    film_frames = round(json.loads((folder / "film.json").read_text())["song"]["duration"] * FPS)
    assert cut["frames"] == film_frames and cut["uses"].get("take") == len(moving), cut
    _frames_are(folder / "cut" / "cut.mp4", film_frames)
    _frames_are(folder / "cut" / "review.mp4", film_frames)
    w = me.after("cut --review")
    assert _stage_next(w, "picks"), w["next"]
    me.run("lock", "picks")
    w = me.after("lock picks")
    assert _stage_next(w, "cut lock"), w["next"]
    me.run("lock", "cut")
    w = me.after("lock cut")

    # ---- the words
    assert _stage_next(w, "words"), w["next"]
    res = me.run("words")
    assert res["out"]["result"]["words"] == len(words), res["out"]["result"]
    _frames_are(folder / "cut" / "words.mp4", film_frames)
    w = me.after("words")
    res = me.run("check", folder / "cut" / "words.mp4", ok=(0, 1))
    if res["out"]["result"]["fails"]:
        me.problem(f"check cut/words.mp4: {res['out']['line']}")
    w = me.after("check cut/words.mp4")

    # ---- deliver: the master with an end card from words, the vertical, a teaser and a poster the kit chooses
    assert _stage_next(w, "deliver"), w["next"]
    res = me.run("deliver", "--card-text", CARD_TEXT.replace("\\n", "\n"), "--vertical", "--teaser", "auto",
                 "--poster", "auto")
    got = res["out"]["result"]
    card = 4 * FPS
    assert got["frames"] == {"film": film_frames, "card": card, "all": film_frames + card}, got["frames"]
    master = _probe(folder / "out" / "master.mp4")
    assert (master["width"], master["height"], master["codec"], master["fps"]) == (1920, 1080, "h264", "24/1"), master
    vertical = _probe(folder / "out" / "vertical.mp4")
    assert (vertical["width"], vertical["height"]) == (1080, 1920), vertical
    for name, size in (("card.png", (1920, 1080)), ("card-vertical.png", (1080, 1920)), ("poster.jpg", (1920, 1080))):
        f = _probe(folder / "out" / name)
        assert (f["width"], f["height"]) == size, (name, f)
    teaser = got["teaser"]
    span = (teaser["frames"][1] - teaser["frames"][0]) / FPS
    assert 10.0 <= span <= 15.0 + 1e-9, teaser
    assert (teaser.get("auto") or {}).get("hook", {}).get("how") == "hook", teaser.get("auto")
    assert teaser["auto"]["hook"]["text"] == LINES[2], teaser["auto"]["hook"]
    sung_at = [(w_["start"], w_["end"]) for w_ in words if w_["line"] == LOUD_LINE]
    assert teaser["from"] <= sung_at[0][0] and sung_at[-1][1] <= teaser["to"], (teaser["from"], teaser["to"], sung_at)
    poster = got["poster"]
    rows = json.loads((folder / "cut" / "words.json").read_text(encoding="utf-8"))["rows"]
    on = [r for r in rows if r["from"] <= poster["frame"] < r["until"]]
    assert not on, f"the poster's frame {poster['frame']} has words on screen: {on}"
    assert (folder / "out" / "post.txt").is_file()
    for f in got["findings"]:
        if f["level"] == "fail":
            me.problem(f"deliver's own check: {f['file']}: {f['message']}")
    w = me.after("deliver")
    res = me.run("check", folder / "out" / "master.mp4", ok=(0, 1))
    if res["out"]["result"]["fails"]:
        me.problem(f"check out/master.mp4: {res['out']['line']}")
    w = me.after("check out/master.mp4")
    if not w["done"]:
        me.problem(f"after deliver, where still has a stage to do: {w['next']}")

    # ---- fix the poster's own shot in the master, then make again what the fix says to make again; then fix the
    # cropped still too (when it is another shot), whose "source" told how its old still was made
    first_fix = poster.get("shot") or moving[1]
    targets = [first_fix] + ([crop_shot["shot"]] if crop_shot["shot"] != first_fix else [])
    teaser_before = json.loads((folder / "out" / "deliver.json").read_text(encoding="utf-8"))["teaser"]
    for k, fix_shot in enumerate(targets):
        moving_fix = fix_shot in moving
        before = _shot(folder, fix_shot)
        new_file = (_clip(work / f"fix-{k}.mp4", 5.0, 200, source="testsrc") if moving_fix
                    else _picture(work / f"fix-{k}.png", 300))
        res = me.run("fix", fix_shot, new_file)
        fixed = res["out"]["result"]
        assert fixed["unchanged_outside"] == fixed["copied_frames"] > 0 and fixed["changed_in_shot"] > 0, fixed
        assert (folder / fixed["kept"]).is_file(), fixed
        after = _shot(folder, fix_shot)
        assert after["take" if moving_fix else "still"] == fixed["file"], fixed
        if not moving_fix and before.get("source") and after.get("source") == before["source"]:
            me.problem(f"fix made {fixed['file']} the still of {fix_shot}, but film.json still says the still was made "
                       f"from {after['source']}")
        fix_next, fix_line = res["out"]["command"], res["line"]
        w = me.after(f"fix {fix_shot}")
        if k:
            continue
        if _named(w["command"], "cut"):
            me.problem(f"after fix {fix_shot}, where sends the person back to make the cut again ({w['next']['name']}: "
                       f"{w['next']['detail']}), though out/master.mp4 already holds the fix; fix itself names "
                       f"{fix_next!r}")
        again = _named(fix_next, "deliver")
        if not again:
            me.problem(f"fix {fix_shot} names no deliver to make the vertical and the teaser again from the fixed "
                       f"master: {fix_next!r}")
            continue
        res = me.run(*again[0])
        got = res["out"]["result"]
        assert got["reused"] and got["fixes"] == [fix_shot], got
        rec = json.loads((folder / "out" / "deliver.json").read_text(encoding="utf-8"))
        if (rec.get("poster") or {}).get("master_sha") != rec.get("master_sha") and \
                "poster" not in (fix_line + res["line"]).lower():
            me.problem(f"out/poster.jpg was taken from {fix_shot} in the master before the fix, and neither fix nor "
                       f"the deliver it names ({' '.join(again[0][:-2])}) makes it again or says it shows the old shot")
        teaser = rec.get("teaser") or {}
        if (teaser.get("frames"), teaser.get("fades")) != (teaser_before["frames"], teaser_before["fades"]):
            me.problem(f"the teaser that fix names ({' '.join(again[0][:-2])}) is not the teaser the person had: "
                       f"frames {teaser_before['frames']} with fades {teaser_before['fades']} (made by --teaser auto) "
                       f"became frames {teaser.get('frames')} with fades {teaser.get('fades')}")
        me.after("deliver, after the fix")

    # ---- the board sheet, then where to the end: every command it names, run as a person runs it
    res = me.run("board")
    assert (folder / "board.html").is_file(), res["out"]
    w = _follow(me, "board, after the fix")
    rec = json.loads((folder / "out" / "deliver.json").read_text(encoding="utf-8"))
    source = folder / rec["source"]
    if w["done"] and rec.get("source_sha") != _sha(source):
        me.problem(f"where says every stage is done, but out/master.mp4 was made from an older {rec['source']} (it "
                   "was made again since); deliver is never named")


def _follow(me: Person, step: str, most: int = 8) -> dict:
    """Run what where names, one command after another, until every stage is done: the yeses as the person gives
    them, everything else as named."""
    w = me.where(step)
    for _ in range(most):
        named = commands_in(w["command"])
        if w["done"] or not named:  # a where with no command in it is a problem read_next has kept already
            return w
        tokens = named[-1]  # in a line of advice, the command to run is the last one it names
        if any(_placeholder(t) for t in tokens):
            me.problem(f"where names {w['command']!r} after {step}, and the test cannot follow a command with a "
                       "placeholder in it")
            return w
        me.run(*tokens)
        step = "si01.py " + " ".join(tokens[:3])
        w = me.where(step)
    me.problem(f"where did not come to the end in {most} commands; it still names {w['command']!r}")
    return w


def _sha(path: Path) -> str:
    import hashlib  # noqa: PLC0415

    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _drop_pictures(folder: Path, order_ids: list) -> None:
    """The person runs each paste card in its app and saves the picture in drop/ under the card's name."""
    for n, oid in enumerate(order_ids):
        card = (folder / "orders" / "cards" / f"{oid}.md").read_text(encoding="utf-8")
        name = f"{oid}.png"
        assert name in card, f"the card of {oid} does not name drop/{name}"
        _picture(folder / "drop" / name, 30 + 50 * n)


def _shot(folder: Path, sid: str) -> dict:
    data = json.loads((folder / "film.json").read_text(encoding="utf-8"))
    return next(s for s in data["shots"] if s["id"] == sid)


def _frames_are(path: Path, frames: int) -> None:
    res = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                          "stream=nb_read_packets", "-of", "csv=p=0", str(path)], capture_output=True, text=True,
                         check=True)
    got = int(res.stdout.strip().split(",")[0])
    assert got == frames, f"{path.name} has {got} frames, not {frames}"


if __name__ == "__main__":
    run()
    print("pass  e2e")
