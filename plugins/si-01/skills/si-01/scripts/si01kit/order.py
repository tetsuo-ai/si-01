"""`si01.py order STAGE`: write a stage's orders in the routed tool's own form, ready for the person's yes.

One order is one target made by one tool: orders/ID.json, where ID is PREFIX-TARGET-NN (st-s01-01 is the first still
order for shot s01; st-s01-02 is the next attempt). Targets by stage:

  still   every shot; by default the shots with no still picked yet
  take    the shots of kind "shot"; sung: kind "sung"; talk: kind "talk"; by default the ones with no take picked yet
  edit    the shots named with --shots. Each says what to change in its "change" field in film.json, and may say what
          to keep ("keep") and "whole" or "masked" ("area", with a "mask" picture). The order repairs the shot's
          picked take when it has one, else its picked still
  sheet   the film's cast and places other than SI-01 (her sheets come with the kit), by default those with no sheet
          yet. Each needs a "description"; "subject" may say person, place or object; "reference" may name a picture
  voice   film.json "lines": [{"id": "l01", "line": "...", "direction": "...", "voice": "...", "shot": "s03"}], else
          every talking shot with a line and a "direction"
  sfx     film.json "cues": [{"id": "c01", "sound": "...", "duration": 2.0, "loop": false, "shot": "s04"}]
  song    the film: song/lyrics.txt and film.json song.style ({"genre", "voice", "sounds", "exclude"}, or one line)

--shots narrows any stage to the ids it names (shots, cast, places, lines, cues, or song). A target named there gets a
new attempt even when its last order is locked, sent or done; without --shots those are left alone.

--quality draft or final (final when it is not given) goes into a take's fields.quality (take, sung, talk, and the
repair of a take), and the order's note says which. Each connector reads it in its tool's own terms; the dry run
(si01.py make --dry-run) shows the size it asks for.

--size (still and sheet) large asks for the biggest picture the tool makes at the film's shape, so a crop of it stays
sharp: a width and height on the grid and within the pixels tools.json's limits give for the tool (and its route,
where they differ), or the largest resolution it lists (4K); WxH asks for that size, and a size the tool cannot make
is refused with its biggest one. A paste card shows it as a setting to choose in the app. A route whose connector
sets the size from the shape alone says so in the note. Every paste still and sheet also names its shape in the
prompt's own words after its framing ("Shape: a 16:9 landscape picture, wider than it is tall."): an app reads the
prompt and ignores a setting the card lists beside it.

--final-from DRAFT (take, sung or talk) writes the final of an approved draft take: DRAFT is the draft's order
(tk-s04-01; with several takes, the one picked for the shot), one of its takes (tk-s04-01-2) or a take file. Where
the draft's route can keep its motion, it does: a Seedance draft through your own ComfyUI (the Draft to Final node)
or Comfy Router (content draft_task) is finished from the draft's task id, which make kept with the take; a MiniMax
H3 draft is made again at 2K from the take's own video (mode regenerate), which kept the performance on her. Any
other route gets a new take at final quality from the draft's own prompt and pictures, and the line says so. The
final goes where its draft went, is one take, and waits for the person's yes like any order.

--design (voice only) writes the film's voice design instead of its lines: one order, vo-design-NN, in the builder's
voice-design form, from film.json voice.describe and a sample to speak (voice.sample, else the film's lines, or the
lines --shots names). It goes to a tool with a "voice-design" mode in tools.json (ElevenLabs v4 through ElevenLabs).
Its previews are picked with si01.py pick voice FILE. A new design is written once the last one is done or failed.

The tool and route come from tools.best() for the person's profile (have.json), with --tool and --route (paste, or
app, for a paste card). The prompt comes from the builder, si01.build(), in that tool's own form (builder.json's
models carry "tool"), filled with the film's words: the shot's scene, action, line and camera, the film's look and
style, the frame's shape, and a length from the shot rounded up to what the tool allows. The attachments: her sheets
for her shots, the sheets of the other people and the place a shot names, the picked still for a take, and the shot's
slice (song/slices/SHOT.wav, cut with the slice command when it is missing or no longer matches) for sung and talking
shots. Quantities are in the provider's own unit: images, seconds, characters, songs. The kit's word check reads every
prompt of hers, and what it flags goes into the order's note.

Other sheets on a still or a sheet: a still attaches the sheets of the other people ("cast") and the place ("place")
its shot names, and a sheet attaches those its own entry names in the same two fields. Her pictures stay first, Image 1
and on, each named in the prompt for what it shows; each other sheet follows as Image N with a line of its own. A form
that reads every attached picture as her (Seedream, Nano Banana) has those sentences rewritten for her own pictures
alone, so the prompt never contradicts what is attached. A form that names no picture at all leaves the other sheets
out, and the note says so.

A shot whose cast does not name her gets the builder's forms without her: nothing about her, and none of her sheets. A
sung or talking one says "the singer" or "the speaker" for the face that moves.

A take of a shot with a picked still starts on that still: the still is its first frame and nothing goes beside it,
no sheet of hers either (Seedance 2.5 and MiniMax H3 cannot mix a first frame with reference pictures, and Comfy
Router refuses the mix). A take of her shot with no still picked is made from her sheets instead, in the builder's
reference form with the mode "reference". A talking shot whose line in film.json "lines" has a picked voice file
("file") follows that file: its slice is cut from it (si01.py slice SHOT --from FILE), else from the song. Her sheets
come from the film's sheets/, else from the kit's sheets/ folder (beside $SI01_DATA's folder too, when that is set),
copied into the film.

Orders are written as drafts for the person's yes (si01.py lock orders:STAGE). An order that is locked, sent, done or
failed is never written over: the next attempt gets the next number. A paste order also gets a paste card (cards.py).
"""

from __future__ import annotations

import math
import os
import re
import shutil
import sys
import types
from pathlib import Path

from . import cards, film, media, profile, song, tools
from .out import Problem, arg, done, now, r3, read_json, read_text, write_json

PREFIX = {"sheet": "sh", "still": "st", "edit": "ed", "take": "tk", "sung": "sg", "talk": "tl", "voice": "vo",
          "sfx": "fx", "song": "sn"}
SHOT_KIND = {"take": "shot", "sung": "sung", "talk": "talk"}
BUILDER_KIND = {"take": "shot"}            # the builder calls the moving-shot kind "shot"
CHECK_KIND = {"still": "still", "take": "shot", "sung": "sung", "talk": "sung"}
FIXED = ("locked", "sent", "done", "failed")
PROMPTLESS = ("h3-max-lip-sync",)          # tools.json: one image and the audio, and no prompt
HER = "si01"
# The words of a form that read every attached picture as her (Seedream: the place from words alone; Nano Banana: the
# same woman in every picture). With other sheets attached, _scope rewrites each sentence that holds one of them for
# her own pictures alone.
ONLY_WORDS, SAME_WOMAN = ("take nothing from the attached pictures but her", "the same woman in every one of them")
ONLY_HER = (ONLY_WORDS, SAME_WOMAN)
QUALITY = ("draft", "final")               # --quality: a take's fields.quality; final when it is not given
VIDEO_STAGES = ("take", "sung", "talk")    # the stages that make takes (and edit, when it repairs a take)
DESIGN = "design"                          # the target of a voice design order: vo-design-01
DESIGN_SAMPLE = 1000                       # ElevenLabs voice design speaks a sample of 100 to 1000 characters
ORDER_WORD = {"sheet": "sheet", "still": "still", "edit": "repair", "take": "take", "sung": "sung take",
              "talk": "talking take", "voice": "voice line", "sfx": "sound effect", "song": "song"}
UNITS = {"image": ("image", "images"), "second": ("second", "seconds"), "character": ("character", "characters"),
         "song": ("song", "songs")}


# ------------------------------------------------------------------ the builder (si01.py beside this package)

def _si01():
    try:
        import si01  # noqa: PLC0415 - the scripts folder holds si01.py beside si01kit
    except ImportError:
        scripts = str(Path(__file__).resolve().parents[1])
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import si01  # noqa: PLC0415
    return si01


def _builder() -> dict:
    try:
        return _si01().load("builder")
    except SystemExit as exc:  # si01.load stops when the kit's data folder is missing
        text = str(exc.code or exc).replace("si01: ", "", 1)
        raise Problem(f"{text[:1].upper()}{text[1:]}. Install the kit again.")


def _model(kind_id: str, model_id: str) -> dict:
    kind = _builder()["kinds"][kind_id]
    return next((m for m in kind["models"] if m["id"] == model_id), kind["models"][0])


def _tool_kind(tool_id) -> str:
    """What a builder form's own tool makes (image, video and so on), or "" for a general form."""
    try:
        return str(tools.tool(tool_id).get("kind") or "") if tool_id else ""
    except Problem:
        return ""


def _uses(model: dict) -> set:
    """The fields a form's lines name, such as scene and action."""
    return set(re.findall(r"\{(\w+)\}", "\n".join(model.get("lines") or [])))


def _check(prompt: str, stage: str) -> list:
    kind = CHECK_KIND.get(stage)
    if not kind or not prompt.strip():
        return []
    return [f["message"] for f in _si01().check(prompt, kind) if f.get("level") == "fix"]


# ------------------------------------------------------------------ small helpers

def _clean(value) -> str:
    return " ".join(str(value or "").split())


def _names(raw) -> list:
    if isinstance(raw, (list, tuple)):
        raw = ",".join(str(x) for x in raw)
    return [x.strip() for x in re.split(r"[,\s]+", str(raw or "")) if x.strip()]


def _key(ident, fallback: str) -> str:
    """A target id as it appears inside an order id: letters and digits only."""
    return re.sub(r"[^a-z0-9]+", "", str(ident or "").lower()) or fallback


def _stage(raw: str) -> str:
    name = (raw or "").strip().lower()
    name = "take" if name == "shot" else name
    if name == "map":
        raise Problem("The song map is made with si01.py map, not with an order.")
    if name == "watch":
        raise Problem("Watching takes is not an order: check each take with si01.py check FILE.")
    if name not in PREFIX:
        raise Problem(f"There is no stage {raw!r} to order. Order one of: {', '.join(PREFIX)}.")
    return name


def _option(kind: dict, name: str, value) -> str:
    opts = (kind.get("choices") or {}).get(name) or []
    value = _clean(value).lower()
    return value if value and any(o["id"] == value for o in opts) else ""


def _picked(folder: Path, entry: dict, slot: str) -> str:
    f = str(entry.get(slot) or "")
    return f if f and (folder / f).exists() else ""


def _sheet_of(folder: Path, entry: dict) -> str:
    for f in entry.get("sheets") or []:
        if f and (folder / f).exists():
            return f
    return ""


def _tool_words(t: dict) -> str:
    """A tool in words with the id --tool takes: Seedream 5.0 Pro (--tool seedream-5-pro)."""
    return cards.named({"id": t.get("id") or t.get("tool") or "", "name": t.get("name") or ""})


def _route_words(route: str) -> str:
    """A route's name for the middle of a sentence: Comfy Router, your own ComfyUI, a web app, by paste."""
    name = (tools.load()["route_info"].get("app" if route == "paste" else route) or {}).get("name") or route
    return name[0].lower() + name[1:] if name.startswith(("Your ", "A ")) else name


def _via(choice: dict) -> str:
    """A choice in words: Seedream 5.0 Pro (--tool seedream-5-pro) through Comfy Router, GPT Image 2.5
    (--tool gpt-image-2.5) by paste in ChatGPT."""
    route = choice["route"]
    tool = _tool_words(choice)
    if route == "paste":
        app = choice.get("app") or {}
        return f"{tool} by paste in {app.get('name') or choice['model']}"
    if route == "agent":
        conn = choice.get("connector") or {}
        return f"{tool} through {conn.get('name') or choice['model']}, called by your agent"
    return f"{tool} through {_route_words(route)}"


