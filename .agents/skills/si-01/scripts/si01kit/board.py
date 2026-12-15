"""`si01.py board`: the board sheet, to look at the whole board at once.

It writes board.html in the film folder: every shot as a card, in the film's order and grouped by section, with its
picture (its still, else a frame of its take, cropped to the film's frame the way the cut crops it), its id, times,
length, kind, camera, the words sung over it, its scene and action, three frames of its take (where the cut enters
it, its middle and its last frame), and the files it uses. A shot whose pick is missing or stale carries a mark that
says why, and the top of the page lists every one. The page needs no network and no script: its pictures sit in
board/ beside it, by relative path, so the folder can be shared or printed (landscape, four cards a row).

The same board, drawn as pictures for an agent that can see them: board/board-1.jpg and on, nine shots a page for a
wide film, each tile labelled with the shot's id, times, kind, words and scene, and its marks.

Missing: a shot with no still (a still shot) or no take (a moving shot), and a pick whose file is gone.
Stale, read from the folder:
- a take made from another still than the one picked now (its order's first frame or reference still);
- a take shorter than its shot needs from its enter frame (the cut holds its last frame);
- a take made for another kind of shot (a plain take on a sung shot, a sung take on a talking or plain shot);
- a still or take whose order's prompt no longer holds the shot's scene or action (the board changed after it);
- a pick made after the person's yes on the picks.
Notes: a pick made after the cut (the cut is older), a still the cut crops by more than 2 percent, a still shot's
unused take.

Thumbnails are named after what they show, so a second run reuses them and drops the ones no card uses.
--open opens the page in the browser.
"""

from __future__ import annotations

import base64
import datetime as _dt
import functools
import hashlib
import html
import os
import re
import shutil
import sys
import tempfile
import urllib.parse
import webbrowser
from pathlib import Path

from . import checks, cut, film, media
from .out import Problem, arg, done, now, read_json

THUMB_W = 640            # the width of a card's picture in board/
TAKE_W = 320             # the width of each of a take's three frames
SHEET_W = 1640           # the width of a board picture for an agent
SHEET_MARGIN = 16
SHEET_PAD = 12
SHEET_HEAD = 64
SHEET_BAND = 152         # the text under each tile of a board picture
CROP_NOTE = 0.02         # a still the cut crops by more than this share gets a note
LEVELS = ("missing", "stale", "note")
OWN = re.compile(r"^(?:.+-(?:still|frame|take)-[0-9a-f]{10}\.jpg|board-\d+\.jpg)$")  # files this module writes
KIND_WORDS = {"still": "a still shot", "shot": "a moving shot", "sung": "sung", "talk": "a talking shot"}
MADE_AS = {"take": "a plain take, with closed lips", "sung": "a sung take", "talk": "a talking take"}


# ------------------------------------------------------------------ small helpers

def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _clean(text) -> str:
    return " ".join(str(text or "").split())


