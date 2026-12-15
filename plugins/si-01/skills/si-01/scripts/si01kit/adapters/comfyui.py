"""Your own ComfyUI as a route: the kit builds a small graph for each order, posts it with your Comfy key, asks how it
is doing and downloads what it made.

The server
  The address is $SI01_COMFYUI, else the profile's (si01.py have --comfyui ADDRESS). $SI01_COMFYUI may name several
  servers separated by commas; each request goes to the one with the shortest queue, because a ComfyUI server runs one
  prompt at a time. Partner nodes run on Comfy's side, so a server with no GPU drives them. The kit only reads
  (GET /object_info, /queue, /history, /view), uploads (POST /upload/image) and posts (POST /prompt): it never stops,
  clears, interrupts or frees a server.

The graph
  The node comes from tools.json (the tool's ComfyUI route, or the node of the order's mode) and its exact inputs from
  the server itself (GET /object_info/NODE), so a newer ComfyUI is read as it is. Each attached file is uploaded into
  the server's input/si01 folder under a name made from its bytes, loaded by a LoadImage, LoadAudio or LoadVideo node,
  and wired to the partner node; each result goes to a SaveImage, SaveVideo or SaveAudio node (a text result to
  PreviewAny) that saves into output/si01 under the order's id. A draft_task_id output is linked only when the node
  runs its Draft model: the Seedance nodes refuse to run with it linked on any other model. The graph goes to
  POST /prompt with the key in extra_data.api_key_comfy_org, which the server keeps out of its queue and history.
  Pictures go up as 16-bit PNG copies when ffmpeg is installed: the ComfyUI build of 2026-11-26 (commit 8b0f107) can
  fail at random while loading an 8-bit picture on a server that reserves host memory for frames, and a 16-bit
  picture takes the path that does not. The pixels are the same.

What an order says (orders/ID.json)
  tool, model, mode
              pick the node: order["model"] (the route's own name for the tool, here a node class) when the server
              has it, else the node of the tool's mode (order["mode"], or fields["mode"] when that is one of the
              tool's modes), else the tool's ComfyUI node in tools.json.
  prompt      goes to the node's prompt input (prompt, model.prompt or text). A node with no prompt input is noted.
  attach      [{"name": "", "file": "", "role": ""}], files relative to the film folder. A file named after one of
              the node's inputs (first_frame, video, image_2, reference_images ...) goes there. Then the role:
              first_frame to the node's first-frame input (first_frame, start_frame or image; Image 1 on a node with
              none), last_frame to its last or end frame, reference to its lists of pictures, videos or sounds (one
              that finds no room is left out, with a note), mask to its mask input through LoadImageMask (white where
              the change goes). The rest go in order: first to the inputs the node cannot run without (the video to
              change, the sound to sing), then to its lists (Image 1, Image 2 ... in the order attached, so her sheet
              attached first is Image 1), then to its first optional single input. A last or end frame is filled
              only by name or role. A file with no place, or a node left without a file it needs, stops the order
              before anything is sent.
  count       takes, all sent in one call (WHOLE_ORDER). A node with its own count (n, number_of_images) makes them in
              one prompt; otherwise every take is its own prompt, so one refusal never cancels the others. Each take
              has its own seed and node ids, numbered on from the takes the order's requests already stand for.
  fields      the node's inputs by their names as the server lists them (model.size_preset, model.thinking), or by the
              last part of the name (duration, resolution, ratio, task_type ...), or by these kit names: aspect,
              width, height, size ("2848x1600"), seed, voice (an ElevenLabs voice by name), lines (for dialogue:
              [{"text", "voice"}]), negative, audio (generate_audio), language, seconds, model (the node's model
              option), node (another node class), quality and draft_task (below), workflow (your own graph, below).
              Every value is checked against the node's choices and ranges first. A field the node does not have
              stops the order, except the kit names, which are noted and skipped where they do not apply.
  quality     fields["quality"], "draft" or "final" (the default). A draft runs on the node's Draft model where that is
              how the node drafts (Seedance 2.5 Draft, at 480p, whose draft_task_id comes back with the take), else
              at the smallest resolution the node offers; the order's resolution is not used. A final runs at the
              order's resolution, else at the smallest resolution the node offers that covers the film's frame (1080p
              for 1920x1080), else at its largest. Any other value (GPT Image's low to max) goes to the node's own
              quality input.
  draft_task  fields["draft_task"] (or draft_task_id), a draft's id: the order runs on the tool's draft-to-final node
              (Seedance 2.5 Draft to Final), which reuses the draft's prompt, pictures, length and sound setting, so
              the order's files are not sent. si01.py order take --final-from DRAFT writes such an order from the
              draft_task_id a draft take came back with: poll() gives it in "info" and on each take's file as "meta",
              so make keeps it in the take's own record (takes/ID-N.json), one id per take.
  sound       a moving take asks the node for sound of its own (generate_audio, or Wan's audio) only when the order's
              stage is sung or talk; fields audio sets it either way.
  Pictures are sized from width and height, else from the aspect (the fields', then the film's frame) to the smallest
  size the node offers that covers the film's frame (a draft: the smallest size of that shape); an edit is sized like
  the first picture attached.

Your own workflow
  fields["workflow"] names a JSON file (relative to the film folder) shaped like this:
    {
      "graph": "her-still.api.json",
      "inputs": {
        "prompt": "6",
        "image_1": "10",
        "image_2": "11",
        "audio_1": "12",
        "video_1": "13",
        "first_frame": "14",
        "seed": "3",
        "duration": "9.model.duration"
      },
      "outputs": ["15"]
    }
  graph is the workflow in ComfyUI's API format (in the editor: Workflow, Export (API)), relative to this file.
  inputs maps a role to a node id, or to "NODE.INPUT" to name the input. prompt: the order's prompt, on the node's
  text or prompt input. image_N, audio_N, video_N: the order's Nth picture, sound or video, uploaded and set on that
  load node. A role named like an attachment (first_frame) takes that attachment. seed: the take's seed (seed or
  noise_seed). Any other role takes the order's field of the same name and must name the input ("9.model.duration").
  outputs lists the nodes whose saved files are the results. The key is sent when a node in the graph is a partner
  node, and every file attached must have a role.

Request ids
  send() returns "PROMPT_ID@ADDRESS", several separated by spaces when the takes go as separate requests, so poll()
  asks the server that holds each one. A prompt id is made from the order id, the attempt and the graph, and every
  server is asked for it before anything is posted: a rerun after a crash finds the request instead of paying twice.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.parse
import uuid
from difflib import get_close_matches
from pathlib import Path

from .. import keys, media, profile, tools
from ..out import Problem, read_json, sha256_data
from . import mask, multipart, request

KEY = "COMFY_API_KEY"
TESTED: list = ["comfyui"]  # 2026-11-27: one Seedream 5.0 Pro still of her, sent, polled and downloaded through it
WHOLE_ORDER = True  # send() takes every take it is handed (order["count"]) in one call; its id names each prompt
FOLDER = "si01"           # the server's input/si01 and output/si01 folders
CLIENT_ID = "si01-kit"
NAMESPACE = uuid.UUID("6a1f0d3e-58c2-4b7e-9d41-0c5e2f8a7b93")  # fixed, so the same order makes the same prompt id

# The model option of each tool's node, as ComfyUI 0.46.0 lists it (2026-11-27). An option the node does not offer
# falls back to its default, with a note.
MODELS = {
    "seedream-5-pro": "seedream 5.0 pro", "seedream-5.5": "seedream 5.5",
    "gpt-image-2.5": "gpt-image-2.5-sunburst", "gpt-image-2.6": "gpt-image-2.6-sunburst",
    "nano-banana-2.1": "Gemini Nano Banana 2.1", "nano-banana-pro": "gemini-3-pro-image-preview",
    "grok-image-2": "grok-imagine-image-2.0", "ideogram-4.6": "ideogram-4.6", "recraft-4.1": "recraftv4_1",
    "seedance-2.5": "Seedance 2.5", "gemini-omni-1.2": "Omni Flash 1.2", "minimax-h3": "MiniMax H3",
    "h3-max-lip-sync": "MiniMax H3 Max", "kling-4": "kling-4.0", "veo-3.1": "veo-3.1-generate",
    "grok-imagine-video-1.5": "grok-imagine-video-1.5", "wan-3": "wan3.0-video", "sync-3": "sync-3",
    "veed-fabric": "fabric-1.0", "elevenlabs-v4": "eleven_v4", "elevenlabs-sfx": "eleven_sfx_v3", "mirelo": "sfx-2.0",
    "elevenlabs-scribe": "scribe_v2",
}
# Settings our own runs used where the node's default differs (GPT Image: our runner's quality and background).
# Fields override them; each is skipped where the node does not offer it. A moving take's resolution comes from the
# order's quality instead (H3's final at a 1080p frame is the 2K the kit's guide asks for).
DEFAULTS = {
    "gpt-image-2.5": {"model.quality": "xhigh", "model.background": "opaque"},
    "gpt-image-2.6": {"model.quality": "xhigh", "model.background": "opaque"},
}
QUALITIES = ("draft", "final")
SOUND_STAGES = ("sung", "talk")   # the takes that ask a node for sound of its own
SOUND_NAMES = ("generate_audio", "audio")  # a moving node's on or off switch for that sound (Wan calls it audio)
DRAFT_OUT = "draft_task_id"       # the Seedance nodes' output that only their Draft model may have linked
DRAFT_IDS = ("draft_task", "draft_task_id")
FINAL_MODE = "draft-to-final"     # the tools.json mode whose node makes a final from a draft's id
WIDGETS = ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO")
MEDIA = {"IMAGE": "image", "VIDEO": "video", "AUDIO": "audio"}
LOADERS = {"image": ("LoadImage", "image"), "audio": ("LoadAudio", "audio"), "video": ("LoadVideo", "file")}
SAVERS = {"IMAGE": "SaveImage", "VIDEO": "SaveVideo", "AUDIO": "SaveAudio"}
# Inputs fed by a chain of small nodes, one per picture, each linked to the one before.
CHAINS = {"LUMA_RAY32_KEYFRAME": ("LumaRay32KeyframeNode", "keyframes"),
          "RUNWAY_ALEPH2_KEYFRAME": ("RunwayAleph2KeyframeNode", "keyframes"),
          "RUNWAY_ALEPH2_PROMPT_IMAGE": ("RunwayAleph2PromptImageNode", "prompt_images")}
# A mode that names one of those small nodes runs on the node that takes the chain.
HELPERS = {"RunwayAleph2KeyframeNode": "RunwayAleph2VideoToVideoNode",
           "RunwayAleph2PromptImageNode": "RunwayAleph2VideoToVideoNode",
           "LumaRay32KeyframeNode": "LumaRay32KeyframesToVideoNode"}
VOICE_TYPE, VOICE_NODE = "ELEVENLABS_VOICE", "ElevenLabsVoiceSelector"
PROMPT_NAMES = ("prompt", "text")
FRAME_NAMES = {"first_frame": ("first_frame", "start_frame", "image"), "last_frame": ("last_frame", "end_frame")}
FRAME_INPUTS = ("first_frame", "start_frame", "image", "last_frame", "end_frame")
MASK_NODE = "LoadImageMask"
COUNT_NAMES = ("n", "number_of_images", "max_images")
ALIASES = {"aspect": ("aspect_ratio", "ratio"), "seconds": ("duration", "duration_seconds"),
           "duration": ("duration_seconds", "max_duration"), "negative": ("negative_prompt",),
           "audio": ("generate_audio",), "language": ("language_code", "voice_language"),
           "draft_task": ("draft_task_id",)}
KIT_NAMES = {"aspect", "width", "height", "size", "seed", "voice", "lines", "negative", "audio", "language", "seconds",
             "model", "node", "mode", "workflow", "duration", "resolution", "quality", "lyrics", "loop"}
ALPHA_FORMATS = ("rgba", "bgra", "argb", "abgr", "ya8", "ya16", "yuva", "gbrap", "pal8")
_WXH = re.compile(r"(\d{3,5})\s*[x×]\s*(\d{3,5})")
_K = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*K\s*$", re.IGNORECASE)
_LINES_P = re.compile(r"^\s*(\d{3,4})\s*p\b", re.IGNORECASE)            # 480p, 768P, 1080p HDR
_LINES_K = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*k\b", re.IGNORECASE)      # 2K, 4k, 4k HDR
_MONEY = re.compile(r"(?:US)?\$\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s?(?:USD|dollars?)\b", re.IGNORECASE)
_SCHEMAS: dict = {}


# ------------------------------------------------------------------ the server

def servers() -> list:
    """The addresses to use: $SI01_COMFYUI (comma separated), else the profile's ComfyUI."""
    raw = (os.environ.get("SI01_COMFYUI") or "").strip() or str(profile.load().get("comfyui") or "").strip()
    out = []
    for part in raw.split(","):
        part = part.strip().rstrip("/")
        if part:
            out.append(part if "://" in part else "http://" + part)
    if not out:
        raise Problem("There is no ComfyUI address yet. Start your ComfyUI, then: si01.py have --comfyui "
                      "http://127.0.0.1:8188  (or set SI01_COMFYUI to its address).")
    return out