def _amount(qty, unit: str, several: bool) -> str:
    one, many = UNITS.get(unit, (unit, unit + "s"))
    if qty is None:
        return f"The tool decides how many {many} {'they make' if several else 'it makes'}."
    return f"{'Together they ask for' if several else 'It asks for'} {qty:g} {one if float(qty) == 1 else many}."


# ------------------------------------------------------------------ targets

def _shot_targets(stage: str, data: dict, folder: Path, names: list) -> list:
    shots = data.get("shots") or []
    if not shots:
        raise Problem("The board is empty. Make the slots with: si01.py plan")
    by_id = {s.get("id"): s for s in shots}
    if stage == "edit" and not names:
        raise Problem("Name the shot to repair: si01.py order edit --shots s03 (write what to change in its "
                      "\"change\" field in film.json first).")
    if names:
        unknown = [n for n in names if n not in by_id]
        if unknown:
            raise Problem(f"No shot {', '.join(unknown)} in this film. Shots: "
                          + ", ".join(s.get("id", "") for s in shots[:30]))
        chosen = [by_id[n] for n in names]
        if stage in SHOT_KIND:
            wrong = [s for s in chosen if s.get("kind") != SHOT_KIND[stage]]
            if wrong:
                s = wrong[0]
                need = {"shot": "take", "sung": "sung", "talk": "talk"}.get(s.get("kind"), "")
                raise Problem(f"{s['id']} is of kind {s.get('kind') or 'not set'}, not {SHOT_KIND[stage]}. Set its kind "
                              f"to {SHOT_KIND[stage]} in film.json first"
                              + (f", or order it as: si01.py order {need} --shots {s['id']}" if need else "") + ".")
        return [{"target": _key(s["id"], s["id"]), "shot": s["id"], "entry": s} for s in chosen]
    which = {"still": "shot", "take": "moving shot", "sung": "sung shot", "talk": "talking shot"}[stage]
    if stage == "still":
        want = [s for s in shots if not _picked(folder, s, "still")]
    else:
        want = [s for s in shots if s.get("kind") == SHOT_KIND[stage] and not _picked(folder, s, "take")]
        if not [s for s in shots if s.get("kind") == SHOT_KIND[stage]]:
            raise Problem(f"No shot on the board is of kind {SHOT_KIND[stage]}. Set the kind of each {which} to "
                          f"{SHOT_KIND[stage]} in film.json first.")
    if not want:
        slot = "still" if stage == "still" else "take"
        raise Problem(f"Every {which} has a {slot} picked. For a new attempt, name the shots: "
                      f"si01.py order {stage} --shots s01,s02 --film {arg(folder)}")
    return [{"target": _key(s["id"], s["id"]), "shot": s["id"], "entry": s} for s in want]


def _targets(stage: str, data: dict, folder: Path, names: list) -> list:
    if stage in ("still", "take", "sung", "talk", "edit"):
        return _shot_targets(stage, data, folder, names)
    if stage == "sheet":
        rows = [dict(c, _subject="person") for c in data.get("cast") or [] if c.get("id") != HER] + \
               [dict(p, _subject="place") for p in data.get("places") or []]
        if names:
            if HER in names:
                raise Problem("SI-01's sheets come with the kit (si01.py sheets): never make new sheets of her.")
            by_id = {r.get("id"): r for r in rows}
            unknown = [n for n in names if n not in by_id]
            if unknown:
                raise Problem(f"No person or place {', '.join(unknown)} in film.json. Its cast and places: "
                              + (", ".join(str(r.get("id")) for r in rows) or "none besides SI-01"))
            rows = [by_id[n] for n in names]
        else:
            if not rows:
                raise Problem("The film names nobody and no place besides SI-01, whose sheets come with the kit. Add "
                              "people to \"cast\" and places to \"places\" in film.json, each with a description.")
            rows = [r for r in rows if not _sheet_of(folder, r)]
            if not rows:
                raise Problem("Every person and place in the film has a sheet. For a new attempt, name them: "
                              f"si01.py order sheet --shots ID --film {arg(folder)}")
        return [{"target": _key(r.get("id"), f"x{i:02d}"), "shot": "", "entry": r} for i, r in enumerate(rows, 1)]
    if stage == "voice":
        lines = [x for x in data.get("lines") or [] if isinstance(x, dict)]
        if lines:
            rows = [{"target": _key(x.get("id"), f"l{i:02d}"), "shot": str(x.get("shot") or ""), "entry": x}
                    for i, x in enumerate(lines, 1)]
        else:
            rows = [{"target": _key(s["id"], s["id"]), "shot": s["id"], "entry": s} for s in data.get("shots") or []
                    if s.get("kind") == "talk" and _clean(s.get("line"))]
        if not rows:
            raise Problem("The film has no voice lines: list them in film.json as \"lines\" (each with an id, the line, "
                          "a direction and the voice), or give a talking shot its line.")
        return _narrow(rows, names, "voice line")
    if stage == "sfx":
        cues = [x for x in data.get("cues") or [] if isinstance(x, dict)]
        if not cues:
            raise Problem("The film has no sound effect cues: list them in film.json as \"cues\", each with an id, the "
                          "sound and its length in seconds, such as {\"id\": \"c01\", \"sound\": \"...\", \"duration\": 2}.")
        rows = [{"target": _key(x.get("id"), f"c{i:02d}"), "shot": str(x.get("shot") or ""), "entry": x}
                for i, x in enumerate(cues, 1)]
        return _narrow(rows, names, "cue")
    # song
    if names and names != ["song"]:
        raise Problem("A song order is for the whole film: name it --shots song, or leave --shots out.")
    return [{"target": "song", "shot": "", "entry": data.get("song") or {}}]


def _narrow(rows: list, names: list, what: str) -> list:
    if not names:
        return rows
    by_id = {}
    for r in rows:
        by_id[r["target"]] = r
        by_id[str(r["entry"].get("id") or r["target"])] = r
    unknown = [n for n in names if n not in by_id and _key(n, n) not in by_id]
    if unknown:
        raise Problem(f"No {what} {', '.join(unknown)} in this film. They are: " + ", ".join(r["target"] for r in rows))
    out = []
    for n in names:
        r = by_id.get(n) or by_id[_key(n, n)]
        if r not in out:
            out.append(r)
    return out


# ------------------------------------------------------------------ attempts

def _attempts(folder: Path, prefix: str, target: str) -> list:
    rx = re.compile(rf"^{re.escape(prefix)}-{re.escape(target)}-(\d+)$")
    out = []
    for p in (folder / "orders").glob(f"{prefix}-{target}-*.json"):
        m = rx.match(p.stem)
        if not m:
            continue
        try:
            order = read_json(p)
        except Problem:
            order = {"id": p.stem, "status": "failed"}  # a broken file is never written over
        out.append((int(m.group(1)), p.stem, order if isinstance(order, dict) else {"id": p.stem, "status": "failed"}))
    return sorted(out, key=lambda x: x[0])


def _attempt(folder: Path, prefix: str, target: str, named: bool) -> tuple:
    """(order id, the draft it rewrites or None, why it is left alone or "")."""
    have = _attempts(folder, prefix, target)
    if not have:
        return f"{prefix}-{target}-01", None, ""
    n, stem, last = have[-1]
    status = last.get("status") or "draft"
    if status not in FIXED:
        return stem, last, ""
    if not named and status in ("locked", "sent"):
        return "", None, f"{stem} is {status} already ({'make collects it' if status == 'sent' else 'make sends it'})"
    if not named and status == "done":
        picked = prefix in (PREFIX[s] for s in ("still", "take", "sung", "talk", "edit"))
        return "", None, f"{stem} is done" + (" and its results wait for a pick" if picked else " already")
    return f"{prefix}-{target}-{n + 1:02d}", None, ""


# ------------------------------------------------------------------ lengths, sheets and slices

def _length(seconds: float, t: dict, stage: str, what: str, notes: list):
    """The length to ask for: the span rounded up to what the tool allows (whole seconds; tenths for effects). Two
    lengths in tools.json are a range, unless durations_listed says they are the only two it makes (Luma Ray: 5 s or
    10 s), so the order holds the length that is sent and the yes covers it."""
    want = math.ceil(seconds * 10 - 1e-6) / 10 if stage == "sfx" else math.ceil(seconds - 1e-6)
    limits = t.get("limits") or {}
    lim = [float(x) for x in (limits.get("durations") or []) if isinstance(x, (int, float))]
    if not lim:
        got = want
    elif len(lim) == 2 and not limits.get("durations_listed"):
        lo, hi = sorted(lim)
        got = min(max(want, lo), hi)
        if want < lo and stage in ("sung", "talk"):
            notes.append(f"{what} gives {seconds:.2f} s of sound, and {_tool_words(t)} needs at least {lo:g} s: "
                         "lengthen the shot, or the take will run past its sound.")
    else:
        lim.sort()
        got = next((d for d in lim if d >= want), lim[-1])
    if got + 1e-6 < seconds:
        notes.append(f"{what} runs {seconds:.2f} s, and {_tool_words(t)} makes at most {got:g} s: this order asks "
                     f"for {got:g} s, so the shot needs a second take or a shorter span.")
    got = round(got, 1)
    return int(got) if float(got).is_integer() else got


def _kit_sheet_dirs() -> list:
    """The folders that hold her sheets: the kit's sheets/ beside its scripts, and sheets/ beside the folder
    $SI01_DATA names when that is set (the source tree has no sheets of its own; its tests point at a built kit)."""
    dirs = []
    try:
        dirs.append(Path(_si01().SHEETS))
    except AttributeError:
        pass
    data = (os.environ.get("SI01_DATA") or "").strip()
    if data:
        dirs.append(Path(data).expanduser().parent / "sheets")
    return list(dict.fromkeys(dirs))


def _kit_sheet(folder: Path, stem: str) -> str:
    """Her sheet from the kit's own sheets, copied into the film's sheets/ when it is not there yet."""
    for kit in _kit_sheet_dirs():
        for ext in (".jpg", ".png", ".webp"):
            src = kit / f"{stem}{ext}"
            if src.is_file():
                dest = folder / "sheets" / src.name
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)
                return film.rel(folder, dest)
    return ""


def _her_sheets(folder: Path, data: dict, wanted: list, notes: list, fallback: bool = False) -> list:
    """The sheets the builder names for her (style and look), as files in the film: [(name, rel path)]. With
    fallback, her first sheet in film.json stands in when the builder names none."""
    if not wanted and not fallback:
        return []
    her = next((c for c in data.get("cast") or [] if c.get("id") == HER), {})
    files = [f for f in her.get("sheets") or [] if f and (folder / f).exists()]
    by_stem = {Path(f).stem.lower(): f for f in files}
    out = []
    for w in wanted:
        stem = Path(str(w.get("url") or w.get("file") or "")).stem.lower()
        rel = by_stem.get(stem) or _kit_sheet(folder, stem)
        if rel and rel not in [r for _, r in out]:
            out.append((w.get("name") or stem, rel))
        elif not rel:
            notes.append(f"Her sheet {stem} is not in the film's sheets/ folder: copy it there (si01.py sheets lists "
                         "her sheets) and order again, or attach it by hand.")
    if not out and files:
        out.append(("her sheet", files[0]))
    return out


def _name_hers(prompt: str, wanted: list, hers: list) -> str:
    """The prompt's lines on her pictures (Image 1: ...), for the pictures that really go with it. The builder names
    the ones it asks for; a film whose sheets/ folder and kit lack one of them sends fewer, or its own sheet."""
    said = _si01().pictures(wanted) if wanted else ""
    if not said or said not in prompt or [w.get("name") for w in wanted] == [name for name, _ in hers]:
        return prompt
    uses = {w.get("name"): w["use"] for w in wanted}
    now_ = _si01().pictures([{"use": uses.get(name, "SI-01: draw her face, hair, cap and clothes exactly as in it.")}
                             for name, _ in hers])
    return prompt.replace(said, now_)


