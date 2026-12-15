"""Paste cards: an order as a person runs it by hand in a web app, and one page that holds every open card.

    write(folder, order)   orders/cards/ID.md for one paste order; returns its path
    page(folder)           orders/cards.html: every open paste card, a copy button per field; returns its path
    sync(folder)           every card follows its order: see below
    remove(folder, ident)  deletes the card of an order that no longer goes by paste
    blocks(order)          [(label, value)]: what to paste, one block per field, in the order the card lists them
    save_name(order)       the name to save the result under in drop/: ID.png, ID.mp4 or ID.wav
    kind_of(order)         "picture", "video" or "sound": what the order makes
    named(tool)            a tool in words with its id for --tool: GPT Image 2.5 (--tool gpt-image-2.5)

A card names the tool (with its id for --tool) and the app with its address, the mode, each field as its own block
to copy, the files to attach, the settings, how many takes to keep, the exact name to save the file under in drop/,
and what to do when the app refuses. The page is one file with its style and script inside it: it loads nothing from
the network. The pictures it shows are the film's own files, linked from beside it.

The person pastes from the card, so a card always shows its order as it is now: sync() (run by every order and make)
writes the card of each open paste order whose card is missing or no longer matches the order, such as a draft whose
prompt was changed by hand after its card was written, removes the card of an order that no longer goes by paste,
and writes cards.html again when what it shows changed.
"""

from __future__ import annotations

import html
import os
import re
import urllib.parse
import uuid
from pathlib import Path

from . import tools
from .out import Problem, arg, read_json, replace, runnable, short_form

PASTE = ("paste", "app")
CLOSED = ("done", "failed")
KIND = {"sheet": "picture", "still": "picture", "take": "video", "sung": "video", "talk": "video", "voice": "sound",
        "sfx": "sound", "song": "sound"}
EXT = {"picture": ".png", "video": ".mp4", "sound": ".wav"}
OTHER_EXT = {"picture": "A .jpg or .webp", "video": "A .mov or .webm", "sound": "An .mp3"}
NOUN = {"picture": "picture", "video": "take", "sound": "file"}
ROLE = {"first_frame": "the first frame", "reference": "a reference picture", "audio": "the sound the take follows",
        "source": "the file to change", "mask": "the mask"}
PICTURE_EXT = (".png", ".jpg", ".jpeg", ".webp")
REFUSAL = re.compile(r"\b(refus\w*|reject\w*|blocked)\b", re.I)


# ------------------------------------------------------------------ what a card holds

def info(order: dict, key: str, default=""):
    """A fact about the order: its info block, else its fields (orders written before info existed)."""
    value = (order.get("info") or {}).get(key)
    if value in (None, ""):
        value = (order.get("fields") or {}).get(key)
    return default if value in (None, "") else value


def _keep(order: dict) -> int:
    """How many takes to keep: the order's count as make reads it, so a count changed by hand to something that is
    not a whole number never stops the cards (make reads it as 1)."""
    try:
        return max(1, int(order.get("count") or 1))
    except (TypeError, ValueError):
        return 1


def kind_of(order: dict) -> str:
    if order.get("stage") == "edit":
        return "video" if info(order, "edits") == "take" else "picture"
    return KIND.get(order.get("stage", ""), "picture")


def save_name(order: dict) -> str:
    return f"{order['id']}{EXT[kind_of(order)]}"


def song_parts(order: dict) -> tuple:
    """(style, exclude) of a song order, read from its prompt (the words the person said yes to)."""
    prompt = order.get("prompt") or ""
    m = re.search(r"STYLE:\n(.*?)(?:\n\nEXCLUDE:\n(.*))?$", prompt, re.S)
    if m:
        return m.group(1).strip(), (m.group(2) or "").strip()
    return info(order, "style") or prompt.strip(), info(order, "exclude")


