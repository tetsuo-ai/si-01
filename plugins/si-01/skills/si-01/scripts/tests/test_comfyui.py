"""The ComfyUI connector, offline: a small stand-in ComfyUI on 127.0.0.1 answers the routes the kit uses
(object_info, upload, prompt, queue, history, view) with node descriptions trimmed from ComfyUI 0.46.0's own.
No internet, no real key: the key here is made up, and the test checks it never shows."""

from __future__ import annotations

import email.parser
import email.policy
import json
import os
import threading
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import fixtures
from si01kit import keys, profile
from si01kit.adapters import comfyui, save_output
from si01kit.out import Problem

FAKE_KEY = "made-up-comfy-key-for-tests-1234"


# ------------------------------------------------------------------ node descriptions, as object_info gives them

def combo(options, default=None):
    o = {"options": list(options), "multiselect": False}
    if default is not None:
        o["default"] = default
    return ["COMBO", o]


def num(t, default, lo, hi, step=1):
    return [t, {"default": default, "min": lo, "max": hi, "step": step}]


def text(default=""):
    return ["STRING", {"default": default, "multiline": True}]


def flag(default):
    return ["BOOLEAN", {"default": default}]


def grow(names, inner, typ, minimum=0):
    return ["COMFY_AUTOGROW_V3", {"template": {"input": {"required": {inner: [typ, {}]}}, "names": names, "min": minimum}}]


def dyn(options):
    return ["COMFY_DYNAMICCOMBO_V3", {"options": [{"key": k, "inputs": v} for k, v in options.items()]}]


def node(required, optional=None, outputs=("IMAGE",), names=None, api=True, output_node=False):
    return {"input": {"required": required, **({"optional": optional} if optional else {})},
            "output": list(outputs), "output_name": list(names or outputs), "api_node": api,
            "output_node": output_node}


IMAGES10 = [f"image_{i}" for i in range(1, 11)]
SEEDANCE = {"Seedance 2.5": combo(["480p", "720p", "1080p", "4k"], "720p"),
            "Seedance 2.5 Draft": combo(["480p"], "480p")}


def seedance(extra=None):
    """A Seedance 2.5 node's model option as the server lists it, trimmed: the full model and the Draft model."""
    return dyn({m: {"required": {"prompt": text(), "resolution": res, "duration": num("INT", 5, 4, 30),
                                 "generate_audio": flag(True), **(extra or {})}} for m, res in SEEDANCE.items()})


