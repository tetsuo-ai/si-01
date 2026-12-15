#!/usr/bin/env python3
"""Check a film's catalog files before the build takes them.

    python3 build/check_catalog.py SLUG [SLUG ...]     one or more films
    python3 build/check_catalog.py --all               every film listed in catalog/films.json

It checks the shape of films/SLUG.json and prompts/SLUG.json, that every
picture it names exists, that ids are unique, and that every word is fit to
publish (no local paths, no prices, no private notes, our own plain style).
Exit code 0 means clean.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import lint  # noqa: E402

CATALOG = ROOT / "catalog"
KINDS = {"music-video", "film", "monologue"}
PROMPT_KINDS = {"still", "shot", "sheet", "edit", "song-style", "lyrics", "monologue"}
ID_RX = re.compile(r"^[a-z0-9][a-z0-9-]*\.[a-z0-9][a-z0-9._-]*$")
DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEX_RX = re.compile(r"^#[0-9a-fA-F]{6}$")


class Report:
    def __init__(self, slug: str):
        self.slug = slug
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def media_exists(rep: Report, path: str, what: str) -> None:
    if not isinstance(path, str) or not path.startswith("/media/"):
        rep.err(f"{what}: must be a path under /media/, got {path!r}")
        return
    if not (CATALOG / path.lstrip("/")).exists():
        rep.err(f"{what}: file missing: catalog{path}")


def check_image(rep: Report, image, what: str, need_alt: bool = True) -> None:
    if not isinstance(image, dict):
        rep.err(f"{what}: must be an object with src, w, h, alt")
        return
    media_exists(rep, image.get("src", ""), f"{what}.src")
    if image.get("thumb"):
        media_exists(rep, image["thumb"], f"{what}.thumb")
    for key in ("w", "h"):
        if not isinstance(image.get(key), int) or image[key] <= 0:
            rep.err(f"{what}.{key}: must be a positive integer")
    if need_alt and not str(image.get("alt", "")).strip():
        rep.err(f"{what}.alt: say what the picture shows, in one plain sentence")
    if image.get("alt"):
        for problem in lint.prose(image["alt"]):
            rep.err(f"{what}.alt: {problem}")


def check_film(slug: str, characters: dict | None) -> Report:
    rep = Report(slug)
    film_path = CATALOG / "films" / f"{slug}.json"
    if not film_path.exists():
        rep.err(f"missing catalog/films/{slug}.json")
        return rep
    try:
        film = json.loads(film_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        rep.err(f"films/{slug}.json is not valid JSON: {exc}")
        return rep

    for key in ("slug", "title", "kind", "runtime", "logline", "story", "made_with", "numbers", "poster"):
        if key not in film or film[key] in ("", None, []):
            rep.err(f"films/{slug}.json: missing {key}")
    if film.get("slug") != slug:
        rep.err(f"slug is {film.get('slug')!r}, expected {slug!r}")
    if film.get("kind") not in KINDS:
        rep.err(f"kind must be one of {sorted(KINDS)}")
    if film.get("released") and not DATE_RX.match(str(film["released"])):
        rep.err("released must be YYYY-MM-DD")
    if not isinstance(film.get("runtime"), (int, float)) or not 5 < film.get("runtime", 0) < 3600:
        rep.err("runtime must be the measured length in seconds")
    if film.get("tint") and not HEX_RX.match(str(film["tint"])):
        rep.err("tint must be a hex colour like #a32433")
    if film.get("post") and not re.match(r"^https://x\.com/[A-Za-z0-9_]+/status/\d+$", film["post"]):
        rep.err("post must be the premiere's address on x.com")
    if film.get("youtube") and not re.match(r"^[A-Za-z0-9_-]{11}$", film["youtube"]):
        rep.err("youtube must be the 11-character video id")

    logline = str(film.get("logline", ""))
    if len(logline) > 330:
        rep.err(f"logline is {len(logline)} characters; keep it under 330")
    for field in ("logline", "story", "credit"):
        for problem in lint.prose(str(film.get(field, ""))):
            rep.err(f"{field}: {problem}")
    if film.get("story") and len(str(film["story"]).split()) > 420:
        rep.warn(f"story is {len(str(film['story']).split())} words; aim for under 350")

    if "poster" in film and film["poster"]:
        check_image(rep, film["poster"], "poster")
        p = film["poster"]
        if isinstance(p, dict) and (p.get("w"), p.get("h")) != (1280, 720):
            rep.err("poster must be 1280x720 (build/media.py poster)")
    if film.get("loop"):
        media_exists(rep, film["loop"], "loop")
    else:
        rep.warn("no preview loop")

    for k, row in enumerate(film.get("made_with") or []):
        if not isinstance(row, dict) or not row.get("role") or not row.get("tool"):
            rep.err(f"made_with[{k}] needs role and tool")
        else:
            for problem in lint.leaks(row["role"] + " " + row["tool"]):
                rep.err(f"made_with[{k}]: {problem}")
    for k, row in enumerate(film.get("numbers") or []):
        if not isinstance(row, dict) or not row.get("k") or row.get("v") in (None, ""):
            rep.err(f"numbers[{k}] needs k and v")

    if characters:
        if film.get("style") and film["style"] not in characters["styles"]:
            rep.err(f"style {film['style']!r} is not a style id in character.json ({sorted(characters['styles'])})")
        if film.get("wardrobe") and film["wardrobe"] not in characters["looks"]:
            rep.err(f"wardrobe {film['wardrobe']!r} is not a look id in character.json ({sorted(characters['looks'])})")

    # prompts
    prompts_path = CATALOG / "prompts" / f"{slug}.json"
    prompts: list = []
    if not prompts_path.exists():
        rep.warn(f"no catalog/prompts/{slug}.json")
    else:
        try:
            prompts = json.loads(prompts_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            rep.err(f"prompts/{slug}.json is not valid JSON: {exc}")
        if not isinstance(prompts, list):
            rep.err("prompts file must be a JSON array")
            prompts = []
    seen: set[str] = set()
    for k, p in enumerate(prompts):
        where = f"prompts[{k}]"
        if not isinstance(p, dict):
            rep.err(f"{where}: must be an object")
            continue
        pid = str(p.get("id", ""))
        where = f"prompt {pid or k}"
        if not ID_RX.match(pid) or not pid.startswith(slug + "."):
            rep.err(f"{where}: id must look like {slug}.s01")
        if pid in seen:
            rep.err(f"{where}: duplicate id")
        seen.add(pid)
        if p.get("kind") not in PROMPT_KINDS:
            rep.err(f"{where}: kind must be one of {sorted(PROMPT_KINDS)}")
        text = p.get("prompt")
        if not isinstance(text, str) or len(text.strip()) < 12:
            rep.err(f"{where}: prompt text missing")
            continue
        if not p.get("model") and p.get("kind") not in ("lyrics",):
            rep.err(f"{where}: model missing")
        if not str(p.get("title", "")).strip():
            rep.err(f"{where}: title missing (a few plain words: what it shows)")
        for problem in lint.leaks(text):
            rep.err(f"{where}: prompt text holds {problem}")
        for field in ("title", "note"):
            for problem in lint.prose(str(p.get(field, ""))):
                rep.err(f"{where}.{field}: {problem}")
        if p.get("image"):
            check_image(rep, p["image"], f"{where}.image", need_alt=False)
        if "in_cut" in p and not isinstance(p["in_cut"], bool):
            rep.err(f"{where}: in_cut must be true or false")
        for ref in p.get("refs") or []:
            for problem in lint.leaks(str(ref)):
                rep.err(f"{where}.refs: {problem}")

    for k, g in enumerate(film.get("gallery") or []):
        check_image(rep, g, f"gallery[{k}]")
        if g.get("prompt") and g["prompt"] not in seen:
            rep.err(f"gallery[{k}].prompt: no prompt with id {g['prompt']!r}")
    n_gallery = len(film.get("gallery") or [])
    if not 6 <= n_gallery <= 16:
        rep.warn(f"gallery has {n_gallery} stills; aim for 8 to 12")

    record = CATALOG / "records" / f"{slug}.md"
    if not record.exists():
        rep.warn(f"no catalog/records/{slug}.md")
    else:
        text = record.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            rep.err("record: needs front matter with title and summary")
        for problem in lint.prose(text):
            rep.err(f"record: {problem}")
        words = len(lint.strip_code(text).split())
        if words < 350:
            rep.warn(f"record is {words} words; aim for 600 to 1,300")
        if words > 1700:
            rep.warn(f"record is {words} words; aim for 600 to 1,300")
    return rep


def main() -> None:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    characters = None
    char_path = CATALOG / "character.json"
    if char_path.exists():
        ch = json.loads(char_path.read_text(encoding="utf-8"))
        characters = {"styles": {s["id"] for s in ch["styles"]}, "looks": {x["id"] for x in ch["looks"]}}
    slugs = json.loads((CATALOG / "films.json").read_text())["order"] if args == ["--all"] else args
    bad = 0
    for slug in slugs:
        rep = check_film(slug, characters)
        state = "FAIL" if rep.errors else "ok"
        print(f"[{state}] {slug}: {len(rep.errors)} errors, {len(rep.warnings)} warnings")
        for e in rep.errors:
            print("   error:", e)
        for w in rep.warnings:
            print("   warn: ", w)
        bad += bool(rep.errors)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
