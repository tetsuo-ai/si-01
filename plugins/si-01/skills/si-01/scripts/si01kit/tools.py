"""Which tool makes each part of a film, and by which route, for what this person has.

tools.json names every tool a person might bring: how to reach it (Comfy Router, their own ComfyUI, a one-key service,
a web app by paste, a tool the agent calls, a program on this computer), its limits, what we measured on SI-01 and
which routes we have run ourselves. routes.json ranks the tools for each stage, best first, on each access path. Both
sit in the kit's data folder (catalog/ in the source tree).

    load()                                  both files, read once: {"tools": [every tool], "by_id", "stages", ...}
    tool(ID)                                one tool's facts
    key_name(ROUTE)                         the key a route needs, by name ("" for paste, agent and local)
    choices(STAGE, profile)                 every usable choice for that stage, best first
    best(STAGE, profile, tool="", route="") one choice, with the person's overrides; a Problem when nothing fits
    unlocks(profile)                        plain lines: what the person can make now, and what one key would add
    form(STAGE, TOOL)                       the builder model that writes that tool's form ("" for the kind's first)

A profile is have.json (profile.py): keys by name, a ComfyUI address, the agent, the apps the person named. It never
holds a key. Choices come best first: the design's ranked routes that send (your own ComfyUI, then Comfy Router, then
one-key services), then other services that carry a tool it ranks for the stage, then paste, the agent's own tools and
programs on this computer (apps the person named first), then alternates the design does not rank. A tool nobody has
run or measured, in any version, goes below the paste routes of tools we know.
"""

from __future__ import annotations

import difflib
import importlib.util
import shutil
from pathlib import Path

from .out import Problem, pip, read_json, runnable

HERE = Path(__file__).resolve().parent
STAGES = ("sheet", "still", "edit", "take", "sung", "talk", "voice", "sfx", "song", "map", "watch")
PATHS = ("own-comfyui", "comfy-key", "one-key", "app")
KEYS = {"router": "COMFY_API_KEY", "comfyui": "COMFY_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY", "fal": "FAL_KEY",
        "replicate": "REPLICATE_API_TOKEN", "openrouter": "OPENROUTER_API_KEY", "openai": "OPENAI_API_KEY",
        "gemini": "GEMINI_API_KEY", "xai": "XAI_API_KEY", "byteplus": "ARK_API_KEY", "minimax": "MINIMAX_API_KEY",
        "app": "", "agent": "", "local": ""}
ONE_KEY = ("elevenlabs", "fal", "replicate", "openrouter", "openai", "gemini", "xai", "byteplus", "minimax")
ORDER_ROUTE = {"app": "paste"}  # tools.json calls it app; an order calls it paste
BUILDER_KIND = {"take": "shot"}  # the builder names the moving-shot kind "shot"
NO_FORM = ("map", "watch")
# The routes the kit sends through its REST connector (adapters/rest.py), which makes stills and takes only: a song, a
# sound effect or a voice line on one of them cannot be ordered through the kit yet.
REST_ROUTES = ("fal", "replicate", "openrouter", "openai", "gemini", "xai", "byteplus", "minimax")
REST_STAGES = ("voice", "sfx", "song")
WORDS = {"sheet": "sheets", "still": "stills", "edit": "repairs", "take": "moving shots", "sung": "sung shots",
         "talk": "talking shots", "voice": "voice lines", "sfx": "sound effects", "song": "songs", "map": "song maps",
         "watch": "watching takes"}

_cache: dict = {}


# ------------------------------------------------------------------ data

def data_dir() -> Path:
    """The folder holding tools.json and routes.json: data/ in the skill, catalog/ in the source tree."""
    for folder in (HERE.parent.parent / "data", HERE.parent.parent.parent / "catalog"):
        if (folder / "tools.json").exists() and (folder / "routes.json").exists():
            return folder
    raise Problem("The kit's routing data (tools.json and routes.json) is missing. Install the kit again.")