SCHEMAS = {
    "ByteDanceSeedreamNodeV3": node({"prompt": text(), "model": dyn({
        "seedream 5.5": {"required": {"size_preset": combo(["(2K) 2048x2048 (1:1)", "(2K) 2736x1536 (16:9)", "Custom"],
                                                         "(2K) 2048x2048 (1:1)"),
                                      "width": num("INT", 2048, 240, 8594, 2), "height": num("INT", 2048, 240, 8594, 2),
                                      "images": grow(IMAGES10, "image", "IMAGE"), "seed": num("INT", 42, 0, 2147483647)}},
        "seedream 5.0 pro": {"required": {
            "size_preset": combo(["(1K) 1024x1024 (1:1)", "(1K) 1312x736 (16:9)", "(2K) 2048x2048 (1:1)",
                                  "(2K) 2848x1600 (16:9)", "(2K) 1600x2848 (9:16)", "Custom"], "(1K) 1024x1024 (1:1)"),
            "width": num("INT", 2048, 1024, 4514, 2), "height": num("INT", 2048, 1024, 4514, 2),
            "images": grow(IMAGES10, "image", "IMAGE"), "prompt_optimization": combo(["standard", "fast"], "standard"),
            "seed": num("INT", 42, 0, 2147483647), "watermark": flag(False), "thinking": flag(True)}}})}),
    "OpenAIGPTImageNodeV2": node({"prompt": text(), "model": dyn({
        "gpt-image-2.5-sunburst": {"required": {
            "size": combo(["auto", "1024x1024", "2048x1152", "3840x2160", "Custom"], "auto"),
            "custom_width": num("INT", 1024, 480, 3840, 16), "custom_height": num("INT", 1024, 480, 3840, 16),
            "background": combo(["auto", "opaque", "transparent"], "auto"),
            "quality": combo(["low", "medium", "high", "xhigh", "max"], "low"),
            "images": grow([f"image_{i}" for i in range(1, 17)], "image", "IMAGE")},
            "optional": {"mask": ["MASK", {}]}}}),
        "n": num("INT", 1, 1, 8), "seed": num("INT", 0, 0, 2147483647)}),
    "MinimaxHailuo03ReferenceNode": node({"model": dyn({"MiniMax H3": {"required": {
        "prompt": text(), "resolution": combo(["768P", "2K"]),
        "ratio": combo(["adaptive", "16:9", "4:3", "1:1", "3:4", "9:16", "21:9"], "adaptive"),
        "duration": num("INT", 5, 4, 15),
        "reference_images": grow([f"image_{i}" for i in range(1, 10)], "reference_image", "IMAGE"),
        "reference_videos": grow(["video_1", "video_2", "video_3"], "reference_video", "VIDEO"),
        "reference_audios": grow(["audio_1", "audio_2", "audio_3"], "reference_audio", "AUDIO")}}}),
        "seed": num("INT", 42, 0, 4294967295), "watermark": flag(False)}, outputs=("VIDEO",)),
    "MinimaxHailuo03FirstLastFrameNode": node({"model": dyn({"MiniMax H3": {"required": {
        "prompt": text(), "resolution": combo(["768P", "2K"]), "duration": num("INT", 5, 4, 15)}}}),
        "first_frame": ["IMAGE", {}], "seed": num("INT", 42, 0, 4294967295), "watermark": flag(False)},
        {"last_frame": ["IMAGE", {}]}, outputs=("VIDEO",)),
    "ByteDance2FirstLastFrameNode": node({"model": seedance(), "seed": num("INT", 0, 0, 2147483647),
                                          "watermark": flag(False)},
                                         {"first_frame": ["IMAGE", {}], "last_frame": ["IMAGE", {}],
                                          "first_frame_asset_id": text()},
                                         outputs=("VIDEO", "STRING"), names=("VIDEO", "draft_task_id")),
    "ByteDance2ReferenceNodeV2": node({"model": seedance({
        "ratio": combo(["16:9", "4:3", "1:1", "3:4", "9:16", "21:9", "adaptive"], "16:9"),
        "task_type": combo(["auto", "reference", "edit", "extend"], "auto"),
        "reference_images": grow([f"image_{i}" for i in range(1, 10)], "reference_image", "IMAGE"),
        "reference_videos": grow(["video_1", "video_2", "video_3"], "reference_video", "VIDEO"),
        "reference_audios": grow(["audio_1", "audio_2", "audio_3"], "reference_audio", "AUDIO")}),
        "seed": num("INT", 0, 0, 2147483647), "watermark": flag(False)},
        outputs=("VIDEO", "STRING"), names=("VIDEO", "draft_task_id")),
    "ByteDance2DraftToFinalVideoNode": node({"draft_task_id": ["STRING", {"default": "", "multiline": False}],
                                             "watermark": flag(False)},
                                            {"resolution": combo(["1080p", "4k"], "1080p")}, outputs=("VIDEO",)),
    "GrokVideoNode": node({"model": combo(["grok-imagine-video", "grok-imagine-video-1.5",
                                           "grok-imagine-video-1.5-lite"], "grok-imagine-video-1.5-lite"),
                           "prompt": text(), "resolution": combo(["480p", "720p", "1080p"]),
                           "aspect_ratio": combo(["auto", "16:9", "4:3", "1:1", "9:16"]),
                           "duration": num("INT", 6, 1, 15), "seed": num("INT", 0, 0, 2147483647)},
                          {"image": ["IMAGE", {}]}, outputs=("VIDEO",)),
    "Wan3ImageToVideoApi": node({"model": dyn({"wan3.0-video": {"required": {
        "prompt": text(), "resolution": combo(["1080P", "720P", "480P"]),
        "ratio": combo(["adaptive", "16:9", "9:16", "1:1", "4:3", "3:4"]),
        "duration": combo(["auto"] + [str(i) for i in range(2, 31)]), "audio": flag(True),
        "prompt_extend": flag(True)}}}),
        "first_frame": ["IMAGE", {}], "seed": num("INT", 42, 0, 2147483647), "watermark": flag(False)},
        {"last_frame": ["IMAGE", {}]}, outputs=("VIDEO",)),
    "ElevenLabsTextToSpeech": node({"voice": ["ELEVENLABS_VOICE", {}], "text": text(),
                                    "stability": num("FLOAT", 0.5, 0.0, 1.0, 0.01),
                                    "model": dyn({"eleven_v4": {"required": {"similarity_boost": num("FLOAT", 0.75, 0.0, 1.0, 0.01)}}}),
                                    "language_code": text(), "seed": num("INT", 1, 0, 2147483647),
                                    "output_format": combo(["mp3_44100_192", "opus_48000_192"])}, outputs=("AUDIO",)),
    "ElevenLabsVoiceSelector": node({"voice": combo(["Roger (male, american)", "Sarah (female, american)"])},
                                    outputs=("ELEVENLABS_VOICE",), api=False),
    "LumaRay32KeyframesToVideoNode": node({"prompt": text(), "resolution": combo(["540p", "720p"], "720p"),
                                           "duration": combo(["5s", "10s"]), "seed": num("INT", 0, 0, 2 ** 64 - 1),
                                           "keyframes": ["LUMA_RAY32_KEYFRAME", {}]},
                                          outputs=("VIDEO", "STRING"), names=("VIDEO", "generation_id")),
    "LumaRay32KeyframeNode": node({"image": ["IMAGE", {}], "position": dyn({
        "Fraction of duration (0.0-1.0)": {"required": {"fraction": num("FLOAT", 0.0, 0.0, 1.0, 0.01)}},
        "Absolute time (seconds)": {"required": {"seconds": num("FLOAT", 0.0, 0.0, 10.0, 0.1)}}})},
        {"keyframes": ["LUMA_RAY32_KEYFRAME", {}]}, outputs=("LUMA_RAY32_KEYFRAME",)),
    "GeminiImage2Node": node({"prompt": text(), "model": combo(["gemini-3-pro-image-preview",
                                                                "Nano Banana 2 (Gemini 3.1 Flash Image)"]),
                              "seed": num("INT", 42, 0, 2 ** 64 - 1),
                              "aspect_ratio": combo(["auto", "1:1", "16:9", "9:16"], "auto"),
                              "resolution": combo(["1K", "2K", "4K"])},
                             {"images": ["IMAGE", {}], "files": ["GEMINI_INPUT_FILES", {}]}, outputs=("IMAGE", "STRING")),
    "LoadImage": node({"image": [["old.png"], {"image_upload": True}]}, outputs=("IMAGE", "MASK"), api=False),
    "LoadImageMask": node({"image": [["old.png"], {"image_upload": True}],
                           "channel": combo(["alpha", "red", "green", "blue"])}, outputs=("MASK",), api=False),
    "LoadAudio": node({"audio": ["COMBO", {"options": [], "audio_upload": True}]}, outputs=("AUDIO",), api=False),
    "LoadVideo": node({"file": ["COMBO", {"options": [], "video_upload": True}]}, outputs=("VIDEO",), api=False),
    "SaveImage": node({"images": ["IMAGE", {}], "filename_prefix": ["STRING", {"default": "ComfyUI"}]},
                      outputs=(), api=False, output_node=True),
    "SaveVideo": node({"video": ["VIDEO", {}], "filename_prefix": ["STRING", {"default": "video/ComfyUI"}],
                       "format": dyn({"auto": {"required": {"codec": dyn({"auto": {}, "h264": {}})}}, "mp4": {}})},
                      {"codec": dyn({"auto": {}, "h264": {}})}, outputs=(), api=False, output_node=True),
    "SaveAudio": node({"audio": ["AUDIO", {}], "filename_prefix": ["STRING", {"default": "audio/ComfyUI"}]},
                      outputs=(), api=False, output_node=True),
    "PreviewAny": node({"source": ["*", {}]}, outputs=("STRING",), api=False, output_node=True),
}


# ------------------------------------------------------------------ what ComfyUI checks

def _spec(raw):
    if isinstance(raw, (list, tuple)) and raw:
        return raw[0], (raw[1] if len(raw) > 1 and isinstance(raw[1], dict) else {})
    return raw, {}


