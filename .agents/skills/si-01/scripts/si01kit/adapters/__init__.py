"""Connectors to hosted models: one module per route, all with the same three functions.

    send(order, folder) -> dict     submit one order; return {"id": "...", "status": "sent"} without waiting long
    poll(order, req, folder) -> dict   ask once how a request is doing; return {"status": "sent"|"running"|"done"|"failed",
                                      "outputs": [{"url": "..."} or {"data": b"...", "ext": ".png"}], "error": ""}
    preview(order, folder) -> dict  the request that would be sent, with every key masked (for --dry-run)

Each module also sets KEY (the key name it needs, or None) and TESTED (route ids we have run for real). make.py
calls them; nothing else does. Keys come only from keys.need(); they are never logged or written anywhere.
Shared here: HTTP with back-off on 429 and 5xx, multipart bodies, data URIs and downloads, standard library only.
"""

from __future__ import annotations

import base64
import http.client
import importlib
import json
import mimetypes
import platform
import random
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from ..out import Problem

ROUTES = {
    "router": "comfy_router",     # Comfy Router: one Comfy key, plain REST, no ComfyUI needed
    "comfyui": "comfyui",         # a ComfyUI server of the person's own, running partner nodes with their Comfy key
    "elevenlabs": "elevenlabs",   # ElevenLabs direct
    "fal": "rest", "replicate": "rest", "openrouter": "rest", "openai": "rest", "gemini": "rest", "xai": "rest",
    "byteplus": "rest", "minimax": "rest",
}
USER_AGENT = "si01-kit/1 (+https://github.com)"


def get(route: str):
    """The connector module for a route, or a Problem saying the route has no connector."""
    name = ROUTES.get(route)
    if not name:
        raise Problem(f"The route {route!r} has no connector. Use a paste card (--route paste) or another route.")
    try:
        return importlib.import_module(f"{__name__}.{name}")
    except ImportError as exc:
        raise Problem(f"The connector for {route} is not built yet ({exc.name}).")


def mask(text: str, secret: str | None) -> str:
    return text.replace(secret, "****") if secret and isinstance(text, str) else text


def certificates_missing() -> bool:
    """True on a Mac whose Python has no root certificates to check a secure connection with: Python from python.org
    has none until its Install Certificates.command is run once."""
    if platform.system() != "Darwin":
        return False
    try:
        return not ssl.create_default_context().cert_store_stats().get("x509_ca")
    except (ssl.SSLError, OSError, ValueError):
        return False


def certificate_hint() -> str:
    """What to do when a secure connection fails its certificate check on this computer."""
    if platform.system() == "Darwin":
        folder = f"Python {sys.version_info.major}.{sys.version_info.minor}"
        return ("On a Mac, Python from python.org has no root certificates until they are installed once: open "
                f"Applications, then the {folder} folder, and run Install Certificates.command "
                f"(/Applications/{folder}/Install Certificates.command). Then run the command again.")
    return ("A network that looks inside secure connections (a company proxy or a filter) causes this, and so does "
            "a clock set far wrong. Check those, then run the command again.")


def _cert_failure(exc) -> bool:
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, ssl.SSLCertVerificationError) or isinstance(exc, ssl.SSLCertVerificationError):
        return True
    return "CERTIFICATE_VERIFY_FAILED" in str(reason)


class Unanswered(Exception):
    """A paid request went out and no whole answer came back: a timeout or a dropped connection after it was sent, or
    a gateway's 502 or 504 in front of a provider that may still be making it. Not a Problem on purpose: make.py
    marks such a take unknown and never sends it again (a Problem means nothing reached the provider, so the next
    make sends it), and tells the person to look for it in the provider's own history."""


def _unanswered(method: str, url: str, secret: str | None, why: str) -> str:
    return (f"{method} {mask(url, secret)} went out and no whole answer came back ({why[:160]}), so the provider may "
            "have made it. It is not sent again by itself.")


