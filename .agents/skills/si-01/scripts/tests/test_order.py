"""order: the routed tool and its form from the profile, her sheet and the other sheets a shot names, paste cards
with no key, drafts written again for a new route, locked orders never written over, the next attempt for a named
shot, a take from the picked still with its length rounded up to what the tool allows, a sung and a talking take
with the slice cut when it is missing, a shot of the wrong kind refused, sheets, a repair, voice lines, sound
effects, a song through the agent, and the word check's flags in the note. Round 3: a take of her shot with no
still is made from her sheets (mode reference); a take with a still starts on it alone, even when the route's mode
is reference; a talking take follows its line's picked voice file (slice --from); her sheets are found beside
$SI01_DATA's folder. Round 4: a card edited by hand follows its order; the sheets of other people and the place go
to GPT Image, Seedream and Nano Banana as named pictures after hers, and to a sheet its entry names; --quality draft
or final in a take's fields and note, read by Comfy Router (Seedance 480p draft, H3 768P draft and 2K final);
order voice --design writes the film's voice design; every tool named with its --tool id."""

import html
import json
import os
import re
import types
from pathlib import Path

import fixtures

A = types.SimpleNamespace
SAFE = {"aspect", "duration", "mode", "loop", "lyrics", "voice", "voice_id", "quality"}


def _profile(cfg: Path, prof: dict) -> None:
    (cfg / "si01").mkdir(parents=True, exist_ok=True)
    (cfg / "si01" / "have.json").write_text(json.dumps(prof), encoding="utf-8")


def _order(folder: Path, ident: str) -> dict:
    return json.loads((folder / "orders" / f"{ident}.json").read_text(encoding="utf-8"))


def final_from_case():
    """order take --final-from: a Seedance draft through your own ComfyUI or Comfy Router is finished from the task id
    make kept with the take (its motion kept); a MiniMax H3 draft through the Router is made again at 2K from its own
    video; a paste draft, or a draft whose id was not kept, gets a new take at final quality, said plainly. Several
    takes: the picked one, or the one named. The final goes where its draft went, and plain refusals for the rest."""
    from si01kit import film, make, order
    from si01kit.adapters import comfy_router
    from si01kit.out import Problem

    folder = fixtures.film("final-from", shots=4)
    cfg = fixtures.workdir("final-from-config")
    env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "APPDATA", "COMFY_API_KEY")}
    f = str(folder)
    take = folder / "takes" / "s01.mp4"  # the fixture's own take stands in for every draft's file

    def draft(oid, stage, shot, tool, route, model, takes, request=None, quality="draft", attach=None, n_takes=None):
        """A draft order that came back: its takes as files with their sidecars (meta: the draft id per take)."""
        results = []
        for k, meta in enumerate(takes, 1):
            rel = f"takes/{oid}-{k}.mp4"
            (folder / rel).write_bytes(take.read_bytes())
            side = {"order": oid, "stage": stage, "shot": shot, "tool": tool, "route": route,
                    "request": (request or {}).get("id", "r-1"), "file": rel, "facts": {"duration": 5.5}}
            if meta:
                side["meta"] = meta
            (folder / rel).with_suffix(".json").write_text(json.dumps(side), encoding="utf-8")
            results.append(rel)
        req = dict(request or {"id": "r-1"}, status="done", take=1, takes=n_takes or len(takes))
        o = {"id": oid, "stage": stage, "shot": shot, "tool": tool, "route": route, "model": model,
             "prompt": "She looks up at the lights.", "fields": {"duration": 5, "aspect": "16:9", "quality": quality},
             "attach": attach or [{"name": "the first frame", "file": f"stills/{shot}.png", "role": "first_frame"}],
             "count": len(takes), "unit": "second", "quantity": 5 * len(takes), "status": "done", "requests": [req],
             "results": results, "note": "", "target": shot}
        (folder / "orders" / f"{oid}.json").write_text(json.dumps(o), encoding="utf-8")

    def final(stage="take", ref="", **more):
        kw = dict(film=f, stage=stage, shots="", tool="", route="", count=None, final_from=ref)
        kw.update(more)
        return order.cmd_order(A(**kw))

    def refused(needle, stage="take", ref="", **more):
        try:
            final(stage, ref, **more)
        except Problem as exc:
            assert needle in str(exc), exc
            return
        raise AssertionError(f"--final-from {ref} should have been refused")

    try:
        os.environ["XDG_CONFIG_HOME"] = str(cfg)
        os.environ["APPDATA"] = str(cfg)
        os.environ["COMFY_API_KEY"] = "made-up-final-from-test-key"  # Router previews only; nothing is sent
        _profile(cfg, {"local": []})
        data = film.load(folder)
        data["shots"][1]["kind"] = "sung"
        film.save(folder, data)

        # 1. a Seedance draft on your own ComfyUI: finished from the draft_task_id kept with the take
        draft("tk-s01-01", "take", "s01", "seedance-2.5", "comfyui", "ByteDance2FirstLastFrameNode",
              [{"draft_task_id": "cgt-comfy-1"}])
        res = final(ref="tk-s01-01")
        o = _order(folder, "tk-s01-02")
        assert res["result"]["way"] == "draft-to-final" and res["result"]["orders"] == ["tk-s01-02"], res["result"]
        assert o["fields"] == {"draft_task": "cgt-comfy-1", "quality": "final"} and o["attach"] == [], o
        assert o["model"] == "ByteDance2DraftToFinalVideoNode" and o["route"] == "comfyui" and o["count"] == 1, o
        assert o["final_from"] == {"order": "tk-s01-01", "take": 1, "file": "takes/tk-s01-01-1.mp4",
                                   "way": "draft-to-final", "draft_task": "cgt-comfy-1"}, o["final_from"]
        assert o["status"] == "draft" and o["quantity"] == 5 and "keeps the draft's motion" in res["line"], res["line"]
        assert res["command"].startswith("si01.py lock orders:tk-s01-02"), res["command"]
        # written again while it is a draft; a done draft is never written over
        assert final(ref="tk-s01-01", count=3)["result"]["orders"] == ["tk-s01-02"]
        assert "one take, so --count is not used" in _order(folder, "tk-s01-02")["note"]

        # 2. several takes in one request, each with its own id: the picked one, or the one named
        draft("tk-s03-01", "take", "s03", "seedance-2.5", "comfyui", "ByteDance2FirstLastFrameNode",
              [{"draft_task_id": "cgt-a"}, {"draft_task_id": "cgt-b"}])
        refused("made 2 takes", ref="tk-s03-01")
        assert not (folder / "orders" / "tk-s03-02.json").exists(), "nothing is written when the take is unclear"
        data = film.load(folder)
        data["shots"][2]["take"] = "takes/tk-s03-01-2.mp4"
        film.save(folder, data)
        final(ref="tk-s03-01")
        assert _order(folder, "tk-s03-02")["fields"]["draft_task"] == "cgt-b"
        final(ref="tk-s03-01-1")
        assert _order(folder, "tk-s03-02")["fields"]["draft_task"] == "cgt-a"
        final(ref="takes/tk-s03-01-2.mp4")
        assert _order(folder, "tk-s03-02")["final_from"]["take"] == 2
        # ...and an older request whose info holds both ids, in the order their files were saved
        draft("tk-s03-03", "take", "s03", "seedance-2.5", "comfyui", "ByteDance2FirstLastFrameNode", [{}, {}],
              request={"id": "r-3", "info": {"draft_task_id": ["cgt-c", "cgt-d"]}})
        final(ref="tk-s03-03-2")
        assert _order(folder, "tk-s03-04")["fields"]["draft_task"] == "cgt-d"

        # 3. a Seedance draft through Comfy Router: its task id from the poll's facts; the Router asks for content
        # draft_task at 1080p
        draft("tk-s04-01", "take", "s04", "seedance-2.5", "router", "byteplus/dreamina-seedance-2-5-260628", [{}],
              request={"id": "rid-4", "facts": {"id": "cgt-router-4", "resolution": "480p"}})
        res = final(ref="tk-s04-01")
        o = _order(folder, "tk-s04-02")
        assert o["fields"] == {"draft_task": "cgt-router-4", "quality": "final"}, o["fields"]
        assert o["model"] == "byteplus/dreamina-seedance-2-5-260628" and "not run it ourselves" in o["note"], o
        body = comfy_router.preview(o, folder)["body"]
        assert body["content"] == [{"type": "draft_task", "draft_task": {"id": "cgt-router-4"}}], body
        assert body["resolution"] == "1080p", body

        # 4. a MiniMax H3 sung draft through the Router: made again at 2K from the take's own video
        draft("sg-s02-01", "sung", "s02", "minimax-h3", "router", "minimax/minimax-h3", [{}],
              attach=[{"name": "Image 1", "file": "stills/s02.png", "role": "reference"},
                      {"name": "Audio 1", "file": "song/slices/s02.wav", "role": "audio"}])
        refused("is a sung take order", ref="sg-s02-01")
        res = final("sung", "sg-s02-01")
        o = _order(folder, "sg-s02-02")
        assert res["result"]["way"] == "regenerate" and o["fields"]["mode"] == "regenerate", o
        assert o["attach"] == [{"name": "@Video1: the draft take, made again at 2K", "file": "takes/sg-s02-01-1.mp4",
                                "role": "video"}], o["attach"]
        body = comfy_router.preview(o, folder)["body"]
        assert [c.get("role") for c in body["content"]] == [None, "base_video"] and body["resolution"] == "2K", body
        assert "si01.py check takes/sg-s02-02-1.mp4 --kind sung" in o["note"], o["note"]

        # 5. a paste draft (an app): a new take at final quality from the draft's prompt and pictures, said plainly
        draft("tk-s04-03", "take", "s04", "seedance-2.5", "paste", "dreamina", [{}])
        res = final(ref="tk-s04-03")
        o = _order(folder, "tk-s04-04")
        assert res["result"]["way"] == "new" and o["fields"]["quality"] == "final" and "draft" not in o["fields"], o
        assert o["attach"] == [{"name": "the first frame", "file": "stills/s04.png", "role": "first_frame"}], o
        assert "It will be a new take" in res["line"] and "motion will not be the draft's" in res["line"], res["line"]
        assert (folder / "orders" / "cards" / "tk-s04-04.md").exists(), "a paste order gets its card"
        assert final(ref="tk-s04-03", route="app")["result"]["orders"] == ["tk-s04-04"]  # app names the paste route
        # 6. a ComfyUI draft whose id was never kept: a new take, and why
        draft("tk-s01-03", "take", "s01", "seedance-2.5", "comfyui", "ByteDance2FirstLastFrameNode", [{}])
        res = final(ref="tk-s01-03")
        assert res["result"]["way"] == "new" and "kept no draft task id" in res["line"], res["line"]

        # make says how each draft's final will be made
        orders = [_order(folder, i) for i in ("tk-s01-01", "sg-s02-01", "tk-s04-03")]
        said = make._draft_lines(folder, orders, [{"order": o["id"], "file": o["results"][0]} for o in orders])
        assert len(said) == 3 and "keeps its motion" in said[0] and "keeps its performance" in said[1], said
        assert "will be a new take" in said[2] and "--final-from tk-s04-03" in said[2], said

        # refusals
        draft("tk-s01-09", "take", "s01", "seedance-2.5", "comfyui", "ByteDance2FirstLastFrameNode",
              [{"draft_task_id": "x"}], quality="final")
        refused("is a final already", ref="tk-s01-09")
        refused("No order tk-s09-01", ref="tk-s09-01")
        refused("has no take 7", ref="tk-s01-01-7")
        refused("is the draft of s01, not s02", ref="tk-s01-01", shots="s02")
        refused("A final is made where its draft was", ref="tk-s01-01", route="router")
        refused("takes no --quality draft", ref="tk-s01-01", quality="draft")
        refused("--final-from is for takes", "still", "tk-s01-01")
        (folder / "orders" / "tk-s01-10.json").write_text(json.dumps(
            {"id": "tk-s01-10", "stage": "take", "shot": "s01", "tool": "seedance-2.5", "route": "comfyui",
             "fields": {"quality": "draft"}, "status": "sent", "requests": [], "results": []}), encoding="utf-8")
        refused("has no take back yet", ref="tk-s01-10")
    finally:
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(cfg)