def check_graph(graph: dict, schemas: dict) -> list:
    """What ComfyUI's own check of a prompt refuses, read from node descriptions as GET /object_info gives them: a
    node it does not have, a required input left out, an input the node does not have, a value outside its choices
    or range or of the wrong type, and a link to a missing node or output, or of the wrong type. Written apart from
    the connector, so it does not share the connector's reading of a node."""
    problems = []
    for nid, n in graph.items():
        cls = n.get("class_type")
        sch = schemas.get(cls)
        if sch is None:
            problems.append(f"{nid}: there is no node {cls}")
            continue
        given = n.get("inputs") or {}
        slots = {}

        def walk(inputs, prefix):
            for group in ("required", "optional"):
                for name, raw in (inputs.get(group) or {}).items():
                    typ, opts = _spec(raw)
                    key, req = prefix + name, group == "required"
                    if typ == "COMFY_DYNAMICCOMBO_V3":
                        options = {str(o.get("key")): o.get("inputs") or {} for o in opts.get("options") or []}
                        slots[key] = ("DYNAMIC", list(options), req, opts)
                        if given.get(key) in options:
                            walk(options[given[key]], key + ".")
                    elif typ == "COMFY_AUTOGROW_V3":
                        tpl = opts.get("template") or {}
                        names = list(tpl.get("names") or []) or [f"{tpl.get('prefix', '')}{i}"
                                                                 for i in range(int(tpl.get("max") or 0))]
                        inner = [v for g in (tpl.get("input") or {}).values() for v in (g or {}).values()]
                        for nm in names:
                            slots[f"{key}.{nm}"] = (_spec(inner[0])[0] if inner else "*", None, False, {})
                        got = sum(f"{key}.{nm}" in given for nm in names)
                        if got < int(tpl.get("min") or 0):
                            problems.append(f"{nid} {cls}: {key} needs {tpl.get('min')} inputs at least, has {got}")
                    else:
                        slots[key] = (typ, None, req, opts)

        walk(sch.get("input") or {}, "")
        problems += [f"{nid} {cls}: it has no input {key}" for key in given if key not in slots]
        for key, (typ, choices, req, opts) in slots.items():
            if key not in given:
                if req:
                    problems.append(f"{nid} {cls}: the required input {key} is missing")
                continue
            value = given[key]
            if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str):
                src = graph.get(value[0])
                outs = list((schemas.get((src or {}).get("class_type")) or {}).get("output") or [])
                if src is None or not isinstance(value[1], int) or not 0 <= value[1] < len(outs):
                    problems.append(f"{nid} {cls}: {key} links to a node or output that is not there: {value}")
                    continue
                want = {t.strip() for t in str(typ).split(",")}
                got = {t.strip() for t in str(outs[value[1]]).split(",")}
                if "*" not in want and "*" not in got and not want & got:
                    problems.append(f"{nid} {cls}: {key} takes {typ}, and its link gives {outs[value[1]]}")
                continue
            if typ == "DYNAMIC":
                ok = value in choices
            elif isinstance(typ, list) or typ == "COMBO":
                ok = value in (typ if isinstance(typ, list) else opts.get("options") or []) or any(
                    opts.get(f) for f in ("image_upload", "audio_upload", "video_upload"))  # a file uploaded first
            elif typ in ("INT", "FLOAT"):
                ok = isinstance(value, (int, float) if typ == "FLOAT" else int) and not isinstance(value, bool)
                ok = ok and (opts.get("min") is None or value >= opts["min"]) and \
                    (opts.get("max") is None or value <= opts["max"])
            elif typ == "BOOLEAN":
                ok = isinstance(value, bool)
            elif typ == "STRING":
                ok = isinstance(value, str)
            else:
                ok = False  # an input fed by a link was given a plain value
            if not ok:
                problems.append(f"{nid} {cls}: {key} cannot be {value!r}")
    return problems


def refusal(graph: dict, schemas: dict) -> str:
    """The error the real Seedance nodes stop with when their draft_task_id output is linked and they run any model
    but the Draft model (they read the graph they are in); "" when no node in the graph would stop so."""
    for nid, n in graph.items():
        names = list((schemas.get(n.get("class_type")) or {}).get("output_name") or [])
        if "draft_task_id" not in names:
            continue
        i = names.index("draft_task_id")
        linked = any(isinstance(v, list) and len(v) == 2 and v[0] == nid and v[1] == i
                     for m in graph.values() for v in (m.get("inputs") or {}).values())
        if linked and "draft" not in str((n.get("inputs") or {}).get("model") or "").lower():
            return ("Only the Seedance 2.5 Draft model produces a draft_task_id. Select it as the model, or "
                    "disconnect the draft_task_id output")
    return ""


# ------------------------------------------------------------------ the stand-in server

class Fake:
    def __init__(self):
        self.uploads, self.posts, self.graphs, self.history, self.views = {}, [], {}, {}, {}
        self.pending, self.running = [], []
        self.picture = b""
        self.draft_ids = {}  # prompt id -> the draft_task_id its PreviewAny shows (else draft-0123)

    def finish(self, pid: str, ok: bool = True, error: str = "") -> None:
        for queue in (self.pending, self.running):
            if pid in queue:
                queue.remove(pid)
        graph = self.graphs[pid]
        stop = refusal(graph, SCHEMAS)  # like the real server, it takes the prompt and the node stops when it runs
        if stop:
            ok, error = False, stop
        outputs = {}
        if ok:
            for nid, n in graph.items():
                prefix = str(n["inputs"].get("filename_prefix") or "")
                sub, _, stem = prefix.rpartition("/")
                if n["class_type"] in ("SaveImage", "SaveVideo", "SaveAudio"):
                    ext = {"SaveImage": ".png", "SaveVideo": ".mp4", "SaveAudio": ".flac"}[n["class_type"]]
                    entry = {"filename": f"{stem}_00001_{ext}", "subfolder": sub, "type": "output"}
                    self.views[(entry["filename"], sub, "output")] = self.picture if ext == ".png" else b"media-" + ext.encode()
                    outputs[nid] = {"audio": [entry]} if ext == ".flac" else {"images": [entry]}
                    if ext == ".mp4":
                        outputs[nid]["animated"] = [True]
                elif n["class_type"] == "PreviewAny":
                    outputs[nid] = {"text": [self.draft_ids.get(pid, "draft-0123")]}
                elif n["class_type"] == "SaveImageCustom":
                    outputs[nid] = {}
        messages = [["execution_start", {"prompt_id": pid}]]
        if not ok:
            partner = next((n["class_type"] for n in graph.values()
                            if (SCHEMAS.get(n["class_type"]) or {}).get("api_node")), "a node")
            messages.append(["execution_error", {"prompt_id": pid, "node_id": "x", "node_type": partner,
                                                 "exception_message": error, "exception_type": "Exception"}])
        self.history[pid] = {"prompt": [0, pid, graph, {}, list(outputs)], "outputs": outputs,
                             "status": {"status_str": "success" if ok else "error", "completed": ok, "messages": messages}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data).encode())

    def do_GET(self):
        fake = self.server.fake
        u = urllib.parse.urlparse(self.path)
        if u.path.startswith("/object_info/"):
            cls = urllib.parse.unquote(u.path[len("/object_info/"):])
            return self._json({cls: SCHEMAS[cls]} if cls in SCHEMAS else {})
        if u.path == "/queue":
            return self._json({"queue_running": [[0, p, {}, {}, []] for p in fake.running],
                               "queue_pending": [[1, p, {}, {}, []] for p in fake.pending]})
        if u.path.startswith("/history/"):
            pid = u.path[len("/history/"):]
            return self._json({pid: fake.history[pid]} if pid in fake.history else {})
        if u.path == "/view":
            q = urllib.parse.parse_qs(u.query)
            key = (q["filename"][0], q.get("subfolder", [""])[0], q.get("type", ["output"])[0])
            if key in fake.views:
                return self._send(200, fake.views[key], "application/octet-stream")
        return self._send(404, b"{}")

    def do_POST(self):
        fake = self.server.fake
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = urllib.parse.urlparse(self.path).path
        if path == "/upload/image":
            msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body)
            fields, upload = {}, None
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if part.get_filename():
                    upload = (part.get_filename(), part.get_payload(decode=True))
                else:
                    fields[name] = part.get_payload(decode=True).decode()
            assert upload and fields.get("type") == "input", "an upload carries a file and type input"
            sub = fields.get("subfolder", "")
            fake.uploads[f"{sub}/{upload[0]}"] = upload[1]
            return self._json({"name": upload[0], "subfolder": sub, "type": "input"})
        if path == "/prompt":
            data = json.loads(body)
            graph = data["prompt"]
            problems = check_graph(graph, SCHEMAS)
            if problems:
                return self._json({"error": {"type": "prompt_outputs_failed_validation",
                                             "message": "Prompt outputs failed validation"},
                                   "node_errors": {"details": problems}}, 400)
            pid = data.get("prompt_id") or str(uuid.uuid4())
            fake.posts.append(data)
            fake.graphs[pid] = graph
            fake.pending.append(pid)
            return self._json({"prompt_id": pid, "number": len(fake.posts), "node_errors": {}})
        return self._send(404, b"{}")


