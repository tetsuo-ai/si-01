"""`si01.py make [ORDER...]`: send locked orders, collect what came back, and file what was saved by hand.

One pass per call, so nothing runs in the background and any session picks up from the orders themselves.

- A held film (si01.py hold) sends nothing: make refuses, and a pass that sees the hold go on stops at once.
- Only orders the person locked are sent (si01.py lock orders:STAGE), and only while that yes still covers them: an
  order that changed since, or a batch that gained an order, is left with the lock command to run. When nothing can
  go out for want of a lock, make refuses with that command.
- API routes (Comfy Router, your own ComfyUI, the one-key services) go through the route's connector (adapters).
  Each request is written into the order before anything waits, with its take number and the takes it stands for,
  so a rerun never sends twice: a connector that makes one take per call is called once per take, and one that
  posts every take in one call (your own ComfyUI's) once. A request that was being sent when make stopped is never
  sent again: it is marked unknown, since it may have reached the provider. Requests sent by an earlier call are
  asked once how they are doing, and outputs are saved at once, since hosted results expire. With --wait, make keeps
  asking until that many seconds pass, waiting between asks as long as the connector says (Router's Retry-After).
- The request record: everything the connector's send() returned (its id, model, take number, a held file, a status
  link and any other field of its own; never the files), the status, the time it went out and was last asked about,
  and what the connector's poll() reported besides the files (info, such as a Seedance draft's task id; facts; meta).
  A draft take's task id is also written into the take's own record (takes/ID-N.json, its "meta"), and make says how
  the draft's final will be made: si01.py order take --final-from ID keeps the draft's motion where its route can.
- A failed request stays in the order: the take number is part of Comfy Router's Idempotency-Key, so the numbers
  never shift and a rerun never pays twice. The order goes on until the requests that did not fail reach its
  count: each take it lacks is sent once per make, so a take that failed is made again by a new take, with a new
  number, on the same make (when the failure is found before the sending) or the next. When the person has written
  a later attempt at the same target (tk-s01-02 after tk-s01-01), that attempt takes the failed take's place.
- A take the provider refused for its words or pictures (the connector's error_type content_policy_violation or
  invalid_input, from send() or poll(), or on a Problem send() raised) is never sent again: the order ends failed
  (done, if some of its takes came back), and make says to rewrite the prompt and order a new attempt.
- When a request's files cannot be saved (a download that broke off, a full disk), the request goes back to "sent",
  so the next make asks for it again and saves what is still missing.
- Paste orders: files saved in drop/ as ORDER-ID.EXT or ORDER-ID-N.EXT are filed beside the others. Every make (a
  dry run too) first makes each paste card follow its order (cards.sync), so a draft changed by hand reaches its
  card and orders/cards.html before anyone pastes it. A card whose order has no yes yet, or changed since its yes,
  is named with the lock command, as an API order is.
- Agent orders (Suno's tools and the other tools an agent calls): make says which tool to call with which fields and
  where to save the file in drop/; the next make files it.

Outputs are saved as sheets/ID-N.png, stills/ID-N.png, takes/ID-N.mp4, voice/ID-N.mp3, sfx/ID-N.wav or
song/made/ID-N.wav, each with ID-N.json beside it (the order, the tool, the route, the prompt's hash, the time, the
request, the take number and the output's own "meta" from the connector, such as a voice-design preview's generated
voice id). Results never become picks by themselves: the person, or the agent with the person's yes, runs
si01.py pick. --dry-run prints what each connector would send (its preview, every key masked) and sends nothing:
for an order with the person's yes, and also for a draft before its lock, so the person sees the real request they
are saying yes to. Sending still needs the lock, and a dry run of drafts ends with the lock command.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import time
from pathlib import Path

from . import adapters, cards, film, media, tools
from .out import Problem, arg, done, now, r3, read_json, write_json

PASTE = ("paste", "app")
LIVE = ("sent", "running")
ENDED = ("done", "failed", "unknown")
STAGE_DIR = {"sheet": "sheets", "still": "stills", "take": "takes", "sung": "takes", "talk": "takes", "voice": "voice",
             "sfx": "sfx", "song": "song/made"}
KIND_EXT = {"picture": media.IMAGE_EXT, "video": media.VIDEO_EXT, "sound": media.AUDIO_EXT}
RUNNING = "make.running"
STATUS = {"completed": "done", "complete": "done", "succeeded": "done", "success": "done", "finished": "done",
          "error": "failed", "failure": "failed", "canceled": "failed", "cancelled": "failed", "expired": "failed",
          "in_progress": "running", "processing": "running", "pending": "running", "queued": "running",
          "in_queue": "running", "starting": "running", "submitted": "sent"}
MINE = ("id", "status", "outputs", "at", "takes", "saved", "checked", "error")  # make's own keys in a request
POLLED = ("info", "facts", "meta", "error_type")  # what a poll reports besides the files, kept in the request
SECRET = re.compile(r"(^key|api[_-]?key|secret|token|password|authori[sz]ation|cookie|headers?)$", re.I)  # never kept
# A refusal of the order's words or pictures: the same request would be refused again, so it is never sent again.
REFUSED = {"content_policy_violation": "for its words or pictures", "invalid_input": "as written"}
REWRITE = {"sheet": "the description in film.json", "voice": "the line's words or direction in film.json",
           "sfx": "the cue's words in film.json", "song": "the style or the lyrics"}  # else the shot's words
SUNO_STEPS = ("Wait for the result with audio-wait, giving it every id the call returned, with until: complete.",
              "Download each one with audio-download, format wav. If it answers requires_credit, a download would "
              "spend one of the person's download credits: ask them, and call it again with confirm: true only on "
              "their yes.")


# ------------------------------------------------------------------ orders on disk

def _path(folder: Path, order: dict) -> Path:
    return folder / "orders" / f"{order['id']}.json"


def _save(folder: Path, order: dict) -> None:
    write_json(_path(folder, order), order)


def _load(folder: Path, wanted: list) -> list:
    orders = []
    for p in sorted((folder / "orders").glob("*.json")):
        if p.name.startswith("."):  # macOS writes ._NAME beside files on some drives: never an order
            continue
        try:
            o = read_json(p)
        except Problem:
            continue
        if isinstance(o, dict) and o.get("id") == p.stem:
            o.setdefault("requests", [])
            o.setdefault("results", [])
            orders.append(o)
    if wanted:
        by_id = {o["id"]: o for o in orders}
        unknown = [w for w in wanted if w not in by_id]
        if unknown:
            raise Problem(f"No order {', '.join(unknown)} in this film. Orders: "
                          + (", ".join(list(by_id)[:30]) or "none yet (si01.py order STAGE)"))
        orders = [by_id[w] for w in dict.fromkeys(wanted)]
    return orders


def _route(order: dict) -> str:
    route = str(order.get("route") or "")
    return "paste" if route in PASTE else route


def _count(order: dict) -> int:
    try:
        return max(1, int(order.get("count") or 1))
    except (TypeError, ValueError):
        return 1


def _status(value) -> str:
    s = str(value or "").strip().lower()
    return STATUS.get(s, s)


def connector(route: str):
    """The module that sends for a route: one placed in adapters.ROUTES itself, else the route's own module."""
    entry = adapters.ROUTES.get(route)
    if entry is not None and not isinstance(entry, str) and hasattr(entry, "send"):
        return entry
    return adapters.get(route)