def _get(base: str, path: str, tries: int = 2, timeout: float = 30.0) -> dict:
    try:
        status, _, raw = request("GET", base + path, timeout=timeout, tries=tries)
    except Problem as exc:
        if "kept failing" in str(exc):
            raise Problem(f"Your ComfyUI at {base} does not answer. Start it, or name another with SI01_COMFYUI or "
                          f"si01.py have --comfyui ADDRESS. ({exc})")
        raise
    try:
        return json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise Problem(f"{base}{path} did not answer with JSON ({status}): is {base} a ComfyUI server?")


def _loads(addresses: list) -> dict:
    """How many prompts each answering server holds, queued or running."""
    out = {}
    for base in addresses:
        try:
            q = _get(base, "/queue", tries=1, timeout=10.0)
        except Problem:
            continue
        out[base] = len(q.get("queue_running") or []) + len(q.get("queue_pending") or [])
    if not out:
        raise Problem("No ComfyUI answers at " + ", ".join(addresses) + ". Start it, or name another with "
                      "SI01_COMFYUI or si01.py have --comfyui ADDRESS.")
    return out


def schema(base: str, cls: str) -> dict:
    """A node's inputs and outputs as the server describes them (GET /object_info/NODE), read once per run."""
    if (base, cls) not in _SCHEMAS:
        data = _get(base, "/object_info/" + urllib.parse.quote(cls, safe=""))
        if cls not in data:
            raise Problem(f"Your ComfyUI at {base} has no node {cls}. Partner nodes ship with ComfyUI itself: update "
                          "it and start it again, or choose another tool or route.")
        _SCHEMAS[(base, cls)] = data[cls]
    return _SCHEMAS[(base, cls)]


def _clean(text: str, secret: str | None) -> str:
    """A message safe to show: the key masked, money amounts left out."""
    return _MONEY.sub("(an amount)", mask(str(text), secret))


# ------------------------------------------------------------------ reading a node's inputs

def _spec(raw):
    if isinstance(raw, (list, tuple)) and raw:
        return raw[0], (raw[1] if len(raw) > 1 and isinstance(raw[1], dict) else {})
    return raw, {}


def _slots(inputs: dict, choose, prefix: str = "") -> list:
    """Every input of a node, flattened for the options chosen. Each slot: key (the name the graph uses, such as
    model.images or model.duration), kind (widget, link, list or dynamic), type, required, choices, opts; a list also
    has names (its numbered inputs) and min."""
    out = []
    for group in ("required", "optional"):
        for name, raw in (inputs.get(group) or {}).items():
            typ, opts = _spec(raw)
            key, req = prefix + name, group == "required"
            if typ == "COMFY_DYNAMICCOMBO_V3":
                options = [o for o in opts.get("options") or [] if isinstance(o, dict)]
                keys_ = [str(o.get("key")) for o in options]
                pick = choose(key, keys_, opts, req)
                if pick is None:
                    continue
                out.append({"key": key, "kind": "dynamic", "type": "DYNAMIC", "choices": keys_, "required": req,
                            "value": pick, "opts": opts})
                inner = next((o.get("inputs") or {} for o in options if str(o.get("key")) == pick), {})
                out += _slots(inner, choose, key + ".")
            elif typ == "COMFY_AUTOGROW_V3":
                tpl = opts.get("template") or {}
                names = list(tpl.get("names") or []) or [f"{tpl.get('prefix', '')}{i}" for i in range(int(tpl.get("max") or 0))]
                inner = [v for g in (tpl.get("input") or {}).values() for v in (g or {}).values()]
                out.append({"key": key, "kind": "list", "type": str(_spec(inner[0])[0]) if inner else "*",
                            "names": names, "min": int(tpl.get("min") or 0), "required": req, "opts": opts})
            else:
                combo = isinstance(typ, list) or typ == "COMBO"
                choices = list(typ) if isinstance(typ, list) else (list(opts.get("options") or []) if combo else None)
                kind = "widget" if combo or typ in WIDGETS else "link"
                out.append({"key": key, "kind": kind, "type": "COMBO" if combo else str(typ), "choices": choices,
                            "required": req, "opts": opts})
    return out


def _last(key: str) -> str:
    return key.rsplit(".", 1)[-1]


def _match(value, choices) -> str | None:
    """value among choices: exactly, then ignoring case, then a whole number as text."""
    if value is None or not choices:
        return None
    text = str(value).strip()
    for c in choices:
        if str(c) == text:
            return c
    for c in choices:
        if str(c).lower() == text.lower():
            return c
    if isinstance(value, (int, float)) and not isinstance(value, bool) and float(value).is_integer():
        for c in choices:
            if str(c) in (str(int(value)), f"{int(value)}s"):  # a length in seconds as a node lists it: 5 or 5s
                return c
    return None


def _say(choices, n: int = 12) -> str:
    items = [str(c) for c in choices or []]
    return ", ".join(items[:n]) + (f" and {len(items) - n} more" if len(items) > n else "")