def blocks(order: dict) -> list:
    """What to paste, one block per field. A song has its lyrics, style, exclude list and title; the rest a prompt."""
    f = order.get("fields") or {}
    if order.get("stage") == "song":
        style, exclude = song_parts(order)
        out = [("Lyrics", f.get("lyrics") or ""), ("Style", style), ("Exclude", exclude), ("Title", info(order, "title"))]
        return [(k, str(v)) for k, v in out if str(v).strip()]
    prompt = order.get("prompt") or ""
    return [("Prompt", prompt)] if prompt.strip() else []


def _tool(ident: str) -> dict:
    try:
        return tools.tool(ident)
    except Problem:
        return {"id": ident, "name": ident}


def named(tool) -> str:
    """A tool in words with the id --tool takes: MiniMax H3 (--tool minimax-h3). tool is an id or a tools.json entry."""
    t = _tool(str(tool or "")) if not isinstance(tool, dict) else tool
    ident = str(t.get("id") or "").strip()
    name = str(t.get("name") or ident).strip()
    return f"{name} (--tool {ident})" if ident else name


def _mode(order: dict) -> str:
    stage = order.get("stage", "")
    f = order.get("fields") or {}
    roles = {a.get("role") for a in order.get("attach") or []}
    mode = f.get("mode") or ""
    if stage in ("still", "sheet"):
        text = "A new picture from the prompt" + (" and the attached pictures." if roles & {"reference"} else ".")
    elif stage == "edit":
        text = f"An edit of the attached {'take' if info(order, 'edits') == 'take' else 'picture'}: change only what " \
               "the prompt says."
    elif stage == "take":
        text = ("From a still: upload the still as the first frame, then paste the prompt." if "first_frame" in roles
                else "From references: attach the pictures, then paste the prompt.")
    elif stage in ("sung", "talk"):
        text = "Lip sync: attach the picture and the sound, and the picture moves to the sound."
    elif stage == "song":
        text = "A song from your own lyrics and style (custom lyrics, not a description)."
    elif stage == "voice":
        text = "A spoken line from the words given."
    elif stage == "sfx":
        text = "A sound effect from the words given."
    else:
        text = ""
    return text + (f" Mode: {mode}." if mode else "")


def _attachments(folder: Path, order: dict) -> list:
    out = []
    for a in order.get("attach") or []:
        rel = str(a.get("file") or "")
        if not rel:
            continue
        suffix = Path(rel).suffix.lower()
        kind = "picture" if suffix in PICTURE_EXT else "video" if suffix in (".mp4", ".mov", ".webm", ".mkv") else "sound"
        out.append({"file": rel, "label": a.get("name") or ROLE.get(a.get("role", ""), "a file"),
                    "role": ROLE.get(a.get("role", ""), ""), "kind": kind, "exists": (Path(folder) / rel).exists()})
    return out


def _settings(order: dict, kind: str, app: dict) -> list:
    f = order.get("fields") or {}
    out = []
    if f.get("aspect"):
        frame = info(order, "frame")
        out.append(("Shape", f"{f['aspect']}" + (f" (the film's frame is {frame})" if frame else "")))
    size = info(order, "size")
    if size:
        out.append(("Size", f"{size}: the cut frames and crops the picture, so a bigger one stays sharp"))
    if f.get("duration"):
        try:
            out.append(("Length", f"{float(f['duration']):g} s"))
        except (TypeError, ValueError):  # changed by hand to something that is not a number: shown as it is
            out.append(("Length", str(f["duration"])))
    quality = str(f.get("quality") or "").strip().lower()
    if quality == "draft":
        out.append(("Quality", "draft: the app's draft setting or its smallest size, for judging the shot before its "
                               "final"))
    elif quality == "final":
        out.append(("Quality", "final: the app's final setting, or the largest size it offers"))
    if f.get("loop"):
        out.append(("Loop", "on"))
    count = _keep(order)
    word = noun(order)
    out.append(("Keep", f"{count} {word}{'' if count == 1 else 's'}"))
    unit, qty = order.get("unit") or "", order.get("quantity")
    if unit and qty:
        out.append(("Quantity", f"{qty:g} {unit}{'' if float(qty) == 1 else 's'}" if isinstance(qty, (int, float))
                    else f"{qty} {unit}"))
    if app.get("free"):
        out.append(("Free use", app["free"]))
    return out