def load(fresh: bool = False) -> dict:
    """Both files, read once:
    tools       the list of every tool (tools.json's tools), each with id, name, kind, stages, routes, limits ...
    by_id       the same tools by id
    stages      routes.json's ranking: stage -> access path -> entries, best first
    path_order  the access paths in the order they are tried; paths: what each one needs
    route_info  tools.json's routes table: each route's name, key, call and notes
    apps, connectors, kinds   tools.json's other tables
    files       both documents whole; dir: the folder they came from"""
    if fresh or "data" not in _cache:
        folder = data_dir()
        doc = read_json(folder / "tools.json")
        ranking = read_json(folder / "routes.json")
        _cache["data"] = {"tools": doc["tools"], "by_id": {t["id"]: t for t in doc["tools"]},
                          "stages": ranking["stages"], "path_order": list(ranking.get("path_order") or PATHS),
                          "paths": ranking.get("paths", {}), "route_info": doc.get("routes", {}),
                          "apps": doc.get("apps", {}), "connectors": doc.get("connectors", {}),
                          "kinds": doc.get("kinds", {}), "files": {"tools": doc, "routes": ranking},
                          "dir": str(folder)}
        _cache.pop("builder", None)
        _cache.pop("installed", None)
    return _cache["data"]


def _get(ident: str) -> dict:
    data = load()
    key = (ident or "").strip().lower()
    if key in data["by_id"]:
        return data["by_id"][key]
    ids = list(data["by_id"])
    near = [i for i in ids if key and key in i][:5] or difflib.get_close_matches(key, ids, n=5, cutoff=0.5)
    raise Problem(f"There is no tool {ident!r} in the kit." + (f" Did you mean: {', '.join(near)}?" if near else
                  " The tools are listed in tools.json in the kit's data folder."))


def tool(ident: str) -> dict:
    """One tool's facts from tools.json, by its id (such as seedream-5-pro)."""
    return _get(ident)


def _route(route: str) -> str:
    """A route name as tools.json spells it: paste is the app route."""
    name = (route or "").strip().lower()
    name = "app" if name == "paste" else name
    if name not in KEYS:
        raise Problem(f"There is no route {route!r}. The routes: " + ", ".join(ORDER_ROUTE.get(r, r) for r in KEYS) + ".")
    return name


def key_name(route: str) -> str:
    """The key a route needs, by name, as keys.py stores it; "" when it needs none (paste, agent, local)."""
    return KEYS[_route(route)]


def _stage(stage: str) -> str:
    name = (stage or "").strip().lower()
    name = "take" if name == "shot" else name
    if name not in STAGES:
        raise Problem(f"There is no stage {stage!r}. The stages: {', '.join(STAGES)}.")
    return name


# ------------------------------------------------------------------ what the person has

def _norm(text) -> str:
    return "-".join(str(text).strip().lower().replace("_", " ").split())


def _have(profile) -> dict:
    p = profile or {}
    keys = p.get("keys") or {}
    names = {k for k, v in keys.items() if v and v != "none"} if isinstance(keys, dict) else {str(k) for k in keys}
    return {"keys": names, "comfyui": str(p.get("comfyui") or "").strip(),
            "apps": {_norm(a) for a in (p.get("apps") or []) if str(a).strip()},
            "connectors": {_norm(c) for c in (p.get("connectors") or []) if str(c).strip()},
            "agent": _norm(p.get("agent") or ""), "local": p.get("local")}


def _saved_profile() -> dict:
    from . import profile  # profile.py imports this module only inside a function, so this does not loop
    return profile.load()


def _installed(t: dict, have: dict) -> bool:
    """A program on this computer: the profile's own list when it has one, else a look at this Python and PATH."""
    if have["local"] is not None:
        named = {_norm(x) for x in have["local"]}
        return t["id"] in named or _norm(t["routes"].get("local", "")) in named
    module = (t.get("needs") or {}).get("module", "")
    cache = _cache.setdefault("installed", {})
    if t["id"] not in cache:
        command = t["routes"].get("local", "")
        try:
            found = bool(module) and importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):  # a broken install reads as not installed
            found = False
        cache[t["id"]] = found or (bool(command) and shutil.which(command) is not None)
    return cache[t["id"]]


def _connector(value: str) -> tuple[str, dict]:
    cid = value.split(":", 1)[0]
    return cid, load()["connectors"].get(cid, {})


def _named(t: dict, route: str, value: str, have: dict) -> bool:
    """True when the person named this app or connector themselves."""
    told = have["apps"] | have["connectors"]
    if route == "app":
        app = load()["apps"].get(value, {})
        return bool({value, *app.get("also", [])} & told)
    if route == "agent":
        cid, conn = _connector(value)
        return bool({cid, *conn.get("match", [])} & told) or (bool(conn.get("agent")) and conn.get("agent") == have["agent"])
    return False