def size_case():
    """Round 5 (2026-11-28): --size large asks a still or a sheet for the biggest picture its tool makes at the film's
    shape, in each route's own terms (a width and height, a resolution name, a setting on a paste card), and a size
    the tool cannot make is refused before any order is written; a paste still's prompt names its shape in words,
    since an app reads the prompt and not the card's settings."""
    from si01kit import film, order
    from si01kit.adapters import comfy_router
    from si01kit.out import Problem

    folder = fixtures.film("order-size", shots=2)
    cfg = fixtures.workdir("order-size-config")
    env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "APPDATA", "COMFY_API_KEY")}
    f = str(folder)

    def order_(stage, shots="s01", tool="", size="", **more):
        return order.cmd_order(A(film=f, stage=stage, shots=shots, tool=tool, route="", count=None, size=size, **more))

    def refused(needle, stage="still", **more):
        try:
            order_(stage, **more)
        except Problem as exc:
            assert needle in str(exc), exc
            return
        raise AssertionError(f"order {stage} {more} should have been refused")

    try:
        os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = str(cfg)
        os.environ["COMFY_API_KEY"] = "made-up-size-test-key"  # for the Router preview only; nothing is sent
        data = film.load(folder)
        fixtures.still(folder / "sheets", "si01-sheet.jpg", "gray")
        data["cast"][0]["sheets"] = ["sheets/si01-sheet.jpg"]
        for s in data["shots"]:
            s["still"], s["take"] = "", ""
        data["shots"][0]["framing"] = "medium"
        film.save(folder, data)
        # the rules, on their own
        assert order.parse_size("") == "" and order.parse_size(" LARGE ") == "large"
        assert order.parse_size("3840x2160") == (3840, 2160) and order.parse_size("2048*1152") == (2048, 1152)
        for bad in ("huge", "100x100", "9000x100"):
            try:
                order.parse_size(bad)
                raise AssertionError(f"--size {bad} should be refused")
            except Problem:
                pass
        assert order.largest_wh(16 / 9, 16, 8_300_000, 3840) == (3840, 2160)
        assert order.largest_wh(16 / 9, 16, 4_194_304, 4096) == (2704, 1520)
        assert order.largest_wh(16 / 9, 16, 4_620_000, 4096) == (2848, 1600)  # what ran through ComfyUI
        assert order.largest_wh(1.0, 16, 8_300_000, 3840) == (2880, 2880)
        assert order.largest_wh(9 / 16, 16, 8_300_000, 3840) == (2160, 3840)
        assert order.shape_words("16:9") == "a 16:9 landscape picture, wider than it is tall"
        assert order.shape_words("9:16") == "a 9:16 portrait picture, taller than it is wide"
        assert order.shape_words("1:1") == "a square 1:1 picture, as wide as it is tall" and order.shape_words("") == ""

        # no key: a paste card. The prompt names the shape after its framing; the size is a setting on the card
        _profile(cfg, {"local": []})
        order_("still", size="large")
        o = _order(folder, "st-s01-01")
        assert o["route"] == "paste", o
        paras = o["prompt"].split("\n\n")
        at = paras.index("Shape: a 16:9 landscape picture, wider than it is tall.")
        assert paras[at - 1].startswith("Medium shot from the waist up") and paras[at + 1].startswith("Scene:"), paras
        assert o["info"]["size"] == "the largest size it offers" and "size" not in o["fields"], o
        card = (folder / "orders" / "cards" / "st-s01-01.md").read_text(encoding="utf-8")
        assert "- Size: the largest size it offers" in card and "Shape: a 16:9 landscape picture" in card, card
        order_("still", shots="s02")  # with no --size the paste prompt still names its shape
        assert "Shape: a 16:9 landscape picture, wider than it is tall." in _order(folder, "st-s02-01")["prompt"]
        assert "size" not in _order(folder, "st-s02-01")["info"]

        # a Comfy key: GPT Image 2.6 through Comfy Router asks for its biggest 16:9 picture, and the Router sends it
        _profile(cfg, {"keys": {"COMFY_API_KEY": "env"}, "local": []})
        res = order_("still", size="large")
        o = _order(folder, "st-s01-01")
        assert (o["route"], o["tool"], o["fields"].get("size")) == ("router", "gpt-image-2.6", "3840x2160"), o
        assert "Shape:" not in o["prompt"], "a route that takes the shape in its fields keeps the prompt as it was"
        assert "Size: 3840x2160, the biggest GPT Image 2.6" in res["line"] and res["result"]["size"] == \
            {"st-s01-01": "3840x2160"}, (res["line"], res["result"])
        assert comfy_router.preview(o, folder)["body"]["size"] == "3840x2160"
        order_("still", size="large", tool="seedream-5-pro")  # Seedream 5.0 Pro on the Router: its own pixel cap
        assert _order(folder, "st-s01-01")["fields"]["size"] == "2704x1520"
        order_("still", size="2560x1440")
        assert _order(folder, "st-s01-01")["fields"]["size"] == "2560x1440"
        refused("at most 8.30 megapixels", size="4096x4096")
        refused("Its biggest at 16:9 is 3840x2160", size="4096x4096")
        refused("every side a multiple of 16", size="2000x1125")
        # a tool asked for a resolution by name gets its largest; a width and height is refused for it
        order_("still", size="large", tool="nano-banana-2.1")
        o = _order(folder, "st-s01-01")
        assert o["fields"].get("resolution") == "4K" and "size" not in o["fields"], o["fields"]
        refused("takes a resolution (1K, 2K and 4K)", size="3840x2160", tool="nano-banana-2.1")
        # a take has no --size
        refused("--size is for stills and sheets", stage="take", size="large")
        assert _order(folder, "st-s02-01")["status"] == "draft"
    finally:
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(cfg)