def _refusal_facts(t: dict, order: dict) -> list:
    """Sentences from tools.json about what this tool refuses or blocks, leaving out those about its other modes."""
    found = []
    mine = (order.get("fields") or {}).get("mode") or ("edit" if order.get("stage") == "edit" else "")
    others = [m.replace("-", " ") + " mode" for m in (t.get("modes") or {}) if m != mine]

    def walk(x):
        if isinstance(x, str):
            if REFUSAL.search(x) and x not in found and not any(o in x.lower() for o in others):
                found.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(t.get("limits") or {})
    for m in t.get("measured") or []:
        walk(m.get("text", "") if isinstance(m, dict) else m)
    return found


def noun(order: dict) -> str:
    """What one result of the order is called: picture, take, song, voice line or sound."""
    kind = kind_of(order)
    if kind == "sound":
        return {"song": "song", "voice": "voice line", "sfx": "sound"}.get(order.get("stage", ""), "file")
    return NOUN[kind]


CHANGE = {"sheet": "its description in film.json can change", "song": "the style or the lyrics can change",
          "voice": "the line's words or direction can change", "sfx": "the cue's words can change"}


def _alternatives(order: dict) -> list:
    try:
        cs = tools.choices(order.get("stage", ""), {"local": []})
    except Problem:
        return []
    out, seen = [], {order.get("tool")}
    for c in cs:
        if c.get("route") != "paste" or c["tool"] in seen:
            continue
        seen.add(c["tool"])
        app = (c.get("app") or {}).get("name") or c.get("model", "")
        out.append(f"{c['name']} in {app} (--route paste --tool {c['tool']})")
        if len(out) == 3:
            break
    return out


def again(folder, order: dict) -> str:
    """The command that writes a new attempt at an order as this one was written: for the same target, with the same
    tool and route, and as a draft, a size or a final of the same draft where it was one."""
    f, stage = order.get("fields") or {}, order.get("stage") or "STAGE"
    words = ["si01.py", "order", stage]
    final = order.get("final_from") if isinstance(order.get("final_from"), dict) else {}
    if final.get("file"):  # it goes where its draft went, so it takes no tool and no route
        return " ".join(words + ["--final-from", arg(Path(str(final["file"])).stem), "--film", arg(folder)])
    if stage == "voice" and "voice-design" in (order.get("form"), f.get("mode")):
        words.append("--design")
    else:
        words += ["--shots", arg(order.get("target") or order.get("shot") or "ID")]
    for flag, value in (("--tool", order.get("tool")), ("--route", order.get("route")),
                        ("--size", info(order, "asked_size"))):
        if value:
            words += [flag, arg(value)]
    if str(f.get("quality") or "").strip().lower() == "draft":
        words += ["--quality", "draft"]
    return " ".join(words + ["--film", arg(folder)])


SHOT_STAGES = ("still", "edit", "take", "sung", "talk")


def _refuse(folder: Path, order: dict, t: dict) -> list:
    stage = order.get("stage", "")
    change = CHANGE.get(stage, "the shot's scene or action can change")
    # an order of a shot from before the kit wrote it: she may be in it; a sheet, a line or a song is not of her
    her = (order.get("info") or {}).get("her", stage in SHOT_STAGES)
    out = ["Leave her description and the closing lines as they are: they keep her on model."] if her else []
    out += [f"Save nothing in drop/. Tell your agent what the app said: {change}, and a new attempt is written with: "
           + runnable(again(folder, order))]
    alts = _alternatives(order)
    if alts:
        out.append("Another app for this: " + "; ".join(alts) + ".")
    name = named(t) if t.get("id") else order.get("tool", "")
    out += [f"What we know of {name}: {x}" for x in _refusal_facts(t, order)]
    return out