def _held(folder: Path) -> bool:
    try:
        return bool(film.load(folder).get("held"))
    except Problem:
        return False


# ------------------------------------------------------------------ the person's yes

def _covered(folder: Path, data: dict) -> tuple:
    """({order file: lock name} for every orders lock that still covers what is there now, {file: stale lock name})."""
    good, stale = {}, {}
    for name, rec in (data.get("locks") or {}).items():
        if not name.startswith("orders:") or not isinstance(rec, dict):
            continue
        state = film.lock_state(folder, data, name)
        for f in rec.get("files") or []:
            if state == "locked":
                good[f] = name
            else:
                stale.setdefault(f, name)
    return good, stale


def _lock_cmd(folder: Path, stages: list, one: bool = False) -> str:
    """The locks of these stages' orders in words, or with one, the first alone: a next command runs as it stands."""
    found = [f"si01.py lock orders:{s} --film {arg(folder)}" for s in dict.fromkeys(stages)]
    return found[0] if one else ", then ".join(found)


# ------------------------------------------------------------------ one make at a time

def _alive(pid) -> bool | None:
    """Whether the process that wrote orders/make.running still runs on this computer: True, False, or None when the
    system cannot say. A make that was killed (a closed window, an agent's tool that timed out) leaves the file
    behind, and only this tells the next make it may go on."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if os.name == "nt":  # never os.kill there: on Windows it ends the process instead of asking about it
        return _alive_windows(pid)
    try:
        os.kill(pid, 0)  # signal 0 only asks whether the process is there
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # it runs, as another user
    except OSError:
        return None
    return True


def _alive_windows(pid: int) -> bool | None:
    """Windows: open the process for a query and read its exit code, which is 259 while it still runs."""
    try:
        import ctypes  # noqa: PLC0415 - Windows only
        from ctypes import wintypes  # noqa: PLC0415
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except (ImportError, OSError, AttributeError):
        return None
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.GetExitCodeProcess.restype = wintypes.BOOL
    k32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        error = ctypes.get_last_error()
        if error == 87:  # ERROR_INVALID_PARAMETER: no process has this id
            return False
        if error == 5:  # ERROR_ACCESS_DENIED: it runs, as another user
            return True
        return None
    try:
        code = wintypes.DWORD()
        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        return code.value == 259  # STILL_ACTIVE
    finally:
        k32.CloseHandle(handle)


class _Running:
    """orders/make.running while a pass runs, so two makes never send the same order twice."""

    def __init__(self, folder: Path):
        self.path = folder / "orders" / RUNNING

    def _stale(self) -> bool:
        try:
            info = json.loads(self.path.read_text(encoding="utf-8") or "{}")
            age = time.time() - self.path.stat().st_mtime
        except FileNotFoundError:
            return True
        except (OSError, ValueError):
            info, age = {}, 0.0
        pid = info.get("pid")
        if pid and info.get("host") == platform.node():
            alive = _alive(pid)
            if alive is not None:
                return not alive
            return age > 3600
        return age > 3 * 3600

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._stale():
                    try:
                        self.path.unlink()
                    except FileNotFoundError:
                        pass
                    continue
                raise Problem(f"Another make is running for this film. Wait for it to finish; if none is running, "
                              f"delete {self.path} and run make again.")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "host": platform.node(), "at": now()}, fh)
            return self
        raise Problem(f"Could not mark this make as running: delete {self.path} and run make again.")

    def __exit__(self, *exc):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        return False


# ------------------------------------------------------------------ saving results

def _kind(order: dict) -> str:
    return cards.kind_of(order)


def _dir(order: dict) -> str:
    if order.get("stage") == "edit":
        return "takes" if _kind(order) == "video" else "stills"
    return STAGE_DIR.get(order.get("stage", ""), "stills")


def _next_n(folder: Path, order: dict) -> int:
    rx = re.compile(rf"^{re.escape(order['id'])}-(\d+)$")
    used = {0}
    for p in (folder / _dir(order)).glob(f"{order['id']}-*"):
        m = rx.match(p.stem)
        if m:
            used.add(int(m.group(1)))
    for r in order.get("results") or []:
        m = rx.match(Path(r).stem)
        if m:
            used.add(int(m.group(1)))
    return max(used) + 1


def _facts(path: Path) -> dict:
    try:
        info = media.info(path)
    except Problem as exc:
        return {"unreadable": str(exc)}
    keep = ("duration", "width", "height", "fps", "has_video", "has_audio")
    return {k: (r3(info[k]) if isinstance(info.get(k), float) else info.get(k)) for k in keep if k in info}


def _sidecar(folder: Path, order: dict, path: Path, request: str, source: str = "", take=None, meta=None) -> dict:
    """ID-N.json beside a saved file: where it came from, and the output's own meta from the connector."""
    facts = _facts(path)
    record = {"order": order["id"], "stage": order.get("stage", ""), "shot": order.get("shot", ""),
              "tool": order.get("tool", ""), "route": order.get("route", ""),
              "prompt_hash": hashlib.sha256((order.get("prompt") or "").encode("utf-8")).hexdigest(),
              "at": now(), "request": request, "file": film.rel(folder, path), "facts": facts}
    if isinstance(take, int) and take > 0:
        record["take"] = take
    if source:
        record["from"] = source
    if meta:
        record["meta"] = _kept(meta)
    write_json(path.with_suffix(".json"), record)
    return record


def _look(folder: Path, data: dict, order: dict, rel: str, facts: dict) -> list:
    """What a saved file shows at a glance: its shape against the film's, its length, its sound."""
    notes = []
    if facts.get("unreadable"):
        return [f"{rel} cannot be read as media: {facts['unreadable']}"]
    frame = data.get("frame") or {}
    kind = _kind(order)
    w, h = facts.get("width") or 0, facts.get("height") or 0
    if kind in ("picture", "video") and w and h and frame.get("width") and frame.get("height"):
        want = int(frame["width"]) / int(frame["height"])
        if abs(w / h - want) > 0.02:
            notes.append(f"{rel} is {w}x{h}, not the film's {frame.get('aspect') or 'frame'} shape.")
    want_s = float((order.get("fields") or {}).get("duration") or 0)
    got_s = float(facts.get("duration") or 0)
    need = float((order.get("info") or {}).get("need") or 0) if order.get("stage") in ("sung", "talk") else 0.0
    if kind == "video" and need and got_s:  # a sung or talking take follows its slice, not the length rounded up
        if got_s + 0.5 / max(1.0, float((order.get("info") or {}).get("fps") or 24)) < need:
            notes.append(f"{rel} runs {got_s:.2f} s, shorter than its {need:.2f} s slice.")
    elif kind == "video" and want_s and got_s and got_s + 0.25 < want_s:
        notes.append(f"{rel} runs {got_s:.2f} s, shorter than the {want_s:g} s the order asked for.")
    if kind == "video" and order.get("stage") in ("sung", "talk") and not facts.get("has_audio"):
        notes.append(f"{rel} has no sound: check its mouth against the slice by eye, or lay the slice under it.")
    if kind == "sound" and not facts.get("has_audio"):
        notes.append(f"{rel} has no sound in it.")
    return notes