def start() -> tuple:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.fake = Fake()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


# ------------------------------------------------------------------ helpers

def nodes(graph: dict, cls: str) -> list:
    return [(nid, n) for nid, n in graph.items() if n["class_type"] == cls]


def one(graph: dict, cls: str) -> tuple:
    found = nodes(graph, cls)
    assert len(found) == 1, f"one {cls} expected, found {len(found)}"
    return found[0]


def valid(p: dict) -> dict:
    """A preview's graph, checked the way ComfyUI checks a prompt and the way the Seedance nodes check their graph."""
    assert "error" not in p, p.get("error")
    g = p["post"]["prompt"]
    problems = check_graph(g, SCHEMAS) + [x for x in [refusal(g, SCHEMAS)] if x]
    assert not problems, problems
    return g


def raises(fn, *words) -> str:
    try:
        fn()
    except Problem as exc:
        text = str(exc)
        for w in words:
            assert w in text, f"{w!r} not in: {text}"
        return text
    raise AssertionError("a Problem was expected")


def order(oid: str, tool: str, prompt: str = "Image 1: her sheet. She waits on a platform.", attach=None, **extra) -> dict:
    return {"id": oid, "stage": extra.pop("stage", "still"), "tool": tool, "route": "comfyui", "prompt": prompt,
            "fields": extra.pop("fields", {}), "attach": attach or [], "count": extra.pop("count", 1),
            "requests": [], "status": "locked", **extra}