def card(folder, order: dict) -> dict:
    """Everything a card shows, as data."""
    folder = Path(folder)
    t = _tool(order.get("tool", ""))
    app_id = info(order, "app") or order.get("model") or info(order, "model")
    app = tools.load()["apps"].get(app_id, {})
    kind = kind_of(order)
    stem = order["id"]
    ext = EXT[kind]
    return {"id": stem, "title": f"{stem}: {order.get('what') or order.get('stage', '')}",
            "tool": t.get("name") or order.get("tool", ""), "tool_id": str(t.get("id") or order.get("tool") or ""),
            "app": app.get("name") or app_id, "site": app.get("site") or "",
            "mode": _mode(order), "attach": _attachments(folder, order), "blocks": blocks(order),
            "settings": _settings(order, kind, app), "save_as": save_name(order), "more": f"{stem}-1{ext}, {stem}-2{ext}",
            "other": OTHER_EXT[kind], "noun": noun(order), "keep": _keep(order),
            "refuse": _refuse(folder, order, t),
            "notes": [x.strip() for x in (order.get("note") or "").splitlines() if x.strip()]
            + [x for x in [short_form(order.get("note"))] if x],
            "make": runnable(f"si01.py make --film {arg(folder)}")}


# ------------------------------------------------------------------ the card as Markdown