def _same_file(folder: Path, a, b) -> bool:
    """True when two paths (relative to the film, or absolute) name the same file."""
    if not a or not b:
        return False
    try:
        return (folder / str(a)).resolve() == (folder / str(b)).resolve()
    except OSError:
        return False


def _spoken(folder: Path, data: dict, sid: str, notes: list) -> tuple:
    """(the film.json line spoken in this shot, its picked voice file relative to the film, or "")."""
    rows = [x for x in data.get("lines") or [] if isinstance(x, dict) and str(x.get("shot") or "") == sid]
    filed = [x for x in rows if _clean(x.get("file"))]
    if not filed:
        if rows:
            lid = rows[0].get("id") or "its line"
            notes.append(f"{lid} has no voice take picked yet, so the slice of {sid} is cut from the song. Pick one "
                         f"(si01.py pick {lid} FILE) and order this take again to follow the line.")
        return (rows[0] if rows else {}), ""
    line = filed[0]
    rel = _clean(line["file"])
    if len(filed) > 1:
        notes.append(f"{sid} is the shot of {len(filed)} lines with a voice file: its slice follows the first, "
                     f"{line.get('id') or rel}.")
    if not (folder / rel).is_file():
        lid = line.get("id") or "its line"
        raise Problem(f"its line {lid} names the voice file {rel}, which is not in the film folder: pick the line's "
                      f"voice take again (si01.py pick {lid} FILE)")
    return line, film.rel(folder, folder / rel)


def _slice(folder: Path, data: dict, shot: dict, notes: list, source: str = "") -> dict:
    """The shot's slice record, cut again with song.cmd_slice when it is missing or no longer matches the shot. With
    source (a voice line's file, relative to the film), the slice is cut from that file: slice SHOT --from FILE."""
    sid = shot["id"]
    fps = film.frame_rate(data)
    duration = float((data.get("song") or {}).get("duration") or 0.0)
    wav = folder / "song" / "slices" / f"{sid}.wav"
    side = wav.with_suffix(".json")
    rec = read_json(side, default={}) if side.exists() else {}
    start, end = float(shot.get("start") or 0.0), float(shot.get("end") or 0.0)
    want0 = max(0.0, start - song.HANDLE)
    want1 = min(end + song.HANDLE, duration) if duration else end + song.HANDLE
    fresh = (wav.exists() and rec.get("shot") == sid and abs(float(rec.get("start", -9)) - want0) <= 1.0 / fps + 1e-6
             and abs(float(rec.get("end", -9)) - want1) <= 1.0 / fps + 1e-6)
    if source:
        # cut from the line's file, and after it was last written (a take saved again under the same name is new)
        fresh = fresh and _same_file(folder, rec.get("from"), source) and \
            wav.stat().st_mtime >= (folder / source).stat().st_mtime
    else:
        # cut from the song or one of its stems, not from a voice file an earlier order followed
        fresh = fresh and str(rec.get("from") or "").startswith("song/")
    if not fresh:
        rec = song.cmd_slice(types.SimpleNamespace(film=str(folder), shot=sid, stem="vocals", source=source))["result"]
        notes.append(f"Cut the slice {rec['file']} for {sid} "
                     + (f"from {source}." if source else f"({rec['start']:.3f} to {rec['end']:.3f} s of the song)."))
    if source:
        if not _same_file(folder, rec.get("from"), source):
            notes.append(f"The slice of {sid} should follow its line's voice file {source} (si01.py slice {sid} --from "
                         f"{source}), and the slice command cut it from {rec.get('from') or 'the song'} instead: cut it "
                         "from the line's file before the lock.")
    elif "vocal" not in str(rec.get("from", "")) and "stems" not in str(rec.get("from", "")):
        notes.append(f"The slice of {sid} is from the full mix: a lip-sync model follows a clean vocal better (save the "
                     "vocal stem as song/stems/vocals.wav and order again).")
    return rec


# ------------------------------------------------------------------ one order

def _edit_source(folder: Path, shot: dict) -> tuple:
    take = _picked(folder, shot, "take") if shot.get("kind") in film.TAKE_KINDS else ""
    if take:
        return take, "take"
    still = _picked(folder, shot, "still")
    return (still, "still") if still else ("", "")


def _base(kind_id: str, form: str, data: dict, notes: list) -> dict:
    b = _builder()
    spec = {"kind": kind_id, "model": form}
    look = data.get("look") or {}
    style = _clean(look.get("style"))
    if style:
        if any(s["id"] == style for s in b.get("styles") or []):
            spec["style"] = style
        else:
            notes.append(f"The builder has no style {style!r}, so the prompt is written in {b['styles'][0]['name']}.")
    outfit = _clean(look.get("outfit"))
    if outfit:
        if any(x["id"] == outfit for x in b.get("looks") or []):
            spec["look"] = outfit
        elif not look.get("wardrobe"):
            notes.append(f"The builder has no outfit {outfit!r}: describe it in film.json look.wardrobe, or the prompt "
                         f"dresses her in {b['looks'][0]['name']}.")
    if _clean(look.get("wardrobe")):
        spec["wardrobe"] = _clean(look["wardrobe"])
    return spec


# What tells a model to copy her uniform from her pictures, and its words for a shot where she wears something else
OUT_OF_UNIFORM = (
    ("the same face, hair, proportions, cap and uniform)",
     "the same face, hair, proportions and cap; in this shot she is out of uniform and wears only the clothes described "
     "here)"),
    (", cap, uniform and chrome body", ", cap and chrome body"),
    # the take locks (her file's lock and lock_sheet lines): the outfit the shot names, and the chrome still shows
    ("her navy double-breasted uniform keeps its cut, its sleeves ending above the elbow",
     "her outfit stays as described"),
)


def out_of_uniform(prompt: str) -> str:
    """A shot with its own outfit (its wardrobe field): the lines that copy her uniform from her pictures copy only her
    face, hair, cap and chrome, so the outfit the shot names is the one drawn."""
    for old, new in OUT_OF_UNIFORM:
        prompt = prompt.replace(old, new)
    return prompt


def _images(a: int, b: int) -> str:
    """Image 2, Images 2 and 3, Images 2 to 4."""
    if b <= a:
        return f"Image {a}"
    return f"Images {a} and {b}" if b == a + 1 else f"Images {a} to {b}"


def _and(words: list) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _scope(prompt: str, k: int, people: list, place_n: int):
    """The prompt with every sentence that reads all the attached pictures as her rewritten for her own, Image 1 to
    Image k, now that other sheets follow them: people are the other people and objects attached, place_n the
    place's image number (0 for none). None when such a sentence is not one this knows how to rewrite."""
    out = []
    for para in prompt.split("\n\n"):
        sentences = re.split(r"(?<=[.!?])\s+", para)
        kept, changed = [], False
        for s in sentences:
            low = s.lower()
            if ONLY_WORDS in low:  # "Draw the place from these words and take nothing ... but her."
                changed = True
                sheet = f" and from its sheet, {_images(place_n, place_n)}," if place_n else ""
                kept.append(f"Draw the place from these words{sheet} and take nothing {'else ' if place_n else ''}from "
                            f"the attached pictures but {_and(['her'] + people)}.")
            elif SAME_WOMAN in low:  # "The attached pictures show SI-01, the same woman in every one of them: ..."
                changed = True
                lead = "Image 1 shows SI-01" if k == 1 else f"{_images(1, k)} show SI-01, the same woman in each"
                new = re.sub(r"the attached pictures show SI-01, the same woman in every one of them", lead, s,
                             flags=re.I)
                if k == 1:
                    new = new.replace("from them exactly", "from it exactly").replace("not their ", "not its ")
                if SAME_WOMAN in new.lower() or "attached pictures" in new.lower():
                    return None
                kept.append(new)
            else:
                kept.append(s)
        out.append(" ".join(kept) if changed else para)
    return "\n\n".join(p for p in out if p.strip())


def _insert_refs(prompt: str, lines: list) -> str:
    """Name each further picture right after the paragraph that names her Image 1 (at the top when none does)."""
    paras = prompt.split("\n\n")
    at = next((i + 1 for i, p in enumerate(paras) if re.search(r"\bimages? 1\b", p, re.I)), 0)
    return "\n\n".join(paras[:at] + lines + paras[at:])


def _route_model(tool: dict, choice: dict, mode: str) -> str:
    """The route's own name for the tool in this mode (a ComfyUI node class differs by mode), else the choice's."""
    if mode == (choice.get("mode") or "") or choice["route"] in ("paste", "agent"):
        return choice["model"]
    route = choice["route"]
    return str(((tool.get("modes") or {}).get(mode) or {}).get(route) or (tool.get("routes") or {}).get(route)
               or choice["model"])


def _take_mode(tool: dict, choice: dict, entry: dict, folder: Path) -> tuple:
    """(mode, form) of a take: a picked still makes it a first-frame take in the tool's own form; a shot of hers
    with no still is made from her sheets, in the builder's reference form with the mode "reference"."""
    if _picked(folder, entry, "still"):
        mode = choice.get("mode") or ""
        if mode == "reference":  # a still is the first frame, never one reference among others
            mode = "first-frame" if "first-frame" in (tool.get("modes") or {}) else ""
        return mode, choice.get("form") or ""
    sid = entry.get("id", "")
    if HER not in (entry.get("cast") or []):
        raise Problem(f"it has no still picked yet: order one (si01.py order still --shots {sid}) and pick it")
    forms = [m["id"] for m in _builder()["kinds"][BUILDER_KIND["take"]]["models"]]
    if "reference" not in forms:
        raise Problem(f"it has no still picked yet, and the builder has no form for a take from her sheets: order a "
                      f"still (si01.py order still --shots {sid}) and pick it")
    return "reference", "reference"