def _value(t: dict, route: str, mode: str) -> str:
    return ((t.get("modes") or {}).get(mode) or {}).get(route) or t["routes"].get(route, "")


def _missing(t: dict, route: str, have: dict) -> str:
    """What the person lacks for this route, in words; "" when nothing is missing."""
    if route == "app":
        return ""
    if route == "agent":
        cid, conn = _connector(t["routes"].get("agent", ""))
        if conn.get("always") or _named(t, "agent", t["routes"].get("agent", ""), have):
            return ""
        if conn.get("agent"):
            return (f"it is {conn.get('name', cid)}'s own tool, so it works when that is your agent (an agent the kit "
                    f"does not find names itself: si01.py have --agent \"{conn.get('name', cid)}\")")
        return (f"your agent needs {conn.get('name', cid)} connected; then tell the kit: si01.py have --apps {cid}")
    if route == "local":
        if _installed(t, have):
            return ""
        return f"it runs on this computer once it is installed: {(t.get('needs') or {}).get('install', 'install it')}"
    key = KEYS[route]
    lacks = [] if key in have["keys"] else [f"{key} (add it once, in your own terminal: {runnable('si01.py key set ' + key)})"]
    if route == "comfyui" and not have["comfyui"]:
        lacks.append("a ComfyUI address (si01.py have --comfyui ADDRESS)")
    return " and ".join(lacks)


def _paths(have: dict) -> list:
    order = load()["path_order"]
    usable = {"own-comfyui": bool(have["comfyui"]) and "COMFY_API_KEY" in have["keys"],
              "comfy-key": "COMFY_API_KEY" in have["keys"], "one-key": True, "app": True}
    return [p for p in order if usable.get(p)]


def _known(t: dict) -> bool:
    """True when we have run or measured this tool, or another version of it (the same family)."""
    if t.get("tested") or t.get("measured"):
        return True
    family = t.get("family")
    return bool(family) and any(o.get("family") == family and (o.get("tested") or o.get("measured"))
                                for o in load()["by_id"].values())


def _path_of(route: str) -> str:
    return {"comfyui": "own-comfyui", "router": "comfy-key"}.get(route, "one-key" if route in ONE_KEY else "app")


def _builder() -> dict:
    if "builder" not in _cache:
        path = Path(load()["dir"]) / "builder.json"
        _cache["builder"] = read_json(path, default={"kinds": {}})
    return _cache["builder"]


def form(stage: str, tool_id: str) -> str:
    """The builder model that writes this tool's form for the stage: the model made for the tool, else one made for
    another version of it (the same family), else "" so the kind's first, general model writes it."""
    stage = _stage(stage)
    if stage in NO_FORM:
        return ""
    t = _get(tool_id)
    models = (_builder().get("kinds", {}).get(BUILDER_KIND.get(stage, stage)) or {}).get("models") or []
    for m in models:
        if m.get("tool") == t["id"]:
            return m["id"]
    family = t.get("family")
    if family:
        by_id = load()["by_id"]
        for m in models:
            if by_id.get(m.get("tool", ""), {}).get("family") == family:
                return m["id"]
    return ""


def _choice(stage: str, t: dict, route: str, mode: str, path: str, entry: dict | None, have: dict) -> dict | None:
    """One usable way to make this stage, or None when the person cannot use it."""
    if t.get("status", "usable") != "usable":
        return None
    value = _value(t, route, mode)
    if not value or _missing(t, route, have):
        return None
    data = load()
    entry = entry or {}
    note = entry.get("note") or (t.get("unverified") or {}).get(route, "")
    out = {"stage": stage, "tool": t["id"], "name": t["name"], "kind": t["kind"], "route": ORDER_ROUTE.get(route, route),
           "model": value, "mode": mode, "key": KEYS[route], "path": path, "ranked": bool(entry.get("ranked", False)),
           "tested": route in t.get("tested", []), "why": entry.get("why") or f"{t['name']}, which you asked for.",
           "note": note, "unit": t.get("unit", ""), "form": form(stage, t["id"])}
    if route == "app":
        out["app"] = {"id": value, **data["apps"].get(value, {})}
    elif route == "agent":
        cid, conn = _connector(value)
        out["connector"] = {"id": cid, **conn}
        out["model"] = value.split(":", 1)[1] if ":" in value else value
    elif route == "local":
        out["needs"] = t.get("needs", {})
    return out