def _sec(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def clock(t: float, places: int = 2) -> str:
    """Seconds as m:ss.cc, the way the word list and a player show them."""
    unit = 10 ** places
    total = int(round(max(0.0, float(t)) * unit))
    m, rest = divmod(total, 60 * unit)
    return f"{m}:{rest / unit:0{3 + places}.{places}f}"


def _plural(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _join(items: list) -> str:
    items = [str(x) for x in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _same_words(a, b) -> bool:
    """Two texts with the same words, whatever their punctuation and case."""
    def words(t):
        return re.sub(r"[^\w\s]", "", str(t or "").lower()).split()
    return words(a) == words(b)


def _cut_text(text: str, chars: int) -> str:
    text = _clean(text)
    return text if len(text) <= chars else text[: max(1, chars - 3)].rstrip() + "..."


def _file(folder: Path, rel: str) -> Path | None:
    return (folder / rel) if rel and (folder / rel).is_file() else None


def _sidecar(path: Path) -> dict:
    """What make wrote beside a saved file (ID-N.json): its order, stage and time. Empty when there is none."""
    side = path.with_suffix(".json")
    if not side.is_file():
        return {}
    try:
        rec = read_json(side, default={})
    except Problem:
        return {}
    return rec if isinstance(rec, dict) else {}


def _when(text) -> float | None:
    try:
        return _dt.datetime.fromisoformat(str(text)).timestamp()
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ the page every sheet shares

@functools.lru_cache(maxsize=1)
def _font_faces() -> str:
    """The kit's Archivo, embedded, so the page looks like the site with no network."""
    here = Path(__file__).resolve().parent.parent / "fonts"
    faces = []
    for name, weight in (("Archivo-SemiBold.ttf", "300 650"), ("Archivo-Bold.ttf", "651 900")):
        p = here / name
        if p.is_file():
            data = base64.b64encode(p.read_bytes()).decode("ascii")
            faces.append(f'@font-face{{font-family:"Archivo";font-style:normal;font-weight:{weight};'
                         f'src:url(data:font/ttf;base64,{data}) format("truetype");}}')
    return "\n".join(faces)


BASE_CSS = """
:root{color-scheme:light dark;--paper:#f5f3ec;--sheet:#fff;--paper-2:#ebe8de;--ink:#1f212f;--ink-2:#55566a;
--ink-3:#66625a;--rule:#ddd8ca;--crimson:#86111d;--brass:#916444;--band:#14151e;--band-line:#2a2c3f;--bone:#f4eee4;
--bone-2:#b5ab9b;--bone-3:#8a8172;--brass-lit:#c4956b;--signal:#ff4d5e;--missing:#a32433;--stale:#c4956b;
--mono:"JetBrains Mono",ui-monospace,"SFMono-Regular",Menlo,Consolas,"DejaVu Sans Mono",monospace;
--body:"Archivo",system-ui,-apple-system,"Segoe UI",sans-serif;--gutter:clamp(16px,3.4vw,44px)}
@media (prefers-color-scheme:dark){:root:not(.paper){--paper:#0b0c12;--sheet:#14151e;--paper-2:#1f212f;--ink:#f4eee4;
--ink-2:#b5ab9b;--ink-3:#958d7e;--rule:#2a2c3f;--crimson:#ff4d5e;--brass:#c4956b}}
:root.night{--paper:#0b0c12;--sheet:#14151e;--paper-2:#1f212f;--ink:#f4eee4;--ink-2:#b5ab9b;--ink-3:#958d7e;
--rule:#2a2c3f;--crimson:#ff4d5e;--brass:#c4956b}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 var(--body);-webkit-font-smoothing:antialiased}
img{display:block;max-width:100%;height:auto}
a{color:inherit;text-decoration-color:var(--crimson);text-decoration-thickness:1.5px;text-underline-offset:3px}
a:hover{color:var(--crimson)}
h1,h2,h3{margin:0;line-height:1.1;font-weight:800}
p{margin:0}
code,pre,.mono{font-family:var(--mono);font-size:.86em}
.top{background:var(--band);color:var(--bone);padding:26px var(--gutter) 24px;border-bottom:4px solid var(--missing)}
.top a{text-decoration-color:var(--signal)}
.kicker{font:600 12px/1 var(--mono);letter-spacing:.16em;text-transform:uppercase;color:var(--signal);margin-bottom:10px}
.top h1{font-size:clamp(28px,4.2vw,48px);letter-spacing:-.02em;font-stretch:110%}
.lede{margin-top:10px;max-width:76ch;color:var(--bone-2)}
.top code,.top pre{color:var(--bone)}
main{padding:22px var(--gutter) 56px}
@media print{
 :root,:root.night{--paper:#fff;--sheet:#fff;--paper-2:#f1efe8;--ink:#111;--ink-2:#333;--ink-3:#555;--rule:#bbb;
 --crimson:#86111d;--brass:#7a5232}
 body{font-size:10.5px}
 .top{background:#fff;color:#111;border-bottom:2px solid #111;padding:0 0 10px}
 .top .lede,.top code{color:#333}
 .kicker{color:#86111d}
 main{padding:10px 0 0}
 a{text-decoration:none}
 *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
}
"""


def page(title: str, body: str, css: str = "", night: bool = False) -> str:
    """A whole self-contained page in the site's colours and fonts: no script, no network."""
    theme = ' class="night"' if night else ""
    return ("<!doctype html>\n"
            f'<html lang="en"{theme}>\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{esc(title)}</title>\n<style>\n{_font_faces()}\n{BASE_CSS}\n{css}\n</style>\n</head>\n"
            f"<body>\n{body}\n</body>\n</html>\n")


# ------------------------------------------------------------------ each shot's card: its facts and its marks

def _words_over(smap: dict, a: float, b: float, eps: float = 0.0) -> str:
    """The words sung from a to b: every map word that starts inside the shot (a word starting within eps, one
    frame, before a cut is the later shot's), else the lines over it."""
    words = [w for w in smap.get("words") or [] if isinstance(w, dict) and isinstance(w.get("start"), (int, float))
             and film.starts_in(float(w["start"]), a, b, eps) and str(w.get("w") or "").strip()]
    if words:
        return " ".join(str(w["w"]).strip() for w in sorted(words, key=lambda w: float(w["start"])))
    return film.sung_over(smap.get("lines"), a, b, eps)


def _still_of(order: dict | None) -> str:
    """The still a take's order was made from: its first frame, or its reference picture from stills/."""
    for a in (order or {}).get("attach") or []:
        f = str(a.get("file") or "") if isinstance(a, dict) else ""
        if f and (a.get("role") == "first_frame" or (a.get("role") == "reference" and f.startswith("stills/"))):
            return f
    return ""


def _in_prompt(text: str, order: dict | None) -> bool | None:
    """Whether the shot's text is in its order's prompt as the order wrote it. None when it cannot be told."""
    prompt = _clean((order or {}).get("prompt"))
    text = _clean(text)
    if not prompt or not text:
        return None
    return text in prompt


_YES_CACHE: dict = {}  # the picks lock's state, by the lock and the picks' names, sizes and times


def _picks_yes(folder: Path, data: dict) -> dict | None:
    """The person's yes on the picks, as the marks read it: None while it still covers every pick; else the files it
    covered, when it was given, and whether only file times can tell what changed (no pick is new since it). A pick
    not in the yes is new since it; when every pick was in it, a file was replaced in place, and only its time can
    tell which (a copied folder gives every file a new time, so times are the last resort)."""
    yes = (data.get("locks") or {}).get("picks")
    if not isinstance(yes, dict):
        return None
    shots = [s for s in data.get("shots") or [] if isinstance(s, dict)]
    now_picked = {str(s.get(k) or "").strip() for s in shots for k in ("still", "take")} - {""}
    files = []
    for rel in sorted(now_picked):
        try:
            st = (Path(folder) / rel).stat()
            files.append((rel, st.st_size, st.st_mtime_ns))
        except OSError:
            files.append((rel, -1, -1))
    key = (str(Path(folder).resolve()), str(yes.get("hash")), tuple(files))
    if key not in _YES_CACHE:  # the lock's hash reads every picked file: once per state, not once per shot
        if len(_YES_CACHE) > 64:
            _YES_CACHE.clear()
        _YES_CACHE[key] = film.lock_state(folder, data, "picks")
    if _YES_CACHE[key] != "stale":
        return None
    covered = set(yes.get("files") or [])
    return {"files": covered, "at": _when(yes.get("at")), "by_time": now_picked <= covered}


def _marks(folder: Path, data: dict, s: dict, card: dict, orders: dict, fps: float, cut_time: float | None,
           picks_yes: dict | None) -> list:
    """Every mark of one shot: [(level, short words, the reason)], level missing, stale or note. card holds the
    shot's id, kind, start, end, still, take and enter, and where known take_seconds, crop and still_size; orders maps
    order ids to orders; picks_yes is _picks_yes(); a caller that passes the yes as film.json holds it (with no
    "by_time") gets it read the same way."""
    if picks_yes is not None and "by_time" not in picks_yes:
        picks_yes = _picks_yes(folder, data)
    out: list = []
    kind = card["kind"]
    moving = kind in film.TAKE_KINDS
    still, take = card["still"], card["take"]
    still_p, take_p = _file(folder, still), _file(folder, take)
    if still and not still_p:
        out.append(("missing", "still gone", f"its still {still} is not there; pick it again"))
    if take and not take_p:
        out.append(("missing", "take gone", f"its take {take} is not there; pick it again"))
    if kind == "still" and not still:
        out.append(("missing", "no still", "no still yet" + ("; its take's frame stands in" if take_p else "")))
    if moving and not take:
        out.append(("missing", "no take", "no take yet" if still else "no still and no take yet"))

    still_rec = _sidecar(still_p) if still_p else {}
    take_rec = _sidecar(take_p) if take_p else {}
    still_order = orders.get(str(still_rec.get("order") or ""))
    take_order = orders.get(str(take_rec.get("order") or ""))
    take_stage = str(take_rec.get("stage") or (take_order or {}).get("stage") or "")
    if take_p and moving and take_stage in MADE_AS and film.TAKE_ORDER.get(kind) != take_stage:
        out.append(("stale", "wrong kind", f"its take was made as {MADE_AS[take_stage]}, and the shot is "
                                           f"{KIND_WORDS.get(kind, kind)}: order its {film.TAKE_ORDER[kind]} take"))
    made_from = _still_of(take_order)
    if take_p and still and made_from and (folder / made_from).resolve() != (folder / still).resolve():
        out.append(("stale", "old still", f"its take was made from {made_from}, and its still is now {still}"))
    changed = []
    if still_order and str(still_rec.get("stage") or still_order.get("stage")) == "still" \
            and _in_prompt(s.get("scene"), still_order) is False:
        changed.append(f"its still ({still_order.get('id')})")
    if take_order and take_stage in MADE_AS and _in_prompt(s.get("scene"), take_order) is False:
        changed.append(f"its take ({take_order.get('id')})")
    if changed:
        out.append(("stale", "scene changed", f"its scene changed after {_join(changed)} {'was' if len(changed) == 1 else 'were'} ordered"))
    if take_order and take_stage in MADE_AS and _in_prompt(s.get("action"), take_order) is False:
        out.append(("stale", "action changed", f"its action changed after its take ({take_order.get('id')}) was ordered"))
    if take_p and moving and card.get("take_seconds") is not None:
        need = card["end"] - card["start"] + card["enter"] / fps
        have = card["take_seconds"]
        if have + 0.5 / fps < need:
            out.append(("stale", "too short", f"its take runs {have:.2f} s and the shot needs {need:.2f} s"
                                              + (f" from frame {card['enter']}" if card["enter"] else "")
                                              + ": the cut holds its last frame"))
    if picks_yes is not None:
        yes_files, yes_at = picks_yes["files"], picks_yes["at"]
        after = [name for name, rel, p in (("still", still, still_p), ("take", take, take_p)) if p and
                 (rel not in yes_files or (picks_yes["by_time"] and yes_at is not None
                                           and p.stat().st_mtime > yes_at + 1))]
        if after:
            out.append(("stale", "not approved", f"its {_join(after)} changed after the person's yes on the picks"))
    if cut_time is not None:
        newer = [name for name, p in (("still", still_p), ("take", take_p)) if p and p.stat().st_mtime > cut_time]
        if newer:
            out.append(("note", "after the cut", f"its {_join(newer)} was picked after cut/cut.mp4 was made: cut again"))
    if card.get("crop", 0) > CROP_NOTE:
        out.append(("note", "cropped", f"the cut crops {card['crop']:.0%} of its still ({card['still_size']})"))
    if kind == "still" and take_p and still_p:
        out.append(("note", "take unused", "it is a still shot, so the cut holds its still and not its take"))
    return out


def _card(folder: Path, data: dict, s: dict, smap: dict, frame: tuple, lines: list) -> dict:
    sid = str(s.get("id") or "").strip()
    a, b = _sec(s.get("start")), _sec(s.get("end"))
    kind = str(s.get("kind") or "shot").strip()
    section = _clean(s.get("section")) or film.section_at(smap.get("sections"), a, b)
    says = [str(x.get("line") or "") for x in lines if str(x.get("shot") or "") == sid and x.get("line")]
    enter = max(0, int(_sec(s.get("enter"))))
    card = {"id": sid, "start": a, "end": b, "kind": kind, "section": section, "camera": _clean(s.get("camera")),
            "framing": _clean(s.get("framing")), "scene": _clean(s.get("scene")), "action": _clean(s.get("action")),
            "line": _clean(s.get("line")), "says": " / ".join(_clean(x) for x in says),
            "words": _clean(_words_over(smap, a, b, 1.0 / film.frame_rate(data))), "still": str(s.get("still") or "").strip(),
            "take": str(s.get("take") or "").strip(), "enter": enter, "keep_audio": bool(s.get("keep_audio")),
            "cast": [str(x) for x in s.get("cast") or []], "place": _clean(s.get("place")), "source": s.get("source")}
    fw, fh = frame
    still_p = _file(folder, card["still"])
    if still_p:
        try:
            inf = media.info(still_p)
            w, h = int(inf.get("width") or 0), int(inf.get("height") or 0)
        except Problem:
            w = h = 0
        if w and h:
            card["still_size"] = f"{w}x{h}"
            a_pic, a_film = w / h, fw / fh
            card["crop"] = 1 - min(a_pic, a_film) / max(a_pic, a_film)
    take_p = _file(folder, card["take"])
    if take_p:
        try:
            inf = media.info(take_p)
            card["take_seconds"] = float(inf.get("vduration") or inf.get("duration") or 0.0) or None
        except Problem:
            card["take_seconds"] = None
    return card


# ------------------------------------------------------------------ pictures: thumbnails and the take's frames

def _digest(src: Path, *parts) -> str:
    st = src.stat()
    key = "|".join([src.as_posix(), str(st.st_size), str(st.st_mtime_ns), PIX] + [str(p) for p in parts])
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


# Every picture in board/ has this one pixel format, so ffmpeg reads a page's pictures as one stream without
# rebuilding its filters between them (a rebuild would restart the page's grid).
PIX = "yuvj420p"


def _fill(w: int, h: int) -> list:
    """Scale to fill w x h and crop at the centre, as the cut fills the frame."""
    return [f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=bicubic", f"crop={w}:{h}", "setsar=1",
            f"format={PIX}"]


def _facts(src) -> dict:
    """media.info, or nothing when ffprobe cannot read the file."""
    try:
        return media.info(src)
    except Problem:
        return {}


def _grab(src: Path, out: Path, vf: list, what: str) -> bool:
    try:
        media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src), "-map", "0:v:0",
                   "-vf", ",".join(vf), "-frames:v", "1", "-q:v", "3", "-update", "1"] + media.strip_meta() + [str(out)],
                  what=what)
    except Problem:
        return False
    return out.is_file() and out.stat().st_size > 0