# ------------------------------------------------------------------ one pass

class Report:
    def __init__(self):
        self.sent, self.saved, self.filed, self.waiting = [], [], [], []
        self.unlocked, self.stale, self.failed, self.unknown = [], [], [], []
        self.agent, self.paste_waiting, self.stray, self.looks = [], [], [], []
        self.errors, self.no_connector, self.replaced = [], [], []
        self.held = False
        self.due: dict = {}  # id(request) -> the clock time its connector said to ask again (Retry-After)

    def did(self) -> bool:
        return bool(self.sent or self.saved or self.filed or self.agent or self.failed or self.unknown or self.replaced)


def _takes(req: dict) -> int:
    """How many takes one request stands for (one, unless a connector posted several in one call)."""
    t = req.get("takes") if isinstance(req, dict) else None
    return t if isinstance(t, int) and t > 0 else 1


def _out(order: dict) -> int:
    """The takes the order's requests stand for, the failed ones left out: those are made again by new takes. An
    unknown request counts, since it may have reached the provider, so it is never sent twice."""
    return sum(_takes(r) for r in order.get("requests") or [] if isinstance(r, dict) and r.get("status") != "failed")


def _next_take(order: dict) -> int:
    """The number of the next take: one more than every take the order's requests stand for, failed ones included,
    so a number is never used twice (Comfy Router's Idempotency-Key is made from it)."""
    return 1 + sum(_takes(r) for r in order.get("requests") or [] if isinstance(r, dict))


def _clear(value):
    """value without any field named like a key, a token or a header, however deep (keys never go into an order)."""
    if isinstance(value, dict):
        return {k: _clear(v) for k, v in value.items() if not SECRET.search(str(k))}
    if isinstance(value, list):
        return [_clear(v) for v in value]
    return value


def _kept(value):
    """A connector's value as the order keeps it: plain JSON, with bytes and inline files cut down to a note."""
    return _clear(json.loads(json.dumps(_short(value, 2000), ensure_ascii=False, default=str)))


def _keep_sent(req: dict, res: dict) -> None:
    """Every field send() returned, except make's own, the files and anything named like a key: a connector's poll()
    reads them back (the Router's model, take and held file; fal's status link)."""
    for k, v in res.items():
        if k not in MINE and not SECRET.search(str(k)):
            req[k] = _kept(v)


def _keep_polled(req: dict, res: dict) -> None:
    """What poll() reported besides the files and the status: info (a Seedance draft's task id), facts, meta."""
    for k in POLLED:
        v = res.get(k)
        if v in (None, "", [], {}):
            continue
        v = _kept(v)
        req[k] = {**req[k], **v} if isinstance(v, dict) and isinstance(req.get(k), dict) else v


def _seconds(value) -> float:
    try:
        s = float(value)
    except (TypeError, ValueError):
        return 0.0
    return s if s > 0 else 0.0


def _failed_takes(order: dict) -> bool:
    return any(isinstance(r, dict) and r.get("status") == "failed" for r in order.get("requests") or [])


def _refused(order: dict) -> bool:
    """True when the provider refused one of the order's takes for its words or pictures: it is never sent again."""
    return any(isinstance(r, dict) and r.get("status") == "failed" and r.get("error_type") in REFUSED
               for r in order.get("requests") or [])


def _newer(folder: Path, order: dict) -> str:
    """The id of a later attempt at the same target (tk-s01-02 after tk-s01-01), or ""."""
    m = re.match(r"^(.+)-(\d+)$", order["id"])
    if not m:
        return ""
    base, n = m.group(1), int(m.group(2))
    later = []
    for p in (folder / "orders").glob(f"{base}-*.json"):
        k = re.match(rf"^{re.escape(base)}-(\d+)$", p.stem)
        if k and int(k.group(1)) > n:
            later.append((int(k.group(1)), p.stem))
    return max(later)[1] if later else ""


def _whole(conn, route: str) -> bool:
    """True when the route's connector posts every take it is given in one call: your own ComfyUI's does (one prompt
    per take, or one prompt for a node that counts its own pictures). The others make one take per call and number
    it from the requests already out. A connector may say which with WHOLE_ORDER = True or False."""
    flag = getattr(conn, "WHOLE_ORDER", None)
    return bool(flag) if flag is not None else route == "comfyui"


def _handed(order: dict, whole: bool) -> dict:
    """What a connector is given: the order as it stands (the requests already out, not the one being written now).
    A whole-order connector gets the takes still missing as its count; the others get the order's own count."""
    copy = json.loads(json.dumps(order))
    if whole:
        copy["count"] = max(1, _count(order) - _out(order))
    return copy


def _settle(order: dict) -> None:
    """The order's status from its requests and results."""
    route = _route(order)
    reqs = order.get("requests") or []
    results = order.get("results") or []
    if route in ("paste", "agent"):
        if len(results) >= _count(order) or (route == "agent" and results):
            order["status"] = "done"
        return
    if any(r.get("status") in LIVE or r.get("status") == "sending" for r in reqs):
        order["status"] = "sent"
    elif _refused(order):  # refused for its words or pictures: the same request is never sent again
        order["status"] = "done" if results else "failed"
    elif _out(order) < _count(order):
        if order.get("status") in ("sent", "locked"):
            order["status"] = "locked"  # takes still to send (a failed one is made again), under the person's yes
    else:
        order["status"] = "done" if results else "failed"


def _save_outputs(folder: Path, data: dict, order: dict, req: dict, outputs: list, rep: Report) -> bool:
    """Save a request's outputs at once, each with its sidecar. False when one could not be saved: the caller sets
    the request back to "sent", and the next make asks again and saves the ones still missing."""
    start = int(req.get("saved") or 0)
    if not outputs and not start:
        rep.errors.append(f"{order['id']}: request {req.get('id') or ''} came back done with no file in it")
    take = req.get("take") if _takes(req) == 1 else None
    for out in outputs[start:]:
        if not isinstance(out, dict) or not (out.get("url") or out.get("data") is not None):
            req["saved"] = int(req.get("saved") or 0) + 1
            continue
        n = _next_n(folder, order)
        stem = folder / _dir(order) / f"{order['id']}-{n}"
        path = None
        try:
            path = adapters.save_output(out, stem)
            rec = _sidecar(folder, order, path, str(req.get("id") or ""), take=take, meta=out.get("meta"))
        except (Problem, OSError) as exc:
            for p in (path, path.with_suffix(".json") if path else None):
                try:
                    if p is not None:
                        p.unlink()  # half saved: the next make saves it whole under the same number
                except OSError:
                    pass
            req["error"] = f"a result could not be saved: {str(exc)[:360]}"
            rep.errors.append(f"{order['id']}: a result could not be saved yet ({str(exc)[:300]}); the next make "
                              "asks for it again")
            _save(folder, order)
            return False
        order["results"].append(rec["file"])
        req["saved"] = int(req.get("saved") or 0) + 1
        _save(folder, order)
        rep.saved.append({"order": order["id"], "shot": order.get("shot", ""), "file": rec["file"]})
        rep.looks += _look(folder, data, order, rec["file"], rec["facts"])
    return True