# ------------------------------------------------------------------ choosing

def choices(stage: str, profile: dict | None = None, kind: str = "", gives: str = "") -> list:
    """Every way this person can make the stage, best first. profile is have.json (the saved one when None).
    kind narrows to one kind of tool (edit: image for stills, video for takes); gives narrows map tools to
    words, beats, sections or stems."""
    stage = _stage(stage)
    data = load()
    have = _have(_saved_profile() if profile is None else profile)
    table = data["stages"][stage]
    order = data["path_order"]
    listed = {e["tool"] for p in order for e in table.get(p) or [] if e.get("ranked", True)}
    rows = []
    for path in _paths(have):
        for n, entry in enumerate(table.get(path) or []):
            t = data["by_id"].get(entry["tool"])
            if t is None or (kind and t["kind"] != kind) or (gives and gives not in (t.get("gives") or [])):
                continue
            c = _choice(stage, t, entry["route"], entry.get("mode", ""), path, entry, have)
            if c is None:
                continue
            named = path == "app" and _named(t, entry["route"], _value(t, entry["route"], entry.get("mode", "")), have)
            ranked = entry.get("ranked", True)
            if path != "app":
                # routes that send: the design's ranking first, then other services that carry a tool it ranks here,
                # then alternates it does not rank
                tier = 0 if ranked else (1 if t["id"] in listed else 3)
            else:
                # paste, the agent's own tools and programs here: ranked ones (and apps the person named) next
                tier = 2 if (ranked or named) else 4
            rows.append((tier, order.index(path) if path in order else 9, 0 if named else 1, n, c))
    # a tool nobody has run or measured, in any version, goes below the paste and agent routes of tools we know
    if any(r[0] == 2 and _known(data["by_id"][r[4]["tool"]]) for r in rows):
        rows = [(2.5 if r[0] < 2 and not _known(data["by_id"][r[4]["tool"]]) else r[0], *r[1:]) for r in rows]
    rows.sort(key=lambda r: r[:4])
    out, seen = [], set()
    for row in rows:
        c = row[4]
        if (c["tool"], c["route"], c["mode"]) not in seen:
            seen.add((c["tool"], c["route"], c["mode"]))
            out.append(c)
    return out


def best(stage: str, profile: dict | None = None, tool: str = "", route: str = "", kind: str = "", gives: str = "") -> dict:
    """The one choice to use. tool and route are the person's overrides (--tool, --route): a named tool is used on its
    first usable route even where routes.json does not rank it for the stage. Raises Problem when nothing fits."""
    stage = _stage(stage)
    want = _route(route) if route else ""
    prof = _saved_profile() if profile is None else profile
    have = _have(prof)
    if not tool:
        pool = [c for c in choices(stage, prof, kind, gives) if not want or _route(c["route"]) == want]
        if pool:
            return pool[0]
        if want:
            raise Problem(f"Nothing you have makes {WORDS[stage]} through {_route_name(want)}. "
                          + _first_need(stage, want, have))
        raise Problem(f"Nothing you have makes {WORDS[stage]} yet. " + _first_need(stage, "", have))
    t = _get(tool)
    if t.get("status", "usable") != "usable":
        raise Problem(f"{t['name']} is {t['status']}: {t.get('why_not', '')}")
    if stage not in t["stages"] or (kind and t["kind"] != kind) or (gives and gives not in (t.get("gives") or [])):
        others = [c["name"] for c in choices(stage, prof, kind, gives)]
        others = list(dict.fromkeys(others))[:3]
        raise Problem(f"{t['name']} does not make {WORDS[stage]}" + (f" of this kind" if kind else "") + "."
                      + (f" For {WORDS[stage]} you can use {', '.join(others)}." if others else ""))
    if want and want in t["routes"] and not sendable(stage, want):
        raise Problem(f"The kit cannot send {t['name']} through {_route_name(want)} yet: it sends stills and takes "
                      f"there, not {WORDS[stage]}. " + _other_ways(stage, t, prof))
    pool = [c for c in choices(stage, prof) if c["tool"] == t["id"]]
    taken = {c["route"] for c in pool}
    for r in ("comfyui", "router", *ONE_KEY, "app", "agent", "local"):
        if r in t["routes"] and ORDER_ROUTE.get(r, r) not in taken and sendable(stage, r):
            c = _choice(stage, t, r, "", _path_of(r), None, have)
            if c is not None:
                pool.append(c)
    if want:
        pool = [c for c in pool if _route(c["route"]) == want]
    if pool:
        order = load()["path_order"]
        return sorted(pool, key=lambda c: order.index(c["path"]) if c["path"] in order else 9)[0]
    routes = [r for r in t["routes"] if (not want or r == want) and sendable(stage, r)]
    if not want and not routes:
        raise Problem(f"The kit cannot send {t['name']} yet: its routes send stills and takes, not {WORDS[stage]}. "
                      + _other_ways(stage, t, prof))
    if want and not routes and not any(want in m for m in (t.get("modes") or {}).values()):
        raise Problem(f"{t['name']} has no route through {_route_name(want)}. Its routes: "
                      + ", ".join(_route_name(r) for r in t["routes"]) + ".")
    needs = [f"through {_route_name(r)}, {_missing(t, r, have)}" for r in routes if _missing(t, r, have)]
    raise Problem(f"You cannot use {t['name']} yet: " + "; or ".join(needs) + ".")