def _coerce(slot: dict, value, cls: str):
    """A field's value made the slot's type and checked against its choices and range. A length the node does not list
    is refused with the lengths it does: order.py rounds a shot up to the tool's lengths before the person's yes, so
    another length here is a hand edit, and a longer take than the order says is never sent."""
    t, key, o = slot["type"], slot["key"], slot.get("opts") or {}
    if t == "COMBO":
        m = _match(value, slot.get("choices") or [])
        if m is None:
            raise Problem(f"{cls}: {key} cannot be {value!r}. It can be: {_say(slot.get('choices'))}.")
        return m
    if t == "BOOLEAN":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("true", "yes", "on", "1"):
            return True
        if text in ("false", "no", "off", "0"):
            return False
        raise Problem(f"{cls}: {key} is on or off (true or false), not {value!r}.")
    if t in ("INT", "FLOAT"):
        try:
            num = float(value)
        except (TypeError, ValueError):
            raise Problem(f"{cls}: {key} is a number, not {value!r}.")
        if t == "INT":
            if not num.is_integer():
                raise Problem(f"{cls}: {key} is a whole number, not {value!r}.")
            num = int(num)
        lo, hi = o.get("min"), o.get("max")
        if (lo is not None and num < lo) or (hi is not None and num > hi):
            raise Problem(f"{cls}: {key} runs from {lo} to {hi}; the order asks for {value}.")
        step = o.get("step")
        if t == "INT" and isinstance(step, int) and step > 1 and (num - int(lo or 0)) % step:
            raise Problem(f"{cls}: {key} goes in steps of {step} from {lo}; {value} is not one of them.")
        return num
    return str(value)


def _default(slot: dict):
    """What a required widget gets when nothing sets it: the node's own default."""
    o = slot.get("opts") or {}
    if "default" in o:
        if slot["type"] != "COMBO" or o["default"] in (slot.get("choices") or []):
            return o["default"]
    if slot["type"] == "COMBO":
        return (slot.get("choices") or [""])[0]
    if slot["type"] == "INT":
        return int(o.get("min") or 0)
    if slot["type"] == "FLOAT":
        return float(o.get("min") or 0.0)
    if slot["type"] == "BOOLEAN":
        return False
    return ""


def _node_inputs(sch: dict, given: dict, choose=None) -> dict:
    """Inputs for a helper node (load, save, voice, keyframe): what is given, the node's defaults for the rest."""
    def pick(key, keys_, opts, req):
        if key in given:
            return given[key]
        if choose is not None:
            got = choose(key, keys_, opts, req)
            if got is not None:
                return got
        if not req:
            return None
        return opts.get("default") if opts.get("default") in keys_ else (keys_[0] if keys_ else None)

    out = {}
    for s in _slots(sch.get("input") or {}, pick):
        if s["kind"] == "dynamic":
            out[s["key"]] = s["value"]
        elif s["key"] in given:
            out[s["key"]] = given[s["key"]]
        elif s["kind"] == "widget" and s["required"]:
            out[s["key"]] = _default(s)
    return out


# ------------------------------------------------------------------ files

def _kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in media.IMAGE_EXT:
        return "image"
    if ext in media.VIDEO_EXT:
        return "video"
    if ext in media.AUDIO_EXT:
        return "audio"
    return ""


def _attachments(order: dict, folder: Path) -> list:
    oid = order.get("id") or "this order"
    out = []
    for i, a in enumerate(order.get("attach") or []):
        a = {"name": "", "file": a} if isinstance(a, str) else dict(a or {})
        f = str(a.get("file") or "").strip()
        if not f:
            raise Problem(f"Order {oid}: attachment {i + 1} names no file.")
        p = Path(f) if Path(f).is_absolute() else folder / f
        if not p.is_file():
            raise Problem(f"Order {oid}: the attached file {f} is missing.")
        kind = _kind(p)
        if not kind:
            raise Problem(f"Order {oid}: {f} is not a picture, a video or a sound the kit can send.")
        out.append({"name": str(a.get("name") or "").strip(), "role": str(a.get("role") or "").strip().lower(),
                    "file": f, "path": p, "kind": kind})
    return out


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sixteen() -> bool:
    try:  # the kit's own lookup: on a Mac it finds the ffmpeg-full keg that is not on PATH
        return bool(media.tool("ffmpeg") and media.tool("ffprobe"))
    except Problem:
        return False


def _upload_name(att: dict) -> str:
    """The name a file has on the server: made from its bytes, so the same file is uploaded once and a changed one
    never takes the place of the file a graph was checked with."""
    stem = _digest(att["path"])[:24]
    if att["kind"] == "image" and _sixteen():
        return stem + "-16.png"
    return stem + att["path"].suffix.lower()


def _prepare(att: dict, name: str, tmp: Path) -> Path:
    """The file to upload, written under its upload name: a picture as a 16-bit PNG when ffmpeg is here."""
    dest = tmp / name
    if name.endswith("-16.png") and att["kind"] == "image":
        pix = ""
        try:
            pix = media.info(att["path"]).get("pix_fmt", "")
        except Problem:
            pass
        fmt = "rgba64be" if pix.startswith(ALPHA_FORMATS) else "rgb48be"
        media.ffmpeg(["-i", str(att["path"]), "-frames:v", "1", "-pix_fmt", fmt, str(dest)],
                     what=f"making a 16-bit copy of {att['path'].name}")
    else:
        shutil.copyfile(att["path"], dest)
    return dest


def _upload(base: str, uploads: list, secret: str | None) -> dict:
    """Upload each file once to this server (POST /upload/image, into input/si01). Returns planned name -> the name
    the server gave, which differs only when it already held another file under that name."""
    names = {}
    tmp = Path(tempfile.mkdtemp(prefix="si01-comfyui-"))
    try:
        for up in uploads:
            path = _prepare(up["att"], up["name"], tmp)
            body, ctype = multipart({"subfolder": FOLDER, "type": "input"}, {"image": path})
            status, _, raw = request("POST", base + "/upload/image", {"Content-Type": ctype}, body, timeout=600.0,
                                     tries=3, secret=secret)
            try:
                got = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                raise Problem(f"{base}/upload/image did not answer with JSON ({status}).")
            if not got.get("name"):
                raise Problem(f"Your ComfyUI at {base} did not take the upload of {up['att']['file']}.")
            sub = str(got.get("subfolder") or "").strip("/")
            names[up["value"]] = f"{sub}/{got['name']}" if sub else str(got["name"])
            path.unlink(missing_ok=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return names


# ------------------------------------------------------------------ the film's frame and sizes

def _frame(folder: Path) -> dict:
    data = read_json(folder / "film.json", default={}) if folder and (folder / "film.json").is_file() else {}
    fr = data.get("frame") or {}
    return {"aspect": str(fr.get("aspect") or "16:9"), "width": int(fr.get("width") or 1920),
            "height": int(fr.get("height") or 1080)}


def _ratio(text) -> float | None:
    s = str(text or "").strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)$", s)
    if m and float(m.group(2)):
        return float(m.group(1)) / float(m.group(2))
    try:
        v = float(s)
        return v if v > 0 else None
    except ValueError:
        return None


def _wh(text):
    m = _WXH.search(str(text))
    return (int(m.group(1)), int(m.group(2))) if m else None


def _close(a: float, b: float) -> bool:
    return abs(a - b) / b < 0.03


def _cover(sizes: list, ratio: float, target: tuple):
    """The smallest size of this shape that covers the target, else the largest of this shape."""
    fit = [s for s in sizes if _close(s[1] / s[2], ratio)]
    if not fit:
        return None
    cover = [s for s in fit if s[1] >= target[0] and s[2] >= target[1]]
    return min(cover, key=lambda s: s[1] * s[2]) if cover else max(fit, key=lambda s: s[1] * s[2])


def _fit(slot: dict, value: int) -> int:
    """A width or height made to fit the slot's step and range."""
    o = slot.get("opts") or {}
    step = int(o.get("step") or 1)
    v = int(round(value / step) * step)
    if o.get("min") is not None:
        v = max(v, int(o["min"]))
    if o.get("max") is not None:
        v = min(v, int(o["max"]) - (int(o["max"]) % step))
    return v


def _lines(choice):
    """A moving node's resolution choice as (lines on its short side, its shape or None): 720p and 1080P as named,
    2K and 4k from a long side of 1024 per K at 16:9 (so 2K sits above 1080p, as the nodes list them), 1920x1080 as
    given. None for a name the kit cannot read."""
    text = str(choice)
    m = _LINES_P.match(text)
    if m:
        return float(m.group(1)), None
    m = _LINES_K.match(text)
    if m:
        return float(m.group(1)) * 576.0, None
    wh = _wh(text)
    if wh and wh[1]:
        return float(min(wh)), wh[0] / wh[1]
    return None


def _level(choices, quality: str, frame: dict):
    """The resolution a moving take runs at: a draft at the smallest the node offers; a final at the smallest that
    covers the film's frame, else the largest. A choice that names a shape (1920x1080) must have the frame's shape;
    of two choices with the same lines the plainer wins (1080p before 1080p HDR). None when no choice reads."""
    read = []
    for i, c in enumerate(choices or []):
        got = _lines(c)
        if got:
            read.append((got[0], len(str(c).split()), i, got[1], c))
    if not read:
        return None
    w, h = int(frame.get("width") or 1920), int(frame.get("height") or 1080)
    read = [r for r in read if r[3] is None or _close(r[3], w / h)] or read
    if quality == "draft":
        return min(read, key=lambda r: r[:3])[4]
    cover = [r for r in read if r[0] >= min(w, h)]
    if cover:
        return min(cover, key=lambda r: r[:3])[4]
    return max(read, key=lambda r: (r[0], -r[1], -r[2]))[4]


