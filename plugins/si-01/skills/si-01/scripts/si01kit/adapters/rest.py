"""Connectors for the one-key services, written from each provider's own docs (read 2026-11-27), not run for real.

Routes: fal (queue), Replicate (predictions), OpenRouter (images; videos), OpenAI (images), Google AI Studio
(Gemini images; Omni video), xAI (Grok Imagine images; video), BytePlus ModelArk (Seedream; Seedance) and MiniMax
(H3 video; lip sync by reference audio). TESTED is empty: none of these has run with a real key, so every request
here follows the docs and nothing else. preview() shows the exact request with the key masked; an order can add
or replace any provider field through fields.input (a dict merged into the body as the provider names it).

    send(order, folder)        one request; returns {"id": "...", "status": "sent"}, or "done" with the outputs
                               when the service answered within the call
    poll(order, req, folder)   one look; returns {"status": "sent|running|done|failed", "outputs": [...], "error": ""}
    preview(order, folder)     the request that would be sent, keys masked, data shortened

Synchronous services (OpenAI, OpenRouter images, Seedream on BytePlus, Grok images, Gemini) answer within the call;
send() keeps the answer in orders/landed/ beside the orders and poll() hands it back. Queued services (fal,
Replicate, OpenRouter videos, xAI videos, Seedance on BytePlus, MiniMax) return an id at once and poll() asks once.
Results that need the key to download (Replicate, OpenRouter videos, Gemini files) are downloaded inside poll() and
handed back as data, so the key never travels further than the request header.

Files go in as data URIs, because no provider here documents a plain upload a standard-library script can use
before the call (BytePlus takes a video only by public URL). fal says data URIs suit files of a few KB and Replicate
says data URLs up to 256 KB, so large files are sent with a note; an attachment that carries "url" (a public address)
is sent by that address instead.

The shared helpers at the end (attachments, land, landed, shorten, model_of) are used by the ElevenLabs connector too.
"""

from __future__ import annotations

import base64
import json
import math
import re
import uuid
from pathlib import Path

from .. import keys
from ..out import Problem, now, read_json, write_json
from . import Unanswered, request

KEY = None  # one module, many keys: KEYS names the key of each route
KEYS = {"fal": "FAL_KEY", "replicate": "REPLICATE_API_TOKEN", "openrouter": "OPENROUTER_API_KEY",
        "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "xai": "XAI_API_KEY", "byteplus": "ARK_API_KEY",
        "minimax": "MINIMAX_API_KEY"}
NAMES = {"fal": "fal", "replicate": "Replicate", "openrouter": "OpenRouter", "openai": "OpenAI",
         "gemini": "Google AI Studio", "xai": "xAI", "byteplus": "BytePlus ModelArk", "minimax": "MiniMax"}
TESTED: list = []  # route ids run for real: none yet
DOCS = {
    "fal": ["https://fal.ai/docs/model-endpoints/queue", "https://fal.ai/docs/documentation/model-apis/fal-cdn",
            "https://fal.ai/models/{model}/llms.txt"],
    "replicate": ["https://replicate.com/docs/reference/http", "https://replicate.com/{model}/llms.txt"],
    "openrouter": ["https://openrouter.ai/docs/guides/overview/multimodal/image-generation",
                   "https://openrouter.ai/docs/guides/overview/multimodal/video-generation.md"],
    "openai": ["https://developers.openai.com/api/docs/guides/image-generation",
               "https://developers.openai.com/api/reference/resources/images/methods/edit"],
    "gemini": ["https://aistudio.google.com/docs/image-generation", "https://aistudio.google.com/docs/omni.md.txt"],
    "xai": ["https://docs.x.ai/developers/model-capabilities/images/generation",
            "https://docs.x.ai/developers/model-capabilities/images/editing",
            "https://docs.x.ai/developers/model-capabilities/video/generation",
            "https://docs.x.ai/developers/model-capabilities/video/reference-to-video"],
    "byteplus": ["https://docs.byteplus.com/docs/en/modelark/base-url-and-authentication.md",
                 "https://docs.byteplus.com/docs/en/modelark/image-generation-api.md",
                 "https://docs.byteplus.com/docs/en/modelark/create-video-generation-task-api.md",
                 "https://docs.byteplus.com/docs/en/modelark/get-video-generation-task-api.md"],
    "minimax": ["https://platform.minimax.io/docs/api-reference/video-generation-v2-create.md",
                "https://platform.minimax.io/docs/api-reference/video-generation-v2-query.md",
                "https://platform.minimax.io/docs/guides/video-generation.md"],
}

FAL_QUEUE = "https://queue.fal.run"
REPLICATE = "https://api.replicate.com/v1"
OPENROUTER = "https://openrouter.ai/api/v1"
OPENAI = "https://api.openai.com/v1"
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_REVISION = "2026-05-20"  # the Api-Revision header in the image-generation examples
XAI = "https://api.x.ai/v1"
ARK = "https://ark.ap-southeast.bytepluses.com/api/v3"
MINIMAX = "https://api.minimax.io"

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
AUDIO_EXT = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus")
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
        ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".flac": "audio/flac",
        ".ogg": "audio/ogg", ".opus": "audio/opus", ".mp4": "video/mp4", ".mov": "video/quicktime",
        ".webm": "video/webm", ".mkv": "video/x-matroska", ".json": "application/json"}
EXT = {v: k for k, v in MIME.items() if k not in (".jpeg",)} | {"image/jpg": ".jpg", "audio/mp3": ".mp3",
                                                                 "audio/x-wav": ".wav", "audio/wave": ".wav"}
LANDED = "orders/landed"
NO_MIX = ("byteplus", "minimax", "replicate", "openrouter")  # first or last frames exclude reference images there
IMAGE_STAGES = ("sheet", "still")
VIDEO_STAGES = ("take", "sung", "talk")
DATA_URI_WARN = {"fal": 100_000, "replicate": 256_000}  # bytes: fal "a few KB", Replicate "<= 256kb"
# the most one inline file may be, checked on its base64 length: OpenAI's data URL maxLength (characters); BytePlus
# and MiniMax take up to 30 MB a file (and 64 MB a request)
DATA_URI_MAX = {"openai": 20_971_520, "byteplus": 30_000_000, "minimax": 30_000_000}


# ------------------------------------------------------------------ shared helpers (also used by elevenlabs.py)

def header(hdrs: dict, name: str) -> str:
    """A response header, whatever case the server used."""
    low = name.lower()
    for k, v in (hdrs or {}).items():
        if str(k).lower() == low:
            return str(v)
    return ""


def film_data(folder) -> dict:
    p = Path(folder) / "film.json"
    if not p.exists():
        return {}
    try:
        return read_json(p)
    except Problem:
        return {}


def file_kind(name: str) -> str:
    ext = Path(str(name).split("?")[0]).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in VIDEO_EXT:
        return "video"
    return "other"


def mime(path) -> str:
    return MIME.get(Path(str(path)).suffix.lower(), "application/octet-stream")


def data_uri(path, style: str = "") -> str:
    """A data URI with a plain type: BytePlus and MiniMax ask for data:audio/<format>, so mp3 is audio/mp3 there."""
    p = Path(path)
    kind = mime(p)
    if style == "format" and kind == "audio/mpeg":
        kind = "audio/mp3"
    return f"data:{kind};base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def _role(a: dict, kind: str) -> str:
    role = str(a.get("role") or "").strip().lower().replace("-", "_").replace(" ", "_")
    if role in ("first_frame", "last_frame", "reference", "reference_image", "reference_audio", "reference_video",
                "mask"):
        return {"reference_image": "reference", "reference_audio": "reference", "reference_video": "reference"}.get(role, role)
    name = str(a.get("name") or "").lower()
    if kind == "image" and "mask" in name:
        return "mask"
    if kind == "image":
        if "last" in name or "end" in name.split():
            return "last_frame"
        if any(w in name for w in ("first", "start", "still", "frame")):
            return "first_frame"
    return "reference"


