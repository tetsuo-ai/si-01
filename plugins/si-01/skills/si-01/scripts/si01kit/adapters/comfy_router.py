"""Comfy Router: hosted image, video and sound models over plain REST, with one Comfy key and no ComfyUI.

    send(order, folder)        submit the order's next take and return at once with its request id
    poll(order, req, folder)   ask once how that request is doing; when it is done, give its files
    preview(order, folder)     the request send() would make, with the key masked and inline files shortened

What Router documents (docs.comfy.org/development/comfy-router: quickstart, queue, limitations, errors, headers,
billing, reference and each model's code page, read 2026-11-27):
- POST https://api.comfy.org/v2/models/{provider}/{model}/requests with X-API-Key, an Idempotency-Key and the model's
  own JSON body answers 201 with request_id, status_url, response_url and cancel_url. GET .../requests/{id}/status
  answers IN_QUEUE, IN_PROGRESS or COMPLETED with a Retry-After hint; a run that did not succeed is COMPLETED with an
  error_type. GET .../requests/{id} answers the model's own output once done and 202 while not.
- A finished request is kept 24 hours. The files it names expire sooner (MiniMax videos 12 hours, Luma links 1 hour),
  so make.py downloads them at once.
- The same Idempotency-Key with the same body returns the original request instead of a second run and is not
  charged again. This connector derives the key from the film, the order, the take number and the body, so a rerun
  after a crash never sends twice; a changed prompt or picture makes a new key.
- The ElevenLabs models answer raw audio and run only on the synchronous route (the queue refuses them with 403
  not_enabled). send() runs them at once and holds the sound in the film's orders/router/ folder; poll() hands it
  over, so make.py needs no special case.
- A body over 100 MiB (104,857,600 bytes) is refused with 413 invalid_input before anything runs or is charged.
  Files go inline as base64, about 4/3 of their size. Providers refuse sooner: GPT Image 25 MiB an image and 64 MiB
  in all, Google 20 MB a part, FLUX 3 20 MB, Kling 30 MB an image and 5 MB of sound, Wan 20 MB an image; those
  refusals come back as the provider's error, not a 413. Both send() and preview() measure first and stop with a
  Problem that names the file, so an oversized order is never sent.
- Some inputs cannot go inline at all: Seedance, Kling and Wan take videos (and Wan sound) only as public https
  links, which the kit cannot make. An order can name one with {"url": "https://..."} in its attachments.
- 402 insufficient_credits means the workspace has no credits; nothing is queued or charged. Router has no balance
  call: balances are on the Comfy platform.

Order fields this connector reads, all optional: model (a Router path such as byteplus/seedream-5-0-pro-260628,
else tools.json gives it), mode (first-frame, reference, edit, extend, regenerate, final), aspect, size, duration,
resolution, quality, seed, audio (whether the model makes its own sound), draft, draft_task, voice_id, language,
loop, negative_prompt, video_id, and body (a dict merged into the request last, for any field the kit does not
name). An attachment may carry a role: first_frame, last_frame, reference, mask, audio or video.

quality is the kit's "draft" or "final" for a take (si01.py order --quality), or a provider's own word (GPT Image's
high). A draft is Seedance's 480p draft (draft: true) and MiniMax H3 at 768P; a final is Seedance at 720p (1080p
comes only from a final made from a draft, mode final with draft_task) and MiniMax H3 at 2K. A resolution in the
order's fields wins over both. The other models here have no draft size, so a draft is the same request as a final,
and the preview says so. "draft" and "final" are never sent to a provider as its own quality word.

A Seedance draft's task id (its output's "id") comes back from poll() in "info" as draft_task_id and on the take's
file as "meta", so make keeps it in the take's own record; si01.py order take --final-from DRAFT then writes the
final (fields draft_task, sent as content draft_task at 1080p), which keeps the draft's motion. A MiniMax H3 draft's
final is mode regenerate with the take as its base_video, at 2K. Neither final has been run live yet.

send() submits one take per call: the take number is one more than the requests the order already holds. make.py
calls it again until the order has its count.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import time
import uuid
from pathlib import Path

from . import request
from .. import keys
from ..out import Problem, read_json

KEY = "COMFY_API_KEY"
# The tools we have run for real through this connector, by their tools.json ids (live tests of 2026-11-27).
TESTED = ("seedream-5-pro", "seedream-5.5", "gpt-image-2.5", "gpt-image-2.6", "seedance-2.5", "minimax-h3")
BASE = "https://api.comfy.org/v2/models/"
BODY_CAP = 104_857_600          # Router's cap on one request body, in bytes
SYNC_TIMEOUT = 660.0            # Router holds a synchronous call up to 10 minutes; wait a little longer
SYNC_ONLY = frozenset({"elevenlabs/eleven_sfx_v2", "elevenlabs/eleven_sfx_v3", "elevenlabs/eleven_v3",
                       "elevenlabs/eleven_v4", "elevenlabs/eleven_v4_turbo"})
MIB = 1024 * 1024
KIT_QUALITY = ("draft", "final")  # the kit's own quality words for a take (si01.py order --quality)
DRAFT_SIZED = ("seedance", "h3")  # the families with a draft size of their own here
B64_20MB = 15_000_000        # the largest file whose base64 fits a 20 MB field (Google, FLUX 3)
GOOGLE, FLUX = "Google (20 MB of base64)", "FLUX 3 (20 MB of base64)"
_KEY_SPACE = uuid.UUID("6a0e3c52-9d1b-4f7e-8c35-2b41d9e07f16")  # fixed, so the same order always makes the same key
_PATH = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}/[a-z0-9][a-z0-9_.-]{0,127}$")

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
        ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".flac": "audio/flac",
        ".ogg": "audio/ogg", ".opus": "audio/ogg", ".mp4": "video/mp4", ".mov": "video/quicktime",
        ".webm": "video/webm", ".mkv": "video/x-matroska"}
KIND = {**{e: "image" for e in (".png", ".jpg", ".jpeg", ".webp")},
        **{e: "audio" for e in (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus")},
        **{e: "video" for e in (".mp4", ".mov", ".webm", ".mkv")}}

# The request shape each Router model takes, found by the start of its path.
FAMILIES = (("openai/gpt-image", "gpt-image"), ("byteplus/seedream", "seedream"),
            ("byteplus/dreamina-seedance", "seedance"), ("byteplus/seedance", "seedance"),
            ("vertexai/gemini", "nano-banana"), ("xai/grok-imagine-image", "grok-image"),
            ("xai/grok-imagine-video", "grok-video"), ("bfl/flux-3-image", "flux"), ("ideogram/", "ideogram"),
            ("recraft/", "recraft"), ("minimax/minimax-h3", "h3"), ("gemini-interactions/", "omni"),
            ("kling/videos-lip-sync", "kling-lip-sync"), ("kling/videos-avatar", "kling-avatar"),
            ("kling/kling-", "kling"), ("runway/aleph", "aleph"), ("veo/", "veo"), ("luma_2/ray", "luma"),
            ("wan/wan3", "wan"), ("elevenlabs/eleven_sfx", "eleven-sfx"), ("elevenlabs/", "eleven-voice"))
NAMES = {"gpt-image": "GPT Image", "seedream": "Seedream", "seedance": "Seedance", "nano-banana": "Nano Banana",
         "grok-image": "Grok Imagine Image", "grok-video": "Grok Imagine Video", "flux": "FLUX 3",
         "ideogram": "Ideogram", "recraft": "Recraft", "h3": "MiniMax H3", "omni": "Gemini Omni",
         "kling-lip-sync": "Kling Lip Sync", "kling-avatar": "Kling Avatar", "kling": "Kling", "aleph": "Runway Aleph",
         "veo": "Veo", "luma": "Luma Ray", "wan": "Wan", "eleven-sfx": "ElevenLabs sound effects",
         "eleven-voice": "ElevenLabs voices"}
# Still sizes by aspect: 16:9 is 2048x1152, which every image model here takes (GPT Image's multiples of 16 and up to
# 2560x1440 off its experimental range on 2.5, Seedream 5.0 Pro's 1 to 4.19 megapixels on Router, Ideogram's 32 grid).
SIZES = {"16:9": (2048, 1152), "9:16": (1152, 2048), "1:1": (1536, 1536), "4:5": (1280, 1600), "5:4": (1600, 1280),
         "4:3": (1792, 1344), "3:4": (1344, 1792), "3:2": (1856, 1248), "2:3": (1248, 1856), "21:9": (2688, 1152)}
ERRORS = {
    "insufficient_credits": "Your Comfy workspace has no credits for this, so nothing was queued or charged. Add "
                            "credits at https://platform.comfy.org/settings/billing, then run make again.",
    "unauthorized": "Comfy refused the key. Make a key in your Comfy workspace "
                    "(https://platform.comfy.org/profile/api-keys), then store it with: si01.py key set COMFY_API_KEY",
    "not_enabled": "This key cannot use Router's queue for this model (a key made before workspaces, or a model the "
                   "queue does not run). Make a key inside your Comfy workspace.",
    "content_policy_violation": "The provider refused it under its content rules",
    "invalid_input": "The provider refused the request as written",
    "model_not_found": "Comfy Router has no such model now",
    "request_not_found": "Comfy Router has no request with that id for this key and model",
    "result_expired": "Router keeps a result 24 hours after it finishes, and this one is gone: send the order again",
    "cancelled": "The request was cancelled",
    "queue_timeout": "The request waited too long in Router's queue and was dropped: send it again",
    "queue_backlog_full": "You hold as many unfinished requests as Router allows: collect some with si01.py make, "
                          "then send again",
    "rate_limited": "Comfy or the provider was busy and ended the request: send it again",
    "concurrency_limit_exceeded": "Too many of your requests are running at once: wait for some to finish",
    "budget_exceeded": "A spending limit on your Comfy workspace stopped it",
    "provider_error": "The provider failed to make it: send it again",
    "provider_timeout": "The provider took too long and gave up: send it again",
    "deadline_exceeded": "Router stopped waiting after 10 minutes: send it again with the same order to collect it",
    "no_output": "The model finished but returned nothing",
    "byok_credential_rejected": "The provider refused your own provider key",
}


class Inline(str):
    """A file sent inside the request as base64. It is a plain string to JSON; preview() shows its label instead."""

    label = ""

    def __new__(cls, value: str, label: str):
        obj = super().__new__(cls, value)
        obj.label = label
        return obj


# ------------------------------------------------------------------ small helpers

def _family(path: str) -> str:
    for prefix, name in FAMILIES:
        if path.startswith(prefix):
            return name
    return ""


def _mb(n: float) -> str:
    return f"{n / MIB:.1f} MiB" if n >= MIB else f"{n / 1024:.0f} KiB"


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _film(folder) -> dict:
    if not folder:
        return {}
    try:
        return read_json(Path(folder) / "film.json", default={})
    except Problem:
        return {}


def _tool_entry(tool_id: str) -> dict:
    from .. import tools  # imported here: tools.py is only needed when an order names no model path
    return tools.tool(tool_id)


def _model(order: dict) -> str:
    """The Router model path for the order: its own (order.model or fields.model), else the tool's in tools.json."""
    fields = order.get("fields") or {}
    for value in (order.get("model"), fields.get("model")):
        text = str(value or "").strip()
        if "/" in text:
            path = text[len(BASE):] if text.startswith(BASE) else text
            break
    else:
        tool_id = str(order.get("tool") or "").strip()
        if not tool_id:
            raise Problem(f"The order {order.get('id', '')} names no tool and no Comfy Router model.")
        t = _tool_entry(tool_id)
        mode = str(fields.get("mode") or order.get("mode") or "")
        path = ((t.get("modes") or {}).get(mode) or {}).get("router") or (t.get("routes") or {}).get("router", "")
        if not path:
            raise Problem(f"{t.get('name', tool_id)} has no Comfy Router model in the kit's tools.json. Order it "
                          "through another route (--route) or a paste card.")
    path = path.strip().strip("/")
    if not _PATH.match(path):
        raise Problem(f"{path!r} is not a Comfy Router model path (provider/model).")
    return path