def _other_sheets(stage: str, t: dict, data: dict, folder: Path, tool: dict, model: dict, prompt: str, attach: list,
                  limit, notes: list) -> str:
    """Attach the sheets of the other people ("cast") and the place ("place") that a still's shot, or a sheet's own
    entry, names: each as Image N after hers (or after the sheet's own picture), with a line in the prompt that names
    it. A form that reads every attached picture as her gets those sentences rewritten for her own pictures alone.
    Returns the prompt; attach and notes are added to."""
    entry = t["entry"]
    own = str(entry.get("id") or "")
    who = t["shot"] if stage == "still" else f"{_clean(entry.get('name')) or own}'s entry"
    extra, lacking = [], []  # extra: (attachment, the line that names it, a person's or object's name; None: the place)
    others = HER in _names(entry.get("cast"))  # somebody is named in the prompt before this one: "also in this shot"
    for cid in _names(entry.get("cast")):
        if cid == HER:
            if stage == "sheet":
                notes.append(f"{who} names SI-01 in its cast: her sheets go only on stills and takes of her, never on "
                             "another sheet, so none of hers is attached.")
            continue
        if cid == own:
            continue
        person = next((c for c in data.get("cast") or [] if c.get("id") == cid), None)
        if person is None:
            notes.append(f"{who} names {cid} in its cast, and film.json has nobody with that id.")
            continue
        sheet = _sheet_of(folder, person)
        pname = _clean(person.get("name")) or cid
        if not sheet:
            lacking.append(pname)
            continue
        thing = _clean(person.get("subject")).lower() == "object"
        design = "its design" if thing else f"{pname}'s design"
        also = (f", {'which' if thing else 'who'} is {'also ' if others else ''}in this shot"
                if stage == "still" else "")
        others = True
        extra.append(({"name": f"the sheet of {pname}", "file": sheet, "role": "reference"},
                      f"the sheet of {pname}{also}: take only {design} from it.", pname))
    pid = _clean(entry.get("place"))
    place = next((p for p in data.get("places") or [] if pid and p.get("id") == pid and pid != own), None)
    if pid and place is None and pid != own:
        notes.append(f"{who} names the place {pid}, and film.json has no place with that id.")
    if place is not None:
        sheet = _sheet_of(folder, place)
        plname = _clean(place.get("name")) or place["id"]
        if sheet:
            extra.append(({"name": f"the place: {plname}", "file": sheet, "role": "reference"},
                          f"the place, {plname}: take its layout, materials and light from it, not its people.", None))
        else:
            lacking.append(plname)
    if lacking:
        notes.append(f"{', '.join(lacking)} {'has' if len(lacking) == 1 else 'have'} no sheet yet: "
                     "si01.py order sheet makes one.")
    if not extra:
        return prompt
    names = ", ".join(a["name"] for a, _, _ in extra)
    low = prompt.lower()
    k = len([a for a in attach if a["role"] == "reference"])  # her sheets on a still; the sheet's own picture
    # a sheet's forms name their pictures (Image 1: ...); a still's form does when it names her Image 1, or reads
    # every picture as her. A still form with attach false takes no picture of hers (words only).
    # a still she is not in names its pictures from Image 1, with no sheet of hers before them
    alone = stage == "still" and HER not in _names(entry.get("cast"))
    names_pictures = stage == "sheet" or alone or (model.get("attach") is not False
                                                   and ("image 1" in low or any(p in low for p in ONLY_HER)))
    if not names_pictures:
        notes.append(f"Not attached: {names}. {_tool_words(tool)}'s form here names no picture one by one, so describe "
                     "them in the scene, or order the still with a tool whose form names each picture.")
        return prompt
    if stage == "still" and k == 0 and not alone:
        notes.append(f"Not attached: {names}. Her sheet goes first, as Image 1, and none of hers is attached to this "
                     "still, so the other sheets cannot follow it.")
        return prompt
    start = k + 1
    room = len(extra) if limit is None else max(0, limit - k)
    if room < len(extra):
        notes.append(f"{_tool_words(tool)} takes {limit} picture{'s' if limit != 1 else ''} at most, so "
                     + ", ".join(a["name"] for a, _, _ in extra[room:]) + " stayed out.")
    kept = extra[:room]
    if not kept:
        return prompt
    lines = []
    if any(p in low for p in ONLY_HER):  # its own words name her pictures: rewritten for Image 1 to Image k
        place_n = next((n for n, (_, _, w) in enumerate(kept, start) if w is None), 0)
        scoped = _scope(prompt, k, [w for _, _, w in kept if w is not None], place_n)
        if scoped is None:
            notes.append(f"Not attached: {names}. {_tool_words(tool)}'s form reads every attached picture as her, in "
                         "words the kit cannot narrow to her own pictures, so attach the other sheets by hand and name "
                         "each one in the prompt if the shot needs them.")
            return prompt
        prompt = scoped
    for n, (a, sentence, _) in enumerate(kept, start):
        attach.append(dict(a, name=f"Image {n}: {a['name']}"))
        lines.append(f"Image {n}: {sentence}")
    return _insert_refs(prompt, lines)


def _quality_note(stage: str, target: str, quality: str, route: str = "", oid: str = "") -> str:
    """What the order's note says about its quality: which it is, and how to order the other."""
    other = "final" if quality == "draft" else "draft"
    again = f"si01.py order {stage} --shots {target} --quality {other}"
    shown = "Its card says which setting to choose in the app." if route == "paste" else \
        "The dry run (si01.py make --dry-run) shows the size it asks for."
    if quality == "draft":
        return (f"Quality: draft (--quality draft), for judging the shot before its final, at the tool's draft size "
                f"where it has one. {shown} Its final, once the person likes a take: si01.py order {stage} "
                f"--final-from {oid or 'THIS-ORDER'}, which keeps the draft's motion where the route can (Seedance "
                f"through your own ComfyUI or Comfy Router, MiniMax H3 made again at 2K) and otherwise writes a new "
                f"take and says so. A new take at final quality from the start: {again}")
    return f"Quality: final (--quality final). For a draft first: {again}. {shown}"


# ------------------------------------------------------------------ a picture's size and shape

SIZE_STAGES = ("still", "sheet")
SIZE_ROUTES = ("router", "comfyui", "openai", "byteplus")         # their connectors send fields.size as it is
# theirs send fields.resolution (Replicate's and OpenRouter's for a picture)
RESOLUTION_ROUTES = ("router", "comfyui", "fal", "gemini", "xai", "replicate", "openrouter")
LARGE = ("large", "largest", "biggest", "max")
# The biggest picture a still tool makes, from the sizes in tools.json's limits: every side a multiple of the grid,
# at most so many pixels and the longest side at most so long, with a route's own most pixels where it differs. A
# tool whose limits list resolutions (1K, 2K, 4K) is asked for the last of them instead.
LARGEST = {
    "gpt-image-2.6": {"grid": 16, "pixels": 8_300_000, "long": 3840},
    "gpt-image-2.5": {"grid": 16, "pixels": 2560 * 1440, "long": 2560,
                      "why": "above 2560x1440 is experimental on GPT Image 2.5"},
    "seedream-5-pro": {"grid": 16, "pixels": 4_620_000, "long": 4096, "routes": {"router": 4_194_304}},
    "seedream-5.5": {"grid": 16, "pixels": 8_294_400, "long": 4096, "routes": {"router": 4_624_220}},
    "ideogram-4.6": {"grid": 32, "pixels": 4096 * 4096, "long": 4096},
}


def parse_size(raw) -> object:
    """--size as given: "" (not given), "large", or (width, height)."""
    text = str(raw or "").strip().lower().replace("×", "x").replace("*", "x")
    if not text:
        return ""
    if text in LARGE:
        return "large"
    m = re.fullmatch(r"(\d{2,5})\s*x\s*(\d{2,5})", text)
    if not m:
        raise Problem(f"--size is large (the biggest picture the tool makes, so crops of it stay sharp) or a width "
                      f"and height such as 3840x2160, not {raw!r}.")
    w, h = int(m.group(1)), int(m.group(2))
    if min(w, h) < 256 or max(w, h) > 8192:
        raise Problem(f"--size {w}x{h} is outside what a still tool makes: give each side from 256 to 8192 pixels, "
                      "or --size large.")
    return w, h


def _ratio(aspect) -> float | None:
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:x/]\s*(\d+(?:\.\d+)?)\s*", str(aspect or ""))
    if not m or not float(m.group(1)) or not float(m.group(2)):
        return None
    return float(m.group(1)) / float(m.group(2))


def shape_words(aspect) -> str:
    """A frame's shape in words, for a prompt: a 16:9 landscape picture, wider than it is tall."""
    r = _ratio(aspect)
    if r is None:
        return ""
    if abs(r - 1) < 1e-6:
        return f"a square {aspect} picture, as wide as it is tall"
    if r > 1:
        return f"a {aspect} landscape picture, wider than it is tall"
    return f"a {aspect} portrait picture, taller than it is wide"


def _shape_line(prompt: str, aspect: str, framing: str) -> str:
    """The prompt with the picture's shape said in words after its framing line, else before its style line: an app
    reads the prompt and ignores a setting the card lists beside it."""
    words = shape_words(aspect)
    if not words or not prompt.strip() or "--ar " in prompt or "\nShape: " in f"\n{prompt}":
        return prompt
    paras = prompt.split("\n\n")
    at = next((i + 1 for i, p in enumerate(paras) if framing and p.startswith(framing)), None)
    if at is None:
        at = next((i for i, p in enumerate(paras) if p.startswith("Style:")), len(paras))
    paras.insert(at, f"Shape: {words}.")
    return "\n\n".join(paras)


def largest_wh(ratio: float, grid: int, pixels: int, long: int) -> tuple | None:
    """The biggest width and height on the grid within the pixels and the long side, at the ratio give or take 1%."""
    best = None
    for h in range(grid, long + 1, grid):
        w = int(round(h * ratio / grid)) * grid
        if w < grid or w > long or w * h > pixels or abs(w / h - ratio) / ratio > 0.01:
            continue
        if best is None or w * h > best[0] * best[1]:
            best = (w, h)
    return best


def _size_fields(tool: dict, route: str, aspect: str, asked) -> tuple:
    """What asks the tool for the picture size --size names: (fields, info for the card, a sentence for the note)."""
    name = _tool_words(tool)
    flag = "large" if asked == "large" else f"{asked[0]}x{asked[1]}"
    if route == "paste":
        want = "the largest size it offers" if asked == "large" else flag
        return {}, {"size": want}, (f"Size (--size {flag}): choose {want} in the app when it has a size setting. The "
                                    "cut frames and crops the picture, so a bigger one stays sharp.")
    if route == "agent":
        return {}, {}, f"Size (--size {flag}): the kit cannot ask {name} through your agent for a size, so it makes " \
                       "its usual one."
    via = f" through {_route_words(route)}"
    resolutions = [str(r) for r in (tool.get("limits") or {}).get("resolutions") or []]
    rule = LARGEST.get(str(tool.get("id") or ""))
    if resolutions and rule is None:  # a tool that is asked for a resolution by name
        if asked != "large":
            raise Problem(f"{name} takes a resolution ({_and(resolutions)}), not a width and height: --size large asks "
                          f"for its {resolutions[-1]}.")
        if route not in RESOLUTION_ROUTES:
            return {}, {}, f"Size (--size large): {name}{via} makes its usual size, as the kit sends it there."
        return {"resolution": resolutions[-1]}, {}, f"Size: {resolutions[-1]}, the largest {name} makes (--size large)."
    ratio = _ratio(aspect) or 16 / 9
    if rule is None:
        if asked == "large":
            return {}, {}, (f"Size (--size large): the kit does not know the biggest picture {name} makes, so it asks "
                            "for its usual size. Give one with --size WxH.")
        w, h = asked
    else:
        pixels = int((rule.get("routes") or {}).get(route, rule["pixels"]))
        best = largest_wh(ratio, rule["grid"], pixels, rule["long"])
        if asked == "large":
            if best is None:
                return {}, {}, f"Size (--size large): {name} has no size of the film's {aspect} shape the kit knows."
            w, h = best
        else:
            w, h = asked
            wrong = ([f"every side a multiple of {rule['grid']}"] if w % rule["grid"] or h % rule["grid"] else []) \
                + ([f"the long side at most {rule['long']}"] if max(w, h) > rule["long"] else []) \
                + ([f"at most {pixels / 1e6:.2f} megapixels"] if w * h > pixels else [])
            if wrong:
                biggest = f" Its biggest at {aspect} is {best[0]}x{best[1]}: --size large." if best else ""
                raise Problem(f"{name}{via} makes pictures with {_and(wrong)}, so {w}x{h} would be refused."
                              f"{biggest}")
    if route not in SIZE_ROUTES:
        return {}, {}, (f"Size (--size {flag}): {name}{via} sets its size from the frame's shape alone, so this "
                        "order asks for its usual size.")
    said = f"Size: {w}x{h}"
    if asked == "large" and rule is not None:
        said += f", the biggest {name} makes at {aspect}" + (f" ({rule['why']})" if rule.get("why") else "")
    said += f" (--size {flag})."
    if asked != "large" and abs(w / h - ratio) / ratio > 0.01:
        said += f" {w}x{h} is not the film's {aspect} shape, so the cut crops it to fill the frame."
    return {"size": f"{w}x{h}"}, {}, said


HER_WORDS = re.compile(r"\b(her|she|herself)\b|SI-01")