def attachments(order: dict, folder) -> list:
    """The order's files: name, local path or public url, kind (image, audio, video), role (first_frame, last_frame,
    reference) and size. A missing local file is a Problem the person can act on."""
    out = []
    for a in order.get("attach") or []:
        if isinstance(a, str):
            a = {"name": Path(a).stem, "file": a}
        url = str(a.get("url") or "").strip()
        path = None
        if not url.startswith(("http://", "https://")):
            url = ""
            rel = str(a.get("file") or "").strip()
            if not rel:
                continue
            path = Path(rel) if Path(rel).is_absolute() else Path(folder) / rel
            if not path.is_file():
                raise Problem(f"The order {order.get('id', '')} attaches {rel}, which is not in the film. Make or pick it "
                              "first, or take it out of the order.")
        kind = file_kind(path.name if path else url)
        out.append({"name": a.get("name") or (path.stem if path else url), "path": path, "url": url, "kind": kind,
                    "role": _role(a, kind), "bytes": path.stat().st_size if path else 0})
    return out


def as_input(att: dict, route: str, notes: list, style: str = "") -> str:
    """One attachment as the provider takes it: its public url, else a data URI (with a note when it is large)."""
    if att["url"]:
        return att["url"]
    size = att["bytes"]
    cap = DATA_URI_MAX.get(route)
    if cap and size * 4 / 3 > cap:
        raise Problem(f"{att['path'].name} is {size / 1e6:.1f} MB, more than {NAMES.get(route, route)} takes inline. Give "
                      "the order a public address for it (\"url\" in its attach entry).")
    warn = DATA_URI_WARN.get(route)
    if warn and size > warn:
        notes.append(f"{att['path'].name} ({size / 1e6:.1f} MB) goes inline as a data URI; {NAMES[route]}'s docs advise "
                     f"{'files of a few KB' if route == 'fal' else 'data URLs up to 256 KB'} that way. If it is refused, "
                     "give the attach entry a public \"url\".")
    return data_uri(att["path"], style)