def audit_case():
    """Audit (2026-12-14): a take's repair on a tool with no form of its own (Runway Aleph2) is written in the edit
    kind's form for a take, never a still's; --size large asks OpenRouter and Replicate for the tool's largest
    resolution, since their connectors send it; a final from a paste draft takes --route app, the paste route; one
    key alone never lands a song, a sound or a sung shot on a route whose connector refuses it."""
    from si01kit import film, order
    from si01kit.adapters import rest
    from si01kit.out import Problem

    folder = fixtures.film("order-audit", shots=2)
    cfg = fixtures.workdir("order-audit-config")
    keys = ("COMFY_API_KEY", "OPENROUTER_API_KEY", "REPLICATE_API_TOKEN")
    env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "APPDATA") + keys}
    f = str(folder)
    try:
        os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = str(cfg)
        for k in keys:
            os.environ[k] = "made-up-audit-test-key"  # requests are built offline; nothing is sent
        _profile(cfg, {"keys": {k: "env" for k in keys}, "local": []})
        data = film.load(folder)
        data["shots"][0]["still"] = ""
        data["shots"][0]["change"] = "Her cap sits straight on her head, the gold eagle centred above the visor."
        film.save(folder, data)
        order.cmd_order(A(film=f, stage="edit", shots="s01", tool="runway-aleph2", route="router", count=None))
        o = _order(folder, "ed-s01-01")
        assert o["info"]["edits"] == "take" and o["form"] == "seedance", (o["info"], o["form"])
        assert o["prompt"].startswith("In @Video1, Her cap sits straight") and "Image 1" not in o["prompt"], o["prompt"]
        for route in ("openrouter", "replicate"):
            order.cmd_order(A(film=f, stage="still", shots="s02", tool="nano-banana-2.1", route=route, count=None,
                              size="large"))
            o = _order(folder, "st-s02-01")
            assert o["route"] == route and o["fields"].get("resolution") == "4K", (route, o["fields"])
            body = rest.request_for(o, folder)["body"]
            assert (body.get("input") or body).get("resolution") == "4K", (route, body)
        # the catalog offers only routes the kit can send: no song or sound on a plain REST service (rest.py sends
        # pictures and video), no sung or talking shot on OpenRouter (it takes their sound only at a public address)
        from si01kit import adapters, tools
        for stage in ("sheet", "still", "edit", "take", "sung", "talk", "voice", "sfx", "song"):
            for path in tools.PATHS:
                for e in tools.load()["stages"][stage].get(path) or []:
                    if adapters.ROUTES.get(e["route"]) == "rest":
                        assert tools.tool(e["tool"])["kind"] in ("image", "video", "lipsync"), (stage, e)
                        assert not (stage in ("sung", "talk") and e["route"] == "openrouter"), (stage, e)
        for key, stage, route in (("FAL_KEY", "song", "fal"), ("REPLICATE_API_TOKEN", "song", "replicate"),
                                  ("REPLICATE_API_TOKEN", "sfx", "replicate"), ("OPENROUTER_API_KEY", "sung", "openrouter"),
                                  ("OPENROUTER_API_KEY", "talk", "openrouter")):
            try:
                c = tools.best(stage, {"keys": {key: "env"}, "local": []})
            except Problem:  # nothing to offer is said plainly, and is not an order make refuses
                continue
            assert c["route"] != route, (key, stage, c["tool"], c["route"])
    finally:
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(cfg)