def _pictures(folder: Path, card: dict, frame: tuple, rate: str, fps: float, keep: set, notes: list) -> None:
    """The card's picture (its still, else its take's frame at enter) and its take's three frames, in board/."""
    pics = folder / "board"
    pics.mkdir(parents=True, exist_ok=True)
    fw, fh = frame
    tw, th = THUMB_W, max(2, int(round(THUMB_W * fh / fw / 2)) * 2)
    sw, sh = TAKE_W, max(2, int(round(TAKE_W * fh / fw / 2)) * 2)
    sid = re.sub(r"[^A-Za-z0-9._-]+", "-", card["id"]) or "shot"
    still_p, take_p = _file(folder, card["still"]), _file(folder, card["take"])
    take_frames = int(round((card.get("take_seconds") or 0.0) * fps))
    if still_p:
        black = cut.clear_black(_facts(still_p))  # see-through parts as the cut shows them
        out = pics / f"{sid}-still-{_digest(still_p, tw, th, *black)}.jpg"
        if out.is_file() or _grab(still_p, out, black + _fill(tw, th), f"drawing the board picture of {card['id']}"):
            card["pic"], card["pic_from"] = out, "still"
            keep.add(out.name)
        else:
            notes.append(f"ffmpeg could not read {card['still']}, so {card['id']} shows no picture.")
    elif take_p and take_frames:
        k = min(card["enter"], take_frames - 1)
        out = pics / f"{sid}-frame-{_digest(take_p, tw, th, rate, k)}.jpg"
        vf = [f"fps={rate}", f"select='eq(n,{k})'"] + _fill(tw, th)
        if out.is_file() or _grab(take_p, out, vf, f"drawing the board picture of {card['id']}"):
            card["pic"], card["pic_from"] = out, f"its take's frame {k}"
            keep.add(out.name)
    if take_p and take_frames and card["kind"] in film.TAKE_KINDS:
        n = max(1, cut.frame_of(card["end"], fps) - cut.frame_of(card["start"], fps))
        ks = sorted({min(take_frames - 1, k) for k in (card["enter"], card["enter"] + (n - 1) // 2, card["enter"] + n - 1)})
        out = pics / f"{sid}-take-{_digest(take_p, sw, sh, rate, ks)}.jpg"
        pick = "+".join(f"eq(n,{k})" for k in ks)
        vf = [f"fps={rate}", f"select='{pick}'"] + _fill(sw, sh) + [f"tile={len(ks)}x1:padding=4:color={checks.colour('navy')}"]
        if out.is_file() or _grab(take_p, out, vf, f"drawing the take frames of {card['id']}"):
            card["take_pic"], card["take_ks"] = out, ks
            keep.add(out.name)


# ------------------------------------------------------------------ the board as pictures, for an agent

def _sheet_layout(fw: int, fh: int) -> tuple:
    aspect = fw / fh
    cols, rows = (3, 3) if aspect >= 1.2 else (4, 3) if aspect >= 0.8 else (5, 2)
    tile_w = (SHEET_W - 2 * SHEET_MARGIN - (cols - 1) * SHEET_PAD) // cols // 2 * 2
    pic_h = max(2, int(round(tile_w / aspect / 2)) * 2)
    return cols, rows, tile_w, pic_h


def _sheets(folder: Path, data: dict, cards: list, frame: tuple, keep: set, notes: list | None = None) -> list:
    """board/board-N.jpg: the board as pictures, nine shots a page for a wide film, each labelled. When this ffmpeg
    cannot draw text the pages have no labels, and a sentence in notes says so."""
    fw, fh = frame
    unlabelled: list = []
    cols, rows, tile_w, pic_h = _sheet_layout(fw, fh)
    per = cols * rows
    pages = [cards[i:i + per] for i in range(0, len(cards), per)]
    out_files = []
    title = _clean(data.get("title")) or folder.name
    big, mid, small = 30, 21, 19
    chars = int((tile_w - 24) / (checks.MONO_EM * mid))
    chars_small = int((tile_w - 24) / (checks.MONO_EM * small))
    tmp = Path(tempfile.mkdtemp(prefix="si01-board-"))
    try:
        blank = tmp / "blank.jpg"
        media.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                   f"color=c={checks.colour('deep')}:s={THUMB_W}x{max(2, int(round(THUMB_W * fh / fw / 2)) * 2)}:d=1",
                   "-vf", f"format={PIX}", "-frames:v", "1", "-q:v", "3", "-update", "1", str(blank)],
                  what="drawing an empty tile")
        for p, group in enumerate(pages, 1):
            seq = tmp / f"page{p}"
            seq.mkdir()
            labels, head = checks.Labels(tmp), checks.Labels(tmp)
            for i, c in enumerate(group):
                shutil.copyfile(c.get("pic") or blank, seq / f"{i:03d}.jpg")
                on = f"eq(n,{i})"
                y = pic_h + 12
                labels.add(c["id"], 12, y, big, checks.colour("bone"), kind="bold", enable=on)
                id_w = int(len(c["id"]) * checks.BOLD_EM * big) + 22
                labels.add(f"{clock(c['start'])} to {clock(c['end'])} · {c['end'] - c['start']:.2f} s", 12 + id_w,
                           y + 8, mid, checks.colour("bone2"), enable=on)
                facts = " · ".join(x for x in (c["kind"], c["camera"], c["section"]) if x)
                labels.add(_cut_text(facts, chars), 12, y + 46, mid, checks.colour("brass"), enable=on)
                if c["words"] or c["says"]:
                    said = c["words"] or c["says"]
                    labels.add(_cut_text(f'"{said}"', chars), 12, y + 78, mid, checks.colour("bone"), enable=on)
                labels.add(_cut_text(c["scene"] or "no scene yet", chars_small), 12, y + 110, small,
                           checks.colour("bone3"), enable=on)
                if not c.get("pic"):
                    labels.add("no picture yet", f"(w-tw)/2", pic_h // 2 - 12, mid, checks.colour("bone3"), enable=on)
                my = 10
                shown = sorted(c["marks"], key=lambda m: LEVELS.index(m[0]))
                if len(shown) > 4:
                    shown = shown[:3] + [("note", f"+{len(shown) - 3} more", "")]
                for level, short, _ in shown:
                    fill = checks.colour("dark") if level == "stale" else checks.colour("bone")
                    box = {"missing": checks.colour("crimson"), "stale": checks.colour("brass"),
                           "note": checks.colour("navy", 0.86)}[level]
                    labels.add(short.upper(), 16, my + 6, small, fill, box=box, border=6, enable=on)
                    my += small + 22
            first, last = group[0]["id"], group[-1]["id"]
            head.add(title, SHEET_MARGIN, 16, 30, checks.colour("bone"), kind="bold")
            right = f"board · page {p} of {len(pages)} · {first} to {last} of {_plural(len(cards), 'shot')}"
            head.add(right, f"w-tw-{SHEET_MARGIN}", 24, 20, checks.colour("bone2"))
            out = folder / "board" / f"board-{p}.jpg"
            used_rows = -(-len(group) // cols)  # a short last page has no empty rows
            # the image sequence reads every % in its name: a % in the temporary folder's own name is doubled
            pattern = str(seq).replace("%", "%%") + os.sep + "%03d.jpg"
            drawn = checks.draw(["-reinit_filter", "0", "-framerate", "1", "-start_number", "0", "-i", pattern],
                        [f"scale={tile_w}:{pic_h}:flags=bicubic", "setsar=1",
                         f"pad={tile_w}:{pic_h + SHEET_BAND}:0:0:color={checks.colour('navy')}", labels,
                         f"tile={cols}x{used_rows}:padding={SHEET_PAD}:margin={SHEET_MARGIN}:color={checks.colour('deep')}",
                         f"pad=iw:ih+{SHEET_HEAD}:0:{SHEET_HEAD}:color={checks.colour('navy')}", head,
                         f"drawbox=x=0:y={SHEET_HEAD - 4}:w=iw:h=4:color={checks.colour('crimson')}:t=fill"],
                        out, f"drawing board page {p}", ["-q:v", "3"])
            if not drawn:
                unlabelled.append(out.name)
            keep.add(out.name)
            out_files.append(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if unlabelled and notes is not None:
        notes.append(media.no_text(f"{_join(['board/' + n for n in unlabelled])} "
                                   f"{'have' if len(unlabelled) > 1 else 'has'} no labels", need="drawtext"))
    return out_files


# ------------------------------------------------------------------ board.html

PAGE_CSS = """
.stats{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.stat{border:1px solid var(--band-line);border-radius:3px;padding:5px 10px;font:13px/1.3 var(--mono);color:var(--bone-2)}
.stat b{color:var(--bone);font-weight:600}
.stat.bad{border-color:var(--missing);color:var(--bone)}
.stat.warn{border-color:var(--stale);color:var(--bone)}
.issues{margin-top:18px;display:grid;gap:10px;max-width:120ch}
.issues h2{font-size:13px;font-family:var(--mono);font-weight:600;letter-spacing:.12em;text-transform:uppercase}
.issues ul{margin:6px 0 0;padding-left:18px}
.issues li{margin:2px 0}
.issues .missing h2{color:var(--signal)} .issues .stale h2{color:var(--brass-lit)} .issues .note h2{color:var(--bone-2)}
.legend{margin-top:16px;display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--bone-2)}
.part{display:flex;align-items:baseline;gap:12px;margin:30px 0 12px;padding-bottom:6px;border-bottom:2px solid var(--ink)}
.part:first-child{margin-top:4px}
.part h2{font-size:22px;letter-spacing:-.01em;text-transform:capitalize}
.part span{font:13px var(--mono);color:var(--ink-2)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
.card{background:var(--sheet);border:1px solid var(--rule);border-radius:4px;overflow:hidden;display:flex;
 flex-direction:column;break-inside:avoid;page-break-inside:avoid}
.card.missing{border-color:var(--missing);box-shadow:inset 0 4px 0 var(--missing)}
.card.stale{border-color:var(--stale);box-shadow:inset 0 4px 0 var(--stale)}
.pic{position:relative;background:#0b0c12;aspect-ratio:var(--aspect)}
.pic img{width:100%;height:100%;object-fit:cover}
.pic .none{position:absolute;inset:0;display:grid;place-items:center;color:var(--bone-3);font:13px var(--mono)}
.pic .from{position:absolute;right:8px;bottom:8px;font:11px var(--mono);color:var(--bone);background:rgba(20,21,30,.8);
 padding:2px 6px;border-radius:2px}
.marks{position:absolute;left:8px;top:8px;display:flex;flex-wrap:wrap;gap:4px;max-width:calc(100% - 16px)}
.mark{font:700 11px/1.2 var(--mono);letter-spacing:.06em;text-transform:uppercase;padding:4px 7px;border-radius:2px}
.mark.missing{background:var(--missing);color:#f5f3ec}
.mark.stale{background:var(--stale);color:#140d04}
.mark.note{background:rgba(20,21,30,.86);color:#f4eee4}
.body{padding:10px 12px 12px;display:flex;flex-direction:column;gap:7px;flex:1}
.head{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.id{font-size:21px;font-weight:800;letter-spacing:-.01em}
.time{font:13px var(--mono);color:var(--ink-2)}
.chips{display:flex;flex-wrap:wrap;gap:5px}
.chips span{font:12px/1.4 var(--mono);border:1px solid var(--rule);border-radius:2px;padding:0 6px;color:var(--ink-2)}
.chips .kind{border-color:var(--ink);color:var(--ink)}
.words{border-left:3px solid var(--crimson);padding-left:9px;font-weight:700}
.words.says{border-left-color:var(--brass)}
.scene{color:var(--ink)}
.action{color:var(--ink-2);font-size:14px}
.label{font:600 10.5px var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--ink-3);margin-right:6px}
.why{margin:0;padding-left:16px;font-size:13.5px}
.why li.missing::marker{color:var(--missing)} .why li.stale::marker{color:var(--stale)}
.why li.missing{color:var(--missing)}
.take{margin:2px 0 0}
.take img{width:100%;border-radius:2px;background:#0b0c12}
.take figcaption{display:grid;grid-template-columns:repeat(var(--n),1fr);font:11px var(--mono);color:var(--ink-3);
 margin-top:3px}
.files{margin-top:auto;padding-top:6px;border-top:1px dashed var(--rule);font:11.5px/1.5 var(--mono);color:var(--ink-3);
 overflow-wrap:anywhere}
.files a{color:var(--ink-2)}
.foot{margin-top:28px;font-size:13px;color:var(--ink-2);max-width:100ch}
@media print{
 @page{size:A4 landscape;margin:9mm}
 .grid{grid-template-columns:repeat(4,1fr);gap:7px}
 .card{border-color:#999}
 .stat,.stat.bad,.stat.warn{color:#333;border-color:#999}.stat b{color:#111}.stat.warn{border-color:#7a5232}
 .legend{color:#333}
 .issues .missing h2{color:#86111d}.issues .stale h2{color:#7a5232}.issues .note h2{color:#333}
 .part{margin:14px 0 8px;break-after:avoid}
 .id{font-size:16px}
 .body{padding:6px 7px 7px;gap:4px}
 .action,.why{font-size:10px}
 .foot{display:none}
}
"""


def _rel_url(folder: Path, path: Path | str) -> str:
    """A file in the film folder as a link relative to board.html, quoted for an attribute."""
    rel = film.rel(folder, path) if isinstance(path, Path) else str(path)
    return esc(urllib.parse.quote(rel))


def _card_html(folder: Path, c: dict) -> str:
    levels = {m[0] for m in c["marks"]}
    state = "missing" if "missing" in levels else "stale" if "stale" in levels else ""
    marks = "".join(f'<span class="mark {m[0]}">{esc(m[1])}</span>' for m in c["marks"])
    if c.get("pic"):
        full = c["still"] if c.get("pic_from") == "still" else c["take"]
        pic = (f'<a href="{_rel_url(folder, full)}"><img src="{_rel_url(folder, c["pic"])}" alt="{esc(c["id"])}: '
               f'{esc(c["pic_from"])}" loading="lazy"></a>')
        if c.get("pic_from") != "still":
            pic += f'<span class="from">{esc(c["pic_from"])}</span>'
    else:
        pic = '<div class="none">no picture yet</div>'
    chips = [f'<span class="kind">{esc(c["kind"])}</span>']
    chips += [f"<span>{esc(x)}</span>" for x in (c["camera"], c["framing"]) if x]
    if c["enter"]:
        chips.append(f"<span>enter {c['enter']}</span>")
    if c["keep_audio"]:
        chips.append("<span>keeps its sound</span>")
    others = [x for x in c["cast"] if x != film.HER]
    if film.HER not in c["cast"]:
        chips.append("<span>without her</span>")
    if others:
        chips.append(f"<span>with {esc(', '.join(others))}</span>")
    if c["place"]:
        chips.append(f"<span>at {esc(c['place'])}</span>")
    parts = [f'<div class="head"><span class="id">{esc(c["id"])}</span><span class="time">{clock(c["start"])} to '
             f'{clock(c["end"])} · {c["end"] - c["start"]:.2f} s</span></div>', f'<div class="chips">{"".join(chips)}</div>']
    if c["words"]:
        parts.append(f'<p class="words">&ldquo;{esc(c["words"])}&rdquo;</p>')
    if c["kind"] in ("sung", "talk") and c["line"] and not _same_words(c["line"], c["words"]):  # what she sings in it
        parts.append(f'<p class="words says"><span class="label">line</span>{esc(c["line"])}</p>')
    if c["says"]:
        parts.append(f'<p class="words says"><span class="label">says</span>{esc(c["says"])}</p>')
    parts.append(f'<p class="scene"><span class="label">scene</span>{esc(c["scene"]) or "<em>not written yet</em>"}</p>')
    if c["action"]:
        parts.append(f'<p class="action"><span class="label">action</span>{esc(c["action"])}</p>')
    if c["marks"]:
        parts.append('<ul class="why">' + "".join(f'<li class="{m[0]}">{esc(m[2])}</li>' for m in c["marks"]) + "</ul>")
    if c.get("take_pic"):
        ks = c["take_ks"]
        names = ["enter", "middle", "last"] if len(ks) == 3 else [f"frame {k}" for k in ks]
        cap = "".join(f"<span>{esc(n)} {k}</span>" if not n.startswith("frame") else f"<span>{esc(n)}</span>"
                      for n, k in zip(names, ks))
        parts.append(f'<figure class="take" style="--n:{len(ks)}"><a href="{_rel_url(folder, c["take"])}">'
                     f'<img src="{_rel_url(folder, c["take_pic"])}" alt="{esc(c["id"])}: frames of its take" '
                     f'loading="lazy"></a><figcaption>{cap}</figcaption></figure>')
    files = []
    for name in ("still", "take"):
        if c[name]:
            ok = _file(folder, c[name]) is not None
            files.append(f'{name} <a href="{_rel_url(folder, c[name])}">{esc(c[name])}</a>' if ok else
                         f"{name} {esc(c[name])} (not there)")
    strip = folder / "takes" / f"{Path(c['take']).stem}-strip.jpg" if c["take"] else None
    if strip is not None and strip.is_file():
        files.append(f'<a href="{_rel_url(folder, strip)}">take strip</a>')
    mouth = folder / "takes" / f"{c['id']}-mouth.jpg"
    if mouth.is_file():
        files.append(f'<a href="{_rel_url(folder, mouth)}">mouth strip</a>')
    src = c.get("source")
    if isinstance(src, dict) and src.get("file"):
        how = ", ".join(f"{k} {v}" for k, v in src.items() if k in ("crop", "frame") and v not in (None, ""))
        files.append(f"from {esc(src['file'])}" + (f" ({esc(how)})" if how else ""))
    elif isinstance(src, str) and src.strip():
        files.append(f"from {esc(src)}")
    if files:
        parts.append(f'<div class="files">{" · ".join(files)}</div>')
    marks = f'<div class="marks">{marks}</div>' if marks else ""
    return (f'<article class="card {state}" id="{esc(c["id"])}"><div class="pic">{pic}{marks}</div>'
            f'<div class="body">{"".join(parts)}</div></article>')


def _html(folder: Path, data: dict, cards: list, board_notes: list, sheets: list, frame: tuple) -> str:
    fw, fh = frame
    title = _clean(data.get("title")) or folder.name
    moving = [c for c in cards if c["kind"] in film.TAKE_KINDS]
    stills = sum(1 for c in cards if _file(folder, c["still"]))
    takes = sum(1 for c in moving if _file(folder, c["take"]))
    end = max((c["end"] for c in cards), default=0.0)
    song = _sec((data.get("song") or {}).get("duration"))
    counts = {lv: [c for c in cards if any(m[0] == lv for m in c["marks"])] for lv in LEVELS}
    stats = [f'<span class="stat"><b>{_plural(len(cards), "shot")}</b> · {clock(0)} to {clock(end)}'
             + (f" of {clock(song)}" if song else "") + "</span>",
             f'<span class="stat"><b>{stills} of {len(cards)}</b> with a still</span>',
             f'<span class="stat"><b>{takes} of {len(moving)}</b> moving shots with a take</span>']
    for name in ("story", "look", "board", "picks", "cut"):
        try:
            st = film.lock_state(folder, data, name)
        except Problem:
            st = "none"
        word = film.LOCK_WORDS.get(st, st)
        cls = " warn" if st == "stale" else ""
        stats.append(f'<span class="stat{cls}">{name}: <b>{esc(word)}</b></span>')
    issues = []
    for lv, head in (("missing", "Missing"), ("stale", "Stale"), ("note", "Notes")):
        rows = [f'<li><a href="#{esc(c["id"])}">{esc(c["id"])}</a>: {esc("; ".join(m[2] for m in c["marks"] if m[0] == lv))}</li>'
                for c in counts[lv]]
        rows += [f"<li>{esc(t)}</li>" for level, t in board_notes if level == lv]
        if rows:
            issues.append(f'<div class="{lv}"><h2>{head}</h2><ul>{"".join(rows)}</ul></div>')
    legend = ('<div class="legend"><span><span class="mark missing">missing</span> no pick yet, or its file is gone'
              '</span><span><span class="mark stale">stale</span> the pick no longer fits the shot</span>'
              '<span><span class="mark note">note</span> worth a look</span></div>')
    pics = ", ".join(f'<a href="{_rel_url(folder, p)}">{esc(film.rel(folder, p))}</a>' for p in sheets)
    map_page = folder / "song" / "map.html"
    see_map = (f' The sung words over the vocal, line by line: <a href="{_rel_url(folder, map_page)}">song/map.html</a>.'
               if map_page.is_file() else "")
    top = (f'<header class="top"><p class="kicker">Board · SI-01</p><h1>{esc(title)}</h1>'
           f'<p class="lede">Every shot in the film\'s order, with its picture as the cut frames it, the words sung over '
           f'it and its scene. Made {esc(now()[:16].replace("T", " "))}. Run si01.py board again after a change.'
           f"{see_map}</p>"
           f'<div class="stats">{"".join(stats)}</div>{legend}'
           + (f'<div class="issues">{"".join(issues)}</div>' if issues else "") + "</header>")
    aspect = f"{fw} / {fh}"
    body, group, key = [], [], None
    if not any(c["section"] for c in cards):  # no sections in the film: one grid, no headings
        body.append(f'<div class="grid" style="--aspect:{aspect}">'
                    + "".join(_card_html(folder, c) for c in cards) + "</div>")
        cards = []
    for c in cards:
        if c["section"] != key and group:
            body.append(_group(folder, key, group, aspect))
            group = []
        key = c["section"]
        group.append(c)
    if group:
        body.append(_group(folder, key, group, aspect))
    foot = (f'<p class="foot">The same board as pictures, for an agent that can see them: {pics}. Click a picture for '
            "its full-size file. Print this page (landscape) for a paper board.</p>") if sheets else ""
    return page(f"Board: {title}", top + "<main>" + "".join(body) + foot + "</main>", PAGE_CSS)


def _group(folder: Path, name: str, cards: list, aspect: str) -> str:
    a, b = cards[0]["start"], cards[-1]["end"]
    head = (f'<div class="part"><h2>{esc(name or "no section")}</h2><span>{clock(a)} to {clock(b)} · '
            f'{_plural(len(cards), "shot")}</span></div>')
    return head + f'<div class="grid" style="--aspect:{aspect}">' + "".join(_card_html(folder, c) for c in cards) + "</div>"


# ------------------------------------------------------------------ the command

def _board_notes(cards: list, song: float, fps: float) -> list:
    """Gaps and overlaps between shots, and the song's end with no shot: [(level, text)]."""
    out = []
    eps = 0.5 / fps
    if cards and cards[0]["start"] > eps:
        out.append(("note", f"No shot from {clock(0)} to {clock(cards[0]['start'])}: the cut is black there."))
    for p, n in zip(cards, cards[1:]):
        if n["start"] < p["end"] - eps:
            out.append(("missing", f"{n['id']} starts at {clock(n['start'])}, before {p['id']} ends at "
                                   f"{clock(p['end'])}: the cut refuses overlapping shots."))
        elif n["start"] > p["end"] + eps:
            out.append(("note", f"No shot from {clock(p['end'])} to {clock(n['start'])}, between {p['id']} and "
                                f"{n['id']}: the cut is black there."))
    if cards and song and cards[-1]["end"] < song - eps:
        out.append(("note", f"No shot from {clock(cards[-1]['end'])} to the song's end at {clock(song)}."))
    return out


# Browsers that draw inside the terminal: they show no pictures, so --open never starts one of these.
TEXT_BROWSERS = ("www-browser", "lynx", "w3m", "links", "elinks", "browsh")


def _open_page(path: Path) -> str:
    """Open board.html in the person's browser window and say what happened. Never a browser inside the terminal:
    with no display, as in a tmux pane or over ssh, Python's webbrowser falls back to lynx or w3m, which shows no
    pictures and holds the terminal until it is closed."""
    if os.name == "posix" and sys.platform != "darwin" and not (
            os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return ("This terminal has no display (a tmux pane or ssh, for example), so no browser opened: open the file "
                "yourself.")
    try:
        browser = webbrowser.get()
        words = str(getattr(browser, "name", "") or "").split()
        if words and os.path.basename(words[0]).lower().startswith(TEXT_BROWSERS):
            return "Only a text browser can be opened from this terminal, so open the file yourself in your browser."
        if browser.open(path.resolve().as_uri(), new=2):
            return "Opened it in the browser."
    except Exception:  # noqa: BLE001 - webbrowser.Error, or a browser that fails to start
        pass
    return "No browser could be opened from here: open the file yourself."


def cmd_board(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    shots = [s for s in data.get("shots") or [] if isinstance(s, dict) and str(s.get("id") or "").strip()]
    if not shots:
        raise Problem("The board is empty. Make the slots with: si01.py plan")
    width, height, fps, _, rate = cut.frame_spec(data)
    frame = (width, height)
    smap = read_json(folder / ((data.get("song") or {}).get("map") or "song/map.json"), default={})
    smap = smap if isinstance(smap, dict) else {}
    lines = [x for x in data.get("lines") or [] if isinstance(x, dict)]
    orders = {}
    for p in sorted((folder / "orders").glob("*.json")):
        if p.name.startswith("."):  # macOS writes ._NAME beside files on some drives: never an order
            continue
        try:
            o = read_json(p, default={})
        except Problem:
            continue
        if isinstance(o, dict) and o.get("id"):
            orders[str(o["id"])] = o
    cut_file = folder / "cut" / "cut.mp4"
    cut_time = cut_file.stat().st_mtime if cut_file.is_file() else None
    picks_yes = _picks_yes(folder, data)  # only when the yes no longer covers the picks

    shots.sort(key=lambda s: (_sec(s.get("start")), _sec(s.get("end"))))
    cards, keep, notes = [], set(), []
    for s in shots:
        c = _card(folder, data, s, smap, frame, lines)
        c["marks"] = _marks(folder, data, s, c, orders, fps, cut_time, picks_yes)
        _pictures(folder, c, frame, rate, fps, keep, notes)
        cards.append(c)
    board_notes = _board_notes(cards, _sec((data.get("song") or {}).get("duration")), fps)
    sheets = _sheets(folder, data, cards, frame, keep, notes)
    html_path = folder / "board.html"
    html_path.write_text(_html(folder, data, cards, board_notes, sheets, frame), encoding="utf-8")
    pics = folder / "board"
    for p in pics.iterdir():  # pictures no card uses any more, written by an earlier run
        if p.is_file() and OWN.match(p.name) and p.name not in keep:
            p.unlink()

    missing = {c["id"]: [m[2] for m in c["marks"] if m[0] == "missing"] for c in cards}
    stale = {c["id"]: [m[2] for m in c["marks"] if m[0] == "stale"] for c in cards}
    noted = {c["id"]: [m[2] for m in c["marks"] if m[0] == "note"] for c in cards}
    missing, stale, noted = ({k: v for k, v in d.items() if v} for d in (missing, stale, noted))
    moving = [c for c in cards if c["kind"] in film.TAKE_KINDS]
    stills = sum(1 for c in cards if _file(folder, c["still"]))
    takes = sum(1 for c in moving if _file(folder, c["take"]))
    rel_sheets = [film.rel(folder, p) for p in sheets]
    said = [f"Wrote {film.rel(folder, html_path)}: {_plural(len(cards), 'shot')}, {stills} with a still, {takes} of "
            f"{len(moving)} moving shots with a take."]
    for word, rows in (("Missing", missing), ("Stale", stale)):
        if rows:
            said.append(f"{word}: " + "; ".join(f"{sid} ({', '.join(v)})" for sid, v in rows.items()) + ".")
    said += [t for _, t in board_notes]
    if noted:
        said.append(f"Notes on {_join(list(noted))}: see the page.")
    if not (missing or stale):
        said.append("No pick is missing or stale.")
    said += notes
    cols, rows, _, _ = _sheet_layout(width, height)
    said.append(f"The board as pictures, to look at: {_join(rel_sheets)}"
                + (f" ({_plural(cols * rows, 'shot')} a page)" if len(rel_sheets) > 1 else "") + ".")
    said.append(f"Open {html_path} in a browser to see every card, or print it (landscape) for a paper board.")
    if getattr(args, "open", False):
        said.append(_open_page(html_path))
    film.log(folder, f"Board sheet: board.html, {_plural(len(cards), 'shot')}, {len(missing)} with a missing pick, "
                     f"{len(stale)} with a stale one.")
    result = {"board": film.rel(folder, html_path), "pictures": rel_sheets, "shots": len(cards), "stills": stills,
              "takes": takes, "moving": len(moving), "missing": missing, "stale": stale, "notes": noted,
              "board_notes": [t for _, t in board_notes]}
    return done(result, "\n".join(said), film.next_command(folder, data) or f"si01.py where --film {arg(folder)}",
                [html_path] + sheets)