def _fence(value: str, info: str = "") -> str:
    longest = max((len(m) for m in re.findall(r"`+", value)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{info}\n{value}\n{fence}"


def _where(c: dict, bold=lambda x: x) -> str:
    """Make it with GPT Image 2.5 (--tool gpt-image-2.5) in ChatGPT, at chatgpt.com."""
    site = f", at {c['site']}" if c["site"] else ""
    ident = f" (--tool {c['tool_id']})" if c.get("tool_id") else ""
    if c["tool"] == c["app"]:
        return f"Make it in {bold(c['app'])}{ident}{site}."
    return f"Make it with {bold(c['tool'])}{ident} in {bold(c['app'])}{site}."


def render_md(c: dict) -> str:
    out = [f"# {c['title']}", "", _where(c), ""]
    if c["mode"]:
        out += [c["mode"], ""]
    if c["attach"]:
        out += ["## Attach", ""]
        for i, a in enumerate(c["attach"], 1):
            out.append(f"{i}. {a['file']} ({a['label']})" + ("" if a["exists"] else ", not in the film folder yet"))
        out.append("")
    if c["blocks"]:
        out += ["## Paste", ""]
        for label, value in c["blocks"]:
            out += [f"{label}:", "", _fence(value, "prompt" if label == "Prompt" else ""), ""]
    out += ["## Settings", ""] + [f"- {k}: {v}" for k, v in c["settings"]] + [""]
    out += ["## Save", "", f"Save the {c['noun']} you keep in the film's drop/ folder as:", "", _fence(c["save_as"]), "",
            f"Keeping more than one: {c['more']} and so on. {c['other']} keeps its own ending. Then run:", "",
            _fence(c["make"]), ""]
    out += ["## If the app refuses", ""] + [f"- {x}" for x in c["refuse"]] + [""]
    if c["notes"]:
        out += ["## Notes", ""] + [f"- {x}" for x in c["notes"]] + [""]
    return "\n".join(out)


# ------------------------------------------------------------------ the page

CSS = """
:root{--bg:#ffffff;--fg:#1d1d1f;--mut:#5f6368;--card:#f5f6f8;--line:#d8dbe0;--acc:#1f4fd8}
@media (prefers-color-scheme:dark){:root{--bg:#121316;--fg:#ececf0;--mut:#a4a8b0;--card:#1b1d22;--line:#2f323a;--acc:#8fb0ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:24px;margin:0 0 6px}
h2{font-size:18px;margin:0 0 4px;word-break:break-word}
h3{font-size:13px;text-transform:uppercase;letter-spacing:.05em;color:var(--mut);margin:18px 0 6px}
section.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:20px 0}
pre{white-space:pre-wrap;word-break:break-word;background:var(--bg);border:1px solid var(--line);border-radius:8px;
padding:10px 12px;margin:0;font:13px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.block{margin:8px 0 14px}
.label{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:4px;font-weight:600}
button{font:inherit;font-size:13px;padding:4px 12px;border-radius:6px;border:1px solid var(--line);background:var(--bg);
color:var(--fg);cursor:pointer}
button.done{border-color:var(--acc);color:var(--acc)}
ul{margin:0;padding-left:20px}
ul.files{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:12px}
ul.files li{width:200px;font-size:13px;word-break:break-word}
ul.files img{width:200px;height:120px;object-fit:cover;border-radius:6px;border:1px solid var(--line);display:block;
margin-bottom:4px}
.mut{color:var(--mut)}
code{font:13px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
a{color:var(--acc)}
"""

SCRIPT = """
document.addEventListener('click', function (e) {
  var b = e.target.closest ? e.target.closest('button[data-copy]') : null;
  if (!b) { return; }
  var el = document.getElementById(b.getAttribute('data-copy'));
  var value = el ? el.textContent : '';
  function shown() {
    b.textContent = 'Copied'; b.classList.add('done');
    setTimeout(function () { b.textContent = 'Copy'; b.classList.remove('done'); }, 1400);
  }
  function fallback() {
    var t = document.createElement('textarea');
    t.value = value; t.setAttribute('readonly', ''); t.style.position = 'fixed'; t.style.opacity = '0';
    document.body.appendChild(t); t.select();
    try { document.execCommand('copy'); shown(); } catch (err) { b.textContent = 'Select it and copy'; }
    document.body.removeChild(t);
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(value).then(shown, fallback);
  } else { fallback(); }
});
"""


def _href(rel: str) -> str:
    """A film file's address from orders/cards.html: one folder up, every part escaped. Never a network address."""
    return "../" + "/".join(urllib.parse.quote(part) for part in Path(rel).as_posix().split("/"))


def _block_html(label: str, value: str, ident: str) -> str:
    e = html.escape
    return (f'<div class="block"><div class="label"><span>{e(label)}</span>'
            f'<button type="button" data-copy="{e(ident)}">Copy</button></div><pre id="{e(ident)}">{e(value)}</pre></div>')


def render_card_html(c: dict) -> str:
    e = html.escape
    key = re.sub(r"[^A-Za-z0-9_-]", "-", c["id"])
    shown = {k: e(v) for k, v in c.items() if isinstance(v, str)}
    out = [f'<section class="card" id="{e(key)}">', f"<h2>{e(c['title'])}</h2>",
           f"<p>{_where(dict(c, **shown), lambda x: f'<b>{x}</b>')}</p>"]
    if c["mode"]:
        out.append(f'<p class="mut">{e(c["mode"])}</p>')
    if c["attach"]:
        out.append("<h3>Attach</h3>")
        out.append('<ul class="files">')
        for i, a in enumerate(c["attach"], 1):
            link = _href(a["file"])
            thumb = f'<a href="{e(link)}"><img src="{e(link)}" alt="{e(a["file"])}"></a>' if a["kind"] == "picture" else ""
            missing = "" if a["exists"] else ' <span class="mut">(not in the film folder yet)</span>'
            out.append(f'<li>{thumb}<div>{i}. {e(a["label"])}</div><a href="{e(link)}">{e(a["file"])}</a>{missing}</li>')
        out.append("</ul>")
    if c["blocks"]:
        out.append("<h3>Paste</h3>")
        for n, (label, value) in enumerate(c["blocks"], 1):
            out.append(_block_html(label, value, f"{key}-b{n}"))
    out.append("<h3>Settings</h3><ul>" + "".join(f"<li>{e(k)}: {e(str(v))}</li>" for k, v in c["settings"]) + "</ul>")
    out.append("<h3>Save</h3>")
    out.append(f"<p>Save the {e(c['noun'])} you keep in the film's <code>drop/</code> folder as:</p>")
    out.append(_block_html("File name", c["save_as"], f"{key}-save"))
    out.append(f'<p class="mut">Keeping more than one: {e(c["more"])} and so on. {e(c["other"])} keeps its own ending. '
               "Then run:</p>")
    out.append(_block_html("Command", c["make"], f"{key}-make"))
    out.append("<h3>If the app refuses</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in c["refuse"]) + "</ul>")
    if c["notes"]:
        out.append("<details><summary>Notes</summary><ul>" + "".join(f"<li>{e(x)}</li>" for x in c["notes"])
                   + "</ul></details>")
    out.append("</section>")
    return "\n".join(out)


def render_page(title: str, folder: Path, cs: list) -> str:
    e = html.escape
    head = (f"<p>{e(title)}: {len(cs)} open card{'' if len(cs) == 1 else 's'}. Run each card in its app, save the file "
            "in the film's <code>drop/</code> folder under the name on the card, then run:</p>"
            + _block_html("Command", runnable(f"si01.py make --film {arg(folder)}"), "top-make")) if cs else \
        f"<p>{e(title)}: no open paste cards. Every paste order is done, or none was written.</p>"
    body = "\n".join(render_card_html(c) for c in cs)
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>Paste cards: {e(title)}</title>\n<style>{CSS}</style>\n</head>\n<body>\n<main>\n"
            f"<h1>Paste cards</h1>\n{head}\n{body}\n</main>\n<script>{SCRIPT}</script>\n</body>\n</html>\n")


# ------------------------------------------------------------------ writing

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    # a temporary file of its own: a make in the studio and an agent's order or lock may write the same card at once
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:10]}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        replace(tmp, path)  # on Windows a page open in a browser can hold it for a moment
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path