def _landed(folder: Path, data: dict, order: dict, req: dict, res: dict, rep: Report) -> None:
    """A request came back done: save its files, or set it back to "sent" so the next make collects it again."""
    if _save_outputs(folder, data, order, req, list(res.get("outputs") or []), rep):
        req["status"] = "done"
        req.pop("error", None)
        if res.get("error"):  # done with some of its takes missing (one of several prompts failed)
            rep.errors.append(f"{order['id']}: {str(res['error'])[:400]}")
    elif req.get("id"):
        req["status"] = "sent"
    else:
        req["status"] = "unknown"
        req["error"] = "its files could not be saved, and the connector gave no request id to collect them again"
        rep.unknown.append(order["id"])


def _collect(folder: Path, data: dict, order: dict, conn, rep: Report, only_due: bool = False) -> None:
    """Ask once about each request of this order that is out, and save what is done. With only_due, a request is
    asked again only once the wait its connector gave (Retry-After) has passed."""
    for req in order.get("requests") or []:
        if req.get("status") not in LIVE or not req.get("id"):
            continue
        if only_due and rep.due.get(id(req), 0.0) > time.monotonic():
            continue
        if _held(folder):
            rep.held = True
            return
        try:
            res = conn.poll(order, req, folder) or {}
        except Exception as exc:  # noqa: BLE001 - one connector's trouble must not stop the others' results
            text = str(exc) if isinstance(exc, Problem) else f"{type(exc).__name__}: {exc}"
            req["error"] = text[:400]
            req["checked"] = now()
            rep.due.pop(id(req), None)
            _save(folder, order)
            rep.errors.append(f"{order['id']}: asking about request {req['id']} failed ({text[:300]}); the next make "
                              "asks again")
            continue
        wait = _seconds(res.get("wait"))
        if wait:
            rep.due[id(req)] = time.monotonic() + wait
        else:
            rep.due.pop(id(req), None)
        _keep_polled(req, res)
        status = _status(res.get("status")) or "running"
        if status == "done":
            _landed(folder, data, order, req, res, rep)
        elif status == "failed":
            req["status"] = "failed"
            req["error"] = str(res.get("error") or "the provider gave no reason")[:400]
            rep.failed.append({"order": order["id"], "error": req["error"], "take": req.get("take"),
                               "refused": req.get("error_type") if req.get("error_type") in REFUSED else ""})
        else:
            req["status"] = "running" if status not in LIVE else status
        req["checked"] = now()
        _settle(order)
        _save(folder, order)


def _send(folder: Path, data: dict, order: dict, conn, rep: Report) -> str:
    """Send what this order still lacks, each missing take once: a take that fails here is made again by the next
    make, never in a loop within this one. Returns an error that stops the route for this pass, or ""."""
    whole = _whole(conn, _route(order))
    missing = _count(order) - _out(order)
    while missing > 0 and _out(order) < _count(order) and not _refused(order):
        if _held(folder):
            rep.held = True
            return ""
        handed = _handed(order, whole)
        takes = handed["count"] if whole else 1
        missing -= takes
        req = {"id": "", "at": now(), "status": "sending", "take": _next_take(order), "takes": takes}
        order["requests"].append(req)
        order["status"] = "sent"
        _save(folder, order)  # written before anything is sent: a crash from here on never sends this twice
        try:
            res = conn.send(handed, folder) or {}
        except Problem as exc:  # refused before anything was made: nothing reached the provider to keep
            etype = str(getattr(exc, "error_type", "") or "")
            if etype in REFUSED:  # refused for its words or pictures: kept as a failed take, never sent again
                req.update(status="failed", error=str(exc)[:400], error_type=etype)
                rep.failed.append({"order": order["id"], "error": req["error"], "take": req.get("take"),
                                   "refused": etype})
                _settle(order)
                _save(folder, order)
                return ""
            order["requests"].remove(req)
            _settle(order)
            if not order["requests"]:
                order["status"] = "locked"
            _save(folder, order)
            return str(exc)
        except Exception as exc:  # noqa: BLE001 - the connector stopped: the request may or may not be out
            req["status"] = "unknown"
            req["error"] = f"the connector stopped ({type(exc).__name__}: {str(exc)[:300]}) before it answered"
            _settle(order)
            _save(folder, order)
            rep.unknown.append(order["id"])
            return req["error"]
        _keep_sent(req, res)
        rep.looks += [f"{order['id']}: {s}" for s in res.get("said") or [] if isinstance(s, str) and s]
        req["id"] = str(res.get("id") or "")
        status = _status(res.get("status")) or "sent"
        req["status"] = status if status in ("done", "failed", "running") else "sent"
        if not req["id"] and req["status"] in LIVE:
            req["status"] = "unknown"
            req["error"] = "the connector gave no request id, so this request cannot be asked about"
            rep.unknown.append(order["id"])
        _save(folder, order)
        rep.sent.append({"order": order["id"], "request": req["id"], "route": order.get("route", ""),
                         "take": req.get("take")})
        if req["status"] == "done":
            _landed(folder, data, order, req, res, rep)
        elif req["status"] == "failed":
            req["error"] = str(res.get("error") or "the provider gave no reason")[:400]
            rep.failed.append({"order": order["id"], "error": req["error"], "take": req.get("take"),
                               "refused": req.get("error_type") if req.get("error_type") in REFUSED else ""})
        _settle(order)
        _save(folder, order)
    return ""


# ------------------------------------------------------------------ drop/

def _owner(stem: str, ids: dict) -> str:
    s = re.sub(r"\s*\(\d+\)$", "", stem.strip().lower())  # a browser's "(1)" on a second download of one name
    if s in ids:
        return ids[s]
    m = re.match(r"^(.+)[-_ ](\d{1,3})$", s)
    if m and m.group(1) in ids:
        return ids[m.group(1)]
    return ""


def _file_drops(folder: Path, data: dict, orders: list, rep: Report, strays: bool) -> set:
    """Move files saved in drop/ beside the others. Returns the ids of the orders that got a file."""
    drop = folder / "drop"
    if not drop.is_dir():
        return set()
    by_id = {o["id"].lower(): o["id"] for o in orders}
    orders_by_id = {o["id"]: o for o in orders}
    got = set()
    for p in sorted(drop.iterdir()):
        if not p.is_file() or p.name.startswith(".") or p.suffix.lower() in (".tmp", ".part", ".crdownload", ".json"):
            continue
        oid = _owner(p.stem, by_id)
        if not oid:
            if strays:
                rep.stray.append(p.name)
            continue
        order = orders_by_id[oid]
        kind = _kind(order)
        if p.suffix.lower() not in KIND_EXT[kind]:
            rep.errors.append(f"drop/{p.name} is not a {cards.NOUN[kind] if kind != 'sound' else 'sound file'} "
                              f"({', '.join(KIND_EXT[kind])}), and {oid} makes a {kind}: it stays in drop/")
            continue
        facts = _facts(p)
        if facts.get("unreadable"):
            rep.errors.append(f"drop/{p.name} cannot be read ({facts['unreadable']}): save it again; it stays in drop/")
            continue
        n = _next_n(folder, order)
        dest = folder / _dir(order) / f"{oid}-{n}{p.suffix.lower()}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(p, dest)
        except OSError:
            shutil.move(str(p), str(dest))
        rec = _sidecar(folder, order, dest, "drop", f"drop/{p.name}")
        order["results"].append(rec["file"])
        if _route(order) == "agent":
            for r in order.get("requests") or []:
                if r.get("status") in LIVE:
                    r["status"] = "done"
        _settle(order)
        _save(folder, order)
        got.add(oid)
        rep.filed.append({"order": oid, "shot": order.get("shot", ""), "file": rec["file"], "from": f"drop/{p.name}"})
        rep.looks += _look(folder, data, order, rec["file"], rec["facts"])
    return got