def _left_out(stage: str, sid: str, entry: dict, folder: Path) -> list:
    """What the note says of a shot whose cast leaves her out: that its scene names her all the same, and how a sung or
    talking prompt names the one whose mouth moves."""
    out = []
    if re.search(r"\bsi-?01\b", f"{_clean(entry.get('scene'))} {_clean(entry.get('action'))}", re.I):
        out.append(f"{sid}'s words name SI-01 and its cast does not, so the prompt leaves out her description and her "
                   f"sheets. If she is in it: si01.py shot {sid} cast={','.join([HER] + _names(entry.get('cast')))} "
                   f"--film {arg(folder)}, then order it again.")
    elif stage in ("sung", "talk"):
        who = "singer" if stage == "sung" else "speaker"
        out.append(f"{sid}'s cast does not name SI-01, so the prompt says \"the {who}\" for the face that moves. With "
                   "more than one face in the still, say in the shot's action which one it is.")
    return out


def _form_notes(notes: list, her: bool, route: str) -> list:
    """The builder form's notes that hold for this order: none about her sheet or her face on a shot she is not in,
    and no ComfyUI node setting on a route that is not the person's own ComfyUI."""
    out = []
    for n in notes:
        if not her and HER_WORDS.search(n):
            continue
        if route != "comfyui":
            n = " ".join(s for s in re.split(r"(?<=\.)\s+", n) if not s.startswith("On ComfyUI"))
        if n:
            out.append(n)
    return out


def _make(stage: str, t: dict, data: dict, folder: Path, choice: dict, count: int, oid: str,
          quality: str = "final", size="") -> dict:
    tool = tools.tool(choice["tool"])
    kind_id = BUILDER_KIND.get(stage, stage)
    kind = _builder()["kinds"][kind_id]
    entry = t["entry"]
    mode = choice.get("mode") or ""
    form = choice.get("form") or ""
    if stage == "take":
        mode, form = _take_mode(tool, choice, entry, folder)
    if t.get("design"):  # the film's voice from a description: the tool's voice-design mode and the builder's form
        mode, form = "voice-design", "voice-design"
    sheets_take = stage == "take" and mode == "reference"
    if not form and stage == "edit" and tool.get("kind") == "video":  # a take's repair on a tool with no form of its
        # own (Runway Aleph2): the kind's first form for a take ("In @Video1, ..."), never a still's ("Image 1: ...")
        form = next((m["id"] for m in kind["models"] if _tool_kind(m.get("tool")) == "video"), "")
    model = _model(kind_id, form or kind["models"][0]["id"])
    form = model["id"]
    uses = _uses(model)
    notes: list = []
    spec = _base(kind_id, form, data, notes)
    frame = data.get("frame") or {}
    fps = film.frame_rate({"frame": frame})
    aspect = str(frame.get("aspect") or "16:9")
    attach: list = []
    # fields: only settings every connector takes (aspect, duration, mode, loop, lyrics, voice), and size or resolution
    # only for a route whose connector sends it (--size); info: the rest
    fields: dict = {}
    info: dict = {}
    if mode:
        fields["mode"] = mode
    if choice["route"] == "paste":
        info["app"] = (choice.get("app") or {}).get("id") or choice["model"]
    elif choice["route"] == "agent":
        info["connector"] = (choice.get("connector") or {}).get("id") or ""
    spoken = ""
    her = False
    what = ""
    target = t["target"]

    def frame_fields(video: bool):
        fields["aspect"] = aspect
        if frame.get("width") and frame.get("height"):
            info["frame"] = f"{int(frame['width'])}x{int(frame['height'])}"
        if video:
            info["fps"] = int(fps) if float(fps).is_integer() else fps

    if stage in ("still", "take", "sung", "talk", "edit"):
        shot = entry
        sid = shot["id"]
        her = HER in (shot.get("cast") or [])
        info["her"] = her
        if stage in ("still", "take", "sung", "talk"):
            if not her:  # a shot she is not in: the prompt leaves her out, and none of her sheets go with it
                spec["her"] = "no"
            spec["scene"] = _clean(shot.get("scene"))
            if _clean(shot.get("wardrobe")):  # her outfit in this shot, in place of the film's
                spec["wardrobe"] = _clean(shot["wardrobe"])
        if stage == "still":
            what = f"the still for {sid}"
            spec["light"] = _clean(shot.get("light"))
            for name in ("framing", "katana"):
                if _option(kind, name, shot.get(name)):
                    spec[name] = _option(kind, name, shot.get(name))
            spec["acting"] = "singing" if shot.get("kind") == "sung" else "story"
            if aspect in (kind.get("aspects") or []):
                spec["aspect"] = aspect
            else:
                notes.append(f"The still forms offer no {aspect} frame, so the prompt asks for {kind['aspects'][0]}.")
            frame_fields(False)
        elif stage in ("take", "sung", "talk"):
            what = {"take": f"the take for {sid}", "sung": f"the sung take for {sid}",
                    "talk": f"the talking take for {sid}"}[stage]
            spec["action"] = _clean(shot.get("action"))
            spoken_line, voice_file = _spoken(folder, data, sid, notes) if stage == "talk" else ({}, "")
            if stage != "take":
                spec["line"] = _clean(shot.get("line")) or _clean(spoken_line.get("line"))
            camera = _option(kind, "camera", shot.get("camera"))
            if camera:
                spec["camera"] = camera
            elif _clean(shot.get("camera")):
                first = (kind.get("choices") or {}).get("camera", [{}])[0].get("id", "hold")
                notes.append(f"A {kind_id} prompt offers no camera {shot.get('camera')!r}, so it says {first}.")
            still = _picked(folder, shot, "still")
            if sheets_take:
                what += ", from her sheets"
                notes.append(f"{sid} has no still picked, so this take is made from her sheets (mode reference): its "
                             "first frame is the model's own. For a take that starts on a still, order a still "
                             f"(si01.py order still --shots {sid}), pick it and order the take again.")
            elif not still:
                raise Problem(f"it has no still picked yet: order one (si01.py order still --shots {sid}) and pick it")
            else:
                role = "reference" if mode == "reference" else "first_frame"
                attach.append({"name": "Image 1: the shot's picked still" if role == "reference" else
                               "the first frame, the shot's picked still", "file": still, "role": role})
            if stage == "take":
                # A form whose takes spring in over their first frames (Seedance from a still: 3) says so in its
                # "enter": the take is ordered that much longer, and pick sets the shot's enter to it.
                enter = int(shot.get("enter") or 0)
                skip = 0 if sheets_take else int(model.get("enter") or 0)
                if skip:
                    info["enter"] = skip
                seconds = float(shot.get("end") or 0) - float(shot.get("start") or 0) + max(enter, skip) / fps
            else:
                rec = _slice(folder, data, shot, notes, voice_file)
                if voice_file:
                    heard = (f"line {spoken_line['id']}" if spoken_line.get("id") else "its line") + f", {voice_file}"
                    name = f"Audio 1: the shot's slice of {heard}"
                    info["voice_file"] = voice_file
                else:
                    name = f"Audio 1: the shot's slice of the song, {rec['start']:.3f} to {rec['end']:.3f} s"
                attach.append({"name": name, "file": f"song/slices/{sid}.wav", "role": "audio"})
                seconds = float(rec.get("frames") or 0) / float(rec.get("fps") or fps) or \
                    float(rec["end"]) - float(rec["start"])
                info["audio_start"] = r3(rec["start"])
                info["need"] = r3(seconds)  # the slice's own length: an audio-led model makes this, not the rounded one
                info["lead_frames"] = int(rec.get("lead_frames") or 0)
            if seconds <= 0:
                raise Problem("it ends before it starts: fix its start and end in film.json")
            length = _length(seconds, tool, stage, sid, notes)
            spec["duration"] = str(length)
            fields["duration"] = length
            frame_fields(True)
        else:  # edit
            source, slot = _edit_source(folder, shot)
            if not source:
                raise Problem("it has no still or take picked to repair")
            change = _clean(shot.get("change"))
            if not change:
                raise Problem("write what to change in its \"change\" field in film.json first")
            what = f"the repair of the {slot} of {sid}"
            spec["change"] = change
            spec["keep"] = _clean(shot.get("keep"))
            if _option(kind, "area", shot.get("area")):
                spec["area"] = _option(kind, "area", shot.get("area"))
            attach.append({"name": f"Image 1: the picture to edit" if slot == "still" else "@Video1: the take to edit",
                           "file": source, "role": "source"})
            mask = _picked(folder, shot, "mask")
            if mask:
                attach.append({"name": "the mask, white where the change goes", "file": mask, "role": "mask"})
            info["edits"] = slot
            if slot == "take":
                facts = media.info(folder / source)
                length = _length(float(facts.get("duration") or 0.0), tool, stage, sid, notes)
                fields["duration"] = length
                frame_fields(True)
            else:
                frame_fields(False)
    elif stage == "sheet":
        name = _clean(entry.get("name")) or str(entry.get("id"))
        what = f"the sheet of {name}"
        spec["name"] = name
        spec["describe"] = _clean(entry.get("description") or entry.get("describe"))
        spec["subject"] = _option(kind, "subject", entry.get("subject")) or entry["_subject"]
        ref = _picked(folder, entry, "reference")
        if ref:
            spec["reference"] = f"a picture of {name}: draw {name} from it, not its background or framing."
            attach.append({"name": f"Image 1: a picture of {name}", "file": ref, "role": "reference"})
        elif entry.get("reference"):
            notes.append(f"The picture {entry['reference']} named for {name} is not in the film folder.")
        if aspect in (kind.get("aspects") or []):
            spec["aspect"] = aspect
        fields["aspect"] = spec.get("aspect") or (kind.get("aspects") or ["16:9"])[0]
    elif stage == "voice" and t.get("design"):
        sample = _clean(entry.get("sample"))
        what = "the film's voice, designed from its description"
        spec["describe"] = _clean(entry.get("describe"))
        spec["line"] = sample
        spoken = sample
        info["describe"] = spec["describe"]
        info["line"] = sample
        notes.append(f"A voice design: its previews are saved in voice/ as {oid}-1, {oid}-2 and so on. Listen to each "
                     f"with the person, then pick the film's voice with the one they choose: si01.py pick voice "
                     f"voice/{oid}-1.mp3 (its own number and ending). The lines then speak in it: si01.py order voice")
    elif stage == "voice":
        line = _clean(entry.get("line"))
        what = f"the voice line {target}" + (f" for {t['shot']}" if t["shot"] else "")
        voice = data.get("voice") if isinstance(data.get("voice"), dict) else {}
        spec["line"] = line
        spec["direction"] = _clean(entry.get("direction"))
        spec["describe"] = _clean(entry.get("describe") or voice.get("describe"))
        spoken = line
        info["line"] = line
        info["direction"] = spec["direction"]
        named = _clean(entry.get("voice") or voice.get("id"))
        if named:  # ComfyUI's ElevenLabs node takes a voice by name; the APIs take a voice id
            fields["voice" if choice["route"] == "comfyui" else "voice_id"] = named
        elif choice["route"] != "agent":
            notes.append("No voice is named: set the line's \"voice\" (a voice id from the provider) or film.json "
                         "voice.id. The kit ships no voice of hers: design the film's voice first with si01.py order "
                         "voice --design, then si01.py pick voice FILE with the preview the person chooses.")
    elif stage == "sfx":
        what = f"the sound effect {target}" + (f" for {t['shot']}" if t["shot"] else "")
        spec["sound"] = _clean(entry.get("sound"))
        info["sound"] = spec["sound"]
        seconds = float(entry.get("duration") or 0) or (float(entry.get("end") or 0) - float(entry.get("start") or 0))
        if seconds > 0:
            length = _length(seconds, tool, stage, target, notes)
            spec["duration"] = str(length)
            fields["duration"] = length
        fields["loop"] = bool(entry.get("loop"))
    else:  # song
        what = "the song"
        style = (data.get("song") or {}).get("style")
        lyr_path = folder / ((data.get("song") or {}).get("lyrics") or "song/lyrics.txt")
        lyrics = read_text(lyr_path).strip() if lyr_path.exists() else ""  # as the person's editor saved it
        if not style:
            raise Problem("film.json has no song.style yet: give it {\"genre\": \"...\", \"voice\": \"...\", "
                          "\"sounds\": \"...\", \"exclude\": \"...\"}, or one line of style words")
        if isinstance(style, dict):
            for k in ("genre", "voice", "sounds", "exclude"):
                spec[k] = _clean(style.get(k))
            words = ", ".join(x for x in (spec["genre"], spec["voice"], spec["sounds"]) if x)
            exclude = spec["exclude"]
        else:
            words, exclude = _clean(style), _clean((data.get("song") or {}).get("exclude"))
        if not lyrics:
            notes.append("song/lyrics.txt is empty, so the song is ordered without lyrics: save the lyric sheet first "
                         "if the song is sung.")
        if lyrics:
            fields["lyrics"] = lyrics
        info.update({"style": words, "exclude": exclude, "title": _clean(data.get("title"))})
        seconds = float((data.get("song") or {}).get("duration") or 0)
        if seconds > 0 and (tool.get("limits") or {}).get("durations"):
            fields["duration"] = _length(seconds, tool, stage, "The song", notes)

    # a still's or a sheet's size, --size large or WxH: in the fields each connector sends, on a paste card a setting
    if stage in SIZE_STAGES and size:
        more_fields, more_info, said = _size_fields(tool, choice["route"], str(fields.get("aspect") or aspect), size)
        fields.update(more_fields)
        info.update(more_info)
        info["asked_size"] = "large" if size == "large" else f"{size[0]}x{size[1]}"  # for a new attempt (cards.again)
        notes.append(said)

    # a take's quality, draft or final: each connector reads it in its tool's own terms
    if stage in VIDEO_STAGES or (stage == "edit" and info.get("edits") == "take"):
        fields["quality"] = quality or "final"
        notes.append(_quality_note(stage, t["shot"] or target, fields["quality"], choice["route"], oid))
    elif stage == "edit" and quality:
        notes.append("A repair of a still has no draft or final, so --quality is left out of this order.")

    # the prompt, from the builder in the tool's form
    plain_song = stage == "song" and not isinstance((data.get("song") or {}).get("style"), dict)
    promptless = choice["tool"] in PROMPTLESS
    missing = [] if plain_song or promptless else \
        [f for f in kind.get("required") or [] if f in uses and not spec.get(f)]
    if missing:
        raise Problem("its " + " and ".join(missing) + (" is" if len(missing) == 1 else " are")
                      + " not written in film.json yet")
    built_attach = []
    if promptless:
        notes.insert(0, f"{_tool_words(tool)} takes no prompt: it moves the picked still to the sound. Make that "
                        f"still a singing frame (si01.py order still --shots {t['shot']} writes one for a sung shot).")
        prompt = ""
    elif plain_song:
        prompt = f"STYLE:\n{info['style']}" + (f"\n\nEXCLUDE:\n{info['exclude']}" if info["exclude"] else "")
    else:
        built = _si01().build({k: v for k, v in spec.items() if v not in (None, "")}, _builder())
        # the builder says its form's shape in words for a person who pastes the prompt; an order says the shape
        # below from its own frame, and only where an app reads it from the prompt (a paste card): a route that
        # sends the shape in its fields keeps the prompt as the live runs had it
        prompt = "\n\n".join(p for p in built["prompt"].split("\n\n") if not p.startswith("Shape: "))
        if stage in ("still", "take", "sung", "talk") and _clean(entry.get("wardrobe")):
            prompt = out_of_uniform(prompt)
        built_attach = built.get("attach") or []
        notes += [n for n in _form_notes(built.get("notes") or [], her or stage not in ("still", "take", "sung", "talk"),
                                         choice["route"]) if n not in notes]

    # her sheets, then the sheets of the other people and the place the shot names. A first frame goes alone: a
    # take that starts on a still carries her look in it, and Seedance and H3 cannot mix a first frame with
    # reference pictures.
    if stage in ("still", "take", "sung", "talk") and not promptless:
        first_frame = any(a["role"] == "first_frame" for a in attach)
        if her and not first_frame:
            hers = _her_sheets(folder, data, built_attach, notes, sheets_take)
            prompt = _name_hers(prompt, built_attach, hers)
            for n, (name, rel) in enumerate(hers, 1):
                label = f"Image {n}: {name}" if stage == "still" or sheets_take else name
                attach.append({"name": label, "file": rel, "role": "reference"})
        elif not her:
            notes += _left_out(stage, t["shot"], entry, folder)
    if sheets_take and not any(a["role"] == "reference" for a in attach):
        raise Problem("it has no still picked, and no sheet of hers is in the film or the kit to make it from: "
                      f"order a still (si01.py order still --shots {t['shot']}) and pick it")
    limit = (tool.get("limits") or {}).get("references")
    limit = limit if isinstance(limit, int) and limit > 0 else None
    if stage in ("still", "sheet") and not promptless:
        prompt = _other_sheets(stage, t, data, folder, tool, model, prompt, attach, limit, notes)
    if stage in SIZE_STAGES and choice["route"] == "paste" and not promptless:
        # an app reads the prompt, not the card's settings beside it: the shape is said in the prompt's own words
        opts = (kind.get("choices") or {}).get("framing") or []
        framing = next((o for o in opts if o.get("id") == spec.get("framing")), opts[0] if opts else {})
        prompt = _shape_line(prompt, str(fields.get("aspect") or aspect), str(framing.get("text") or ""))
    pictures = [a for a in attach if a["role"] in ("reference", "first_frame", "source")]
    if limit is not None and len(pictures) > limit:
        drop = pictures[limit:]
        attach = [a for a in attach if a not in drop]
        notes.append(f"{_tool_words(tool)} takes {limit} picture{'s' if limit != 1 else ''} at most, so "
                     + ", ".join(a["file"] for a in drop) + " stayed out.")

    flags = _check(prompt, stage) if her else []
    notes += [f"The word check flags: {m}" for m in flags]
    unit = tool.get("unit") or choice.get("unit") or ""
    if unit == "second":
        quantity = r3(float(fields["duration"]) * count) if fields.get("duration") else None
    elif unit == "character":
        quantity = len(spoken or prompt) * count
    else:
        quantity = count
    if choice.get("note"):
        notes.append(choice["note"])
    if not attach:  # nothing goes with this order, so a form's line on what to attach has nothing to say
        notes = [n for n in notes if not n.startswith("Attach ")]
    # model: the route's own name for the tool (a Router path, a node class, a provider's model id, an app, an agent
    # tool); connectors read it before tools.json. form: the builder form the prompt was written in.
    order = {"id": oid, "stage": stage, "shot": t["shot"], "tool": choice["tool"], "route": choice["route"],
             "model": _route_model(tool, choice, mode), "prompt": prompt, "fields": fields, "attach": attach,
             "count": count,
             "unit": unit, "quantity": quantity, "status": "draft", "requests": [], "results": [],
             "note": "\n".join(dict.fromkeys(notes)), "target": target, "what": what, "form": form, "info": info,
             "made": now()}
    order["_flags"] = flags
    return order