def card_path(folder, ident: str) -> Path:
    return Path(folder) / "orders" / "cards" / f"{ident}.md"


def write(folder, order: dict) -> Path:
    """orders/cards/ID.md for one paste order."""
    return _write(card_path(folder, order["id"]), render_md(card(folder, order)))


def remove(folder, ident: str) -> None:
    try:
        card_path(folder, ident).unlink()
    except FileNotFoundError:
        pass


def is_open(order: dict) -> bool:
    return order.get("route") in PASTE and order.get("status", "draft") not in CLOSED


def _orders(folder: Path) -> list:
    """Every order file of the film whose id matches its file name, in file order."""
    out = []
    for p in sorted((folder / "orders").glob("*.json")):
        if p.name.startswith("."):  # macOS writes ._NAME beside files on some drives: never an order
            continue
        try:
            order = read_json(p)
        except Problem:
            continue
        if isinstance(order, dict) and order.get("id") and order["id"] == p.stem:
            out.append(order)
    return out


def _page_text(folder: Path, cs: list) -> str:
    try:
        film_doc = read_json(folder / "film.json", default={})
    except Problem:
        film_doc = {}
    title = (film_doc.get("title") if isinstance(film_doc, dict) else "") or folder.name
    return render_page(title, folder, cs)


def page(folder) -> Path:
    """orders/cards.html with every open paste card of the film."""
    folder = Path(folder)
    cs = [card(folder, o) for o in _orders(folder) if is_open(o)]
    return _write(folder / "orders" / "cards.html", _page_text(folder, cs))


def _same(path: Path, text: str) -> bool:
    try:
        return path.read_text(encoding="utf-8") == text
    except OSError:
        return False


def sync(folder) -> dict:
    """Make every paste card follow its order as it is now. For each open paste order whose card is missing or shows
    something else (its order changed after the card was written, by hand or by the kit), write the card again; for
    an order that no longer goes by paste, remove its card; then write cards.html again when what it shows changed.
    Cards of done and failed paste orders are left as they are. Returns {"written": [order ids], "removed": [order
    ids], "page": the page's path when it was written, else "", "files": [every path written]}."""
    folder = Path(folder)
    written, removed, files, cs = [], [], [], []
    for order in _orders(folder):
        path = card_path(folder, order["id"])
        if is_open(order):
            c = card(folder, order)
            cs.append(c)
            text = render_md(c)
            if not _same(path, text):
                files.append(str(_write(path, text)))
                written.append(order["id"])
        elif order.get("route") not in PASTE and path.exists():
            remove(folder, order["id"])
            removed.append(order["id"])
    html_path = folder / "orders" / "cards.html"
    page_written = ""
    if cs or html_path.exists():
        text = _page_text(folder, cs)
        if not _same(html_path, text):
            page_written = str(_write(html_path, text))
            files.append(page_written)
    return {"written": written, "removed": removed, "page": page_written, "files": files}