def run() -> None:
    work = fixtures.workdir("comfyui")
    srv, base = start()
    srv2, base2 = start()
    fake = srv.fake
    saved_env = {k: os.environ.get(k) for k in ("SI01_COMFYUI", "COMFY_API_KEY")}
    saved_store, saved_load = keys._store_get, profile.load
    try:
        keys._store_get = lambda name: None  # never read this computer's real secret store
        os.environ["SI01_COMFYUI"] = base
        os.environ["COMFY_API_KEY"] = FAKE_KEY
        comfyui._SCHEMAS.clear()
        fixtures.still(work, "sheet.png", "steelblue", "776x942")
        fixtures.still(work, "still.png", "darkred", "1920x1080")
        fixtures.still(work, "still2.png", "seagreen", "1920x1080")
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:duration=2", work / "slice.wav")
        fake.picture = (work / "still.png").read_bytes()
        sixteen = comfyui._sixteen()

        # 1. a still on Seedream 5.0 Pro: the graph, the key masked in the preview, the size from the film's frame
        st = order("st-s01-01", "seedream-5-pro", attach=[{"name": "sheet", "file": "sheet.png"}])
        p = comfyui.preview(st, work)
        g = valid(p)
        assert FAKE_KEY not in json.dumps(p) and p["post"]["extra_data"]["api_key_comfy_org"] == "****"
        sid, sd = one(g, "ByteDanceSeedreamNodeV3")
        lid, ld = one(g, "LoadImage")
        assert sd["inputs"]["model"] == "seedream 5.0 pro"
        assert sd["inputs"]["model.size_preset"] == "(2K) 2848x1600 (16:9)", sd["inputs"]
        assert (sd["inputs"]["model.width"], sd["inputs"]["model.height"]) == (2848, 1600)
        assert sd["inputs"]["model.images.image_1"] == [lid, 0]
        assert sd["inputs"]["prompt"] == st["prompt"] and sd["inputs"]["model.thinking"] is True
        assert ld["inputs"]["image"].startswith("si01/") and ld["inputs"]["image"].endswith("-16.png" if sixteen else ".png")
        _, save = one(g, "SaveImage")
        assert save["inputs"]["images"] == [sid, 0] and save["inputs"]["filename_prefix"] == "si01/st-s01-01-1"
        assert not fake.uploads and not fake.posts, "a preview uploads and sends nothing"

        # send: the upload (a 16-bit copy), the key in extra_data, one post
        r = comfyui.send(st, work)
        pid, _, at = r["id"].partition("@")
        assert at == base and r["status"] == "sent" and uuid.UUID(pid)
        assert len(fake.posts) == 1 and fake.posts[0]["extra_data"]["api_key_comfy_org"] == FAKE_KEY
        assert fake.posts[0]["prompt_id"] == pid
        up = fake.uploads[ld["inputs"]["image"]]
        if sixteen:
            assert up[:8] == b"\x89PNG\r\n\x1a\n" and up[24] == 16, "pictures go up as 16-bit PNG"
        # a rerun after a crash (the request id never written) finds the request and does not post again
        again = comfyui.send(st, work)
        assert again["id"] == r["id"] and len(fake.posts) == 1, "never sends the same order twice"
        req = {"id": r["id"], "status": "sent"}
        assert comfyui.poll(st, req, work)["status"] == "sent"
        fake.pending.remove(pid)
        fake.running.append(pid)
        assert comfyui.poll(st, req, work)["status"] == "running"
        fake.finish(pid)
        res = comfyui.poll(st, req, work)
        assert res["status"] == "done" and len(res["outputs"]) == 1, res
        assert res["outputs"][0]["data"] == fake.picture and res["outputs"][0]["ext"] == ".png"
        dest = save_output(res["outputs"][0], work / "stills" / "st-s01-01-1")
        assert dest.suffix == ".png" and dest.read_bytes() == fake.picture
        # a retry after a recorded attempt is a new request
        st_retry = dict(st, requests=[req])
        assert comfyui.send(st_retry, work)["id"] != r["id"] and len(fake.posts) == 2
        # with no count of its own, each take is its own request, with its own node ids and the next seed
        two = comfyui.preview(dict(st, id="st-s01-02", count=2), work)
        assert two["requests"] == 2 and two["takes"] == 2

        # 2. the film's frame decides the shape; width and height ask for a size of their own
        (work / "film.json").write_text(json.dumps({"frame": {"aspect": "9:16", "width": 1080, "height": 1920}}))
        g = comfyui.preview(order("st-s02-01", "seedream-5-pro", attach=["sheet.png"]), work)["post"]["prompt"]
        assert one(g, "ByteDanceSeedreamNodeV3")[1]["inputs"]["model.size_preset"] == "(2K) 1600x2848 (9:16)"
        (work / "film.json").unlink()
        g = comfyui.preview(order("st-s03-01", "seedream-5-pro", attach=["sheet.png"],
                                  fields={"width": 3000, "height": 1500}), work)["post"]["prompt"]
        ins = one(g, "ByteDanceSeedreamNodeV3")[1]["inputs"]
        assert ins["model.size_preset"] == "Custom" and (ins["model.width"], ins["model.height"]) == (3000, 1500)
        p = comfyui.preview(order("st-s03-02", "seedream-5-pro", attach=["sheet.png"],
                                  fields={"width": 3001, "height": 1500}), work)
        assert "steps of 2" in p["error"], p
        # a draft still: the smallest size the node offers of the film's shape; final is the default
        g = valid(comfyui.preview(order("st-s03-03", "seedream-5-pro", attach=["sheet.png"],
                                        fields={"quality": "draft"}), work))
        assert one(g, "ByteDanceSeedreamNodeV3")[1]["inputs"]["model.size_preset"] == "(1K) 1312x736 (16:9)"
        g = valid(comfyui.preview(order("st-s03-04", "seedream-5-pro", attach=["sheet.png"],
                                        fields={"quality": "final"}), work))
        assert one(g, "ByteDanceSeedreamNodeV3")[1]["inputs"]["model.size_preset"] == "(2K) 2848x1600 (16:9)"

        # 3. GPT Image: three takes from the node's own count, our runs' quality, custom size always set
        gp = comfyui.preview(order("st-s04-01", "gpt-image-2.5", attach=["sheet.png"], count=3), work)
        assert gp["requests"] == 1 and gp["takes"] == 3
        ins = one(valid(gp), "OpenAIGPTImageNodeV2")[1]["inputs"]
        assert ins["n"] == 3 and ins["model"] == "gpt-image-2.5-sunburst" and ins["model.size"] == "2048x1152"
        assert (ins["model.custom_width"], ins["model.custom_height"]) == (2048, 1152)
        assert ins["model.quality"] == "xhigh" and ins["model.background"] == "opaque"
        ins = one(valid(comfyui.preview(order("st-s04-02", "gpt-image-2.5", attach=["sheet.png"],
                                              fields={"quality": "high", "size": "3840x2160"}), work)),
                  "OpenAIGPTImageNodeV2")[1]["inputs"]
        assert ins["model.quality"] == "high" and ins["model.size"] == "3840x2160"
        # the kit's quality (draft or final) is not GPT Image's own quality input
        ins = one(valid(comfyui.preview(order("st-s04-03", "gpt-image-2.5", attach=["sheet.png"],
                                              fields={"quality": "final"}), work)), "OpenAIGPTImageNodeV2")[1]["inputs"]
        assert ins["model.quality"] == "xhigh"

        # 4. a sung shot on H3: the still as Image 1, the vocal slice as Audio 1, 2K from the kit's guide
        sg = order("sg-s05-01", "minimax-h3", "Image 1 sings Audio 1.", stage="sung", fields={"duration": 6},
                   attach=[{"name": "still", "file": "still.png"}, {"name": "slice", "file": "slice.wav"}])
        g = valid(comfyui.preview(sg, work))
        hid, hd = one(g, "MinimaxHailuo03ReferenceNode")
        (aid, _), (iid, _) = one(g, "LoadAudio"), one(g, "LoadImage")
        assert hd["inputs"]["model.reference_images.image_1"] == [iid, 0]
        assert hd["inputs"]["model.reference_audios.audio_1"] == [aid, 0]
        assert hd["inputs"]["model.resolution"] == "2K" and hd["inputs"]["model.duration"] == 6
        assert hd["inputs"]["model.ratio"] == "16:9"
        _, sv = one(g, "SaveVideo")
        assert sv["inputs"]["video"] == [hid, 0] and sv["inputs"]["format"] == "auto"
        assert sv["inputs"]["format.codec"] == "auto" and "codec" not in sv["inputs"]
        assert "4 to 15" in comfyui.preview(dict(sg, fields={"duration": 20}), work)["error"]
        assert "768P, 2K" in comfyui.preview(dict(sg, fields={"resolution": "1080p"}), work)["error"]
        # H3 has no Draft model: its draft runs at the smallest resolution it offers
        g = valid(comfyui.preview(dict(sg, fields={"duration": 6, "quality": "draft"}), work))
        assert one(g, "MinimaxHailuo03ReferenceNode")[1]["inputs"]["model.resolution"] == "768P"

        # 5. first-frame mode: the still named first_frame; a file with no place, or none at all, stops the order
        ff = order("tk-s06-01", "minimax-h3", "She turns her head.", stage="take", mode="first-frame",
                   attach=[{"name": "first_frame", "file": "still.png"}])
        g = valid(comfyui.preview(ff, work))
        fid, fd = one(g, "MinimaxHailuo03FirstLastFrameNode")
        assert fd["inputs"]["first_frame"] == [one(g, "LoadImage")[0], 0] and "last_frame" not in fd["inputs"]
        p = comfyui.preview(dict(ff, attach=ff["attach"] + [{"name": "sheet", "file": "sheet.png"}]), work)
        assert "no place for sheet.png" in p["error"], p
        p = comfyui.preview(dict(ff, attach=[]), work)
        assert "needs a picture" in p["error"], p

        # 6. Seedance first-frame. The default is a final: the full model at the smallest resolution that covers the
        # film's frame, no sound of its own on a take, and the draft_task_id output left unlinked, since the real
        # node stops when it is linked on any model but the Draft model
        sd_order = order("tk-s07-01", "seedance-2.5", "She looks up.", stage="take", mode="first-frame",
                         attach=["still.png"], fields={"duration": 5})
        p = comfyui.preview(sd_order, work)
        g = valid(p)
        sid, sdn = one(g, "ByteDance2FirstLastFrameNode")
        assert sdn["inputs"]["model"] == "Seedance 2.5" and sdn["inputs"]["model.resolution"] == "1080p", sdn
        assert sdn["inputs"]["model.generate_audio"] is False and p["quality"] == "final"
        assert sdn["inputs"]["first_frame"][1] == 0 and "last_frame" not in sdn["inputs"]
        assert not nodes(g, "PreviewAny")
        r = comfyui.send(sd_order, work)
        fake.finish(r["id"].split("@")[0])
        res = comfyui.poll(sd_order, {"id": r["id"]}, work)
        assert res["status"] == "done" and res["outputs"][0]["ext"] == ".mp4" and "info" not in res, res
        # the stand-in stops a graph the way the real node stopped a newcomer's take
        bad = dict(g, x1={"class_type": "PreviewAny", "inputs": {"source": [sid, 1]}})
        assert not check_graph(bad, SCHEMAS) and "Only the Seedance 2.5 Draft model" in refusal(bad, SCHEMAS)
        # a final at the order's own resolution
        g = valid(comfyui.preview(dict(sd_order, fields={"duration": 5, "quality": "final", "resolution": "720p"}),
                                  work))
        assert one(g, "ByteDance2FirstLastFrameNode")[1]["inputs"]["model.resolution"] == "720p"
        # a draft: the Draft model at 480p, its only size, whatever resolution the order names; the draft's id comes
        # back with the take
        dr = dict(sd_order, id="tk-s07-02", fields={"duration": 5, "quality": "Draft", "resolution": "1080p"})
        p = comfyui.preview(dr, work)
        g = valid(p)
        _, sdn = one(g, "ByteDance2FirstLastFrameNode")
        assert sdn["inputs"]["model"] == "Seedance 2.5 Draft" and sdn["inputs"]["model.resolution"] == "480p", sdn
        assert sdn["inputs"]["model.generate_audio"] is False and p["quality"] == "draft"
        assert [n["_meta"]["title"] for _, n in nodes(g, "PreviewAny")] == ["si01 info draft_task_id"]
        assert any("resolution 1080p is not used" in n for n in p["notes"]), p["notes"]
        assert any("fields draft_task makes the final" in n for n in p["notes"]), p["notes"]
        r = comfyui.send(dr, work)
        fake.finish(r["id"].split("@")[0])
        res = comfyui.poll(dr, {"id": r["id"]}, work)
        assert res["status"] == "done" and res["info"] == {"draft_task_id": "draft-0123"}, res
        assert [o.get("meta") for o in res["outputs"]] == [{"draft_task_id": "draft-0123"}], res["outputs"]
        # two drafts in one request: each take keeps its own draft_task_id on its own file, and the info lists both
        # in the order the files come (before, the second take's id took the first one's place)
        dr2 = dict(dr, id="tk-s07-06", count=2)
        r = comfyui.send(dr2, work)
        pids = [part.split("@")[0] for part in r["id"].split()]
        assert len(pids) == 2, r
        fake.draft_ids.update({pids[0]: "cgt-first", pids[1]: "cgt-second"})
        for pid in pids:
            fake.finish(pid)
        res = comfyui.poll(dr2, {"id": r["id"]}, work)
        assert [o["meta"]["draft_task_id"] for o in res["outputs"]] == ["cgt-first", "cgt-second"], res["outputs"]
        assert res["info"] == {"draft_task_id": ["cgt-first", "cgt-second"]}, res["info"]
        # the final from that draft runs on the draft-to-final node, whatever mode and node the take's order named,
        # and sends none of the take's files
        fin = dict(sd_order, id="tk-s07-03", model="ByteDance2FirstLastFrameNode",
                   fields={"mode": "first-frame", "duration": 5, "aspect": "16:9", "draft_task": "draft-0123"})
        p = comfyui.preview(fin, work)
        g = valid(p)
        _, fn = one(g, "ByteDance2DraftToFinalVideoNode")
        assert fn["inputs"]["draft_task_id"] == "draft-0123" and fn["inputs"]["resolution"] == "1080p", fn
        assert not nodes(g, "LoadImage") and any("not sent: still.png" in n for n in p["notes"]), p["notes"]
        g = valid(comfyui.preview(dict(fin, fields={"draft_task_id": "draft-0123", "resolution": "4k"}), work))
        assert one(g, "ByteDance2DraftToFinalVideoNode")[1]["inputs"]["resolution"] == "4k"
        # sound of its own only on sung and talking takes, unless the order says
        sg2 = order("sg-s07-04", "seedance-2.5", "Image 1 sings Audio 1.", stage="sung", mode="reference",
                    fields={"duration": 5},
                    attach=[{"name": "Image 1: the shot's picked still", "file": "still.png", "role": "reference"},
                            {"name": "Audio 1: the shot's slice of the song", "file": "slice.wav", "role": "audio"}])
        g = valid(comfyui.preview(sg2, work))
        _, rn = one(g, "ByteDance2ReferenceNodeV2")
        assert rn["inputs"]["model.generate_audio"] is True and rn["inputs"]["model.resolution"] == "1080p", rn
        assert rn["inputs"]["model.reference_audios.audio_1"] == [one(g, "LoadAudio")[0], 0]
        assert not nodes(g, "PreviewAny")
        g = valid(comfyui.preview(dict(sg2, stage="talk", fields={"duration": 5, "quality": "draft"}), work))
        rn = one(g, "ByteDance2ReferenceNodeV2")[1]["inputs"]
        assert rn["model.generate_audio"] is True and rn["model"] == "Seedance 2.5 Draft" and nodes(g, "PreviewAny")
        g = valid(comfyui.preview(dict(sg2, fields={"duration": 5, "audio": False}), work))
        assert one(g, "ByteDance2ReferenceNodeV2")[1]["inputs"]["model.generate_audio"] is False
        wn = order("tk-s07-05", "wan-3", "She looks up.", stage="take", mode="first-frame", attach=["still.png"],
                   fields={"duration": 5})
        wi = one(valid(comfyui.preview(wn, work)), "Wan3ImageToVideoApi")[1]["inputs"]
        assert wi["model.audio"] is False and wi["model.resolution"] == "1080P" and wi["model.duration"] == "5", wi
        # a model chosen from a plain list is the tool's, not the node's default (Grok's default is its lite model)
        gv = order("tk-s07-06", "grok-imagine-video-1.5", "She looks up.", stage="take", attach=["still.png"],
                   fields={"duration": 6})
        gi = one(valid(comfyui.preview(gv, work)), "GrokVideoNode")[1]["inputs"]
        assert gi["model"] == "grok-imagine-video-1.5" and gi["resolution"] == "1080p" and gi["aspect_ratio"] == "16:9"
        gi = one(valid(comfyui.preview(dict(gv, fields={"duration": 6, "quality": "draft"}), work)),
                 "GrokVideoNode")[1]["inputs"]
        assert gi["model"] == "grok-imagine-video-1.5" and gi["resolution"] == "480p"
        # the levels, as the server's nodes name them
        hd_frame, tall = {"width": 1920, "height": 1080}, {"width": 1080, "height": 1920}
        kling = ["720p", "1080p", "4k", "1080p HDR", "4k HDR"]
        assert comfyui._level(kling, "final", hd_frame) == "1080p"
        assert comfyui._level(kling, "draft", hd_frame) == "720p"
        assert comfyui._level(["768P", "2K"], "final", hd_frame) == "2K"
        assert comfyui._level(["480P", "768P"], "final", hd_frame) == "768P"
        assert comfyui._level(["1920x1080", "1080x1920"], "final", tall) == "1080x1920"
        assert comfyui._level(["480p", "720p", "1080p", "4k"], "final", {"width": 3840, "height": 2160}) == "4k"
        assert comfyui._level(["std", "pro"], "final", hd_frame) is None

        # 7. a voice line: the voice by name through ComfyUI's voice node
        vo = order("vo-l01-01", "elevenlabs-v4", "[calm] You want to know what holds most people back?",
                   stage="voice", fields={"voice": "Sarah"})
        g = valid(comfyui.preview(vo, work))
        vid, vd = one(g, "ElevenLabsVoiceSelector")
        _, tts = one(g, "ElevenLabsTextToSpeech")
        assert vd["inputs"]["voice"] == "Sarah (female, american)" and tts["inputs"]["voice"] == [vid, 0]
        assert tts["inputs"]["text"] == vo["prompt"] and tts["inputs"]["model"] == "eleven_v4"
        assert one(g, "SaveAudio")
        assert "Sarah (female, american)" in comfyui.preview(dict(vo, fields={}), work)["error"]

        # 8. fields: a typo stops the order, a kit name that does not apply is noted
        p = comfyui.preview(order("st-s08-01", "seedream-5-pro", attach=["sheet.png"], fields={"thinkng": False}), work)
        assert "no input 'thinkng'" in p["error"] and "thinking" in p["error"], p
        p = comfyui.preview(dict(vo, fields={"voice": "Roger", "aspect": "16:9"}), work)
        assert "error" not in p and any("aspect" in n for n in p["notes"]), p
        # a prompt that names Image 1 with no picture attached is noted before anything is spent
        p = comfyui.preview(order("st-s08-02", "seedream-5-pro"), work)
        assert any("names Image 1, and no pictures go with it" in n for n in p["notes"]), p["notes"]
        assert not comfyui.preview(st, work)["notes"]

        # 9. keyframes: one small node per picture, chained, at even fractions
        lu = order("tk-s09-01", "luma-ray-3.2", "A slow push in.", stage="take", mode="keyframes",
                   attach=["still.png", "still2.png", "sheet.png"], fields={"duration": "5s"})
        g = valid(comfyui.preview(lu, work))
        chain = nodes(g, "LumaRay32KeyframeNode")
        assert [n["inputs"]["position.fraction"] for _, n in chain] == [0.0, 0.5, 1.0]
        assert "keyframes" not in chain[0][1]["inputs"] and chain[2][1]["inputs"]["keyframes"] == [chain[1][0], 0]
        assert one(g, "LumaRay32KeyframesToVideoNode")[1]["inputs"]["keyframes"] == [chain[2][0], 0]
        # the length as order.py writes it (whole seconds) reaches a node that lists its lengths as 5s and 10s
        g = valid(comfyui.preview(dict(lu, fields={"duration": 5}), work))
        assert one(g, "LumaRay32KeyframesToVideoNode")[1]["inputs"]["duration"] == "5s"
        assert "5s, 10s" in comfyui.preview(dict(lu, fields={"duration": 7}), work)["error"]

        # 10. a refusal: the provider's message, with the key and any amount kept out
        bad = order("st-s10-01", "seedream-5-pro", attach=["sheet.png"])
        r = comfyui.send(bad, work)
        fake.finish(r["id"].split("@")[0], ok=False,
                    error=f"Task failed: insufficient credits, balance $3.21 (key {FAKE_KEY})")
        res = comfyui.poll(bad, {"id": r["id"]}, work)
        assert res["status"] == "failed" and "insufficient credits" in res["error"], res
        assert "3.21" not in res["error"] and FAKE_KEY not in res["error"]
        res = comfyui.poll(bad, {"id": str(uuid.uuid4()) + "@" + base}, work)
        assert res["status"] == "failed" and "no longer knows" in res["error"]

        # 11. your own workflow: roles to nodes, uploads, outputs marked; the editor's format is refused
        flows = work / "flows"
        flows.mkdir()
        graph = {"10": {"class_type": "LoadImage", "inputs": {"image": "old.png"}},
                 "20": {"class_type": "ByteDanceSeedreamNodeV3",
                        "inputs": {"prompt": "", "model": "seedream 5.0 pro", "model.size_preset": "Custom",
                                   "model.width": 2048, "model.height": 1152, "model.seed": 1,
                                   "model.images.image_1": ["10", 0], "model.prompt_optimization": "standard",
                                   "model.watermark": False, "model.thinking": True}},
                 "30": {"class_type": "SaveImage", "inputs": {"images": ["20", 0], "filename_prefix": "mine"}}}
        (flows / "her.api.json").write_text(json.dumps(graph))
        (flows / "her.json").write_text(json.dumps({"graph": "her.api.json", "outputs": ["30"], "inputs": {
            "prompt": "20", "image_1": "10", "seed": "20.model.seed", "model.width": "20.model.width"}}))
        wf = order("st-s11-01", "seedream-5-pro", attach=["sheet.png"], count=2,
                   fields={"workflow": "flows/her.json", "model.width": 2304})
        p = comfyui.preview(wf, work)
        assert "error" not in p and p["requests"] == 2, p
        g = valid(p)
        (_, sd), (lid, ld), (_, sv) = one(g, "ByteDanceSeedreamNodeV3"), one(g, "LoadImage"), one(g, "SaveImage")
        assert sd["inputs"]["prompt"] == wf["prompt"] and sd["inputs"]["model.width"] == 2304
        assert sd["inputs"]["model.images.image_1"] == [lid, 0] and ld["inputs"]["image"].startswith("si01/")
        assert sv["_meta"]["title"].startswith("si01 out")
        r = comfyui.send(wf, work)
        pids = [part.split("@")[0] for part in r["id"].split()]
        assert len(pids) == 2
        seeds = [one(fake.graphs[x], "ByteDanceSeedreamNodeV3")[1]["inputs"]["model.seed"] for x in pids]
        assert seeds[1] == seeds[0] + 1
        for x in pids:
            fake.finish(x)
        res = comfyui.poll(wf, {"id": r["id"]}, work)
        assert res["status"] == "done" and len(res["outputs"]) == 2, res
        (flows / "ui.json").write_text(json.dumps({"nodes": [], "links": []}))
        (flows / "bad.json").write_text(json.dumps({"graph": "ui.json", "outputs": ["30"], "inputs": {}}))
        p = comfyui.preview(dict(wf, fields={"workflow": "flows/bad.json"}), work)
        assert "Export (API)" in p["error"], p
        # the kit's quality: a final (the default) runs the graph as it is, unnoted; a draft is noted
        p = comfyui.preview(dict(wf, fields={"workflow": "flows/her.json", "quality": "final"}), work)
        assert "error" not in p and not any("quality" in n for n in p["notes"]), p
        p = comfyui.preview(dict(wf, fields={"workflow": "flows/her.json", "quality": "draft"}), work)
        assert any("no input for quality" in n for n in p["notes"]), p["notes"]

        # 12. order.py's roles: the first frame by role; a reference with no room is left out, with a note
        ro = order("tk-s12-01", "minimax-h3", "She turns her head.", stage="take",
                   fields={"mode": "first-frame", "aspect": "16:9", "duration": 5},
                   attach=[{"name": "the first frame: the shot's picked still", "file": "still.png", "role": "first_frame"},
                           {"name": "her sheet, SI-01", "file": "sheet.png", "role": "reference"}])
        p = comfyui.preview(ro, work)
        g = valid(p)
        assert one(g, "MinimaxHailuo03FirstLastFrameNode")[1]["inputs"]["first_frame"] == [one(g, "LoadImage")[0], 0]
        assert any("sheet.png stayed out" in n for n in p["notes"]), p["notes"]
        # the order's model (order.py writes the node class there) picks the node before tools.json does
        g = comfyui.preview(dict(ro, fields={}, model="MinimaxHailuo03FirstLastFrameNode"), work)["post"]["prompt"]
        assert one(g, "MinimaxHailuo03FirstLastFrameNode") and not nodes(g, "MinimaxHailuo03ReferenceNode")
        # a mask goes through LoadImageMask's red channel; a node with no mask input refuses it
        ed = order("ed-s12-02", "gpt-image-2.5", "Close her coat at the front.", stage="edit",
                   attach=[{"name": "Image 1: the picture to edit", "file": "still.png", "role": "source"},
                           {"name": "the mask: white where the change goes", "file": "sheet.png", "role": "mask"}])
        g = valid(comfyui.preview(ed, work))
        mid, md = one(g, "LoadImageMask")
        gi = one(g, "OpenAIGPTImageNodeV2")[1]["inputs"]
        assert md["inputs"]["channel"] == "red" and gi["model.mask"] == [mid, 0]
        assert "model.images.image_1" in gi and "model.images.image_2" not in gi and gi["model.size"] == "2048x1152"
        assert "takes no mask" in comfyui.preview(dict(ed, tool="seedream-5-pro"), work)["error"]
        # Nano Banana Pro has one picture input: the first reference goes there, the next is noted
        nb = order("st-s12-03", "nano-banana-pro",
                   attach=[{"name": "Image 1: her sheet", "file": "sheet.png", "role": "reference"},
                           {"name": "Image 2: another view", "file": "still2.png", "role": "reference"}])
        p = comfyui.preview(nb, work)
        gi = one(valid(p), "GeminiImage2Node")[1]["inputs"]
        assert gi["images"][1] == 0 and gi["model"] == "gemini-3-pro-image-preview" and gi["resolution"] == "2K"
        assert gi["aspect_ratio"] == "16:9" and any("still2.png stayed out" in n for n in p["notes"]), p
        gi = one(valid(comfyui.preview(dict(nb, fields={"quality": "draft"}), work)), "GeminiImage2Node")[1]["inputs"]
        assert gi["resolution"] == "1K"

        # 13. make.py sends one take a call with a "sending" request already written: each take its own seed and ids
        t0 = dict(st, id="st-s13-01", requests=[{"id": "", "status": "sending"}])
        t1 = dict(t0, requests=[{"id": "x@" + base, "status": "sent"}, {"id": "", "status": "sending"}])
        s0 = one(comfyui.preview(t0, work)["post"]["prompt"], "ByteDanceSeedreamNodeV3")
        g1 = comfyui.preview(t1, work)["post"]["prompt"]
        s1 = one(g1, "ByteDanceSeedreamNodeV3")
        assert s1[1]["inputs"]["model.seed"] == s0[1]["inputs"]["model.seed"] + 1 and s0[0] != s1[0]
        assert one(g1, "SaveImage")[1]["inputs"]["filename_prefix"] == "si01/st-s13-01-2"
        # a request that stood for two takes (make.py writes "takes") moves the numbering on by two
        t2 = dict(t0, requests=[{"id": "x@" + base, "status": "done", "takes": 2}])
        s2 = one(comfyui.preview(t2, work)["post"]["prompt"], "ByteDanceSeedreamNodeV3")
        assert s2[1]["inputs"]["model.seed"] == s0[1]["inputs"]["model.seed"] + 2 and comfyui.WHOLE_ORDER is True

        # 14. no key: the preview says so and a send stops before anything is posted
        del os.environ["COMFY_API_KEY"]
        posts = len(fake.posts)
        p = comfyui.preview(st, work)
        assert "missing" in p["post"]["extra_data"]["api_key_comfy_org"]
        raises(lambda: comfyui.send(order("st-s12-01", "seedream-5-pro", attach=["sheet.png"]), work), "COMFY_API_KEY")
        assert len(fake.posts) == posts
        os.environ["COMFY_API_KEY"] = FAKE_KEY

        # 15. no address, and a server that does not answer
        del os.environ["SI01_COMFYUI"]
        profile.load = lambda: {}
        assert "no ComfyUI address" in comfyui.preview(st, work)["error"]
        os.environ["SI01_COMFYUI"] = "http://127.0.0.1:9"
        assert "No ComfyUI answers" in comfyui.preview(st, work)["error"]

        # 16. several servers: a request goes to the one with the shorter queue
        fake.pending += ["busy-1", "busy-2"]
        os.environ["SI01_COMFYUI"] = f"{base},{base2}"
        r = comfyui.send(order("st-s14-01", "seedream-5-pro", attach=["sheet.png"]), work)
        assert r["id"].endswith("@" + base2) and len(srv2.fake.posts) == 1 and srv2.fake.uploads
    finally:
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        keys._store_get, profile.load = saved_store, saved_load
        for s in (srv, srv2):
            s.shutdown()
            s.server_close()
        fixtures.cleanup(work)


if __name__ == "__main__":
    run()
    print("pass")