# ------------------------------------------------------------------ voice design and quality

def _quality(args, stage: str) -> str:
    """--quality as given ("draft" or "final"), or "" when it is not given (a take's order then says final)."""
    q = str(getattr(args, "quality", "") or "").strip().lower()
    if not q:
        return ""
    if q not in QUALITY:
        raise Problem(f"--quality is draft or final, not {q!r}.")
    if stage not in VIDEO_STAGES + ("edit",):
        raise Problem(f"--quality is for takes: order take, sung or talk, or the repair of a take. A "
                      f"{ORDER_WORD[stage]} order has no draft or final.")
    return q


def _design_target(data: dict, folder: Path, names: list) -> dict:
    """The film's voice as a target: its description (film.json voice.describe) and a sample to speak (voice.sample,
    else the film's lines, or the lines --shots names, up to what voice design speaks)."""
    voice = dict(data["voice"]) if isinstance(data.get("voice"), dict) else {}
    describe = _clean(voice.get("describe"))
    if not describe:
        raise Problem("A voice design needs the voice described first: write it in film.json as \"voice\": "
                      "{\"describe\": \"...\"}, one or two sentences on its age, accent, pitch, pace, texture and "
                      "manner. Her file's words for her voice: a soft, warm, unhurried alto, American, never raised.")
    sample = _clean(voice.get("sample"))
    if not sample:
        if names:  # the lines --shots names: an unknown one is refused
            rows = _targets("voice", data, folder, names)
        else:
            try:
                rows = _targets("voice", data, folder, [])
            except Problem:  # no lines at all: the refusal below says what to write
                rows = []
        words: list = []
        for r in rows:
            text = _clean(r["entry"].get("line"))
            if text and len(" ".join(words + [text])) <= DESIGN_SAMPLE:
                words.append(text)
            elif text and not words:
                words.append(text[:DESIGN_SAMPLE].rsplit(" ", 1)[0])
        sample = " ".join(words)
    if not sample:
        raise Problem("A voice design needs words for the voice to speak: list the film's lines in film.json "
                      "\"lines\", or give the words in film.json voice.sample.")
    return {"target": DESIGN, "shot": "", "entry": dict(voice, describe=describe, sample=sample), "design": True}


def _design_choice(prof: dict, want_tool: str, want_route: str) -> dict:
    """The first tool and route this person has that designs a voice: a tool with a "voice-design" mode in
    tools.json, on a route that mode names."""
    makers = [t for t in tools.load()["tools"] if "voice" in (t.get("stages") or [])
              and "voice-design" in (t.get("modes") or {})]
    if not makers:
        raise Problem("The kit lists no tool that designs a voice.")
    if want_tool:
        t = tools.tool(want_tool)
        if t["id"] not in [m["id"] for m in makers]:
            raise Problem(f"{_tool_words(t)} does not design voices. A voice design runs on "
                          + _and([_tool_words(m) for m in makers]) + ".")
        makers = [t]
    want = "app" if want_route.lower() == "paste" else want_route.lower()
    tried = []
    for t in makers:
        routes = list((t.get("modes") or {}).get("voice-design") or {})
        if want and want not in routes:
            raise Problem(f"{_tool_words(t)} designs voices only through "
                          + _and([f"{_route_words(r)} (--route {r})" for r in routes]) + ".")
        for r in [want] if want else routes:
            try:
                return tools.best("voice", prof, t["id"], r)
            except Problem as exc:
                tried.append(f"A voice design runs on {_tool_words(t)} through {_route_words(r)}. {exc}")
    raise Problem(tried[0])


# ------------------------------------------------------------------ a final from an approved draft

DRAFT_TO_FINAL = "draft-to-final"   # tools.json: the mode whose node makes a final from a draft's task id
REGENERATE = "regenerate"           # tools.json: the mode that makes a take again at its final size from its video
KEEPS_MOTION_ROUTES = {DRAFT_TO_FINAL: ("comfyui", "router"), REGENERATE: ("comfyui", "router")}
SEEDANCE_PATHS = ("byteplus/dreamina-seedance", "byteplus/seedance")
H3_PATHS = ("minimax/minimax-h3",)


def _is_draft(o: dict) -> bool:
    f = o.get("fields") or {}
    return str(f.get("quality") or "").strip().lower() == "draft" or f.get("draft") is True


