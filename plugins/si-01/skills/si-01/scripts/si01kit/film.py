"""The film folder: making it, finding it, its state, the person's yes (locks), hold, picks, the first board and each
shot's fields.

The folder is the state. Every command reads it fresh, so a new session, or another agent, picks up exactly where
the last one stopped: `si01.py where` says what is done and the one next command.

`si01.py plan` makes exactly the slots asked for, cut on the song map's bars and clear of its sung lines wherever a bar
near a line's start or end allows. `si01.py shot SHOT FIELD=VALUE ...` sets a shot's fields with a check each; start
and end move the cut the shot shares with its neighbour.

`si01.py pick SHOT FILE --crop x,y,w,h` uses part of a picture, and `--frame N` one frame of a take, as the shot's
still: a new picture in stills/ named after the shot, with "source" in the shot saying what it was cut from. A frame
counts at the film's fps from the take's first frame, as `enter` does (-1 is the last), and it is the frame the cut
shows at that `enter`. A person's or place's sheet takes the same two options. A still picked for a shot is checked
as `si01.py check` checks it, and the pick says what fails.

Every film path in a printed command is quoted the way out.arg quotes it, so a folder with a space in its name still
gives commands that run as they stand.
"""

from __future__ import annotations

import bisect
import filecmp
import hashlib
import math
import os
import re
import shutil
import statistics
import tempfile
import unicodedata
from fractions import Fraction
from pathlib import Path

from . import cards, media
from .out import (Problem, arg, done, now, pip, r3, read_json, read_text, replace, sha256_data, sha256_files,
                  write_json)

FILE = "film.json"
NOTES = "notes.md"
SUBDIRS = ["song", "song/stems", "song/slices", "orders", "orders/cards", "drop", "sheets", "stills", "takes",
           "voice", "sfx", "set-aside", "cut", "out"]
SKILL_DIR = Path(__file__).resolve().parents[2]  # scripts/si01kit/film.py -> the skill folder
TAKE_KINDS = ("shot", "sung", "talk")
KINDS = ("still",) + TAKE_KINDS
# The board's words, as the builder offers them (builder.json is read first when the kit's data is there).
CAMERAS = ("hold", "push", "pull", "track", "orbit", "rise")
FRAMINGS = ("close", "medium", "full", "wide")
KATANAS = ("worn", "none")


# ------------------------------------------------------------------ finding and saving

def find(path_arg: str | None = None) -> Path:
    """The film folder: --film, then $SI01_FILM, then the nearest folder upward that holds film.json."""
    for candidate in (path_arg, os.environ.get("SI01_FILM")):
        if candidate:
            p = Path(candidate).expanduser().resolve()
            if (p / FILE).exists():
                return p
            if p.name == FILE and p.exists():
                return p.parent
            raise Problem(f"No film at {p}: it has no {FILE}. Start one with: si01.py start \"TITLE\" --song FILE")
    here = Path.cwd().resolve()
    for folder in [here] + list(here.parents):
        if (folder / FILE).exists():
            return folder
    raise Problem("No film here. Start one with: si01.py start \"TITLE\" --song FILE, or pass --film PATH.")


def load(folder: Path) -> dict:
    return read_json(Path(folder) / FILE)


def save(folder: Path, data: dict) -> None:
    write_json(Path(folder) / FILE, data)


def rel(folder: Path, path) -> str:
    p = Path(path).resolve()
    try:
        return p.relative_to(Path(folder).resolve()).as_posix()
    except ValueError:
        return str(p)


# Names Windows keeps for devices: a folder cannot have one, so a film with such a title gets -film after it
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def slugify(title: str) -> str:
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")  # Café keeps its e: cafe
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    slug = slug[:60].strip("-") or "film"
    return slug + "-film" if slug in RESERVED else slug


def frame_rate(data: dict) -> float:
    """The film's fps as a number. film.json may hold it as 24, 29.97 or a fraction such as "30000/1001", as the cut
    reads it."""
    raw = (data.get("frame") or {}).get("fps") or 24
    try:
        rate = float(Fraction(str(raw).strip()))
    except (ValueError, ZeroDivisionError):
        raise Problem(f"The film's fps is {raw!r}. Write a number such as 24, 25 or 30.")
    if not 1 <= rate <= 240:
        raise Problem(f"The film's fps is {raw!r}. Write a number from 1 to 240, such as 24.")
    return rate


def shot(data: dict, ident: str) -> dict:
    for s in data.get("shots", []):
        if s.get("id") == ident:
            return s
    names = ", ".join(s.get("id", "") for s in data.get("shots", [])[:20])
    raise Problem(f"No shot {ident!r} in this film. Shots: {names or 'none yet (si01.py plan)'}")


# ------------------------------------------------------------------ the notes file