def request(method: str, url: str, headers: dict | None = None, body=None, timeout: float = 120.0,
            tries: int = 5, secret: str | None = None, once: bool = False) -> tuple[int, dict, bytes]:
    """One HTTP call with back-off: 429 and 5xx are retried with growing waits (and Retry-After when given).
    body may be a dict (sent as JSON), bytes, or None. Returns (status, headers, raw bytes). Errors that will not
    get better (4xx other than 429) raise a Problem with the provider's own message, the key masked, and the HTTP
    status as its .status. With once (a paid request with no idempotency key, which a provider would make and charge
    twice), only what never reached the provider is tried again: a 429, a 500 or 503 (the server's own word that it
    did not make it) and a connection that never carried the request. A timeout or a dropped connection after it went
    out, or a gateway's 502, 504 or 52x, raises Unanswered at once."""
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    data = None
    if isinstance(body, (dict, list)):
        data = json.dumps(body).encode()
        hdrs.setdefault("Content-Type", "application/json")
    elif isinstance(body, (bytes, bytearray)):
        data = bytes(body)
    wait = 2.0
    last = ""
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        final = attempt + 1 >= tries  # no wait after the last try: nothing follows it
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.status, dict(res.headers), res.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read() or b""
            last = mask(raw.decode("utf-8", "replace")[:400], secret)
            if once and (exc.code in (502, 504) or exc.code >= 520):  # a gateway's word: the provider may be making it
                raise Unanswered(_unanswered(method, url, secret, f"HTTP {exc.code}: {last}"))
            if exc.code == 429 or exc.code >= 500:
                after = exc.headers.get("Retry-After") if exc.headers else None
                pause = float(after) if after and after.replace(".", "", 1).isdigit() else wait
                if not final:
                    time.sleep(min(60.0, pause) + random.random())
                wait *= 2
                continue
            problem = Problem(f"{method} {mask(url, secret)} was refused ({exc.code}): {last}")
            problem.status = exc.code  # a caller tells a request that is gone (404, 410) from other refusals by it
            raise problem
        except (OSError, http.client.HTTPException) as exc:  # URLError: never sent; the rest: lost on the way back
            if _cert_failure(exc):  # it will not get better by waiting: say what to do at once
                host = urllib.parse.urlsplit(url).hostname or "the server"
                raise Problem(f"The secure connection to {host} failed its certificate check, so nothing was sent. "
                              + certificate_hint())
            last = mask(str(getattr(exc, "reason", exc)) or type(exc).__name__, secret)
            if once and not isinstance(exc, urllib.error.URLError):  # it went out, and its answer was lost
                raise Unanswered(_unanswered(method, url, secret, last))
            if not final:
                time.sleep(wait)
            wait *= 2
    raise Problem(f"{method} {mask(url, secret)} kept failing after {tries} tries: {last}")


def json_call(method: str, url: str, headers: dict | None = None, body=None, timeout: float = 120.0,
              secret: str | None = None) -> dict:
    status, _, raw = request(method, url, headers, body, timeout, secret=secret)
    try:
        return json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise Problem(f"{mask(url, secret)} answered with something that is not JSON ({status}).")


def multipart(fields: dict, files: dict) -> tuple[bytes, str]:
    """A multipart/form-data body. files maps a field name to a path (or a list of paths)."""
    boundary = "si01" + uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        if value is None:
            continue
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    for name, paths in files.items():
        for path in paths if isinstance(paths, (list, tuple)) else [paths]:
            p = Path(path)
            ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{p.name}\"\r\n"
                         f"Content-Type: {ctype}\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def data_uri(path) -> str:
    p = Path(path)
    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    return f"data:{ctype};base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def download(url: str, dest: Path, headers: dict | None = None, secret: str | None = None) -> Path:
    """Fetch a result at once: hosted results expire (hours, sometimes one)."""
    status, hdrs, raw = request("GET", url, headers, timeout=600.0, secret=secret)
    if not raw:
        raise Problem(f"{mask(url, secret)} returned an empty file.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.suffix:
        ext = mimetypes.guess_extension((hdrs.get("Content-Type") or "").split(";")[0].strip()) or ".bin"
        dest = dest.with_suffix(ext)
    dest.write_bytes(raw)
    return dest


_ENDING = re.compile(r"\.[a-z0-9]{1,5}")


def _ending(text) -> str:
    """A file ending that is only a dot and letters or digits, else ''. A ':' in a name on Windows writes a hidden
    stream beside the file instead of the file, so an ending from a web address is never taken as it is."""
    text = str(text or "").lower()
    return text if _ENDING.fullmatch(text) else ""


def save_output(output: dict, dest_stem: Path, secret: str | None = None) -> Path:
    """Write one output ({"url"} or {"data", "ext"}) next to dest_stem, keeping the right extension."""
    if output.get("data") is not None:
        dest = dest_stem.with_suffix(_ending(output.get("ext")) or ".bin")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(output["data"])
        return dest
    url = output.get("url") or ""
    if url.startswith("data:"):
        head, comma, b64 = url.partition(",")
        try:
            raw = base64.b64decode(b64) if comma else b""
        except ValueError:  # binascii.Error: make saves inside except (Problem, OSError), so it must be a Problem
            raw = b""
        if not raw:
            raise Problem(f"A result came back as a data address with no base64 file in it ({url[:60]}).")
        ext = _ending(mimetypes.guess_extension(head[5:].split(";")[0])) or ".bin"
        dest = dest_stem.with_suffix(ext)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        return dest
    guess = _ending(Path(urllib.parse.urlsplit(url).path).suffix) or _ending(output.get("ext"))
    return download(url, dest_stem.with_suffix(guess), secret=secret)