# ------------------------------------------------------------------ agent orders

def _film_key(folder: Path, data: dict, order: dict) -> str:
    """A retry key for providers that take one: the same order in the same film always gives the same key."""
    seed = f"{folder.resolve()}|{data.get('created', '')}|{order['id']}"
    return f"si01-{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:12]}-{order['id']}"


def agent_call(folder: Path, data: dict, order: dict) -> dict:
    """What the agent calls for an agent order: the connector, the tool, the fields, the steps and the file names."""
    f = order.get("fields") or {}
    try:
        t = tools.tool(order.get("tool", ""))
    except Problem:
        t = {"name": order.get("tool", ""), "routes": {}}
    value = str(t.get("routes", {}).get("agent") or "")
    cid = cards.info(order, "connector") or value.split(":", 1)[0]
    name = str(order.get("model") or cards.info(order, "model") or (value.split(":", 1)[1] if ":" in value else value))
    conn = tools.load()["connectors"].get(cid, {})
    prompt = order.get("prompt") or ""
    spoken = re.match(r"^\[(.*?)\]\s*(.*)$", prompt, re.S)  # the voice form: [direction] line
    ext = cards.EXT[_kind(order)]
    oid = order["id"]
    count = _count(order)
    key = _film_key(folder, data, order)
    attach = [str(folder / a["file"]) for a in order.get("attach") or [] if a.get("file")]
    steps, fields, save = [], {}, []
    if name == "audio-create":
        style, exclude = cards.song_parts(order)
        fields = {"lyrics": f.get("lyrics") or "", "style": style, "title": cards.info(order, "title") or oid}
        if exclude:
            fields["negative_style"] = exclude
        if f.get("duration"):
            fields["duration"] = int(f["duration"])
        if not fields["lyrics"]:
            fields.pop("lyrics")
            fields["instrumental"] = True
        fields["idempotency_key"] = key
        steps = [f"Call audio-create on {conn.get('name', cid)} with the fields below. Through Suno's MCP one call makes "
                 "two songs and spends the person's plan credits."
                 + (" negative_style needs the plan's advanced controls: if the call answers 403, call it again "
                    "without negative_style." if "negative_style" in fields else ""), *SUNO_STEPS]
        save = [f"{oid}-{i}{ext}" for i in range(1, 3)]
    elif name == "speech-create":
        line = spoken.group(2).strip() if spoken else (cards.info(order, "line") or prompt)
        direction = spoken.group(1).strip() if spoken else cards.info(order, "direction")
        fields = {"script": line, "title": order.get("what") or oid}
        if direction:
            fields["style"] = direction
        if f.get("voice_id") or f.get("voice"):
            fields["voice_id"] = f.get("voice_id") or f.get("voice")
        fields["idempotency_key"] = key
        steps = [f"Call speech-create on {conn.get('name', cid)} with the fields below (it needs the speech grant on "
                 "the person's plan).", *SUNO_STEPS]
        save = [f"{oid}{ext}"]
    elif name == "sounds-create":
        fields = {"description": (prompt.split("\n\n")[0] or cards.info(order, "sound"))[:500],
                  "loop": bool(f.get("loop")), "title": order.get("what") or oid, "idempotency_key": key}
        steps = [f"Call sounds-create on {conn.get('name', cid)} with the fields below. It makes two sounds and needs "
                 "a Pro plan or above.", *SUNO_STEPS]
        save = [f"{oid}-{i}{ext}" for i in range(1, 3)]
    else:
        fields = {"prompt": prompt, "attach": attach}
        steps = [f"Run {name} in {conn.get('name', cid)} with the prompt below, attaching the files listed, in order.",
                 "Keep the result the person likes best."]
        save = [f"{oid}{ext}"] if count == 1 else [f"{oid}-{i}{ext}" for i in range(1, count + 1)]
    steps.append(f"Save the file{'s' if len(save) != 1 else ''} in the film's drop/ folder ({folder / 'drop'}) as "
                 + " and ".join(save) + f", then run: si01.py make --film {arg(folder)}")
    return {"order": oid, "connector": conn.get("name") or cid, "tool": name, "fields": fields, "steps": steps,
            "save_as": [str(folder / "drop" / s) for s in save]}


def _agent_text(call: dict, again: str = "") -> str:
    head = f"{call['order']}: " + (f"handed to the agent at {again}; call it again only if that call failed. " if again else "")
    return head + " ".join(call["steps"][:1]) + " Fields: " + json.dumps(call["fields"], ensure_ascii=False) + " " \
        + " ".join(call["steps"][1:])


# ------------------------------------------------------------------ the command

def _short(value, limit: int = 4000):
    """A preview for a person to read: data URIs and very long strings cut down."""
    if isinstance(value, str):
        if value.startswith("data:") and len(value) > 120:
            return value[:60] + f"... ({len(value)} characters)"
        return value if len(value) <= limit else value[:limit] + f"... ({len(value)} characters)"
    if isinstance(value, dict):
        return {k: _short(v, limit) for k, v in value.items()}
    if isinstance(value, list):
        return [_short(v, limit) for v in value]
    if isinstance(value, (bytes, bytearray)):
        return f"({len(value)} bytes)"
    return value


def _card_lines(synced: dict) -> list:
    """What cards.sync did, for the person: the cards written again because their orders changed."""
    out = []
    ids = list(dict.fromkeys(synced.get("written") or []))
    if ids:
        many = len(ids) != 1
        out.append(f"Wrote the paste card{'s' if many else ''} of {', '.join(ids)} again: "
                   f"{'those orders' if many else 'that order'} changed after "
                   f"{'their cards were' if many else 'its card was'} written, and a card always shows its order as it "
                   "is now (orders/cards.html too).")
    gone = list(dict.fromkeys(synced.get("removed") or []))
    if gone:
        out.append(f"Removed the paste card{'s' if len(gone) != 1 else ''} of {', '.join(gone)}: "
                   f"{'those orders no longer go' if len(gone) != 1 else 'that order no longer goes'} by paste.")
    return out