def _merge(base: dict, extra: dict) -> dict:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        elif v is None:
            base.pop(k, None)
        else:
            base[k] = v
    return base


def _shorten(value):
    """The body with every inline file replaced by its label."""
    if isinstance(value, Inline):
        return value.label
    if isinstance(value, dict):
        return {k: _shorten(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shorten(v) for v in value]
    return value


def _sniff(raw: bytes, ctype: str = "") -> str:
    """A file extension from the first bytes (or the media type when the bytes do not say)."""
    head = raw[:16]
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head.startswith(b"\xff\xd8"):
        return ".jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return ".wav"
    if head[4:8] == b"ftyp":
        return ".mov" if head[8:10] == b"qt" else ".mp4"
    if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return ".mp3"
    if head.startswith(b"OggS"):
        return ".ogg"
    if head.startswith(b"fLaC"):
        return ".flac"
    by_type = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "video/mp4": ".mp4",
               "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mp4": ".m4a"}
    return by_type.get((ctype or "").split(";")[0].strip().lower(), ".bin")


def _router_error(exc: Problem) -> tuple:
    """(HTTP status, error_type, detail) read back from the Problem adapters.request raises for a refusal."""
    text = str(exc)
    m = re.search(r"\((\d{3})\)", text)
    code = int(m.group(1)) if m else 0
    m = re.search(r'"error_type"\s*:\s*"([A-Za-z_]+)"', text)
    etype = m.group(1) if m else ("invalid_input" if code == 422 else "unauthorized" if code == 401 else
                                  "result_expired" if code == 410 else "")
    detail = ""
    for field in ("upstream_detail", "detail", "msg", "message"):
        m = re.search(rf'"{field}"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
        if m:
            detail = m.group(1).encode().decode("unicode_escape", "replace")[:300]
            break
    return code, etype, detail


def _friendly(exc: Problem, what: str) -> Problem:
    code, etype, detail = _router_error(exc)
    base = ERRORS.get(etype)
    if not base:
        return exc
    text = f"{what}: {base}"
    if detail and etype not in ("insufficient_credits", "unauthorized"):
        text += f" ({detail})"
    problem = Problem(text.rstrip(".") + ".")
    problem.error_type = etype  # make never sends a refused take again
    return problem


def _call(method: str, url: str, headers: dict, body=None, timeout: float = 120.0, tries: int = 5,
          secret: str | None = None, what: str = "Comfy Router") -> tuple:
    if not url.startswith("https://api.comfy.org/"):
        raise Problem(f"The kit sends a Comfy key only to api.comfy.org, not to {url.split('?')[0]}.")
    try:
        return request(method, url, headers, body, timeout, tries, secret)
    except Problem as exc:
        raise _friendly(exc, what) from None


def _json(raw: bytes, what: str):
    try:
        return json.loads(raw or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise Problem(f"{what} answered with something that is not JSON.")


def _header(hdrs: dict, name: str) -> str:
    low = name.lower()
    for k, v in (hdrs or {}).items():
        if k.lower() == low:
            return str(v)
    return ""


def _wait(hdrs: dict) -> int:
    value = _header(hdrs, "Retry-After")
    return int(float(value)) if value.replace(".", "", 1).isdigit() else 0


# ------------------------------------------------------------------ the request for one order

class _Plan:
    """Everything one order becomes on Router: the model path, the body, the files it carries and notes."""

    def __init__(self, order: dict, folder):
        self.order = order
        self.folder = Path(folder) if folder else None
        self.fields = dict(order.get("fields") or {})
        self.stage = str(order.get("stage") or "").strip().lower()
        self.path = _model(order)
        self.family = _family(self.path)
        self.name = NAMES.get(self.family, self.path)
        self.film = _film(self.folder)
        self.notes: list = []
        self.files: list = []
        self.items = self._attachments()
        self.sync = self.path in SYNC_ONLY
        self.prompt = str(order.get("prompt") or "").strip()

    # ---- inputs

    def _attachments(self) -> list:
        out = []
        for a in self.order.get("attach") or []:
            a = {"file": a} if isinstance(a, str) else dict(a)
            name, file, url = str(a.get("name") or ""), str(a.get("file") or ""), str(a.get("url") or "")
            path = None
            if file:
                p = Path(file).expanduser()
                path = p if p.is_absolute() or not self.folder else self.folder / p
                if not path.is_file():
                    raise Problem(f"The order {self.order.get('id', '')} attaches {file}, which is not there.")
            elif not url.startswith("https://"):
                raise Problem(f"An attachment of {self.order.get('id', '')} has no file and no https link.")
            suffix = (path.suffix if path else Path(url.split("?")[0]).suffix).lower()
            kind = KIND.get(suffix) or str(a.get("kind") or "")
            if kind not in ("image", "audio", "video"):
                raise Problem(f"{file or url} is not a picture, a sound or a video the kit can send.")
            out.append({"name": name, "file": file or url, "path": path, "url": "" if path else url, "kind": kind,
                        "role": str(a.get("role") or "").strip().lower().replace("-", "_")})
        return out

    def of(self, kind: str) -> list:
        return [x for x in self.items if x["kind"] == kind]

    def inline(self, item: dict, form: str = "uri", cap: int = 0, whose: str = "") -> str:
        """One attachment as a data URI (form "uri") or bare base64 ("b64"), or its https link as given."""
        if item["path"] is None:
            self.files.append({"file": item["file"], "role": item.get("as", ""), "link": True})
            return item["url"]
        raw = item["path"].read_bytes()
        if cap and len(raw) > cap:
            raise Problem(f"{item['file']} is {_mb(len(raw))}, and {whose or self.name} takes at most {_mb(cap)} a "
                          "file. Send a smaller file (a JPEG instead of a PNG, a shorter sound), so nothing is sent.")
        mime = MIME.get(item["path"].suffix.lower(), "application/octet-stream")
        b64 = base64.b64encode(raw).decode("ascii")
        self.files.append({"file": item["file"], "role": item.get("as", ""), "bytes": len(raw)})
        value = f"data:{mime};base64,{b64}" if form == "uri" else b64
        return Inline(value, f"<{item['file']}: {len(raw)} bytes sent inline as base64>")

    def mime(self, item: dict) -> str:
        return MIME.get(Path(item["file"].split("?")[0]).suffix.lower(), "application/octet-stream")

    def no_links(self, items: list, why: str) -> None:
        linked = [x["file"] for x in items if x["path"] is None]
        if linked:
            raise Problem(f"{self.name} through Comfy Router takes files inline only ({why}), so attach "
                          f"{', '.join(linked)} as a file in the film folder instead of a link.")

    def must_link(self, items: list, what: str) -> None:
        local = [x["file"] for x in items if x["path"] is not None]
        if local:
            raise Problem(f"{self.name} through Comfy Router takes {what} only as a public https link, and the kit "
                          f"sends files inline, so {', '.join(local)} cannot go this way. Put it at a public https "
                          "link and give that as the attachment's url, or use another route (--route comfyui).")

    def most(self, items: list, n: int, what: str) -> None:
        if len(items) > n:
            raise Problem(f"{self.name} through Comfy Router takes at most {n} {what}; the order attaches "
                          f"{len(items)}.")

    # ---- settings

    def aspect(self) -> str:
        a = str(self.fields.get("aspect") or (self.film.get("frame") or {}).get("aspect") or "16:9").strip()
        return a

    def size(self, grid: int = 16) -> tuple:
        text = str(self.fields.get("size") or "").lower().replace("*", "x").strip()
        if re.match(r"^\d+x\d+$", text):
            w, h = (int(v) for v in text.split("x"))
        else:
            w, h = SIZES.get(self.aspect(), SIZES["16:9"])
            if self.aspect() not in SIZES:
                self.notes.append(f"No still size is set for aspect {self.aspect()}, so it is 2048x1152 (16:9).")
        return (w // grid * grid or grid), (h // grid * grid or grid)

    def shot_seconds(self) -> float:
        sid = self.order.get("shot")
        for s in self.film.get("shots") or []:
            if s.get("id") == sid:
                a, b = _num(s.get("start")), _num(s.get("end"))
                if a is not None and b is not None and b > a:
                    return b - a
        return 0.0

    def audio_seconds(self) -> float:
        longest = 0.0
        for x in self.of("audio"):
            if x["path"] is not None:
                try:
                    from .. import media
                    longest = max(longest, float(media.info(x["path"])["duration"]))
                except Problem:
                    pass
        return longest

    def seconds(self, lo: float, hi: float, allowed: tuple = (), default: float = 5) -> int:
        """The take length: fields.duration, else the shot's length (or the sound's, if longer), rounded up to what
        the model allows."""
        want = _num(self.fields.get("duration"))
        if want is None:
            want = max(self.shot_seconds(), self.audio_seconds()) or default
        n = int(math.ceil(want - 1e-6))
        if allowed:
            fits = [a for a in allowed if a >= n]
            got = fits[0] if fits else allowed[-1]
        else:
            got = int(min(max(n, lo), hi))
        if got != n:
            self.notes.append(f"{self.name} takes {', '.join(map(str, allowed)) if allowed else f'{lo:g} to {hi:g}'} "
                              f"seconds, so the take is {got} s (the order asks for {n}).")
        return got

    def resolution(self, default: str) -> str:
        return str(self.fields.get("resolution") or default)

    def quality(self) -> str:
        """The kit's quality for a take, "draft" or "final" (fields.quality), else ""."""
        q = str(self.fields.get("quality") or "").strip().lower()
        return q if q in KIT_QUALITY else ""

    def own_quality(self) -> str:
        """fields.quality when it is the provider's own word (GPT Image's high, Kling's pro); never draft or final."""
        q = str(self.fields.get("quality") or "").strip()
        return "" if q.lower() in KIT_QUALITY else q

    def mode(self) -> str:
        """How a moving model uses the pictures: first-frame, reference, edit, extend, regenerate, final or text."""
        m = str(self.fields.get("mode") or "").strip().lower().replace("_", "-")
        if self.fields.get("draft_task"):
            return "final"
        if m in ("first-frame", "first-last", "first-last-frame", "keyframes"):
            return "first-frame"
        if m in ("reference", "edit", "extend", "regenerate", "final", "draft-to-final"):
            return "final" if m == "draft-to-final" else m
        if self.of("audio") or self.stage in ("sung", "talk"):
            return "reference"
        if self.stage == "edit" and self.of("video"):
            return "edit"
        if self.of("image"):
            return "first-frame"
        return "text"

    def own_sound(self) -> bool:
        if "audio" in self.fields:
            return bool(self.fields.get("audio"))
        return self.stage in ("sung", "talk")

    def frames(self) -> tuple:
        """(first frame, last frame, left out) for a first-frame take: the picked still first, sheets left out."""
        imgs = [x for x in self.of("image") if x["role"] != "mask"]
        first = [x for x in imgs if x["role"] in ("first_frame", "first")]
        last = [x for x in imgs
                if x["role"] in ("last_frame", "last") or (not x["role"] and "last" in x["name"].lower())]
        rest = [x for x in imgs if x not in first and x not in last]
        if not first and rest:
            def score(x):
                text = (x["name"] + " " + x["file"]).lower()
                return 0 if ("still" in text or "first" in text or "frame" in text) else (2 if "sheet" in text else 1)
            pick = sorted(rest, key=score)[0]
            first = [pick]
            rest = [x for x in rest if x is not pick]
        if rest:
            self.notes.append(f"A first-frame take starts on one picture, so {', '.join(x['file'] for x in rest)} "
                              "stayed out of the request (the still carries her look). Set the order's mode to "
                              "reference to send them as references instead.")
        return (first[0] if first else None), (last[0] if last else None), rest

    def references(self) -> list:
        return [x for x in self.of("image") if x["role"] != "mask"]

    def masks(self) -> list:
        return [x for x in self.of("image") if x["role"] == "mask" or (not x["role"] and "mask" in x["name"].lower())]

    # ---- the body

    def body(self) -> dict:
        if not self.prompt and self.family not in ("kling-lip-sync",):
            raise Problem(f"The order {self.order.get('id', '')} has no prompt.")
        raw = self.fields.get("body")
        builder = getattr(self, "_" + self.family.replace("-", "_"), None) if self.family else None
        if builder is None:
            if isinstance(raw, dict) and raw:
                self.notes.append(f"The kit has no request shape for {self.path}, so the order's own body is sent.")
                return dict(raw)
            raise Problem(f"The kit does not know the request shape of {self.path} on Comfy Router. Give the whole "
                          "request in the order's fields.body, or order it through another route.")
        body = builder()
        if self.quality() == "draft" and self.family not in DRAFT_SIZED:
            self.notes.append(f"Quality draft: {self.who()} has no draft size here, so the draft is the same request "
                              "as a final.")
        if isinstance(raw, dict) and raw:
            _merge(body, raw)
        return body

    def who(self) -> str:
        """The order's tool in words with its id for --tool, else the model's family name."""
        ident = str(self.order.get("tool") or "").strip()
        if not ident:
            return self.name
        try:
            name = str(_tool_entry(ident).get("name") or ident)
        except Problem:
            name = self.name
        return f"{name} (--tool {ident})"

    def measure(self, body: dict) -> int:
        size = len(json.dumps(body).encode())
        if size > BODY_CAP:
            big = sorted((f for f in self.files if f.get("bytes")), key=lambda f: -f["bytes"])[:3]
            raise Problem(f"This request would be {_mb(size)}, and Comfy Router refuses any body over 100 MiB (base64 "
                          f"makes each file about a third bigger), so it was not sent. The largest files: "
                          + ", ".join(f"{f['file']} ({_mb(f['bytes'])})" for f in big) + ". Send smaller or fewer "
                          "files.")
        return size

    # images

    def _gpt_image(self) -> dict:
        w, h = self.size(16)
        body = {"prompt": self.prompt, "size": f"{w}x{h}", "n": 1}
        quality = self.own_quality() or ("high" if self.stage in ("sheet", "still") else "")
        if quality:
            body["quality"] = quality
        refs = self.references()
        self.most(refs, 16, "pictures")
        total = sum(x["path"].stat().st_size for x in refs if x["path"] is not None)
        if total > 64 * MIB:
            raise Problem(f"The pictures of this order come to {_mb(total)}, and GPT Image takes at most 64 MiB in "
                          "all.")
        for x in refs:
            x["as"] = "image"
        if refs:
            body["image"] = [self.inline(x, cap=25 * MIB) for x in refs]
        masks = self.masks()
        if masks:
            masks[0]["as"] = "mask"
            body["mask"] = self.inline(masks[0], cap=25 * MIB)
        if self.fields.get("seed") is not None:
            self.notes.append("GPT Image takes no seed, so the order's seed is not sent.")
        return body

    def _seedream(self) -> dict:
        w, h = self.size(16)
        body = {"prompt": self.prompt, "size": f"{w}x{h}", "watermark": False, "response_format": "url",
                "output_format": "png"}
        refs = self.references()
        self.most(refs, 10, "pictures")
        for x in refs:
            x["as"] = "image"
        if refs:
            body["image"] = [self.inline(x) for x in refs]
        if self.fields.get("seed") is not None:
            body["seed"] = int(self.fields["seed"])
        return body

    def _nano_banana(self) -> dict:
        refs = self.references()
        self.most(refs, 14, "pictures")
        parts = []
        for x in refs:
            x["as"] = "image"
            if x["path"] is None:
                parts.append({"fileData": {"mimeType": self.mime(x), "fileUri": self.inline(x)}})
            else:
                data = self.inline(x, "b64", cap=B64_20MB, whose=GOOGLE)
                parts.append({"inlineData": {"mimeType": self.mime(x), "data": data}})
        parts.append({"text": self.prompt})
        size = str(self.fields.get("resolution") or "2K").upper()
        return {"contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"responseModalities": ["IMAGE"],
                                     "imageConfig": {"aspectRatio": self.aspect(), "imageSize": size}}}

    def _grok_image(self) -> dict:
        shapes = ("1:1", "3:4", "4:3", "9:16", "16:9", "2:3", "3:2", "9:19.5", "19.5:9", "9:20", "20:9", "1:2", "2:1")
        if self.aspect() not in shapes:
            raise Problem(f"Grok Imagine Image makes these shapes only: {', '.join(shapes)}; not {self.aspect()}.")
        body = {"prompt": self.prompt, "model": self.path.split("/", 1)[1], "aspect_ratio": self.aspect(),
                "resolution": str(self.fields.get("resolution") or "2k").lower(), "n": 1}
        refs = self.references()
        self.most(refs, 5, "pictures")
        for x in refs:
            x["as"] = "image"
        if len(refs) == 1:
            body["image"] = {"type": "image_url", "url": self.inline(refs[0])}
        elif refs:
            body["images"] = [{"type": "image_url", "url": self.inline(x)} for x in refs]
            self.notes.append("Grok refers to several pictures as <IMAGE_0>, <IMAGE_1> and so on in the prompt.")
        if self.own_quality():
            body["quality"] = self.own_quality()
        return body

    def _flux(self) -> dict:
        body = {"prompt": self.prompt, "aspect_ratio": self.aspect(),
                "resolution": str(self.fields.get("resolution") or "2k").lower()}
        refs = self.references()
        self.most(refs, 10, "pictures")
        for x in refs:
            x["as"] = "image"
        if refs:
            body["images"] = [self.inline(x, "b64", cap=B64_20MB, whose=FLUX) for x in refs]
        if self.fields.get("seed") is not None:
            body["seed"] = int(self.fields["seed"])
        return body

    def _ideogram(self) -> dict:
        body = {"prompt": self.prompt, "num_images": 1}
        refs, masks = self.references(), self.masks()
        if self.stage == "edit" and refs:
            refs[0]["as"] = "image"
            body["image"] = self.inline(refs[0], cap=25 * MIB)
            others = refs[1:]
            self.most(others, 3 if masks else 4, "guide pictures with the edit")
            for x in others:
                x["as"] = "reference"
            if others:
                body["reference_images"] = [self.inline(x, cap=25 * MIB) for x in others]
            if masks:
                masks[0]["as"] = "mask"
                body["mask"] = self.inline(masks[0], cap=25 * MIB)
        else:
            w, h = self.size(32)
            body["size"] = f"{w}x{h}"
            self.most(refs, 5, "pictures")
            for x in refs:
                x["as"] = "image"
            if refs:
                body["images"] = [self.inline(x, cap=25 * MIB) for x in refs]
                self.notes.append("Ideogram edits the first picture and takes the rest as references.")
        if self.own_quality():
            body["quality"] = self.own_quality()
        if self.fields.get("seed") is not None:
            body["seed"] = int(self.fields["seed"])
        return body

    def _recraft(self) -> dict:
        if self.items:
            raise Problem("Recraft through Comfy Router takes words only, so the attached pictures cannot go with the "
                          "prompt. Use a tool that takes her sheet (--tool seedream-5-pro), or an order without "
                          "attachments.")
        body = {"prompt": self.prompt, "n": 1, "response_format": "url"}
        if self.fields.get("size"):
            body["size"] = str(self.fields["size"])
        return body

    # video

    def _seedance(self) -> dict:
        mode = self.mode()
        content = [{"type": "text", "text": self.prompt}]
        body = {"content": content, "watermark": False}
        if mode == "final":
            body["content"] = [{"type": "draft_task", "draft_task": {"id": str(self.fields.get("draft_task") or "")}}]
            body["resolution"] = self.resolution("1080p")
            if not body["content"][0]["draft_task"]["id"]:
                raise Problem("A final from a draft needs the draft's task id in the order's fields.draft_task.")
            return body
        if mode == "first-frame":
            first, last, _ = self.frames()
            if first:
                first["as"] = "first_frame"
                content.append({"type": "image_url", "image_url": {"url": self.inline(first)}, "role": "first_frame"})
            if last:
                last["as"] = "last_frame"
                content.append({"type": "image_url", "image_url": {"url": self.inline(last)}, "role": "last_frame"})
        else:
            refs = self.references()
            self.most(refs, 30, "pictures")
            for x in refs:
                x["as"] = "reference_image"
                content.append({"type": "image_url", "image_url": {"url": self.inline(x)}, "role": "reference_image"})
            vids = self.of("video")
            self.most(vids, 10, "videos")
            self.must_link(vids, "a video")
            for x in vids:
                x["as"] = "reference_video"
                content.append({"type": "video_url", "video_url": {"url": self.inline(x)}, "role": "reference_video"})
            auds = self.of("audio")
            self.most(auds, 10, "sounds")
            for x in auds:
                x["as"] = "reference_audio"
                content.append({"type": "audio_url", "audio_url": {"url": self.inline(x)}, "role": "reference_audio"})
            if mode in ("edit", "extend") and not vids:
                raise Problem(f"A Seedance {mode} needs the video to {mode}, at a public https link.")
            if mode in ("reference", "edit", "extend") and (refs or vids or auds):
                body["omni_reference_task_type"] = mode
        if mode == "edit":
            body["duration"] = -1
        else:
            body["duration"] = self.seconds(4, 30)
        if mode not in ("first-frame", "edit"):
            body["ratio"] = self.aspect()
        draft = bool(self.fields.get("draft")) or self.quality() == "draft"
        body["resolution"] = "480p" if draft else self.resolution("720p")
        if draft:
            body["draft"] = True
            if self.quality() == "draft":
                self.notes.append(f"Quality draft: {self.who()} makes a 480p draft (draft: true). The final is a new "
                                  "order, with --quality final.")
        elif self.quality() == "final" and not self.fields.get("resolution"):
            self.notes.append(f"Quality final: {self.who()} at 720p. On Seedance 2.5, 1080p comes only from a final "
                              "made from a 480p draft.")
        body["generate_audio"] = self.own_sound()
        if self.fields.get("seed") is not None:
            body["seed"] = int(self.fields["seed"])
        return body

    def _h3(self) -> dict:
        mode = self.mode()
        content = [{"type": "text", "text": self.prompt}]
        body = {"content": content}
        if mode == "first-frame":
            first, last, _ = self.frames()
            for item, role in ((first, "first_frame"), (last, "last_frame")):
                if item:
                    item["as"] = role
                    content.append({"type": "image_url", "image_url": {"url": self.inline(item)}, "role": role})
        elif mode == "regenerate":
            vids = self.of("video")
            if len(vids) != 1:
                raise Problem("An H3 regenerate takes exactly one video, the take to make again.")
            vids[0]["as"] = "base_video"
            content.append({"type": "video_url", "video_url": {"url": self.inline(vids[0])}, "role": "base_video"})
        elif mode != "text":
            refs, auds, vids = self.references(), self.of("audio"), self.of("video")
            self.most(refs, 9, "pictures")
            self.most(auds, 3, "sounds")
            self.most(vids, 3, "videos")
            if auds and not (refs or vids):
                raise Problem("MiniMax H3 never takes a sound as its only reference: attach the still with the vocal.")
            if sum(self._length(x) for x in auds) > 15.05:
                raise Problem("MiniMax H3 takes at most 15 seconds of sound in all; cut the slice shorter.")
            for x in refs:
                x["as"] = "reference_image"
                content.append({"type": "image_url", "image_url": {"url": self.inline(x)}, "role": "reference_image"})
            for x in vids:
                x["as"] = "reference_video"
                content.append({"type": "video_url", "video_url": {"url": self.inline(x)}, "role": "reference_video"})
            for x in auds:
                x["as"] = "reference_audio"
                content.append({"type": "audio_url", "audio_url": {"url": self.inline(x)}, "role": "reference_audio"})
        body["duration"] = self.seconds(4, 15)
        quality = self.quality()  # a final at 2K, as the kit's guide asks for H3; a draft at 768P
        size = "2K" if mode == "regenerate" or quality == "final" else "768P"
        body["resolution"] = self.resolution(size).upper()
        if quality and mode != "regenerate" and not self.fields.get("resolution"):
            self.notes.append(f"Quality {quality}: {self.who()} at {size}.")
        if mode != "first-frame":
            body["ratio"] = self.aspect()
        if self.fields.get("seed") is not None:
            body["seed"] = int(self.fields["seed"])
        if not self.own_sound() and self.stage not in ("sung", "talk"):
            self.notes.append("MiniMax H3 always makes its own sound track; the cut lays the song over it.")
        return body

    def _length(self, item: dict) -> float:
        if item["path"] is None:
            return 0.0
        try:
            from .. import media
            return float(media.info(item["path"])["duration"])
        except Problem:
            return 0.0

    def _omni(self) -> dict:
        if self.of("audio"):
            raise Problem("Gemini Omni takes no sound, so it cannot follow a vocal. Use MiniMax H3 for a sung shot.")
        if self.of("video"):
            raise Problem("Gemini Omni takes a video only through Google's Files API, which Router does not offer. "
                          "Use Seedance 2.5 edit mode for a repair.")
        aspect = self.aspect()
        if aspect not in ("16:9", "9:16"):
            raise Problem(f"Gemini Omni makes 16:9 or 9:16 only, not {aspect}.")
        refs = self.references()
        self.most(refs, 6, "pictures")
        self.no_links(refs, "Google reads links only from its own Files API")
        parts = []
        for x in refs:
            x["as"] = "image"
            parts.append({"type": "image", "data": self.inline(x, "b64", cap=B64_20MB, whose=GOOGLE),
                          "mime_type": self.mime(x)})
        parts.append({"type": "text", "text": self.prompt})
        hi = 10 if len(refs) == 2 else 15
        fmt = {"type": "video", "aspect_ratio": aspect, "resolution": self.resolution("720p"),
               "duration": f"{self.seconds(3, hi)}s"}
        return {"input": parts, "response_format": fmt}

    def _kling(self) -> dict:
        mode = self.mode()
        settings = {"duration": self.seconds(3, 30), "resolution": self.resolution("720p")}
        if mode == "text":
            return {"prompt": self.prompt, "settings": {**settings, "aspect_ratio": self.aspect()}}
        contents = [{"type": "prompt", "text": self.prompt}]
        if mode == "first-frame":
            first, last, _ = self.frames()
            for item, role in ((first, "first_frame"), (last, "last_frame")):
                if item:
                    item["as"] = role
                    contents.append({"type": role, "url": self.inline(item, "b64", cap=30_000_000, whose="Kling")})
        else:
            refs, vids = self.references(), self.of("video")
            self.most(refs, 10, "pictures")
            self.most(vids, 5, "videos")
            self.must_link(vids, "a video")
            if self.of("audio"):
                raise Problem("Kling 4.0 takes voices by Kling voice id only; for a vocal use its lip-sync or avatar "
                              "mode (fields.mode lip-sync or avatar), or MiniMax H3.")
            for x in refs:
                x["as"] = "refer_image"
                contents.append({"type": "refer_image", "url": self.inline(x, "b64", cap=30_000_000, whose="Kling")})
            for x in vids:
                role = "base_video" if mode == "edit" else "feature_video"
                x["as"] = role
                contents.append({"type": role, "url": self.inline(x)})
            settings["aspect_ratio"] = self.aspect() if self.aspect() in ("21:9", "16:9", "9:16", "1:1", "4:3", "3:4") \
                else "adaptive"
        return {"contents": contents, "settings": settings}

    def _kling_lip_sync(self) -> dict:
        auds, vids = self.of("audio"), self.of("video")
        if len(auds) != 1:
            raise Problem("Kling Lip Sync takes exactly one sound file.")
        auds[0]["as"] = "audio_file"
        inp = {"mode": "audio2video", "audio_type": "file",
               "audio_file": self.inline(auds[0], "b64", cap=5_000_000, whose="Kling Lip Sync")}
        if self.fields.get("video_id"):
            inp["video_id"] = str(self.fields["video_id"])
        else:
            if len(vids) != 1:
                raise Problem("Kling Lip Sync needs the take to sync: one video at a public https link, or a Kling "
                              "video id in fields.video_id.")
            self.must_link(vids, "the take")
            vids[0]["as"] = "video_url"
            inp["video_url"] = self.inline(vids[0])
        return {"input": inp}

    def _kling_avatar(self) -> dict:
        refs, auds = self.references(), self.of("audio")
        if len(refs) != 1 or len(auds) != 1:
            raise Problem("Kling Avatar takes one picture and one sound file.")
        refs[0]["as"] = "image"
        auds[0]["as"] = "sound_file"
        return {"image": self.inline(refs[0], "b64", cap=10_000_000, whose="Kling Avatar"),
                "sound_file": self.inline(auds[0], "b64", cap=5_000_000, whose="Kling Avatar"),
                "prompt": self.prompt, "mode": self.own_quality() or "std"}

    def _aleph(self) -> dict:
        vids = self.of("video")
        if len(vids) != 1:
            raise Problem("Runway Aleph edits one video of 30 seconds or less: attach exactly one.")
        if self._length(vids[0]) > 30.05:
            raise Problem("Runway Aleph takes a video of 30 seconds or less.")
        if len(self.prompt) > 1000:
            raise Problem(f"Runway Aleph takes a prompt of at most 1000 characters; this one has {len(self.prompt)}.")
        vids[0]["as"] = "videoUri"
        body = {"promptText": self.prompt, "videoUri": self.inline(vids[0])}
        refs = self.references()
        self.most(refs, 2, "pictures (a first and a last keyframe)")
        if refs:
            first, last = refs[0], (refs[1] if len(refs) > 1 else None)
            items = [(first, "first")] + ([(last, "last")] if last else [])
            for x, pos in items:
                x["as"] = f"promptImage {pos}"
            body["promptImage"] = [{"uri": self.inline(x), "position": pos} for x, pos in items]
        if self.fields.get("seed") is not None:
            body["seed"] = int(self.fields["seed"])
        return body

    def _veo(self) -> dict:
        mode = self.mode()
        inst = {"prompt": self.prompt}

        self.no_links(self.items, "its links must name a Google Cloud bucket of your own")

        def img(x):
            mime = self.mime(x)
            if mime not in ("image/jpeg", "image/png"):
                raise Problem(f"Veo takes JPEG or PNG pictures, not {x['file']}.")
            return {"bytesBase64Encoded": self.inline(x, "b64", cap=B64_20MB, whose=GOOGLE), "mimeType": mime}
        if mode == "first-frame":
            first, last, _ = self.frames()
            if first:
                first["as"] = "image"
                inst["image"] = img(first)
            if last:
                last["as"] = "lastFrame"
                inst["lastFrame"] = img(last)
        elif mode in ("reference",):
            refs = self.references()
            self.most(refs, 3, "pictures")
            for x in refs:
                x["as"] = "referenceImages"
            inst["referenceImages"] = [{"image": img(x), "referenceType": "asset"} for x in refs]
        vids = self.of("video")
        if vids:
            vids[0]["as"] = "video"
            inst["video"] = {"bytesBase64Encoded": self.inline(vids[0], "b64", cap=B64_20MB, whose=GOOGLE),
                             "mimeType": self.mime(vids[0])}
        aspect = self.aspect()
        if aspect not in ("16:9", "9:16"):
            raise Problem(f"Veo makes 16:9 or 9:16 only, not {aspect}.")
        lengths = (8,) if "referenceImages" in inst else (4, 6, 8)  # Vertex: reference images take 8 s only
        params = {"durationSeconds": self.seconds(4, 8, lengths), "aspectRatio": aspect,
                  "resolution": self.resolution("720p"), "generateAudio": self.own_sound(), "sampleCount": 1}
        if self.fields.get("negative_prompt"):
            params["negativePrompt"] = str(self.fields["negative_prompt"])
        if self.fields.get("seed") is not None:
            params["seed"] = int(self.fields["seed"])
        return {"instances": [inst], "parameters": params}

    def _grok_video(self) -> dict:
        body = {"prompt": self.prompt, "model": self.path.split("/", 1)[1], "duration": self.seconds(1, 15),
                "aspect_ratio": self.aspect()}
        if self.fields.get("resolution"):
            body["resolution"] = str(self.fields["resolution"])
        mode = self.mode()
        if mode == "first-frame":
            first, _, _ = self.frames()
            if first:
                first["as"] = "image"
                body["image"] = {"type": "image_url", "url": self.inline(first)}
        elif mode == "reference":
            refs = self.references()
            for x in refs:
                x["as"] = "reference_image"
            body["reference_images"] = [{"url": self.inline(x)} for x in refs]
        return body

    def _luma(self) -> dict:
        mode = self.mode()
        video = {"duration": f"{self.seconds(5, 10, (5, 10))}s", "resolution": self.resolution("720p")}
        body = {"prompt": self.prompt, "type": "video", "aspect_ratio": self.aspect(), "video": video}

        def ref(x):
            if x["path"] is None:
                return {"url": self.inline(x), "media_type": self.mime(x)}
            return {"data": self.inline(x, "b64"), "media_type": self.mime(x)}
        if mode == "first-frame":
            first, last, _ = self.frames()
            if first:
                first["as"] = "start_frame"
                video["start_frame"] = ref(first)
            if last:
                last["as"] = "end_frame"
                video["end_frame"] = ref(last)
        elif mode in ("edit", "reference") and self.of("video"):
            vid = self.of("video")[0]
            vid["as"] = "source"
            body["type"] = "video_edit"
            body["source"] = ref(vid)
        return body

    def _wan(self) -> dict:
        mode = self.mode()
        media_list = []
        if mode == "first-frame":
            first, last, _ = self.frames()
            for item, role in ((first, "first_frame"), (last, "last_frame")):
                if item:
                    item["as"] = role
                    media_list.append({"type": role, "url": self.inline(item, cap=20_000_000, whose="Wan")})
        else:
            refs, vids, auds = self.references(), self.of("video"), self.of("audio")
            self.most(refs, 10, "pictures")
            self.most(vids, 5, "videos")
            self.most(auds, 5, "sounds")
            self.must_link(vids, "a video")
            self.must_link(auds, "a sound")
            for x in refs:
                x["as"] = "reference_image"
                media_list.append({"type": "reference_image", "url": self.inline(x, cap=20_000_000, whose="Wan")})
            for x, role in [(v, "reference_video") for v in vids] + [(a, "reference_audio") for a in auds]:
                x["as"] = role
                media_list.append({"type": role, "url": self.inline(x)})
        inp = {"prompt": self.prompt}
        if media_list:
            inp["media"] = media_list
        if self.fields.get("negative_prompt"):
            inp["negative_prompt"] = str(self.fields["negative_prompt"])
        params = {"resolution": self.resolution("720P").upper(), "duration": self.seconds(2, 30),
                  "audio": self.own_sound()}
        if self.aspect() in ("16:9", "9:16", "1:1", "4:3", "3:4"):
            params["ratio"] = self.aspect()
        if self.fields.get("seed") is not None:
            params["seed"] = int(self.fields["seed"])
        return {"input": inp, "parameters": params}

    # sound

    def _eleven_voice(self) -> dict:
        voice = str(self.fields.get("voice_id") or "").strip()
        if not voice:
            raise Problem("A voice line through Comfy Router needs an ElevenLabs voice id: set it in the order's "
                          "fields.voice_id.")
        if self.items:
            self.notes.append("A voice line takes words only, so the attachments stayed out of the request.")
        body = {"inputs": [{"text": self.prompt, "voice_id": voice}]}
        if self.fields.get("language"):
            body["language_code"] = str(self.fields["language"])
        if self.fields.get("seed") is not None:
            body["seed"] = int(self.fields["seed"])
        return body

    def _eleven_sfx(self) -> dict:
        want = _num(self.fields.get("duration"))
        if want is None:
            want = self.shot_seconds() or 4.0
        seconds = round(min(max(want, 0.5), 30.0), 2)
        if seconds != round(want, 2):
            self.notes.append(f"A sound effect runs 0.5 to 30 seconds, so this one is {seconds} s.")
        if self.items:
            self.notes.append("A sound effect takes words only, so the attachments stayed out of the request.")
        body = {"text": self.prompt, "duration_seconds": seconds}
        if self.fields.get("loop"):
            body["loop"] = True
        return body

    # ---- the rest of a request

    def take(self) -> int:
        return 1 + sum(1 for r in self.order.get("requests") or [] if isinstance(r, dict) and r.get("id"))

    def key(self, body: dict, take: int) -> str:
        film = self.film
        who = [film.get("slug", ""), film.get("created", "")] if film.get("slug") else [str(self.folder or "")]
        digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        seed = json.dumps({"film": who, "order": self.order.get("id", ""), "take": take, "body": digest},
                          sort_keys=True)
        return str(uuid.uuid5(_KEY_SPACE, seed))


# ------------------------------------------------------------------ what came back

def _first(*values):
    for v in values:
        if v:
            return v
    return None


def _out(value, ext: str = "") -> dict | None:
    """One output: a link, or base64 turned into bytes."""
    if not value or not isinstance(value, str):
        return None
    if value.startswith("http"):
        out = {"url": value}
        if ext:
            out["ext"] = ext
        return out
    if value.startswith("gs://"):
        return None
    try:
        data = base64.b64decode(value.split(",", 1)[1] if value.startswith("data:") else value, validate=False)
    except (ValueError, TypeError):
        return None
    return {"data": data, "ext": ext or _sniff(data)} if data else None


def _ext(fmt: str) -> str:
    fmt = (fmt or "").lower().strip(".")
    return {"jpeg": ".jpg", "jpg": ".jpg", "png": ".png", "webp": ".webp", "mp4": ".mp4", "mov": ".mov"}.get(fmt, "")


def collect(family: str, doc) -> tuple:
    """(outputs, error, facts) from a model's own finished output."""
    outs, err, facts = [], "", {}
    d = doc if isinstance(doc, dict) else {}
    if family in ("gpt-image", "seedream", "grok-image", "ideogram", "recraft"):
        fmt = _ext(d.get("output_format", ""))
        for item in d.get("data") or []:
            o = _out(_first(item.get("b64_json"), item.get("url")), _ext(item.get("output_format", "")) or fmt)
            if o:
                outs.append(o)
        if isinstance(d.get("error"), dict) and d["error"]:
            err = d["error"].get("message") or d["error"].get("code") or "the provider reported an error"
        if d.get("block_reason"):
            err = f"refused: {d['block_reason']}"
        if family == "ideogram" and any(i.get("is_image_safe") is False for i in d.get("data") or []):
            facts["unsafe"] = True
    elif family == "seedance":
        c = d.get("content") or {}
        o = _out(c.get("video_url"), _ext(d.get("output_format", "")) or ".mp4")
        if o:
            outs.append(o)
        if c.get("last_frame_url"):
            facts["last_frame_url"] = c["last_frame_url"]
        if d.get("status") in ("failed", "expired", "cancelled") or (isinstance(d.get("error"), dict) and d["error"]):
            e = d.get("error") or {}
            err = e.get("message") or e.get("code") or f"the task {d.get('status')}"
        facts.update({k: d[k] for k in ("id", "resolution", "duration", "seed") if d.get(k) is not None})
    elif family == "h3":
        t = d.get("task") or {}
        o = _out((t.get("content") or {}).get("url"), ".mp4")
        if o:
            outs.append(o)
        if t.get("status") in ("failed", "cancelled", "expired"):
            e = t.get("error") or {}
            err = e.get("message") or e.get("code") or f"the task {t.get('status')}"
        facts.update({k: t[k] for k in ("id", "resolution", "duration", "ratio") if t.get(k) is not None})
    elif family == "nano-banana":
        for cand in d.get("candidates") or []:
            for part in (cand.get("content") or {}).get("parts") or []:
                inl, fil = part.get("inlineData") or {}, part.get("fileData") or {}
                if part.get("thought"):
                    continue
                o = _out(inl.get("data"), _sniff(b"", inl.get("mimeType", ""))) if inl.get("data") else \
                    _out(fil.get("fileUri"), _sniff(b"", fil.get("mimeType", "")))
                if o:
                    if o.get("ext") == ".bin":
                        o.pop("ext")
                    outs.append(o)
        fb = d.get("promptFeedback") or {}
        if fb.get("blockReason"):
            err = f"refused: {fb.get('blockReasonMessage') or fb['blockReason']}"
    elif family == "flux":
        r = d.get("result") or {}
        o = _out(r.get("sample"))
        if o:
            outs.append(o)
        if d.get("status") and d.get("status") != "Ready":
            err = f"the task ended as {d['status']}"
    elif family == "omni":
        for step in d.get("steps") or []:
            if step.get("type") != "model_output":
                continue
            for block in step.get("content") or []:
                if block.get("type") in ("video", "image", "audio"):
                    o = _out(_first(block.get("data"), block.get("uri")), _sniff(b"", block.get("mime_type", "")))
                    if o:
                        if o.get("ext") == ".bin":
                            o.pop("ext")
                        outs.append(o)
        if not outs and any(str(b.get("uri", "")).startswith("https://generativelanguage") for s in d.get("steps") or []
                            for b in s.get("content") or []):
            err = "the video came back as a Google file link, which needs a Google key to download"
    elif family == "kling":
        for task in d.get("data") or []:
            for o in task.get("outputs") or []:
                if o.get("type") in (None, "video"):
                    got = _out(o.get("url"), ".mp4")
                    if got:
                        outs.append(got)
            if task.get("status") == "failed":
                err = task.get("message") or "the task failed"
    elif family in ("kling-lip-sync", "kling-avatar"):
        data = d.get("data") or {}
        for v in (data.get("task_result") or {}).get("videos") or []:
            got = _out(v.get("url"), ".mp4")
            if got:
                outs.append(got)
        if data.get("task_status") == "failed":
            err = d.get("message") or "the task failed"
    elif family == "aleph":
        for url in d.get("output") or []:
            got = _out(url, ".mp4")
            if got:
                outs.append(got)
        if d.get("status") in ("FAILED", "CANCELLED"):
            err = f"the task ended as {d['status']}"
    elif family == "veo":
        resp = d.get("response") or {}
        for v in resp.get("videos") or []:
            got = _out(_first(v.get("bytesBase64Encoded"), v.get("gcsUri")), ".mp4")
            if got:
                outs.append(got)
        if isinstance(d.get("error"), dict) and d["error"]:
            err = d["error"].get("message") or "the operation failed"
        if resp.get("raiMediaFilteredCount"):
            err = err or "refused: " + "; ".join(resp.get("raiMediaFilteredReasons") or ["filtered by Google"])
    elif family == "grok-video":
        got = _out((d.get("video") or {}).get("url"), ".mp4")
        if got:
            outs.append(got)
    elif family == "luma":
        for o in d.get("output") or []:
            got = _out(o.get("url"), ".mp4" if o.get("type") == "video" else "")
            if got:
                outs.append(got)
        if d.get("state") == "failed":
            err = d.get("failure_reason") or d.get("failure_code") or "the generation failed"
    elif family == "wan":
        o = d.get("output") or {}
        got = _out(o.get("video_url"), ".mp4")
        if got:
            outs.append(got)
        if o.get("task_status") in ("FAILED", "CANCELED", "UNKNOWN"):
            err = d.get("message") or o.get("message") or f"the task ended as {o.get('task_status')}"
    else:
        for url in _links(d):
            outs.append({"url": url})
    return outs, err, facts


def _links(value, depth: int = 0) -> list:
    """Every https link under a key that names a file, for models the kit has no reader for."""
    found = []
    if depth > 6:
        return found
    if isinstance(value, dict):
        for k, v in value.items():
            named = k.lower() in ("url", "video_url", "image_url", "sample", "uri", "file_url", "audio_url")
            if isinstance(v, str) and v.startswith("https://") and named:
                found.append(v)
            else:
                found.extend(_links(v, depth + 1))
    elif isinstance(value, list):
        for v in value:
            found.extend(_links(v, depth + 1))
    return found


# ------------------------------------------------------------------ the three calls

def _headers(secret: str, key: str) -> dict:
    return {"X-API-Key": secret, "Idempotency-Key": key, "Content-Type": "application/json",
            "Accept": "application/json, */*"}


def _hold_path(folder, order: dict, take: int, ext: str = "") -> Path:
    if not folder:
        raise Problem("A synchronous Router call needs the film folder to hold its sound until make collects it.")
    return Path(folder) / "orders" / "router" / f"{order.get('id', 'order')}-{take}{ext}"


def preview(order: dict, folder) -> dict:
    """The request send() would make for the order's next take: no key needed, nothing sent."""
    plan = _Plan(order, folder)
    body = plan.body()
    size = plan.measure(body)
    take = plan.take()
    key = plan.key(body, take)
    found = bool(keys.get(KEY))
    url = BASE + plan.path + ("" if plan.sync else "/requests")
    return {"route": "router", "tool": order.get("tool", ""), "model": plan.path, "kind": plan.name,
            "delivery": "synchronous" if plan.sync else "queued", "method": "POST", "url": url,
            "headers": {"X-API-Key": "****" if found else f"(no key yet: si01.py key set {KEY})",
                        "Idempotency-Key": key, "Content-Type": "application/json"},
            "take": take, "body": _shorten(body), "body_bytes": size, "cap_bytes": BODY_CAP,
            "files": plan.files, "notes": plan.notes,
            "poll": "" if plan.sync else f"GET {BASE}{plan.path}/requests/REQUEST_ID/status, then "
                                         f"GET {BASE}{plan.path}/requests/REQUEST_ID"}


def send(order: dict, folder) -> dict:
    """Submit the order's next take. Returns {"id", "status": "sent", ...} as soon as Router has it."""
    plan = _Plan(order, folder)
    count = max(1, int(order.get("count") or 1))
    live = sum(1 for r in order.get("requests") or [] if isinstance(r, dict) and r.get("id")
               and r.get("status") != "failed")
    if live >= count:
        raise Problem(f"The order {order.get('id', '')} already has its {count} take{'s' if count > 1 else ''} sent.")
    body = plan.body()
    plan.measure(body)
    take = plan.take()
    key = plan.key(body, take)
    secret = keys.need(KEY, f"Sending {order.get('id', 'this order')} through Comfy Router")
    headers = _headers(secret, key)
    what = f"{order.get('id', 'The order')} ({plan.name} through Comfy Router)"
    note = " ".join(plan.notes)
    if plan.sync:
        hold = _hold_path(folder, order, take)  # before the call: never pay for a sound with nowhere to keep it
        hold.parent.mkdir(parents=True, exist_ok=True)
        status, hdrs, raw = _call("POST", BASE + plan.path, headers, body, timeout=SYNC_TIMEOUT, tries=4,
                                  secret=secret, what=what)
        ctype = _header(hdrs, "Content-Type")
        if "json" in ctype.lower():
            raise Problem(f"{what}: Router answered with a document instead of sound: {raw[:200]!r}")
        dest = hold.with_name(hold.name + _sniff(raw, ctype))
        dest.write_bytes(raw)
        return {"id": key, "status": "sent", "model": plan.path, "take": take, "idempotency_key": key,
                "delivery": "synchronous", "held": str(dest), "note": note}
    for attempt in range(3):
        try:
            status, hdrs, raw = _call("POST", BASE + plan.path + "/requests", headers, body, timeout=300.0,
                                      secret=secret, what=what)
            break
        except Problem as exc:
            if "Too many of your requests" in str(exc) and attempt < 2:
                time.sleep(6.0)  # the same key is still being admitted: resend it, Router answers the first handle
                continue
            raise
    doc = _json(raw, "Comfy Router")
    rid = str(doc.get("request_id") or _header(hdrs, "X-Comfy-Request-Id") or "")
    if not rid:
        raise Problem(f"{what}: Router accepted the request but gave no request id.")
    dropped = _header(hdrs, "X-Comfy-Router-Dropped-Params")
    if dropped:
        note = (note + f" Router dropped these fields: {dropped}.").strip()
    return {"id": rid, "status": "sent", "model": plan.path, "take": take, "idempotency_key": key,
            "delivery": "queued", "queue_position": doc.get("queue_position"),
            "replayed": _header(hdrs, "Idempotent-Replayed").lower() == "true", "note": note}


def poll(order: dict, req: dict, folder) -> dict:
    """Ask once how one request is doing. Returns {"status": "sent"|"running"|"done"|"failed", "outputs", "error",
    "wait"}; outputs are links to download at once, or bytes with their extension."""
    rid = str((req or {}).get("id") or "").strip()
    if not rid:
        return {"status": "failed", "outputs": [], "error": "The request has no id."}
    path = str((req or {}).get("model") or "") or _model(order)
    path = path[len(BASE):] if path.startswith(BASE) else path
    if not _PATH.match(path):
        raise Problem(f"{path!r} is not a Comfy Router model path.")
    family = _family(path)
    what = f"{order.get('id', 'The order')} ({NAMES.get(family, path)} through Comfy Router)"
    if path in SYNC_ONLY:
        return _poll_held(order, req, folder, rid, path, what)
    if not re.match(r"^[0-9a-f-]{36}$", rid):
        raise Problem(f"{rid!r} is not a Router request id.")
    secret = keys.need(KEY, f"Asking Comfy Router about {order.get('id', 'this order')}")
    headers = {"X-API-Key": secret, "Accept": "application/json"}
    base = f"{BASE}{path}/requests/{rid}"
    try:
        _, hdrs, raw = _call("GET", base + "/status", headers, timeout=60.0, secret=secret, what=what)
    except Problem as exc:
        text = str(exc)
        if "24 hours" in text or "no request with that id" in text:
            return {"status": "failed", "outputs": [], "error": text}
        raise
    st = _json(raw, "Comfy Router")
    state = str(st.get("status") or "")
    wait = _wait(hdrs)
    if state in ("IN_QUEUE", "IN_PROGRESS"):
        return {"status": "sent" if state == "IN_QUEUE" else "running", "outputs": [], "error": "",
                "queue_position": st.get("queue_position"), "wait": wait}
    if state != "COMPLETED":
        return {"status": "running", "outputs": [], "error": "", "wait": wait or 10}
    etype = str(st.get("error_type") or "")
    if etype:
        detail = ""
        try:
            _call("GET", base, headers, timeout=60.0, tries=1, secret=secret, what=what)
        except Problem as exc:
            detail = str(exc)
        message = detail if detail.startswith(what) else f"{what}: {ERRORS.get(etype, etype.replace('_', ' '))}."
        return {"status": "failed", "outputs": [], "error": message, "error_type": etype}
    try:
        status, hdrs, raw = _call("GET", base, headers, timeout=300.0, tries=3, secret=secret, what=what)
    except Problem as exc:  # how the request itself ended (gone, refused) fails the take; trouble on the way back
        etype = str(getattr(exc, "error_type", "") or "")  # does not: Router keeps the result 24 hours
        if etype in ("result_expired", "request_not_found", "content_policy_violation", "invalid_input", "no_output",
                     "provider_error", "provider_timeout", "cancelled", "queue_timeout"):
            return {"status": "failed", "outputs": [], "error": str(exc), "error_type": etype}
        raise  # the network or a busy Router: make keeps the take out and asks again, never sending a new one
    if status == 202:
        return {"status": "running", "outputs": [], "error": "", "wait": _wait(hdrs) or 10}
    ctype = _header(hdrs, "Content-Type").lower()
    if "json" not in ctype and raw and not raw.lstrip().startswith((b"{", b"[")):
        return {"status": "done", "outputs": [{"data": raw, "ext": _sniff(raw, ctype)}], "error": ""}
    doc = _json(raw, "Comfy Router")
    outs, err, facts = collect(family, doc)
    if err:
        return {"status": "failed", "outputs": outs, "error": f"{what}: {err}.", "facts": facts}
    if not outs:
        return {"status": "failed", "outputs": [], "error": f"{what}: the model finished but sent no file back.",
                "facts": facts}
    res = {"status": "done", "outputs": outs, "error": "", "facts": facts}
    f = order.get("fields") or {}
    drafted = str(f.get("quality") or "").strip().lower() == "draft" or f.get("draft") is True
    if family == "seedance" and drafted and isinstance(facts.get("id"), str) and facts["id"]:
        # a Seedance draft's task id: a final made from it (mode final, content draft_task) keeps its motion, so it
        # goes with the take, as ComfyUI's Draft model gives it (si01.py order take --final-from)
        res["info"] = {"draft_task_id": facts["id"]}
        for o in outs:
            o["meta"] = {**(o.get("meta") or {}), "draft_task_id": facts["id"]}
    return res


def _poll_held(order: dict, req: dict, folder, key: str, path: str, what: str) -> dict:
    """A synchronous call already ran in send(): hand over the held sound, or ask Router to replay it (same key,
    same body: not charged again) when the held file is gone."""
    take = int((req or {}).get("take") or 0)
    held = Path(req["held"]) if (req or {}).get("held") else None
    if (held is None or not held.is_file()) and take and folder:
        found = sorted(_hold_path(folder, order, take).parent.glob(f"{order.get('id', 'order')}-{take}.*"))
        held = found[0] if found else None
    if held is not None and held.is_file():
        raw = held.read_bytes()
        return {"status": "done", "outputs": [{"data": raw, "ext": held.suffix or _sniff(raw)}], "error": ""}
    plan = _Plan(order, folder)
    body = plan.body()
    secret = keys.need(KEY, f"Collecting {order.get('id', 'this order')} from Comfy Router")
    _, hdrs, raw = _call("POST", BASE + path, _headers(secret, key), body, timeout=SYNC_TIMEOUT, tries=3,
                         secret=secret, what=what)
    ctype = _header(hdrs, "Content-Type")
    if "json" in ctype.lower():
        return {"status": "failed", "outputs": [], "error": f"{what}: Router answered with a document, not sound."}
    return {"status": "done", "outputs": [{"data": raw, "ext": _sniff(raw, ctype)}], "error": ""}