# ------------------------------------------------------------------ the plan

class _Graph:
    """A graph in ComfyUI's API format, with node ids made from the order and the take: a partner node's id is part
    of the server's cache key, so a new order is a new take, and the same order sent again is the same request."""

    def __init__(self, seed_text: str):
        self.tag = str(int(hashlib.sha256(seed_text.encode()).hexdigest()[:8], 16) % 9000000 + 1000000)
        self.nodes: dict = {}

    def add(self, cls: str, inputs: dict, title: str = "") -> str:
        nid = f"{self.tag}{len(self.nodes) + 1:03d}"
        node = {"class_type": cls, "inputs": inputs}
        if title:
            node["_meta"] = {"title": title}
        self.nodes[nid] = node
        return nid


def _quality(fields: dict) -> str:
    """The order's quality, "draft" or "final" (the default), taken out of its fields. Any other value stays there for
    a node with a quality input of its own (GPT Image's low to max)."""
    text = str(fields.get("quality") or "").strip().lower()
    if text in QUALITIES:
        fields.pop("quality")
        return text
    if not text:
        fields.pop("quality", None)
    return "final"


def _draft_of(model, choices):
    """The Draft model of this model among a node's model choices (Seedance 2.5 Draft for Seedance 2.5), or None."""
    low = str(model or "").lower()
    if not low:
        return None
    return next((c for c in choices or [] if str(c).lower().startswith(low) and "draft" in str(c).lower()[len(low):]),
                None)


def _final_node(order: dict, fields: dict) -> str:
    """The node that makes a final from the draft named in the fields (the tool's draft-to-final mode), or ""."""
    if not any(str(fields.get(k) or "").strip() for k in DRAFT_IDS) or str(fields.get("node") or "").strip():
        return ""
    tool_id = str(order.get("tool") or "").strip()
    try:
        t = tools.tool(tool_id) if tool_id else {}
    except Problem:
        return ""
    return str(((t.get("modes") or {}).get(FINAL_MODE) or {}).get("comfyui") or "")


def _node_class(order: dict, fields: dict) -> tuple:
    """(tool id, tool facts or {}, node class, mode) for an order on this route."""
    tool_id = str(order.get("tool") or "").strip()
    t = tools.tool(tool_id) if tool_id else {}
    modes = t.get("modes") or {}
    mode = str(order.get("mode") or "").strip()
    if not mode and str(fields.get("mode") or "") in modes:
        mode = str(fields.pop("mode"))
    cls = str(fields.pop("node", "") or "").strip()
    if not cls:
        if not t:
            raise Problem(f"Order {order.get('id')}: it names no tool, so the kit does not know which node to use.")
        if mode:
            cls = str((modes.get(mode) or {}).get("comfyui") or "")
            if not cls:
                names = [m for m, v in modes.items() if (v or {}).get("comfyui")]
                raise Problem(f"{t['name']} has no ComfyUI node for the mode {mode}."
                              + (f" Its ComfyUI modes: {', '.join(names)}." if names else ""))
        cls = cls or str((t.get("routes") or {}).get("comfyui") or "")
        if not cls:
            raise Problem(f"{t['name']} has no ComfyUI node in the kit's list. Use another route, or name a node "
                          "in the order's fields as node.")
    return tool_id, t, cls, mode


def _take(order: dict) -> int:
    """How many takes of this order went out before these: each request stands for its "takes" (one when it does not
    say). A request still being written (status "sending", no id yet) is not counted. Each take gets its own seed
    and node ids from this number."""
    reqs = [r for r in order.get("requests") or [] if isinstance(r, dict)]
    if reqs and not reqs[-1].get("id") and reqs[-1].get("status") == "sending":
        reqs = reqs[:-1]
    return sum(r["takes"] if isinstance(r.get("takes"), int) and r["takes"] > 0 else 1 for r in reqs)


def _count(order: dict) -> int:
    try:
        count = int(order.get("count") or 1)
    except (TypeError, ValueError):
        count = 0
    if count < 1:
        raise Problem(f"Order {order.get('id')}: count is how many takes, a whole number from 1 up.")
    return count