def sendable(stage: str, route: str) -> bool:
    """Whether the kit can send an order of this stage through this route: its REST connector makes no songs, sound
    effects or voice lines."""
    return not (_stage(stage) in REST_STAGES and _route(route) in REST_ROUTES)


def _other_ways(stage: str, t: dict, prof: dict) -> str:
    """Where to go instead when the kit cannot send this tool for this stage: its routes that it can send, else the
    tools the person can use for the stage, else what to get first."""
    ways = [r for r in t["routes"] if sendable(stage, r)]
    if ways:
        return ("Use it through " + " or ".join(f"{_route_name(r)} (--route {ORDER_ROUTE.get(r, r)})" for r in ways)
                + ".")
    others = list(dict.fromkeys(c["name"] for c in choices(stage, prof)))[:3]
    if others:
        return f"For {WORDS[stage]} you can use {', '.join(others)}."
    return _first_need(stage, "", _have(prof))


def _route_name(route: str) -> str:
    """A route's name for the middle of a sentence: Comfy Router, fal, your own ComfyUI, a web app by paste."""
    route = "app" if route == "paste" else route
    name = (load()["route_info"].get(route) or {}).get("name") or route
    return name[0].lower() + name[1:] if name.startswith(("Your ", "A ")) else name


def _need_words(t: dict, route: str, have: dict) -> str:
    """One sentence: what this tool on this route needs that the person lacks."""
    missing = _missing(t, route, have)
    if not missing:
        return ""
    if route == "local":
        return f"{t['name']} runs here once it is installed: {(t.get('needs') or {}).get('install', 'install it')}."
    if route == "agent":
        cid, conn = _connector(t["routes"].get("agent", ""))
        if conn.get("agent"):
            return (f"{t['name']} is {conn.get('name', cid)}'s own tool, so it works when that is your agent (an agent "
                    f"the kit does not find names itself: si01.py have --agent \"{conn.get('name', cid)}\").")
        return (f"{t['name']} works once your agent has {conn.get('name', cid)} connected; then tell the kit: "
                f"si01.py have --apps {cid}.")
    return f"{t['name']} through {_route_name(route)} needs {missing}."


def _first_need(stage: str, want: str, have: dict) -> str:
    """What would add this stage: the first ranked tool we have measured or run, cheapest path first (any ranked
    tool when none is measured). A program on this computer comes before a service: it works on any song (faster-
    whisper hears every song; Suno's alignment maps only a song made on Suno)."""
    data = load()
    found = []
    for path in reversed(data["path_order"]):
        for entry in data["stages"][stage].get(path) or []:
            t = data["by_id"][entry["tool"]]
            if (want and entry["route"] != want) or not entry.get("ranked") or not _value(t, entry["route"], entry.get("mode", "")):
                continue
            words = _need_words(t, entry["route"], have)
            if words:
                found.append((0 if (t.get("tested") or t.get("measured")) else 1,
                              0 if entry["route"] == "local" else 1, len(found), words))
    return min(found)[3] if found else "The kit lists no route for it."


# ------------------------------------------------------------------ what the person can make now

GROUPS = (("sheet", "Sheets"), ("still", "Stills"), ("edit", "Repairs"), ("take", "Moving shots"),
          ("sung", "Sung shots"), ("talk", "Talking shots"), ("voice", "Voice lines"), ("sfx", "Sound effects"),
          ("song", "The song"), ("map", "The song map"), ("watch", "Watching takes"))