def _sidecar_of(folder: Path, rel: str) -> dict:
    p = (folder / rel).with_suffix(".json")
    try:
        got = read_json(p, default={}) if p.exists() else {}
    except Problem:
        got = {}
    return got if isinstance(got, dict) else {}


def _take_number(o: dict, rel: str) -> int:
    m = re.match(rf"^{re.escape(o['id'])}-(\d+)$", Path(rel).stem)
    return int(m.group(1)) if m else 0


def _draft_take(folder: Path, data: dict, ref: str) -> tuple:
    """(the draft order, the take file it made that the final is for) from --final-from: an order id (tk-s04-01), one
    of its takes (tk-s04-01-2), or a take file (takes/tk-s04-01-2.mp4)."""
    ref = ref.strip()
    as_file = Path(ref).expanduser()
    as_file = as_file if as_file.is_absolute() else folder / as_file
    if as_file.suffix and as_file.is_file():
        side = _sidecar_of(folder, film.rel(folder, as_file))
        oid = str(side.get("order") or "")
        if not oid or not (folder / "orders" / f"{oid}.json").exists():
            raise Problem(f"{ref} was not made by an order in this film (no {as_file.with_suffix('.json').name} names "
                          "one), so the kit does not know the draft it came from. Name the draft's order instead: "
                          "--final-from tk-s04-01")
        return read_json(folder / "orders" / f"{oid}.json"), film.rel(folder, as_file)
    path = folder / "orders" / f"{ref}.json"
    take_n = 0
    if not path.exists():
        m = re.match(r"^(.+)-(\d+)$", ref)
        if m and (folder / "orders" / f"{m.group(1)}.json").exists():
            path, take_n = folder / "orders" / f"{m.group(1)}.json", int(m.group(2))
        else:
            raise Problem(f"No order {ref} in this film. --final-from names the draft's order (tk-s04-01), one of its "
                          "takes (tk-s04-01-2) or a take file (takes/tk-s04-01-2.mp4).")
    o = read_json(path)
    results = [r for r in o.get("results") or [] if Path(str(r)).suffix.lower() in media.VIDEO_EXT]
    if not results:
        raise Problem(f"{o['id']} has no take back yet ({o.get('status', 'draft')}). Collect it with si01.py make, look "
                      "at it with the person, then order its final.")
    if take_n:
        pick = next((r for r in results if _take_number(o, r) == take_n), "")
        if not pick:
            raise Problem(f"{o['id']} has no take {take_n}. Its takes: {', '.join(results)}.")
        return o, pick
    if len(results) == 1:
        return o, results[0]
    shot = next((s for s in data.get("shots") or [] if s.get("id") == o.get("shot")), {})
    if shot.get("take") in results:
        return o, shot["take"]
    raise Problem(f"{o['id']} made {len(results)} takes: {', '.join(results)}. Name the one to finish, such as "
                  f"--final-from {Path(results[0]).stem}, or pick it for {o.get('shot') or 'its shot'} first "
                  f"(si01.py pick {o.get('shot') or 'SHOT'} FILE).")


def _draft_id(folder: Path, o: dict, rel: str) -> tuple:
    """(the draft's task id the provider gave for this take, where the kit kept it), or ("", why there is none): the
    take's own record first (make writes the connector's meta there), then its request (ComfyUI's draft_task_id in the
    poll's info; the Router's Seedance task id in the poll's facts)."""
    side = _sidecar_of(folder, rel)
    meta = side.get("meta") if isinstance(side.get("meta"), dict) else {}
    tid = meta.get("draft_task_id") or meta.get("draft_task")
    if isinstance(tid, str) and tid.strip():
        return tid.strip(), f"{Path(rel).with_suffix('.json').as_posix()}"
    reqs = [r for r in o.get("requests") or [] if isinstance(r, dict) and r.get("status") == "done"]
    req = next((r for r in reqs if str(r.get("id") or "") == str(side.get("request") or "") and side.get("request")),
               None)
    if req is None and len(reqs) == 1:
        req = reqs[0]
    if req is None:
        return "", "make kept no request for that take"
    takes = req.get("takes") if isinstance(req.get("takes"), int) else 1
    info = req.get("info") if isinstance(req.get("info"), dict) else {}
    got = info.get("draft_task_id") or info.get("draft_task")
    if isinstance(got, list):  # several takes in one request: in the order their files were saved
        mine = [r for r in o.get("results") or [] if _sidecar_of(folder, r).get("request") == req.get("id")]
        k = mine.index(rel) if rel in mine else -1
        got = got[k] if 0 <= k < len(got) else ""
    elif got and takes > 1:
        got = ""  # one id for several takes: the kit cannot tell whose it is
    if isinstance(got, str) and got.strip():
        return got.strip(), f"orders/{o['id']}.json"
    facts = req.get("facts") if isinstance(req.get("facts"), dict) else {}
    if str(o.get("route")) == "router" and isinstance(facts.get("id"), str) and facts["id"].strip():
        return facts["id"].strip(), f"orders/{o['id']}.json"
    return "", "make kept no draft task id for that take (it came back before the kit kept one, or the node gave none)"


def final_way(folder: Path, o: dict, rel: str) -> dict:
    """How a final can be made from this draft take, keeping its motion where its route can: {"way": "draft-to-final"
    (the provider finishes the draft from its task id) | "regenerate" (the take made again at its final size from its
    own video) | "new" (a new take), "why": a sentence, "id": the task id, "node": the route's own name}."""
    try:
        t = tools.tool(str(o.get("tool") or ""))
    except Problem:
        t = {"id": o.get("tool"), "name": o.get("tool"), "modes": {}, "routes": {}}
    route, model = str(o.get("route") or ""), str(o.get("model") or "")
    modes = t.get("modes") or {}
    if route in ("paste", "app"):
        app = (tools.load()["apps"].get((o.get("info") or {}).get("app") or model) or {}).get("name") or model
        return {"way": "new", "why": f"the kit knows no step in {app or 'the app'} that finishes a draft by paste"}
    seedance = DRAFT_TO_FINAL in modes or model.startswith(SEEDANCE_PATHS)
    h3 = REGENERATE in modes and (route != "router" or model.startswith(H3_PATHS))
    where = _route_words(route)
    if route in KEEPS_MOTION_ROUTES[DRAFT_TO_FINAL] and seedance and (route != "router" or model.startswith(SEEDANCE_PATHS)):
        node = str((modes.get(DRAFT_TO_FINAL) or {}).get("comfyui") or "") if route == "comfyui" else model
        if route == "comfyui" and not node:
            return {"way": "new", "why": f"{_tool_words(t)} has no draft-to-final node listed for {where}"}
        tid, kept = _draft_id(folder, o, rel)
        if not tid:
            return {"way": "new", "why": f"{kept}, and without it {where} cannot be told which draft to finish"}
        return {"way": DRAFT_TO_FINAL, "id": tid, "node": node, "kept": kept,
                "why": f"{_tool_words(t)} finishes the draft from its task id through {where}"}
    if route in KEEPS_MOTION_ROUTES[REGENERATE] and h3:
        node = str((modes.get(REGENERATE) or {}).get("comfyui") or "") if route == "comfyui" else model
        if node:
            return {"way": REGENERATE, "node": node,
                    "why": f"{_tool_words(t)} makes the take again at 2K from its own video through {where}"}
    if not _is_draft(o):
        return {"way": "new", "why": f"{o['id']} is not a draft"}
    return {"way": "new", "why": f"the kit has no way to finish a {t.get('name') or o.get('tool')} draft through {where}"}


def _final_from(args, folder: Path, data: dict, stage: str) -> dict:
    """si01.py order STAGE --final-from DRAFT: the final of an approved draft take, as a new order for the person's
    yes: finished from the draft's task id (Seedance through your own ComfyUI or Comfy Router), made again at 2K from
    the take's own video (MiniMax H3), or, where the route has neither, a new take at final quality, said plainly."""
    ref = str(getattr(args, "final_from", "") or "").strip()
    if stage not in VIDEO_STAGES:
        raise Problem(f"--final-from is for takes: order take, sung or talk. A {ORDER_WORD[stage]} order has no draft "
                      "to finish.")
    if str(getattr(args, "quality", "") or "").strip().lower() == "draft":
        raise Problem("--final-from makes a final, so it takes no --quality draft.")
    draft, rel = _draft_take(folder, data, ref)
    if not _is_draft(draft):
        raise Problem(f"{draft['id']} is a final already (quality {(draft.get('fields') or {}).get('quality') or 'final'})"
                      f", so there is no draft to finish. Another take: si01.py order {draft.get('stage') or stage} "
                      f"--shots {draft.get('shot') or 'SHOT'}")
    if draft.get("stage") != stage:
        raise Problem(f"{draft['id']} is a {ORDER_WORD.get(draft.get('stage'), draft.get('stage'))} order, so its final "
                      f"is ordered with: si01.py order {draft.get('stage')} --final-from {ref}")
    names = _names(getattr(args, "shots", ""))
    if names and names != [draft.get("shot")]:
        raise Problem(f"{draft['id']} is the draft of {draft.get('shot')}, not {', '.join(names)}. Drop --shots: the "
                      "final is for the draft's own shot.")
    want_tool = (getattr(args, "tool", "") or "").strip()
    want_route = (getattr(args, "route", "") or "").strip().lower()
    same = ("paste", "app") if draft.get("route") in ("paste", "app") else (draft.get("route"),)  # app is paste
    if (want_tool and want_tool != draft.get("tool")) or (want_route and want_route not in same):
        raise Problem(f"A final is made where its draft was: {draft['id']} went to {_tool_words(tools.tool(draft['tool']))} "
                      f"through {_route_words(draft['route'])}. Drop --tool and --route, or order a new take elsewhere "
                      f"with: si01.py order {stage} --shots {draft.get('shot')} --quality final --tool ID --route ROUTE")
    way = final_way(folder, draft, rel)
    sid = draft.get("shot") or ""
    prefix = PREFIX[stage]
    target = draft.get("target") or sid
    oid, _replaced, why = _attempt(folder, prefix, target, True)
    raw = getattr(args, "count", None)
    count = 1 if raw in (None, "") else int(raw)
    if count < 1:
        raise Problem("--count is how many takes each order makes: 1 or more.")
    seconds = (draft.get("fields") or {}).get("duration")
    if not isinstance(seconds, (int, float)) or seconds <= 0:
        facts = _sidecar_of(folder, rel).get("facts") or {}
        seconds = round(float(facts.get("duration") or 0), 1) or None
    tool = tools.tool(draft["tool"])
    n = _take_number(draft, rel)
    record = {"order": draft["id"], "take": n, "file": rel, "way": way["way"]}
    notes = []
    if way["way"] == DRAFT_TO_FINAL:
        record["draft_task"] = way["id"]
        fields = {"draft_task": way["id"], "quality": "final"}
        attach = []
        model = way["node"]
        what = f"the final of {rel}, finished from its draft"
        notes.append(f"The final of {draft['id']} take {n} ({rel}): {way['why']}, so it keeps the draft's motion, "
                     f"prompt, pictures, length and sound setting at the final size. The draft's task id "
                     f"{way['id']} was kept in {way['kept']}. The order's prompt is the draft's, for the record; it is "
                     "not sent again.")
        if draft.get("route") == "router":
            notes.append("Through Comfy Router this follows the Seedance request form the Router passes on (content "
                         "draft_task); we have not run it ourselves yet.")
        if count > 1:
            notes.append("A final from a draft is one take, so --count is not used.")
        count = 1
    elif way["way"] == REGENERATE:
        fields = {"mode": REGENERATE, "quality": "final"}
        if seconds:
            fields["duration"] = seconds
        if (draft.get("fields") or {}).get("aspect"):
            fields["aspect"] = draft["fields"]["aspect"]
        attach = [{"name": "@Video1: the draft take, made again at 2K", "file": rel, "role": "video"}]
        model = way["node"]
        what = f"the final of {rel}, made again at 2K"
        notes.append(f"The final of {draft['id']} take {n} ({rel}): {way['why']}. On SI-01 that kept the performance "
                     "(motion correlation 0.92 to 0.99, tools.json). On our other films 5 of 16 takes at 2K moved their "
                     "sound 0.5 to 1.5 s later and the lips followed it, so check the final when it comes back: "
                     f"si01.py check takes/{oid}-1.mp4 --kind {'sung' if stage == 'sung' else 'take'} --shot {sid}")
        if count > 1:
            notes.append("A final made again from one take is one take, so --count is not used.")
        count = 1
    else:
        fields = {k: v for k, v in (draft.get("fields") or {}).items()
                  if k not in ("draft", "draft_task", "draft_task_id", "resolution")}
        fields["quality"] = "final"
        attach = [dict(a) for a in draft.get("attach") or []]
        model = draft.get("model") or ""
        what = f"a new take at final quality for {sid}, from the draft {draft['id']}'s prompt and pictures"
        notes.append(f"A new take, not the draft's: {way['why']}. This order makes a new take at final quality from "
                     f"{draft['id']}'s own prompt and pictures, so its motion will be new, not that of {rel}.")
    unit = draft.get("unit") or tool.get("unit") or "second"
    quantity = r3(float(seconds) * count) if unit == "second" and seconds else count if unit != "second" else None
    order = {"id": oid, "stage": stage, "shot": sid, "tool": draft["tool"], "route": draft["route"], "model": model,
             "prompt": draft.get("prompt") or "", "fields": fields, "attach": attach, "count": count, "unit": unit,
             "quantity": quantity, "status": "draft", "requests": [], "results": [], "note": "\n".join(notes),
             "target": target, "what": what, "form": draft.get("form") or "",
             "info": dict(draft.get("info") or {}), "final_from": record, "made": now()}
    path = write_json(folder / "orders" / f"{oid}.json", order)
    files = [path]
    synced = cards.sync(folder)
    files += synced["files"]
    via = _via({"tool": draft["tool"], "name": tool.get("name"), "route": draft["route"], "model": draft.get("model"),
                "app": {"name": (tools.load()["apps"].get((draft.get("info") or {}).get("app") or draft.get("model") or "")
                                 or {}).get("name") or draft.get("model")}})
    if way["way"] == DRAFT_TO_FINAL:
        head = (f"Wrote {oid}: the final of {draft['id']} take {n} ({rel}), finished by {via} from the draft's task id. "
                "It keeps the draft's motion.")
    elif way["way"] == REGENERATE:
        head = (f"Wrote {oid}: the final of {draft['id']} take {n} ({rel}), made again at 2K by {via} from the take's "
                "own video. It keeps the draft's performance; check its sound and lips when it comes back.")
    else:
        head = (f"Wrote {oid}: a new take at final quality by {via}, from {draft['id']}'s prompt and pictures. It will "
                f"be a new take, so its motion will not be the draft's: {way['why']}.")
    lines = [head + " " + _amount(quantity, unit, False)]
    if order["route"] == "paste":
        lines.append(f"Its paste card: {folder / 'orders' / 'cards.html'}.")
    lines.append("Show it to the person, with the request si01.py make --dry-run prints for it; on their yes, lock it "
                 f"and make it. When it comes back, pick it for {sid}.")
    film.log(folder, f"Wrote {oid}, the final of {draft['id']} take {n} ({way['way']}).")
    result = {"stage": stage, "orders": [oid], "tool": draft["tool"], "route": draft["route"],
              "quantity": {oid: quantity}, "unit": unit, "skipped": [why] if why else [], "flags": {},
              "final_from": record, "way": way["way"],
              "cards": [film.rel(folder, cards.card_path(folder, oid))] if order["route"] == "paste" else []}
    return done(result, "\n".join(lines), f"si01.py lock orders:{oid} --film {arg(folder)}", files)