def _seed(order: dict, fields: dict) -> int:
    if fields.get("seed") not in (None, ""):
        try:
            return int(fields["seed"])
        except (TypeError, ValueError):
            raise Problem(f"Order {order.get('id')}: seed is a whole number, not {fields['seed']!r}.")
    return int(hashlib.sha256(str(order.get("id") or "").encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def _voice(base: str, name) -> dict:
    sch = schema(base, VOICE_NODE)
    slot = next((s for s in _slots(sch.get("input") or {}, lambda *a: None) if s["key"] == "voice"), None)
    choices = (slot or {}).get("choices") or []
    text = str(name or "").strip().lower()
    for c in choices:
        if text and (str(c).lower() == text or str(c).lower().split(" (")[0] == text):
            return {"voice": c}
    raise Problem(("ElevenLabs on ComfyUI needs a voice by name (fields voice)." if not text else
                   f"ComfyUI's ElevenLabs voices have no {name!r}.") + f" Its voices: {_say(choices, 30)}.")


def _place(slots: list, atts: list, cls: str, notes: list) -> dict:
    """Which attachment goes where: slot key -> attachment (a single input or a mask), {name: attachment} (a list),
    or a list of attachments (a chain). Files named after an input first; then by the order's role (a first or last
    frame to the frame inputs, a reference to the lists, a mask to the mask input); then the inputs the node needs,
    then lists and the first optional input, in the node's own order."""
    placed: dict = {}
    skipped: list = []

    def kind_of(s):
        return "image" if s["type"] in CHAINS else MEDIA.get(s["type"], "")

    def room(s):
        if s["kind"] == "list":
            return [n for n in s["names"] if n not in placed.get(s["key"], {})]
        if s["type"] in CHAINS:
            return list(range(10 - len(placed.get(s["key"], []))))
        return [] if s["key"] in placed else [s["key"]]

    def put(s, att, at=None):
        if s["kind"] == "list":
            placed.setdefault(s["key"], {})[at or room(s)[0]] = att
        elif s["type"] in CHAINS:
            placed.setdefault(s["key"], []).append(att)
        else:
            placed[s["key"]] = att

    linkable = [s for s in slots if s["kind"] in ("list", "link") and kind_of(s)]
    masks = [s for s in slots if s["kind"] == "link" and s["type"] == "MASK"]
    left = []
    for att in atts:
        done = False
        if att["name"]:
            for s in linkable:
                if kind_of(s) != att["kind"]:
                    continue
                if s["kind"] == "list" and att["name"] in s["names"] and att["name"] in room(s):
                    put(s, att, att["name"])
                    done = True
                elif att["name"] in (s["key"], _last(s["key"])) and room(s):
                    put(s, att)
                    done = True
                if done:
                    break
        if done:
            continue
        role = att["role"]
        if role == "mask":
            free = [s for s in masks if s["key"] not in placed]
            if not free:
                raise Problem(f"{cls} takes no mask, so {att['file']} cannot go with it. Repair inside a mask with a "
                              "tool that takes one (GPT Image), or leave the mask out.")
            placed[free[0]["key"]] = att
            continue
        if role in FRAME_NAMES and att["kind"] == "image":
            single = next((s for s in linkable if s["kind"] == "link" and kind_of(s) == "image" and s["type"] not in CHAINS
                           and _last(s["key"]) in FRAME_NAMES[role] and room(s)), None)
            if single is None and role == "first_frame":  # a node with no frame input takes it as Image 1
                single = next((s for s in linkable if s["kind"] == "list" and kind_of(s) == "image" and room(s)), None)
            if single is not None:
                put(single, att)
            else:
                left.append(att)
            continue
        if role == "reference":
            spot = next((s for s in linkable if s["kind"] == "list" and kind_of(s) == att["kind"] and room(s)), None)
            if spot is None:  # a single picture input that is not a frame (Nano Banana Pro's images)
                spot = next((s for s in linkable if s["kind"] == "link" and s["type"] not in CHAINS and not s["required"]
                             and kind_of(s) == att["kind"] and _last(s["key"]) not in FRAME_INPUTS and room(s)), None)
            if spot is not None:
                put(spot, att)
            else:
                skipped.append(att["file"])
            continue
        left.append(att)
    if skipped:
        notes.append(f"{cls} has no room for more reference pictures, so {', '.join(skipped)} stayed out.")
    for s in [x for x in linkable if x["kind"] == "link" and x["required"]]:
        while left and room(s):
            nxt = next((a for a in left if a["kind"] == kind_of(s)), None)
            if nxt is None:
                break
            left.remove(nxt)
            put(s, nxt)
            if s["type"] not in CHAINS:
                break
    singles_used = set()
    for s in linkable:
        if s["kind"] == "link" and s["required"]:
            continue
        if s["kind"] == "link" and s["type"] not in CHAINS:
            last = _last(s["key"])
            if last.startswith(("last", "end")) or kind_of(s) in singles_used:
                continue
        while left and room(s):
            nxt = next((a for a in left if a["kind"] == kind_of(s)), None)
            if nxt is None:
                break
            left.remove(nxt)
            put(s, nxt)
            if s["kind"] == "link" and s["type"] not in CHAINS:
                singles_used.add(kind_of(s))
                break
    if left:
        free = [f"{s['key']} ({kind_of(s)})" for s in linkable if room(s)]
        raise Problem(f"{cls} has no place for " + ", ".join(a["file"] for a in left) + "."
                      + (f" Its free inputs: {', '.join(free)}; name a file after one of them." if free else
                         " It takes no more files of that kind."))
    return placed


def _sizes(slots: list, values: dict, size: dict, image_node: bool, cls: str, notes: list) -> None:
    """Set the picture's size and shape: the aspect inputs, a size preset (or Custom with width and height), width
    and height alone, and for pictures the resolution that covers the film's frame (a draft: the smallest the node
    offers of that shape)."""
    want, ratio, target, told = size["want"], size["ratio"], size["target"], size["told"]
    draft = size.get("quality") == "draft"
    by_key = {s["key"]: s for s in slots}
    for s in slots:
        if s["kind"] != "widget" or s["key"] in values or _last(s["key"]) not in ("aspect_ratio", "ratio"):
            continue
        choices = s.get("choices") or []
        m = _match(size["aspect"], choices) if size["aspect"] else None
        if m is None and ratio:
            near = [(abs(_ratio(c) - ratio) / ratio, c) for c in choices if _ratio(c)]
            near = [x for x in near if x[0] < 0.03]
            m = min(near)[1] if near else None
        if m is not None:
            values[s["key"]] = m
        elif told:
            raise Problem(f"{cls}: {s['key']} has no {size['aspect'] or 'such'} shape. It can be: {_say(choices)}.")
        else:
            notes.append(f"{cls} offers no {size['aspect']} shape, so {s['key']} stays {_default(s)}.")
    for s in slots:
        last = _last(s["key"])
        if s["kind"] != "widget" or s["key"] in values or last not in ("size_preset", "size"):
            continue
        sizes = [(c, *_wh(c)) for c in s.get("choices") or [] if _wh(c)]
        if not sizes or not (want or image_node):
            continue
        prefix = s["key"][: -len(last)]
        wk = next((prefix + n for n in ("custom_width", "width") if prefix + n in by_key), "")
        hk = next((prefix + n for n in ("custom_height", "height") if prefix + n in by_key), "")
        custom = next((c for c in s.get("choices") or [] if str(c).lower() == "custom"), None)
        chosen = None
        if want:
            chosen = next((c for c in sizes if (c[1], c[2]) == want), None)
        elif ratio and draft:
            chosen = min((c for c in sizes if _close(c[1] / c[2], ratio)), key=lambda c: c[1] * c[2], default=None)
        elif ratio:
            chosen = _cover(sizes, ratio, target)
        if chosen:
            values[s["key"]] = chosen[0]
            w, h = chosen[1], chosen[2]
        elif custom and wk and hk:
            values[s["key"]] = custom
            w, h = want or (_fit(by_key[wk], target[0]), _fit(by_key[hk], target[1]))
        else:
            if want:
                raise Problem(f"{cls}: no size {want[0]}x{want[1]}. Its sizes: {_say([c[0] for c in sizes])}.")
            notes.append(f"{cls} has no size of that shape, so {s['key']} stays {_default(s)}.")
            continue
        if wk and hk:
            try:  # the node's own width and height carry the size too (GPT Image saves nothing without them)
                values[wk], values[hk] = _coerce(by_key[wk], w, cls), _coerce(by_key[hk], h, cls)
            except Problem:
                if values[s["key"]] == custom or "custom" in wk:
                    raise
    pairs = [(s, by_key.get(s["key"][: -len("width")] + "height")) for s in slots
             if s["kind"] == "widget" and _last(s["key"]) == "width" and s["type"] == "INT"]
    for ws, hs in pairs:
        if hs is None or ws["key"] in values or hs["key"] in values:
            continue
        prefix = ws["key"][: -len("width")]
        if any(_last(x["key"]) in ("size_preset", "size") and x["key"].startswith(prefix) for x in slots):
            continue  # these follow a preset; set above when Custom is used
        if want:
            values[ws["key"]] = _coerce(ws, want[0], cls)
            values[hs["key"]] = _coerce(hs, want[1], cls)
        elif image_node and ratio:
            values[ws["key"]] = _fit(ws, target[0])
            values[hs["key"]] = _fit(hs, target[1])
    if image_node:
        for s in slots:
            if s["kind"] != "widget" or s["key"] in values or _last(s["key"]) != "resolution":
                continue
            ks = [(float(_K.match(str(c)).group(1)) * 1024, c) for c in s.get("choices") or [] if _K.match(str(c))]
            if not ks:
                continue
            long = max(target)
            cover = [k for k in ks if k[0] >= long]
            values[s["key"]] = min(ks)[1] if draft else (min(cover)[1] if cover else max(ks)[1])


def _plan(order: dict, folder: Path, base: str) -> dict:
    """Everything a send needs, built against one server's node list: the graphs (one per request), the uploads,
    whether it is paid, and notes for the person. Nothing is uploaded or sent here."""
    fields = dict(order.get("fields") or {})
    if fields.get("workflow"):
        return _plan_workflow(order, folder, base, fields)
    notes: list = []
    quality = _quality(fields)
    final_node = _final_node(order, fields)
    if final_node:  # a final from a draft runs on the tool's draft-to-final node, whatever mode the order names
        fields["node"] = final_node
        fields.pop("mode", None)
    named_node = bool(str(fields.get("node") or "").strip())
    tool_id, t, cls, mode = _node_class(order, fields)
    model_cls = str(order.get("model") or "").strip()  # the order's own name for the node, read before tools.json
    if model_cls and model_cls != cls and not named_node:
        try:
            schema(base, model_cls)
            cls = model_cls
        except Problem:
            notes.append(f"Your ComfyUI has no node {model_cls}, so the order runs on {cls}, the tool's node.")
    chain_hint = ""
    if cls in HELPERS:
        helper_out = (schema(base, cls).get("output") or [""])[0]
        chain_hint, cls = next((CHAINS[k][1] for k in CHAINS if k == helper_out), ""), HELPERS[cls]
    sch = schema(base, cls)
    atts = _attachments(order, folder)
    if chain_hint:
        atts = [dict(a, name=a["name"] or chain_hint) if a["kind"] == "image" else a for a in atts]
    if atts and any(DRAFT_OUT in ((sch.get("input") or {}).get(g) or {}) for g in ("required", "optional")):
        notes.append(f"{cls} makes the final from the draft's own prompt, pictures and sound, so the order's files "
                     "are not sent: " + ", ".join(a["file"] for a in atts) + ".")
        atts = []
    count = _count(order)
    lines = fields.pop("lines", None)
    voice = fields.pop("voice", None)
    pref_model = fields.pop("model", None)
    has_audio = any(a["kind"] == "audio" for a in atts)

    def model_pick(keys_, default):
        """The model option: the order's own (fields model), else the tool's, else None for the node's default. A
        draft runs on the Draft model of it where the node has one."""
        pref = pref_model or MODELS.get(tool_id)
        m = _match(pref, keys_) if pref else None
        if m is None and pref_model:
            raise Problem(f"{cls} has no model {pref_model!r}. Its models: {_say(keys_)}.")
        if m is None and pref:
            notes.append(f"{cls} offers no {pref}, so it runs {default}.")
        if m is not None and quality == "draft" and not pref_model:
            m = _draft_of(m, keys_) or m
        return m

    def choose(key, keys_, opts, req):
        if key in fields and not isinstance(fields[key], (dict, list)):
            m = _match(fields[key], keys_)
            if m is None:
                raise Problem(f"{cls}: {key} cannot be {fields[key]!r}. It can be: {_say(keys_)}.")
            fields.pop(key)
            return m
        last = _last(key)
        if key == "model":
            m = model_pick(keys_, opts.get("default") or (keys_[0] if keys_ else ""))
            if m is not None:
                return m
        if last == "inputs" and isinstance(lines, list) and str(len(lines)) in keys_:
            return str(len(lines))
        if last == "speech":
            return "audio" if has_audio and "audio" in keys_ else keys_[0]
        if last in ("position", "timing"):
            return next((k for k in keys_ if k.lower().startswith("fraction")), keys_[0] if keys_ else None)
        if not req:
            return None
        return opts.get("default") if opts.get("default") in keys_ else (keys_[0] if keys_ else None)

    slots = _slots(sch.get("input") or {}, choose)
    outputs = list(sch.get("output") or [])
    image_node = "IMAGE" in outputs and "VIDEO" not in outputs
    video_node = "VIDEO" in outputs
    # sizes: explicit width and height, else the aspect (fields, then the film), against the film's frame
    frame = _frame(folder)
    want = None
    if fields.get("width") not in (None, "") or fields.get("height") not in (None, ""):
        try:
            want = (int(fields.pop("width")), int(fields.pop("height")))
        except (KeyError, TypeError, ValueError):
            raise Problem(f"Order {order.get('id')}: give width and height together, as whole numbers.")
    elif fields.get("size") not in (None, "") and _wh(fields.get("size")):
        want = _wh(fields.pop("size"))
    told = fields.get("aspect") not in (None, "")
    aspect = str(fields.pop("aspect")) if told else ""
    if want:
        ratio, target = want[0] / want[1], want
    else:
        first_pic = next((a for a in atts if a["kind"] == "image"), None)
        if not aspect and order.get("stage") == "edit" and first_pic is not None:
            try:
                info = media.info(first_pic["path"])
                target = (int(info.get("width") or 0), int(info.get("height") or 0))
            except Problem:
                target = (0, 0)
            ratio = target[0] / target[1] if target[1] else _ratio(frame["aspect"])
            if not target[1]:
                target = (frame["width"], frame["height"])
        else:
            aspect = aspect or frame["aspect"]
            ratio = _ratio(aspect) or 16 / 9
            long = max(frame["width"], frame["height"])
            target = (long, round(long / ratio)) if ratio >= 1 else (round(long * ratio), long)
    size = {"want": want, "ratio": ratio, "target": target, "aspect": aspect, "told": told or bool(want),
            "quality": quality}
    placed = _place(slots, atts, cls, notes)
    named = [int(n) for n in re.findall(r"\bImage (\d+)\s*:", str(order.get("prompt") or ""))]
    pictures = sum(len(v) if isinstance(v, (dict, list)) else 1 for k, v in placed.items()
                   if any(s["key"] == k and (MEDIA.get(s["type"]) == "image" or s["type"] in CHAINS) for s in slots))
    if named and max(named) > pictures:
        notes.append(f"The prompt names Image {max(named)}, and {pictures or 'no'} picture"
                     f"{'' if pictures == 1 else 's'} go with it: attach the pictures it names before sending.")
    for s in slots:
        if s["kind"] == "list" and len(placed.get(s["key"], {})) < s["min"]:
            raise Problem(f"{cls} needs at least {s['min']} file(s) in {s['key']}; the order attaches "
                          f"{len(placed.get(s['key'], {}))}.")
        if s["kind"] == "link" and s["required"] and s["key"] not in placed and s["type"] != VOICE_TYPE:
            what = {"image": "picture", "video": "video", "audio": "sound"}.get(MEDIA.get(s["type"], ""), "")
            what = what or ("picture" if s["type"] in CHAINS else "")
            if what:
                raise Problem(f"{cls} needs a {what} for its input {s['key']}. Attach one to the order (named "
                              f"{_last(s['key'])} to put it there).")
            raise Problem(f"{cls} needs an input of type {s['type']} ({s['key']}) that the kit does not build. Use your "
                          "own workflow for it (fields workflow).")
    # widgets: the model, the prompt, the fields, sizes, sound, defaults
    values = {s["key"]: s["value"] for s in slots if s["kind"] == "dynamic"}
    widgets = [s for s in slots if s["kind"] == "widget"]
    for s in widgets:  # a model chosen from a plain list (Veo, Grok video): the tool's, not the node's default
        if s["key"] == "model" and s["type"] == "COMBO":
            m = model_pick(s.get("choices") or [], _default(s))
            if m is not None:
                values["model"] = m
    prompt = str(order.get("prompt") or "")
    pslot = next((s for s in widgets if s["type"] == "STRING" and _last(s["key"]) in PROMPT_NAMES), None)
    if pslot is not None:
        if not prompt.strip() and pslot["required"]:
            raise Problem(f"Order {order.get('id')} has no prompt, and {cls} needs one.")
        if prompt:
            values[pslot["key"]] = prompt
    elif prompt.strip():
        notes.append(f"{cls} takes no prompt, so the order's prompt is not sent.")
    if isinstance(lines, list):
        for i, line in enumerate(lines, 1):
            line = line if isinstance(line, dict) else {"text": str(line)}
            tk = next((s["key"] for s in widgets if _last(s["key"]) == f"text{i}"), "")
            if not tk:
                raise Problem(f"{cls} takes at most {i - 1} lines.")
            values[tk] = str(line.get("text") or "")
    by_key = {s["key"]: s for s in widgets}
    fields.pop("seed", None)  # each take's seed is set below, from the order's seed or its id
    asked = {}  # a draft runs at the node's smallest resolution, so the order's own is set aside here
    if quality == "draft":
        asked = {k: fields.pop(k) for k in list(fields) if _last(k) == "resolution" and fields[k] not in (None, "")}
    for name in list(fields):
        value = fields[name]
        targets = [s for s in widgets if s["key"] == name] or [s for s in widgets if _last(s["key"]) == name]
        if not targets:
            targets = [s for s in widgets if _last(s["key"]) in ALIASES.get(name, ())]
        if not targets:
            if name in KIT_NAMES:
                notes.append(f"{cls} has no input for {name}, so it is not used.")
                fields.pop(name)
                continue
            near = get_close_matches(name, [s["key"] for s in widgets] + [_last(s["key"]) for s in widgets], n=3)
            raise Problem(f"{cls} has no input {name!r}." + (f" Did you mean: {', '.join(near)}?" if near else
                          f" Its inputs: {_say([s['key'] for s in widgets], 30)}."))
        for s in targets:
            values[s["key"]] = _coerce(s, value, cls)
        fields.pop(name)
    _sizes(slots, values, size, image_node, cls, notes)
    if video_node:
        for s in widgets:  # the resolution from the order's quality; sound of its own only on sung and talking takes
            if s["key"] in values:
                continue
            if s["type"] == "COMBO" and _last(s["key"]) == "resolution":
                pick = _level(s.get("choices"), quality, frame)
                if pick is not None:
                    values[s["key"]] = pick
            elif s["type"] == "BOOLEAN" and _last(s["key"]) in SOUND_NAMES:
                values[s["key"]] = str(order.get("stage") or "") in SOUND_STAGES
    runs = next((values[s["key"]] for s in widgets if _last(s["key"]) == "resolution" and s["key"] in values), "")
    for value in asked.values():
        if not runs:
            notes.append(f"{cls} has no input for resolution, so it is not used.")
        elif str(value).strip().lower() != str(runs).lower():
            notes.append(f"A draft runs at {runs}, the smallest resolution {cls} offers, so the order's resolution "
                         f"{value} is not used.")
    drafting = "draft" in str(values.get("model") or "").lower()
    if drafting and DRAFT_OUT in (sch.get("output_name") or []):
        notes.append(f"This draft runs on {values['model']}" + (f" at {runs}" if runs else "") + f": its {DRAFT_OUT} "
                     "comes back with the take, and an order with that id in fields draft_task makes the final "
                     "from it.")
    shaped = [s for s in widgets if _last(s["key"]) in ("aspect_ratio", "ratio", "size_preset", "size", "width", "height",
                                                         "custom_width", "custom_height")]
    if (told or want) and not shaped:
        notes.append(f"{cls} has no input for the picture's shape, so "
                     f"{'width and height are' if want else 'aspect is'} not used.")
    for key, val in (DEFAULTS.get(tool_id) or {}).items():
        s = by_key.get(key)
        if s is not None and key not in values:
            try:
                values[key] = _coerce(s, val, cls)
            except Problem:
                pass
    for s in widgets:
        if s["key"] not in values and s["required"]:
            if s["type"] == "STRING" and _last(s["key"]).endswith("_id") and not _default(s):
                raise Problem(f"{cls} needs {s['key']} (in the order's fields).")
            values[s["key"]] = _default(s)
    # the takes: the node's own count, else one request per take
    cslot = next((s for s in widgets if _last(s["key"]) in COUNT_NAMES and s["type"] == "INT"), None)
    per = 1
    if cslot is not None:
        per = max(1, min(count, int((cslot.get("opts") or {}).get("max") or count)))
    requests_n = -(-count // per)
    take = _take(order)
    seed = _seed(order, dict(order.get("fields") or {})) + take
    seed_slots = [s for s in widgets if _last(s["key"]) in ("seed", "noise_seed") and s["type"] == "INT"]
    uploads: dict = {}
    for a in atts:
        a["upload"] = _upload_name(a)  # read each file once
        uploads.setdefault(a["upload"], {"att": a, "name": a["upload"], "value": f"{FOLDER}/{a['upload']}"})
    graphs = []
    oid = str(order.get("id") or "order")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", oid).strip("-") or "order"
    for k in range(requests_n):
        g = _Graph(f"{oid}:{take + k}")
        loaded: dict = {}

        def load(att):
            if id(att) not in loaded:
                lcls, lin = LOADERS[att["kind"]]
                lsch = schema(base, lcls)
                flag = att["kind"] + "_upload"
                lin = next((n for g_ in ("required", "optional") for n, r in ((lsch.get("input") or {}).get(g_) or {}).items()
                            if _spec(r)[1].get(flag)), lin)
                loaded[id(att)] = g.add(lcls, _node_inputs(lsch, {lin: f"{FOLDER}/{att['upload']}"}))
            return [loaded[id(att)], 0]

        inputs = dict(values)
        take_n = min(per, count - k * per)
        if cslot is not None:
            inputs[cslot["key"]] = _coerce(cslot, take_n, cls)
        for s in seed_slots:
            hi = int((s.get("opts") or {}).get("max") or 0x7FFFFFFF)
            inputs[s["key"]] = (seed + k) % (hi + 1)
        for s in slots:
            got = placed.get(s["key"])
            if got is None:
                if s["kind"] == "link" and s["type"] == VOICE_TYPE and s["required"]:
                    nth = re.search(r"(\d+)$", _last(s["key"]))
                    name = voice
                    if isinstance(lines, list) and nth and int(nth.group(1)) <= len(lines):
                        ln = lines[int(nth.group(1)) - 1]
                        name = (ln.get("voice") if isinstance(ln, dict) else None) or voice
                    vid = g.add(VOICE_NODE, _node_inputs(schema(base, VOICE_NODE), _voice(base, name)))
                    inputs[s["key"]] = [vid, 0]
                continue
            if s["kind"] == "list":
                for slot_name, att in got.items():
                    inputs[f"{s['key']}.{slot_name}"] = load(att)
            elif s["type"] == "MASK":  # white where the change goes: the red channel of the mask picture
                msch = schema(base, MASK_NODE)
                given = {"image": f"{FOLDER}/{got['upload']}", "channel": "red"}
                inputs[s["key"]] = [g.add(MASK_NODE, _node_inputs(msch, given)), 0]
            elif s["type"] in CHAINS:
                maker, own = CHAINS[s["type"]]
                msch = schema(base, maker)
                prev = None
                for i, att in enumerate(got):
                    frac = round(i / (len(got) - 1), 3) if len(got) > 1 else 0.0

                    def frac_choose(key, keys_, opts, req):
                        return next((x for x in keys_ if x.lower().startswith("fraction")), None)

                    given = {"image": load(att)}
                    if prev is not None:
                        given[own] = [prev, 0]
                    minputs = _node_inputs(msch, given, frac_choose)
                    for key_ in list(minputs):
                        if _last(key_) == "fraction":
                            minputs[key_] = frac
                    prev = g.add(maker, minputs)
                inputs[s["key"]] = [prev, 0]
            else:
                inputs[s["key"]] = load(got)
        main = g.add(cls, inputs, title=f"si01 node {tool_id or cls}")
        media_done = set()
        for i, typ in enumerate(outputs):
            if typ in SAVERS and typ not in media_done:
                media_done.add(typ)
                ssch = schema(base, SAVERS[typ])
                link_in = next((n for n, r in ((ssch.get("input") or {}).get("required") or {}).items()
                                if _spec(r)[0] == typ), typ.lower())
                g.add(SAVERS[typ], _node_inputs(ssch, {link_in: [main, i],
                                                       "filename_prefix": f"{FOLDER}/{safe}-{take + k + 1}"}),
                      title=f"si01 out {typ.lower()}")
        names = list(sch.get("output_name") or outputs)
        for i, typ in enumerate(outputs):
            if typ == "STRING":
                label = str(names[i] if i < len(names) else f"text{i}")
                if label == DRAFT_OUT and not drafting:
                    continue  # linked on any other model, the Seedance nodes refuse to run
                g.add("PreviewAny", {"source": [main, i]}, title=f"si01 {'info' if media_done else 'out'} {label}")
        graphs.append(g.nodes)
    return {"graphs": graphs, "uploads": list(uploads.values()), "paid": bool(sch.get("api_node", True)),
            "node": cls, "model": values.get("model", ""), "count": count, "requests": requests_n, "notes": notes,
            "values": values, "quality": quality}


# ------------------------------------------------------------------ your own workflow

def _plan_workflow(order: dict, folder: Path, base: str, fields: dict) -> dict:
    spec_file = Path(str(fields.pop("workflow")))
    spec_file = spec_file if spec_file.is_absolute() else folder / spec_file
    spec = read_json(spec_file)
    if not isinstance(spec, dict) or not spec.get("graph"):
        raise Problem(f"{spec_file} names no graph. Its shape: {{\"graph\": \"FILE\", \"inputs\": {{\"prompt\": \"6\", "
                      "\"image_1\": \"10\"}, \"outputs\": [\"15\"]}.")
    graph_file = Path(str(spec["graph"]))
    graph_file = graph_file if graph_file.is_absolute() else spec_file.parent / graph_file
    graph = read_json(graph_file)
    if isinstance(graph, dict) and "nodes" in graph and "links" in graph:
        raise Problem(f"{graph_file.name} is in the editor's format. Save it in the API format instead (in ComfyUI: "
                      "Workflow, Export (API)).")
    if not isinstance(graph, dict) or not all(isinstance(n, dict) and n.get("class_type") for n in graph.values()):
        raise Problem(f"{graph_file.name} is not a ComfyUI graph in the API format.")
    outs = [str(x) for x in spec.get("outputs") or []]
    if not outs:
        raise Problem(f"{spec_file.name} names no outputs: list the nodes that save the results.")
    roles = {str(k): str(v) for k, v in (spec.get("inputs") or {}).items()}
    for nid in outs + [v.split(".", 1)[0] for v in roles.values()]:
        if nid not in graph:
            raise Problem(f"{spec_file.name} names node {nid}, which {graph_file.name} does not have.")
    notes: list = []
    if "quality" not in roles and str(fields.get("quality") or "").strip().lower() in ("", "final"):
        fields.pop("quality", None)  # the default: the graph runs as it is; a draft is noted below
    paid = False
    for node in graph.values():
        paid = paid or bool(schema(base, node["class_type"]).get("api_node"))
    atts = _attachments(order, folder)
    count = _count(order)
    take = _take(order)
    seed = _seed(order, fields) + take
    fields.pop("seed", None)
    uploads: dict = {}

    def target(role, defaults):
        nid, _, inp = roles[role].partition(".")
        if not inp:
            have = set((graph[nid].get("inputs") or {}).keys())
            sch_in = schema(base, graph[nid]["class_type"]).get("input") or {}
            have |= {n for g in sch_in.values() if isinstance(g, dict) for n in g}
            inp = next((d for d in defaults if d in have), "")
            if not inp:
                raise Problem(f"{spec_file.name}: say which input of node {nid} takes {role}, as \"{nid}.INPUT\".")
        return nid, inp

    numbered = re.compile(r"^(image|audio|video)_(\d+)$")
    chosen: dict = {}  # role -> attachment
    for role in roles:
        if not numbered.match(role):
            att = next((a for a in atts if a["name"] == role), None)
            if att is not None:
                chosen[role] = att
    rest: dict = {}
    for a in atts:
        if all(a is not b for b in chosen.values()):
            rest.setdefault(a["kind"], []).append(a)
    for role in roles:
        m = numbered.match(role)
        if m:
            group = rest.get(m.group(1), [])
            if int(m.group(2)) > len(group):
                raise Problem(f"{spec_file.name} takes {role}, but the order attaches {len(group)} {m.group(1)} "
                              "file(s) for it.")
            chosen[role] = group[int(m.group(2)) - 1]
    sets = []  # (node id, input, value) for every take; the seed is set per take
    for role in roles:
        att = chosen.get(role)
        if att is not None:
            nid, inp = target(role, (LOADERS[att["kind"]][1], "image", "audio", "file", "video"))
            name = _upload_name(att)
            uploads.setdefault(name, {"att": att, "name": name, "value": f"{FOLDER}/{name}"})
            sets.append((nid, inp, f"{FOLDER}/{name}"))
        elif role == "prompt":
            nid, inp = target(role, ("text", "prompt", "model.prompt", "value", "string"))
            sets.append((nid, inp, str(order.get("prompt") or "")))
        elif role == "seed":
            continue
        elif role in fields:
            nid, inp = target(role, ())
            sets.append((nid, inp, fields.pop(role)))
        elif not numbered.match(role):
            notes.append(f"The order sets no {role}, so the graph keeps its own value.")
    unused = [a["file"] for a in atts if all(a is not b for b in chosen.values())]
    if unused:
        raise Problem(f"{spec_file.name} has no role for " + ", ".join(unused) + ". Name a load node for each file "
                      "(image_1, audio_1, video_1 ...).")
    for name in list(fields):
        if name in KIT_NAMES:
            notes.append(f"Your workflow names no input for {name}, so it is not used.")
            continue
        raise Problem(f"{spec_file.name} has no role {name!r} for the order's field of that name.")
    graphs = []
    oid = str(order.get("id") or "order")
    for k in range(count):
        tag = _Graph(f"{oid}:{take + k}").tag  # new ids per order and take: a partner node's id is in its cache key
        mapping = {nid: f"{tag}{nid}" for nid in graph}
        g = {}
        for nid, node in json.loads(json.dumps(graph)).items():
            for key, val in (node.get("inputs") or {}).items():
                if isinstance(val, list) and len(val) == 2 and isinstance(val[0], str) and val[0] in mapping:
                    node["inputs"][key] = [mapping[val[0]], val[1]]
            g[mapping[nid]] = node
        for nid, inp, val in sets:
            g[mapping[nid]].setdefault("inputs", {})[inp] = val
        if "seed" in roles:
            nid, inp = target("seed", ("seed", "noise_seed"))
            g[mapping[nid]].setdefault("inputs", {})[inp] = seed + k
        for nid in outs:
            meta = dict(g[mapping[nid]].get("_meta") or {})
            meta["title"] = "si01 out " + str(meta.get("title") or g[mapping[nid]]["class_type"])
            g[mapping[nid]]["_meta"] = meta
        graphs.append(g)
    return {"graphs": graphs, "uploads": list(uploads.values()), "paid": paid, "node": f"workflow {graph_file.name}",
            "model": "", "count": count, "requests": count, "notes": notes, "values": {},
            "quality": "your workflow's own settings"}


# ------------------------------------------------------------------ the three calls

def _prompt_id(order: dict, k: int, graph: dict) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{order.get('id')}|{_take(order)}|{k}|{sha256_data(graph)}"))


def _where(pid: str, bases: list) -> str:
    """The server that already holds this prompt (queued, running or finished), or ""."""
    for base in bases:
        try:
            q = _get(base, "/queue", tries=1, timeout=10.0)
            items = (q.get("queue_running") or []) + (q.get("queue_pending") or [])
            if any(isinstance(it, list) and len(it) > 1 and it[1] == pid for it in items):
                return base
            if pid in _get(base, "/history/" + pid, tries=1, timeout=10.0):
                return base
        except Problem:
            continue
    return ""


def preview(order: dict, folder) -> dict:
    """The request that would be sent, the key masked; nothing is uploaded or sent. It reads the server's node list."""
    secret = keys.get(KEY)
    out = {"route": "comfyui", "order": order.get("id"), "tool": order.get("tool")}
    try:
        addresses = servers()
        out["servers"] = addresses
        loads = _loads(addresses)
        base = min(loads, key=loads.get)
        plan = _plan(order, Path(folder), base)
    except Problem as exc:
        out["error"] = _clean(str(exc), secret)
        return out
    out.update({
        "server": base, "node": plan["node"], "model": plan["model"], "quality": plan["quality"],
        "takes": plan["count"], "requests": plan["requests"], "paid": plan["paid"],
        "uploads": [{"file": u["att"]["file"], "as": u["value"]} for u in plan["uploads"]],
        "post": {"url": base + "/prompt", "prompt": plan["graphs"][0], "client_id": CLIENT_ID,
                 "extra_data": {"api_key_comfy_org": "****" if secret else
                                ("(missing: si01.py key set COMFY_API_KEY)" if plan["paid"] else "(not needed)")}},
        "notes": plan["notes"],
    })
    return json.loads(mask(json.dumps(out), secret))


def send(order: dict, folder) -> dict:
    """Upload the files and post the graph(s). Returns {"id": "PROMPT_ID@ADDRESS ...", "status": "sent"} at once."""
    addresses = servers()
    loads = _loads(addresses)
    base0 = min(loads, key=loads.get)
    plan = _plan(order, Path(folder), base0)
    secret = keys.need(KEY, "Partner nodes on your ComfyUI") if plan["paid"] else keys.get(KEY)
    ids, used = [], []
    uploaded: dict = {}
    for k, graph in enumerate(plan["graphs"]):
        pid = _prompt_id(order, k, graph)
        held = _where(pid, list(loads))
        if held:
            ids.append(f"{pid}@{held}")
            continue
        base = min(loads, key=loads.get)
        loads[base] += 1
        if base not in uploaded:
            uploaded[base] = _upload(base, plan["uploads"], secret)
        names = uploaded[base]
        for node in graph.values():
            for key, val in (node.get("inputs") or {}).items():
                if isinstance(val, str) and val in names:
                    node["inputs"][key] = names[val]
        body = {"prompt": graph, "prompt_id": pid, "client_id": CLIENT_ID}
        if secret:
            body["extra_data"] = {"api_key_comfy_org": secret}
        try:
            status, _, raw = request("POST", base + "/prompt", body=body, timeout=120.0, tries=1, secret=secret)
        except Problem as exc:
            if _where(pid, [base]):  # it got there before the answer was lost: it is out, never send it again
                ids.append(f"{pid}@{base}")
                used.append(base)
                continue
            raise Problem(_clean(f"Your ComfyUI at {base} refused order {order.get('id')}: {exc}", secret))
        try:
            got = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            raise Problem(f"{base}/prompt did not answer with JSON ({status}).")
        ids.append(f"{got.get('prompt_id') or pid}@{base}")
        used.append(base)
    return {"id": " ".join(ids), "status": "sent", "servers": sorted(set(used)), "notes": plan["notes"]}


def _parse(req) -> list:
    text = req.get("id") if isinstance(req, dict) else str(req or "")
    out = []
    for part in str(text or "").split():
        pid, _, base = part.partition("@")
        if not base:
            base = (req.get("server") if isinstance(req, dict) else "") or servers()[0]
        out.append((pid, base.rstrip("/")))
    if not out:
        raise Problem("This request has no id, so there is nothing to ask the server about.")
    return out


def _error(status: dict, secret) -> str:
    for event, data in status.get("messages") or []:
        if event == "execution_error" and isinstance(data, dict):
            msg = str(data.get("exception_message") or "").strip()
            return _clean(f"{data.get('node_type') or 'a node'} failed: {msg}"[:900], secret)
        if event == "execution_interrupted":
            return "It was stopped on the server before it finished."
    return "It ended with an error the server did not describe."


def _download(base: str, entry: dict, secret) -> bytes:
    q = urllib.parse.urlencode({"filename": entry["filename"], "subfolder": entry.get("subfolder") or "",
                                "type": entry.get("type") or "output"})
    status, _, raw = request("GET", f"{base}/view?{q}", timeout=600.0, tries=3, secret=secret)
    if not raw:
        raise Problem(f"{base} sent {entry['filename']} back empty.")
    return raw


def _collect(base: str, entry: dict, secret) -> tuple:
    graph = {}
    prompt = entry.get("prompt") or []
    if isinstance(prompt, list) and len(prompt) > 2 and isinstance(prompt[2], dict):
        graph = prompt[2]
    outs = entry.get("outputs") or {}
    ids = [n for n in graph if n in outs] + [n for n in outs if n not in graph]
    title = {n: str(((graph.get(n) or {}).get("_meta") or {}).get("title") or "") for n in ids}
    marked = [n for n in ids if title[n].startswith("si01 ")]
    files, info = [], {}
    for n in marked or ids:
        o = outs.get(n) or {}
        if title[n].startswith("si01 info"):
            text = o.get("text") or []
            info[title[n][len("si01 info "):] or n] = text[0] if len(text) == 1 else text
            continue
        for key in ("images", "videos", "gifs", "audio", "files", "3d"):
            for e in o.get(key) or []:
                if isinstance(e, dict) and e.get("filename") and (marked or e.get("type", "output") == "output"):
                    files.append({"data": _download(base, e, secret), "ext": Path(e["filename"]).suffix.lower() or ".bin",
                                  "name": e["filename"], "node": n})
        for text in o.get("text") or []:
            label = title[n][len("si01 out "):] if title[n].startswith("si01 out ") else ""
            files.append({"data": str(text).encode("utf-8"), "ext": ".json" if "json" in label else ".txt",
                          "name": label or n, "node": n})
    return files, info


def poll(order: dict, req, folder) -> dict:
    """Ask once how a request is doing. When every part has finished, download what it made at once."""
    secret = keys.get(KEY)
    states, files, info, errors = [], [], {}, []
    parts = _parse(req)
    for pid, base in parts:
        q = _get(base, "/queue")
        if any(isinstance(it, list) and len(it) > 1 and it[1] == pid for it in q.get("queue_running") or []):
            states.append("running")
            continue
        if any(isinstance(it, list) and len(it) > 1 and it[1] == pid for it in q.get("queue_pending") or []):
            states.append("sent")
            continue
        entry = _get(base, "/history/" + pid).get(pid)
        if not entry:
            states.append("failed")
            errors.append(f"Your ComfyUI at {base} no longer knows request {pid} (it may have restarted). Anything "
                          f"it finished is in that server's output/{FOLDER} folder under the order's id.")
            continue
        st = entry.get("status") or {}
        if st.get("status_str") == "error" or (st and st.get("completed") is False):
            states.append("failed")
            errors.append(_error(st, secret))
            continue
        got, extra = _collect(base, entry, secret)
        for f in got if extra else []:  # each take carries its own (a Seedance draft's draft_task_id), so make
            f["meta"] = {**(f.get("meta") or {}), **extra}  # writes it into that take's own record
        for k, v in extra.items():  # several takes in one request: every take's, in the order their files come
            if k in info and info[k] != v:
                info[k] = (info[k] if isinstance(info[k], list) else [info[k]]) + [v]
            else:
                info[k] = v
        if got:
            files += got
            states.append("done")
        else:
            states.append("failed")
            errors.append("It finished but saved nothing.")
    if "running" in states or "sent" in states:
        return {"status": "running" if "running" in states else "sent", "outputs": [], "error": ""}
    out = {"status": "done" if files else "failed", "outputs": files, "error": " ".join(errors)}
    if errors and files:
        out["error"] = f"{len(errors)} of {len(parts)} requests failed: " + " ".join(errors)
    if info:
        out["info"] = info
    return out