def _dry(folder: Path, data: dict, orders: list, synced: dict | None = None) -> dict:
    """What a make would send, order by order, with each connector's preview (every key masked). An order with no
    yes yet is shown too, so the person sees the real request before they say yes; make sends it only once locked."""
    good, stale = _covered(folder, data)
    previews, lines, locks = [], [], []
    for o in orders:
        route, rel = _route(o), f"orders/{o['id']}.json"
        if o.get("status") in ("done", "failed"):
            continue
        yes = rel in good
        why = "" if yes else ("it changed since the person's yes, so its lock no longer covers it" if rel in stale
                              else "it is not locked yet")
        if route == "paste":
            lines.append(f"{o['id']}: a paste card, orders/cards/{o['id']}.md; make files drop/{cards.save_name(o)} "
                         "once it is saved there."
                         + (f" The person runs it only after their yes: {why}." if why else ""))
            if not yes:
                locks.append(o.get("stage", ""))
            continue
        newer = _newer(folder, o) if route != "agent" and _failed_takes(o) and _out(o) < _count(o) else ""
        if newer:
            lines.append(f"{o['id']}: its failed take is not made again, since {newer} is its next attempt.")
            continue
        if route == "agent":
            handed = o.get("status") == "sent"
            if not yes and not handed:
                locks.append(o.get("stage", ""))
            call = agent_call(folder, data, o)
            previews.append({"order": o["id"], "route": "agent", "locked": yes, "preview": call})
            lines.append((f"{o['id']} is not handed out, since {why}. On the person's yes the agent gets this: "
                          if why and not handed else "") + _agent_text(call))
            continue
        need = _count(o) - _out(o)
        if need <= 0:
            lines.append(f"{o['id']}: every take is out already; make collects it.")
            continue
        if not yes:  # takes still to send, and no yes that covers them
            locks.append(o.get("stage", ""))
        try:
            conn = connector(route)
            whole = _whole(conn, route)
            pv = conn.preview(_handed(o, whole), folder)
        except Problem as exc:
            lines.append(f"{o['id']}: no preview ({exc})." + (f" It is not sent, since {why}." if why else ""))
            continue
        pv = _short(pv)
        calls = 1 if whole else need
        previews.append({"order": o["id"], "route": route, "takes": need, "calls": calls, "locked": yes,
                         "preview": pv})
        head = f"{o['id']} would go to" if yes else \
            f"{o['id']} is not sent, since {why}. On the person's yes it would go to"
        lines.append(f"{head} {_route_name(route)} for {need} take{'s' if need != 1 else ''}"
                     + (":" if calls == 1 else f", one call each, the first like this:") + "\n"
                     + json.dumps(pv, ensure_ascii=False, indent=1))
    if not lines:
        lines.append("Nothing would be sent: every order is done or failed.")
    lines += _card_lines(synced or {})
    lines.append("This was a dry run: nothing was sent and no order changed.")
    if locks:
        lines.append("Nothing is sent and no card is run without the person's yes: show them what is above, and on "
                     "their yes run " + _lock_cmd(folder, locks))
    if data.get("held"):
        lines.append("Hold is on, so a real make sends nothing until si01.py hold --off.")
    return done({"previews": previews, "dry_run": True, "cards": synced or {}}, "\n".join(lines),
                _lock_cmd(folder, locks, True) if locks else f"si01.py make --film {arg(folder)}")


def cmd_make(args) -> dict:
    folder = film.find(getattr(args, "film", None))
    data = film.load(folder)
    wanted = [str(x) for x in (getattr(args, "orders", None) or [])]
    orders = _load(folder, wanted)
    if not orders:
        raise Problem(f"There are no orders yet. Write them with: si01.py order STAGE --film {arg(folder)}")
    synced = cards.sync(folder)  # every paste card follows its order, whatever this make goes on to do
    if getattr(args, "dry_run", False):
        return _dry(folder, data, orders, synced)
    if data.get("held"):
        out = [o["id"] for o in orders if any(r.get("status") in LIVE for r in o.get("requests") or [])]
        raise Problem("Hold is on, so make sends nothing and collects nothing. "
                      + (f"{len(out)} order{'s are' if len(out) != 1 else ' is'} out at the provider, whose results are "
                         "kept for a limited time (Comfy Router keeps them 24 hours). " if out else "")
                      + f"To go on: si01.py hold --off --film {arg(folder)}, then si01.py make --film {arg(folder)}")
    try:
        wait = max(0.0, float(getattr(args, "wait", 0) or 0))
    except (TypeError, ValueError):
        wait = 0.0
    with _Running(folder):
        # read again under the file: a make that ran to its end since the read above has sent these orders already
        data, orders = film.load(folder), _load(folder, wanted)
        rep = _pass(folder, data, orders, wait, strays=not wanted)
    after = cards.sync(folder)  # orders filed or closed in this pass leave the page
    for k in ("written", "removed", "files"):
        synced[k] = list(dict.fromkeys(synced[k] + after[k]))
    synced["page"] = after["page"] or synced["page"]
    return _result(folder, data, orders, rep, synced)


