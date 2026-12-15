"""Routing: tools.json, routes.json and builder.json agree with each other; choices() and best() follow what a profile
has; unlocks() speaks plainly; every builder form passes the kit's own check; si01.py builds each new still form."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import fixtures

SCRIPTS = fixtures.SCRIPTS
NEW_STILL = ("gpt-image", "seedream", "nano-banana", "grok-image", "midjourney")
GENERIC = {"with-sheet", "words-only", "first-frame", "reference", "follows-vocal"}  # the builder's first, tool-free forms
KIT_ONLY = ("sheet", "edit", "talk", "voice", "sfx", "song")
NOTHING = {"local": []}  # "local": [] keeps the test from depending on what happens to be installed here
COMFY = {"keys": {"COMFY_API_KEY": "store", "ELEVENLABS_API_KEY": "none"}, "local": []}
OWN = {"keys": {"COMFY_API_KEY": "env"}, "comfyui": "http://comfy.lan:8188", "local": []}
FAL = {"keys": ["FAL_KEY"], "local": []}


def _builder_path(data_dir: Path) -> Path:
    path = data_dir / "builder.json"
    assert path.exists(), f"builder.json is not beside tools.json in {data_dir}"
    return path


def _merged_builder(data_dir: Path) -> dict:
    """The builder data si01.py reads: the skill's own copy, or the source's merged the way the site build merges it."""
    raw = json.loads(_builder_path(data_dir).read_text(encoding="utf-8"))
    if "looks" in raw and "who" in raw:
        return raw
    build = data_dir.parent / "build"
    assert (build / "pages.py").exists(), "no merged builder data and no build folder to merge it with"
    if str(build) not in sys.path:
        sys.path.insert(0, str(build))
    import pages  # the site build's own merge, so this test reads what the site and the skill read

    class Site:
        cat = {"character": json.loads((data_dir / "character.json").read_text(encoding="utf-8")), "builder": raw}

    return pages.builder_data(Site)


def _specs(data: dict) -> list:
    """Every model of every kind, with every choice, look and style once, and text with awkward spacing."""
    specs = []
    for kind_id, kind in data["kinds"].items():
        text = {name: f"  A  test {name}\twith   odd spacing.\n" for name in kind.get("text", [])}
        for model in kind["models"]:
            specs.append({"kind": kind_id, "model": model["id"]})
            specs.append({"kind": kind_id, "model": model["id"], **text})
            for name, options in (kind.get("choices") or {}).items():
                for option in options:
                    specs.append({"kind": kind_id, "model": model["id"], name: option["id"], **text})
            for look in data["looks"]:
                for style in data["styles"]:
                    specs.append({"kind": kind_id, "model": model["id"], "look": look["id"], "style": style["id"], **text})
        for duration in kind.get("durations", []):
            specs.append({"kind": kind_id, "duration": str(duration), **text})
    return specs


def _cli_script(work: Path, data: dict, data_dir: Path) -> Path:
    """si01.py as a stranger runs it: the skill's own copy when its data holds the new forms, else a copy of the
    source with the merged data beside it, laid out as the skill is."""
    skill_data = SCRIPTS.parent / "data" / "builder.json"
    if skill_data.exists():
        models = [m["id"] for m in json.loads(skill_data.read_text(encoding="utf-8"))["kinds"]["still"]["models"]]
        if all(m in models for m in NEW_STILL):
            return SCRIPTS / "si01.py"
    (work / "scripts").mkdir(parents=True)
    (work / "data").mkdir()
    shutil.copy2(SCRIPTS / "si01.py", work / "scripts" / "si01.py")
    (work / "data" / "builder.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    site = json.loads((data_dir / "site.json").read_text(encoding="utf-8"))
    url = site["site_url"].rstrip("/") + site.get("base_path", "").rstrip("/") + "/"
    (work / "data" / "site.json").write_text(json.dumps({"url": url}), encoding="utf-8")
    return work / "scripts" / "si01.py"


def run():
    from si01kit import keys, profile, tools
    from si01kit.out import Problem

    data = tools.load(fresh=True)
    tj, rj, by_id = data["files"]["tools"], data["files"]["routes"], data["by_id"]
    assert data["tools"] == tj["tools"] and data["stages"] == rj["stages"], "load() hands out the files' own tables"
    data_dir = Path(data["dir"])

    # ---- tools.json: every tool well formed
    ids = [t["id"] for t in tj["tools"]]
    assert len(ids) == len(set(ids)), "a tool id repeats"
    assert len(ids) >= 40, f"only {len(ids)} tools"
    for t in tj["tools"]:
        assert re.fullmatch(r"[a-z0-9][a-z0-9.-]*", t["id"]), t["id"]
        assert t["kind"] in tj["kinds"], (t["id"], t["kind"])
        assert set(t["stages"]) <= set(tools.STAGES), t["id"]
        for route, value in t["routes"].items():
            assert route in tools.KEYS and value, (t["id"], route)
            if route == "app":
                assert value in tj["apps"], (t["id"], value)
            if route == "agent":
                assert value.split(":", 1)[0] in tj["connectors"], (t["id"], value)
        assert set(t["tested"]) <= set(t["routes"]), (t["id"], "tested a route it does not have")
        for m in t["measured"]:
            assert m["text"] and m["note"] and m["on"], t["id"]
        assert t["sources"] or t["id"] == "agent-eye", (t["id"], "no sources")
        if t["status"] != "usable":
            assert t.get("why_not"), t["id"]
    for wanted in ("seedream-5-pro", "gpt-image-2.5", "nano-banana-2.1", "grok-image-2", "midjourney-8.2", "seedance-2.5",
                   "gemini-omni-1.2", "minimax-h3", "h3-max-lip-sync", "kling-4", "suno", "elevenlabs-v4", "elevenlabs-sfx",
                   "elevenlabs-music", "elevenlabs-align", "lyria-3.5", "whisper-cpu", "demucs-cpu"):
        assert wanted in by_id, f"{wanted} is missing from tools.json"
    assert by_id["seedream-5-pro"]["routes"]["router"] == "byteplus/seedream-5-0-pro-260628"
    assert by_id["h3-max-lip-sync"]["limits"]["durations"] == [5, 899]
    assert "comfyui" in by_id["minimax-h3"]["tested"] and not by_id["kling-4"]["tested"]
    for name in ("tools.json", "routes.json"):
        text = (data_dir / name).read_text(encoding="utf-8")
        for bad, what in (("—", "an em dash"), ("/home/", "a local path"), ("/mnt/", "a local path")):
            assert bad not in text, f"{name} holds {what}"
        assert not re.search(r"(?<![\w.])\$\s?\d", text), f"{name} holds a price"

    # ---- the key for each route is the name keys.py stores
    assert tools.key_name("router") == "COMFY_API_KEY" and tools.key_name("comfyui") == "COMFY_API_KEY"
    assert tools.key_name("elevenlabs") == "ELEVENLABS_API_KEY" and tools.key_name("fal") == "FAL_KEY"
    assert tools.key_name("byteplus") == "ARK_API_KEY" and tools.key_name("paste") == ""
    assert {k for k in tools.KEYS.values() if k} == set(keys.NAMES), "the route keys and keys.NAMES differ"
    for route, meta in tj["routes"].items():
        assert meta.get("key", "") == tools.KEYS[route], route

    # ---- routes.json: every entry names a real tool on a route it has, marked tested as tools.json says
    assert tuple(rj["stages"]) == tools.STAGES, list(rj["stages"])
    assert tuple(rj["path_order"]) == tools.PATHS
    entries = 0
    for stage, table in rj["stages"].items():
        for path in tools.PATHS:
            flags = []
            for e in table.get(path, []):
                entries += 1
                assert e["tool"] in by_id, f"routes.json {stage}/{path} names {e['tool']}, which tools.json lacks"
                t = by_id[e["tool"]]
                assert stage in t["stages"], (stage, e["tool"])
                assert e["route"] in rj["paths"][path]["routes"], (stage, path, e)
                assert e["tested"] == (e["route"] in t["tested"]), (stage, path, e["tool"], e["route"])
                value = ((t.get("modes") or {}).get(e.get("mode", "")) or {}).get(e["route"]) or t["routes"].get(e["route"])
                assert value or e.get("note"), f"{e['tool']} has no {e['route']} route and the entry says nothing of it"
                assert e["why"].strip(), (stage, e)
                flags.append(e["ranked"])
            assert flags == sorted(flags, reverse=True), (stage, path, "an unranked entry sits above a ranked one")
    assert entries > 150, entries

    # ---- builder.json: every model's tool exists; the old forms stay first; the new kinds are kit-only
    raw = json.loads(_builder_path(data_dir).read_text(encoding="utf-8"))
    assert raw["kind_order"][:3] == ["still", "shot", "sung"]
    for kind_id in KIT_ONLY:
        assert raw["kinds"][kind_id].get("kit_only") is True, kind_id
        assert kind_id in raw["kind_order"][3:], kind_id
    stage_of = {"shot": "take"}
    for kind_id, kind in raw["kinds"].items():
        assert kind["models"], kind_id
        for m in kind["models"]:
            if m["id"] in GENERIC and kind_id in ("still", "shot", "sung", "talk"):
                continue
            assert m.get("tool") in by_id, f"builder {kind_id}/{m['id']} names tool {m.get('tool')!r}, which tools.json lacks"
            assert stage_of.get(kind_id, kind_id) in by_id[m["tool"]]["stages"], (kind_id, m["id"], m["tool"])
    assert [m["id"] for m in raw["kinds"]["still"]["models"][:2]] == ["with-sheet", "words-only"]
    assert [m["id"] for m in raw["kinds"]["shot"]["models"][:2]] == ["first-frame", "reference"]
    assert raw["kinds"]["sung"]["models"][0]["id"] == "follows-vocal"
    assert raw["kinds"]["talk"]["models"][0]["id"] == "follows-vocal", "a talking take on a tool with no form of its own"
    for wanted in NEW_STILL:
        assert any(m["id"] == wanted for m in raw["kinds"]["still"]["models"]), wanted
    for kind_id, wanted in (("shot", "seedance"), ("shot", "gemini-omni"), ("shot", "h3-first-frame"),
                            ("sung", "h3-reference"), ("sung", "h3-lip-sync"), ("song", "suno-style"), ("song", "lyric-layout")):
        assert any(m["id"] == wanted for m in raw["kinds"][kind_id]["models"]), (kind_id, wanted)
    assert tools.form("still", "gpt-image-2.6") == "gpt-image"  # another version of GPT Image takes the same form
    assert tools.form("take", "seedance-2.5") == "seedance" and tools.form("sung", "h3-max-lip-sync") == "h3-lip-sync"
    assert tools.form("still", "flux-3") == "" and tools.form("map", "whisper-cpu") == ""

    # ---- choices: a Comfy key alone sends through the Router first; nothing at all means paste
    for stage in ("still", "take", "sung"):
        cs = tools.choices(stage, COMFY)
        assert cs and cs[0]["route"] == "router", (stage, cs[:2])
        assert cs[0]["key"] == "COMFY_API_KEY" and cs[0]["ranked"], cs[0]
        assert all(c["route"] in ("router", "paste", "agent", "local") for c in cs), stage
        assert not any(c["route"] == "comfyui" for c in cs), "a Comfy key with no ComfyUI address offered ComfyUI"
        bare = tools.choices(stage, NOTHING)
        assert bare and bare[0]["route"] == "paste", (stage, bare[:1])
        assert all(c["route"] in ("paste", "agent", "local") and not c["key"] for c in bare), stage
        assert bare[0].get("app", {}).get("name"), bare[0]
    assert tools.choices("still", COMFY)[0]["tool"] == "gpt-image-2.6"  # best of four on her, live 2026-11-27
    assert any(c["tool"] == "seedream-5-pro" for c in tools.choices("still", COMFY)[:3])
    assert tools.choices("take", COMFY)[0]["tool"] == "seedance-2.5"
    assert tools.choices("sung", COMFY)[0]["tool"] == "minimax-h3"
    assert tools.choices("still", NOTHING)[0]["tool"] == "gpt-image-2.5"
    assert [c["route"] for c in tools.choices("voice", NOTHING)] == [], "a voice line needs a key or an agent tool"
    own = tools.choices("sung", OWN)
    assert own[0]["route"] == "comfyui" and own[0]["tool"] == "h3-max-lip-sync" and own[0]["tested"], own[0]
    assert own[0]["model"] == "MinimaxHailuo03MaxLipSyncNode"
    take_own = tools.choices("take", OWN)[0]
    assert take_own["model"] == "ByteDance2FirstLastFrameNode" and take_own["mode"] == "first-frame"
    named = tools.choices("still", {"apps": ["Midjourney"], "local": []})
    assert named[0]["tool"] == "midjourney-8.2", "an app the person named leads the paste choices"
    assert tools.choices("map", {"local": ["whisper-cpu"]}, gives="words")[0]["tool"] == "whisper-cpu"
    assert all(c["kind"] == "video" for c in tools.choices("edit", COMFY, kind="video"))

    # ---- best: the first choice, overrides, and a Problem that says what to add
    lip = tools.best("sung", FAL)
    assert (lip["tool"], lip["route"], lip["form"]) == ("h3-max-lip-sync", "fal", "h3-lip-sync"), lip
    assert tools.best("still", COMFY, route="paste")["route"] == "paste"
    assert tools.best("still", COMFY, tool="gpt-image-2.5")["route"] == "router", "a named tool sends before it pastes"
    assert tools.best("still", COMFY, tool="midjourney-8.2")["route"] == "paste"
    assert tools.best("take", OWN, tool="kling-4")["route"] == "comfyui"
    for args, needle in ((("sung", NOTHING, "h3-max-lip-sync"), "FAL_KEY"), (("still", NOTHING, "no-such-tool"), "no tool"),
                         (("still", NOTHING, "suno"), "does not make stills"),
                         (("take", COMFY, "grok-imagine-video-1.5"), "ruled out"),
                         (("still", NOTHING, "seedream-5-pro", "router"), "COMFY_API_KEY"),
                         (("still", NOTHING, "seedream-5-pro", "xai"), "no route"),
                         (("map", NOTHING), "faster-whisper"), (("still", NOTHING, "", "teleport"), "no route"),
                         (("song", FAL, "elevenlabs-music", "fal"), "--route elevenlabs"),
                         (("song", FAL, "elevenlabs-music"), "ELEVENLABS_API_KEY"),
                         (("song", FAL, "lyria-3.5"), "cannot send Lyria 3.5"),
                         (("voice", FAL, "xai-tts", "fal"), "cannot send")):
        try:
            tools.best(*args)
            raise AssertionError(f"best{args[:1] + args[2:]} should have refused")
        except Problem as exc:
            assert needle in str(exc), (args[0], args[2:], str(exc))
            assert "—" not in str(exc)

    # ---- unlocks: plain lines, and profile.py uses them
    for prof, needle in ((NOTHING, "COMFY_API_KEY"), (COMFY, "through Comfy Router"), (OWN, "on your ComfyUI"),
                         (FAL, "with your fal key")):
        lines = tools.unlocks(dict(prof, ffmpeg={"path": "ffmpeg"}))
        assert len(lines) >= 10 and all(isinstance(x, str) and x.strip() for x in lines), lines
        assert any(needle in x for x in lines), (needle, lines)
        for line in lines:
            assert "—" not in line and "{" not in line, line
        # watching takes: only what the kit makes for the agent to look at (mouth strips of sung and talking takes)
        watch = [x for x in lines if x.startswith("Watching takes:")]
        assert len(watch) == 1 and "contact sheet" not in watch[0].lower(), watch
    bare = next(x for x in tools.unlocks(dict(NOTHING, ffmpeg={"path": "ffmpeg"})) if x.startswith("Watching takes:"))
    assert "on the mouth strips the kit's check makes for sung and talking takes" in bare, bare
    # sheets and stills share a line only while the same tools make both: with a Comfy key their first choices differ
    said = {x.split(":")[0]: x for x in tools.unlocks(dict(COMFY))}
    for stage, label in (("sheet", "Sheets"), ("still", "Stills")):
        assert said[label].startswith(f"{label}: {tools.choices(stage, dict(COMFY))[0]['name']} "), said
    assert "Sheets and stills" not in said and any(x.startswith("Sheets and stills: ") for x in tools.unlocks(NOTHING))
    assert any("ffmpeg" in x for x in tools.unlocks(NOTHING)), "no ffmpeg in the profile: the lines must say so"
    assert profile._unlocks(dict(COMFY)) == tools.unlocks(dict(COMFY)), "profile.py does not use tools.unlocks"

    # ---- every builder form passes the kit's own check; the site's builder agrees when it is here
    import si01

    merged = _merged_builder(data_dir)
    specs = _specs(merged)
    built = [si01.build(dict(s), merged) for s in specs]
    for spec, res in zip(specs, built):
        assert res["prompt"].strip(), spec
        assert "{" not in re.sub(r"\[[^\]]*\]", "", res["prompt"]), (spec, res["prompt"][:200])
        fixes = [f["message"] for f in si01.check(res["prompt"], res["kind"]) if f["level"] == "fix"]
        assert not fixes, (spec, fixes[0])
        if res["kind"] in ("song", "voice", "sfx", "sheet", "edit"):
            assert not res["attach"], (spec, "this form attaches nothing of hers")
    builder_js = data_dir.parent / "build" / "static" / "assets" / "builder.js"
    node = shutil.which("node")
    work = fixtures.workdir("tools")
    try:
        if node and builder_js.exists():
            (work / "data.json").write_text(json.dumps(merged), encoding="utf-8")
            (work / "specs.json").write_text(json.dumps(specs), encoding="utf-8")
            (work / "run.js").write_text(
                "const fs=require('fs');require(process.argv[2]);"
                "const d=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));"
                "const s=JSON.parse(fs.readFileSync(process.argv[4],'utf8'));"
                "process.stdout.write(JSON.stringify(s.map(x=>globalThis.SI01Builder.build(d,x))));", encoding="utf-8")
            done = subprocess.run([node, str(work / "run.js"), str(builder_js), str(work / "data.json"),
                                   str(work / "specs.json")], capture_output=True, text=True, timeout=60)
            assert done.returncode == 0, done.stderr[-300:]
            for spec, a, b in zip(specs, built, json.loads(done.stdout)):
                assert a == b, ("the site's builder and the kit's disagree", spec, [k for k in a if a[k] != b.get(k)])

        # ---- the command line builds each new still form, as a stranger's machine runs it (-I)
        script = _cli_script(work / "kit", merged, data_dir)
        for model in NEW_STILL:
            done = subprocess.run([sys.executable, "-I", str(script), "build", "still", "--model", model, "--json",
                                   "--scene", "She stands at the rail of a rooftop at dawn."],
                                  capture_output=True, text=True, timeout=60, cwd=str(work))
            assert done.returncode == 0, (model, done.stderr[-300:])
            res = json.loads(done.stdout)
            assert res["kind"] == "still" and "rooftop at dawn" in res["prompt"] and len(res["prompt"]) > 400, (model, res)
            assert res["model"] == next(m["name"] for m in merged["kinds"]["still"]["models"] if m["id"] == model)
            assert res["attach"], (model, "a still form attaches her sheet")
        mj = subprocess.run([sys.executable, "-I", str(script), "build", "still", "--model", "midjourney", "--aspect", "9:16",
                             "--prompt-only"], capture_output=True, text=True, timeout=60, cwd=str(work))
        assert mj.returncode == 0 and mj.stdout.rstrip().endswith("--ar 9:16 --raw --hd --v 8.2"), mj.stdout[-200:]
        assert "\n" not in mj.stdout.strip(), "the Midjourney form is one line to paste"
    finally:
        fixtures.cleanup(work)