# ------------------------------------------------------------------ the command

def cmd_order(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    stage = _stage(getattr(args, "stage", ""))
    raw = getattr(args, "count", None)
    try:
        count = 1 if raw in (None, "") else int(raw)
    except (TypeError, ValueError):
        raise Problem("--count is how many takes each order makes: a whole number, 1 or more.")
    if count < 1:
        raise Problem("--count is how many takes each order makes: 1 or more.")
    size = parse_size(getattr(args, "size", ""))
    if size and stage not in SIZE_STAGES:
        raise Problem("--size is for stills and sheets: large asks for the biggest picture the tool makes, so crops of "
                      "it stay sharp, or give WxH. A take's size comes with --quality draft or final.")
    if str(getattr(args, "final_from", "") or "").strip():
        return _final_from(args, folder, data, stage)
    quality = _quality(args, stage)
    design = bool(getattr(args, "design", False))
    if design and stage != "voice":
        raise Problem("--design goes with order voice: si01.py order voice --design writes the film's voice design.")
    names = _names(getattr(args, "shots", ""))
    if stage == "voice" and names == [DESIGN]:  # the design's own target named, as a failed design's line gives it
        design, names = True, []
    prof = profile.load()
    want_tool = (getattr(args, "tool", "") or "").strip()
    want_route = (getattr(args, "route", "") or "").strip()
    targets = [_design_target(data, folder, names)] if design else _targets(stage, data, folder, names)
    picks: dict = {}

    def choose(kind: str = "") -> dict:
        if kind not in picks:
            picks[kind] = _design_choice(prof, want_tool, want_route) if design else \
                tools.best(stage, prof, want_tool, want_route, kind=kind)
            if picks[kind]["route"] == "local":
                raise Problem(f"{_tool_words(picks[kind])} runs on this computer, not by order: use si01.py map.")
        return picks[kind]

    if stage != "edit":
        choose()
    size_said = ""
    if size:  # a size the tool cannot make is refused once, before any order is written
        first = choose()
        aspect = str((data.get("frame") or {}).get("aspect") or "16:9")
        size_said = _size_fields(tools.tool(first["tool"]), first["route"], aspect, size)[2]
    prefix = PREFIX[stage]
    written, skipped, files = [], [], []
    for t in targets:
        named = bool(names)
        if t.get("design"):  # asked for by name: a new design once the last is done or failed, never beside a live one
            have = _attempts(folder, prefix, t["target"])
            named = not have or (have[-1][2].get("status") or "draft") not in ("locked", "sent")
        oid, replaced, why = _attempt(folder, prefix, t["target"], named)
        if why:
            skipped.append(f"{t['target']}: {why}")
            continue
        try:
            if stage == "edit":
                _, slot = _edit_source(folder, t["entry"])
                choice = choose("video" if slot == "take" else "image")
            else:
                choice = choose()
            order = _make(stage, t, data, folder, choice, count, oid, quality, size)
        except Problem as exc:  # this target only: the others are still written
            skipped.append(f"{t['target']}: {str(exc).rstrip('.')}")
            continue
        flags = order.pop("_flags", [])
        path = write_json(folder / "orders" / f"{oid}.json", order)
        files.append(path)
        written.append((order, choice, flags))
    if not written:
        raise Problem("No order was written. " + "; ".join(skipped) + ".")
    # every paste card follows its order: this command's new ones, and any other draft changed since its card
    synced = cards.sync(folder)
    files += synced["files"]
    mine = {o["id"] for o, _, _ in written}
    others = [i for i in synced["written"] if i not in mine]
    gone = [i for i in synced["removed"] if i not in mine]

    lines = []
    groups: dict = {}
    word = "voice design" if design else ORDER_WORD[stage]
    for o, c, _ in written:
        groups.setdefault((c["tool"], c["route"], c.get("mode", "")), []).append((o, c))
    for rows in groups.values():
        c = rows[0][1]
        ids = [o["id"] for o, _ in rows]
        qty = [o["quantity"] for o, _ in rows]
        total = None if any(q is None for q in qty) else sum(qty)
        lines.append(f"Wrote {len(rows)} {word} order{'s' if len(rows) != 1 else ''} for {_via(c)}: "
                     f"{', '.join(ids)}. " + _amount(total, rows[0][0]["unit"], len(rows) != 1)
                     + (f" Each order makes {count} takes." if count != 1 else "")
                     + ("" if c.get("tested") else " We have not run it by this route ourselves."))
    if size_said:
        lines.append(size_said)
    qualities = sorted({str(o["fields"].get("quality")) for o, _, _ in written if o["fields"].get("quality")})
    if qualities:
        pasted = all(o["route"] == "paste" for o, _, _ in written)
        lines.append(f"Quality: {' and '.join(qualities)} (--quality draft or final). "
                     + ("Each card says which setting to choose in the app." if pasted else
                        "The dry run (si01.py make --dry-run) shows the size each order asks for."))
    if any(o["route"] == "paste" for o, _, _ in written):
        lines.append(f"Paste cards: {folder / 'orders' / 'cards.html'} holds every open card with a copy button per "
                     "field, and each card is also in orders/cards/. After the person's yes, run each card in its app "
                     "and save the file in drop/ under the name on the card; make then files it.")
    if others:
        lines.append(f"Wrote the paste card{'s' if len(others) != 1 else ''} of {', '.join(others)} again: "
                     f"{'those orders' if len(others) != 1 else 'that order'} changed after "
                     f"{'their cards were' if len(others) != 1 else 'its card was'} written, and a card always shows "
                     "its order as it is now.")
    if gone:
        lines.append(f"Removed the paste card{'s' if len(gone) != 1 else ''} of {', '.join(gone)}: "
                     f"{'those orders no longer go' if len(gone) != 1 else 'that order no longer goes'} by paste.")
    if any(o["route"] == "agent" for o, _, _ in written):
        lines.append("Agent orders: after the lock, make says which tool to call with which fields and where to save "
                     "the file.")
    for o, _, flags in written:
        for m in flags:
            lines.append(f"The word check flags {o['id']}: {m}")
    if skipped:
        lines.append("Left alone: " + "; ".join(skipped) + ".")
    board_state = film.lock_state(folder, data, "board")
    if stage in ("still", "take", "sung", "talk", "edit") and board_state == "stale":
        lines.append("The board has changed since the person's yes: show it again and lock it once more (si01.py lock board).")
    elif stage in ("still", "take", "sung", "talk", "edit") and board_state != "locked":
        lines.append("The board is not locked yet (si01.py lock board): if a shot changes, its order is written again.")
    if not prof:
        lines.append("There is no profile yet, so the kit chose as if you had no keys: run si01.py have to find them.")
    lines.append("Show the orders to the person, with the requests si01.py make --dry-run prints for them before the "
                 "lock: the prompts, the files and the quantities. On their yes, lock the batch.")
    film.log(folder, f"Wrote {len(written)} {stage} order{'s' if len(written) != 1 else ''}: "
             + ", ".join(f"{o['id']} ({o['tool']}, {o['route']})" for o, _, _ in written) + ".")
    result = {"stage": stage, "orders": [o["id"] for o, _, _ in written],
              "tool": written[0][0]["tool"], "route": written[0][0]["route"],
              "quantity": {o["id"]: o["quantity"] for o, _, _ in written}, "unit": written[0][0]["unit"],
              "skipped": skipped, "flags": {o["id"]: f for o, _, f in written if f},
              "size": {o["id"]: o["fields"].get("size") or o["fields"].get("resolution") or o["info"].get("size", "")
                       for o, _, _ in written} if size else {},
              "cards": [film.rel(folder, cards.card_path(folder, o["id"])) for o, _, _ in written if o["route"] == "paste"]}
    return done(result, "\n".join(lines), f"si01.py lock orders:{stage} --film {arg(folder)}", files)