def shorten(obj):
    """A copy for previews and reports: data URIs and long base64 replaced by their type and size."""
    if isinstance(obj, dict):
        return {k: shorten(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [shorten(v) for v in obj]
    if isinstance(obj, str) and obj.startswith("data:") and ";base64," in obj[:80]:
        head, b64 = obj.split(",", 1)
        return f"<{head[5:].split(';')[0]}, {len(b64) * 3 // 4 / 1e6:.2f} MB inline>"
    if isinstance(obj, (bytes, bytearray)):
        return f"<{len(obj)} bytes>"
    if isinstance(obj, str) and len(obj) > 200 and re.fullmatch(r"[A-Za-z0-9+/=]+", obj[:2000]):
        return f"<{len(obj) * 3 // 4 / 1e6:.2f} MB of inline data>"
    return obj


def model_of(order: dict, route: str) -> str:
    """The provider's model id: the order's own, else the tool's for this route (and mode) in tools.json."""
    f = order.get("fields") or {}
    for v in (order.get("model"), f.get("model_id")):
        if isinstance(v, str) and v.strip():
            return v.strip()
    mode = str(order.get("mode") or f.get("mode") or "")
    try:
        from .. import tools
        t = tools.tool(order.get("tool") or "")
    except Problem:
        return ""
    return ((t.get("modes") or {}).get(mode) or {}).get(route) or (t.get("routes") or {}).get(route, "")


def _safe(text) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", str(text)).strip("-")[:100] or "x"


def _stem(order: dict, rid: str) -> str:
    return f"{_safe(order.get('id') or 'order')}--{_safe(rid)}"


def land(folder, order: dict, rid: str, outputs: list, meta: dict | None = None) -> list:
    """Keep what a synchronous call returned, at once: orders/landed/ORDER--REQUEST-N.ext and ORDER--REQUEST.json
    (the facts, never a key). poll() reads them back. Returns the files written."""
    d = Path(folder) / LANDED
    d.mkdir(parents=True, exist_ok=True)
    stem = _stem(order, rid)
    rows, files = [], []
    for n, o in enumerate(outputs, 1):
        row = {k: v for k, v in o.items() if k != "data"}
        if o.get("data") is not None:
            p = d / f"{stem}-{n}{o.get('ext') or '.bin'}"
            p.write_bytes(o["data"])
            row["file"] = p.name
            files.append(p)
        rows.append(row)
    write_json(d / f"{stem}.json", {"order": order.get("id", ""), "request": rid, "at": now(), "outputs": rows,
                                    "meta": meta or {}})
    return files


def landed(folder, order: dict, rid: str) -> dict | None:
    """What land() kept for this request: {"outputs": [...], "meta": {...}}, or None."""
    d = Path(folder) / LANDED
    p = d / f"{_stem(order, rid)}.json"
    if not p.exists():
        return None
    info = read_json(p)
    outs = []
    for row in info.get("outputs") or []:
        o = {k: v for k, v in row.items() if k != "file"}
        if row.get("file"):
            fp = d / row["file"]
            if not fp.exists():
                continue
            o["data"] = fp.read_bytes()
            o["kept"] = row["file"]  # the landed file's name, so facts measured on it stay with it
        outs.append(o)
    return {"outputs": outs, "meta": info.get("meta") or {}, "file": p}


def amend(folder, order: dict, rid: str, meta: dict) -> None:
    """Add facts to a landed request's JSON."""
    p = Path(folder) / LANDED / f"{_stem(order, rid)}.json"
    if p.exists():
        info = read_json(p)
        info.setdefault("meta", {}).update(meta)
        write_json(p, info)


def _json(raw: bytes, what: str) -> dict:
    try:
        data = json.loads(raw or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise Problem(f"{what} answered with something that is not JSON.")
    return data if isinstance(data, dict) else {"data": data}


def _b64(text: str) -> bytes:
    try:
        return base64.b64decode(text)
    except (ValueError, TypeError):
        raise Problem("The answer held media that is not valid base64.")


def _ext_of(content_type: str, fallback: str) -> str:
    return EXT.get((content_type or "").split(";")[0].strip().lower(), fallback)


# ------------------------------------------------------------------ what an order asks for

def _number(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _kind(order: dict) -> str:
    """image or video, from the tool's kind, else the stage."""
    try:
        from .. import tools
        k = tools.tool(order.get("tool") or "").get("kind", "")
    except Problem:
        k = ""
    if k in ("image", "video", "lipsync"):
        return "video" if k == "lipsync" else k
    stage = order.get("stage", "")
    if stage in IMAGE_STAGES:
        return "image"
    if stage in VIDEO_STAGES:
        return "video"
    if stage == "edit":
        return "video" if any(file_kind(a.get("file") or a.get("url") or "") == "video" for a in order.get("attach") or []
                              if isinstance(a, dict)) else "image"
    raise Problem(f"The order {order.get('id', '')} is a {stage or 'blank'} order, and the kit sends only stills and "
                  f"takes through {order.get('route') or 'this route'}. Write it again on a route that makes it: "
                  f"si01.py order {stage or 'STAGE'} --tool ID --route ROUTE (si01.py have lists what you can use).")


def gather(order: dict, folder, route: str) -> dict:
    """Everything a builder needs, read once from the order and the film."""
    f = order.get("fields") or {}
    data = film_data(folder)
    frame = data.get("frame") or {}
    atts = attachments(order, folder)
    form = str(order.get("form") or f.get("model") or "").lower()  # the builder form the prompt was written in
    spec = {"route": route, "id": order.get("id", ""), "stage": order.get("stage", ""), "kind": _kind(order),
            "model": model_of(order, route), "prompt": str(order.get("prompt") or "").strip(), "fields": f,
            "aspect": str(f.get("aspect") or f.get("aspect_ratio") or frame.get("aspect") or "16:9"),
            "duration": _number(f.get("duration")), "resolution": str(f.get("resolution") or "").strip(),
            "seed": f.get("seed"), "extra": f.get("input") if isinstance(f.get("input"), dict) else {},
            "first": [], "last": [], "refs": [], "audio": [], "video": [], "mask": [], "notes": []}
    for a in atts:
        if a["kind"] == "image":
            role = a["role"]
            if form in ("reference", "h3-reference", "follows-vocal") and role == "first_frame":
                role = "reference"
            if role == "mask":
                spec["mask"].append(a)
                continue
            spec["first" if role == "first_frame" else "last" if role == "last_frame" else "refs"].append(a)
        elif a["kind"] in ("audio", "video"):
            spec[a["kind"]].append(a)
    if spec["kind"] == "video" and (spec["audio"] or spec["video"]) and (spec["first"] or spec["last"]):
        spec["refs"] = spec["first"] + spec["last"] + spec["refs"]
        spec["first"], spec["last"] = [], []
        spec["notes"].append("A first or last frame cannot be mixed with reference audio or video, so the still goes "
                             "in as a reference image.")
    elif spec["kind"] == "video" and (spec["first"] or spec["last"]) and spec["refs"] and route in NO_MIX:
        spec["notes"].append(f"{NAMES[route]} cannot mix a first or last frame with reference images, so the take "
                             f"starts on the still and {len(spec['refs'])} reference image(s) were left out; the still "
                             "carries her look.")
        spec["refs"] = []
    if spec["mask"] and not (route == "openai" or (route == "fal" and "gpt-image" in spec["model"])):
        spec["notes"].append(f"{NAMES[route]} takes no mask here, so the mask was left out: say the change in words.")
        spec["mask"] = []
    if not spec["model"]:
        raise Problem(f"The order {spec['id']} names no {NAMES.get(route, route)} model and its tool has none for this "
                      "route. Add \"model\" to the order (the provider's model id).")
    if not spec["prompt"] and not (spec["first"] or spec["refs"] or spec["audio"]):
        raise Problem(f"The order {spec['id']} has no prompt. Write it with: si01.py order {spec['stage']}")
    if spec["stage"] in ("sung", "talk") and not spec["audio"]:
        raise Problem(f"The order {spec['id']} is a {spec['stage']} shot with no audio attached. Cut it first: "
                      f"si01.py slice {order.get('shot') or 'SHOT'}")
    return spec


def _int_seconds(spec: dict, lo: int, hi: int, default: int | None = None) -> int | None:
    d = spec["duration"]
    if d is None:
        return default
    return int(max(lo, min(hi, math.ceil(d - 1e-6))))


def _sound(spec: dict) -> bool:
    """Whether a take is asked for with its own sound: on for sung and talking shots (the copied voice is the
    soundtrack), off for moving shots unless the order says so (the film's sound is the song)."""
    v = spec["fields"].get("generate_audio")
    if isinstance(v, bool):
        return v
    return spec["stage"] in ("sung", "talk")


def _audio_lengths(spec: dict, lo: float, hi: float, total: float, who: str) -> None:
    """Each audio file's length within [lo, hi] seconds and all of them within total, as the service's docs say."""
    from .. import media
    seconds = []
    for a in spec["audio"]:
        if not a["path"]:
            continue
        try:
            s = float(media.info(a["path"])["duration"])
        except Problem:
            continue
        if not lo <= s <= hi:
            raise Problem(f"{who} takes audio of {lo:g} to {hi:g} s; {a['path'].name} runs {s:.2f} s. Cut the slice "
                          "again to fit.")
        seconds.append(s)
    if sum(seconds) > total:
        raise Problem(f"{who} takes at most {total:g} s of audio in all; this order has {sum(seconds):.2f} s.")


def _no_audio_here(spec: dict, why: str) -> None:
    if spec["audio"] and spec["stage"] in ("sung", "talk"):
        raise Problem(f"{why} so it cannot make a {spec['stage']} shot from your audio. Use MiniMax H3 (route minimax), "
                      "Seedance 2.5 (route byteplus) or H3 Max Lip Sync (route fal) for it.")


def _ratio(aspect: str) -> float:
    try:
        w, h = (float(x) for x in aspect.split(":"))
        return w / h if w > 0 and h > 0 else 16 / 9
    except ValueError:
        return 16 / 9


def _wh(aspect: str, pixels: float, step: int, lo: float = 0.0, hi: float = 1e12) -> tuple:
    """Width and height in multiples of step, near the pixel count, within [lo, hi] pixels."""
    r = _ratio(aspect)
    h = math.sqrt(pixels / r)
    w = h * r
    w, h = int(round(w / step)) * step, int(round(h / step)) * step
    while w * h > hi:
        w, h = w - step, int(round((w - step) / r / step)) * step
    while w * h < lo:
        w, h = w + step, int(round((w + step) / r / step)) * step
    return w, h


# ------------------------------------------------------------------ builders: one per route

def _req(method: str, url: str, body, mode: str, **more) -> dict:
    """mode sync: the answer comes back within the call (up to 10 minutes); queue: an id comes back at once (the
    longer wait is for a large body of inline files)."""
    return {"method": method, "url": url, "body": body, "mode": mode, "timeout": 600.0 if mode == "sync" else 300.0,
            "headers": {}, "notes": [], **more}


def synchronous(route: str, kind: str) -> bool:
    return route in ("openai", "gemini") or (route in ("openrouter", "xai", "byteplus") and kind == "image")


FAL_IDS = {  # ids in tools.json that are not fal endpoints, from fal's model list (api.fal.ai/v1/models, 2026-11-27):
    # (text to image, with reference images)
    "openai/gpt-image-2.5/flare": ("openai/gpt-image-2.5/flare/text-to-image", "openai/gpt-image-2.5/flare/edit"),
    "xai/grok-imagine-image/quality": ("xai/grok-imagine-image/quality/text-to-image",
                                       "xai/grok-imagine-image/quality/edit"),
    "google/nano-banana-pro": ("fal-ai/nano-banana-pro", "fal-ai/nano-banana-pro/edit"),
    "google/nano-banana-2.1": ("google/nano-banana-2.1", "google/nano-banana-2.1/edit"),
    "recraft/v4.1/flash/v2": ("recraft/v4.1/flash/v2/text-to-image", ""),
}
FAL_FIELDS = (  # model id prefix -> the input names its fal page lists (read 2026-11-27)
    ("minimax/h3-max/lip-sync", {"image": "image_url", "audio": "audio_url", "resolution": "resolution"}),
    ("bytedance/seedance", {"refs": "image_urls", "video": "video_urls", "audio": "audio_urls", "aspect": "aspect_ratio",
                            "duration": ("duration", "str"), "resolution": "resolution", "sound": "generate_audio"}),
    ("kling/v4", {"first": "start_image_url", "last": "end_image_url", "refs": "image_urls", "video": "video_urls",
                  "aspect": "aspect_ratio", "duration": ("duration", "int"), "resolution": "resolution"}),
    ("alibaba/wan-3.0", {"refs": "reference_image_urls", "video": "reference_video_urls",
                         "audio": "reference_audio_urls", "aspect": "aspect_ratio", "duration": ("duration", "int"),
                         "resolution": "resolution", "sound": "audio"}),
    ("bytedance/seedream", {"refs": "image_urls", "size": "image_size"}),
    ("openai/gpt-image", {"refs": "image_urls", "size": "image_size"}),
    ("ideogram/", {"image": "image_url", "more": "reference_image_urls"}),
    ("recraft/", {}),
    ("google/nano-banana", {"refs": "image_urls", "aspect": "aspect_ratio", "resolution": "resolution"}),
    ("fal-ai/nano-banana", {"refs": "image_urls", "aspect": "aspect_ratio", "resolution": "resolution"}),
    ("xai/grok-imagine-image", {"refs": "image_urls", "aspect": "aspect_ratio", "resolution": "resolution"}),
    ("blackforestlabs/flux-3", {"refs": "image_urls", "aspect": "aspect_ratio", "resolution": "resolution"}),
    ("", {"refs": "image_urls", "aspect": "aspect_ratio"}),  # any other model: fal's common names, unverified
)


def _fal(spec: dict) -> dict:
    model = spec["model"]
    notes = spec["notes"]
    images = spec["first"] + spec["last"] + spec["refs"]
    if model in FAL_IDS:
        plain, edit = FAL_IDS[model]
        model = edit if images and edit else plain
        if model != spec["model"]:
            notes.append(f"fal lists no endpoint {spec['model']} for this; the order goes to {model}.")
    names = next(v for k, v in FAL_FIELDS if model.startswith(k))
    body = {}
    if spec["prompt"] and "lip-sync" not in model:
        body["prompt"] = spec["prompt"]
    if "image" in names:  # one image as the subject (lip sync, Ideogram edit)
        pick = (spec["first"] or spec["refs"] or spec["last"])[:1]
        if pick:
            body[names["image"]] = as_input(pick[0], "fal", notes)
        rest_ = [a for a in images if a not in pick]
        if rest_ and "more" in names:
            body[names["more"]] = [as_input(a, "fal", notes) for a in rest_]
    else:
        if "first" in names and spec["first"]:
            body[names["first"]] = as_input(spec["first"][0], "fal", notes)
        if "last" in names and spec["last"]:
            body[names["last"]] = as_input(spec["last"][0], "fal", notes)
        refs = spec["refs"] if "first" in names else images
        if refs and "refs" in names:
            body[names["refs"]] = [as_input(a, "fal", notes) for a in refs]
    if "audio" in names and spec["audio"]:
        body[names["audio"]] = (as_input(spec["audio"][0], "fal", notes) if names["audio"] == "audio_url"
                                else [as_input(a, "fal", notes) for a in spec["audio"]])
    if "video" in names and spec["video"]:
        body[names["video"]] = [as_input(a, "fal", notes) for a in spec["video"]]
    if spec["mask"] and "gpt-image" in model:
        body["mask_url"] = as_input(spec["mask"][0], "fal", notes)  # its edit page lists mask_url
    if "lip-sync" in model:
        body["enable_transcription"] = False  # its page: turn it off for music and singing
        if not (spec["audio"] and body.get("image_url")):
            raise Problem(f"H3 Max Lip Sync takes one picture and the audio. The order {spec['id']} needs both attached.")
        _audio_lengths(spec, 5.0, 900.0, 900.0, "H3 Max Lip Sync")  # at least 5 s, up to 15 minutes
    elif "seedance" in model and spec["audio"]:
        _audio_lengths(spec, 2.0, 30.0, 30.0, "Seedance 2.5")
    if "aspect" in names and (spec["kind"] == "image" or not spec["first"]):
        body[names["aspect"]] = spec["aspect"]
    if "size" in names:
        w, h = _wh(spec["aspect"], 2048 * 1152, 16, 921_600, 4_624_220)
        body[names["size"]] = {"width": w, "height": h}
    if "duration" in names and spec["duration"] is not None:
        key, kind = names["duration"]
        n = _int_seconds(spec, 4 if "seedance" in model else 2 if "wan" in model else 3, 30)
        body[key] = str(n) if kind == "str" else n
    if "resolution" in names and spec["resolution"]:
        body[names["resolution"]] = spec["resolution"]
    if "sound" in names:
        body[names["sound"]] = _sound(spec)
    if spec["seed"] is not None:
        body["seed"] = int(spec["seed"])
    body.update(spec["extra"])
    if not any(model.startswith(k) for k, _ in FAL_FIELDS[:-1]):
        notes.append(f"The input names for {model} follow fal's common ones (prompt, image_urls, aspect_ratio); check "
                     f"https://fal.ai/models/{model}/llms.txt and put exact ones in the order's fields.input.")
    return _req("POST", f"{FAL_QUEUE}/{model}", body, "queue", model=model)


REPLICATE_IMAGES = {  # model -> (input name, a list or one), from each model's llms.txt (read 2026-11-27)
    "black-forest-labs/flux-3-image": ("images", True), "google/nano-banana-2.1": ("image_input", True),
    "google/nano-banana-pro": ("image_input", True), "openai/gpt-image-2.6-sunburst": ("input_images", True),
    "xai/grok-imagine-image": ("image", False), "bytedance/seedream-5-pro": ("image_input", True),
}


def _replicate(spec: dict) -> dict:
    model, notes = spec["model"], spec["notes"]
    inp = {}
    if spec["prompt"]:
        inp["prompt"] = spec["prompt"]
    if spec["kind"] == "image":
        images = spec["first"] + spec["last"] + spec["refs"]
        name, many = REPLICATE_IMAGES.get(model, ("image_input", True))
        if model not in REPLICATE_IMAGES:
            notes.append(f"{model}'s image input name is not in the kit (image_input is a guess); check "
                         f"https://replicate.com/{model}/llms.txt and put the exact one in fields.input.")
        if images:
            inp[name] = [as_input(a, "replicate", notes) for a in images] if many else as_input(images[0], "replicate", notes)
        if spec["aspect"] and not (images and name == "image"):
            inp["aspect_ratio"] = spec["aspect"]
        if spec["resolution"]:
            inp["resolution"] = spec["resolution"]
    else:  # the Seedance 2.5 page's names: image, last_frame_image, reference_images, reference_videos, reference_audios
        if spec["first"]:
            inp["image"] = as_input(spec["first"][0], "replicate", notes)
        if spec["last"]:
            inp["last_frame_image"] = as_input(spec["last"][0], "replicate", notes)
        if spec["refs"]:
            inp["reference_images"] = [as_input(a, "replicate", notes) for a in spec["refs"]]
        if spec["video"]:
            inp["reference_videos"] = [as_input(a, "replicate", notes) for a in spec["video"]]
        if spec["audio"]:
            inp["reference_audios"] = [as_input(a, "replicate", notes) for a in spec["audio"]]
        inp["aspect_ratio"] = "adaptive" if (spec["first"] or spec["video"]) else spec["aspect"]
        d = _int_seconds(spec, 4, 30)
        if d:
            inp["duration"] = d
        if spec["resolution"]:
            inp["resolution"] = spec["resolution"]
        inp["generate_audio"] = _sound(spec)
        if not model.startswith("bytedance/seedance"):
            notes.append(f"The video input names follow Replicate's Seedance 2.5 page; check "
                         f"https://replicate.com/{model}/llms.txt for {model}.")
    if spec["seed"] is not None:
        inp["seed"] = int(spec["seed"])
    inp.update(spec["extra"])
    if ":" in model or re.fullmatch(r"[0-9a-f]{64}", model):
        return _req("POST", f"{REPLICATE}/predictions", {"version": model, "input": inp}, "queue")
    return _req("POST", f"{REPLICATE}/models/{model}/predictions", {"input": inp}, "queue")


def _openrouter(spec: dict) -> dict:
    notes = spec["notes"]
    if spec["kind"] == "image":
        body = {"model": spec["model"], "prompt": spec["prompt"], "aspect_ratio": spec["aspect"],
                "resolution": spec["resolution"] or "2K"}
        images = spec["first"] + spec["last"] + spec["refs"]
        if images:
            body["input_references"] = [{"type": "image_url", "image_url": {"url": as_input(a, "openrouter", notes)}}
                                        for a in images]
        if spec["seed"] is not None:
            body["seed"] = int(spec["seed"])
        body.update(spec["extra"])
        return _req("POST", f"{OPENROUTER}/images", body, "sync")
    _no_audio_here(spec, "OpenRouter takes reference audio only at a public https address, and the kit sends none there,")
    body = {"model": spec["model"], "prompt": spec["prompt"], "generate_audio": _sound(spec)}
    if spec["first"] or spec["last"]:
        body["frame_images"] = ([{"type": "image_url", "image_url": {"url": as_input(a, "openrouter", notes)},
                                  "frame_type": "first_frame"} for a in spec["first"][:1]]
                                + [{"type": "image_url", "image_url": {"url": as_input(a, "openrouter", notes)},
                                    "frame_type": "last_frame"} for a in spec["last"][:1]])
    else:
        body["aspect_ratio"] = spec["aspect"]
    if spec["refs"]:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": as_input(a, "openrouter", notes)}}
                                    for a in spec["refs"]]
    if spec["video"]:
        if not spec["model"].startswith("google/gemini-omni") and any(not a["url"] for a in spec["video"]):
            raise Problem("OpenRouter fetches a video from a public https address (it takes one inline only on Gemini "
                          "Omni), so it would refuse this one. Give the attach entry a \"url\". Nothing was sent.")
        body.setdefault("input_references", []).extend(
            {"type": "video_url", "video_url": {"url": as_input(a, "openrouter", notes)}} for a in spec["video"])
    d = _int_seconds(spec, 1, 60)
    if d:
        body["duration"] = d
    if spec["resolution"]:
        body["resolution"] = spec["resolution"]
    if spec["seed"] is not None:
        body["seed"] = int(spec["seed"])
    body.update(spec["extra"])
    notes.append("OpenRouter refuses a duration, resolution or ratio the model does not list (400 with the allowed "
                 "values); see https://openrouter.ai/api/v1/videos/models.")
    return _req("POST", f"{OPENROUTER}/videos", body, "queue")


def _openai(spec: dict) -> dict:
    if spec["kind"] != "image":
        raise Problem("The OpenAI route here makes stills (GPT Image). Its video API was shut on 2026-09-24.")
    f, notes = spec["fields"], spec["notes"]
    size = str(f.get("size") or "")
    if not size:
        w, h = _wh(spec["aspect"], 2048 * 1152, 16, 655_360, 2560 * 1440)
        size = f"{w}x{h}"
    body = {"model": spec["model"], "prompt": spec["prompt"], "size": size, "n": 1}
    for k in ("quality", "output_format", "background", "moderation", "complexity"):
        if f.get(k):
            body[k] = f[k]
    images = spec["first"] + spec["last"] + spec["refs"]
    if images:
        if len(images) > 16:
            raise Problem(f"GPT Image takes up to 16 images; the order {spec['id']} attaches {len(images)}.")
        body["images"] = [{"image_url": as_input(a, "openai", notes)} for a in images]
        if spec["mask"]:  # the edit reference: a mask on the first image
            body["mask"] = {"image_url": as_input(spec["mask"][0], "openai", notes)}
    body.update(spec["extra"])
    return _req("POST", f"{OPENAI}/images/{'edits' if images else 'generations'}", body, "sync")


def _gemini(spec: dict) -> dict:
    notes = spec["notes"]
    items = [{"type": "text", "text": spec["prompt"]}] if spec["prompt"] else []
    images = spec["first"] + spec["last"] + spec["refs"]
    for a in images:
        if a["url"]:
            items.append({"type": "image", "uri": a["url"], "mime_type": mime(a["url"])})
            notes.append("Gemini's docs show uri for files from its own Files API; a public address there is unverified.")
        else:
            items.append({"type": "image", "mime_type": mime(a["path"]),
                          "data": base64.b64encode(a["path"].read_bytes()).decode("ascii")})
    if spec["kind"] == "image":
        body = {"model": spec["model"], "input": items,
                "response_format": {"type": "image", "aspect_ratio": spec["aspect"],
                                    "image_size": spec["resolution"] or "2K"}}
    else:
        _no_audio_here(spec, "Gemini Omni takes no audio input (its docs say unsupported),")
        if len(images) > 6:
            raise Problem(f"Gemini Omni takes up to 6 reference images; the order {spec['id']} attaches {len(images)}.")
        fmt = {"type": "video", "delivery": "uri", "aspect_ratio": "9:16" if _ratio(spec["aspect"]) < 1 else "16:9"}
        d = _int_seconds(spec, 3, 15)
        if d:
            fmt["duration"] = f"{d}s"
        if spec["resolution"]:
            fmt["resolution"] = spec["resolution"]
        body = {"model": spec["model"], "input": items, "response_format": fmt}
        if spec["first"]:
            notes.append("Gemini Omni reads every picture as a reference; say in the prompt that the take starts on it.")
        notes.append("Omni's output is tagged BT.601: the cut converts it (our note on Omni versus Seedance).")
    body.update(spec["extra"])
    j = _req("POST", f"{GEMINI}/interactions", body, "sync")
    j["headers"] = {"Api-Revision": GEMINI_REVISION}
    return j


def _xai(spec: dict) -> dict:
    notes = spec["notes"]
    images = spec["first"] + spec["last"] + spec["refs"]
    if spec["kind"] == "image":
        body = {"model": spec["model"], "prompt": spec["prompt"], "response_format": "b64_json",
                "resolution": (spec["resolution"] or "2k").lower()}
        if not images:
            body["aspect_ratio"] = spec["aspect"]
            path = "generations"
        else:
            if len(images) > 5:
                raise Problem(f"Grok Imagine edits take up to 5 images; the order {spec['id']} attaches {len(images)}.")
            entries = [{"url": as_input(a, "xai", notes), "type": "image_url"} for a in images]
            if len(entries) == 1:
                body["image"] = entries[0]
            else:
                body["images"] = entries
                notes.append("xAI reads several pictures in order: call them <IMAGE_0>, <IMAGE_1> and so on in the prompt.")
            path = "edits"
        body.update(spec["extra"])
        return _req("POST", f"{XAI}/images/{path}", body, "sync")
    _no_audio_here(spec, "xAI video takes only preset voices,")
    body = {"model": spec["model"], "prompt": spec["prompt"], "generate_audio": _sound(spec)}
    if spec["first"]:
        body["image"] = {"url": as_input(spec["first"][0], "xai", notes)}
    if spec["last"]:
        body["last_frame"] = {"url": as_input(spec["last"][0], "xai", notes)}
    if spec["refs"]:
        if len(spec["refs"]) > 14:
            raise Problem("Grok Imagine video takes up to 14 reference images.")
        body["reference_images"] = [{"url": as_input(a, "xai", notes)} for a in spec["refs"]]
    if not spec["first"]:
        body["aspect_ratio"] = spec["aspect"]
    d = _int_seconds(spec, 1, 15)
    if d:
        body["duration"] = d
    body["resolution"] = spec["resolution"] or "720p"
    if spec["video"]:
        raise Problem("xAI edits a video through /v1/videos/edits, which this connector does not send yet.")
    body.update(spec["extra"])
    return _req("POST", f"{XAI}/videos/generations", body, "queue")


SEEDREAM_2K = {"1:1": "2048x2048", "4:3": "2368x1776", "3:4": "1776x2368", "16:9": "2816x1584", "9:16": "1584x2816",
               "3:2": "2496x1664", "2:3": "1664x2496", "21:9": "3136x1344"}  # the 5.0 Pro table at 2K


def _byteplus(spec: dict) -> dict:
    notes = spec["notes"]
    if spec["kind"] == "image":
        images = spec["first"] + spec["last"] + spec["refs"]
        if len(images) > 10:
            raise Problem(f"Seedream takes up to 10 reference images; the order {spec['id']} attaches {len(images)}.")
        size = spec["fields"].get("size") or ""
        if not size:
            if "5-0" in spec["model"]:
                size = SEEDREAM_2K.get(spec["aspect"]) or "x".join(map(str, _wh(spec["aspect"], 2048 * 2048, 16,
                                                                                    921_600, 4_624_220)))
            else:
                size = "2K"
                notes.append(f"{spec['model']} gets the 2K tier: say the frame's shape ({spec['aspect']}) in the prompt.")
        body = {"model": spec["model"], "prompt": spec["prompt"], "size": size, "watermark": False,
                "response_format": "b64_json"}
        if images:
            uris = [as_input(a, "byteplus", notes, "format") for a in images]
            body["image"] = uris[0] if len(uris) == 1 else uris
        if spec["seed"] is not None:
            body["seed"] = int(spec["seed"])
        body.update(spec["extra"])
        return _req("POST", f"{ARK}/images/generations", body, "sync")
    content = [{"type": "text", "text": spec["prompt"]}] if spec["prompt"] else []
    for a in spec["first"][:1]:
        content.append({"type": "image_url", "image_url": {"url": as_input(a, "byteplus", notes, "format")},
                        "role": "first_frame"})
    for a in spec["last"][:1]:
        content.append({"type": "image_url", "image_url": {"url": as_input(a, "byteplus", notes, "format")},
                        "role": "last_frame"})
    for a in spec["refs"]:
        content.append({"type": "image_url", "image_url": {"url": as_input(a, "byteplus", notes, "format")},
                        "role": "reference_image"})
    for a in spec["video"]:
        if not a["url"]:
            raise Problem(f"BytePlus takes a reference video only by public address. Give {a['name']} a \"url\" in "
                          "the order's attach entry.")
        content.append({"type": "video_url", "video_url": {"url": a["url"]}, "role": "reference_video"})
    if len(spec["audio"]) > 10:
        raise Problem("Seedance 2.5 takes up to 10 audio files.")
    _audio_lengths(spec, 2.0, 30.0, 30.0, "Seedance 2.5")
    for a in spec["audio"]:
        if a["path"] and a["bytes"] > 15_000_000:
            raise Problem(f"{a['path'].name} is over the 15 MB BytePlus takes for one audio file.")
        content.append({"type": "audio_url", "audio_url": {"url": as_input(a, "byteplus", notes, "format")},
                        "role": "reference_audio"})
    body = {"model": spec["model"], "content": content, "generate_audio": _sound(spec), "watermark": False,
            "ratio": "adaptive" if (spec["first"] or spec["last"] or spec["video"]) else spec["aspect"]}
    d = _int_seconds(spec, 4, 30)
    body["duration"] = d if d else -1
    if spec["resolution"]:
        body["resolution"] = spec["resolution"]
    if spec["seed"] is not None:
        body["seed"] = int(spec["seed"])
    body.update(spec["extra"])
    return _req("POST", f"{ARK}/contents/generations/tasks", body, "queue")


def _minimax(spec: dict) -> dict:
    notes, model = spec["notes"], spec["model"]
    if spec["kind"] != "video":
        raise Problem("The MiniMax route here makes takes (H3).")
    content = [{"type": "text", "text": spec["prompt"] or "One continuous shot."}]
    for a in spec["first"][:1]:
        content.append({"type": "image_url", "image_url": {"url": as_input(a, "minimax", notes, "format")},
                        "role": "first_frame"})
    for a in spec["last"][:1]:
        content.append({"type": "image_url", "image_url": {"url": as_input(a, "minimax", notes, "format")},
                        "role": "last_frame"})
    if len(spec["refs"]) > 9:
        raise Problem(f"H3 takes up to 9 reference images; the order {spec['id']} attaches {len(spec['refs'])}.")
    for a in spec["refs"]:
        content.append({"type": "image_url", "image_url": {"url": as_input(a, "minimax", notes, "format")},
                        "role": "reference_image"})
    if len(spec["audio"]) > 3 or len(spec["video"]) > 3:
        raise Problem("H3 takes up to 3 reference audio files and 3 reference videos.")
    _audio_lengths(spec, 2.0, 15.0, 15.0, "MiniMax H3")
    for a in spec["video"][:3]:
        content.append({"type": "video_url", "video_url": {"url": as_input(a, "minimax", notes, "format")},
                        "role": "reference_video"})
    for a in spec["audio"][:3]:
        content.append({"type": "audio_url", "audio_url": {"url": as_input(a, "minimax", notes, "format")},
                        "role": "reference_audio"})
    if spec["audio"] and not (spec["refs"] or spec["video"]):
        raise Problem("H3 never takes audio as its only reference: attach the still with the voice or vocal.")
    lo = 5 if "H3-Max" in model else 4  # MiniMax-H3-Max and -Max-Turbo start at 5 s
    body = {"model": model, "content": content, "duration": _int_seconds(spec, lo, 15, 5),
            "generate_audio": _sound(spec)}
    two_k = model in ("MiniMax-H3", "MiniMax-H3-MG")
    res = spec["resolution"].upper() if spec["resolution"] else ("2K" if two_k else "768P")
    body["resolution"] = res
    if spec["first"] or spec["last"]:
        body["ratio"] = "adaptive"
    elif spec["refs"] or spec["video"] or spec["audio"]:
        body["ratio"] = spec["aspect"] if model in ("MiniMax-H3-Lite", "MiniMax-H3-NC") else "adaptive"
    else:
        body["ratio"] = spec["aspect"]  # text to video: a ratio is required and cannot be adaptive
    if spec["audio"]:
        notes.append("Measure each take's sound against the slice: some H3 takes moved their sound 0.5 to 1.5 s later "
                     "and the lips followed it (our note on voice acting).")
    body.update(spec["extra"])
    return _req("POST", f"{MINIMAX}/v2/video_generation", body, "queue")


BUILDERS = {"fal": _fal, "replicate": _replicate, "openrouter": _openrouter, "openai": _openai, "gemini": _gemini,
            "xai": _xai, "byteplus": _byteplus, "minimax": _minimax}


def _route(order: dict) -> str:
    route = str(order.get("route") or "").strip().lower()
    if route not in BUILDERS:
        raise Problem(f"The route {route or '(none)'} is not one of these connectors: {', '.join(BUILDERS)}.")
    return route


def request_for(order: dict, folder) -> dict:
    """The request for this order, with nothing secret in it."""
    route = _route(order)
    spec = gather(order, folder, route)
    j = BUILDERS[route](spec)
    j.update({"route": route, "kind": spec["kind"], "model": j.get("model") or spec["model"]})
    j["notes"] = list(dict.fromkeys(spec["notes"] + j.get("notes", [])))
    return j


def auth(route: str, key: str) -> dict:
    if route == "fal":
        return {"Authorization": f"Key {key}"}
    if route == "gemini":
        return {"x-goog-api-key": key}
    return {"Authorization": f"Bearer {key}"}


# ------------------------------------------------------------------ answers: outputs from each provider

def _media_urls(obj) -> list:
    """Every media URL in a model's answer (fal's images, video, audio objects), in order, without repeats."""
    found = []

    def walk(node):
        if isinstance(node, dict):
            url = node.get("url")
            if isinstance(url, str) and url.startswith(("https://", "http://", "data:")):
                found.append({"url": url, "ext": _ext_of(str(node.get("content_type") or ""), "")})
            for k, v in node.items():
                if k != "url":
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str) and node.startswith("https://") and file_kind(node) != "other":
            found.append({"url": node, "ext": ""})

    walk(obj)
    seen, out = set(), []
    for o in found:
        if o["url"] not in seen:
            seen.add(o["url"])
            out.append({k: v for k, v in o.items() if v})
    return out


def _images_b64(data: dict) -> list:
    """OpenAI, OpenRouter, xAI and BytePlus images: data[] with b64_json (or a url)."""
    outs = []
    for item in data.get("data") or []:
        if not isinstance(item, dict):
            continue
        if item.get("b64_json"):
            ext = _ext_of(str(item.get("media_type") or item.get("mime_type") or ""), "")
            if not ext:
                fmt = str(item.get("output_format") or "png").lower()
                ext = ".jpg" if fmt in ("jpeg", "jpg") else f".{fmt}"
            outs.append({"data": _b64(item["b64_json"]), "ext": ext})
        elif item.get("url"):
            outs.append({"url": item["url"]})
        elif item.get("error"):
            continue
    return outs


def _gemini_outputs(data: dict) -> tuple:
    """Gemini steps: model_output blocks of type image or video, inline (data) or as a file uri."""
    outs, files = [], []
    for step in data.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        for block in step.get("content") or []:
            if not isinstance(block, dict) or block.get("type") not in ("image", "video"):
                continue
            ext = _ext_of(str(block.get("mime_type") or ""), ".png" if block["type"] == "image" else ".mp4")
            if block.get("data"):
                outs.append({"data": _b64(block["data"]), "ext": ext})
            elif block.get("uri"):
                files.append({"uri": block["uri"], "ext": ext})
    return outs, files


def _sync_outputs(route: str, data: dict) -> tuple:
    if route == "gemini":
        return _gemini_outputs(data)
    return _images_b64(data), []


def _provider_id(route: str, data: dict) -> str:
    for k in ("request_id", "id", "task_id"):
        v = data.get(k)
        if isinstance(v, (str, int)) and str(v):
            return str(v)
    task = data.get("task")
    if isinstance(task, dict) and task.get("id"):
        return str(task["id"])
    return ""


def send(order: dict, folder) -> dict:
    j = request_for(order, folder)
    route = j["route"]
    key = keys.need(KEYS[route], f"{NAMES[route]} ({order.get('stage', 'this order')})")
    status, hdrs, raw = request(j["method"], j["url"], {**j["headers"], **auth(route, key)}, j["body"],
                                timeout=j["timeout"], secret=key, once=True)  # no idempotency key: never sent twice
    try:
        data = _json(raw, NAMES[route])
    except Problem as exc:  # it was taken (HTTP 2xx), so it may be made: never sent again by itself
        raise Unanswered(f"{exc} It took the request, so the take may be made; it is not sent again by itself.") \
            from None
    if j["mode"] == "sync":
        outs, files = _sync_outputs(route, data)
        rid = _provider_id(route, data) or f"{route}-{uuid.uuid4().hex[:12]}"
        meta = {"route": route, "model": j["model"], "notes": j["notes"]}
        if files:
            meta["files"] = files  # Gemini video by uri: poll() waits for the file, then downloads it
        if not outs and not files:
            raise Problem(f"{NAMES[route]} answered with no picture or video: {json.dumps(shorten(data))[:300]}")
        land(folder, order, rid, outs, meta)
        if files:  # a Gemini video still being written: poll() waits for it
            return {"id": rid, "status": "sent"}
        kept = landed(folder, order, rid)  # the answer is here already: hand it over now (make saves it at once)
        return {"id": rid, "status": "done", "outputs": kept["outputs"] if kept else outs}
    rid = _provider_id(route, data)
    if not rid:  # it is being made, and nothing here can follow it: never sent again by itself
        raise Unanswered(f"{NAMES[route]} took the request but gave no id to follow: "
                         f"{json.dumps(shorten(data))[:300]}")
    out = {"id": rid, "status": "sent"}
    if route == "fal":  # fal answers under the owner and app of the endpoint it ran
        out["check"] = str(data.get("status_url") or f"{FAL_QUEUE}/{_fal_app(j['model'])}/requests/{rid}/status")
    return out


def _replicate_urls(output) -> list:
    """Replicate's output: a file URL, a list of them, or an object holding them (its schema says format uri)."""
    if isinstance(output, str):
        return [output] if output.startswith(("https://", "http://", "data:")) else []
    if isinstance(output, list):
        return [u for o in output for u in _replicate_urls(o)]
    return [o["url"] for o in _media_urls(output)] if isinstance(output, dict) else []


def _get(route: str, url: str, key: str, timeout: float = 120.0) -> tuple:
    return request("GET", url, auth(route, key), timeout=timeout, secret=key)


def _download(route: str, url: str, key: str, fallback_ext: str) -> dict:
    status, hdrs, raw = _get(route, url, key, timeout=600.0)
    if not raw:
        raise Problem(f"{NAMES[route]} returned an empty file.")
    return {"data": raw, "ext": _ext_of(header(hdrs, "Content-Type"), fallback_ext)}


def _fal_app(model: str) -> str:
    """fal's queue answers under the owner and the app only (fal-ai/flux), never the full endpoint path."""
    return "/".join(model.split("/")[:2])


def poll(order: dict, req: dict, folder) -> dict:
    rid = str((req or {}).get("id") or "")
    if not rid:
        return {"status": "failed", "outputs": [], "error": "The request has no id."}
    route = _route(order)
    kept = landed(folder, order, rid)
    if kept is not None and kept["outputs"]:
        return {"status": "done", "outputs": kept["outputs"], "error": ""}
    if kept is None and synchronous(route, _kind(order)):
        return {"status": "failed", "outputs": [], "error": f"{NAMES[route]} answers within the request, and this "
                "answer was not kept (the run stopped before it was saved). Send the order again."}
    model = model_of(order, route)
    key = keys.need(KEYS[route], f"Collecting from {NAMES[route]}")
    try:
        if kept is not None:  # a synchronous answer that pointed at files still being written (Gemini video)
            return _poll_gemini_files(order, rid, kept, key, folder)
        if route == "fal":
            check = str((req or {}).get("check") or "")
            if check.startswith(FAL_QUEUE + "/") and check.endswith(f"/requests/{rid}/status"):
                base = check[: -len("/status")]
            else:
                m = model
                if m in FAL_IDS:
                    plain, edit = FAL_IDS[m]
                    m = edit if edit and any(file_kind((a.get("file") or a.get("url") or "") if isinstance(a, dict)
                                                       else a) == "image" for a in order.get("attach") or []) else plain
                base = f"{FAL_QUEUE}/{_fal_app(m)}/requests/{rid}"
            st = _json(_get(route, base + "/status", key)[2], "fal")
            s = str(st.get("status") or "").upper()
            if s in ("IN_QUEUE", "IN_PROGRESS"):
                return {"status": "running" if s == "IN_PROGRESS" else "sent", "outputs": [], "error": ""}
            if s != "COMPLETED":
                return {"status": "running", "outputs": [], "error": ""}
            if st.get("error"):
                return {"status": "failed", "outputs": [], "error": str(st.get("error"))[:400]}
            res = _json(_get(route, base, key)[2], "fal")
            outs = _media_urls(res)
            return {"status": "done" if outs else "failed", "outputs": outs,
                    "error": "" if outs else "fal finished with no media in its answer."}
        if route == "replicate":
            p = _json(_get(route, f"{REPLICATE}/predictions/{rid}", key)[2], "Replicate")
            s = p.get("status")
            if s in ("starting", "processing"):
                return {"status": "running", "outputs": [], "error": ""}
            if s in ("failed", "canceled"):
                return {"status": "failed", "outputs": [], "error": str(p.get("error") or s)[:400]}
            urls = _replicate_urls(p.get("output"))
            if not urls:
                return {"status": "failed", "outputs": [], "error": "Replicate finished with no file (outputs are "
                        "deleted an hour after the run)."}
            outs = []
            for u in urls:  # Replicate's files need the Authorization header, so they are fetched here
                if u.startswith("data:"):
                    outs.append({"url": u})
                    continue
                suffix = Path(u.split("?")[0]).suffix.lower()
                outs.append(_download(route, u, key, suffix if len(suffix) <= 5 and suffix else ".bin"))
            return {"status": "done", "outputs": outs, "error": ""}
        if route == "openrouter":
            v = _json(_get(route, f"{OPENROUTER}/videos/{rid}", key)[2], "OpenRouter")
            s = v.get("status")
            if s in ("pending", "in_progress"):
                return {"status": "running" if s == "in_progress" else "sent", "outputs": [], "error": ""}
            if s != "completed":
                return {"status": "failed", "outputs": [], "error": str(v.get("error") or s)[:400]}
            urls = v.get("unsigned_urls") or [f"{OPENROUTER}/videos/{rid}/content?index=0"]
            return {"status": "done", "outputs": [_download(route, u, key, ".mp4") for u in urls], "error": ""}
        if route == "xai":
            v = _json(_get(route, f"{XAI}/videos/{rid}", key)[2], "xAI")
            s = v.get("status")
            if s == "pending":
                return {"status": "running", "outputs": [], "error": ""}
            if s != "done":
                err = v.get("error")
                return {"status": "failed", "outputs": [],
                        "error": str(err.get("message") if isinstance(err, dict) else err or s)[:400]}
            url = (v.get("video") or {}).get("url")
            return {"status": "done" if url else "failed", "outputs": [{"url": url}] if url else [],
                    "error": "" if url else "xAI finished with no video address."}
        if route == "byteplus":
            t = _json(_get(route, f"{ARK}/contents/generations/tasks/{rid}", key)[2], "BytePlus")
            s = t.get("status")
            if s in ("queued", "running"):
                return {"status": "running" if s == "running" else "sent", "outputs": [], "error": ""}
            if s != "succeeded":
                err = t.get("error")
                return {"status": "failed", "outputs": [],
                        "error": str(err.get("message") if isinstance(err, dict) else s)[:400]}
            url = (t.get("content") or {}).get("video_url")
            return {"status": "done" if url else "failed", "outputs": [{"url": url, "ext": ".mp4"}] if url else [],
                    "error": "" if url else "BytePlus finished with no video address."}
        if route == "minimax":
            q = _json(_get(route, f"{MINIMAX}/v2/query/video_generation/{rid}", key)[2], "MiniMax")
            t = q.get("task") if isinstance(q.get("task"), dict) else q
            s = t.get("status")
            if s in ("queued", "running"):
                return {"status": "running" if s == "running" else "sent", "outputs": [], "error": ""}
            if s != "succeeded":
                err = t.get("error") or q.get("error")
                return {"status": "failed", "outputs": [],
                        "error": str(err.get("message") if isinstance(err, dict) else err or s)[:400]}
            url = (t.get("content") or {}).get("url")
            return {"status": "done" if url else "failed", "outputs": [{"url": url, "ext": ".mp4"}] if url else [],
                    "error": "" if url else "MiniMax finished with no video address."}
    except Problem as exc:
        code = getattr(exc, "status", 0)
        if code and code not in (401, 403, 408):  # the provider's own word on this request (gone, refused): failed
            return {"status": "failed", "outputs": [], "error": str(exc)}
        raise  # the network, a busy server or the key: the take is still out there, and the next make asks again
    return {"status": "failed", "outputs": [], "error": f"{NAMES[route]} answered within the request, and its answer "
            "was not kept (the run stopped before it was saved). Send the order again."}


def _poll_gemini_files(order: dict, rid: str, kept: dict, key: str, folder) -> dict:
    files = kept["meta"].get("files") or []
    outs = []
    for f in files:
        uri = f["uri"]
        name = re.search(r"files/([^/:?]+)", uri)
        if not name:
            return {"status": "failed", "outputs": [], "error": f"Gemini gave a file address the kit cannot read: {uri[:120]}"}
        info = _json(_get("gemini", f"{GEMINI}/files/{name.group(1)}", key)[2], "Gemini")
        state = str(info.get("state") or "").upper()
        if state == "FAILED":
            return {"status": "failed", "outputs": [], "error": "Gemini says the video failed."}
        if state != "ACTIVE":
            return {"status": "running", "outputs": [], "error": ""}
        outs.append(_download("gemini", f"{GEMINI}/files/{name.group(1)}:download?alt=media", key, f.get("ext") or ".mp4"))
    land(folder, order, rid, outs, {**kept["meta"], "files": []})
    return {"status": "done", "outputs": outs, "error": ""}


def preview(order: dict, folder) -> dict:
    j = request_for(order, folder)
    route = j["route"]
    masked = {k: (v.split(" ")[0] + " ****" if " " in v else "****") for k, v in auth(route, "x").items()}
    how = ("answers within the request; the result is kept in orders/landed/ for make to collect" if j["mode"] == "sync"
           else "returns an id at once; make asks for the result later")
    return {"route": route, "service": NAMES[route], "key": KEYS[route], "method": j["method"], "url": j["url"],
            "headers": {**j["headers"], **masked, "Content-Type": "application/json"}, "body": shorten(j["body"]),
            "model": j["model"], "kind": j["kind"], "answer": how, "notes": j["notes"], "tested": route in TESTED,
            "docs": [d.replace("{model}", j["model"]) for d in DOCS[route]]}