def run():
    final_from_case()
    size_case()
    audit_case()
    from si01kit import cards, film, order, song, tools
    from si01kit.adapters import comfy_router, elevenlabs
    from si01kit.out import Problem, arg, runnable, short_form

    folder = fixtures.film("order-test", shots=4)
    cfg = fixtures.workdir("order-config")
    kit = fixtures.workdir("order-kit")
    env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "APPDATA", "SI01_DATA", "COMFY_API_KEY")}
    real_best, real_slice = tools.best, song.cmd_slice
    f = str(folder)

    def order_(stage, shots="", route="", tool="", count=None, **more):
        return order.cmd_order(A(film=f, stage=stage, shots=shots, tool=tool, route=route, count=count, **more))

    def refused(stage, shots="", needle="", **more):
        try:
            order_(stage, shots, **more)
        except Problem as exc:
            assert needle in str(exc), exc
            return
        raise AssertionError(f"order {stage} {shots} {more} should have been refused")

    def router_body(ident):  # what Comfy Router would be sent for an order, offline (a made-up key is set for this)
        return comfy_router.preview(_order(folder, ident), folder)["body"]

    try:
        os.environ["XDG_CONFIG_HOME"] = str(cfg)
        os.environ["APPDATA"] = str(cfg)
        os.environ["COMFY_API_KEY"] = "made-up-order-test-key"  # for the Router previews only; nothing is sent
        _profile(cfg, {"local": []})  # no keys at all
        data = film.load(folder)
        fixtures.still(folder / "sheets", "si01-sheet.jpg", "gray")
        fixtures.still(folder / "sheets", "maya.jpg", "pink")
        data["cast"][0]["sheets"] = ["sheets/si01-sheet.jpg"]
        data["cast"].append({"id": "c01", "name": "Maya", "sheets": [],
                             "description": "A tall woman in her thirties, short grey hair, a long green raincoat."})
        data["places"] = [{"id": "p01", "name": "the rooftop", "sheets": [],
                           "description": "A flat concrete rooftop, 20 metres square, with one steel water tank."}]
        for s in data["shots"]:
            s["still"], s["take"] = "", ""
        s1, s2, s3, s4 = data["shots"]
        s1.update(action="0-2 s: she turns her head to the camera.", cast=["si01", "c01"], place="p01", camera="push")
        s2.update(kind="sung", line="hello world I saw", camera="orbit")
        s3.update(kind="talk", line="I saw the worst of you")
        s4.update(kind="still")
        film.save(folder, data)

        # no key: paste orders for ChatGPT, her sheet first, a card each and one page
        res = order_("still")
        ids = res["result"]["orders"]
        assert ids == [f"st-s0{i}-01" for i in range(1, 5)] and res["result"]["route"] == "paste", res["result"]
        o1 = _order(folder, "st-s01-01")
        assert o1["tool"] == "gpt-image-2.5" and o1["info"]["app"] == "chatgpt" and o1["status"] == "draft", o1
        # her hello, world references, in order: the look, her face, her sheet
        assert [a["file"] for a in o1["attach"][:3]] == ["sheets/si01-hw-look.jpg", "sheets/si01-hw-face.jpg",
                                                          "sheets/si01-hw-sheet.jpg"], o1["attach"]
        assert o1["attach"][0]["name"] == "Image 1: The hello, world look", o1["attach"]
        assert "Scene: test scene 1" in o1["prompt"] and o1["unit"] == "image" and o1["quantity"] == 1, o1
        assert "Maya, the rooftop have no sheet yet" in o1["note"], o1["note"]
        assert "SI-01 is singing" in _order(folder, "st-s02-01")["prompt"]
        assert "SI-01 is singing" not in o1["prompt"]
        for i in ids:
            card = (folder / "orders" / "cards" / f"{i}.md").read_text(encoding="utf-8")
            assert f"{i}.png" in card and "```prompt" in card and "chatgpt.com" in card, card[:300]
            assert "GPT Image 2.5 (--tool gpt-image-2.5) in ChatGPT" in card, card[:300]
            assert "--route app" not in card and "(--route paste --tool seedream-5-pro)" in card, card
            assert ("si01.py order sheet makes one" not in card) or short_form("si01.py order sheet") in card, card
            assert "Leave her description" in card and runnable(f"si01.py make --film {arg(folder)}") in card, card
            assert runnable(f"si01.py order still --shots {_order(folder, i)['shot']} --tool gpt-image-2.5 --route paste "
                            f"--film {arg(folder)}") in card, card  # a new attempt goes where this one went
        page = (folder / "orders" / "cards.html").read_text(encoding="utf-8")
        assert html.escape(runnable(f"si01.py make --film {arg(folder)}")) in page, page[:600]
        assert page.count('<section class="card"') == 4 and "4 open cards" in page, page[:300]
        assert "src=\"http" not in page and "href=\"http" not in page and "<script src" not in page
        assert "Wrote 4 still orders for GPT Image 2.5 (--tool gpt-image-2.5) by paste in ChatGPT" in res["line"]

        # a shot she is not in: its card says nothing about her, and nothing goes with it, so no line on attaching
        data = film.load(folder)
        film.shot(data, "s04")["cast"] = []
        film.save(folder, data)
        order_("still", shots="s04")
        card = (folder / "orders" / "cards" / "st-s04-01.md").read_text(encoding="utf-8")
        o4 = _order(folder, "st-s04-01")
        assert o4["info"]["her"] is False and not o4["attach"], o4
        assert "Leave her description" not in card and "Attach " not in o4["note"], (card, o4["note"])
        assert not re.search(r"\b(her|she)\b|SI-01", o4["note"]) and "On ComfyUI" not in o4["note"], o4["note"]
        data = film.load(folder)
        film.shot(data, "s04")["cast"] = ["si01"]
        film.save(folder, data)
        order_("still", shots="s04")

        # a card follows its order: a draft's prompt changed by hand reaches its card and the page at the next order
        o2 = _order(folder, "st-s02-01")
        o2["prompt"] += "\n\nThe watch deck's steel rail runs behind her."
        (folder / "orders" / "st-s02-01.json").write_text(json.dumps(o2), encoding="utf-8")
        res = order_("still", shots="s03")
        assert "watch deck's steel rail" in (folder / "orders" / "cards" / "st-s02-01.md").read_text(encoding="utf-8")
        assert "watch deck&#x27;s steel rail" in (folder / "orders" / "cards.html").read_text(encoding="utf-8")
        assert "Wrote the paste card of st-s02-01 again" in res["line"], res["line"]
        assert "paste card of st-s01-01" not in res["line"], res["line"]  # unchanged orders keep their cards

        # a Comfy key: the drafts are written again for Comfy Router, and their cards go
        _profile(cfg, {"keys": {"COMFY_API_KEY": "env"}, "local": []})
        data = film.load(folder)
        data["cast"][1]["sheets"] = ["sheets/maya.jpg"]
        film.save(folder, data)
        res = order_("still")
        assert res["result"]["orders"] == ids and res["result"]["route"] == "router", res["result"]
        o1 = _order(folder, "st-s01-01")
        # GPT Image 2.6 leads the stills on a Comfy key (best of four on her, live 2026-11-27), her sheet first
        assert o1["tool"] == "gpt-image-2.6" and o1["form"] == "gpt-image", o1
        assert [a["file"] for a in o1["attach"]][:4] == ["sheets/si01-hw-look.jpg", "sheets/si01-hw-face.jpg", "sheets/si01-hw-sheet.jpg", "sheets/maya.jpg"], o1["attach"]
        # the Seedream form, asked for by id, still writes its own layout
        res = order_("still", tool="seedream-5-pro")
        assert res["result"]["orders"] == ids and res["result"]["route"] == "router", res["result"]
        o1 = _order(folder, "st-s01-01")
        assert o1["tool"] == "seedream-5-pro" and o1["form"] == "seedream", o1
        assert not (folder / "orders" / "cards" / "st-s01-01.md").exists()
        assert "no open paste cards" in (folder / "orders" / "cards.html").read_text(encoding="utf-8")
        assert "Seedream 5.0 Pro (--tool seedream-5-pro) through Comfy Router" in res["line"], res["line"]
        # each of her pictures is named for what it shows, in the order attached; Maya's sheet follows as Image 4, and
        # Seedream's sentence that read every attached picture as her now names the two of them
        assert [a["file"] for a in o1["attach"]] == ["sheets/si01-hw-look.jpg", "sheets/si01-hw-face.jpg", "sheets/si01-hw-sheet.jpg", "sheets/maya.jpg"], o1["attach"]
        assert o1["attach"][3]["name"] == "Image 4: the sheet of Maya", o1["attach"]
        paras = o1["prompt"].split("\n\n")
        named = paras[0].split("\n")
        assert [x[:9] for x in named] == ["Image 1: ", "Image 2: ", "Image 3: "], paras[0]
        assert named[0].startswith("Image 1: SI-01's face, hair and cap") and "close-up" in named[1] and \
            named[2].startswith("Image 3: SI-01's character sheet"), paras[0]
        assert "Image 4: the sheet of Maya, who is also in this shot: take only Maya's design from it." in o1["prompt"]
        assert "take nothing from the attached pictures but her and Maya." in o1["prompt"], o1["prompt"][:900]
        assert "Not attached" not in o1["note"] and "the rooftop has no sheet yet" in o1["note"], o1["note"]
        # with the place's sheet too: Image 3, and Seedream draws the place from it
        fixtures.still(folder / "sheets", "roof.jpg", "brown")
        data = film.load(folder)
        data["places"][0]["sheets"] = ["sheets/roof.jpg"]
        film.save(folder, data)
        order_("still", shots="s01", tool="seedream-5-pro")
        o1 = _order(folder, "st-s01-01")
        assert [a["file"] for a in o1["attach"]] == ["sheets/si01-hw-look.jpg", "sheets/si01-hw-face.jpg", "sheets/si01-hw-sheet.jpg", "sheets/maya.jpg", "sheets/roof.jpg"]
        assert "Image 5: the place, the rooftop: take its layout, materials and light from it" in o1["prompt"]
        assert ("Draw the place from these words and from its sheet, Image 5, and take nothing else from the attached "
                "pictures but her and Maya.") in o1["prompt"], o1["prompt"][:1200]
        # GPT Image: the same pictures, named the same way
        order_("still", shots="s01", tool="gpt-image-2.5")
        o1 = _order(folder, "st-s01-01")
        assert o1["form"] == "gpt-image" and len(o1["attach"]) == 5 and "Image 3: SI-01's character" in o1["prompt"], o1
        assert "Image 4: the sheet of Maya, who is also in this shot: take only Maya's design from it." in o1["prompt"]
        assert ("Image 5: the place, the rooftop: take its layout, materials and light from it, not its people."
                in o1["prompt"]), o1["prompt"][:1200]
        # Nano Banana: its "same woman in every one of them" opening names Image 1 alone
        order_("still", shots="s01", tool="nano-banana-2.1")
        o1 = _order(folder, "st-s01-01")
        assert o1["prompt"].startswith("Make one picture. Images 1 to 3 show SI-01, the same woman in each: take her "
                                       "face, hair, cap, uniform and chrome body from them exactly"), o1["prompt"][:300]
        assert "same woman in every one" not in o1["prompt"] and len(o1["attach"]) == 5, o1["attach"]
        assert "We have not run it by this route ourselves" in order_("still", shots="s01",
                                                                       tool="nano-banana-2.1")["line"]
        data = film.load(folder)
        data["places"][0]["sheets"] = []  # the rooftop's sheet is ordered below
        film.save(folder, data)
        # a form that names each picture: Maya's sheet is Image 2 and the prompt says so
        res = order_("still", shots="s01", tool="grok-image-2")
        o1 = _order(folder, "st-s01-01")
        assert o1["tool"] == "grok-image-2" and o1["attach"][3]["file"] == "sheets/maya.jpg", o1["attach"]
        assert "Image 4: the sheet of Maya, who is also in this shot" in o1["prompt"], o1["prompt"][:600]
        # a form that names no picture leaves the other sheets out, and says why
        order_("still", shots="s01", tool="midjourney-8.2")
        o1 = _order(folder, "st-s01-01")
        assert "Not attached: the sheet of Maya" in o1["note"] and "names no picture one by one" in o1["note"], \
            o1["note"]
        assert "sheets/maya.jpg" not in [a["file"] for a in o1["attach"]], o1["attach"]
        res = order_("still", shots="s01", tool="grok-image-2")

        # locked orders are never written over; a named shot gets the next attempt; the default leaves them alone
        film.cmd_lock(A(film=f, name="orders:still"))

        # the yes covers the attached files' bytes: a sheet replaced under the same name undoes it; a yes recorded in
        # the old form, before it covered the model, mode, form and bytes, still holds on the orders as they are
        def still_yes() -> str:
            return film.lock_state(folder, film.load(folder), "orders:still")
        assert still_yes() == "locked", still_yes()
        attached = [a["file"] for p in sorted((folder / "orders").glob("st-*.json"))
                    for a in json.loads(p.read_text(encoding="utf-8")).get("attach") or []
                    if a.get("file") and (folder / a["file"]).is_file()]
        assert attached, "the still orders attach no file in the film"
        kept = (folder / attached[0]).read_bytes()
        (folder / attached[0]).write_bytes(kept + b"\0")
        assert still_yes() == "stale", f"{attached[0]} replaced after the yes must undo it"
        (folder / attached[0]).write_bytes(kept)
        assert still_yes() == "locked", still_yes()
        data = film.load(folder)
        rec = dict(data["locks"]["orders:still"])
        data["locks"]["orders:still"]["hash"] = film.sha256_data(
            [{k: json.loads(p.read_text(encoding="utf-8")).get(k) for k in film.ORDER_LOCKED_BEFORE}
             for p in film._batch_files(folder, "still")])  # noqa: SLF001
        film.save(folder, data)
        assert still_yes() == "locked", "a yes in the old form holds on unchanged orders"
        data["locks"]["orders:still"] = rec
        film.save(folder, data)

        # Luma Ray makes 5 s or 10 s and nothing between: the order holds the length that is sent; a range stays a range
        luma, said = tools.tool("luma-ray-3.2"), []
        assert order._length(7, luma, "take", "s01", said) == 10 and not said, said  # noqa: SLF001
        assert order._length(12, luma, "take", "s01", said) == 10 and said, said  # noqa: SLF001
        assert order._length(7, tools.tool("seedance-2.5"), "take", "s01", []) == 7  # noqa: SLF001
        before = (folder / "orders" / "st-s01-01.json").read_text(encoding="utf-8")
        res = order_("still", shots="s01")
        assert res["result"]["orders"] == ["st-s01-02"], res["result"]
        assert (folder / "orders" / "st-s01-01.json").read_text(encoding="utf-8") == before
        res = order_("still")
        assert res["result"]["orders"] == ["st-s01-02"] and len(res["result"]["skipped"]) == 3, res["result"]
        assert "is locked already" in res["line"], res["line"]

        # the word check reads her prompts and its flags go into the note
        data = film.load(folder)
        data["shots"][3]["scene"] = "She stands bareheaded with glowing eyes and white wings."
        film.save(folder, data)
        res = order_("still", shots="s04")
        flags = res["result"]["flags"].get("st-s04-02") or []
        assert flags and "The word check flags" in _order(folder, "st-s04-02")["note"], res["result"]

        # a take of her shot with no still is made from her sheets: mode reference, the builder's reference form
        assert not film.load(folder)["shots"][0]["still"]
        res = order_("take", shots="s01")
        tk = _order(folder, "tk-s01-01")
        assert tk["fields"]["mode"] == "reference" and tk["form"] == "reference", (tk["fields"], tk["form"])
        assert tk["attach"][0] == {"name": "Image 1: The hello, world look", "file": "sheets/si01-hw-look.jpg",
                                   "role": "reference"}, tk["attach"]
        assert tk["prompt"].startswith("@Image1, @Image2 and @Image3 are SI-01: "), tk["prompt"][:200]
        assert tk["what"] == "the take for s01, from her sheets", tk["what"]
        assert "made from her sheets (mode reference)" in tk["note"] and tk["model"].startswith("byteplus/"), tk
        # ...and a shot without her and with no still is refused, as before
        data = film.load(folder)
        data["shots"][0]["cast"] = ["c01"]
        film.save(folder, data)
        refused("take", "s01", "has no still picked yet")
        # ...and with a still, no video tool's prompt says a word of her, whatever the camera does
        about_her = re.compile(r"\bsi-01\b|\b(?:she|her|hers|herself)\b", re.I)
        was = data["shots"][0]["action"]
        data["shots"][0].update(still="stills/s01.png", scene="A pier at dawn.", action="0-4 s: Maya rows away.")
        for tool in ("seedance-2.5", "minimax-h3", "gemini-omni-1.2"):
            for camera in ("hold", "push", "pull", "track", "orbit", "rise"):
                data["shots"][0]["camera"] = camera
                film.save(folder, data)
                order_("take", shots="s01", tool=tool)
                tk = _order(folder, "tk-s01-01")
                assert tk["tool"] == tool and not about_her.search(tk["prompt"]), (tool, camera, tk["prompt"])
                assert "Nobody speaks or sings." in tk["prompt"] and "Maya rows away" in tk["prompt"], tk["prompt"]
                assert not about_her.search(tk["note"]), tk["note"]
        data["shots"][0]["scene"] = "SI-01 waits on a pier at dawn."  # her name in the words, and not in the cast
        film.save(folder, data)
        order_("take", shots="s01")
        assert "si01.py shot s01 cast=si01,c01 " in _order(folder, "tk-s01-01")["note"], _order(folder, "tk-s01-01")
        data["shots"][0].update(cast=["si01", "c01"], camera="push", still="", scene="A rooftop at dawn.", action=was)
        film.save(folder, data)

        # takes: from the picked still, the length rounded up to what Seedance allows
        data = film.load(folder)
        for s, colour in zip(data["shots"], ("steelblue", "darkred", "seagreen", "goldenrod")):
            s["still"] = f"stills/{s['id']}.png"  # the fixture's own stills
        data["shots"][0]["enter"] = 3
        film.save(folder, data)
        res = order_("take")
        assert res["result"]["orders"] == ["tk-s01-01"], res["result"]
        tk = _order(folder, "tk-s01-01")
        assert tk["tool"] == "seedance-2.5" and tk["route"] == "router", tk
        assert tk["attach"] == [{"name": "the first frame, the shot's picked still", "file": "stills/s01.png",
                                 "role": "first_frame"}], tk["attach"]
        assert tk["fields"]["duration"] == 5 and tk["quantity"] == 5 and tk["unit"] == "second", tk  # 4 s + 3 frames
        assert "Camera" in tk["prompt"] or "CAMERA" in tk["prompt"], tk["prompt"][:300]
        refused("take", "s02", "is of kind sung")

        # its card names a setting of the app: "final" alone is none
        shown = dict(cards.card(folder, dict(tk, route="paste"))["settings"])
        assert "largest size it offers" in shown["Quality"], shown
        # quality: final unless asked, in the fields and the note; Comfy Router reads it in Seedance's own terms
        assert tk["fields"]["quality"] == "final" and "Quality: final (--quality final)" in tk["note"], tk["note"]
        assert "Seedance 2.5 (--tool seedance-2.5) through Comfy Router" in res["line"] and \
            "Quality: final" in res["line"], res["line"]
        body = router_body("tk-s01-01")
        assert body["resolution"] == "720p" and "draft" not in body, body
        res = order_("take", shots="s01", quality="draft")
        tk = _order(folder, "tk-s01-01")
        assert tk["fields"]["quality"] == "draft" and "Quality: draft (--quality draft)" in tk["note"], tk["note"]
        assert "si01.py order take --shots s01 --quality final" in tk["note"], tk["note"]
        body = router_body("tk-s01-01")
        assert body["resolution"] == "480p" and body["draft"] is True, body
        refused("take", "s01", "--quality is draft or final", quality="best")
        refused("still", "s01", "--quality is for takes", quality="draft")

        # a route whose mode is reference: a shot with a still still starts on it alone, in first-frame mode and on
        # that mode's own node (your own ComfyUI runs one node per mode)
        def reference_route(stage, profile=None, tool="", route="", kind="", gives=""):
            c = real_best(stage, profile, tool, route, kind=kind, gives=gives)
            if stage == "take":
                c = dict(c, route="comfyui", mode="reference", model="ByteDance2ReferenceNodeV2")
            return c

        tools.best = reference_route
        try:
            order_("take", shots="s01")
        finally:
            tools.best = real_best
        tk = _order(folder, "tk-s01-01")
        assert tk["route"] == "comfyui" and tk["fields"]["mode"] == "first-frame", (tk["route"], tk["fields"])
        assert tk["model"] == "ByteDance2FirstLastFrameNode" and tk["form"] == "seedance", (tk["model"], tk["form"])
        assert tk["attach"] == [{"name": "the first frame, the shot's picked still", "file": "stills/s01.png",
                                 "role": "first_frame"}], tk["attach"]
        # a form that names her sheets: they still stay out beside the first frame
        def sheet_form(stage, profile=None, tool="", route="", kind="", gives=""):
            c = real_best(stage, profile, tool, route, kind=kind, gives=gives)
            return dict(c, form="reference") if stage == "take" else c

        tools.best = sheet_form
        try:
            order_("take", shots="s01")
        finally:
            tools.best = real_best
        tk = _order(folder, "tk-s01-01")
        assert [(a["file"], a["role"]) for a in tk["attach"]] == [("stills/s01.png", "first_frame")], tk["attach"]
        assert "mode" not in tk["fields"] and tk["form"] == "reference", (tk["fields"], tk["form"])

        # a sung take: the slice is cut because it is missing, and goes in as the audio
        assert not (folder / "song" / "slices" / "s02.wav").exists()
        res = order_("sung")
        sg = _order(folder, "sg-s02-01")
        assert (folder / "song" / "slices" / "s02.wav").exists()
        assert sg["tool"] == "minimax-h3" and sg["fields"]["mode"] == "reference" and sg["form"] == "h3-reference", sg
        assert [a["role"] for a in sg["attach"]] == ["reference", "audio"], sg["attach"]
        assert sg["attach"][1]["file"] == "song/slices/s02.wav", sg["attach"]
        assert sg["fields"]["duration"] == 5 and sg["info"]["lead_frames"] > 0, sg  # 4.42 s of slice
        assert "hello world I saw" in sg["prompt"] and "offers no camera 'orbit'" in sg["note"], sg["note"]
        made = (folder / "song" / "slices" / "s02.wav").stat().st_mtime
        res = order_("sung", shots="s02")
        assert res["result"]["orders"] == ["sg-s02-01"]  # the draft is written again...
        assert (folder / "song" / "slices" / "s02.wav").stat().st_mtime == made  # ...and the slice still fits
        # MiniMax H3 through Comfy Router: a final at 2K, a draft at 768P
        assert _order(folder, "sg-s02-01")["fields"]["quality"] == "final"
        assert router_body("sg-s02-01")["resolution"] == "2K"
        order_("sung", shots="s02", quality="draft")
        assert router_body("sg-s02-01")["resolution"] == "768P"
        order_("sung", shots="s02")

        # a talking take
        res = order_("talk")
        tl = _order(folder, "tl-s03-01")
        assert tl["attach"][1]["file"] == "song/slices/s03.wav" and "I saw the worst of you" in tl["prompt"], tl

        # sheets for the other people and places (her own come with the kit)
        refused("sheet", "si01", "come with the kit")
        fixtures.still(folder / "sheets", "lantern.jpg", "orange")
        data = film.load(folder)
        data["cast"].append({"id": "o01", "name": "the lantern", "subject": "object", "sheets": ["sheets/lantern.jpg"],
                             "description": "A brass storm lantern, 40 cm tall."})
        data["places"][0]["cast"] = ["o01", "si01"]  # the rooftop's sheet attaches the lantern's, and never hers
        film.save(folder, data)
        res = order_("sheet")
        assert res["result"]["orders"] == ["sh-p01-01"], res["result"]  # Maya and the lantern have sheets
        sh = _order(folder, "sh-p01-01")
        assert "the rooftop" in sh["prompt"] and "20 metres square" in sh["prompt"] and sh["what"] == "the sheet of the rooftop"
        assert sh["attach"] == [{"name": "Image 1: the sheet of the lantern", "file": "sheets/lantern.jpg",
                                 "role": "reference"}], sh["attach"]
        assert sh["prompt"].startswith("Image 1: the sheet of the lantern: take only its design from it.\n\n"), \
            sh["prompt"][:200]
        assert "names SI-01 in its cast" in sh["note"] and "si01-sheet" not in json.dumps(sh["attach"]), sh["note"]
        # a sheet's card is not of her, so it says nothing of her description
        assert not any("her description" in x for x in cards.card(folder, dict(sh, route="paste"))["refuse"]), sh
        # a new attempt is written as this one was: its tool, its route, a draft again, its size, or its draft's final
        for o, want in (
                ({"stage": "take", "shot": "s01", "target": "s01", "tool": "minimax-h3", "route": "paste",
                  "fields": {"quality": "draft"}}, "take --shots s01 --tool minimax-h3 --route paste --quality draft"),
                ({"stage": "still", "shot": "s01", "target": "s01", "tool": "gpt-image-2.6", "route": "router",
                  "fields": {"size": "3840x2160"}, "info": {"asked_size": "large"}},
                 "still --shots s01 --tool gpt-image-2.6 --route router --size large"),
                ({"stage": "take", "shot": "s01", "target": "s01", "tool": "seedance-2.5", "route": "router",
                  "fields": {"quality": "final"}, "final_from": {"order": "tk-s01-01", "file": "takes/tk-s01-01-2.mp4"}},
                 "take --final-from tk-s01-01-2")):
            assert cards.again(folder, o) == f"si01.py order {want} --film {arg(folder)}", cards.again(folder, o)

        # a repair needs the shot named and the change written
        refused("edit", "", "Name the shot to repair")
        refused("edit", "s04", "write what to change")
        data = film.load(folder)
        data["shots"][3]["change"] = "Her cap sits straight on her head, the gold eagle centred above the visor."
        film.save(folder, data)
        res = order_("edit", shots="s04")
        ed = _order(folder, "ed-s04-01")
        assert ed["info"]["edits"] == "still" and ed["attach"][0]["file"] == "stills/s04.png", ed
        assert "Her cap sits straight" in ed["prompt"], ed["prompt"][:300]

        # voice lines: with no list, the talking shot's line, which needs a direction; the words are what is counted
        refused("voice", "", "s03: its direction is not written")
        data = film.load(folder)
        data["lines"] = [{"id": "l01", "line": "I am still here.", "direction": "calm, warm and unhurried",
                          "voice": "VOICE-ID", "shot": "s03"}]
        film.save(folder, data)
        res = order_("voice")
        vo = _order(folder, "vo-l01-01")
        assert vo["prompt"] == "[calm, warm and unhurried] I am still here.", vo["prompt"]
        assert vo["fields"] == {"voice_id": "VOICE-ID"}, vo["fields"]
        assert vo["unit"] == "character" and vo["quantity"] == len("I am still here.") and vo["shot"] == "s03", vo

        # the film's voice by voice design: --design writes one order in the voice-design form, so pick voice follows
        refused("voice", "", "needs the voice described first", design=True)
        data = film.load(folder)
        data["voice"] = {"id": "", "describe": "A soft, warm, unhurried alto, American, never raised."}
        film.save(folder, data)
        refused("voice", "", "ELEVENLABS_API_KEY", design=True)  # this profile has a Comfy key only
        refused("still", "", "--design goes with order voice", design=True)
        _profile(cfg, {"keys": {"COMFY_API_KEY": "env", "ELEVENLABS_API_KEY": "env"}, "local": []})
        res = order_("voice", design=True)
        vd = _order(folder, "vo-design-01")
        assert res["result"]["orders"] == ["vo-design-01"] and vd["route"] == "elevenlabs" and vd["shot"] == "", vd
        assert vd["form"] == "voice-design" and vd["fields"] == {"mode": "voice-design"}, vd
        assert vd["model"] == "eleven_ttv_v3" and vd["stage"] == "voice", vd
        assert vd["prompt"] == ("A soft, warm, unhurried alto, American, never raised.\n\n"
                                "Sample text: I am still here."), vd["prompt"]
        assert film._designs_voice(vd) and elevenlabs.kind_of(vd) == "design", vd
        assert "si01.py pick voice voice/vo-design-01-1.mp3" in vd["note"], vd["note"]
        assert ("Wrote 1 voice design order for ElevenLabs v4 (--tool elevenlabs-v4) through ElevenLabs"
                in res["line"]), res["line"]
        # asked again: the draft is written again; once it is done, the next design is a new attempt
        assert order_("voice", design=True)["result"]["orders"] == ["vo-design-01"]
        vd["status"] = "done"
        (folder / "orders" / "vo-design-01.json").write_text(json.dumps(vd), encoding="utf-8")
        assert order_("voice", design=True)["result"]["orders"] == ["vo-design-02"]
        assert order_("voice", shots="design")["result"]["orders"] == ["vo-design-02"]  # its target named: the same
        _profile(cfg, {"keys": {"COMFY_API_KEY": "env"}, "local": []})

        # a talking take whose line has no voice take picked yet: the slice is cut from the song, with a note
        order_("talk", shots="s03")
        assert "l01 has no voice take picked yet" in _order(folder, "tl-s03-01")["note"]
        # with the line's voice file picked, the slice follows that file (slice s03 --from voice/l01.wav)
        voice = folder / "voice" / "l01.wav"
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=frequency=300:duration=3", "-ar", "48000", voice)
        data = film.load(folder)
        data["lines"][0]["file"] = "voice/l01.wav"
        data["shots"][2]["line"] = ""  # the line's own words stand in for the shot's
        film.save(folder, data)
        asked = []

        def from_file(args):  # the slice command with --from as the contract has it, whether song.py cuts it yet or not
            asked.append(getattr(args, "source", None))
            out = real_slice(args)
            src = getattr(args, "source", "")
            if src and out["result"].get("from") != src:
                rec = dict(out["result"], **{"from": src})
                (folder / "song" / "slices" / f"{args.shot}.json").write_text(json.dumps(rec), encoding="utf-8")
                out = dict(out, result=rec)
            return out

        song.cmd_slice = from_file
        try:
            order_("talk", shots="s03")
            tl = _order(folder, "tl-s03-01")
            made = (folder / "song" / "slices" / "s03.wav").stat().st_mtime
            order_("talk", shots="s03")  # it still follows the file, so it is not cut again
        finally:
            song.cmd_slice = real_slice
        assert asked == ["voice/l01.wav"], asked
        assert tl["attach"][1] == {"name": "Audio 1: the shot's slice of line l01, voice/l01.wav",
                                   "file": "song/slices/s03.wav", "role": "audio"}, tl["attach"]
        assert tl["info"]["voice_file"] == "voice/l01.wav" and "I am still here." in tl["prompt"], tl["info"]
        assert "should follow" not in tl["note"] and "no voice take picked" not in tl["note"], tl["note"]
        assert (folder / "song" / "slices" / "s03.wav").stat().st_mtime == made
        # a slice command that cannot cut from a file yet: the order says so before the lock
        later = made + 5
        os.utime(voice, (later, later))  # the line's file is newer than the slice now

        def ignores_from(args):
            return real_slice(types.SimpleNamespace(film=args.film, shot=args.shot, stem=args.stem))

        song.cmd_slice = ignores_from
        try:
            order_("talk", shots="s03")
        finally:
            song.cmd_slice = real_slice
        tl = _order(folder, "tl-s03-01")
        assert "should follow its line's voice file voice/l01.wav" in tl["note"], tl["note"]
        assert tl["attach"][1]["file"] == "song/slices/s03.wav", tl["attach"]
        # a line that names a file the film does not hold: refused for that shot
        data = film.load(folder)
        data["lines"][0]["file"] = "voice/l09.wav"
        film.save(folder, data)
        refused("talk", "s03", "names the voice file voice/l09.wav, which is not in the film folder")
        data["lines"][0]["file"] = "voice/l01.wav"
        data["shots"][2]["line"] = "I saw the worst of you"
        film.save(folder, data)

        # sound effects: the length rounded up to a tenth, within what the tool allows
        refused("sfx", "", "no sound effect cues")
        data = film.load(folder)
        data["cues"] = [{"id": "c01", "sound": "A heavy steel door slams shut in a concrete hall.", "duration": 1.62}]
        film.save(folder, data)
        res = order_("sfx", count=2)
        fx = _order(folder, "fx-c01-01")
        assert fx["fields"]["duration"] == 1.7 and fx["count"] == 2 and fx["quantity"] == 3.4, fx

        # a song through the agent's Suno tools needs a style
        _profile(cfg, {"apps": ["suno-mcp"], "local": []})
        refused("song", "", "song.style")
        data = film.load(folder)
        data["song"]["style"] = {"genre": "synthpop at 120 BPM", "voice": "a soft alto", "sounds": "warm pads",
                                 "exclude": "rap"}
        film.save(folder, data)
        res = order_("song")
        sn = _order(folder, "sn-song-01")
        assert sn["route"] == "agent" and sn["model"] == "audio-create", sn
        assert "hello world" in sn["fields"]["lyrics"] and sn["info"]["style"] == "synthpop at 120 BPM, a soft alto, warm pads"
        assert sn["fields"]["duration"] == 16 and sn["unit"] == "song", sn

        # her sheets from the kit: also from sheets/ beside $SI01_DATA's folder (the source tree has none of its own)
        (kit / "data").mkdir()
        (kit / "sheets").mkdir()
        for name, colour in (("si01-photo-face.jpg", "khaki"), ("si01-photo-turnaround.jpg", "olive")):
            fixtures.still(kit / "sheets", name, colour)
        os.environ["SI01_DATA"] = str(kit / "data")
        assert kit / "sheets" in order._kit_sheet_dirs(), order._kit_sheet_dirs()
        data = film.load(folder)
        data["look"]["style"] = "photographic"
        film.save(folder, data)
        # the photographic look draws her from her hello, world references too, made real by the style's words
        for name in ("si01-hw-look.jpg", "si01-hw-face.jpg", "si01-hw-sheet.jpg"):  # start copies her kit sheets in
            (folder / "sheets" / name).unlink(missing_ok=True)  # now: take them away, so the order finds the kit's
        res = order_("still", shots="s02")
        o = _order(folder, res["result"]["orders"][0])
        files = [a["file"] for a in o["attach"]]
        assert files[:3] == ["sheets/si01-hw-look.jpg", "sheets/si01-hw-face.jpg", "sheets/si01-hw-sheet.jpg"], o["attach"]
        assert "photographed here as a real person" in o["prompt"] and "never their drawn look" in o["prompt"], o["prompt"][-600:]
        first = next(d for d in order._kit_sheet_dirs() if (d / "si01-hw-look.jpg").is_file())
        assert (folder / files[0]).read_bytes() == (first / "si01-hw-look.jpg").read_bytes()
        # an outfit for one shot: its still is dressed in it, in place of the film's uniform
        film.cmd_shot(types.SimpleNamespace(film=str(folder), shot="s02", pairs=[
            "wardrobe=Out of uniform today: a black turtleneck and slim black cigarette trousers, her cap on."]))
        res = order_("still", shots="s02")
        o = _order(folder, res["result"]["orders"][0])
        assert "a black turtleneck and slim black cigarette trousers" in o["prompt"], o["prompt"][:1500]
        assert "navy double-breasted officer's jacket" not in o["prompt"], o["prompt"][:1500]
        assert ", cap, uniform and chrome body" not in o["prompt"] and "cap and uniform)" not in o["prompt"], o["prompt"][:900]
        assert "out of uniform and wears only the clothes described here" in o["prompt"], o["prompt"][:900]
        data = film.load(folder)
        data["look"]["style"] = "two-five-d"
        film.save(folder, data)

        # every order is valid JSON with the contract's keys and paths relative to the film
        for p in (folder / "orders").glob("*.json"):
            o = json.loads(p.read_text(encoding="utf-8"))
            for k in ("id", "stage", "shot", "tool", "route", "prompt", "fields", "attach", "count", "unit", "quantity",
                      "status", "requests", "results", "note"):
                assert k in o, (p.name, k)
            assert all(not Path(a["file"]).is_absolute() for a in o["attach"]), o["attach"]
            # fields hold only settings every connector takes; the rest is in info
            assert set(o["fields"]) <= SAFE, (p.name, o["fields"])
        refused("map", "", "si01.py map")
    finally:
        tools.best, song.cmd_slice = real_best, real_slice
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(cfg)
        fixtures.cleanup(kit)