def log(folder: Path, text: str) -> None:
    """Add one dated line to the log in notes.md and rewrite the state at its top."""
    folder = Path(folder)
    path = folder / NOTES
    try:
        body = read_text(path) if path.exists() else ""
    except OSError:
        body = ""
    entries = body.split("\n## Log\n", 1)[1].strip().splitlines() if "\n## Log\n" in body else []
    entries.append(f"- {now()} {text.strip()}")
    try:
        data = load(folder)
        title = data.get("title", folder.name)
        state = "\n".join(f"- {'[x]' if st['done'] else '[ ]'} {st['name']}: {st['detail']}" for st in stages(folder, data))
    except (Problem, OSError, ValueError, KeyError, TypeError, AttributeError):
        # the state at the top is a convenience: reading it never stops a command that has done its work
        title, state = folder.name, "- (film.json is missing or broken)"
    path.write_text(f"# {title}\n\nThe state is rewritten by the kit after every command; the log below only grows.\n\n"
                    f"## State\n\n{state}\n\n## Log\n" + "\n".join(entries) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ start

def cmd_start(args) -> dict:
    title = (args.title or "").strip()
    if not title:
        raise Problem("Give the film a title: si01.py start \"TITLE\" --song FILE")
    song = Path(args.song).expanduser()
    if not song.exists():
        raise Problem(f"The song {song} does not exist. Give the path to the song file (mp3, wav, m4a...).")
    if song.is_dir():
        raise Problem(f"{song} is a folder. Give the path to the song file in it (mp3, wav, m4a...).")
    base = Path(args.dir or ".").expanduser().resolve()
    folder = base / slugify(title)
    if folder.name == "film" and not re.search(r"[a-z0-9]", title.lower()):
        n = 2  # a title with no Latin letter or digit (日本の夜) names no folder: number it rather than refuse it
        while (folder / FILE).exists():
            folder, n = base / f"film-{n}", n + 1
    if (folder / FILE).exists():
        raise Problem(f"A film already exists at {folder}. Open it with --film {arg(folder)}, or pick another title.")
    lyr = Path(args.lyrics).expanduser() if args.lyrics else None
    if lyr is not None and not lyr.is_file():
        raise Problem(f"The lyric sheet {lyr} is a folder: give the text file in it." if lyr.is_dir() else
                      f"The lyric sheet {lyr} does not exist.")
    notes, text = [], None
    try:  # both are read before the folder is made, so a file that cannot be read leaves nothing half made
        with open(song, "rb"):
            pass
        if lyr is not None:
            # saved as UTF-8 whatever the person's editor wrote (UTF-16, a byte order mark, Windows-1252), so every
            # later reader of song/lyrics.txt gets the same letters
            text = read_text(lyr, notes).replace("\r\n", "\n").replace("\r", "\n")
    except OSError as exc:
        raise Problem(f"{exc.filename or song} cannot be read ({exc.strerror or exc}). Check that the file is yours "
                      "to read, or copy it to a folder of your own and give that copy.")
    for sub in SUBDIRS:
        (folder / sub).mkdir(parents=True, exist_ok=True)
    src = folder / "song" / ("source" + song.suffix.lower())
    shutil.copy2(song, src)
    media.ffmpeg(["-i", str(src), "-map", "a:0", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le"]
                 + media.strip_meta() + [str(folder / "song" / "song.wav")], what="decoding the song")
    duration = r3(media.info(folder / "song" / "song.wav")["duration"])
    if text is not None:
        with open(folder / "song" / "lyrics.txt", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text if text.endswith("\n") or not text else text + "\n")
    sheets = []
    kit_sheets = _kit_sheets()
    if kit_sheets is not None:
        for f in sorted(kit_sheets.glob("*.jpg")):
            if f.name.startswith("."):
                continue
            shutil.copy2(f, folder / "sheets" / f.name)
            sheets.append(f"sheets/{f.name}")
    data = {
        "version": 1, "title": title, "slug": folder.name, "created": now(),
        "song": {"file": "song/song.wav", "duration": duration, "lyrics": "song/lyrics.txt", "map": "song/map.json"},
        "look": {"style": "two-five-d", "outfit": "navy-dress"},
        "frame": {"aspect": "16:9", "width": 1920, "height": 1080, "fps": 24},
        "cast": [{"id": "si01", "name": "SI-01", "sheets": sheets}],
        "places": [], "shots": [], "locks": {}, "held": False,
    }
    save(folder, data)
    log(folder, f"Started \"{title}\" from {song.name} ({duration:.1f} s).")
    nxt = next_command(folder, data)  # with no lyric sheet, where says how the words will be got
    if os.name == "nt" and len(str(folder)) > 150:
        notes.append(f"The film's folder path is {len(str(folder))} characters long, and Windows can refuse paths "
                     "past 260 unless long paths are turned on: a short folder such as C:\\Films is safer.")
    return done({"folder": str(folder), "duration": duration, "sheets": len(sheets)},
                " ".join([f"Made the film folder {folder} with the song ({duration:.1f} s) and {len(sheets)} of her "
                          "sheets."] + notes), nxt, [folder / FILE])


def _kit_sheets() -> Path | None:
    """The folder of her sheets that comes with the kit: beside the scripts, else beside the kit's data
    ($SI01_DATA, which the tests in the source tree point at a built kit)."""
    data_dir = (os.environ.get("SI01_DATA") or "").strip()
    places = [SKILL_DIR / "sheets"] + ([Path(data_dir).expanduser().parent / "sheets"] if data_dir else [])
    return next((d for d in places if d.is_dir()), None)


# ------------------------------------------------------------------ locks

def _board_view(data: dict) -> list:
    keys = ("id", "start", "end", "kind", "scene", "action", "camera", "line", "cast", "place")
    return [{k: s.get(k) for k in keys} for s in data.get("shots", [])]


def _look_view(data: dict, sheets: bool = False) -> dict:
    """What the look's yes covers: the look, the frame and the cast. The cast's sheets are left out: where asks for
    them after the look's yes, so a sheet picked then must not undo it. sheets=True gives the form a yes was recorded
    in before, which still counts."""
    cast = data.get("cast")
    if not sheets:
        cast = [{k: v for k, v in c.items() if k != "sheets"} if isinstance(c, dict) else c for c in cast or []]
    return {"look": data.get("look"), "frame": data.get("frame"), "cast": cast}


def _json_files(d: Path) -> list:
    """The .json files of a folder, in order, without the ._NAME companions macOS writes on exFAT and network drives."""
    return [p for p in sorted(Path(d).glob("*.json")) if not p.name.startswith(".")]


def _lock_subject(folder: Path, data: dict, name: str) -> tuple[str, list]:
    """What a lock covers: (hash, files)."""
    if name == "story":
        story = folder / "story.md"
        if not story.exists() or not read_text(story).strip():
            raise Problem("There is no story yet. Write it on one page in story.md, show it to the person, then lock it.")
        return sha256_files([story]), ["story.md"]
    if name == "look":
        return sha256_data(_look_view(data)), [FILE]
    if name == "board":
        if not data.get("shots"):
            raise Problem("The board is empty. Make the slots with: si01.py plan")
        empty = [s["id"] for s in data["shots"] if not (s.get("scene") or "").strip()]
        if empty:
            raise Problem(f"{len(empty)} shots have no scene yet ({', '.join(empty[:8])}). Write every shot first.")
        return sha256_data(_board_view(data)), [FILE]
    if name == "picks":
        files = _picked_files(folder, data)
        if not files:
            raise Problem("Nothing is picked yet. Pick with: si01.py pick SHOT FILE")
        # which shot uses which file is part of the yes: two shots that swap their picks change it
        uses = [[s.get("id"), s.get("still") or "", s.get("take") or ""] for s in data.get("shots", [])
                if s.get("still") or s.get("take")]
        return sha256_data({"files": sha256_files(files), "uses": uses}), [rel(folder, f) for f in files]
    if name == "cut":
        cut = folder / "cut" / "cut.mp4"
        if not cut.exists():
            raise Problem("There is no cut yet. Make it with: si01.py cut")
        return sha256_files([cut]), ["cut/cut.mp4"]
    if name.startswith("orders:"):
        batch = name.split(":", 1)[1]
        if not batch.strip():  # an empty batch would match every order id, and lock them all
            raise Problem("Name the orders after orders:, a stage such as orders:still, or orders:all for every "
                          "order written so far.")
        orders = _batch_files(folder, batch)
        if not orders:
            raise Problem(f"No orders match {batch!r}. Write them with: si01.py order STAGE")
        # everything a connector reads (model before tool, mode, form, voice) and the bytes of every attached file:
        # a sheet replaced under the same name after the yes is not what the person saw
        rows = []
        for p in orders:
            o = read_json(p)
            row = {k: o.get(k) for k in ORDER_LOCKED}
            row["attached"] = [_attached_hash(folder, a) for a in o.get("attach") or []]
            rows.append(row)
        return sha256_data(rows), [rel(folder, p) for p in orders]
    raise Problem(f"Nothing called {name!r} can be locked. Lock one of: story, look, board, picks, cut, orders:STAGE")


def _picked_files(folder: Path, data: dict) -> list:
    return [folder / s[k] for s in data.get("shots", []) for k in ("still", "take") if s.get(k)]


# What the yes on a batch of orders covers: every key of an order that a connector reads to send it.
ORDER_LOCKED = ("id", "stage", "shot", "tool", "route", "model", "mode", "form", "cast", "voice_id", "prompt",
                "fields", "attach", "count")
ORDER_LOCKED_BEFORE = ("id", "tool", "route", "prompt", "fields", "attach", "count")  # a yes recorded before 2026-12-14


def _batch_files(folder: Path, batch: str) -> list:
    """The order files a batch name covers (a stage such as still, an id prefix, or all)."""
    return [p for p in _json_files(folder / "orders") if _in_batch(read_json(p), batch)]


def _attached_hash(folder: Path, a) -> str:
    """The bytes of one attached file ("" for an address or a file that is not there), so a picture replaced under
    the same name after the yes makes the yes stale."""
    ref = a if isinstance(a, str) else str(a.get("file") or "") if isinstance(a, dict) else ""
    if not ref.strip():
        return ""
    path = Path(ref) if Path(ref).is_absolute() else folder / ref
    return sha256_files([path]) if path.is_file() else ""


def _in_batch(order: dict, batch: str) -> bool:
    return order.get("stage") == batch or order.get("id", "").startswith(batch) or batch == "all"


def lock_state(folder: Path, data: dict, name: str) -> str:
    """'locked' when the yes still covers what is there now, 'stale' when it changed since, 'none' otherwise."""
    rec = (data.get("locks") or {}).get(name)
    if not rec:
        return "none"
    try:
        current, _ = _lock_subject(folder, data, name)
    except Problem:
        return "stale"
    if name == "look" and current != rec.get("hash") and rec.get("hash") == sha256_data(_look_view(data, sheets=True)):
        return "locked"  # a yes recorded when the look still covered the sheets, on the look as it is now
    if name == "picks" and current != rec.get("hash") and rec.get("hash") == sha256_files(_picked_files(folder, data)):
        return "locked"  # a yes recorded before it covered which shot uses which file, on the same files
    if name.startswith("orders:") and current != rec.get("hash") and rec.get("hash") == sha256_data(
            [{k: read_json(p).get(k) for k in ORDER_LOCKED_BEFORE} for p in _batch_files(folder, name.split(":", 1)[1])]):
        return "locked"  # a yes recorded before it covered the model, mode, form and the attached files' bytes
    return "locked" if current == rec.get("hash") else "stale"


def cmd_lock(args) -> dict:
    folder = find(args.film)
    data = load(folder)
    name = args.name
    digest, files = _lock_subject(folder, data, name)
    data.setdefault("locks", {})[name] = {"hash": digest, "at": now(), "files": files}
    if name.startswith("orders:"):
        for f in files:
            order = read_json(folder / f)
            if order.get("status") == "draft":
                order["status"] = "locked"
                write_json(folder / f, order)
    save(folder, data)
    if name.startswith("orders:"):
        cards.sync(folder)  # the paste cards follow the orders as they are now
    log(folder, f"Locked {name} ({len(files)} file{'s' if len(files) != 1 else ''}).")
    return done({"lock": name, "files": files}, f"Locked {name}. A change to it from now on sends what depends on it back.",
                f"si01.py {'make' if name.startswith('orders:') else 'where'} --film {arg(folder)}")


def cmd_hold(args) -> dict:
    folder = find(args.film)
    data = load(folder)
    data["held"] = not args.off
    save(folder, data)
    log(folder, "Hold on: nothing is sent." if data["held"] else "Hold off: sending allowed again.")
    return done({"held": data["held"]},
                "Hold is on: make sends nothing until si01.py hold --off." if data["held"] else "Hold is off.",
                "" if data["held"] else f"si01.py where --film {arg(folder)}")


# ------------------------------------------------------------------ picks

# What a pick's id can name: (kind, the film.json list, the word for one)
PICKS = (("shot", "shots", "shot"), ("cast", "cast", "person"), ("place", "places", "place"),
         ("line", "lines", "line"), ("cue", "cues", "cue"))


def _entries(data: dict, key: str) -> list:
    """The entries of a film.json list (shots, cast, places, lines, cues) that are objects with an id."""
    return [x for x in data.get(key) or [] if isinstance(x, dict) and str(x.get("id") or "").strip()]


def _target(data: dict, ident: str) -> tuple:
    """What a pick's id names: (kind, its entry in film.json); kind is shot, cast, place, line or cue."""
    found = [(kind, x) for kind, key, _ in PICKS for x in _entries(data, key) if str(x["id"]) == ident]
    kinds = list(dict.fromkeys(k for k, _ in found))
    if len(kinds) > 1:
        word = {k: w for k, _, w in PICKS}
        raise Problem(f"{ident} is the id of a {word[kinds[0]]} and of a {word[kinds[1]]} in film.json. Give each its "
                      "own id, then pick again.")
    if found:
        return found[0]
    have = "; ".join(f"{label} {', '.join(str(x['id']) for x in _entries(data, key)[:20])}"
                     for label, key in (("shots", "shots"), ("people", "cast"), ("places", "places"),
                                        ("lines", "lines"), ("cues", "cues")) if _entries(data, key))
    raise Problem(f"Nothing in this film has the id {ident!r}. A pick is for a shot (its still or take), a person or "
                  "place (a sheet), a line (its voice take), a cue (its sound effect), or voice (the film's voice, "
                  f"from a voice design preview). The ids here: {have or 'none yet (si01.py plan makes the shots)'}.")


def _given(folder: Path, name: str) -> Path:
    src = Path(name).expanduser()
    if not src.is_absolute():
        src = (folder / src) if (folder / src).exists() else src.resolve()
    if not src.exists():
        raise Problem(f"{name} does not exist.")
    return src


def _in_film(folder: Path, path, sub: str = "") -> Path | None:
    """path in the film's own spelling (the resolved folder/sub, then the rest), or None when it lies outside it. A
    path spelled in another case (a Mac's or Windows's disk ignores case) or another Unicode form of an accented name
    names the same folder, so the file system is asked whether a folder above it is the film's."""
    p = Path(path).resolve()
    base = (Path(folder) / sub).resolve()
    try:
        return base / p.relative_to(base)
    except ValueError:
        pass
    try:
        want = os.stat(base)
    except OSError:
        return None
    for parent in p.parents:
        try:
            if os.path.samestat(os.stat(parent), want):
                return base / p.relative_to(parent)
        except OSError:
            continue
    return None


def _inside(folder: Path, path: Path, sub: str = "") -> bool:
    return _in_film(folder, path, sub) is not None


def _kept_in(folder: Path, path) -> Path | None:
    """path in the film's own spelling when a pick may use it where it is, else None, and the pick copies it in:
    make moves what is saved in drop/ to stills/, takes/ and the rest, so a file picked there would be gone."""
    inner = _in_film(folder, path)
    return None if inner is None or _inside(folder, inner, "drop") else inner


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return Path(a).resolve() == Path(b).resolve()


def _copy_in(folder: Path, src: Path, sub: str, ident: str) -> Path:
    """A copy of src in the film's sub/ folder, named ID-NAME. A file of that name with other bytes is never written
    over: the copy gets a number instead."""
    d = Path(folder) / sub
    d.mkdir(parents=True, exist_ok=True)
    tag = re.sub(r"[^A-Za-z0-9._-]+", "-", ident).strip("-") or "pick"
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", src.name).strip("-") or "file" + src.suffix.lower()
    if not name.startswith(f"{tag}-"):
        name = f"{tag}-{name}"
    stem, ext = Path(name).stem, Path(name).suffix
    dest, n = d / name, 1
    while dest.exists() and not filecmp.cmp(dest, src, shallow=False):
        n += 1
        dest = d / f"{stem}-{n}{ext}"
    if not dest.exists():
        shutil.copyfile(src, dest)
    return dest


def _arg(path) -> str:
    """A path as one argument of a printed command (out.arg)."""
    return arg(path)


def _is_time(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def cmd_pick(args) -> dict:
    """pick ID FILE: the still or take of a shot, a sheet of a person or place (added to its sheets), the voice take
    of a line, the sound effect of a cue, or, with the id voice, the film's voice from a voice design preview.
    --crop x,y,w,h and --frame N make a new picture first, from part of a picture or one frame of a take."""
    folder = find(args.film)
    data = load(folder)
    ident = str(getattr(args, "shot", "") or "").strip()
    src = _given(folder, args.file)
    src = _in_film(folder, src) or src  # a file of the film, however its path was spelled, in the film's own spelling
    crop = str(getattr(args, "crop", "") or "").strip()
    frame = _frame_arg(getattr(args, "frame", None))
    part = bool(crop) or frame is not None
    if ident.lower() == "voice":
        if part:
            raise Problem("The film's voice is a sound, picked whole from a voice design preview, so pick it without "
                          "--crop or --frame: si01.py pick voice FILE")
        return _pick_voice(folder, data, src)
    kind, entry = _target(data, ident)
    if part:
        if kind in ("line", "cue"):
            raise Problem(f"--crop and --frame make a picture: a shot's still, or a sheet of a person or place. "
                          f"{kind.capitalize()} {entry['id']} takes a sound "
                          f"({'its voice take' if kind == 'line' else 'its sound effect'}), so pick it without them: "
                          f"si01.py pick {entry['id']} FILE")
        return _pick_part(folder, data, kind, entry, src, crop, frame)
    if kind == "shot":
        return _pick_shot(folder, data, entry, src)
    if kind in ("cast", "place"):
        return _pick_sheet(folder, data, kind, entry, src)
    return _pick_sound(folder, data, kind, entry, src)


def _pick_shot(folder: Path, data: dict, s: dict, src: Path) -> dict:
    ext = src.suffix.lower()
    if ext in media.IMAGE_EXT:
        slot, sub = "still", "stills"
    elif ext in media.VIDEO_EXT:
        slot, sub = "take", "takes"
    else:
        hint = ""
        if ext in media.AUDIO_EXT:
            line = next((x for x in _entries(data, "lines") if str(x.get("shot") or "") == s["id"]), None)
            hint = (f" A voice take is picked for its line: si01.py pick {line['id']} FILE." if line else
                    " A sound is picked for a line or a cue: list it in film.json under \"lines\" or \"cues\" with an "
                    "id, then si01.py pick ID FILE.")
        raise Problem(f"{src.name} is neither a picture nor a video.{hint}")
    target = _kept_in(folder, src)
    if target is None:
        name = src.name if src.name.startswith(s["id"] + "-") else f"{s['id']}-{src.name}"
        target, n = folder / sub / name, 1
        while target.exists() and not _same_file(src, target) and not filecmp.cmp(target, src, shallow=False):
            n += 1  # a file of that name with other bytes is never written over: an earlier pick, maybe another shot's
            target = folder / sub / f"{Path(name).stem}-{n}{Path(name).suffix}"
        if not target.exists():  # one file under two names is not copied onto itself
            shutil.copyfile(src, target)  # a fresh file time, so the cut counts as older than this pick
    os.utime(target, None)
    if slot == "still" and s.get("still") != rel(folder, target):
        s.pop("source", None)  # "source" told how the last still was made; this one is a file used as it is
    entry = ""
    if slot == "take":
        have, skip = int(s.get("enter") or 0), take_entry(folder, s, target)
        if skip != have:
            s["enter"] = skip
            entry = _entry_words(folder, s, target, have, skip)
    s[slot] = rel(folder, target)
    save(folder, data)
    log(folder, f"Picked {s[slot]} as the {slot} of {s['id']}.")
    line = [f"{s['id']} now uses {s[slot]} as its {slot}."] + ([entry] if entry else [])
    result = {"shot": s["id"], slot: s[slot]}
    if slot == "still":
        try:
            said, checked = _still_check(folder, data, s, target, fit=True)
        except (Problem, OSError, ValueError) as exc:  # the pick is made; a check that cannot run never undoes it
            said, checked = [f"The still check could not run ({exc})."], {}
        line += said
        result["check"] = checked
    return done(result, " ".join(line), f"si01.py where --film {arg(folder)}")


def _entry_words(folder: Path, s: dict, take: Path, have: int, skip: int) -> str:
    """What a pick says of the entry it sets: why the cut starts that far into the take."""
    if not skip:
        return f"The cut uses it from its first frame: the {have}-frame entry was the last take's."
    if _take_start(folder, take)["sound"]:
        return (f"The cut enters it {skip} frame{'s' if skip != 1 else ''} in: the sound it was sent starts that long "
                f"before {s['id']} does. If the model ran late or early against that sound, the check names the frame: "
                f"si01.py check {arg(rel(folder, take))} --shot {s['id']} --film {arg(folder)}")
    return (f"The cut enters it {skip} frames in, where its order's model springs in over the first frames, and the "
            f"order asked for those frames (si01.py shot {s['id']} enter=0 uses it from frame 0).")


def take_entry(folder: Path, s: dict, take: Path) -> int:
    """The frames the cut skips at the start of a take about to be picked for a shot. The entry follows the take: the
    one its order says, 0 for a take made elsewhere. An entry the person set by hand (neither 0 nor the last take's
    own) is kept, and so is the entry of the take the shot already has, or of the one this take repairs."""
    have, before = int(s.get("enter") or 0), str(s.get("take") or "")
    made = _take_start(folder, take)
    if before and before in (rel(folder, take), made["repairs"]):
        return have
    if have not in (0, _take_start(folder, folder / before)["enter"] if before else 0):
        return have
    return made["enter"]


def _take_start(folder: Path, take: Path, depth: int = 0) -> dict:
    """What the kit's own order says of a take's start: {"enter": the frames to skip, "sound": they are the sound
    before the shot, "repairs": the take this one repairs}. The order's "info" holds "enter" (a Seedance take from a
    still springs in over its first 3 frames) or "lead_frames" (a sung or talking take follows a slice that starts
    that long before its shot). A repaired take starts as the one it was made from. 0 for a take made anywhere else."""
    out = {"enter": 0, "sound": False, "repairs": ""}
    try:
        made = read_json(take.with_suffix(".json"), {})
        order = read_json(folder / "orders" / f"{made['order']}.json", {}) if made.get("order") else {}
        info = order.get("info") or {}
        if info.get("edits") == "take" and depth < 20:
            source = next((str(a["file"]) for a in order.get("attach") or [] if a.get("role") == "source"), "")
            return dict(_take_start(folder, folder / source, depth + 1), repairs=source) if source else out
        skip, lead = int(info.get("enter") or 0), int(info.get("lead_frames") or 0)
        return dict(out, enter=max(0, skip or lead), sound=not skip and lead > 0)
    except (Problem, OSError, ValueError, KeyError, TypeError, AttributeError):
        return out


FIT_WORDS = re.compile(r"\bscal|\bcrops?\b")  # the check's words for a picture's size and shape against the frame


def _still_check(folder: Path, data: dict, s: dict, target: Path, fit: bool) -> tuple:
    """The still check on a shot's new still, as si01.py check runs it: (sentences for the pick's line, the check's
    fails and warnings). Every fail is said, and every warning but a shape a hair off the frame's. fit=False leaves
    out what the check says of its size and shape, for a pick that says that itself. The pick stands either way."""
    from types import SimpleNamespace

    from . import checks  # noqa: PLC0415 - checks imports this module
    try:
        res = checks.cmd_check(SimpleNamespace(file=str(target), film=str(folder), kind="still", shot=s["id"]))
    except Problem as exc:
        return [f"The still check could not read it ({exc})."], {"fails": 1, "findings": []}
    found = [f for f in (res.get("result") or {}).get("findings") or [] if f.get("level") in ("fail", "warn")]
    found = [f for f in found if (fit or not FIT_WORDS.search(f["message"]))
             and not (f["level"] == "warn" and "a little off" in f["message"])]
    fails = [f for f in found if f["level"] == "fail"]
    checked = {"fails": len(fails), "warnings": len(found) - len(fails), "findings": found}
    if not found:
        return [], checked
    said = [("The still check fails it: " if fails else "The still check warns: ")
            + " ".join(f["message"] for f in fails + [f for f in found if f["level"] == "warn"])]
    width, height, _, _, _ = _frame_of(data)
    try:
        w, h, sar = _size(target)
    except Problem:
        w = h = 0
    if fit and w and h and abs(sar - 1) < 0.01 and _fit(w, h, sar, width, height)[1] > 0.02:
        shape = width / height  # the biggest crop of the frame's shape, at the picture's middle, as the cut fills it
        cw, ch = (min(w, int(round(h * shape))), h) if w / h > shape else (w, min(h, int(round(w / shape))))
        box = ((w - cw) // 2, (h - ch) // 2, cw, ch)
        said.append(f"The cut fills the frame with its middle. To choose the part it shows, crop it to the frame's "
                    f"shape and move the crop: si01.py pick {s['id']} {arg(rel(folder, target))} --crop "
                    f"{_crop_text(box, False)} --film {arg(folder)}")
    said.append(f"The pick stands. To make the still again: si01.py order still --shots {s['id']} --film "
                f"{arg(folder)}" if fails else "The pick stands.")
    return said, checked


def _frame_of(data: dict) -> tuple:
    """(width, height, fps, aspect, rate) of the film's frame, as the cut reads it."""
    from . import cut as cut_mod  # noqa: PLC0415 - cut imports this module
    return cut_mod.frame_spec(data)


def _pick_sheet(folder: Path, data: dict, kind: str, entry: dict, src: Path) -> dict:
    """Add a picture to the sheets of a person or place, copied into sheets/ when it is not there already."""
    who = str(entry.get("name") or entry["id"])
    if src.suffix.lower() not in media.IMAGE_EXT:
        raise Problem(f"{src.name} is not a picture, and a sheet of {who} is one (png, jpg or webp).")
    inner = _in_film(folder, src, "sheets")
    there = inner is not None
    target = inner if there else _copy_in(folder, src, "sheets", str(entry["id"]))
    path = rel(folder, target)
    sheets = list(entry["sheets"]) if isinstance(entry.get("sheets"), list) else []
    known = any(isinstance(f, str) and f and (folder / f).exists() and _same_file(folder / f, target) for f in sheets)
    if not known:
        sheets.append(path)
    entry["sheets"] = sheets
    save(folder, data)
    log(folder, f"{path} was a sheet of {who} already." if known else f"Picked {path} as a sheet of {who}.")
    line = (f"{path} is a sheet of {who} already, so nothing changed." if known else
            f"{who} ({entry['id']}) now has {len(sheets)} sheet{'s' if len(sheets) != 1 else ''}: "
            f"{', '.join(str(f) for f in sheets)}.")
    return done({kind: entry["id"], "sheet": path, "sheets": sheets}, line[:1].upper() + line[1:],
                f"si01.py where --film {arg(folder)}",
                [folder / FILE] + ([] if there else [target]))


def _pick_sound(folder: Path, data: dict, kind: str, entry: dict, src: Path) -> dict:
    """Set the file of a line (its voice take) or a cue (its sound effect), copied in when it is outside the film."""
    what = "voice take" if kind == "line" else "sound effect"
    if src.suffix.lower() not in media.AUDIO_EXT:
        raise Problem(f"{src.name} is not a sound file, and the {what} of {kind} {entry['id']} is one "
                      "(wav, mp3, m4a, aac, flac, ogg or opus).")
    inner = _kept_in(folder, src)
    inside = inner is not None
    target = inner if inside else _copy_in(folder, src, "voice" if kind == "line" else "sfx", str(entry["id"]))
    entry["file"] = rel(folder, target)
    save(folder, data)
    log(folder, f"Picked {entry['file']} as the {what} of {kind} {entry['id']}.")
    line = [f"{kind.capitalize()} {entry['id']} now uses {entry['file']} as its {what}."]
    nxt = f"si01.py where --film {arg(folder)}"
    if kind == "line":
        sid = str(entry.get("shot") or "")
        s = next((x for x in _entries(data, "shots") if x["id"] == sid), None)
        if s is not None and s.get("kind") == "talk":
            line.append(f"{sid} is a talking shot: cut its slice from this take, so its talking take follows the line.")
            nxt = f"si01.py slice {sid} --from {_arg(entry['file'])} --film {arg(folder)}"
    elif not _is_time(entry.get("at")):
        line.append("It has no \"at\" time yet, and deliver lays a cue only at its \"at\" time: give it one, in "
                    "seconds of the song, in film.json.")
    return done({kind: entry["id"], "file": entry["file"]}, " ".join(line), nxt,
                [folder / FILE] + ([] if inside else [target]))


def _generated_id(rec: dict) -> tuple:
    """The generated voice id in a voice design preview's sidecar: (id, "") or ("", why it cannot tell)."""
    meta = rec.get("meta") if isinstance(rec.get("meta"), dict) else {}
    for v in (meta.get("generated_voice_id"), rec.get("generated_voice_id")):
        if isinstance(v, str) and v.strip():
            return v.strip(), ""
    rows = [r for r in (meta.get("previews") or rec.get("previews") or []) if isinstance(r, dict)
            and isinstance(r.get("generated_voice_id"), str) and r["generated_voice_id"].strip()]
    n = meta.get("preview", rec.get("preview"))
    mine = [r for r in rows if n is not None and r.get("preview") == n]
    if len(mine) == 1:
        return mine[0]["generated_voice_id"].strip(), ""
    if len(rows) == 1:
        return rows[0]["generated_voice_id"].strip(), ""
    if rows:
        return "", f" of its own (it lists {len(rows)} previews and does not say which one this file is)"
    return "", ""


def _pick_voice(folder: Path, data: dict, src: Path) -> dict:
    """The film's voice from a voice design preview: film.json voice.id is the generated voice id in its sidecar."""
    if src.suffix.lower() not in media.AUDIO_EXT:
        raise Problem(f"{src.name} is not a sound file. The film's voice is picked from a voice design preview: one "
                      "of the sound files make saved in voice/ from a voice design order.")
    side = src.with_suffix(".json")
    if not side.exists():
        raise Problem(f"{src.name} has no sidecar ({side.name}) beside it, so there is no generated voice id to read, "
                      "and the film's voice is not set. Pick a preview that make saved in voice/ from a voice design "
                      "order: each one has its sidecar beside it.")
    rec = read_json(side)
    gid, why = _generated_id(rec if isinstance(rec, dict) else {})
    if not gid:
        raise Problem(f"{rel(folder, side)} holds no generated voice id{why}, so the film's voice is not set. A preview "
                      "that make saved from an ElevenLabs voice design order has one in its sidecar: pick one of "
                      "those, or write a voice id from the person's own ElevenLabs voices into film.json voice.id.")
    inner = _kept_in(folder, src)
    inside = inner is not None
    target = inner if inside else _copy_in(folder, src, "voice", "voice")
    voice = dict(data["voice"]) if isinstance(data.get("voice"), dict) else {}
    voice.update({"id": gid, "generated": gid, "preview": rel(folder, target)})
    data["voice"] = voice
    save(folder, data)
    log(folder, f"Picked the voice designed in {voice['preview']} as the film's voice (generated voice id {gid}).")
    line = (f"The film's voice is now the one designed in {voice['preview']}: film.json voice.id is its generated "
            f"voice id, {gid}. Every line without a voice of its own is spoken in it. On ElevenLabs a designed voice "
            "is first kept in the person's own voices: the ElevenLabs connector's keep_voice() does that (it needs a "
            "name and the voice's description) and returns the voice id the lines then take.")
    return done({"voice": voice}, line, f"si01.py where --film {arg(folder)}",
                [folder / FILE] + ([] if inside else [target]))


# ------------------------------------------------------------------ part of a picture, or one frame of a take

SOFT = 1.5   # a still the cut scales up more than this many times looks soft: the pick says so (information only)
LOSE = 0.05  # a still whose shape costs it more than this share of its width or height in the cut: the pick says so
CROP_EPS = 2e-4  # a crop in fractions may end this far past an edge (rounding in the numbers given) and is kept inside
CROP_HOW = ("--crop is four numbers, x,y,w,h: how far the crop starts from the picture's left edge and from its top, "
            "then its width and height, all four as fractions of the picture (0 to 1) or all four in whole pixels. "
            "The middle of a picture, half as wide and half as high, is 0.25,0.25,0.5,0.5 (480,270,960,540 on a "
            "1920 x 1080 picture).")


def _frame_arg(raw) -> int | None:
    """--frame as a whole number (a negative one counts back from the take's last frame), or None when not given."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    text = str(raw).strip()
    if isinstance(raw, bool) or not re.fullmatch(r"[+-]?\d+", text):
        raise Problem(f"--frame is a whole number: the take's frame at the film's fps, 0 its first frame and -1 its "
                      f"last, not {raw!r}.")
    return int(text)


def _crop_numbers(text: str) -> list:
    """The four numbers of --crop, or a refusal that shows how they are written."""
    try:
        nums = [float(p) for p in text.split(",")]
    except ValueError:
        nums = []
    if len(nums) != 4 or not all(math.isfinite(v) for v in nums):
        raise Problem(f"{CROP_HOW} Not {text!r}.")
    return nums


def _crop_text(values, frac: bool) -> str:
    """Numbers the way --crop takes them: fractions to four places, pixels whole."""
    if frac:
        return ",".join(f"{max(0.0, v):.4f}".rstrip("0").rstrip(".") or "0" for v in values)
    return ",".join(str(max(0, int(round(v)))) for v in values)


def _crop_box(nums: list, width: int, height: int, text: str, label: str, again) -> tuple:
    """The crop in pixels of a width x height picture, (x, y, w, h), and whether it was given in fractions: pixels are
    whole numbers, so a crop with a whole number above 1 in it is in pixels, and any other is in fractions. A crop
    that does not fit inside the picture is refused with one that does: again(CROP) is the command that uses it."""
    x, y, w, h = nums
    whole = [v == int(v) for v in nums]
    frac = not any(ok and abs(v) > 1 for v, ok in zip(nums, whole))
    size = f"{label} is {width} x {height} pixels"
    if not frac and not all(whole):
        raise Problem(f"The crop {text} mixes fractions and pixels. Give all four as fractions of the picture (0 to 1) "
                      f"or all four in whole pixels: {size}, so its middle, half as wide and half as high, is "
                      f"0.25,0.25,0.5,0.5 or {_crop_text((width / 4, height / 4, width / 2, height / 2), False)}.")
    big_w, big_h = (1.0, 1.0) if frac else (float(width), float(height))
    if w <= 0 or h <= 0:
        raise Problem(f"The crop {text} has no size: its third and fourth numbers are its width and height, more than "
                      f"0. {size}, and its middle, half as wide and half as high, is "
                      f"{_crop_text((big_w / 4, big_h / 4, big_w / 2, big_h / 2), frac)}.")
    eps = CROP_EPS if frac else 0.0
    past = [edge for edge, out in (("left", x < -eps), ("top", y < -eps), ("right", x + w > big_w + eps),
                                   ("bottom", y + h > big_h + eps)) if out]
    if past:
        fw, fh = min(w, big_w), min(h, big_h)
        fx, fy = min(max(x, 0.0), big_w - fw), min(max(y, 0.0), big_h - fh)
        rule = ("x and y are 0 or more, and x + w and y + h are 1 at most" if frac else
                f"x and y are 0 or more, x + w is {width} at most and y + h is {height} at most")
        tell = [f"The crop {text} runs past the {_and(past)} edge{'s' if len(past) > 1 else ''} of {label}, which is "
                f"{width} x {height} pixels: {rule}.",
                f"{'The same size moved inside it' if (fw, fh) == (w, h) else 'As much of it as fits'}: "
                f"{again(_crop_text((fx, fy, fw, fh), frac))}"]
        if not frac and set(past) <= {"right", "bottom"} and x < w <= big_w and y < h <= big_h:
            # an image editor's box is often its two corners, and in pixels
            tell.append(f"If {_crop_text((x, y), frac)} and {_crop_text((w, h), frac)} are two corners, the crop "
                        f"between them is: {again(_crop_text((x, y, w - x, h - y), frac))}")
        raise Problem(" ".join(tell))
    if frac:
        x0, x1 = round(max(0.0, x) * width), round(min(1.0, x + w) * width)
        y0, y1 = round(max(0.0, y) * height), round(min(1.0, y + h) * height)
    else:
        x0, x1, y0, y1 = int(x), int(x + w), int(y), int(y + h)
    if x1 - x0 < 1 or y1 - y0 < 1:
        raise Problem(f"The crop {text} is less than a pixel wide or high: {size}. Give it a width and a height of a "
                      "pixel or more.")
    return (x0, y0, x1 - x0, y1 - y0), frac


def _to_rgb(facts: dict) -> list:
    """The filters that read a picture's colours into RGB with the matrix and range the cut reads it with
    (cut._colour), so a frame picked as a still is not read as BT.601 where the cut reads BT.709; none for a picture
    that is RGB already."""
    from . import cut as cut_mod  # noqa: PLC0415 - cut imports this module
    opts = re.findall(r"in_(?:color_matrix|range)=\w+", cut_mod._colour(facts))
    if not opts:
        return []
    alpha = str(facts.get("pix_fmt") or "").startswith("yuva")
    return ["scale=" + ":".join(opts), "format=" + ("rgba" if alpha else "rgb24")]


def _render(src: Path, chain: list, out: Path, what: str) -> bool:
    """One picture from src through the filters in chain, written as a PNG. False when ffmpeg made no picture (a
    frame past the end of a take)."""
    args = ["-nostdin", "-i", str(src), "-map", "0:v:0", "-an", "-sn", "-dn"]
    args += (["-vf", ",".join(chain)] if chain else []) + ["-frames:v", "1", "-update", "1"]
    media.ffmpeg(args + media.strip_meta() + [str(out)], what=what)
    return out.is_file() and out.stat().st_size > 0


def _frames_at(src: Path, rate: str) -> int:
    """How many frames a take has at the film's fps, read the way the cut reads it."""
    res = media.ffmpeg(["-nostdin", "-i", str(src), "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", f"fps={rate}",
                        "-progress", "pipe:1", "-nostats", "-f", "null", "-"],
                       what=f"counting the frames of {src.name}")
    counts = re.findall(rb"^frame=\s*(\d+)", res.stdout or b"", re.M)
    return int(counts[-1]) if counts else 0


def _size(path: Path) -> tuple:
    """(width, height, the shape of one pixel) of a picture."""
    v = next((s for s in media.probe(path).get("streams") or [] if s.get("codec_type") == "video"), {})
    try:
        sar = float(Fraction(str(v.get("sample_aspect_ratio") or "1:1").replace(":", "/")))
    except (ValueError, ZeroDivisionError):
        sar = 1.0
    return int(v.get("width") or 0), int(v.get("height") or 0), sar if sar > 0 else 1.0


def _fit(w: int, h: int, sar: float, width: int, height: int) -> tuple:
    """How the cut fits a w x h picture to the film's width x height frame, scaled to fill it and cropped at its
    middle: (times it is scaled, the share of its width or height cut off, "width" or "height")."""
    shown = max(1e-9, w * sar)
    k = max(width / shown, height / max(1, h))
    lost_w, lost_h = 1 - width / (shown * k), 1 - height / (h * k)
    return (k, lost_w, "width") if lost_w > lost_h else (k, lost_h, "height")


def _framed(box: tuple, bw: int, bh: int, width: int, height: int) -> tuple | None:
    """A crop of the film's frame shape around the middle of box that holds all of box, inside a bw x bh picture, in
    whole pixels; None when the picture is too small for one."""
    x, y, w, h = box
    shape = width / height
    nw, nh = (h * shape, float(h)) if w / h < shape else (float(w), w / shape)
    if nw > bw + 0.5 or nh > bh + 0.5:
        return None
    nw, nh = min(int(round(nw)), bw), min(int(round(nh)), bh)
    nx = min(max(int(round(x + w / 2 - nw / 2)), 0), bw - nw)
    ny = min(max(int(round(y + h / 2 - nh / 2)), 0), bh - nh)
    return nx, ny, nw, nh


def _part_name(tag: str, src: Path, frame: int | None, cropped: bool) -> str:
    """The new picture's name without its extension: the id, then the source's name (never the id twice), the frame
    and the crop, as in s04-tk-s03-01-1-frame-96 or s03-st-s03-01-1-crop."""
    tag = re.sub(r"[^A-Za-z0-9._-]+", "-", tag).strip("-") or "pick"
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", src.stem).strip("-.")[:80] or "picture"
    if cropped and frame is None:
        stem = re.sub(r"-crop(?:-\d+)?$", "", stem) or stem  # a crop of a crop is numbered, not named crop-crop
    if stem != tag and not stem.startswith(f"{tag}-"):
        stem = f"{tag}-{stem}"
    return stem + (f"-frame-{frame}" if frame is not None else "") + ("-crop" if cropped else "")


def _place(made: Path, folder: Path, name: str) -> Path:
    """made, moved to folder/NAME.png; a file of that name with other bytes is never written over (the new one is
    NAME-2.png and on), and one with the same bytes is used as it is."""
    n = 1
    while True:
        dest = folder / (f"{name}.png" if n == 1 else f"{name}-{n}.png")
        if not dest.exists():
            replace(made, dest)
            return dest
        if dest.is_file() and filecmp.cmp(dest, made, shallow=False):
            return dest
        n += 1


def _pick_part(folder: Path, data: dict, kind: str, entry: dict, src: Path, crop: str, frame: int | None) -> dict:
    """Part of a picture (--crop), one frame of a take (--frame), or part of that frame, as a new picture: a shot's
    still in stills/ with "source" in the shot ({file, frame, crop and the size it was cut from}), or a sheet of a
    person or place in sheets/. A source from outside the film is copied in beside it."""
    from . import cut as cut_mod  # noqa: PLC0415 - cut imports this module
    ident = str(entry["id"])
    ext = src.suffix.lower()
    is_take = ext in media.VIDEO_EXT
    inside = _kept_in(folder, src) is not None  # a file in drop/ is copied in like one from outside: make moves it
    file_arg = _arg(rel(folder, src) if inside else str(src))

    def again(crop_text: str = crop, n: int | None = frame) -> str:
        """This pick with other options: what a refusal or a note offers to run."""
        opts = (f" --frame {n}" if n is not None else "") + (f" --crop {crop_text}" if crop_text else "")
        return f"si01.py pick {ident} {file_arg}{opts} --film {_arg(str(folder))}"

    if ext not in media.IMAGE_EXT + media.VIDEO_EXT:
        raise Problem(f"{src.name} is neither a picture nor a take: --crop cuts part of a picture "
                      f"({', '.join(media.IMAGE_EXT)}), and --frame takes one frame of a take "
                      f"({', '.join(media.VIDEO_EXT)}).")
    if frame is not None and not is_take:
        raise Problem(f"--frame takes one frame of a take, and {src.name} is a picture. "
                      + (f"Use the part --crop names: {again(crop, None)}" if crop else
                         f"Use it whole, or add --crop x,y,w,h for part of it: {again('', None)}"))
    if is_take and frame is None:
        raise Problem(f"{src.name} is a take, and --crop cuts part of a picture: name the frame to cut it from too "
                      f"(0 is the take's first frame and -1 its last), such as: {again(crop, 0)}")
    nums = _crop_numbers(crop) if crop else None
    width, height, fps, _, rate = cut_mod.frame_spec(data)
    facts = cut_mod._facts(src)

    def past_end(count: int) -> Problem:
        if count <= 0:
            return Problem(f"{src.name} has no frame at the film's {fps:g} fps to take. Check it: si01.py check "
                           f"{file_arg} --film {_arg(str(folder))}")
        if frame < 0:
            return Problem(f"{src.name} has {count} frames at the film's {fps:g} fps, so --frame {frame} counts back "
                           f"past its first frame: -1 is its last frame and -{count} its first. Its first frame: "
                           f"{again(n=0)}")
        return Problem(f"{src.name} has {count} frames at the film's {fps:g} fps, 0 to {count - 1}, so it has no "
                       f"frame {frame} (-1 is its last). Its last frame: {again(n=count - 1)}")

    n, count = frame, None
    if is_take and n < 0:
        count = _frames_at(src, rate)
        if count + n < 0:
            raise past_end(count)
        n += count
    sub = "stills" if kind == "shot" else "sheets"
    (folder / sub).mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".pick-", dir=folder / sub))  # beside the result, so it moves in one step
    copied, origin = None, src
    try:
        made = work / "picture.png"
        if is_take:
            chain = [f"fps={rate}", f"trim=start_frame={n}", "setpts=PTS-STARTPTS"] + _to_rgb(facts)
            if not _render(src, chain, made, f"taking frame {n} of {src.name}"):
                raise past_end(_frames_at(src, rate) if count is None else count)
        else:
            _render(src, _to_rgb(facts), made, f"reading {src.name}")
        bw, bh, sar = _size(made)
        box, frac = None, True
        if nums is not None:
            label = f"frame {n} of {src.name}" if is_take else src.name
            box, frac = _crop_box(nums, bw, bh, crop, label, again)
            part = work / "part.png"
            if not _render(made, ["crop={2}:{3}:{0}:{1}".format(*box)], part, f"cropping {label}"):
                raise Problem(f"ffmpeg made no picture from the crop {crop} of {label}.")
            made = part
        if not inside:  # the source stays in the film, beside what was made from it
            origin, copied = src, _copy_in(folder, src, "takes" if is_take else "stills", ident)
            src, file_arg = copied, _arg(rel(folder, copied))
        dest = _place(made, folder / sub, _part_name(ident, src, n if is_take else None, box is not None))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    record: dict = {"file": rel(folder, src)}
    if is_take:
        record["frame"] = n
    if box is not None:
        record.update(crop=list(box), size=[bw, bh])
    said = record["file"]
    if is_take:
        when = f"{n / fps:.3f} s in, at the film's {fps:g} fps"
        said = (f"the last frame of {said}, frame {n} ({when})" if count is not None and n == count - 1 else
                f"frame {n} of {said} ({when})")
    if box is not None:
        said = f"a {box[2]} x {box[3]} crop of {said}, {box[0]} pixels from its left edge and {box[1]} from its top"
    out_w, out_h = (box[2], box[3]) if box is not None else (bw, bh)
    path = rel(folder, dest)
    files = [folder / FILE, dest] + ([copied] if copied else [])
    moved_in = (f" {origin.name} came from outside the film, so a copy of it is in {record['file']}." if copied
                else "")

    if kind != "shot":
        log(folder, f"Made {path} from {said}.")
        res = _pick_sheet(folder, data, kind, entry, dest)
        res["line"] = f"Made {path} from {said}.{moved_in} " + res["line"]
        res["result"]["source"] = record
        res["files"] = list(dict.fromkeys(res["files"] + [str(f) for f in files]))
        return res

    s = entry
    os.utime(dest, None)  # a fresh file time, so a cut made before this pick counts as older
    s["still"], s["source"] = path, record
    save(folder, data)
    log(folder, f"Picked {path} as the still of {s['id']}: {said}.")
    k, lost, side = _fit(out_w, out_h, sar, width, height)
    line = [f"{s['id']} now uses {path} as its still: {said}.{moved_in}"]
    if k > SOFT + 1e-9:
        line.append(f"It is {out_w} x {out_h} pixels, so the cut scales it up {k:.1f} times to fill the film's "
                    f"{width} x {height} frame, and it will look soft. "
                    + ("A bigger crop, or a crop of a larger picture, stays sharp." if box is not None else
                       "A frame of a larger take, or a still made at full size, stays sharp."))
    if lost > LOSE:
        note = (f"Its shape is not the frame's: the cut fills the film's {width} x {height} frame with its middle and "
                f"keeps {100 * (1 - lost):.0f} % of its {side}, cutting off its "
                f"{'left and right' if side == 'width' else 'top and bottom'}.")
        fit = _framed(box, bw, bh, width, height) if box is not None and abs(sar - 1) < 0.01 else None
        if fit:
            text = _crop_text((fit[0] / bw, fit[1] / bh, fit[2] / bw, fit[3] / bh) if frac else fit, frac)
            note += f" A crop of the frame's shape around the same middle keeps all of it: {again(text)}"
        line.append(note)
    if s.get("kind") in TAKE_KINDS and _has(folder, s.get("take")):
        line.append(f"{s['id']} is a moving shot with its take picked ({s['take']}), so the cut shows that take; this "
                    f"still is what a new take of it starts from: si01.py order "
                    f"{TAKE_ORDER.get(s.get('kind'), 'take')} --shots {s['id']} --film {_arg(str(folder))}")
    try:  # its size and shape are said above; the check says the rest (a black frame, a blank one)
        said, checked = _still_check(folder, data, s, dest, fit=False)
    except (Problem, OSError, ValueError) as exc:
        said, checked = [f"The still check could not run ({exc})."], {}
    line += said
    return done({"shot": s["id"], "still": path, "source": record, "size": [out_w, out_h], "scale": round(k, 3),
                 "check": checked}, " ".join(line), f"si01.py where --film {arg(folder)}", files)


# ------------------------------------------------------------------ the first board

# What a cut between two slots costs plan, against slots that run about the same length (a slot a whole target length
# too long or too short costs 1): a cut inside a sung line, and inside one of its words, is dear; a cut off the bars
# costs a little; a clean cut costs less the closer it sits before the next line's first word.
SPLIT = 1.0
IN_WORD = 0.5
OFF_BAR = 0.3
OFF_GRID = 1.0
NEAR_START = 0.1
# A cut this close before the end of a line or word leaves only the tail of its last sound in the next shot, within
# what a song map's word times can be off by; after a line's start, a cut must be within a frame of it.
END_SLACK = 0.15


def _times(rows) -> list:
    """(start, end) of every timed row of the song map (lines or words), in order."""
    out = []
    for x in rows or []:
        if isinstance(x, dict) and _is_time(x.get("start")) and _is_time(x.get("end")) and x["end"] > x["start"]:
            out.append((float(x["start"]), float(x["end"])))
    return sorted(out)


def sung_over(lines, a: float, b: float, eps: float = 0.0) -> str:
    """The words sung from a to b: every line of the song map that overlaps it, joined with a slash. A line that
    began before a and ends within END_SLACK after it is the last sound of the shot before, not this one's. A line
    that starts within eps (one frame) before b is the next shot's first, as plan counts a cut there clean."""
    return " / ".join(str(x.get("text") or "") for x in lines or [] if isinstance(x, dict)
                      and _is_time(x.get("start")) and _is_time(x.get("end")) and x["start"] < b - eps
                      and x["end"] > a and not (x["start"] < a and x["end"] - a <= END_SLACK))


def starts_in(t: float, a: float, b: float, eps: float = 0.0) -> bool:
    """Whether a word starting at t is the shot's, from a to b: it starts in the shot or within eps (one frame)
    before it, where plan counts a cut clean; one that starts within eps before b is the next shot's."""
    return a - eps <= t < b - eps


def section_at(sections, a: float, b: float) -> str:
    mid = (a + b) / 2
    return next((str(x.get("name") or "") for x in sections or [] if isinstance(x, dict) and _is_time(x.get("start"))
                 and _is_time(x.get("end")) and x["start"] <= mid < x["end"]), "")


def _within(t: float, rows: list, eps: float) -> tuple | None:
    """The row (start, end) that t splits: more than eps after its start and more than END_SLACK (at least eps)
    before its end. None when t splits no row."""
    tail = max(eps, END_SLACK)
    return next(((a, b) for a, b in rows if a + eps < t < b - tail), None)


def plan_cuts(duration: float, n: int, fps: float, bars: list, beats: list, lines=None, words=None) -> tuple:
    """Where n slots meet: exactly n - 1 cuts, chosen together so the slots run about the same length.

    Every cut is on a bar while the song has bars enough for n slots, then on a beat, then on an even split. No cut
    falls inside a sung line when a bar near the line's start or end will do, and of the clean cuts the one just
    before a line starts is liked best. Returns (cuts, the grid each cut is on: bar, beat or even)."""
    fps = float(fps or 24) or 24.0
    duration = float(duration)
    last = int(round(duration * fps))
    eps = 1.0 / fps
    points: dict = {}

    def put(t, base, grid):
        f = int(round(float(t) * fps))
        if 0 < f < last and f not in points:
            points[f] = (float(t), base, grid)

    for t in bars or []:
        put(t, 0.0, "bar")
    if len(points) < n - 1:
        for t in beats or []:
            put(t, OFF_BAR, "beat")
    if len(points) < n - 1:
        for i in range(1, n):
            put(duration * i / n, OFF_GRID, "even")
    if len(points) < n - 1:
        for f in range(1, last):
            put(f / fps, OFF_GRID, "even")
    spans, wspans = _times(lines), _times(words)
    starts = [a for a, _ in spans]
    spacing = sorted(b - a for a, b in zip(sorted(bars or []), sorted(bars or [])[1:]) if b > a)
    bar = statistics.median(spacing) if spacing else duration / max(1, n)

    def cost(t: float, base: float) -> float:
        if _within(t, spans, eps):
            return base + SPLIT + (IN_WORD if _within(t, wspans, eps) else 0.0)
        i = bisect.bisect_left(starts, t - eps)
        return base + NEAR_START * (min(1.0, max(0.0, starts[i] - t) / bar) if i < len(starts) and bar > 0 else 1.0)

    keys = sorted(points)
    ts = [0.0] + [points[f][0] for f in keys] + [duration]
    cs = [0.0] + [cost(points[f][0], points[f][1]) for f in keys] + [0.0]
    grids = [""] + [points[f][2] for f in keys] + [""]
    m, target = len(ts), duration / n

    def solve(window):
        inf = float("inf")
        best, backs = [0.0] + [inf] * (m - 1), []
        for k in range(1, n + 1):
            new, back = [inf] * m, [-1] * m
            lo, hi = (m - 1, m - 1) if k == n else (k, m - 1 - (n - k))
            for j in range(lo, hi + 1):
                tj = ts[j]
                first = max(k - 1, bisect.bisect_left(ts, tj - window) if window else 0)
                value, at = inf, -1
                for i in range(first, j):
                    if best[i] == inf:
                        continue
                    d = (tj - ts[i] - target) / target
                    v = best[i] + d * d
                    if v < value:
                        value, at = v, i
                if at >= 0:
                    new[j], back[j] = value + cs[j], at
            best = new
            backs.append(back)
        if best[m - 1] == inf:
            return None
        picked, j = [], m - 1
        for k in range(n, 0, -1):
            j = backs[k - 1][j]
            if j > 0:
                picked.append(j)
        return sorted(picked)

    widest = max((b - a for a, b in zip(ts, ts[1:])), default=duration)
    picked = solve(max(3.0 * target, 2.0 * widest)) if n > 1 else []
    if picked is None:
        picked = solve(None) or []
    return [ts[j] for j in picked], [grids[j] for j in picked]


def cmd_plan(args) -> dict:
    """Slots on the song map's bars, exactly --shots of them (or about --length seconds each). The agent then writes
    every shot's scene, action and kind."""
    folder = find(args.film)
    data = load(folder)
    if data.get("shots") and not getattr(args, "replace", False):
        raise Problem(f"The board already has {len(data['shots'])} shots. Use --replace to start it again (the "
                      "shots written so far are kept in set-aside/).")
    kind = str(getattr(args, "kind", "") or "shot").strip().lower()
    if kind not in ("still", "shot"):
        raise Problem(f"plan --kind is still (every slot a held picture) or shot (every slot a moving shot), not "
                      f"{kind!r}. Sung and talking shots are set one by one: si01.py shot s07 kind=sung")
    song_map = read_json(folder / data["song"]["map"], default={})
    duration = float(data["song"]["duration"])
    fps = frame_rate(data)
    frames = int(round(duration * fps))
    asked = getattr(args, "shots", None)
    if asked is not None:
        try:
            n = int(asked)
        except (TypeError, ValueError):
            raise Problem("--shots is how many shots the board has in all: a whole number, 1 or more.")
        if n < 1:
            raise Problem("--shots is how many shots the board has in all: 1 or more.")
        if n > frames:
            raise Problem(f"The song is {frames} frames long at {fps:g} fps, and every shot needs a frame at least: "
                          f"ask for {frames} shots or fewer.")
    else:
        length = getattr(args, "length", None)
        length = 3.0 if length in (None, "") else float(length)
        if not math.isfinite(length) or length <= 0:  # nan or inf from the command line cuts no board
            raise Problem("--length is about how long each shot is, in seconds: more than 0.")
        n = min(frames, max(1, int(round(duration / length))))
    downbeats = sorted(float(t) for t in song_map.get("downbeats") or [] if _is_time(t))
    beats = sorted(float(t) for t in song_map.get("beats") or [] if _is_time(t))
    bars = downbeats or beats
    lines = song_map.get("lines") or []
    words = song_map.get("words") or []
    cuts, grids = plan_cuts(duration, n, fps, bars, beats if downbeats else [], lines, words)
    sections = song_map.get("sections") or []
    edges = [0.0] + cuts + [duration]
    shots = []
    for i, (a, b) in enumerate(zip(edges, edges[1:]), 1):
        shots.append({"id": f"s{i:02d}", "start": r3(a), "end": r3(b), "kind": kind, "section": section_at(sections, a, b),
                      "scene": "", "action": "", "camera": "hold", "line": sung_over(lines, a, b, 1.0 / fps), "cast": ["si01"],
                      "place": "", "still": "", "take": "", "enter": 0, "keep_audio": False})
    kept = ""
    if any(str(s.get(k) or "").strip() for s in data.get("shots") or [] for k in ("scene", "action", "still", "take")):
        # --replace starts the board again: the written one is kept, so no scene, action or pick is lost with it
        kept_path = folder / "set-aside" / f"board-{now()[:19].replace(':', '')}.json"
        write_json(kept_path, {"shots": data["shots"], "set_aside": now()})
        kept = rel(folder, kept_path)
    data["shots"] = shots
    data.get("locks", {}).pop("board", None)
    save(folder, data)
    unit = "bars" if downbeats else "beats"
    if not bars:
        how = "evenly, since the song map has no beats yet (si01.py map)"
    elif all(g == "bar" for g in grids):
        how = f"on the song's {unit}"
    else:
        off = sum(1 for g in grids if g != "bar")
        how = (f"on the song's {unit} where it has enough of them ({len(bars)}), and {off} of the "
               f"{len(cuts)} cuts {'on its beats' if all(g != 'even' for g in grids) else 'between them'}")
    lengths = [b - a for a, b in zip(edges, edges[1:])]
    spans = _times(lines)
    split = []
    for k, t in enumerate(cuts):
        row = _within(t, spans, 1.0 / fps)
        if row:
            split.append((k, t, row))
    said = [f"Made {_n(len(shots), 'slot')}, " + (f"{min(lengths):.1f} to {max(lengths):.1f} s long, cut {how}."
                                                  if len(shots) > 1 else f"{duration:.1f} s long, the whole song.")]
    moves = []
    if spans:
        if not split:
            said[0] += " No cut falls inside a sung line."
        else:
            said.append(f"{_n(len(split), 'cut falls', 'cuts fall')} inside a sung line, where no bar near the line's "
                        "start or end would do:")
            for k, t, (a, b) in split:
                text = next((str(x.get("text") or "") for x in lines if isinstance(x, dict) and _is_time(x.get("start"))
                             and abs(float(x["start"]) - a) < 1e-6), "")
                room = [(abs(t - x), x, w) for x, w in ((a, "start"), (b, "end"))
                        if int(round(edges[k] * fps)) < int(round(x * fps)) < int(round(edges[k + 2] * fps))]
                if room:
                    _, to, word = min(room)
                    command = f"si01.py shot {shots[k]['id']} end={_num_text(to)} --film {arg(folder)}"
                    moves.append(command)
                    move = f" To cut on the line's {word} instead ({shots[k + 1]['id']} then starts there): {command}"
                else:
                    move = (f" The line runs past both {shots[k]['id']} and {shots[k + 1]['id']}, so no move of this "
                            "one cut keeps it whole: the words carry on across the cut.")
                said.append(f"- {shots[k]['id']} to {shots[k + 1]['id']} at {t:.3f} s, {t - a:.2f} s into \"{text}\"."
                            f"{move}")
    if words and _guessed_words(song_map):
        said.append("The song map's word times are guesses from the lyric sheet, so a cut can still fall inside a "
                    "sung line. With the times fixed in song/words.txt (then si01.py map --from manual --file "
                    "song/words.txt), plan --replace keeps the cuts clear of the real words.")
    said.append(f"Every slot is a {'still shot (kind still), a held picture' if kind == 'still' else 'moving shot (kind shot)'}, "
                "and carries the words sung over it. Write every shot: si01.py shot SHOT kind=... scene=\"...\" "
                "action=\"...\" camera=... (kind is still, shot, sung or talk).")
    asks = _asks(len(shots), len(shots) if kind != "still" else 0)
    fewer = max(1, int(round(duration / 6)))
    if len(shots) > 4 and fewer < len(shots):
        asks["said"] += (f" For a first film, fewer and longer shots ask for less: si01.py plan --length 6 --replace "
                         f"--film {arg(folder)} makes about {fewer}"
                         + (", and --kind still makes held pictures with no takes." if kind != "still" else "."))
    said.append(asks["said"])
    if kept:
        said.append(f"The board before it, with its written shots and picks, is kept in {kept}.")
    log(folder, f"Planned {len(shots)} slots ({kind}) {how}" + (f"; {len(split)} cuts inside a sung line" if split else "")
        + (f"; the board before it is in {kept}" if kept else "") + ".")
    return done({"shots": len(shots), "length": r3(duration / len(shots)), "kind": kind, "cuts": [r3(t) for t in cuts],
                 "on": dict((g, grids.count(g)) for g in ("bar", "beat", "even") if g in grids),
                 "split": [{"after": shots[k]["id"], "at": r3(t), "line_start": r3(a), "line_end": r3(b)}
                           for k, t, (a, b) in split],
                 "moves": moves, "asks": {k: v for k, v in asks.items() if k != "said"}, "set_aside": kept},
                "\n".join(said), next_command(folder), [folder / FILE] + ([folder / kept] if kept else []))


def _guessed_words(song_map: dict) -> bool:
    """The song map's words are the lyric sheet's own, spread over the sung stretches as guesses: no word source timed
    them (si01.py map wrote them so, from the sheet)."""
    if not isinstance(song_map, dict) or not song_map.get("words"):
        return False
    made = song_map.get("made") if isinstance(song_map.get("made"), dict) else {}
    return (made.get("from") or {}).get("words") == "sheet"


def _asks(stills: int, takes: int) -> dict:
    """How many stills and takes a board asks for, and the way each goes with what this computer has: through a key
    or a ComfyUI, or by paste card, run by hand in an app."""
    from . import profile, tools  # noqa: PLC0415 - tools reads the kit's data only when a board asks
    try:
        prof = profile.load()
    except Problem:
        prof = {}
    out, parts, cards = {"stills": stills, "takes": takes}, [], 0
    for stage, count, noun in (("still", stills, "still"), ("take", takes, "take")):
        if not count:
            continue
        try:
            choice = tools.best(stage, prof if isinstance(prof, dict) else {})
        except (Problem, OSError, KeyError, ValueError, TypeError):
            choice = {}
        route = str(choice.get("route") or "paste")
        name = str(choice.get("name") or "")
        out[f"{stage}_route"] = route
        if route in ("paste", "app"):
            app = str((choice.get("app") or {}).get("name") or "")
            cards += count
            parts.append(f"{_n(count, noun)} by paste card" + (f" ({name} in {app})" if name and app else ""))
        elif route == "agent":
            parts.append(f"{_n(count, noun)} through your agent's tools" + (f" ({name})" if name else ""))
        else:
            parts.append(f"{_n(count, noun)} through {ROUTE_WORDS.get(route, route)}" + (f" ({name})" if name else ""))
    out["cards"] = cards
    head = f"This board asks for {_n(stills, 'still')}" + (f" and {_n(takes, 'take')}" if takes else "")
    out["said"] = (head + (": " + " and ".join(parts) if parts else "") + "."
                   + (f" That is {_n(cards, 'paste card')} to run by hand in the apps, each saved in drop/."
                      if cards else ""))
    return out


ROUTE_WORDS = {"router": "Comfy Router (your Comfy key)", "comfyui": "your own ComfyUI", "fal": "fal (your key)",
               "replicate": "Replicate (your key)", "openrouter": "OpenRouter (your key)", "openai": "OpenAI (your key)",
               "gemini": "Google Gemini (your key)", "xai": "xAI (your key)", "byteplus": "BytePlus (your key)",
               "minimax": "MiniMax (your key)", "elevenlabs": "ElevenLabs (your key)", "local": "this computer"}


# ------------------------------------------------------------------ one shot's fields

SHOT_FIELDS = ("kind", "scene", "action", "camera", "framing", "katana", "light", "line", "wardrobe", "cast", "place",
               "vx", "enter", "keep_audio", "start", "end")
CUT_FIELDS = ("kind", "start", "end", "enter", "keep_audio")  # what the cut is made from, besides the picks
YES, NO = ("true", "yes", "on", "1"), ("false", "no", "off", "0")


def _builder_ids(kind_id: str, name: str, fallback: tuple) -> tuple:
    """The ids the builder offers for one choice of a kind (the camera of a shot, the framing of a still)."""
    try:
        import si01  # noqa: PLC0415 - the CLI beside this package holds the builder's data
        ids = tuple(str(o["id"]) for o in (si01.load("builder")["kinds"][kind_id].get("choices") or {}).get(name) or [])
        return ids or fallback
    except (ImportError, SystemExit, KeyError, TypeError, AttributeError, OSError, ValueError):
        return fallback


def _seconds(text: str) -> float | None:
    """Seconds from 26.04, 0:26.04 or 1:02:26.04."""
    parts = text.strip().replace(",", ".").split(":")
    if not 1 <= len(parts) <= 3 or not all(re.fullmatch(r"\d+(?:\.\d+)?", p) for p in parts):
        return None
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    return total


def _short(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if not isinstance(value, str):
        return _num_text(value) if isinstance(value, float) else str(value)
    return f"\"{value[:60].rstrip()}...\"" if len(value) > 63 else f"\"{value}\""


def _sec(value) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _num_text(x: float) -> str:
    """A time as a person types it: 26.04, 11, 1234.567."""
    return f"{float(x):.3f}".rstrip("0").rstrip(".")


def cmd_shot(args) -> dict:
    """shot SHOT FIELD=VALUE ...: set a shot's fields on the board, each checked first. start and end move the cut
    between the shot and its neighbour, so the board keeps no gap; the words sung over a shot follow its times."""
    folder = find(args.film)
    data = load(folder)
    s = shot(data, str(getattr(args, "shot", "") or "").strip())
    sid = s["id"]
    pairs = [p for p in (getattr(args, "pairs", None) or []) if str(p).strip()]
    if not pairs:
        raise Problem(f"Say what to set, as FIELD=VALUE: si01.py shot {sid} kind=still scene=\"...\". The fields: "
                      f"{', '.join(SHOT_FIELDS)}.")
    given: dict = {}
    for item in pairs:
        if "=" not in item:
            raise Problem(f"{item!r} is not FIELD=VALUE. Write each change as FIELD=VALUE, such as kind=still or "
                          f"scene=\"SI-01 at the rail\". The fields: {', '.join(SHOT_FIELDS)}.")
        name, value = item.split("=", 1)
        name = name.strip().lower().replace("-", "_")
        if name not in SHOT_FIELDS:
            hint = {"still": " A still or take is set with si01.py pick SHOT FILE.",
                    "take": " A still or take is set with si01.py pick SHOT FILE.",
                    "id": " The id names the shot and stays as it is."}.get(name, "")
            raise Problem(f"A shot has no field {name!r} that this command sets. The fields: "
                          f"{', '.join(SHOT_FIELDS)}.{hint}")
        if name in given:
            raise Problem(f"{name} is given twice. Give each field once.")
        given[name] = value.strip()

    new: dict = {}
    drop: list = []
    notes: list = []
    for name, raw in given.items():
        low = raw.lower()
        if name == "kind":
            if low not in KINDS:
                raise Problem(f"kind is still (a held picture), shot (moving, no lips to sync), sung (her mouth on "
                              f"the song's vocal) or talk (her mouth on a spoken line), not {raw!r}.")
            new[name] = low
        elif name in ("scene", "action", "light", "line", "wardrobe"):  # wardrobe: her outfit in this shot alone
            new[name] = " ".join(raw.split())
        elif name == "camera":
            ids = _builder_ids("shot", "camera", CAMERAS)
            if low not in ids:
                raise Problem(f"camera is one of {', '.join(ids)}, not {raw!r}.")
            new[name] = low
        elif name in ("framing", "katana"):
            ids = _builder_ids("still", name, FRAMINGS if name == "framing" else KATANAS)
            if not low:
                drop.append(name)
            elif low not in ids:
                raise Problem(f"{name} is one of {', '.join(ids)} (or empty, for none), not {raw!r}.")
            else:
                new[name] = low
        elif name == "cast":
            ids = list(dict.fromkeys(x for x in re.split(r"[,\s]+", raw) if x))
            known = [str(c["id"]) for c in _entries(data, "cast")]
            unknown = [x for x in ids if x not in known]
            if unknown:
                raise Problem(f"film.json's cast has nobody with the id {', '.join(unknown)}. The cast: "
                              f"{', '.join(known) or 'nobody yet'} ({HER} is SI-01). Add a person to \"cast\" in "
                              "film.json first, with an id, a name and a description.")
            new[name] = ids
        elif name == "place":
            known = [str(p["id"]) for p in _entries(data, "places")]
            if low in ("", "none"):
                new[name] = ""
            elif raw not in known:
                raise Problem(f"film.json has no place with the id {raw!r}. The places: {', '.join(known) or 'none yet'}. "
                              "Add one to \"places\" in film.json first, with an id, a name and a description.")
            else:
                new[name] = raw
        elif name == "vx":
            if not low:
                drop.append(name)
                continue
            try:
                vx = float(raw)
            except ValueError:
                vx = -1.0
            if not 0.0 <= vx <= 1.0:
                raise Problem(f"vx is a number from 0 to 1, not {raw!r}: where the vertical's 9:16 band sits across "
                              "the frame, 0 against the left edge, 1 against the right edge, 0.5 in the middle.")
            new[name] = round(vx, 3)
        elif name == "enter":
            try:
                value = float(raw)
            except ValueError:
                value = -1.0
            if value < 0 or value != int(value):
                raise Problem(f"enter is a whole number of frames to skip at the start of the take, 0 or more (3 for "
                              f"a Seedance first-frame take), not {raw!r}.")
            new[name] = int(value)
        elif name == "keep_audio":
            if low not in YES + NO:
                raise Problem(f"keep_audio is true or false, not {raw!r}: true lays the take's own sound over the song.")
            new[name] = low in YES
        else:  # start, end
            t = _seconds(raw)
            if t is None:
                raise Problem(f"{name} is a time in seconds of the song, such as 26.04 or 0:26.04, not {raw!r}.")
            new[name] = r3(t)

    duration = float(data["song"].get("duration") or 0.0)
    fps = frame_rate(data)
    frame = lambda t: int(round(float(t) * fps))  # noqa: E731
    board_before = lock_state(folder, data, "board")
    shots_in_time = sorted(_entries(data, "shots"), key=lambda x: (_sec(x.get("start")), _sec(x.get("end"))))
    pos = next(i for i, x in enumerate(shots_in_time) if x is s)
    before = shots_in_time[pos - 1] if pos > 0 else None
    after = shots_in_time[pos + 1] if pos + 1 < len(shots_in_time) else None
    a0, b0 = _sec(s.get("start")), _sec(s.get("end"))
    a, b = new.get("start", a0), new.get("end", b0)
    moved: dict = {}
    if "start" in new or "end" in new:
        if b > duration + 0.0005:
            raise Problem(f"The song is {duration:.3f} s long, so {sid} cannot end at {b:.3f} s.")
        if frame(b) <= frame(a):
            raise Problem(f"{sid} would run from {a:.3f} s to {b:.3f} s: it must end at least a frame after it starts.")
        if "end" in new and after is not None:
            na, nb = _sec(after.get("start")), _sec(after.get("end"))
            if frame(na) == frame(b0):  # they meet: the cut between them moves
                if frame(nb) <= frame(b):
                    raise Problem(f"{after['id']} starts where {sid} ends and runs to {nb:.3f} s, so an end of "
                                  f"{b:.3f} s would leave it no frames. Choose an earlier end, or give {after['id']} "
                                  "a later end first.")
                moved[after["id"]] = (after, "start", b)
            elif frame(b) > frame(na):
                raise Problem(f"{sid} would end at {b:.3f} s, after {after['id']} starts ({na:.3f} s). Move "
                              f"{after['id']}'s start first, or choose an earlier end.")
        if "start" in new and before is not None:
            pa, pb = _sec(before.get("start")), _sec(before.get("end"))
            if frame(pb) == frame(a0):
                if frame(a) <= frame(pa):
                    raise Problem(f"{before['id']} ends where {sid} starts and starts at {pa:.3f} s, so a start of "
                                  f"{a:.3f} s would leave it no frames. Choose a later start, or give {before['id']} "
                                  "an earlier start first.")
                moved[before["id"]] = (before, "end", a)
            elif frame(a) < frame(pb):
                raise Problem(f"{sid} would start at {a:.3f} s, before {before['id']} ends ({pb:.3f} s). Move "
                              f"{before['id']}'s end first, or choose a later start.")

    # the words sung over a shot, and its section, follow its times while they are the ones plan wrote
    smap = read_json(folder / data["song"]["map"], default={})
    smap = smap if isinstance(smap, dict) else {}
    lines, sections = smap.get("lines") or [], smap.get("sections") or []
    followed = []

    def follow(x: dict, old: tuple, now_: tuple, own_line: bool) -> None:
        eps = 1.0 / fps
        if not own_line and (x.get("line") or "") in (sung_over(lines, *old), sung_over(lines, *old, eps)) and \
                sung_over(lines, *now_, eps) != (x.get("line") or ""):
            x["line"] = sung_over(lines, *now_, eps)
            followed.append(x["id"])
        if (x.get("section") or "") == section_at(sections, *old):
            x["section"] = section_at(sections, *now_)

    for other, field, t in moved.values():
        old = (_sec(other.get("start")), _sec(other.get("end")))
        other[field] = t
        follow(other, old, (_sec(other["start"]), _sec(other["end"])), False)
    if "start" in new or "end" in new:
        follow(s, (a0, b0), (a, b), "line" in new)
    changed = []
    for name in SHOT_FIELDS:
        if name in new:
            if s.get(name) != new[name]:
                changed.append(name)
            s[name] = new[name]
        elif name in drop:
            if name in s:
                changed.append(name)
            s.pop(name, None)
    save(folder, data)

    final = s.get("kind")
    if "camera" in new and final in ("sung", "talk"):
        ids = _builder_ids(final, "camera", ("hold", "push", "track"))
        if new["camera"] not in ids:
            notes.append(f"A {'sung' if final == 'sung' else 'talking'} take's forms offer the camera {', '.join(ids)}, "
                         f"so its prompt says {ids[0]} for {new['camera']}.")
    if final in ("sung", "talk") and not (s.get("line") or "").strip():
        notes.append(f"{sid} is a {'sung' if final == 'sung' else 'talking'} shot with no line yet: give it the words "
                     f"{'sung' if final == 'sung' else 'spoken'} in it (line=\"...\").")
    if "vx" in new:
        fr = data.get("frame") or {}
        width, height = int(fr.get("width") or 1920), int(fr.get("height") or 1080)
        if width * 1920 > height * 1080:
            band = min(width, max(2, int(round(height * 1080 / 1920 / 2.0)) * 2))
            free = width - band
            left = min(int(round(new["vx"] * free / 2.0)) * 2, free - free % 2)
            notes.append(f"vx {new['vx']:g} puts the vertical's 9:16 band from {left} to {left + band} px across the "
                         f"frame's {width}, its middle at {100.0 * (left + band / 2) / width:.0f} % of the width (0 "
                         "puts the band against the left edge, 1 against the right).")
        else:
            notes.append("The film's frame is 9:16 or narrower, so the vertical shows its whole width and vx does "
                         "nothing.")
    for other, field, t in moved.values():
        notes.append(f"{other['id']} now {'starts' if field == 'start' else 'ends'} at {t:.3f} s too, so the board "
                     "keeps no gap.")
    if followed:
        notes.append(f"The words sung over {' and '.join(dict.fromkeys(followed))} follow the new times.")
    if any(n in changed for n in CUT_FIELDS) and (folder / "cut" / "cut.mp4").exists():
        notes.append("cut/cut.mp4 was made before this change: cut again (si01.py cut) for the change to show.")
    board_after = lock_state(folder, data, "board")
    if board_before == "locked" and board_after != "locked":
        notes.append("The board was locked, and the person's yes covered it as it was, so it no longer covers it: "
                     "show them the board again (si01.py cut --board --review), and on their yes run si01.py lock "
                     "board.")
    shown = [f"{n} {_short(s[n]) if n in s else '(none)'}" if n != "cast" else f"cast {', '.join(s['cast']) or '(none)'}"
             for n in SHOT_FIELDS if n in new or n in drop]
    line = f"{sid} now has " + ", ".join(shown) + "." if changed else f"{sid} already had " + ", ".join(shown) + \
        ", so nothing changed."
    log(folder, f"Set {sid}: " + ", ".join(shown) + "".join(f"; {o['id']} now {f}s at {t:.3f} s"
                                                            for o, f, t in moved.values()) + "." if changed else
        f"Set {sid}: nothing changed ({', '.join(shown)}).")
    return done({"shot": sid, "set": {n: s.get(n) for n in SHOT_FIELDS if n in new or n in drop},
                 "changed": changed, "moved": {o["id"]: {f: t} for o, f, t in moved.values()},
                 "board": board_after},
                " ".join([line] + notes), next_command(folder, data), [folder / FILE])


# ------------------------------------------------------------------ where

HER = "si01"
TAKE_ORDER = {"shot": "take", "sung": "sung", "talk": "talk"}  # a moving shot's kind: the stage its take is ordered in


def _orders(folder: Path) -> list:
    return [read_json(p) for p in _json_files(Path(folder) / "orders")]


def _of(orders: list, *names: str) -> list:
    return [o for o in orders if isinstance(o, dict) and o.get("stage") in names]


def _key(ident) -> str:
    """An id the way an order's target holds it: lower case letters and digits."""
    return re.sub(r"[^a-z0-9]+", "", str(ident or "").lower())


def _has(folder: Path, f) -> bool:
    return isinstance(f, str) and bool(f.strip()) and (Path(folder) / f).exists()


def _n(count: int, one: str, many: str = "") -> str:
    return f"{count} {one if count == 1 else (many or one + 's')}"


def _step(folder: Path, orders: list, missing: list, noun: tuple, order_cmd) -> tuple:
    """(detail, command) for the targets in missing (ids, in the film's order), read from each one's own orders:
    the orders still to write come first, then the drafts to lock, then make, then the picks. order_cmd(ids) gives
    (detail or "", command) for the targets that need an order."""
    by: dict = {}
    for o in orders:
        by.setdefault(_key(o.get("target") or o.get("shot")), []).append(o)
    need, drafts, live, waiting = [], [], [], []
    back: dict = {}  # a target that waits for a pick: the files its orders brought back, the newest order's first
    for ident in missing:
        mine = by.get(_key(ident), [])
        status = {o.get("status") for o in mine}
        if "draft" in status:
            drafts.append(next(o for o in mine if o.get("status") == "draft"))
        elif status & {"locked", "sent", "running"}:
            live.append(ident)
        elif any(o.get("status") == "done" and o.get("results") for o in mine):
            waiting.append(ident)
            back[ident] = [r for o in reversed(mine) if o.get("status") == "done" for r in o.get("results") or []
                           if _has(folder, r)]
        else:
            need.append(ident)
    if need:
        detail, command = order_cmd(need)
        return detail or f"{_n(len(need), *noun)} to make", command
    if drafts:
        return (f"{_n(len(drafts), 'order waits', 'orders wait')} for the person's yes",
                f"si01.py lock orders:{drafts[0].get('stage')} --film {arg(folder)}")
    if live:
        return f"{_n(len(live), 'order')} to send or collect", f"si01.py make --film {arg(folder)}"
    if waiting:
        ident, detail = waiting[0], f"{_n(len(waiting), *noun)} {'waits' if len(waiting) == 1 else 'wait'} for a pick"
        files = back.get(ident) or []
        if len(files) > 1:  # several to choose from: they are named, and the command picks the first
            detail += f" ({ident}: {_listed(files)})"
        return detail, f"si01.py pick {ident} {arg(files[0]) if files else 'FILE'} --film {arg(folder)}"
    return "", ""


def _listed(files: list, most: int = 4) -> str:
    """The first few files by name, and how many more there are."""
    return ", ".join(str(f) for f in files[:most]) + (f" and {len(files) - most} more" if len(files) > most else "")


def _designs_voice(order: dict) -> bool:
    """A voice design order: its results are voice previews, not a line's voice take."""
    f = order.get("fields") or {}
    marks = (order.get("mode"), f.get("mode"), order.get("form"))
    return any(str(m or "").strip().lower() in ("voice-design", "design") for m in marks) or \
        "ttv" in str(order.get("model") or "").lower()


def _voice_step(folder: Path, data: dict, orders: list, missing: list) -> tuple:
    """(detail, command) for lines with no voice take yet: the film's voice from a voice design's previews first,
    then each line's own orders."""
    voice = data.get("voice")
    vid = voice.get("id") if isinstance(voice, dict) else voice
    mine = _of(orders, "voice")
    previews = [r for o in mine if _designs_voice(o) and o.get("status") == "done" for r in o.get("results") or []]
    if previews and not (isinstance(vid, str) and vid.strip()):
        return (f"{_n(len(previews), 'voice preview')} from a voice design ({_listed(previews)}) "
                f"{'waits' if len(previews) == 1 else 'wait'} for the person to listen and pick the film's voice",
                f"si01.py pick voice {arg(previews[0])} --film {arg(folder)}")
    usable = [o for o in mine if not (_designs_voice(o) and o.get("status") == "done")]
    return _step(folder, usable, missing, ("voice line", "voice lines"),
                 lambda need: ("", f"si01.py order voice --shots {','.join(need)} --film {arg(folder)}"))


def _take_order(folder: Path, data: dict, orders: list, s: dict) -> tuple:
    """How the take of a moving shot with no order yet is ordered: (detail or "", command). A talking shot whose line
    is listed in film.json "lines" waits for the line's voice take, then for its slice cut from that take."""
    sid = s["id"]
    if s.get("kind") == "talk":
        line = next((x for x in _entries(data, "lines") if str(x.get("shot") or "") == sid), None)
        if line is not None:
            if not _has(folder, line.get("file")):
                detail, command = _voice_step(folder, data, orders, [str(line["id"])])
                return f"the talking shot {sid} waits for its voice line {line['id']}: {detail}", command
            side = folder / "song" / "slices" / f"{sid}.json"
            try:
                rec = read_json(side, default={}) if side.exists() else {}
            except Problem:
                rec = {}
            cut_from = rec.get("from") if isinstance(rec, dict) else ""
            if not (isinstance(cut_from, str) and cut_from
                    and (folder / cut_from).resolve() == (folder / line["file"]).resolve()):
                return (f"the slice of the talking shot {sid} is not cut from its line's voice take yet",
                        f"si01.py slice {sid} --from {_arg(line['file'])} --film {arg(folder)}")
    return "", f"si01.py order {TAKE_ORDER.get(s.get('kind'), 'take')} --film {arg(folder)}"


LOCK_WORDS = {"locked": "locked", "stale": "changed since the yes", "none": "not locked"}


def next_command(folder: Path, data: dict | None = None) -> str:
    """The one next command, as where gives it."""
    try:
        st = stages(folder, load(folder) if data is None else data)
    except Problem:
        return f"si01.py where --film {arg(folder)}"
    return next((x["command"] for x in st if not x["done"]), "")


def _has_vocal_stem(folder: Path, data: dict) -> bool:
    """song/stems/vocals.* is there, or a vocal stem saved from Suno in song/suno/ that the map decodes."""
    from . import song as song_mod  # noqa: PLC0415 - song imports this module
    if song_mod.stem_file(folder, "vocals") is not None:
        return True
    suno = Path(folder) / "song" / "suno"
    return suno.is_dir() and any(p.is_file() and p.suffix.lower() in media.AUDIO_EXT
                                 and song_mod.stem_name(p, str(data.get("title") or "")) == "vocals"
                                 for p in suno.iterdir())


def _test_shots(data: dict) -> list:
    """Frame 0 and two key shots to judge the look on: the shots whose scene is written first, spread over the film."""
    shots = _entries(data, "shots")
    if not shots:
        return []
    first, rest = shots[0], shots[1:]
    written = [s for s in rest if (s.get("scene") or "").strip()]
    pool = written if len(written) >= 2 else rest
    if len(pool) <= 2:
        return [first] + pool
    end = max(_sec(s.get("end")) for s in shots) or 1.0
    picked = []
    for share in (0.5, 0.75):
        s = min((x for x in pool if x not in picked), key=lambda x: abs(_sec(x.get("start")) - share * end))
        picked.append(s)
    return [first] + sorted(picked, key=lambda x: _sec(x.get("start")))


def _look_step(folder: Path, data: dict, orders: list) -> tuple:
    """(detail, command) for a look not locked yet: the person agrees it on two or three test stills."""
    shots = _entries(data, "shots")
    film = arg(folder)
    if not shots:
        return ("it is agreed on two or three test stills, frame 0 and two key shots, so the board's slots come "
                "first (plan sends nothing)", f"si01.py plan --film {film}")
    picked = [s["id"] for s in shots if _has(folder, s.get("still"))]
    stills = _of(orders, "still")
    ordered = [s["id"] for s in shots if not _has(folder, s.get("still"))
               and any(_key(o.get("target") or o.get("shot")) == _key(s["id"]) for o in stills)]
    if ordered:  # test stills on their way come first; one that failed is ordered again only while none is picked
        detail, command = _step(folder, stills, ordered, ("test still", "test stills"),
                                lambda need: ("", f"si01.py order still --shots {','.join(need)} --film {film}"))
        if command and not (picked and command.startswith("si01.py order still")):
            return detail, command
    if picked:
        return (f"{_n(len(picked), 'still')} to judge it on ({', '.join(picked[:6])}"
                f"{', ...' if len(picked) > 6 else ''})",
                "Show the stills at full size beside her sheet, name the style and the outfit, and ask: \"Is this how "
                f"the film looks?\" On a yes: si01.py lock look --film {film}")
    test = _test_shots(data)
    ids = ",".join(s["id"] for s in test)
    unwritten = [s["id"] for s in test if not (s.get("scene") or "").strip()]
    if unwritten:
        return (f"no test still yet; write the scene of {_and(unwritten)}, then order their stills",
                f"Write the scene of {_and(unwritten)} (si01.py shot {unwritten[0]} scene=\"...\" --film {film}), then: "
                f"si01.py order still --shots {ids} --film {film}")
    return (f"no test still yet; order two or three, frame 0 and two key shots ({_and([s['id'] for s in test])})",
            f"si01.py order still --shots {ids} --film {film}")


def _and(items: list) -> str:
    items = [str(x) for x in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _stems_tried(folder: Path) -> str:
    """Why si01.py stems made no vocal stem on this computer, from its record song/stems/split.json: '' when it has not
    run, when it made one, or when Demucs was missing then and is installed now (so the split is worth a try)."""
    record = Path(folder) / "song" / "stems" / "split.json"
    if not record.is_file():
        return ""
    try:
        rec = read_json(record, default={})
    except Problem:
        return ""
    if not isinstance(rec, dict) or rec.get("made"):
        return ""
    if rec.get("demucs") is False:
        from . import song as song_mod  # noqa: PLC0415 - song imports this module
        if song_mod.demucs_ready():
            return ""
    return str(rec.get("why") or "the split did not work here").rstrip(".")


def _file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _delivered(folder: Path) -> dict:
    """out/deliver.json: what deliver made the master from, and the fixes made in it since ({} when there is none)."""
    try:
        rec = read_json(Path(folder) / "out" / "deliver.json", default={})
    except Problem:
        return {}
    return rec if isinstance(rec, dict) else {}


def _made_from(folder: Path, rec: dict, source: Path) -> bool:
    """out/deliver.json says the master was made from these very bytes, so a newer file time alone does not send the
    person back to deliver."""
    if rec.get("source") != rel(folder, source) or not rec.get("source_sha"):
        return False
    try:
        return _file_sha(source) == rec["source_sha"]
    except OSError:
        return False


def stages(folder: Path, data: dict) -> list:
    folder = Path(folder)
    film = arg(folder)
    out = []

    def add(name, ok, detail, command=""):
        out.append({"name": name, "done": bool(ok), "detail": detail, "command": "" if ok else command})

    song = folder / data["song"]["file"]
    add("song", song.exists(), f"{data['song'].get('duration', 0):.1f} s" if song.exists() else "missing",
        "si01.py start \"TITLE\" --song FILE")
    lyrics = folder / data["song"]["lyrics"]
    try:
        has_lyrics = lyrics.is_file() and bool(read_text(lyrics).strip())
    except OSError:
        has_lyrics = False
    from . import song as _song  # noqa: PLC0415 - song imports film
    hears = "" if has_lyrics else (
        "the song map takes Suno's lyrics from song/suno/" if _song._suno_folder(folder, None) is not None else
        "the song map hears the words with faster-whisper and writes it" if _song.whisper_ready() else "")
    add("lyrics", has_lyrics or bool(hears),
        "song/lyrics.txt" if has_lyrics else (f"none given: {hears}" if hears else
                                               "none given, and nothing on this computer can hear the words"),
        f"Install faster-whisper so the song map hears the words (ask the person first): {pip('faster-whisper')}. "
        f"Or save the lyric sheet (as sung, one line per line) as {arg(lyrics)}")
    smap = read_json(folder / data["song"]["map"], default={})
    smap = smap if isinstance(smap, dict) else {}
    mapped = bool(smap.get("beats") or smap.get("words"))
    guessed = _guessed_words(smap)
    n_words = len(smap.get("words") or [])
    heard = (f"{n_words} words guessed from the lyric sheet (their times are to check in song/words.txt)" if guessed
             else f"{n_words} words from {smap.get('source', '?')}")
    detail = f"{len(smap.get('beats') or [])} beats, {heard}" if smap else "not made"
    command = f"si01.py map --film {film}"
    if not mapped and song.exists() and not _has_vocal_stem(folder, data):
        tried = _stems_tried(folder)
        if tried:  # stems ran and could not split here: the map hears the full mix, and where goes on to it
            detail = (f"not made; there is no vocal stem ({tried}; song/stems/split.json), so the map hears the full "
                      "mix")
        else:
            detail, command = ("not made, and there is no vocal stem yet: the words are heard and timed better on the "
                               "vocal alone, and sung shots are cut from it, so the stem comes first"), \
                f"si01.py stems --film {film}"
    made = smap.get("made") if isinstance(smap.get("made"), dict) else {}
    words_txt = (folder / data["song"]["map"]).with_name("words.txt")
    retimed = bool(mapped and made.get("words_txt_sha256") and words_txt.is_file()
                   and _song._sha_text(words_txt) != made["words_txt_sha256"])
    if retimed:  # the map still has the times from before the edit, and the cut and the words are drawn from the map
        detail = f"{rel(folder, words_txt)} was changed by hand since the map was made, and the map has the old times"
        command = f"si01.py map --film {film}"  # with no --from, the map takes a words.txt changed by hand
    add("song map", mapped and not retimed, detail, command)
    st = lock_state(folder, data, "story")
    add("story", st == "locked", LOCK_WORDS[st],
        f"Write story.md on one page with the person, then: si01.py lock story --film {film}")
    orders = _orders(folder)
    lk = lock_state(folder, data, "look")
    look = f"{data['look'].get('style')}, {data['look'].get('outfit')}"
    detail, command = _look_step(folder, data, orders) if lk != "locked" else ("", "")
    add("look", lk == "locked", look if lk == "locked" else f"{look} ({LOCK_WORDS[lk]}): {detail}", command)
    people = [c for c in (data.get("cast") or []) + (data.get("places") or []) if isinstance(c, dict)]
    no_sheet = [c for c in people if not any(_has(folder, f) for f in c.get("sheets") or [])]
    detail, cmd = "every person and place has a sheet", ""
    if no_sheet:
        if any(c.get("id") == HER for c in no_sheet):
            step, cmd = (f"SI-01's sheets come with the kit (si01.py sheets lists them), so pick one with "
                         f"si01.py pick {HER} FILE --film {film}", "si01.py sheets")
        else:
            step, cmd = _step(folder, _of(orders, "sheet"), [str(c.get("id") or "") for c in no_sheet],
                              ("sheet", "sheets"), lambda need: ("", f"si01.py order sheet --film {film}"))
        names = ", ".join(str(c.get("name") or c.get("id") or "?") for c in no_sheet[:5])
        detail = f"{len(no_sheet)} need a sheet ({names}): {step}"
    add("sheets", not no_sheet, detail, cmd)
    bd = lock_state(folder, data, "board")
    blank = [s["id"] for s in _entries(data, "shots") if not (s.get("scene") or "").strip()]
    add("board", bd == "locked", f"{_n(len(data.get('shots') or []), 'shot')}" + ("" if bd == "locked" else
        f" ({LOCK_WORDS[bd]})" + (f", {len(blank)} with no scene yet ({', '.join(blank[:8])}"
                                  f"{', ...' if len(blank) > 8 else ''})" if blank else "")),
        f"si01.py plan --film {film}" if not data.get("shots") else
        f"Write every shot (si01.py shot SHOT FIELD=VALUE ... --film {film}), show the person the board sheet "
        f"(si01.py board --film {film}, every shot's picture, times and words in board.html) and the board on the "
        f"song (si01.py cut --board --review --film {film}), then on their yes: si01.py lock board --film {film}")
    shots = data.get("shots") or []
    no_still = [s["id"] for s in shots if not _has(folder, s.get("still"))]
    detail, cmd = _step(folder, _of(orders, "still"), no_still, ("still", "stills"),
                        lambda need: ("", f"si01.py order still --film {film}"))
    if not shots:
        detail, cmd = "no shots yet", f"si01.py plan --film {film}"
    add("stills", shots and not no_still, "every shot has a still" if shots and not no_still else detail, cmd)
    moving = [s for s in shots if s.get("kind") in TAKE_KINDS]
    by_id = {s["id"]: s for s in moving}
    no_take = [s["id"] for s in moving if not _has(folder, s.get("take"))]
    detail, cmd = _step(folder, _of(orders, *TAKE_ORDER.values()), no_take, ("take", "takes"),
                        lambda need: _take_order(folder, data, orders, by_id[need[0]]))
    if not shots:
        detail, cmd = "no shots yet", f"si01.py plan --film {film}"
    add("takes", shots and not no_take, ("every moving shot has its take" if moving else "no moving shots")
        if shots and not no_take else detail, cmd)
    lines = _entries(data, "lines")
    if lines:  # voice lines and sound effects, when the film has them, between the takes and the cut
        no_voice = [str(x["id"]) for x in lines if not _has(folder, x.get("file"))]
        detail, cmd = _voice_step(folder, data, orders, no_voice) if no_voice else ("", "")
        add("voice lines", not no_voice, "every line has its voice take" if not no_voice else detail, cmd)
    cues = _entries(data, "cues")
    if cues:
        no_sound = [str(x["id"]) for x in cues if not _has(folder, x.get("file"))]
        untimed = [str(x["id"]) for x in cues if _has(folder, x.get("file")) and not _is_time(x.get("at"))]
        if no_sound:
            detail, cmd = _step(folder, _of(orders, "sfx"), no_sound, ("sound effect", "sound effects"),
                                lambda need: ("", f"si01.py order sfx --film {film}"))
        elif untimed:
            detail = (f"{_n(len(untimed), 'cue has', 'cues have')} no \"at\" time, and deliver lays a cue only at its "
                      f"time: {', '.join(untimed[:8])}")
            cmd = (f"Give {', '.join(untimed[:8])} an \"at\" time in film.json (seconds of the song), then: "
                   f"si01.py where --film {film}")
        else:
            detail, cmd = "every cue has its sound effect and a time", ""
        add("sound effects", not no_sound and not untimed, detail, cmd)
    cut = folder / "cut" / "cut.mp4"
    master = folder / "out" / "master.mp4"
    rec = _delivered(folder)
    # a still or take si01.py fix put into the master is the shot's pick now, with a fresh file time, but the master
    # already holds it: it does not send the person back to make the cut again, only to the yes on the picks
    fixed = {(f.get("shot"), f.get("file")) for f in rec.get("fixes") or [] if isinstance(f, dict)}
    fixed_now = [s["id"] for s in _entries(data, "shots") if any((s["id"], s.get(k)) in fixed for k in ("still", "take"))]
    picks = [folder / s[k] for s in _entries(data, "shots") for k in ("still", "take")
             if isinstance(s.get(k), str) and s[k] and (folder / s[k]).exists() and (s["id"], s[k]) not in fixed]
    fresh_cut = cut.exists() and all(p.stat().st_mtime <= cut.stat().st_mtime for p in picks)
    add("cut", fresh_cut, "cut/cut.mp4" if fresh_cut else ("older than a pick" if cut.exists() else "not made"),
        f"si01.py cut --review --film {film}")
    # the person's two yeses on the cut, before the words: every still and take in it, then the cut itself
    review = "cut/review.mp4" if (folder / "cut" / "review.mp4").exists() else "the cut"
    shown = (f"out/master.mp4 (it holds the fix of {_and(fixed_now)})" if fixed_now and master.exists() else review)
    pk = lock_state(folder, data, "picks")
    add("picks", pk == "locked", LOCK_WORDS[pk],
        f"Show {shown} to the person; when they approve every still and take in it: si01.py lock picks --film {film}")
    ck = lock_state(folder, data, "cut")
    add("cut lock", ck == "locked", LOCK_WORDS[ck],
        f"When the person approves the cut as it plays in {review}: si01.py lock cut --film {film}")
    words = folder / "cut" / "words.mp4"
    if smap.get("words") or (has_lyrics and not mapped):
        drawn = words.exists() and fresh_cut and words.stat().st_mtime >= cut.stat().st_mtime
        add("words", drawn, ("cut/words.mp4" if words.exists() else "not drawn")
            + (" (the word times are guesses from the lyric sheet until song/words.txt is fixed)" if guessed else ""),
            f"si01.py words --film {film}")
    source = next((p for p in (words, cut) if p.exists()), None)  # what deliver makes the master from
    fresh_master = master.exists() and (source is None or source.stat().st_mtime <= master.stat().st_mtime
                                        or _made_from(folder, rec, source))
    add("deliver", fresh_master, "out/master.mp4" if fresh_master else
        (f"out/master.mp4 was made from an older {rel(folder, source)}" if master.exists() else "not delivered"),
        f"si01.py deliver --film {film}")
    return out


def _open_beside(folder: Path, data: dict) -> list:
    """The orders still open for something that has its pick already (a retake, a repair), which no stage counts:
    [(order, what it waits for)]."""
    held = {(kind, _key(x["id"])) for kind, key, fields in (
        ("still", "shots", ("still",)), ("take", "shots", ("take",)), ("sheet", "cast", ("sheets",)),
        ("sheet", "places", ("sheets",)), ("voice", "lines", ("file",)), ("sfx", "cues", ("file",)))
        for x in _entries(data, key) for f in fields
        if any(_has(folder, v) for v in (x.get(f) if isinstance(x.get(f), list) else [x.get(f)]))}
    out = []
    for o in _orders(folder):
        if not isinstance(o, dict) or not o.get("id"):
            continue
        stage, status = str(o.get("stage") or ""), o.get("status")
        kind = "take" if stage in TAKE_ORDER.values() else stage
        if kind not in ("edit", "song") and (kind, _key(o.get("target") or o.get("shot"))) not in held:
            continue
        if status == "draft":
            out.append((o, f"a draft for the person's yes: si01.py lock orders:{stage} --film {arg(folder)}"))
        elif status in ("locked", "sent", "running"):
            out.append((o, f"{status}: si01.py make --film {arg(folder)}"))
    return out


def cmd_where(args) -> dict:
    folder = find(args.film)
    data = load(folder)
    st = stages(folder, data)
    nxt = next((s for s in st if not s["done"]), None)
    lines = [f"{data.get('title')} ({folder})"]
    if data.get("held"):
        lines.append("Hold is on: nothing will be sent until si01.py hold --off.")
    lines += [f"{'done' if s['done'] else 'todo'}  {s['name']}: {s['detail']}" for s in st]
    if nxt is None:
        lines.append("Every stage is done.")
    beside = _open_beside(folder, data)
    lines += [f"open  {o['id']} ({o.get('what') or o.get('stage')}): {waits}" for o, waits in beside]
    return done({"folder": str(folder), "stages": st, "held": data.get("held", False),
                 "open_orders": [{"id": o["id"], "stage": o.get("stage"), "status": o.get("status")} for o, _ in beside]},
                "\n".join(lines), nxt["command"] if nxt else "")