def _pass(folder: Path, data: dict, orders: list, wait: float, strays: bool) -> Report:
    rep = Report()
    good, stale = _covered(folder, data)
    # a request left "sending" by a make that stopped may have reached the provider: never send it again
    for o in orders:
        changed = False
        for r in o.get("requests") or []:
            if r.get("status") == "sending":
                r["status"] = "unknown"
                r["error"] = ("make stopped while this request was being sent, so it may have reached the provider; "
                              "it is never sent again")
                rep.unknown.append(o["id"])
                changed = True
        if changed:
            _settle(o)
            _save(folder, o)
    # files saved by hand, for any order
    _file_drops(folder, data, orders, rep, strays)
    conns: dict = {}
    down: dict = {}

    def conn_for(route: str):
        if route not in conns:
            try:
                conns[route] = connector(route)
            except Problem as exc:
                conns[route] = None
                down[route] = str(exc)
        return conns[route]

    api = [o for o in orders if _route(o) not in ("paste", "agent")]
    # collect what earlier calls sent
    for o in api:
        if rep.held:
            break
        if any(r.get("status") in LIVE and r.get("id") for r in o.get("requests") or []):
            c = conn_for(_route(o))
            if c is not None:
                _collect(folder, data, o, c, rep)
            else:
                rep.no_connector.append(o["id"])
    # send what is locked and unsent
    held_back: dict = {}
    for o in orders:
        if rep.held:
            break
        route, rel, status = _route(o), f"orders/{o['id']}.json", o.get("status", "draft")
        if status in ("done", "failed") or route == "paste":
            continue
        if route == "agent" and status == "sent":
            continue  # handed out already: reported below until its file is in drop/
        if route != "agent" and _out(o) >= _count(o):
            continue
        if route != "agent" and _refused(o):  # refused for its words or pictures: never sent again
            before = o.get("status")
            _settle(o)
            if o.get("status") != before:
                _save(folder, o)
            continue
        newer = _newer(folder, o) if route != "agent" and _failed_takes(o) else ""
        if newer:  # the person wrote a later attempt at this target: it takes the failed take's place
            if not any(r.get("status") in LIVE for r in o.get("requests") or []):
                o["status"] = "done" if o.get("results") else "failed"
                _save(folder, o)
            rep.replaced.append((o["id"], newer))
            continue
        if rel not in good:
            (rep.stale if rel in stale else rep.unlocked).append(o)
            continue
        if route == "agent":
            call = agent_call(folder, data, o)
            o["requests"].append({"id": "agent", "at": now(), "status": "sent"})
            o["status"] = "sent"
            _save(folder, o)
            rep.agent.append(call)
            continue
        if route == "local" or route not in adapters.ROUTES:
            rep.no_connector.append(o["id"])
            down.setdefault(route, f"The route {route!r} has no connector. Use a paste card (--route paste) or "
                                   "another route.")
            continue
        if route in down:
            held_back.setdefault(route, []).append(o["id"])
            continue
        c = conn_for(route)
        if c is None:
            rep.no_connector.append(o["id"])
            continue
        unknown = len(rep.unknown)
        err = _send(folder, data, o, c, rep)
        if err:
            down[route] = err
            if len(rep.unknown) == unknown:  # a request marked unknown may have gone out: never "not sent"
                rep.errors.append(f"{o['id']}: not sent: {err}")
    for route, ids in held_back.items():
        rep.errors.append(f"Also not sent, for the same reason on {_route_name(route)}: {', '.join(ids)}")
    # wait for what is out, when asked to: each request is asked again after the wait its connector gave
    # (Router's Retry-After), else after a pause that grows from 5 to 30 seconds
    if wait > 0 and not rep.held:
        deadline = time.monotonic() + wait
        pause = 5.0
        while not rep.held:
            live = [(o, r) for o in api if conn_for(_route(o)) is not None
                    for r in o.get("requests") or [] if r.get("status") in LIVE and r.get("id")]
            t = time.monotonic()
            if not live or t >= deadline:
                break
            nxt = min(rep.due.get(id(r)) or (t + pause) for _, r in live)
            time.sleep(max(0.0, min(nxt - t, deadline - t)))
            pause = min(30.0, pause * 1.5)
            if _held(folder):
                rep.held = True
                break
            for o in {id(o): o for o, _ in live}.values():
                c = conn_for(_route(o))
                if c is not None:
                    _collect(folder, data, o, c, rep, only_due=True)
                if rep.held:
                    break
    # what is still being made: every order with a request out (sent in this pass, or asked about and not done)
    rep.waiting = [o["id"] for o in api
                   if any(r.get("status") in LIVE and r.get("id") for r in o.get("requests") or [])]
    for route, err in down.items():
        if err and not any(err in e for e in rep.errors):
            rep.errors.append(f"{_route_name(route)}: {err}")
    # paste orders still waiting for their files, agent orders still waiting for the agent's
    for o in orders:
        if _route(o) == "paste" and o.get("status") not in ("done", "failed"):
            rep.paste_waiting.append(o["id"])
        elif _route(o) == "agent" and o.get("status") == "sent" and not any(a["order"] == o["id"] for a in rep.agent):
            at = next((r.get("at", "") for r in o.get("requests") or [] if r.get("id") == "agent"), "")
            rep.agent.append(dict(agent_call(folder, data, o), again=at))
    rep.waiting = list(dict.fromkeys(rep.waiting))
    return rep


def _again(folder: Path, o: dict) -> str:
    """The command that writes a new attempt at an order, as its card gives it (cards.again)."""
    return cards.again(folder, o)


def _route_name(route: str) -> str:
    name = (tools.load()["route_info"].get(route) or {}).get("name") or route
    return name[0].lower() + name[1:] if name.startswith(("Your ", "A ")) else name


def _draft_lines(folder: Path, orders: list, results: list) -> list:
    """For each draft order whose takes came back in this pass: how its final will be made (si01.py order STAGE
    --final-from ID), and whether that keeps the draft's motion."""
    from . import order as order_mod  # noqa: PLC0415 - the order part says how a draft's route makes its final
    said, lines = set(), []
    for r in results:
        o = next((x for x in orders if x["id"] == r["order"]), None)
        if not o or o["id"] in said or o.get("stage") not in ("take", "sung", "talk") or not order_mod._is_draft(o):
            continue
        said.add(o["id"])
        try:
            way = order_mod.final_way(folder, o, r["file"])
        except Exception:  # noqa: BLE001 - a hint must never stop make's report
            continue
        cmd = f"si01.py order {o['stage']} --final-from {o['id']}"
        if way["way"] == order_mod.DRAFT_TO_FINAL:
            lines.append(f"{o['id']} is a draft, and its final keeps its motion: when the person likes a take, pick it, "
                         f"then {cmd} (finished from the draft's task id, which make kept with the take).")
        elif way["way"] == order_mod.REGENERATE:
            lines.append(f"{o['id']} is a draft, and its final keeps its performance: when the person likes a take, "
                         f"pick it, then {cmd} (the take made again at 2K from its own video).")
        else:
            lines.append(f"{o['id']} is a draft, and its final will be a new take ({way['why']}): when the person likes "
                         f"the shot, {cmd} writes it from the draft's prompt and pictures.")
    return lines