def _how(c: dict) -> str:
    route = "app" if c["route"] == "paste" else c["route"]
    if route == "router":
        return f"{c['name']} through Comfy Router"
    if route == "comfyui":
        return f"{c['name']} on your ComfyUI"
    if route in ONE_KEY:
        return f"{c['name']} with your {_route_name(route)} key"
    if route == "app":
        app = c.get("app", {}).get("name") or c["model"]
        return f"{c['name']}, by paste in its app" if app == c["name"] else f"{c['name']}, by paste in {app}"
    if route == "agent":
        conn = c.get("connector", {})
        if conn.get("always"):
            who = c["name"][0].lower() + c["name"][1:]
            if c["stage"] == "watch":  # what the kit draws for it to look at, and nothing more
                return who + " on the mouth strips the kit's check makes for sung and talking takes"
            return who
        return f"{c['name']} through {conn.get('name') or c['model']}"
    return f"{c['name']} on this computer"


def _say(cs: list) -> str:
    first = cs[0]
    t = load()["by_id"][first["tool"]]
    text = _how(first) + ("" if (t.get("tested") or t.get("measured")) else " (untested by us)")
    rest = []
    for c in cs[1:]:
        name = c["name"][0].lower() + c["name"][1:] if c["name"].startswith(("Your ", "The ")) else c["name"]
        if c["name"] != first["name"] and name not in rest:
            rest.append(name)
        if len(rest) == 2:
            break
    if rest:
        text += "; then " + " and ".join(rest)
    return text + "."


def unlocks(profile: dict | None = None) -> list:
    """Plain lines for `si01.py have`: what the person can make now, stage by stage, and what would add the most.
    profile is have.json (the saved one when None)."""
    prof = _saved_profile() if profile is None else profile
    have = _have(prof)
    data = load()
    pasted = [label.lower() for stage, label in GROUPS
              if any(e["route"] == "app" and _value(data["by_id"][e["tool"]], "app", e.get("mode", ""))
                     for e in data["stages"][stage].get("app") or [])]
    listed = ", ".join(pasted[:-1]) + " and " + pasted[-1] if len(pasted) > 1 else "".join(pasted)
    lines = [f"Where no key covers a stage, the kit writes a paste card for {listed}: you run it in the app and save the "
             "file in the film's drop/ folder."] if pasted else []
    found = {stage: choices(stage, prof, gives="words" if stage == "map" else "") for stage, _label in GROUPS}
    both = bool(found["sheet"] and found["still"]) and _say(found["sheet"]) == _say(found["still"])
    for stage, label in GROUPS:
        cs = found[stage]
        if both and stage in ("sheet", "still"):  # the same tools make both: one line
            if stage == "sheet":
                lines.append("Sheets and stills: " + _say(cs))
        elif cs:
            lines.append(f"{label}: " + _say(cs))
        elif stage == "map":
            lines.append(f"{label}: no word times yet. Map a Suno song through Suno's MCP (connect it in your agent, then "
                         "si01.py have --apps suno-mcp), add ELEVENLABS_API_KEY, or install faster-whisper "
                         f"({pip('faster-whisper')}). si01.py map --from grid --bpm N gives the beats alone.")
        else:
            lines.append(f"{label}: nothing yet. " + _first_need(stage, "", have))
    keys = have["keys"]
    if have["comfyui"] and "COMFY_API_KEY" not in keys:
        lines.append(f"Your ComfyUI at {have['comfyui']} runs partner nodes only with a Comfy key: "
                     "si01.py key set COMFY_API_KEY")
    if "COMFY_API_KEY" not in keys:
        lines.append("A Comfy key (COMFY_API_KEY) sends stills, moving shots, sung shots, voice lines and sound effects "
                     "for you, with no pasting: si01.py key set COMFY_API_KEY")
    if "FAL_KEY" not in keys and not (have["comfyui"] and "COMFY_API_KEY" in keys):
        lines.append("H3 Max Lip Sync, one picture sung to a whole song, needs a fal key (FAL_KEY) or your own ComfyUI "
                     "with a Comfy key.")
    if not (prof.get("ffmpeg") or {}).get("path"):
        from . import media
        lines.append("Without ffmpeg there is no cut, words or delivery. " + media.install_hint())
    return lines