def _result(folder: Path, data: dict, orders: list, rep: Report, synced: dict | None = None) -> dict:
    lines = []
    by_route: dict = {}
    for s in rep.sent:
        by_route.setdefault(s["route"], []).append(s["order"])
    for route, ids in by_route.items():
        lines.append(f"Sent {len(ids)} request{'s' if len(ids) != 1 else ''} to {_route_name(route)}: "
                     + ", ".join(ids) + ".")
    if rep.saved:
        lines.append(f"Saved {len(rep.saved)} file{'s' if len(rep.saved) != 1 else ''}: "
                     + ", ".join(s["file"] for s in rep.saved) + ".")
    if rep.filed:
        lines.append(f"Filed {len(rep.filed)} file{'s' if len(rep.filed) != 1 else ''} from drop/: "
                     + ", ".join(f"{f['from']} as {f['file']}" for f in rep.filed) + ".")
    lines += rep.looks
    made = [r["file"] for r in rep.saved + rep.filed]
    if any(x.startswith(("stills/", "takes/")) for x in made):
        lines.append("Nothing becomes a pick by itself: look at each file, and pick one per shot with the person's yes.")
    lines += _draft_lines(folder, orders, rep.saved + rep.filed)
    sheet = next((r for r in rep.saved + rep.filed if r["file"].startswith("sheets/")), None)
    if sheet:
        whose = next((x.get("target") for x in orders if x["id"] == sheet["order"]), "") or "ID"
        lines.append(f"A sheet is used once it is picked: si01.py pick {whose} {arg(sheet['file'])} --film {arg(folder)}")
    if rep.waiting:
        lines.append(f"Still being made: {', '.join(rep.waiting)}. Run make again to collect "
                     f"{'them' if len(rep.waiting) != 1 else 'it'}.")
    fresh_agent = [a for a in rep.agent if not a.get("again")]
    for a in rep.agent:
        lines.append(_agent_text(a, a.get("again", "")))
    for f in rep.failed:
        o = next((x for x in orders if x["id"] == f["order"]), {})
        n = f.get("take") if isinstance(f.get("take"), int) else None
        take = f" (take {n})" if n else ""
        err = str(f["error"]).rstrip(". ")
        stage, attempt = o.get("stage", "STAGE"), _again(folder, o)
        if f.get("refused"):  # the same request would be refused again: the order ends, and a new attempt is written
            ends = "ends with the takes that came back" if o.get("status") == "done" else "ends failed"
            what = REWRITE.get(stage, "the shot's words in film.json, or the picture it attaches")
            lines.append(f"{f['order']}{take} was refused {REFUSED[f['refused']]}: {err}. It is not sent again, so the "
                         f"order {ends}. Rewrite the prompt: change {what}, then order a new attempt ({attempt}) and "
                         "read its prompt before the lock.")
            continue
        again = [s["take"] for s in rep.sent if s["order"] == f["order"] and n and isinstance(s.get("take"), int)
                 and s["take"] > n]
        if again:
            nxt = f"take {again[0]} went out in its place."
        elif o and _route(o) not in ("paste", "agent") and o.get("status") not in ("done", "failed") \
                and _out(o) < _count(o):
            nxt = "the next make sends a new take in its place."
        else:
            nxt = ""
        if nxt:
            lines.append(f"{f['order']}{take} failed: {err}. The failed request stays in the order, and {nxt} If the "
                         "provider refused the words or a picture, it will likely refuse again: change the shot and "
                         f"write the next attempt ({attempt}), which takes this order's place.")
        else:
            lines.append(f"{f['order']}{take} failed: {err}. A new attempt: {attempt}")
    for oid, newer in rep.replaced:
        lines.append(f"{oid}: its failed take is not made again, since {newer} is its next attempt.")
    for oid in dict.fromkeys(rep.unknown):
        o = next((x for x in orders if x["id"] == oid), {})
        lines.append(f"{oid}: a request may have reached the provider without an answer here, so it is never sent "
                     f"again. Look for it in the provider's own history before a new attempt ({_again(folder, o)}).")
    lines += [e if e.endswith(".") else e + "." for e in dict.fromkeys(rep.errors)]
    if rep.no_connector:
        lines.append(f"No connector could send {', '.join(dict.fromkeys(rep.no_connector))}.")
    good, stale = _covered(folder, data)  # a card is run only while a yes still covers its order, as make sends
    no_yes = [o for o in orders if o["id"] in rep.paste_waiting and f"orders/{o['id']}.json" not in good]
    paste_drafts = [o for o in no_yes if f"orders/{o['id']}.json" not in stale]
    paste_stale = [o for o in no_yes if f"orders/{o['id']}.json" in stale]
    if rep.paste_waiting:
        lines.append(f"{len(rep.paste_waiting)} paste card{'s wait' if len(rep.paste_waiting) != 1 else ' waits'} for "
                     f"{'their files' if len(rep.paste_waiting) != 1 else 'its file'} in drop/: "
                     f"{folder / 'orders' / 'cards.html'}. Run each card in its app, save the file in drop/ under the "
                     "name on its card, then run make again.")
    if paste_drafts:
        lines.append(f"Not locked yet: {', '.join(o['id'] for o in paste_drafts)}. Show them to the person before they "
                     f"run the cards; on their yes: {_lock_cmd(folder, [o.get('stage', '') for o in paste_drafts])}")
    if paste_stale:
        lines.append(f"Changed since the person's yes: {', '.join(o['id'] for o in paste_stale)}. Show "
                     f"{'these cards' if len(paste_stale) != 1 else 'this card'} to the person again before "
                     f"{'they are' if len(paste_stale) != 1 else 'it is'} run; on their yes: "
                     f"{_lock_cmd(folder, [o.get('stage', '') for o in paste_stale])}")
    if rep.stray:
        lines.append(f"drop/ holds files that match no order: {', '.join(rep.stray[:12])}. Name each ORDER-ID.EXT "
                     "(or ORDER-ID-N.EXT) and run make again.")
    lock_stages = [o.get("stage", "") for o in rep.unlocked + rep.stale]
    if rep.unlocked:
        lines.append(f"Not locked, so not sent: {', '.join(o['id'] for o in rep.unlocked)}. Show them to the person; "
                     f"on their yes: {_lock_cmd(folder, [o.get('stage', '') for o in rep.unlocked])}")
    if rep.stale:
        lines.append(f"Changed since the person's yes, so not sent: {', '.join(o['id'] for o in rep.stale)} (an order "
                     f"changed, or its batch gained one). Show the batch again; on a yes: "
                     f"{_lock_cmd(folder, [o.get('stage', '') for o in rep.stale])}")
    if rep.held:
        lines.append("Hold went on during this make, so it stopped at once. Nothing more was sent.")
    card_lines = _card_lines(synced or {})  # cards.sync ran before and after this pass
    lines += card_lines
    if not rep.did() and not rep.waiting and lock_stages and not rep.paste_waiting:
        raise Problem("Nothing was sent. " + " ".join(x for x in lines if x.startswith(("Not locked", "Changed since")))
                      + (" " + " ".join(card_lines) if card_lines else "")
                      + f" To see each request before the yes: si01.py make --dry-run --film {arg(folder)}")
    if not lines:
        lines.append("Nothing to send or collect: every order here is done.")
    done_parts = [x for x in (
        f"sent {len(rep.sent)}" if rep.sent else "", f"saved {len(rep.saved)}" if rep.saved else "",
        f"filed {len(rep.filed)} from drop/" if rep.filed else "",
        f"handed {len(fresh_agent)} to the agent" if fresh_agent else "",
        f"{len(rep.failed)} failed" if rep.failed else "",
        f"{len(set(rep.unknown))} unknown" if rep.unknown else "") if x]
    if done_parts:
        film.log(folder, "make: " + ", ".join(done_parts) + ".")
    results = rep.saved + rep.filed
    first = next((r for r in results if r.get("shot") and Path(r["file"]).suffix.lower() in
                  media.IMAGE_EXT + media.VIDEO_EXT and r["file"].startswith(("stills/", "takes/"))), None)
    refused = next((x for x in orders for f in rep.failed if f.get("refused") and f["order"] == x["id"]), None)
    if rep.agent or rep.waiting:
        command = f"si01.py make --film {arg(folder)}"
    elif lock_stages or no_yes:
        command = _lock_cmd(folder, lock_stages + [o.get("stage", "") for o in no_yes], True)
    elif first:
        command = f"si01.py pick {first['shot']} {arg(first['file'])} --film {arg(folder)}"
    elif refused:  # after the prompt is rewritten: the new attempt
        command = _again(folder, refused)
    elif rep.paste_waiting:
        command = f"si01.py make --film {arg(folder)}"
    else:
        command = f"si01.py where --film {arg(folder)}"
    result = {"sent": rep.sent, "saved": rep.saved, "filed": rep.filed, "waiting": rep.waiting,
              "agent": [{k: v for k, v in a.items()} for a in rep.agent], "failed": rep.failed,
              "unknown": list(dict.fromkeys(rep.unknown)), "unlocked": [o["id"] for o in rep.unlocked],
              "stale": [o["id"] for o in rep.stale], "paste_waiting": rep.paste_waiting, "stray": rep.stray,
              "replaced": [{"order": a, "by": b} for a, b in rep.replaced],
              "refused": list(dict.fromkeys(f["order"] for f in rep.failed if f.get("refused"))),
              "cards": {k: (synced or {}).get(k) or [] for k in ("written", "removed")},
              "errors": list(dict.fromkeys(rep.errors)), "held": rep.held}
    files = [folder / r["file"] for r in results] + [Path(p) for p in (synced or {}).get("files") or []]
    return done(result, "\n".join(lines), command, files)
