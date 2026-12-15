"""`si01.py studio [--port 8811] [--no-browser]`: the film in the person's own browser.

A local page, served by the standard library on 127.0.0.1 only. Its address holds a random token, and every request
must carry that token at the start of its path: another page in the browser, or another computer on the network, can
neither read the film nor change it. There is no CORS: a change must come from the studio's own page, with its own
origin and its own header. The page shows:

- with no film yet, a start page: what `have` found on this computer (Python, ffmpeg, the keys by name, Demucs,
  faster-whisper, a ComfyUI), the song (a file to upload, or its path), the lyric sheet, the title, and Start, which
  runs start and then opens the new film;
- where the film is: every stage in plain words, the one next step on top with a button when the page can take it,
  and the same command where prints, for a terminal or an agent;
- the story and the lyric sheet, to write and save; the song and its map, with every sung word's time to fix by ear
  (saved to song/words.txt and brought in with map --from manual) and the map's pictures; the look, with her sheets
  for the film's style (the ones a still order attaches) and the test stills;
- the board as a grid: each shot's picture, times, kind, words and scene, and an editor that sets a shot's fields
  through the shot command, so every check of the command line applies; the vertical's band drawn over the picture;
  part of a picture, or one frame of a take, cut in the film's shape and picked through pick --crop and --frame;
- the orders with their paste cards (a copy button per field, the files to attach) and an upload box per card that
  saves the file into drop/ under the card's own name, after a size check and a check of what the file really is;
- the yeses (story, look, board, orders:STAGE or an order's own id, picks, cut): each shows what it covers first, and
  the lock is refused when what was shown has changed since; a yes on orders counts only what is not sent yet, then
  shows the exact requests with Send now;
- make (a dry run first, then send or collect, waiting for what comes back with a Stop), order, plan, map, stems, cut,
  words and deliver, one at a time in a background thread, their lines streamed to the page in the person's words;
- players for the board cut, the cut, the words, the master, the vertical and the teaser, the poster and the end
  cards.

The page and the command line always agree: every action is parsed by si01.py's own parser and run by the module's
own command, exactly as from a terminal. The studio never reads, shows or stores a key. make reads a key through
keys.need() while it sends, as it does from a terminal, and have says which keys exist by name; keys are set with
si01.py key set.

It serves the studio's own page (the studio folder beside si01kit) and the kit's fonts, and inside the film folder
only pictures, video, sound and the film's own text and pages, never a hidden file and never a path that leads out of
the folder (a link that points out of it is refused too). A file is open only while one piece of it is read, so a
job can always replace a file the page is playing. The film's own pages are served in a sandbox, so no script of
theirs reaches the studio.

While it runs, the studio hears what its jobs say: a job's thread writes its terminal lines (the cut's progress, the
stems) into the job, and media.run tells it what ffmpeg is doing, in the kit's own words. A make that waits for what
comes back sleeps on the job's own stop, so Stop ends its wait at once, as a hold would. The page's view of each yes
keeps film's file hashes while the files are unchanged, on the studio's own state thread only: a lock, and make's
check of a yes, hash every byte as they do from a terminal. Nothing else changes, and all of it is put back when the
studio stops.
"""

from __future__ import annotations

import argparse
import collections
import errno
import hashlib
import hmac
import importlib
import inspect
import json
import os
import platform
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import cards, cut, deliver, film, media
from . import out as _out
from .out import Problem, done, now, read_json

HERE = Path(__file__).resolve().parent
PAGE_DIR = HERE.parent / "studio"
FONT_DIR = HERE.parent / "fonts"
PAGE_FILES = {"": ("index.html", "text/html; charset=utf-8"), "index.html": ("index.html", "text/html; charset=utf-8"),
              "studio.css": ("studio.css", "text/css; charset=utf-8"),
              "studio.js": ("studio.js", "text/javascript; charset=utf-8")}
FONT_FILES = ("Archivo-SemiBold.ttf", "Archivo-Bold.ttf", "JetBrainsMono-Regular.ttf")
HOST = "127.0.0.1"
PORT = 8811
TRIES = 20  # the ports tried after the one asked for, when it is taken

TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
         ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska",
         ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".flac": "audio/flac",
         ".ogg": "audio/ogg", ".opus": "audio/ogg", ".txt": "text/plain; charset=utf-8",
         ".md": "text/plain; charset=utf-8", ".ass": "text/plain; charset=utf-8", ".json": "application/json",
         ".html": "text/html; charset=utf-8"}
KIND_EXT = {"picture": media.IMAGE_EXT, "video": media.VIDEO_EXT, "sound": media.AUDIO_EXT}
LIMIT = {"picture": 64 << 20, "sound": 512 << 20, "video": 2 << 30}  # the largest upload of each kind, in bytes
BODY_LIMIT = 1 << 20  # a JSON request
CHUNK = 1 << 20  # a served file is read in pieces of this size, open only while each one is read
DRAIN = 64 << 20  # a refused request's body up to this size is read to its end, so the browser hears the refusal
TEXT_LIMIT = 200_000  # characters of a story or a lyric sheet
THUMBS = 400  # small pictures kept in memory
ORDER_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
TARGET_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$")
PASTE = ("paste", "app")
STAGE_ORDER = ("sheet", "still", "edit", "take", "sung", "talk", "voice", "sfx", "song")
STAGE_WORD = {"sheet": "sheet", "still": "still", "edit": "repair", "take": "take", "sung": "sung take",
              "talk": "talking take", "voice": "voice line", "sfx": "sound effect", "song": "song"}
# The films the page plays: (name, title, the files in the order they are preferred)
PLAYERS = (("board", "The board on the song", ("cut/board-review.mp4", "cut/board.mp4")),
           ("cut", "The cut", ("cut/review.mp4", "cut/cut.mp4")),
           ("words", "With the words", ("cut/words.mp4",)),
           ("master", "The master", ("out/master.mp4",)),
           ("vertical", "The vertical", ("out/vertical.mp4",)),
           ("teaser", "The teaser", ("out/teaser.mp4",)),
           ("teaser_vertical", "The vertical teaser", ("out/teaser-vertical.mp4",)))
WATCHED = ("cut/cut.mp4", "cut/review.mp4", "cut/board.mp4", "cut/board-review.mp4", "cut/words.mp4",
           "out/master.mp4", "out/vertical.mp4", "out/teaser.mp4", "out/teaser-vertical.mp4", "out/poster.jpg", "out/post.txt",
           "out/card.png", "out/card-vertical.png", "song/map.json", "song/map.html", "song/words.txt", "board.html")
CARDS = (("card", "The end card", "out/card.png"), ("card_vertical", "The vertical's end card", "out/card-vertical.png"))
FINGER_FILES = ("film.json", "story.md", "notes.md", "board.html")
FINGER_DIRS = ("orders", "orders/cards", "drop", "sheets", "stills", "takes", "voice", "sfx", "cut", "out", "song",
               "song/map", "song/stems", "song/slices", "set-aside")
# What a job says while it runs: the ffmpeg steps worth a line of their own (the rest only show as what it is doing)
SAY_STEPS = re.compile(r"^(making|joining|splitting|drawing|cutting|saving|preparing|laying|encoding|"
                       r"decoding the song|reading the loudness)\b", re.I)
JOBS = {"make": ("make", "cmd_make"), "order": ("order", "cmd_order"), "plan": ("film", "cmd_plan"),
        "map": ("song", "cmd_map"), "stems": ("song", "cmd_stems"), "slice": ("song", "cmd_slice"),
        "cut": ("cut", "cmd_cut"), "words": ("words", "cmd_words"), "deliver": ("deliver", "cmd_deliver"),
        "board": ("board", "cmd_board"), "check": ("checks", "cmd_check"), "have": ("profile", "cmd_have"),
        "start": ("film", "cmd_start"), "hear": ("song", "cmd_hear")}
START_JOBS = ("have", "start", "hear")  # the jobs the start page runs, before there is a film
WAIT = 300  # seconds Send now and Collect wait for what comes back (make --wait), unless Stop ends it sooner
LYRICS_LIMIT = 1 << 20  # a lyric sheet brought to the start page
CROP_MIN = 32  # the smallest crop the page sends, in pixels of the picture
SECURITY = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
            "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()"}
CSP_PAGE = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
            "media-src 'self' blob:; font-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; "
            "base-uri 'none'")
# The film's own pages (board.html, song/map.html, orders/cards.html): a sandbox with an origin of its own, so none
# of their scripts can read the studio or call it, and they reach nothing but the film's own files.
CSP_FILM_PAGE = ("sandbox allow-scripts allow-modals allow-popups allow-downloads; default-src 'none'; "
                 "img-src 'self' data:; media-src 'self'; style-src 'self' 'unsafe-inline'; "
                 "script-src 'self' 'unsafe-inline'; font-src 'self' data:; connect-src 'none'; form-action 'none'; "
                 "frame-ancestors 'none'; base-uri 'none'")


class _Answer(Exception):
    """An answer other than the usual one: an HTTP status, a message a person can act on, and more fields."""

    def __init__(self, status: int, message: str, **more):
        super().__init__(message)
        self.status, self.message, self.more = status, message, more


# ------------------------------------------------------------------ what a job says, while it runs

_local = threading.local()
_hooks_lock = threading.Lock()
_hooks = {"users": 0, "run": None, "stderr": None, "sha": None, "make": None, "held": None, "clock": None}


def _job():
    return getattr(_local, "job", None)


class _Clock:
    """make's time module while a studio runs: a job's thread sleeps on its job's stop, so Stop ends a wait at once.
    Every other thread, and everything but sleep, is the real time module."""

    def __init__(self, real):
        self._real = real

    def sleep(self, seconds):
        job = _job()
        if job is None:
            return self._real.sleep(seconds)
        job.stop_event.wait(max(0.0, float(seconds or 0)))
        return None

    def __getattr__(self, name):
        return getattr(self._real, name)


def _held_or_stopped(real):
    """make's hold check while a studio runs: a job the person stopped reads as held, so make ends its pass the way a
    hold ends it (what was sent stays sent, and nothing more is sent)."""
    def held(folder):
        job = _job()
        if job is not None and job.stop_event.is_set():
            return True
        return real(folder)

    held.studio_wraps = real
    return held


class _Err:
    """sys.stderr while a studio runs: a job's thread writes into its job's lines, every other thread to the terminal.
    A job's thread counts as a terminal, so the cut and the stems print their progress."""

    def __init__(self, real):
        self._real = real

    def write(self, text):
        job = _job()
        if job is None:
            return self._real.write(text)
        job.feed(str(text))
        return len(text)

    def flush(self):
        if _job() is None:
            try:
                self._real.flush()
            except (OSError, ValueError):
                pass

    def isatty(self):
        if _job() is not None:
            return True
        try:
            return bool(self._real.isatty())
        except (AttributeError, ValueError):
            return False

    def __getattr__(self, name):
        return getattr(self._real, name)


_hashes: dict = {}


def _hash_cached(real):
    """film's hash of the files a yes covers, kept while the files are unchanged, for the studio's own state only (a
    thread that asks for it). Every other caller, make and lock among them, hashes every byte as before."""
    def sha256_files(paths):
        if not getattr(_local, "cache_hashes", False):
            return real(paths)
        paths = list(paths)
        key = []
        for p in sorted(Path(x) for x in paths):
            try:
                st = p.stat()
                key.append((str(p), st.st_mtime_ns, st.st_size))
            except OSError:
                key.append((str(p), -1, -1))
        key = tuple(key)
        hit = _hashes.get(key)
        if hit is None:
            hit = real(paths)
            if len(_hashes) > 256:
                _hashes.clear()
            _hashes[key] = hit
        return hit

    sha256_files.studio_wraps = real
    return sha256_files


def _install() -> None:
    with _hooks_lock:
        if _hooks["users"] == 0:
            real_run = media.run

            def run(cmd, *args, **kwargs):
                job = _job()
                if job is not None:
                    job.doing(kwargs.get("what", args[1] if len(args) > 1 else ""))
                return real_run(cmd, *args, **kwargs)

            run.studio_wraps = real_run
            _hooks["run"], _hooks["stderr"], _hooks["sha"] = real_run, sys.stderr, film.sha256_files
            media.run = run
            film.sha256_files = _hash_cached(film.sha256_files)
            sys.stderr = _Err(sys.stderr)
            make = _module("make")
            if make is not None and hasattr(make, "_held") and hasattr(make, "time"):
                _hooks["make"], _hooks["held"], _hooks["clock"] = make, make._held, make.time  # noqa: SLF001
                make._held = _held_or_stopped(make._held)  # noqa: SLF001
                make.time = _Clock(make.time)
        _hooks["users"] += 1


def _uninstall() -> None:
    with _hooks_lock:
        _hooks["users"] = max(0, _hooks["users"] - 1)
        if _hooks["users"] == 0 and _hooks["run"] is not None:
            media.run = _hooks["run"]
            film.sha256_files = _hooks["sha"]
            if isinstance(sys.stderr, _Err):
                sys.stderr = _hooks["stderr"]
            make = _hooks["make"]
            if make is not None:
                make._held, make.time = _hooks["held"], _hooks["clock"]  # noqa: SLF001
            _hooks["run"] = _hooks["stderr"] = _hooks["sha"] = None
            _hooks["make"] = _hooks["held"] = _hooks["clock"] = None
            _hashes.clear()


def _terminal():
    """The real stderr, for the studio's own notes to the person at the terminal."""
    err = sys.stderr
    return err._real if isinstance(err, _Err) else err


class Job:
    """One command the page started: its lines as they come, then its result."""

    def __init__(self, name: str, argv: list, title: str):
        self.id = secrets.token_hex(6)
        self.name, self.argv, self.title = name, list(argv), title
        self.command = "si01.py " + " ".join(_shown(a) for a in argv)
        self.lines: list = []
        self.progress = ""
        self.status = "running"
        self.result: dict = {}
        self.started = time.time()
        self.ended = 0.0
        self.stop_event = threading.Event()  # Stop: a make's wait ends at once (see _Clock and _held_or_stopped)
        self.waits = name == "make" and "--wait" in self.argv
        self._buf = ""
        self._steps: set = set()
        self._cv = threading.Condition(threading.RLock())

    def stop(self) -> bool:
        """The person's Stop. Only a make that waits can stop early: it ends its pass as a hold ends it."""
        if self.status != "running" or not self.waits:
            return False
        if not self.stop_event.is_set():
            self.stop_event.set()
            self.say("Stopping: make ends its wait now. What is out at the provider is still being made.", "say")
        return True

    def say(self, text: str, kind: str = "say") -> None:
        text = str(text or "").rstrip()
        if not text:
            return
        with self._cv:
            self.lines.append({"n": len(self.lines), "at": round(time.time() - self.started, 1), "kind": kind,
                               "text": text})
            self._cv.notify_all()

    def feed(self, text: str) -> None:
        """What the job's thread wrote to its terminal: whole lines become lines, a line rewritten with \\r is the
        progress shown under them."""
        with self._cv:
            parts = re.split(r"([\r\n])", self._buf + text)
            tail = parts.pop()
            for i in range(0, len(parts), 2):
                seg, sep = parts[i].strip(), parts[i + 1]
                if seg and sep == "\n":
                    self.say(seg)
                elif seg:
                    self.progress = seg
            self._buf = tail
            if tail.strip() and parts and parts[-1] == "\r":
                self.progress = tail.strip()

    def doing(self, what) -> None:
        what = str(what or "").strip()
        if not what or what.lower() in ("ffmpeg", "ffprobe"):
            return
        nice = what[:1].upper() + what[1:]
        self.progress = nice
        if SAY_STEPS.match(what) and what.lower() not in self._steps:
            self._steps.add(what.lower())
            self.say(nice + ".")

    def view(self, since: int = 0) -> dict:
        with self._cv:
            lines = self.lines[max(0, since):]
        out = {"id": self.id, "name": self.name, "title": self.title, "status": self.status, "command": self.command,
               "typed": _typed(self.command),
               "elapsed": round((self.ended or time.time()) - self.started, 1), "lines": lines,
               "count": since + len(lines), "progress": self.progress if self.status == "running" else "",
               "waits": self.waits, "stopping": self.stop_event.is_set(), "dry_run": "--dry-run" in self.argv}
        if self.status != "running":
            out["line"] = self.result.get("line", "")
            out["next"] = self.result.get("command", "")
            out["next_action"] = _action(out["next"], {}) if out["next"] else {"kind": ""}
            res = self.result.get("result") if isinstance(self.result.get("result"), dict) else {}
            out["waiting"] = [str(x) for x in res.get("waiting") or []] if self.name == "make" else []
            out["orders"] = [str(x) for x in res.get("orders") or []] if self.name == "order" else []
            out["stage"] = str(res.get("stage") or "") if self.name == "order" else ""
            out["folder"] = str(res.get("folder") or "") if self.name == "start" else ""
            out["text"] = str(res.get("text") or "") if self.name == "hear" else ""
        return out


# ------------------------------------------------------------------ small helpers

_SHELL = re.compile(r"[\s\"'&;|<>()$`!*?\[\]{}^%#]")
# The comments of song/words.txt that are not a sung line's own words (song.word_list_text writes them)
_NOT_A_LINE = ("The sung words of", "Play the song", "A ? at the end", "No sung words yet", "Heard but not on",
               "Lines of the sheet that got no time")


def _shown(arg: str) -> str:
    """One argument of a command as a person would type it: quoted when a shell would split it or read anything in
    it, the way every command of the kit prints it (out.arg)."""
    text = str(arg)
    quote = getattr(_out, "arg", None)
    if callable(quote):
        return quote(text)
    return f'"{text}"' if not text or _SHELL.search(text) else text


def _typed(command: str) -> str:
    """A command as a person pastes it in a terminal in any folder (out.runnable: this si01.py's full path)."""
    full = getattr(_out, "runnable", None)
    return full(command) if callable(full) and command else command


# The kit's lines are written for an agent that works beside the person ("show it to the person"). On the page the
# person reads them, so these say the same thing to them, with the page's own buttons where a command was named.
# Each is (pattern, words); they run in order on every line, the narrow ones before the general ones.
_ON_PAGE = [(re.compile(p), w) for p, w in (
    (r"Show the orders to the person, with the requests si01\.py make --dry-run prints for them before the lock: "
     r"the prompts, the files and the quantities\. On their yes, lock the batch\.",
     "Read each order and the exact request it sends (the prompts, the files and the quantities), then say yes."),
    (r"Show it to the person, with the request si01\.py make --dry-run prints for it; on their yes, lock it and make "
     r"it\. When it comes back, pick it for ([\w.-]+)\.",
     r"Read it and the exact request it sends, then say yes and send it. When it comes back, choose it for \1."),
    (r"After the person's yes, run each card in its app and save the file in drop/ under the name on the card; make "
     r"then files it\.",
     "After your yes, run each card in its app and save the file in the card's box on the Orders page: it is filed "
     "for you."),
    (r"The board has changed since the person's yes: show it again and lock it once more \(si01\.py lock board\)\.",
     "The board has changed since your yes: look at it again and say yes once more."),
    (r"The board is not locked yet \(si01\.py lock board\): ",
     "You have not said yes to the board yet: "),
    (r"There is no profile yet, so the kit chose as if you had no keys: run si01\.py have to find them\.",
     "There is no profile yet, so the kit chose as if you had no keys: run si01.py have in a terminal to find them."),
    (r"(\S+)\. Show it to the person\.", r"\1. Watch it here."),
    (r"Nothing becomes a pick by itself: look at each file, and pick one per shot with the person's yes\.",
     "Nothing becomes a pick by itself: look at each file and choose one for each shot."),
    (r"A sheet is used once it is picked: si01\.py pick .*$",
     "A sheet is used once it is picked: choose it on the Look page."),
    (r"the check names the frame: si01\.py check .*$", "the take's check names the frame."),
    (r"Still being made: (.+?)\. Run make again to collect (them|it)\.",
     r"Still being made: \1. Collect asks for \2 again."),
    (r"Not locked yet: (.+?)\. Show them to the person before they run the cards; on their yes: .*$",
     r"Not said yes to yet: \1. Say yes to them before you run their cards."),
    (r"Not locked, so not sent: (.+?)\. Show them to the person; on their yes: .*$",
     r"Not said yes to, so not sent: \1. Say yes to them first."),
    (r"Changed since the person's yes, so not sent: (.+?) \(an order changed, or its batch gained one\)\. Show the "
     r"batch again; on a yes: .*$",
     r"Changed since your yes, so not sent: \1 (an order changed, or its batch gained one). Look at them again and "
     r"say yes."),
    (r"Nothing is sent and no card is run without the person's yes: show them what is above, and on their yes run .*$",
     "Nothing is sent and no card is run without your yes: read what is above, then say yes."),
    (r"Play the song with (\S+) open and check each time\. Fix any there, then run: si01\.py map --from manual "
     r"--file \S+",
     "Play the song and check each time under The sung words on the Story page. Fix any there, then press Save the "
     "times."),
    (r"To check the times by eye, si01\.py map --pictures draws each sung line over the vocal's waveform\.",
     "To check the times by eye, make the map again: the studio draws each sung line over the vocal's waveform."),
    (r"There is no story yet\. Write it on one page in story\.md, show it to the person, then lock it\.",
     "There is no story yet. Write it on the Story page and save it, then say yes to it."),
    (r"when the person likes (a take|the shot), pick it, then (si01\.py order \S+ --final-from \S+)",
     r"when you like \1, choose it, then order its final (\2)"),
    (r"when the person likes (a take|the shot), (si01\.py order \S+ --final-from \S+) writes it",
     r"when you like \1, Order its final (\2) writes it"),
    (r"wait(s?) for the person to listen and pick the film's voice",
     r"wait\1 for you to listen and choose the film's voice"),
    (r"this still is what a new take of it starts from: si01\.py order (\w+) --shots (\S+) .*$",
     r"this still is what a new take of it starts from: order a new \1 for \2 on its page."),
    (r"^Locked (?:orders:\S+|story|look|board|picks|cut)( \([^)]*\))?\. A change to it from now on sends what depends "
     r"on it back\.", "Your yes is recorded. A change to it from now on needs a new yes."),
    (r"\bfor the person's yes\b", "for your yes"),
    (r"\b[Tt]he person's yes\b", "your yes"),
    (r"\bthe person's\b", "your"),
    (r"\bon their yes\b", "on your yes"),
    (r"\bshow (it|them) to the person\b", r"look at \1"),
    (r"\bShow (it|them) to the person\b", r"Look at \1"),
    (r"\bwith the person\b", "with you"),
    (r"\bthe person\b", "you"),
    (r"(si01\.py [^\n]*?) --film (?:\"[^\"]*\"|'[^']*'|\S+)", r"\1"),  # the film is the one on the page
)]


def _for_page(text) -> str:
    """A line of the kit's, worded for the person who reads it on the page (see _ON_PAGE)."""
    out = []
    for line in str(text or "").split("\n"):
        for rx, words in _ON_PAGE:
            line = rx.sub(words, line)
        out.append(line)
    return "\n".join(out)


def _told(text) -> str:
    """_for_page, with what a bare si01.py in it stands for: a command the person types in a terminal."""
    page = _for_page(text)
    more = _out.short_form(page)
    return f"{page.rstrip()}\n{more}" if more else page


def _replace(src: Path, dst: Path) -> None:
    """os.replace, waiting a moment on Windows while another program (a player, a scanner) still holds dst open."""
    shared = getattr(_out, "replace", None)
    if callable(shared):
        return shared(src, dst)
    for attempt in range(31):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if os.name != "nt" or attempt == 30:
                raise Problem(f"{Path(dst).name} is open in another program (a player, or this page playing it). "
                              "Close it there, then try again.")
            time.sleep(0.1)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _size(n: int) -> str:
    for unit, step in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= step:
            return f"{n / step:.1f} {unit}"
    return f"{n} bytes"


def _and(items: list) -> str:
    items = [str(x) for x in items if str(x)]
    if not items:
        return ""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _kind_of_file(rel: str) -> str:
    ext = Path(rel).suffix.lower()
    return "picture" if ext in media.IMAGE_EXT else "video" if ext in media.VIDEO_EXT else \
        "sound" if ext in media.AUDIO_EXT else "file"


def _cli():
    """si01.py, the command line beside this package: its parser builds every argument a module command reads."""
    main = sys.modules.get("__main__")
    if main is not None and Path(str(getattr(main, "__file__", "") or "")).name == "si01.py" \
            and hasattr(main, "parser"):
        return main
    try:
        import si01  # noqa: PLC0415 - the command line sits beside this package
        return si01
    except (ImportError, SystemExit):
        return None


def _no_exit(ap: argparse.ArgumentParser) -> None:
    """argparse exits on a mistake; the studio says it instead."""
    def error(message):
        raise Problem(f"The studio made a command the kit does not take ({message}). Run it from a terminal instead.")

    stack = [ap]
    while stack:
        p = stack.pop()
        p.error = error
        for action in p._actions:  # noqa: SLF001 - argparse keeps its subcommands here
            if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
                stack.extend(action.choices.values())


def _reads(module, name: str) -> bool:
    """Whether a module's commands read an option (the contract: getattr(args, NAME, default))."""
    try:
        src = inspect.getsource(module)
    except (OSError, TypeError):
        return False
    return f'getattr(args, "{name}"' in src or f"args.{name}" in src


def _module(name: str):
    """One of the kit's modules, or None when this copy of the kit does not have it (board.py, before it is built)."""
    full = f"{__package__ or 'si01kit'}.{name}"
    try:
        return importlib.import_module(full)
    except ImportError as exc:
        if exc.name == full:
            return None
        raise


# ------------------------------------------------------------------ the studio

class Studio:
    """One film, its token, its jobs and what the page asks of it. With no film yet (folder None), the start page:
    what this computer has, and the song, the lyric sheet and the title start makes the film from."""

    def __init__(self, folder: Path | None, base: Path | None = None):
        self.folder = Path(folder).resolve() if folder is not None else None
        self.base = Path(base or Path.cwd()).expanduser().resolve()  # where the start page makes a new film
        self.token = secrets.token_urlsafe(32)
        self.port = 0
        self.url = ""
        self.server = None
        self.thread = None
        self.guard = threading.RLock()  # one change to the film at a time
        self.job: Job | None = None
        self.jobs: collections.OrderedDict = collections.OrderedDict()
        self.hold_wanted = None  # a hold asked for while a job ran: made sure of when it ends
        self._thumbs: collections.OrderedDict = collections.OrderedDict()
        self._thumb_lock = threading.Lock()
        self._thumb_gate = threading.Semaphore(3)
        self._infos: dict = {}
        self._state = ("", None)
        self._state_lock = threading.Lock()
        self._quiet = ("", set())  # the words that start where the vocal stem is silent, for the word editor
        self.staged: dict = {}  # the start page's song and lyric sheet, saved here until start copies them in
        self._stage_dir: Path | None = None
        self.poster_others: dict = {}  # the next best posters the last deliver named, and the poster they go with
        self.features = self._features()
        if self.folder is not None:
            self._sweep()

    def _sweep(self) -> None:
        for part in (self.folder / "drop").glob(".upload-*.part"):  # left by an upload that broke off a day ago
            try:
                if time.time() - part.stat().st_mtime > 86400:
                    part.unlink()
            except OSError:
                pass

    def need_film(self) -> Path:
        if self.folder is None:
            raise _Answer(409, "There is no film yet. Start one on this page first.", start=True)
        return self.folder

    def open_film(self, folder) -> None:
        """The film start made, from now on the one this studio shows."""
        with self.guard:
            self.folder = Path(folder).resolve()
            self._state = ("", None)
            self._infos.clear()
            self._sweep()
        self.clear_staged()

    def clear_staged(self) -> None:
        self.staged = {}
        if self._stage_dir is not None:
            shutil.rmtree(self._stage_dir, ignore_errors=True)
            self._stage_dir = None

    # ---- who may ask

    @property
    def hosts(self) -> tuple:
        return (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

    @property
    def origins(self) -> tuple:
        return (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}")

    def token_ok(self, given: str) -> bool:
        return hmac.compare_digest(str(given).encode("utf-8", "replace"), self.token.encode("ascii"))

    def host_ok(self, host: str) -> bool:
        return str(host or "").strip().lower() in self.hosts

    def origin_ok(self, headers) -> bool:
        """A change comes only from the studio's own page: its header, its origin, and the browser's same-origin mark."""
        if headers.get("X-SI01-Studio") != "1":
            return False
        if (headers.get("Origin") or "").strip().lower() not in self.origins:
            return False
        site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
        return site in ("", "same-origin")

    # ---- what the kit offers in this copy

    def _features(self) -> dict:
        out = {"board": False, "map_pictures": False, "card_text": False, "card_vertical": False, "poster": False,
               "teaser_auto": False, "pick_frame": False, "pick_crop": False, "final_from": False, "size": False}
        board = _module("board")
        out["board"] = board is not None and hasattr(board, "cmd_board")
        song = _module("song")
        out["map_pictures"] = song is not None and _reads(song, "pictures")
        deliver = _module("deliver")
        if deliver is not None:
            out["card_text"] = _reads(deliver, "card_text")
            out["card_vertical"] = _reads(deliver, "card_vertical")
            out["poster"] = _reads(deliver, "poster")
            try:
                src = inspect.getsource(deliver)
            except (OSError, TypeError):
                src = ""
            out["teaser_auto"] = bool(re.search(r"teaser[^\n]{0,120}['\"]auto['\"]|['\"]auto['\"][^\n]{0,120}teaser",
                                                src, re.I))
        out["pick_frame"] = _reads(film, "frame")
        out["pick_crop"] = _reads(film, "crop")
        order = _module("order")
        out["final_from"] = order is not None and _reads(order, "final_from") and hasattr(order, "final_way")
        out["size"] = order is not None and _reads(order, "size")  # order still --size large, once order reads it
        return out

    # ---- the film's files

    def rel_path(self, rel: str, must_exist: bool = True) -> Path:
        """A file inside the film folder, from a path relative to it. Anything else is refused: an absolute path,
        a step up, a hidden part, a link that leads out of the folder."""
        folder = self.need_film()
        rel = str(rel or "")
        # no colon anywhere: a drive letter, or on Windows a file's hidden stream (x.png:Zone.Identifier)
        if not rel or "\x00" in rel or "\\" in rel or ":" in rel or rel.startswith("/"):
            raise _Answer(404, "That file is not in the film folder.")
        parts = rel.split("/")
        if any(p in ("", ".", "..") or p.startswith(".") for p in parts):
            raise _Answer(404, "That file is not in the film folder.")
        path = (folder / Path(*parts)).resolve()
        try:
            inside = path.relative_to(folder)
        except ValueError:
            raise _Answer(404, "That file is not in the film folder.")
        if any(p.startswith(".") for p in inside.parts):  # a short name (SECRET~1) that led to a hidden folder
            raise _Answer(404, "That file is not in the film folder.")
        if must_exist and not path.is_file():
            raise _Answer(404, f"{rel} is not in the film folder.")
        return path

    def _rel(self, path) -> str:
        return film.rel(self.folder, path)

    def _info(self, path: Path) -> dict:
        """media.info, kept while the file is unchanged."""
        try:
            st = path.stat()
        except OSError:
            return {}
        key = (str(path), st.st_mtime_ns, st.st_size)
        hit = self._infos.get(key)
        if hit is None:
            try:
                hit = media.info(path)
            except Problem:
                hit = {}
            if len(self._infos) > 500:
                self._infos.clear()
            self._infos[key] = hit
        return hit

    # ---- the state the page shows

    def fingerprint(self) -> str:
        h = hashlib.sha1()
        j = self.job
        if self.folder is None:  # the start page: what have found, and what was brought for the film
            try:
                from . import profile  # noqa: PLC0415
                st = os.stat(profile.path())
                h.update(f"have:{st.st_mtime_ns}:{st.st_size};".encode())
            except (OSError, Problem):
                h.update(b"have:-;")
            h.update(json.dumps(sorted((k, str(v)) for k, v in self.staged.items())).encode())
            h.update(f"base:{self.base};job:{j.id if j else ''}:{j.status if j else ''}".encode())
            return "start-" + h.hexdigest()[:20]
        for name in FINGER_FILES:
            try:
                st = os.stat(self.folder / name)
                h.update(f"{name}:{st.st_mtime_ns}:{st.st_size};".encode())
            except OSError:
                h.update(f"{name}:-;".encode())
        for d in FINGER_DIRS:
            try:
                with os.scandir(self.folder / d) as it:
                    for e in sorted(it, key=lambda e: e.name):
                        try:
                            st = e.stat()
                        except OSError:
                            continue
                        h.update(f"{d}/{e.name}:{st.st_mtime_ns}:{st.st_size};".encode())
            except OSError:
                h.update(f"{d}:-;".encode())
        h.update(f"job:{j.id if j else ''}:{j.status if j else ''}".encode())
        return h.hexdigest()[:20]

    def state(self, since: str = "") -> dict:
        fp = self.fingerprint()
        if since and since == fp:
            return {"same": True, "fp": fp}
        with self._state_lock:
            if self._state[0] == fp and self._state[1] is not None:
                return self._state[1]
            if self.folder is None:
                st = self._start_state()
            else:
                _local.cache_hashes = True  # the page's view of each yes; a lock itself hashes every byte
                try:
                    st = self._build()
                except Problem as exc:
                    st = {"broken": str(exc), "film": {"title": self.folder.name, "folder": str(self.folder)}}
                finally:
                    _local.cache_hashes = False
            st["fp"] = fp
            self._state = (fp, st)
            return st

    # ---- the start page

    def _start_state(self) -> dict:
        """What the start page shows: what have found on this computer (the saved profile; never a key, only each
        key's name and where it was found), Demucs and faster-whisper, where the film is made, and what was brought."""
        from . import keys, profile, song  # noqa: PLC0415
        try:
            prof = profile.load()
        except Problem:
            prof = {}
        prof = prof if isinstance(prof, dict) else {}
        ff = prof.get("ffmpeg") if isinstance(prof.get("ffmpeg"), dict) else {}
        found = prof.get("keys") if isinstance(prof.get("keys"), dict) else {}
        key_rows = [{"name": n, "what": str(text), "where": str(found.get(n) or "none")}
                    for n, text in keys.NAMES.items()]
        try:  # the kit's own lookup (on a Mac, the ffmpeg-full keg first)
            ffmpeg_path = media.tool("ffmpeg")
        except Problem:
            ffmpeg_path = ""
        have = {"checked": str(prof.get("checked") or ""), "python": platform.python_version(),
                "system": str(prof.get("system") or ""),
                "ffmpeg": {"found": bool(ff.get("path") or ffmpeg_path), "libx264": ff.get("libx264"),
                           "libass": ff.get("libass"), "drawtext": ff.get("drawtext")},
                "free_gb": prof.get("free_gb"), "keys": key_rows, "comfyui": str(prof.get("comfyui") or ""),
                "apps": [str(a) for a in prof.get("apps") or []], "demucs": bool(song.demucs_ready()),
                "whisper": bool(song.whisper_ready())}
        films = []
        try:
            for p in sorted(self.base.iterdir()):
                if p.is_dir() and not p.name.startswith(".") and (p / film.FILE).is_file():
                    films.append({"folder": str(p), "name": p.name,
                                  "open": _typed(f"si01.py studio --film {_shown(str(p))}")})
        except OSError:
            pass
        staged = {k: {"name": v.get("name", ""), "bytes": v.get("bytes", 0)} for k, v in self.staged.items()}
        return {"mode": "start", "have": have, "dir": str(self.base), "staged": staged, "films": films[:20],
                "key_set": _typed("si01.py key set COMFY_API_KEY"),
                "limits": {"song": LIMIT["sound"], "lyrics": LYRICS_LIMIT},
                "accept": {"song": list(media.AUDIO_EXT + media.VIDEO_EXT)}, "job": self._job_brief(),
                "film": {"title": "", "folder": "", "held": False}}

    def _stage_path(self, name: str) -> Path:
        if self._stage_dir is None or not self._stage_dir.is_dir():
            self._stage_dir = Path(tempfile.mkdtemp(prefix="si01-studio-start-"))
        return self._stage_dir / name

    def stage_song(self, filename: str, length: int, stream) -> dict:
        """The song brought to the start page, kept beside the studio until start copies it into the film."""
        if self.folder is not None:
            raise _Answer(409, "This studio has a film already.")
        if length <= 0:
            raise _Answer(411, "The upload has no length. Choose the file again.")
        if length > LIMIT["sound"]:
            raise _Answer(413, f"That file is {_size(length)}, and a song here is {_size(LIMIT['sound'])} at most.")
        tmp = self._stage_path(f".song-{secrets.token_hex(6)}.part")
        got, head = 0, b""
        try:
            with open(tmp, "wb") as fh:
                while got < length:
                    chunk = stream.read(min(1 << 20, length - got))
                    if not chunk:
                        break
                    if len(head) < 64:
                        head = (head + chunk)[:64]
                    fh.write(chunk)
                    got += len(chunk)
            if got != length:
                raise _Answer(400, "The upload stopped before the whole file arrived. Choose the file again.")
            ext = _sniff(head, "sound") or (_sniff(head, "video") if Path(filename).suffix.lower() in media.VIDEO_EXT
                                            else "")
            if not ext:
                raise _Answer(415, f"That file is not a song the kit reads ({', '.join(media.AUDIO_EXT)}).")
            inf = self._probe(tmp)
            if not inf.get("has_audio"):
                raise _Answer(415, "That file holds no sound that ffprobe can read.")
            stem = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(filename).stem).strip("-.")[:60] or "song"
            dest = self._stage_path(stem + ext)
            old = self.staged.get("song", {}).get("path")
            if old and Path(old) != dest:
                try:
                    Path(old).unlink()
                except OSError:
                    pass
            _replace(tmp, dest)
            self.staged["song"] = {"path": str(dest), "name": Path(filename).name or dest.name, "bytes": got,
                                   "seconds": round(float(inf.get("duration") or 0), 1)}
            return done({"song": dest.name, "bytes": got, "seconds": self.staged["song"]["seconds"]},
                        f"Brought the song {Path(filename).name or dest.name} ({_size(got)}, "
                        f"{self.staged['song']['seconds']:.1f} s). Start copies it into the film folder.")
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass

    def start_film(self, o: dict) -> Job:
        """start TITLE --song FILE [--lyrics FILE] --dir DIR, from the start page, as a job."""
        if self.folder is not None:
            raise _Answer(409, "This studio has a film already.")
        title = " ".join(str(o.get("title") or "").split())
        if not title:
            raise _Answer(400, "Give the film a title.")
        if len(title) > 120:
            raise _Answer(400, "Keep the title short: 120 letters at most.")
        song_path = str(o.get("song_path") or "").strip().strip('"')
        if o.get("song") == "staged" or not song_path:
            got = self.staged.get("song", {}).get("path")
            if not got or not Path(got).is_file():
                raise _Answer(400, "Bring the song first: choose its file, or give its path on this computer.")
            song_path = got
        else:
            p = Path(song_path).expanduser()
            if not p.is_file():
                raise _Answer(400, f"There is no file at {song_path}. Give the song's whole path, or choose its file.")
            if p.suffix.lower() not in media.AUDIO_EXT + media.VIDEO_EXT:
                raise _Answer(400, f"{p.name} is not a song file the kit reads ({', '.join(media.AUDIO_EXT)}).")
            song_path = str(p.resolve())
        lyrics = str(o.get("lyrics") or "")
        if len(lyrics.encode("utf-8")) > LYRICS_LIMIT:
            raise _Answer(413, "That lyric sheet is too long to bring here.")
        base = Path(str(o.get("dir") or "").strip().strip('"') or self.base).expanduser()
        if not base.is_dir():
            raise _Answer(400, f"There is no folder {base}. Give a folder that exists for the film to be made in.")
        argv = ["start", title, "--song", song_path, "--dir", str(base.resolve())]
        lyrics = lyrics.replace("\r\n", "\n").replace("\r", "\n").strip()
        if lyrics:
            sheet = self._stage_path("lyrics.txt")
            sheet.write_text(lyrics + "\n", encoding="utf-8")
            argv += ["--lyrics", str(sheet)]
        return self.start_job("start", {"argv": argv})

    def _orders(self) -> list:
        out = []
        for p in sorted((self.folder / "orders").glob("*.json")):
            try:
                o = read_json(p)
            except Problem:
                continue
            if isinstance(o, dict) and o.get("id") == p.stem:
                out.append(o)
        return out

    def _build(self) -> dict:
        folder = self.folder
        data = film.load(folder)
        stages = film.stages(folder, data)
        for st in stages:  # the Steps page reads each stage's detail: in the person's words
            st["detail"] = _for_page(st.get("detail") or "")
        orders = self._orders()
        from . import tools  # noqa: PLC0415 - the tools registry, for names
        try:
            reg = tools.load()
        except Exception:  # noqa: BLE001 - names only: a missing registry leaves the ids
            reg = {"route_info": {}, "apps": {}}
        cut = folder / "cut" / "cut.mp4"
        cut_t = cut.stat().st_mtime if cut.exists() else None
        fps = _fps(data)

        by_target: dict = {}
        for o in orders:
            by_target.setdefault(film._key(o.get("target") or o.get("shot")), []).append(o)  # noqa: SLF001

        def results_of(ident) -> list:
            rows = []
            for o in by_target.get(film._key(ident), []):  # noqa: SLF001
                for r in o.get("results") or []:
                    if isinstance(r, str) and r:
                        rows.append({"file": r, "order": o["id"], "stage": o.get("stage", ""),
                                     "kind": _kind_of_file(r), "ok": (folder / r).is_file(),
                                     "v": self._ver(r)})
            return rows

        shots = []
        entries = film._entries(data, "shots")  # noqa: SLF001
        board_marks = self._board_marks(data, entries, orders, cut_t)
        smap = self._map_data(data)
        sung = [x for x in smap.get("lines") or [] if isinstance(x, dict)
                and isinstance(x.get("start"), (int, float)) and isinstance(x.get("end"), (int, float))]
        finals = self._finals(orders, data)
        for n_shot, s in enumerate(entries):
            sid = str(s["id"])
            still = str(s.get("still") or "").replace("\\", "/")  # a path written by hand on Windows
            take = str(s.get("take") or "").replace("\\", "/")
            still_ok, take_ok = film._has(folder, still), film._has(folder, take)  # noqa: SLF001
            kind = s.get("kind") or "shot"
            if sid in board_marks:  # the board sheet's own marks, so the two always agree
                flags = list(board_marks[sid])
            else:
                flags = []
                if still and not still_ok:
                    flags.append({"level": "missing", "short": "still gone", "why": f"its still {still} is not there"})
                if take and not take_ok:
                    flags.append({"level": "missing", "short": "take gone", "why": f"its take {take} is not there"})
                if kind in film.TAKE_KINDS and not take:
                    flags.append({"level": "missing", "short": "no take", "why": "no take yet"})
                if kind == "still" and not still:
                    flags.append({"level": "missing", "short": "no still", "why": "no still yet"})
                if cut_t is not None and any(ok and (folder / f).stat().st_mtime > cut_t
                                             for f, ok in ((still, still_ok), (take, take_ok))):
                    flags.append({"level": "note", "short": "after the cut",
                                  "why": "picked after cut/cut.mp4 was made: cut again"})
            for f in flags:  # a still the cut crops much is a fault the still check fails: shown with its share
                m = re.search(r"crops (\d+)\s?%", f.get("why", "")) if f.get("short") == "cropped" else None
                if m and int(m.group(1)) >= 2:
                    share = int(m.group(1))
                    f.update(level="missing" if share >= 10 else "stale", short=f"cropped {share}%")
            if not (s.get("scene") or "").strip():
                flags.insert(0, {"level": "todo", "short": "no scene", "why": "no scene written yet"})
            cut_in = None
            end = float(s.get("end") or 0)
            if n_shot < len(entries) - 1:  # the cut this shot shares with the next one
                inside = next((x for x in sung if float(x["start"]) + 0.05 < end < float(x["end"]) - 0.05), None)
                if inside is not None:
                    cut_in = {"text": str(inside.get("text") or ""), "start": round(float(inside["start"]), 3),
                              "end": round(float(inside["end"]), 3), "at": round(end, 3),
                              "next": str(entries[n_shot + 1]["id"])}
                    flags.append({"level": "note", "short": "cut in a line",
                                  "why": f"the cut at {end:.2f} s falls inside the sung line \"{cut_in['text'][:60]}\" "
                                         f"({cut_in['start']:.2f} to {cut_in['end']:.2f} s)"})
            res = results_of(sid)
            enter = float(s.get("enter") or 0)
            if take_ok and (kind in film.TAKE_KINDS or not still_ok):
                picture = {"file": take, "t": round(enter / fps + 0.25, 2), "picked": True, "v": self._ver(take)}
            elif still_ok:
                picture = {"file": still, "t": 0, "picked": True, "v": self._ver(still)}
            else:
                newest = next((r for r in reversed(res) if r["ok"] and r["kind"] in ("picture", "video")), None)
                picture = {"file": newest["file"], "t": 0.5 if newest["kind"] == "video" else 0, "picked": False,
                           "v": newest["v"]} if newest else {"file": "", "t": 0, "picked": False, "v": ""}
            stem = Path(take).with_suffix("").as_posix() if take else ""
            strip = f"{stem}-strip.jpg" if stem and (folder / f"{stem}-strip.jpg").is_file() else ""
            mouth = f"takes/{sid}-mouth.jpg" if (folder / "takes" / f"{sid}-mouth.jpg").is_file() else ""
            row = {k: s.get(k) for k in film.SHOT_FIELDS}
            mine = by_target.get(film._key(sid), [])  # noqa: SLF001
            row.update({"id": sid, "kind": kind, "still": still, "take": take, "still_ok": still_ok,
                        "take_ok": take_ok, "still_v": self._ver(still) if still_ok else "",
                        "take_v": self._ver(take) if take_ok else "", "picture": picture, "flags": flags,
                        "results": res, "strip": strip,
                        "mouth": mouth, "source": s.get("source") or "", "cut_in": cut_in,
                        "orders": [{"id": o["id"], "stage": o.get("stage", ""), "status": o.get("status", "draft")}
                                   for o in mine],
                        "finals": [finals[o["id"]] for o in mine if o["id"] in finals],
                        "length": round(float(s.get("end") or 0) - float(s.get("start") or 0), 3)})
            shots.append(row)

        def people(key: str) -> list:
            rows = []
            for c in film._entries(data, key):  # noqa: SLF001
                sheets = [{"file": f, "ok": film._has(folder, f), "v": self._ver(f)}  # noqa: SLF001
                          for f in c.get("sheets") or [] if isinstance(f, str) and f]
                rows.append({"id": str(c["id"]), "name": str(c.get("name") or c["id"]),
                             "description": str(c.get("description") or ""), "sheets": sheets,
                             "results": [r for r in results_of(c["id"]) if r["kind"] == "picture"]})
            return rows

        def sounds(key: str) -> list:
            rows = []
            for x in film._entries(data, key):  # noqa: SLF001
                f = str(x.get("file") or "")
                rows.append({"id": str(x["id"]), "text": str(x.get("line") or x.get("sound") or ""),
                             "direction": str(x.get("direction") or ""), "shot": str(x.get("shot") or ""),
                             "at": x.get("at"), "file": f, "ok": film._has(folder, f),  # noqa: SLF001
                             "results": [r for r in results_of(x["id"]) if r["kind"] == "sound"]})
            return rows

        order_rows = [self._order_row(o, data, reg, finals) for o in orders]
        stages_with = [s for s in STAGE_ORDER if any(o.get("stage") == s for o in orders)]
        locks = {name: film.lock_state(folder, data, name) for name in ("story", "look", "board", "picks", "cut")}
        for s in stages_with:
            locks[f"orders:{s}"] = film.lock_state(folder, data, f"orders:{s}")

        story = folder / "story.md"
        story_bytes = story.read_bytes() if story.is_file() else b""
        lyr_rel = str((data.get("song") or {}).get("lyrics") or "song/lyrics.txt")
        try:
            lyr = self.rel_path(lyr_rel, must_exist=False)
            lyr_bytes = lyr.read_bytes() if lyr.is_file() else b""
        except _Answer:
            lyr_bytes = b""
        song_rel = str((data.get("song") or {}).get("file") or "song/song.wav")
        word_styles = []
        words_mod = _module("words")
        if words_mod is not None:
            word_styles = list(getattr(words_mod, "STYLES", {}) or [])
        frame = data.get("frame") if isinstance(data.get("frame"), dict) else {}
        fw, fh = int(frame.get("width") or 1920), int(frame.get("height") or 1080)
        band = (fh * 9 / 16) / fw if fw and fh else 0.0  # the vertical's 9:16 band, as a share of the frame's width
        moving = sum(1 for s in entries if str(s.get("kind") or "shot") in film.TAKE_KINDS)
        return {
            "film": {"title": data.get("title") or folder.name, "folder": str(folder), "held": bool(data.get("held")),
                     "frame": frame, "look": data.get("look") or {},
                     "band": round(band, 4) if 0 < band < 1 else 0,
                     "song": {"file": song_rel, "duration": float((data.get("song") or {}).get("duration") or 0),
                              "v": self._ver(song_rel)},
                     "created": data.get("created") or "", "words": (data.get("words") or {}).get("style", "")
                     if isinstance(data.get("words"), dict) else ""},
            "stages": stages,
            "next": self.next_step(data, stages, orders),
            "locks": locks,
            "shots": shots,
            "cast": people("cast"),
            "places": people("places"),
            "lines": sounds("lines"),
            "cues": sounds("cues"),
            "orders": order_rows,
            "order_stages": stages_with,
            "media": self._media(data),
            "story": {"text": story_bytes.decode("utf-8", "replace"), "sha": _sha(story_bytes),
                      "exists": story.is_file()},
            "lyrics": {"text": lyr_bytes.decode("utf-8", "replace"), "sha": _sha(lyr_bytes), "file": lyr_rel},
            "map": self._map(data, smap),
            "post": self._text("out/post.txt"),
            "delivered": self._delivered(),
            "log": self._log_lines(),
            "sheets_here": sorted(self._rel(p) for p in (folder / "sheets").glob("*")
                                  if p.is_file() and p.suffix.lower() in media.IMAGE_EXT and not p.name.startswith(".")),
            "kit_sheets": len(self._kit_sheet_files()),
            "look_sheets": self._look_sheets(data),
            "counts": {"shots": len(entries), "stills": len(entries), "takes": moving,
                       "paste": bool(orders) and all(str(o.get("route")) in PASTE for o in orders)},
            "features": self.features,
            "choices": {"kinds": list(film.KINDS),
                        "cameras": list(film._builder_ids("shot", "camera", film.CAMERAS)),  # noqa: SLF001
                        "framings": list(film._builder_ids("still", "framing", film.FRAMINGS)),  # noqa: SLF001
                        "katanas": list(film._builder_ids("still", "katana", film.KATANAS)),  # noqa: SLF001
                        "styles": word_styles},
            "job": self._job_brief(),
        }

    def _board_marks(self, data: dict, entries: list, orders: list, cut_t) -> dict:
        """Every shot's marks as the board sheet gives them (board.py: missing, stale, note), with the media facts
        read once per file. {} when this copy of the kit has no board sheet, so the studio's own marks stand in."""
        board = _module("board")
        if board is None or not all(hasattr(board, n) for n in ("_marks", "_when")):
            return {}
        folder = self.folder
        try:
            from . import cut as cut_mod  # noqa: PLC0415
            width, height, fps = cut_mod.frame_spec(data)[:3]
            yes = (data.get("locks") or {}).get("picks")
            picks_yes = {"files": set(yes.get("files") or []), "at": board._when(yes.get("at"))} \
                if isinstance(yes, dict) else None  # noqa: SLF001
            by_id = {str(o["id"]): o for o in orders}
            out = {}
            for s in entries:
                a, b = float(s.get("start") or 0), float(s.get("end") or 0)
                card = {"id": str(s["id"]), "kind": str(s.get("kind") or "shot").strip(), "start": a, "end": b,
                        "still": str(s.get("still") or "").strip(), "take": str(s.get("take") or "").strip(),
                        "enter": max(0, int(float(s.get("enter") or 0)))}
                if film._has(folder, card["still"]):  # noqa: SLF001
                    inf = self._info(folder / card["still"])
                    w, h = int(inf.get("width") or 0), int(inf.get("height") or 0)
                    if w and h:
                        card["still_size"] = f"{w}x{h}"
                        pic, frame = w / h, width / height
                        card["crop"] = 1 - min(pic, frame) / max(pic, frame)
                if film._has(folder, card["take"]):  # noqa: SLF001
                    inf = self._info(folder / card["take"])
                    card["take_seconds"] = float(inf.get("vduration") or inf.get("duration") or 0.0) or None
                marks = board._marks(folder, data, s, card, by_id, fps, cut_t, picks_yes)  # noqa: SLF001
                out[card["id"]] = [{"level": str(m[0]), "short": str(m[1]), "why": str(m[2])} for m in marks]
            return out
        except Exception:  # noqa: BLE001 - the board's rules changed shape: the studio's own marks stand in
            return {}

    def _ver(self, rel) -> str:
        """A file's version for the page's addresses: it changes whenever the file does, so a cached picture of an
        older file is never shown."""
        try:
            st = (self.folder / str(rel)).stat() if rel else None
        except OSError:
            st = None
        return f"{st.st_mtime_ns:x}-{st.st_size:x}" if st else ""

    def _text(self, rel: str) -> dict:
        p = self.folder / rel
        if not p.is_file():
            return {"text": "", "exists": False, "sha": _sha(b"")}
        raw = p.read_bytes()
        return {"text": raw[:TEXT_LIMIT].decode("utf-8", "replace"), "exists": True, "sha": _sha(raw)}

    def _order_row(self, o: dict, data: dict, reg: dict, finals: dict | None = None) -> dict:
        folder = self.folder
        route = str(o.get("route") or "")
        paste = route in PASTE
        status = str(o.get("status") or "draft")
        tool_id = str(o.get("tool") or "")
        try:
            from . import tools  # noqa: PLC0415
            tool_name = str(tools.tool(tool_id).get("name") or tool_id)
        except Exception:  # noqa: BLE001 - a tool the registry does not know keeps its id
            tool_name = tool_id
        if paste:
            app = (reg.get("apps") or {}).get(cards.info(o, "app") or o.get("model") or "", {})
            route_name = f"paste card in {app.get('name')}" if app.get("name") else "paste card"
        elif route == "agent":
            route_name = "your agent"
        else:
            route_name = str(((reg.get("route_info") or {}).get(route) or {}).get("name") or route)
        attach = []
        for a in o.get("attach") or []:
            rel = str(a.get("file") or "")
            if rel:
                attach.append({"file": rel, "label": str(a.get("name") or cards.ROLE.get(a.get("role", ""), "a file")),
                               "kind": _kind_of_file(rel), "exists": (folder / rel).is_file(),
                               "path": str(folder / rel), "v": self._ver(rel)})
        card = None
        if paste:
            try:
                c = cards.card(folder, o)
                card = {k: c[k] for k in ("app", "site", "mode", "save_as", "more", "other", "noun", "keep", "refuse",
                                          "notes", "tool", "tool_id")}
                card["blocks"] = [{"label": k, "text": v} for k, v in c["blocks"]]
                card["settings"] = [{"label": k, "text": str(v)} for k, v in c["settings"]]
                card["kind"] = cards.kind_of(o)
                card["accept"] = list(KIND_EXT[card["kind"]])
                card["limit"] = LIMIT[card["kind"]]
                card["drop"] = sorted(p.name for p in (folder / "drop").glob(f"{o['id']}*")
                                      if p.is_file() and not p.name.startswith("."))
            except Exception as exc:  # noqa: BLE001 - one broken card never hides the others
                card = {"error": f"This card could not be read: {exc}"}
        agent = None
        if route == "agent" and status not in ("done", "failed"):
            try:
                from . import make  # noqa: PLC0415
                call = make.agent_call(folder, data, o)
                agent = {"steps": call.get("steps") or [], "fields": call.get("fields") or {},
                         "tool": call.get("tool", ""), "connector": call.get("connector", ""),
                         "save_as": [Path(p).name for p in call.get("save_as") or []]}
            except Exception:  # noqa: BLE001 - the card shows the order without it
                agent = None
        fields = {k: v for k, v in (o.get("fields") or {}).items()
                  if k in ("aspect", "duration", "quality", "mode", "loop") and isinstance(v, (str, int, float, bool))}
        requests = [r for r in o.get("requests") or [] if isinstance(r, dict)]
        errors = [str(r.get("error")) for r in requests if r.get("error")]
        return {"id": o["id"], "stage": str(o.get("stage") or ""), "target": str(o.get("target") or o.get("shot") or ""),
                "what": str(o.get("what") or ""), "tool": tool_id, "tool_name": tool_name, "route": route,
                "route_name": route_name, "status": status, "count": o.get("count") or 1, "unit": o.get("unit") or "",
                "quantity": o.get("quantity"), "prompt": str(o.get("prompt") or ""), "note": str(o.get("note") or ""),
                "attach": attach, "fields": fields, "card": card, "agent": agent,
                "results": [{"file": r, "kind": _kind_of_file(r), "ok": (folder / r).is_file(), "v": self._ver(r)}
                            for r in o.get("results") or [] if isinstance(r, str) and r],
                "requests": len(requests), "errors": errors[-3:], "made": str(o.get("made") or ""),
                "draft": str((o.get("fields") or {}).get("quality") or "") == "draft",
                "final": (finals or {}).get(o["id"])}

    def _media(self, data: dict) -> dict:
        folder = self.folder
        picks = [folder / s[k] for s in film._entries(data, "shots") for k in ("still", "take")  # noqa: SLF001
                 if isinstance(s.get(k), str) and s.get(k) and (folder / s[k]).is_file()]
        newest_pick = max((p.stat().st_mtime for p in picks), default=0.0)
        out = {}
        times = {}
        for name, title, files in PLAYERS:
            rel = next((f for f in files if (folder / f).is_file()), "")
            entry = {"name": name, "title": title, "file": rel, "exists": bool(rel), "files": list(files)}
            if rel:
                p = folder / rel
                st = p.stat()
                inf = self._info(p)
                entry.update({"bytes": st.st_size, "v": self._ver(rel), "made": time.strftime(
                    "%Y-%m-%d %H:%M", time.localtime(st.st_mtime)), "duration": round(float(inf.get("duration") or 0), 2),
                    "width": inf.get("width") or 0, "height": inf.get("height") or 0})
                times[name] = st.st_mtime
            out[name] = entry
        stale = {}
        if "cut" in times and newest_pick > times["cut"]:
            stale["cut"] = "A still or take was picked after this cut was made."
        if "board" in times and newest_pick > times["board"]:
            stale["board"] = "A still was picked after this board cut was made."
        if "words" in times and "cut" in times and times["words"] < times["cut"]:
            stale["words"] = "The cut was made again after these words were drawn."
        elif "words" in times and "cut" in stale:
            stale["words"] = "The cut these words are drawn on is older than a pick."
        if "master" in times:
            base = max(times.get("words", 0), times.get("cut", 0))
            if base > times["master"]:
                stale["master"] = "The cut or the words changed after this master was made."
        try:
            rec = read_json(folder / "out" / "deliver.json", default={})
        except Problem:
            rec = {}
        rec = rec if isinstance(rec, dict) else {}

        def older(name: str, rel: str, made: float) -> str:
            """Why a file cut from the master no longer shows the film, or "". deliver and fix write it down
            (deliver.older); a file they have no record of goes by its age."""
            why = deliver.stale_files(rec).get(Path(rel).name)
            if why:
                return ("It shows a shot as it was before its fix." if why == "fix" else
                        f"The {why} was made again after this one.")
            if "master" in times and made < times["master"] and not ("stale" in rec and rec.get(name)):
                return "The master was made again after this one."
            return ""

        for name in ("vertical", "teaser", "teaser_vertical"):
            why = older(name, out[name]["file"], times[name]) if name in times else ""
            if why:
                stale[name] = why
        for name, why in stale.items():
            out[name]["stale"] = why
        poster = folder / "out" / "poster.jpg"
        out["poster"] = {"name": "poster", "title": "The poster", "file": "out/poster.jpg" if poster.is_file() else "",
                         "exists": poster.is_file(), "v": self._ver("out/poster.jpg")}
        if poster.is_file():
            st = poster.stat()
            inf = self._info(poster)
            out["poster"].update(bytes=st.st_size, made=time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
                                 width=inf.get("width") or 0, height=inf.get("height") or 0)
            why = older("poster", "out/poster.jpg", st.st_mtime)
            if why:
                out["poster"]["stale"] = why
            kept = self.poster_others if isinstance(self.poster_others, dict) else {}
            if kept.get("mtime") == st.st_mtime_ns:  # the runners-up the deliver that made this poster named
                out["poster"]["others"] = kept.get("others") or []
        poster_rec = rec.get("poster") if isinstance(rec.get("poster"), dict) else {}
        if poster.is_file() and poster_rec:
            out["poster"].update(second=poster_rec.get("second"), shot=poster_rec.get("shot") or "",
                                 asked=poster_rec.get("asked"))
        for name, title, rel in CARDS:  # the end cards deliver made from the person's words
            p = folder / rel
            entry = {"name": name, "title": title, "file": rel if p.is_file() else "", "exists": p.is_file(),
                     "v": self._ver(rel), "picture": True}
            if p.is_file():
                st = p.stat()
                inf = self._info(p)
                entry.update(bytes=st.st_size, made=time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
                             width=inf.get("width") or 0, height=inf.get("height") or 0)
            out[name] = entry
        own = (rec.get("card") or {}).get("file", "") if isinstance(rec, dict) and isinstance(rec.get("card"), dict) \
            else ""
        if own and own not in [c[2] for c in CARDS] and not Path(own).is_absolute() and ":" not in own \
                and (folder / own).is_file():  # the person's own end card, when it is in the film folder
            out["card"].update(file=own, exists=True, v=self._ver(own), own=True,
                               picture=Path(own).suffix.lower() in media.IMAGE_EXT)
        return out

    def _map_data(self, data: dict) -> dict:
        """song/map.json as a dict ({} when it is missing or broken)."""
        rel = str((data.get("song") or {}).get("map") or "song/map.json")
        try:
            m = read_json(self.folder / rel, default={})
        except Problem:
            return {}
        return m if isinstance(m, dict) else {}

    def _map(self, data: dict, m: dict | None = None) -> dict:
        rel = str((data.get("song") or {}).get("map") or "song/map.json")
        if not m:  # read again, so a broken map says why
            try:
                m = read_json(self.folder / rel, default={})
            except Problem as exc:
                return {"exists": True, "broken": str(exc)}
        if not isinstance(m, dict) or not m:
            return {"exists": False}
        words = [w for w in m.get("words") or [] if isinstance(w, dict)]
        lines = [{"text": str(x.get("text") or ""), "start": x.get("start"), "end": x.get("end")}
                 for x in m.get("lines") or [] if isinstance(x, dict)]
        pictures = sorted(self._rel(p) for p in (self.folder / "song" / "map").glob("*.png")) \
            if (self.folder / "song" / "map").is_dir() else []
        return {"exists": True, "source": m.get("source", ""), "bpm": m.get("bpm") or 0,
                "beats": len(m.get("beats") or []), "words": len(words),
                "guesses": sum(1 for w in words if w.get("guess")),
                "sections": [{"name": str(x.get("name") or ""), "start": x.get("start"), "end": x.get("end")}
                             for x in m.get("sections") or [] if isinstance(x, dict)],
                "lines": lines, "pictures": pictures,
                "html": "song/map.html" if (self.folder / "song" / "map.html").is_file() else ""}

    def _delivered(self) -> dict:
        try:
            rec = read_json(self.folder / "out" / "deliver.json", default={})
        except Problem:
            return {}
        if not isinstance(rec, dict) or not rec:
            return {}
        loud = rec.get("loudness") if isinstance(rec.get("loudness"), dict) else {}
        teaser = rec.get("teaser") if isinstance(rec.get("teaser"), dict) else {}
        return {"made": rec.get("made", ""), "frames": rec.get("frames") or {}, "fps": rec.get("fps", ""),
                "lufs": loud.get("integrated_lufs"), "peak": loud.get("true_peak_dbtp"),
                "card": (rec.get("card") or {}).get("file", "") if isinstance(rec.get("card"), dict) else "",
                "fixes": len(rec.get("fixes") or []),
                "teaser": {"from": teaser.get("from"), "to": teaser.get("to")} if teaser else {}}

    def _log_lines(self, n: int = 10) -> list:
        p = self.folder / film.NOTES
        try:
            body = p.read_text(encoding="utf-8")
        except OSError:
            return []
        if "\n## Log\n" not in body:
            return []
        rows = [x[2:] for x in body.split("\n## Log\n", 1)[1].strip().splitlines() if x.startswith("- ")]
        out = []
        for x in rows[-n:]:
            m = re.match(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d)\S*\s+(.*)$", x)
            out.append({"at": m.group(1).replace("T", " ") if m else "", "text": m.group(2) if m else x})
        return list(reversed(out))

    def _kit_sheet_files(self) -> list:
        dirs = []
        order = _module("order")
        if order is not None and hasattr(order, "_kit_sheet_dirs"):
            try:
                dirs = list(order._kit_sheet_dirs())  # noqa: SLF001
            except Exception:  # noqa: BLE001
                dirs = []
        dirs.append(film.SKILL_DIR / "sheets")
        for d in dict.fromkeys(dirs):
            files = sorted(p for p in Path(d).glob("*.jpg") if p.is_file()) if Path(d).is_dir() else []
            if files:
                return files
        return []

    def _look_sheets(self, data: dict) -> list:
        """Her sheets for the film's style and outfit, the same ones a still order attaches (order._her_sheets): the
        builder's sheets for the style, then the outfit's own sheet, each as the film's file when it is there."""
        order = _module("order")
        try:
            b = order._builder() if order is not None and hasattr(order, "_builder") else {}  # noqa: SLF001
        except Exception:  # noqa: BLE001 - no builder data: the look shows her sheets as film.json lists them
            b = {}
        look = data.get("look") if isinstance(data.get("look"), dict) else {}
        styles, looks = b.get("styles") or [], b.get("looks") or []
        style = next((s for s in styles if s.get("id") == look.get("style")), styles[0] if styles else {})
        outfit = next((x for x in looks if x.get("id") == look.get("outfit")), looks[0] if looks else {})
        wanted = list(style.get("sheets") or []) + ([outfit["sheet"]] if isinstance(outfit.get("sheet"), dict) else [])
        her = next((c for c in film._entries(data, "cast") if c["id"] == film.HER), {})  # noqa: SLF001
        files = [f for f in her.get("sheets") or [] if isinstance(f, str) and film._has(self.folder, f)]  # noqa: SLF001
        by_stem = {Path(f).stem.lower(): f for f in files}
        kit = []
        if order is not None and hasattr(order, "_kit_sheet_dirs"):
            try:
                kit = list(order._kit_sheet_dirs())  # noqa: SLF001
            except Exception:  # noqa: BLE001
                kit = []
        out = []
        for w in wanted:
            stem = Path(str(w.get("url") or w.get("file") or "")).stem.lower()
            if not stem:
                continue
            rel = by_stem.get(stem) or next((f"sheets/{stem}{e}" for e in (".jpg", ".png", ".webp")
                                             if (self.folder / "sheets" / f"{stem}{e}").is_file()), "")
            in_kit = not rel and any((Path(d) / f"{stem}{e}").is_file() for d in kit for e in (".jpg", ".png", ".webp"))
            out.append({"name": str(w.get("name") or stem), "stem": stem, "file": rel, "ok": bool(rel),
                        "v": self._ver(rel) if rel else "", "kit": in_kit, "style": str(style.get("name") or "")})
        if not any(x["ok"] or x["kit"] for x in out) and files:  # the still order then attaches her first sheet
            out.append({"name": "her sheet", "stem": Path(files[0]).stem, "file": files[0], "ok": True,
                        "v": self._ver(files[0]), "kit": False, "style": str(style.get("name") or "")})
        return out

    def _finals(self, orders: list, data: dict | None = None) -> dict:
        """Every finished draft take, and how its final would be made (order.final_way), before anything is written:
        {order id: {way, why, keeps, take, ref}}. ref is what order --final-from takes for that take."""
        order = _module("order")
        if not self.features.get("final_from") or order is None:
            return {}
        picked = {}
        for s in film._entries(data or {}, "shots"):  # noqa: SLF001
            picked[film._key(s["id"])] = str(s.get("take") or "")  # noqa: SLF001
        is_draft = getattr(order, "_is_draft", None)
        out = {}
        for o in orders:
            if o.get("stage") not in ("take", "sung", "talk") or o.get("status") != "done":
                continue
            draft = is_draft(o) if callable(is_draft) else \
                str((o.get("fields") or {}).get("quality") or "").lower() == "draft"
            if not draft:
                continue
            takes = [r for r in o.get("results") or [] if isinstance(r, str)
                     and Path(r).suffix.lower() in media.VIDEO_EXT and (self.folder / r).is_file()]
            if not takes:
                continue
            target = str(o.get("target") or o.get("shot") or "")
            take = picked.get(film._key(target)) if picked.get(film._key(target)) in takes else takes[0]  # noqa: SLF001
            try:
                way = order.final_way(self.folder, o, take)
            except Exception:  # noqa: BLE001 - a hint only: the order shows without it
                continue
            kind = str(way.get("way") or "new")
            stem = Path(take).stem
            ref = stem if re.fullmatch(rf"{re.escape(o['id'])}-\d+", stem) else o["id"]
            out[o["id"]] = {"order": o["id"], "stage": o["stage"], "target": target, "way": kind,
                            "why": str(way.get("why") or ""), "take": take, "ref": ref,
                            "keeps": {"draft-to-final": "keeps its motion",
                                      "regenerate": "keeps its performance"}.get(kind, "will be a new take")}
        return out

    def _job_brief(self):
        j = self.job
        if j is None:
            return None
        return {"id": j.id, "name": j.name, "title": j.title, "status": j.status, "command": j.command,
                "waits": j.waits}

    # ---- the next step, as the page offers it

    def next_step(self, data: dict, stages: list, orders: list) -> dict:
        nxt = next((s for s in stages if not s["done"]), None)
        if nxt is None:
            return {"stage": "", "title": "The film is delivered", "detail": "Every stage is done.",
                    "text": "Watch the master, then post it with your own words. The post text draft is in out/post.txt.",
                    "button": "Watch the master", "action": {"kind": "watch", "what": "master"}, "command": ""}
        command = nxt["command"]
        action = _action(command, data)
        if action["kind"] == "make":
            live = [o for o in orders if o.get("status") in ("locked", "sent", "running")]
            if live and all(str(o.get("route")) in PASTE for o in live):
                action = {"kind": "cards", "orders": [o["id"] for o in live]}
            elif live and all(str(o.get("route")) == "agent" and o.get("status") == "sent" for o in live):
                action = {"kind": "agent", "orders": [o["id"] for o in live]}
            elif live and all(o.get("status") in ("sent", "running") for o in live
                              if str(o.get("route")) not in PASTE + ("agent",)) \
                    and any(str(o.get("route")) not in PASTE + ("agent",) for o in live):
                action = {"kind": "collect", "orders": [o["id"] for o in live]}  # out already: collecting sends nothing
            else:  # locked and not sent yet: the page shows the exact requests, then Send now
                action = {"kind": "make", "orders": [o["id"] for o in live
                                                     if str(o.get("route")) not in PASTE + ("agent",)]}
        title, text, button = _next_words(nxt["name"], action, nxt["detail"], data)
        found = list(re.finditer(r"si01\.py\s[^()\n]*", command))
        cli = found[-1].group(0).rstrip(" .,;:") if found else ""
        return {"stage": nxt["name"], "title": title, "detail": nxt["detail"], "text": text, "button": button,
                "action": action, "command": cli, "typed": _typed(cli), "said": command}

    # ---- the yeses

    def approve(self, name: str) -> dict:
        name = str(name or "").strip()
        if not re.match(r"^(story|look|board|picks|cut|orders:[A-Za-z0-9._-]{1,60})$", name):
            raise _Answer(400, "A yes is for the story, the look, the board, the picks, the cut or orders:STAGE.")
        folder = self.need_film()
        data = film.load(folder)
        try:
            digest, files = film._lock_subject(folder, data, name)  # noqa: SLF001 - what the lock will cover
        except Problem as exc:
            raise _Answer(409, _told(str(exc)))
        out = {"name": name, "hash": digest, "files": files, "state": film.lock_state(folder, data, name),
               "command": _typed(f"si01.py lock {name} --film {_shown(str(folder))}")}
        shots = film._entries(data, "shots")  # noqa: SLF001
        if name == "story":
            out.update(title="The story", ask="Is this the story of the film?", yes="Yes, this is the story",
                       story=(folder / "story.md").read_text(encoding="utf-8", errors="replace"))
        elif name == "look":
            out.update(title="The look", ask="Is this how the film looks?", yes="Yes, this is the look",
                       look=data.get("look") or {}, frame=data.get("frame") or {},
                       sheets=self._look_sheets(data),
                       stills=[{"shot": s["id"], "file": s["still"], "v": self._ver(s["still"])} for s in shots
                               if film._has(folder, s.get("still"))],  # noqa: SLF001
                       cast=[{"id": c["id"], "name": c.get("name") or c["id"]}
                             for c in film._entries(data, "cast")])  # noqa: SLF001
        elif name == "board":
            fps = _fps(data)
            view = film._board_view(data)  # noqa: SLF001
            by_id = {str(s["id"]): s for s in shots}
            for row in view:  # each shot's picture beside its words
                s = by_id.get(str(row.get("id")), {})
                take, still = str(s.get("take") or ""), str(s.get("still") or "")
                moving = s.get("kind") in film.TAKE_KINDS or not film._has(folder, still)  # noqa: SLF001
                if film._has(folder, take) and moving:  # noqa: SLF001
                    row["picture"] = {"file": take, "t": round(float(s.get("enter") or 0) / fps + 0.25, 2),
                                      "v": self._ver(take)}
                elif film._has(folder, still):  # noqa: SLF001
                    row["picture"] = {"file": still, "t": 0, "v": self._ver(still)}
            out.update(title="The board", ask="Is this the film, shot by shot?", yes="Yes, this is the board",
                       shots=view)
        elif name == "picks":
            out.update(title="The picks", ask="Are these the stills and takes the film uses?",
                       yes="Yes, these are the picks",
                       shots=[{"id": s["id"], "kind": s.get("kind"), "still": s.get("still") or "",
                               "take": s.get("take") or "", "v": self._ver(s.get("take") or s.get("still"))}
                              for s in shots],
                       video=next((f for f in ("cut/review.mp4", "cut/cut.mp4") if (folder / f).is_file()), ""))
        elif name == "cut":
            video = next((f for f in ("cut/review.mp4", "cut/cut.mp4") if (folder / f).is_file()), "")
            out.update(title="The cut", ask="Is this the cut?", yes="Yes, this is the cut", video=video,
                       v=self._ver(video))
        else:
            batch = name.split(":", 1)[1]
            from . import tools  # noqa: PLC0415
            try:
                reg = tools.load()
            except Exception:  # noqa: BLE001
                reg = {"route_info": {}, "apps": {}}
            rows = []
            for f in files:
                try:
                    o = read_json(folder / f)
                except Problem:
                    continue
                if isinstance(o, dict) and o.get("id"):
                    rows.append(self._order_row(o, data, reg))
            stages_in = list(dict.fromkeys(r["stage"] for r in rows))  # orders:ID names one order, not a stage
            word = STAGE_WORD.get(batch) or (STAGE_WORD.get(stages_in[0], stages_in[0]) if len(stages_in) == 1
                                             else "")
            dry, dry_text = {}, ""
            # what this yes sends: the orders not sent yet; the rest were sent or made already and never go again
            fresh = [r for r in rows if r["status"] in ("draft", "locked")]
            made = [r for r in rows if r not in fresh]
            if fresh:
                try:
                    res = self.call("make", ["make", *[r["id"] for r in fresh], "--dry-run"])
                    dry = {p["order"]: p for p in (res.get("result") or {}).get("previews") or [] if p.get("order")}
                    dry_text = _for_page(res.get("line") or "")
                except Problem as exc:
                    dry_text = f"The dry run could not be made: {_for_page(str(exc))}"
            make = _module("make")
            try:  # make's own rule: an order is sent only while a yes still covers it
                good = make._covered(folder, data)[0] if make is not None else {}  # noqa: SLF001
            except Exception:  # noqa: BLE001 - unknown: the page asks for the yes
                good = {}
            for r in fresh:
                r["covered"] = r["status"] == "locked" and f"orders/{r['id']}.json" in good
            out["covered"] = bool(fresh) and all(r["covered"] for r in fresh)
            paste = [r for r in fresh if r["route"] in PASTE]
            agent = [r for r in fresh if r["route"] == "agent"]
            api = [r for r in fresh if r not in paste and r not in agent]
            many = len(fresh) != 1
            noun = (f"{word} " if word else "") + f"order{'s' if many else ''}"
            new = "new " if made else ""
            if not fresh:
                ask = (f"Nothing new to send: {'these' if len(rows) != 1 else 'this'} " + (f"{word} " if word else "")
                       + f"order{'s are' if len(rows) != 1 else ' is'} sent or made already.")
            elif api:
                ask = f"Send {'these' if many else 'this'} {len(fresh)} {new}{noun}?"
            else:
                ask = f"Run {'these' if many else 'this'} {len(fresh)} {new}{noun}?"
            if api:
                yes = f"Yes, {'these' if many else 'this'} may be sent"
            elif paste:
                yes = f"Yes, {'these cards' if many else 'this card'} may be run"
            else:
                yes = f"Yes, {'these' if many else 'this'} may be run"
            gone = {"done": "is made", "sent": "is out at the provider", "running": "is being made",
                    "failed": "failed"}
            made_said = [f"{r['id']} {gone.get(r['status'], 'is ' + r['status'])} and is not sent again" for r in made]
            title = (f"The {word} order" if word else "The order") + ("s" if len(rows) != 1 else "")
            out.update(title=title, ask=ask, yes=yes,
                       orders=fresh, made=made, made_said=made_said, dry=dry, dry_text=dry_text,
                       held=bool(data.get("held")), send=[r["id"] for r in api],
                       collect=[r["id"] for r in made if r["status"] in ("sent", "running") and r["route"] not in PASTE],
                       cards=[r["id"] for r in paste], agent=[r["id"] for r in agent], wait=WAIT)
        if out["state"] == "stale":
            out["changed"] = "Your earlier yes covered it as it was, and it has changed since."
        elif out["state"] == "locked":
            out["changed"] = "You said yes to this already, and nothing has changed since."
        return out

    def lock(self, name: str, digest: str) -> dict:
        self.need_film()
        with self.guard:
            self._not_busy()
            data = film.load(self.folder)
            current, _ = film._lock_subject(self.folder, data, name)  # noqa: SLF001
            if not digest or not hmac.compare_digest(str(digest), current):
                raise _Answer(409, "It changed while you were looking, so your yes would cover something you have not "
                                   "seen. Look at it again, then say yes.", stale=True)
            return self.call("lock", ["lock", name])

    # ---- the module commands, through the command line's own parser

    def parse(self, argv: list):
        cli = _cli()
        if cli is None:
            raise Problem("si01.py is missing beside the kit's package, so the studio cannot run commands. Get a "
                          "fresh copy of the kit.")
        ap = cli.parser()
        _no_exit(ap)
        film_arg = ["--film", str(self.folder)] if self.folder is not None else []
        args = ap.parse_args([str(a) for a in argv] + film_arg)
        return args

    def call(self, name: str, argv: list) -> dict:
        """Run one command at once and return what it returned."""
        module, func = JOBS.get(name) or {"shot": ("film", "cmd_shot"), "lock": ("film", "cmd_lock"),
                                          "hold": ("film", "cmd_hold"), "pick": ("film", "cmd_pick")}[name]
        mod = _module(module)
        if mod is None:
            raise Problem(f"The {module} part of the kit is not in this copy.")
        return getattr(mod, func)(self.parse(argv))

    def busy(self) -> str:
        j = self.job
        return j.title if j is not None and j.status == "running" else ""

    def start_job(self, name: str, options: dict) -> Job:
        if name not in JOBS:
            raise _Answer(400, f"The studio runs no job called {name!r}.")
        if self.folder is None and name not in START_JOBS:
            raise _Answer(409, "There is no film yet. Start one on this page first.", start=True)
        if self.folder is not None and name == "start":
            raise _Answer(409, "This studio has a film already.")
        argv, title = self.job_argv(name, options if isinstance(options, dict) else {})
        module, func = JOBS[name]
        mod = _module(module)
        if mod is None or not hasattr(mod, func):
            raise _Answer(400, f"The {module} part of the kit is not in this copy.")
        args = self.parse(argv)
        with self.guard:
            if self.busy():
                raise _Answer(409, f"The studio is busy: {self.busy()}. This can start when it is done.", busy=True)
            job = Job(name, argv, title)
            self.job = job
            self.jobs[job.id] = job
            while len(self.jobs) > 12:
                self.jobs.popitem(last=False)
        threading.Thread(target=self._run_job, args=(job, getattr(mod, func), args), daemon=True,
                         name=f"si01-studio-{name}").start()
        return job

    def job_argv(self, name: str, o: dict) -> tuple:
        def ids(value, rx=TARGET_ID) -> list:
            raw = value if isinstance(value, list) else str(value or "").split(",")
            out = [str(x).strip() for x in raw if str(x).strip()]
            bad = [x for x in out if not rx.match(x)]
            if bad:
                raise _Answer(400, f"{bad[0]!r} is not an id the kit uses.")
            return out

        def number(key, lo, hi, cast=float):
            v = o.get(key)
            if v in (None, ""):
                return None
            try:
                v = cast(v)
            except (TypeError, ValueError, OverflowError):  # OverflowError: int() of an endless number
                raise _Answer(400, f"{key} is a number from {lo} to {hi}.")
            if not lo <= v <= hi:
                raise _Answer(400, f"{key} is a number from {lo} to {hi}.")
            return v

        if name == "have":
            argv = ["have"]
            address = str(o.get("comfyui") or "").strip()
            if address:
                if not re.match(r"^https?://[A-Za-z0-9.\-\[\]:]{1,200}(/[A-Za-z0-9._~/-]*)?$", address):
                    raise _Answer(400, "A ComfyUI address is like http://127.0.0.1:8188.")
                argv += ["--comfyui", address]
            return argv, "Checking what this computer has"
        if name == "hear":
            song_path = str(o.get("song_path") or "").strip().strip('"')
            if not song_path:
                got = self.staged.get("song", {}).get("path")
                if not got or not Path(got).is_file():
                    raise _Answer(400, "Bring the song first: choose its file, or give its path on this computer.")
                song_path = got
            else:
                p = Path(song_path).expanduser()
                if not p.is_file() or p.suffix.lower() not in media.AUDIO_EXT + media.VIDEO_EXT:
                    raise _Answer(400, f"There is no song file at {song_path}.")
                song_path = str(p.resolve())
            return ["hear", song_path], "Hearing the words with faster-whisper"
        if name == "start":
            argv = [str(a) for a in o.get("argv") or []]
            if len(argv) < 6 or argv[0] != "start" or argv[2] != "--song" or argv[4] != "--dir" or \
                    (len(argv) > 6 and (len(argv) != 8 or argv[6] != "--lyrics")):
                raise _Answer(400, "Start the film from the start page.")
            title = argv[1]
            if title.startswith("-"):  # after --, a title such as "-x" or "--help" is the title, not an option
                argv = argv[:1] + argv[2:] + ["--", title]
            return argv, f"Making the film folder for \"{title}\""
        if name == "make":
            orders = ids(o.get("orders"), ORDER_ID)
            argv = ["make", *orders]
            dry = bool(o.get("dry_run"))
            if dry:
                argv.append("--dry-run")
            wait = number("wait", 0, 3600)
            if wait and not dry:
                argv += ["--wait", f"{wait:g}"]
            what = f" ({_and(orders)})" if orders else ""
            if dry:
                return argv, "A dry run: what would be sent" + what
            if o.get("collect"):  # orders out already: make asks about them, and sends only what is not out yet
                return argv, f"Collecting {_and(orders)}" if orders else "Collecting what came back"
            return argv, (f"Sending {_and(orders)}, then waiting" if wait and orders else
                          "Sending, then waiting" if wait else "Sending and collecting" + what)
        if name == "order":
            from . import order as order_mod  # noqa: PLC0415
            stage = str(o.get("stage") or "").strip().lower()
            if stage not in order_mod.PREFIX:
                raise _Answer(400, f"Orders are for one of: {', '.join(order_mod.PREFIX)}.")
            argv = ["order", stage]
            shots = ids(o.get("shots"))
            if shots:
                argv += ["--shots", ",".join(shots)]
            for key in ("tool", "route"):
                v = str(o.get(key) or "").strip()
                if v:
                    if not re.match(r"^[a-z0-9][a-z0-9._-]{0,60}$", v):
                        raise _Answer(400, f"{v!r} is not a {key} the kit knows.")
                    argv += [f"--{key}", v]
            count = number("count", 1, 12, int)
            if count:
                argv += ["--count", str(count)]
            quality = str(o.get("quality") or "").strip().lower()
            if quality:
                if quality not in ("draft", "final"):
                    raise _Answer(400, "The quality is draft or final.")
                argv += ["--quality", quality]
            size = str(o.get("size") or "").strip().lower()
            if size:
                if not self.features.get("size"):
                    raise _Answer(400, "This copy of the kit orders every picture at its tool's usual size.")
                if size != "large" and not re.match(r"^\d{3,5}x\d{3,5}$", size):
                    raise _Answer(400, "The size is large, or WIDTHxHEIGHT such as 3840x2160.")
                argv += ["--size", size]
            final = str(o.get("final_from") or "").strip()
            if final:
                if not self.features.get("final_from"):
                    raise _Answer(400, "This copy of the kit makes no final from a draft: order the final as a new take.")
                ids([final], ORDER_ID)
                argv += ["--final-from", final]
            if o.get("design"):
                argv.append("--design")
            return argv, f"Writing the {STAGE_WORD.get(stage, stage)} orders"
        if name == "plan":
            argv = ["plan"]
            n = number("shots", 1, 2000, int)
            if n:
                argv += ["--shots", str(n)]
            kind = str(o.get("kind") or "").strip().lower()
            if kind:
                if kind not in ("still", "shot"):
                    raise _Answer(400, "Every slot is a still or a moving shot.")
                argv += ["--kind", kind]
            if o.get("replace"):
                argv.append("--replace")
            return argv, "Making the board's slots"
        if name == "map":
            argv = ["map"]
            manual = str(o.get("manual") or "").strip()
            if manual:
                self.rel_path(manual)
                argv += ["--from", "manual", "--file", manual]
            if o.get("pictures") and self.features.get("map_pictures"):
                argv.append("--pictures")
            return argv, "Bringing in the word times" if manual else "Making the song map"
        if name == "stems":
            return ["stems"], "Splitting the vocal from the song"
        if name == "slice":
            shot = ids(o.get("shot"))
            if len(shot) != 1:
                raise _Answer(400, "Name one shot to cut its slice.")
            argv = ["slice", shot[0]]
            src = str(o.get("from") or "").strip()
            if src:
                self.rel_path(src)
                argv += ["--from", src]
            return argv, f"Cutting the slice for {shot[0]}"
        if name == "cut":
            argv = ["cut"] + (["--board"] if o.get("board") else []) + (["--review"] if o.get("review", True) else [])
            return argv, "Making the board on the song" if o.get("board") else "Making the cut"
        if name == "words":
            argv = ["words"]
            style = str(o.get("style") or "").strip().lower()
            if style:
                if not re.match(r"^[a-z0-9-]{1,30}$", style):
                    raise _Answer(400, "That is not a words style.")
                argv += ["--style", style]
            return argv, "Drawing the words"
        if name == "deliver":
            argv = ["deliver"]
            if o.get("vertical"):
                argv.append("--vertical")
            teaser = str(o.get("teaser") or "").strip().lower()
            if teaser:
                if teaser == "auto" and not self.features.get("teaser_auto"):
                    raise _Answer(400, "This copy of the kit picks no teaser by itself: give it as A-B seconds.")
                if teaser != "auto" and not re.match(r"^\d+(\.\d+)?-\d+(\.\d+)?$", teaser):
                    raise _Answer(400, "A teaser is from A to B seconds, such as 60-75.")
                argv += ["--teaser", teaser]
            text = " ".join(str(o.get("card_text") or "").split())
            if text:
                if not self.features.get("card_text"):
                    raise _Answer(400, "This copy of the kit makes no end card from text.")
                if len(text) > 120:
                    raise _Answer(400, "Keep the end card's text short: 120 letters at most.")
                argv += ["--card-text", text]
            card = str(o.get("card") or "").strip()
            if card:
                if card.lower() != "none":
                    self.rel_path(card)
                argv += ["--card", card]
            poster = str(o.get("poster") or "").strip().lower()
            if poster:
                if not self.features.get("poster"):
                    raise _Answer(400, "This copy of the kit makes no poster.")
                if poster != "auto" and not re.match(r"^\d+(\.\d+)?$", poster):
                    raise _Answer(400, "The poster is a second of the master, or auto.")
                argv += ["--poster", poster]
            return argv, "Delivering the film"
        if name == "board":
            if not self.features.get("board"):
                raise _Answer(400, "This copy of the kit has no board sheet yet.")
            return ["board"], "Making the board sheet"
        if name == "check":
            rel = str(o.get("file") or "").strip()
            self.rel_path(rel)
            argv = ["check", rel]
            shot = str(o.get("shot") or "").strip()
            if shot:
                ids([shot])
                argv += ["--shot", shot]
            return argv, f"Checking {Path(rel).name}"
        raise _Answer(400, f"The studio runs no job called {name!r}.")

    def _run_job(self, job: Job, func, args) -> None:
        _local.job = job
        watcher = threading.Thread(target=self._watch, args=(job,), daemon=True, name="si01-studio-watch")
        watcher.start()
        try:
            job.say(f"{job.title}.", "start")
            res = func(args)
            job.result = dict(res) if isinstance(res, dict) else {}
            line = _told(job.result.get("line") or "")
            if job.stop_event.is_set():  # the person's Stop, which make took as a hold
                line = line.replace("Hold went on during this make, so it stopped at once. Nothing more was sent.",
                                    "You stopped the wait, so make stopped at once and sent nothing more. What is "
                                    "out at the provider is still being made: Collect asks for it again.")
            job.result["line"] = line
            for text in line.splitlines():
                job.say(text, "result")
            if job.result.get("command"):
                job.say(job.result["command"], "next")
            self._after_success(job)
            job.status = "done"
        except Problem as exc:
            msg = _told(str(exc))
            job.say(msg, "problem")
            job.result = {"line": msg, "command": ""}
            job.status = "failed"
        except Exception as exc:  # noqa: BLE001 - a bug in the kit: plain words on the page, the details here
            _local.job = None
            _terminal().write(f"si01 studio: {job.title} stopped on an error:\n" + traceback.format_exc())
            msg = (f"{job.title} stopped on an error inside the kit ({type(exc).__name__}: {exc}). The terminal that "
                   "runs the studio shows the details.")
            job.say(msg, "problem")
            job.result = {"line": msg, "command": ""}
            job.status = "failed"
        finally:
            _local.job = None
            job.ended = time.time()
            self._after_job()

    def _after_success(self, job: Job) -> None:
        """What a finished job leaves for the page: the film start made, the posters deliver named next."""
        res = job.result.get("result") if isinstance(job.result.get("result"), dict) else {}
        if job.name == "start" and res.get("folder") and (Path(str(res["folder"])) / film.FILE).is_file():
            self.open_film(res["folder"])
        elif job.name == "deliver" and self.folder is not None:
            poster = res.get("poster") if isinstance(res.get("poster"), dict) else {}
            p = self.folder / "out" / "poster.jpg"
            if poster and p.is_file():
                others = [{"second": float(o["second"]), "shot": str(o.get("shot") or "")}
                          for o in poster.get("others") or [] if isinstance(o, dict)
                          and isinstance(o.get("second"), (int, float))]
                self.poster_others = {"mtime": p.stat().st_mtime_ns, "others": others[:6]}

    def _after_job(self) -> None:
        wanted, self.hold_wanted = self.hold_wanted, None
        if wanted is None or self.folder is None:
            return
        try:
            data = film.load(self.folder)
            if bool(data.get("held")) != wanted:  # a job wrote film.json over the hold asked for while it ran
                self.call("hold", ["hold"] if wanted else ["hold", "--off"])
        except Problem:
            pass

    def _order_marks(self) -> dict:
        out = {}
        for o in self._orders():
            out[o["id"]] = (str(o.get("status") or "draft"), tuple(str(r) for r in o.get("results") or []),
                            tuple(str(r.get("status") or "") for r in o.get("requests") or [] if isinstance(r, dict)))
        return out

    def _file_marks(self) -> dict:
        out = {}
        for rel in WATCHED:
            try:
                st = (self.folder / rel).stat()
                out[rel] = (st.st_mtime_ns, st.st_size)
            except OSError:
                out[rel] = None
        return out

    def _watch(self, job: Job) -> None:
        """Lines for what lands in the film folder while a job runs: an order sent, a file saved, an output made."""
        if self.folder is None:  # the start page's jobs: no film folder to watch
            return
        orders = self._order_marks() if job.name == "make" else {}
        files = self._file_marks()
        words = {"sent": "is out at the provider", "running": "is being made", "done": "is done",
                 "failed": "failed", "locked": "waits to be sent", "draft": "waits for your yes",
                 "unknown": "may have reached the provider without an answer"}
        while job.status == "running":
            time.sleep(0.7)
            try:
                if job.name == "make":
                    now_orders = self._order_marks()
                    for oid, mark in now_orders.items():
                        old = orders.get(oid)
                        if old is None or old == mark:
                            continue
                        new_files = [r for r in mark[1] if r not in old[1]]
                        if new_files:
                            job.say(f"{oid}: saved {_and(new_files)}.")
                        if mark[0] != old[0]:
                            job.say(f"{oid} {words.get(mark[0], 'is ' + mark[0])}.")
                    orders = now_orders
                marks = self._file_marks()
                for rel, mark in marks.items():
                    if mark and mark != files.get(rel):
                        job.say(f"{rel} is ready ({_size(mark[1])}).")
                files = marks
            except Exception:  # noqa: BLE001 - the watcher only reports; it never stops a job
                continue

    # ---- the person's changes

    def edit_shot(self, sid: str, fields: dict) -> dict:
        self.need_film()
        if not TARGET_ID.match(str(sid or "")):  # "-h" would be read as an option of the shot command
            raise _Answer(400, "That is not an id the kit uses.")
        if not isinstance(fields, dict) or not fields:
            raise _Answer(400, "Say which fields to set.")
        pairs = []
        for k, v in fields.items():
            k = str(k)
            if k not in film.SHOT_FIELDS:
                raise _Answer(400, f"A shot has no field {k!r} here. The fields: {', '.join(film.SHOT_FIELDS)}.")
            if isinstance(v, bool):
                v = "true" if v else "false"
            elif isinstance(v, (list, tuple)):
                v = ",".join(str(x) for x in v)
            elif isinstance(v, float):
                v = f"{v:.3f}".rstrip("0").rstrip(".")
            elif v is None:
                v = ""
            v = str(v)
            if len(v) > 4000:
                raise _Answer(400, f"The {k} is too long: keep it under 4000 letters.")
            pairs.append(f"{k}={v}")
        with self.guard:
            self._not_busy()
            return self.call("shot", ["shot", sid, *pairs])

    def pick(self, ident: str, rel: str, frame=None, crop: str = "") -> dict:
        if not TARGET_ID.match(str(ident or "")):
            raise _Answer(400, "That is not an id the kit uses.")
        self.rel_path(rel)
        argv = ["pick", ident, rel]
        if frame not in (None, ""):
            if not self.features.get("pick_frame"):
                raise _Answer(400, "This copy of the kit takes no frame of a take as a still.")
            try:
                n = int(frame)
            except (TypeError, ValueError, OverflowError):
                raise _Answer(400, "A frame is a whole number: 0 is the take's first frame and -1 its last.")
            if n < -100000 or n > 1000000:
                raise _Answer(400, "That frame is far past the end of any take.")
            argv += [f"--frame={n}"]  # =: a negative number is the option's value, not another option
        if crop:
            if not self.features.get("pick_crop"):
                raise _Answer(400, "This copy of the kit crops no still.")
            if not re.match(r"^\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*$", str(crop)):
                raise _Answer(400, "A crop is x,y,w,h.")
            argv += ["--crop", str(crop).replace(" ", "")]
        with self.guard:
            self._not_busy()
            return self.call("pick", argv)

    def hold(self, on: bool) -> dict:
        self.need_film()
        with self.guard:
            if self.busy():
                self.hold_wanted = bool(on)
            return self.call("hold", ["hold"] if on else ["hold", "--off"])

    def save_text(self, which: str, text, base, force: bool = False) -> dict:
        self.need_film()
        if which == "story":
            rel, what = "story.md", "story"
        elif which == "post":
            rel, what = "out/post.txt", "post text"
            if not (self.folder / rel).is_file():
                raise _Answer(404, "There is no post text yet: deliver writes its draft.")
        else:
            data = film.load(self.folder)
            rel, what = str((data.get("song") or {}).get("lyrics") or "song/lyrics.txt"), "lyric sheet"
        path = self.rel_path(rel, must_exist=False)
        text = str(text if text is not None else "").replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > TEXT_LIMIT:
            raise _Answer(413, f"The {what} is too long to save here: keep it under {TEXT_LIMIT} letters.")
        if text and not text.endswith("\n"):
            text += "\n"
        with self.guard:
            self._not_busy()
            data = film.load(self.folder)
            before = film.lock_state(self.folder, data, "story") if which == "story" else ""
            cur = path.read_bytes() if path.is_file() else b""
            if not force and base is not None and str(base) != _sha(cur):
                raise _Answer(409, f"{rel} changed since you opened it (your agent may have written it). Your text "
                                   "is still in the box: keep it, or load the new one.", changed=True,
                              text=cur.decode("utf-8", "replace"), sha=_sha(cur))
            raw = text.encode("utf-8")
            if raw == cur:
                return done({"sha": _sha(cur), "file": rel}, f"{rel} already says that, so nothing changed.")
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
            tmp.write_bytes(raw)
            try:
                _replace(tmp, path)
            finally:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
            film.log(self.folder, f"Saved {rel} from the studio ({len(text.split())} words).")
            line = f"Saved {rel}."
            if which == "story" and before == "locked":
                line += " Your yes covered the story as it was, so say yes again when it is ready."
            if which == "lyrics":
                line += " The song map takes its words from it: make the map again so the words follow."
            if which == "post":
                line += " Deliver keeps a post text you edited and never writes over it."
            return done({"sha": _sha(raw), "file": rel}, line)

    def bring_sheets(self) -> dict:
        self.need_film()
        files = self._kit_sheet_files()
        if not files:
            raise _Answer(404, "This copy of the kit has no sheets of hers to bring in.")
        with self.guard:
            self._not_busy()
            said = []
            for f in files:
                res = film.cmd_pick(self.parse(["pick", film.HER, str(f)]))
                said.append(res.get("line", ""))
            return done({"sheets": len(files)}, f"Brought {len(files)} of her sheets into the film's sheets/ folder.",
                        film.next_command(self.folder))

    def _not_busy(self) -> None:
        if self.busy():
            raise _Answer(409, f"The studio is busy: {self.busy()}. Changes wait until it is done.", busy=True)

    def tool_choices(self, stage: str) -> dict:
        """The tools this person can make a stage with, best first (tools.choices), one row per tool: order --tool."""
        self.need_film()
        from . import order as order_mod, tools  # noqa: PLC0415
        stage = str(stage or "").strip().lower()
        if stage not in order_mod.PREFIX:
            raise _Answer(400, f"Orders are for one of: {', '.join(order_mod.PREFIX)}.")
        try:
            rows = tools.choices(stage)
            info = tools.load().get("route_info") or {}
        except Exception:  # noqa: BLE001 - no registry: the order dialog offers the kit's own choice only
            rows, info = [], {}
        out, seen = [], set()
        for c in rows:
            if c.get("tool") in seen:
                continue
            seen.add(c.get("tool"))
            route = str(c.get("route") or "")
            app = c.get("app") if isinstance(c.get("app"), dict) else {}
            how = (f"paste card in {app.get('name')}" if route in PASTE and app.get("name") else
                   "paste card" if route in PASTE else "your agent" if route == "agent" else
                   str((info.get(route) or {}).get("name") or route))
            out.append({"tool": str(c.get("tool")), "name": str(c.get("name") or c.get("tool")), "how": how})
        return {"stage": stage, "tools": out[:12]}

    def stop_job(self, jid: str) -> dict:
        job = self.jobs.get(str(jid or "")) or self.job
        if job is None or job.status != "running":
            raise _Answer(409, "Nothing is running to stop.")
        if not job.stop():
            raise _Answer(409, f"{job.title} cannot stop halfway: it ends by itself in a moment.")
        return done({"job": job.id}, "Stopping the wait.")

    # ---- part of a picture, or one frame of a take, as a shot's still

    def pictures(self) -> dict:
        """The film's pictures and takes a still can be cut from: stills/, sheets/ and takes/, newest first."""
        folder = self.need_film()
        out = {}
        for sub, exts in (("stills", media.IMAGE_EXT), ("sheets", media.IMAGE_EXT), ("takes", media.VIDEO_EXT)):
            rows = []
            d = folder / sub
            if d.is_dir():
                for p in d.iterdir():
                    if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in exts \
                            and not p.stem.endswith(("-strip", "-mouth")):
                        try:
                            st = p.stat()
                        except OSError:
                            continue
                        rows.append((st.st_mtime, {"file": f"{sub}/{p.name}", "v": f"{st.st_mtime_ns:x}-{st.st_size:x}",
                                                   "kind": "video" if sub == "takes" else "picture"}))
            out[sub] = [r for _, r in sorted(rows, key=lambda x: -x[0])][:400]
        return out

    def picture(self, rel: str) -> dict:
        """A picture's or a take's size, and a take's length and frames at the film's fps, for the crop page."""
        path = self.rel_path(rel)
        ext = path.suffix.lower()
        if ext not in media.IMAGE_EXT + media.VIDEO_EXT:
            raise _Answer(404, "That file has no picture.")
        inf = self._info(path)
        w, h = int(inf.get("width") or 0), int(inf.get("height") or 0)
        if not (w and h):
            raise _Answer(415, "ffprobe reads no picture in that file.")
        data = film.load(self.folder)
        frame = data.get("frame") if isinstance(data.get("frame"), dict) else {}
        fps = _fps({"frame": frame})
        out = {"file": rel, "width": w, "height": h, "kind": "video" if ext in media.VIDEO_EXT else "picture",
               "v": self._ver(rel), "soft": float(getattr(film, "SOFT", 1.5)),
               "frame": {"width": int(frame.get("width") or 1920), "height": int(frame.get("height") or 1080),
                         "fps": fps}}
        if ext in media.VIDEO_EXT:
            seconds = float(inf.get("vduration") or inf.get("duration") or 0.0)
            out.update(seconds=round(seconds, 3), frames=max(1, int(seconds * fps + 1e-6)))
        return out

    # ---- the sung words and their times (song/words.txt), fixed by ear on the page

    def _words_path(self, data: dict) -> Path:
        rel = str((data.get("song") or {}).get("map") or "song/map.json")
        return (self.folder / rel).with_name("words.txt")

    def words_view(self) -> dict:
        """song/words.txt as the page edits it: every sung line with its words, each word's time, the guesses (a ? on
        its row) and the words that start where the vocal stem is silent, with each line's picture of the map."""
        folder = self.need_film()
        from . import song  # noqa: PLC0415
        data = film.load(folder)
        path = self._words_path(data)
        rel = film.rel(folder, path)
        if not path.is_file():
            return {"exists": False, "file": rel, "lines": [], "sha": ""}
        raw = path.read_bytes()
        text = raw.decode("utf-8", "replace")
        smap = self._map_data(data)
        map_lines = [str(x.get("text") or "") for x in smap.get("lines") or [] if isinstance(x, dict)]
        pics = {}
        pic_dir = path.with_name("map")
        if pic_dir.is_dir():
            for p in pic_dir.glob("*.png"):
                if re.fullmatch(r"\d{2,4}", p.stem):
                    pics[int(p.stem) - 1] = film.rel(folder, p)
        groups, header, last_row, last_comment, matched = [], "", -1, -1, -1
        for i, line in enumerate(text.split("\n")):  # rows counted as save_words counts them
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                body = s.lstrip("#").strip()
                if body and not body.startswith("[") and not s.startswith("#  ") and not body.startswith(_NOT_A_LINE):
                    header, last_comment = body, i
                continue
            parts = s.split()
            guess = len(parts) >= 3 and parts[-1] == "?"
            if guess:
                parts = parts[:-1]
            if len(parts) < 2:
                continue
            start = song.parse_clock(parts[0].split("-", 1)[0] if "-" in parts[0][1:] else parts[0])
            if start is None:
                continue
            if not groups or last_comment > last_row:
                li = next((k for k in range(matched + 1, len(map_lines)) if map_lines[k] == header), -1)
                matched = li if li >= 0 else matched
                groups.append({"text": header or "Words", "line": li, "picture": pics.get(li, "") if li >= 0 else "",
                               "words": []})
            groups[-1]["words"].append({"row": i, "w": " ".join(parts[1:]), "start": round(start, 3), "guess": guess})
            last_row = i
        quiet = self._quiet_rows(data, path, [w for g in groups for w in g["words"]])
        for g in groups:
            for w in g["words"]:
                w["quiet"] = w["row"] in quiet
        stem = song.stem_file(folder, "vocals") if hasattr(song, "stem_file") else None
        return {"exists": True, "file": rel, "sha": _sha(raw), "lines": groups,
                "guesses": sum(1 for g in groups for w in g["words"] if w["guess"]),
                "quiet": len(quiet), "stem": film.rel(folder, stem) if stem else "",
                "song": {"file": str((data.get("song") or {}).get("file") or "song/song.wav"),
                         "duration": float((data.get("song") or {}).get("duration") or 0)},
                "html": film.rel(folder, path.with_name("map.html")) if path.with_name("map.html").is_file() else "",
                "pictures_feature": bool(self.features.get("map_pictures"))}

    def _quiet_rows(self, data: dict, path: Path, words: list) -> set:
        """The rows of words that start where the vocal stem is silent (song's own rule), kept while the stem and the
        word list are unchanged. None of them without a vocal stem: a full mix never rests."""
        from . import song  # noqa: PLC0415
        try:
            stem = song.stem_file(self.folder, "vocals")
        except Exception:  # noqa: BLE001
            stem = None
        needs = ("_quiet_starts", "_loudness", "PIC_RATE")
        if stem is None or not words or not all(hasattr(song, n) for n in needs):
            return set()
        try:
            a, b = stem.stat(), path.stat()
        except OSError:
            return set()
        key = f"{stem}:{a.st_mtime_ns}:{a.st_size}:{b.st_mtime_ns}:{b.st_size}"
        if self._quiet[0] == key:
            return self._quiet[1]
        rows = sorted(words, key=lambda w: w["start"])
        probe = []
        for k, w in enumerate(rows):
            nxt = rows[k + 1]["start"] if k + 1 < len(rows) else w["start"] + 0.6
            probe.append({"row": w["row"], "start": w["start"], "end": max(w["start"] + 0.12, nxt)})
        try:
            levels = song._loudness(media.pcm(stem, rate=song.PIC_RATE), song.PIC_RATE)  # noqa: SLF001
            quiet = {w["row"] for w in song._quiet_starts(levels, probe)}  # noqa: SLF001
        except Exception:  # noqa: BLE001 - the marks are a help; the times still show without them
            quiet = set()
        self._quiet = (key, quiet)
        return quiet

    def save_words(self, base, times: dict, force: bool = False) -> Job:
        """New times for words in song/words.txt, written over only the rows given (a time set by ear is no longer a
        guess), then the map brought in again from it: map --from manual --file song/words.txt (--pictures)."""
        folder = self.need_film()
        from . import song  # noqa: PLC0415
        if not isinstance(times, dict) or not times:
            raise _Answer(400, "No time was changed.")
        data = film.load(folder)
        path = self._words_path(data)
        duration = float((data.get("song") or {}).get("duration") or 0) or 1e9
        new = {}
        for k, v in times.items():
            try:
                row = int(k)
                t = float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else song.parse_clock(str(v))
            except (TypeError, ValueError):
                t = None
                row = -1
            if t is None or row < 0 or not 0 <= t <= duration + 0.5:
                raise _Answer(400, f"{v!r} is not a time in the song: write it as m:ss.mmm, such as 0:12.340.")
            new[row] = t
        with self.guard:
            self._not_busy()
            if not path.is_file():
                raise _Answer(404, "There is no song/words.txt yet: make the song map first.")
            raw = path.read_bytes()
            if not force and base is not None and str(base) != _sha(raw):
                raise _Answer(409, f"{film.rel(folder, path)} changed since you opened it (the map was made again, or "
                                   "your agent wrote it). Your times are still on the page: load the new list, or save "
                                   "yours over it.", changed=True)
            lines = raw.decode("utf-8", "replace").split("\n")
            for row, t in new.items():
                if row >= len(lines):
                    raise _Answer(400, "That word is not in song/words.txt any more: load the list again.")
                s = lines[row].strip()
                parts = s.split()
                if not s or s.startswith("#") or len(parts) < 2 or song.parse_clock(parts[0].split("-")[0]) is None:
                    raise _Answer(400, "That row of song/words.txt is not a word with its time: load the list again.")
                if parts[-1] == "?" and len(parts) >= 3:
                    parts = parts[:-1]  # set by ear: no longer a guess
                lines[row] = f"{song.clock(t)}  {' '.join(parts[1:])}"
            out = "\n".join(lines).encode("utf-8")
            tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
            tmp.write_bytes(out)
            try:
                _replace(tmp, path)
            finally:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
            film.log(folder, f"Set {len(new)} word time{'s' if len(new) != 1 else ''} in "
                             f"{film.rel(folder, path)} from the studio.")
        return self.start_job("map", {"manual": film.rel(folder, path), "pictures": True})

    # ---- uploads into drop/

    def upload(self, oid: str, length: int, stream) -> dict:
        """A paste card's file, saved into drop/ under the card's own name: ID.EXT, then ID-2.EXT and so on. The
        size is checked first, then what the file really is from its first bytes and from ffprobe."""
        if not ORDER_ID.match(str(oid or "")):
            raise _Answer(400, "That is not an order id.")
        path = self.need_film() / "orders" / f"{oid}.json"
        if not path.is_file():
            raise _Answer(404, f"There is no order {oid} in this film.")
        order = read_json(path)
        if not isinstance(order, dict) or order.get("id") != oid:
            raise _Answer(404, f"There is no order {oid} in this film.")
        route = str(order.get("route") or "")
        if route not in PASTE + ("agent",):
            raise _Answer(400, f"{oid} goes through {route}: make sends it and saves what comes back, so it takes no "
                               "upload.")
        status = str(order.get("status") or "draft")
        if status == "draft":
            raise _Answer(409, f"{oid} is waiting for your yes. Say yes to it first (it shows what you are approving), "
                               "then run the card and save the file here.", needs_yes=True)
        if status == "failed":
            raise _Answer(409, f"{oid} ended failed. Write a new attempt (si01.py order {order.get('stage', 'STAGE')} "
                               f"--shots {order.get('target') or order.get('shot') or 'ID'}) and use its card.")
        kind = cards.kind_of(order)
        limit = LIMIT[kind]
        if length <= 0:
            raise _Answer(411, "The upload has no length. Choose the file again.")
        if length > limit:
            raise _Answer(413, f"That file is {_size(length)}, and a {cards.noun(order)} here is {_size(limit)} at most.")
        drop = self.folder / "drop"
        drop.mkdir(parents=True, exist_ok=True)
        tmp = drop / f".upload-{secrets.token_hex(8)}.part"
        got = 0
        head = b""
        try:
            with open(tmp, "wb") as fh:
                while got < length:
                    chunk = stream.read(min(1 << 20, length - got))
                    if not chunk:
                        break
                    if not head:
                        head = chunk[:64]
                    elif len(head) < 64:
                        head = (head + chunk)[:64]
                    fh.write(chunk)
                    got += len(chunk)
                fh.flush()
                os.fsync(fh.fileno())
            if got != length:
                raise _Answer(400, "The upload stopped before the whole file arrived. Choose the file again.")
            ext = _sniff(head, kind)
            if not ext:
                raise _Answer(415, f"That file is not a {cards.noun(order) if kind != 'sound' else 'sound file'} "
                                   f"({', '.join(KIND_EXT[kind])}), and {oid} makes a {kind}.")
            inf = self._probe(tmp)
            if kind == "sound" and not inf.get("has_audio"):
                raise _Answer(415, "That file holds no sound that ffprobe can read.")
            if kind in ("picture", "video") and not inf.get("has_video"):
                raise _Answer(415, f"That file holds no {'picture' if kind == 'picture' else 'video'} that ffprobe "
                                   "can read.")
            if kind == "video" and float(inf.get("duration") or 0) <= 0:
                raise _Answer(415, "That video has no length that ffprobe can read.")
            with self.guard:
                taken = {p.stem.lower() for p in drop.iterdir() if p.is_file() and not p.name.startswith(".")}
                name, n = f"{oid}{ext}", 1
                while Path(name).stem.lower() in taken:
                    n += 1
                    name = f"{oid}-{n}{ext}"
                dest = drop / name
                _replace(tmp, dest)  # make logs the file when it files it
            return done({"order": oid, "file": f"drop/{name}", "bytes": got, "kind": kind},
                        f"Saved drop/{name} ({_size(got)}). make files it beside the others.",
                        f"si01.py make {oid} --film {_shown(str(self.folder))}")
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass

    def _probe(self, path: Path) -> dict:
        try:
            return media.info(path)
        except Problem as exc:
            raise _Answer(415, f"ffprobe cannot read that file ({exc}).")

    # ---- small pictures of stills and takes

    def thumb(self, rel: str, t: float, w: int) -> bytes:
        path = self.rel_path(rel)
        ext = path.suffix.lower()
        if ext not in media.IMAGE_EXT + media.VIDEO_EXT:
            raise _Answer(404, "That file has no picture.")
        w = max(64, min(1280, int(round(w / 32.0)) * 32))
        t = round(max(0.0, float(t)), 2) if ext in media.VIDEO_EXT else 0.0
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size, t, w)
        with self._thumb_lock:
            hit = self._thumbs.get(key)
            if hit is not None:
                self._thumbs.move_to_end(key)
                return hit
        with self._thumb_gate:
            data = self._make_thumb(path, ext, t, w, cut.clear_black(self._info(path)))
        with self._thumb_lock:
            self._thumbs[key] = data
            while len(self._thumbs) > THUMBS:
                self._thumbs.popitem(last=False)
        return data

    @staticmethod
    def _make_thumb(path: Path, ext: str, t: float, w: int, black: list) -> bytes:
        """A small JPEG of a picture, or of a video at t. black: the filter that draws see-through parts as the cut
        does (cut.clear_black)."""
        base = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin"]
        vf = ",".join(list(black) + [f"scale='min({w},iw)':-2:flags=bicubic", "format=yuvj420p"])
        tail = ["-frames:v", "1", "-vf", vf, "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "pipe:1"]
        tries = ([["-ss", f"{t:.3f}", "-i", str(path)], ["-sseof", "-0.25", "-i", str(path)], ["-i", str(path)]]
                 if ext in media.VIDEO_EXT else [["-i", str(path)]])
        for args in tries:
            try:
                res = media.run(base + args + tail, timeout=30, what=f"a small picture of {path.name}")
            except Problem:
                continue
            if res.stdout and res.stdout[:2] == b"\xff\xd8":
                return res.stdout
        raise _Answer(404, "No picture could be read from that file.")


# ------------------------------------------------------------------ what a file really is

def _sniff(head: bytes, kind: str) -> str:
    """The ending a file's first bytes say it has, among those its kind takes, or "" when they say none of them."""
    ext = ""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = ".png"
    elif head.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
    elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        ext = ".webp"
    elif head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        ext = ".wav"
    elif head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand == b"qt  ":
            ext = ".mov"
        elif brand in (b"M4A ", b"M4B ", b"M4P "):
            ext = ".m4a"
        else:
            ext = ".m4a" if kind == "sound" else ".mp4"
    elif head.startswith(b"\x1a\x45\xdf\xa3"):
        ext = ".webm" if b"webm" in head else ".mkv"
    elif head.startswith(b"fLaC"):
        ext = ".flac"
    elif head.startswith(b"OggS"):
        ext = ".opus" if b"OpusHead" in head else ".ogg"
    elif head.startswith(b"ID3"):
        ext = ".mp3"
    elif len(head) > 1 and head[0] == 0xFF and (head[1] & 0xF6) == 0xF0:
        ext = ".aac"
    elif len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        ext = ".mp3"
    return ext if ext in KIND_EXT.get(kind, ()) else ""


# ------------------------------------------------------------------ the next step in words

def _fps(data: dict) -> float:
    """The film's fps for a view of the page: 24, 29.97 or a fraction such as "30000/1001", as the cut reads it;
    24 when film.json holds something else, so the page still draws (the commands say what to fix)."""
    try:
        return film.frame_rate(data)
    except Problem:
        return 24.0


def _action(text: str, data: dict) -> dict:
    """What the page can do for where's next command: a kind and what it needs."""
    t = str(text or "").strip()
    if "save the lyric sheet" in t.lower():  # "Install faster-whisper ... Or save the lyric sheet ... as FILE"
        return {"kind": "lyrics"}
    if t.startswith("Write story.md"):
        return {"kind": "story"}
    if t.startswith("Write the scene of"):
        head = t.split("(", 1)[0]
        return {"kind": "scenes", "shots": re.findall(r"\b[sS]\d{1,4}\b", head)}
    if t.startswith("Write every shot"):
        return {"kind": "board"}
    found = list(re.finditer(r"si01\.py\s+([a-z]+)\b([^()\n]*)", t))
    if not found:
        return {"kind": "text"}
    m = found[-1]  # in a sentence, the command to run comes last ("..., then: si01.py lock look")
    name, rest = m.group(1), m.group(2)
    words = rest.split()
    first = words[0] if words and not words[0].startswith("-") else ""
    shots = re.search(r"--shots\s+(\S+)", rest)
    if name == "lock":
        return {"kind": "yes", "name": first}
    if name == "order":
        return {"kind": "order", "stage": first, "shots": shots.group(1).split(",") if shots else []}
    if name == "make":
        return {"kind": "make"}
    if name == "pick":
        target = "voice" if first == "voice" else ""
        for kind, key in (("shot", "shots"), ("cast", "cast"), ("place", "places"), ("line", "lines"),
                          ("cue", "cues")):
            if any(str(x.get("id")) == first for x in film._entries(data, key)):  # noqa: SLF001
                target = kind
                break
        return {"kind": "pick", "id": first, "target": target}
    if name == "plan":
        return {"kind": "plan"}
    if name == "cut":
        return {"kind": "cut", "board": "--board" in rest, "review": "--review" in rest}
    if name in ("words", "deliver", "map", "stems", "sheets"):
        return {"kind": name}
    if name == "slice":
        src = re.search(r"--from\s+(\"[^\"]+\"|\S+)", rest)
        return {"kind": "slice", "shot": first, "from": src.group(1).strip('"') if src else ""}
    if name == "shot":
        return {"kind": "scenes", "shots": [first] if first else []}
    return {"kind": "text"}


def _next_words(stage: str, a: dict, detail: str, data: dict) -> tuple:
    """(title, text, button) for the next step."""
    k = a.get("kind")
    if k == "lyrics":
        return ("Add the lyric sheet", "Paste the words as they are sung, one sung line per line. The song map times "
                "every word of it.", "Write the lyrics")
    if k == "story":
        return ("Write the story, then say yes", "One page: what happens in the film, who she is in it and how it "
                "ends. Every shot is written from it.", "Open the story")
    if k == "map" and detail.startswith("song/words.txt was changed"):
        return ("Take in the times you changed", "song/words.txt was changed by hand after the song map was made. Make "
                "the map again and it uses your times.", "Make the song map")
    if k == "map":
        return ("Make the song map", "The beats, the sections and the time of every sung word, found on this "
                "computer. Cuts land on the music and the words appear on time.", "Make the song map")
    if k == "stems":
        return ("Split the vocal from the song", "The words are timed better on the vocal alone, and sung shots are "
                "cut from it. It runs on this computer when Demucs is installed, and can take a few minutes.",
                "Split the vocal")
    if k == "plan":
        return ("Make the board's slots", "The board is the film shot by shot. The kit cuts the song into slots on its "
                "bars, clear of the sung lines, and then you write what happens in each.", "Make the slots")
    if k == "scenes":
        ids = a.get("shots") or []
        return (f"Write the scene of {_and(ids)}" if ids else "Write the scenes", "Say where she is and what is around "
                "her, in a sentence or two. Then the test stills can be ordered.", "Open the board")
    if k == "board":
        return ("Write every shot, then say yes to the board", detail[:1].upper() + detail[1:] + ". Give each shot a "
                "scene and a kind, play the board on the song, then say yes.", "Open the board")
    if k == "order":
        word = STAGE_WORD.get(a.get("stage", ""), a.get("stage", ""))
        ids = a.get("shots") or []
        what = f" for {_and(ids)}" if ids else ""
        return (f"Write the {word} orders{what}", "The kit writes each order in its tool's own words, with the "
                "pictures to attach. Nothing is sent: you see every order and say yes first.", f"Write the {word} orders")
    if k == "yes":
        name = a.get("name", "")
        if name == "look":
            return ("Is this how the film looks?", "Look at the test stills beside her sheet. Your yes sets the style "
                    "and the outfit for every shot.", "Look and say yes")
        if name == "story":
            return ("Say yes to the story", "Read it once more. Your yes is what the board is written from.",
                    "Read and say yes")
        if name == "board":
            return ("Say yes to the board", "Every shot with its time, kind and scene. Your yes is what the orders are "
                    "written from.", "Look and say yes")
        if name == "picks":
            return ("Say yes to every still and take", "Watch the review copy: each frame shows its shot number. Your "
                    "yes covers every picture in the cut.", "Watch and say yes")
        if name == "cut":
            return ("Say yes to the cut", "Watch the cut as it plays. Your yes comes before the words are drawn on it.",
                    "Watch and say yes")
        if name.startswith("orders:"):
            word = STAGE_WORD.get(name.split(":", 1)[1], name.split(":", 1)[1])
            return (f"Say yes to the {word} orders", "Read each prompt, see the files it attaches and how much it asks "
                    "for. Nothing is sent and no paste card is run before your yes.", "Look and say yes")
        return (f"Say yes to {name}", detail, "Look and say yes")
    if k == "make":
        return ("Send the orders you said yes to", "See the exact requests first, then send them. The page waits for "
                "what comes back and saves it. Nothing becomes a pick by itself: you choose.", "See what is sent")
    if k == "collect":
        return ("Collect what came back", "The orders are out at the provider. Collect waits for them and saves what "
                "is ready; it sends nothing new.", "Collect")
    if k == "cards":
        return ("Run the paste cards", "Each card says which app to open, what to paste and what to attach. Then save "
                "the result in the card's upload box, and it is filed for you.", "Open the paste cards")
    if k == "agent":
        return ("Your agent has orders to run", "Each one names the tool your agent calls and the fields it sends. Ask "
                "your agent to run them; the files it saves in drop/ are filed when you collect.", "Open the orders")
    if k == "pick":
        ident, target = a.get("id", ""), a.get("target", "")
        if target == "shot":
            return (f"Choose the picture for {ident}", "What came back waits for you to choose. Only what you pick goes "
                    "into the film.", "Choose")
        if target in ("cast", "place"):
            return (f"Choose a sheet for {ident}", "A sheet is used once it is picked.", "Choose")
        if target == "voice":
            return ("Choose the film's voice", "Listen to the voice previews and pick the one that speaks every line.",
                    "Listen and choose")
        return (f"Choose the file for {ident}", detail, "Choose")
    if k == "cut":
        if a.get("board"):
            return ("Play the board on the song", "Every still, or a card where there is none, held on the song, with "
                    "each shot's number.", "Make the board on the song")
        return ("Make the cut", "Every shot's still or take, frame-exact on the song, and a review copy with each "
                "shot's number on it.", "Make the cut")
    if k == "words":
        return ("Draw the sung words on the cut", "Each word appears on its own start, in the film's words style.",
                "Draw the words")
    if k == "deliver":
        return ("Deliver the film", "The master, a vertical for phones, a teaser and a post text draft. Deliver reads "
                "the loudness and never changes it.", "Deliver")
    if k == "slice":
        return (f"Cut the slice for {a.get('shot', '')}", "The sound the shot's mouth follows, cut with a little to "
                "spare at each end.", "Cut the slice")
    if k == "sheets":
        return ("Give SI-01 her sheet", "Her reference sheets come with the kit: bring them into the film, and every "
                "picture of her is made from them.", "Open the look")
    nice = {"song": "The song", "lyrics": "The lyric sheet", "song map": "The song map", "story": "The story",
            "look": "The look", "sheets": "The sheets", "board": "The board", "stills": "The stills",
            "takes": "The takes", "voice lines": "The voice lines", "sound effects": "The sound effects",
            "cut": "The cut", "picks": "The picks", "cut lock": "The cut", "words": "The words",
            "deliver": "The delivery"}.get(stage, stage.capitalize())
    return (nice, detail[:1].upper() + detail[1:] + ".", "")


# ------------------------------------------------------------------ the server

class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows the flag would let another program share the port
    request_queue_size = 32

    def handle_error(self, request, client_address):
        """A browser that closes a connection (a tab closed, a player that seeks) is not a fault: say nothing. Any
        other error still goes to the terminal, as the standard server reports it."""
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class _Handler(BaseHTTPRequestHandler):
    server_version = "si01-studio"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 120

    def log_message(self, fmt, *args):  # no request log: every address holds the token
        return

    def do_GET(self):
        self._go("GET")

    def do_HEAD(self):
        self._go("HEAD")

    def do_POST(self):
        self._go("POST")

    def do_OPTIONS(self):  # no CORS, ever
        self._plain(405, "No.")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS

    # ---- answers

    def _drain(self) -> None:
        """Read what is left of a refused request's body, so the refusal reaches the browser before the close."""
        left = getattr(self, "_unread", 0)
        if 0 < left <= DRAIN:
            try:
                while left > 0:
                    chunk = self.rfile.read(min(1 << 16, left))
                    if not chunk:
                        break
                    left -= len(chunk)
            except OSError:
                pass
        self._unread = 0

    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None, head: bool = False,
              csp: str = CSP_PAGE) -> None:
        if status >= 400:
            self._drain()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in SECURITY.items():
            self.send_header(k, v)
        self.send_header("Content-Security-Policy", csp)
        extra = dict(extra or {})
        extra.setdefault("Cache-Control", "no-store")
        for k, v in extra.items():
            self.send_header(k, v)
        if status >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if not head and body:
            self.wfile.write(body)

    def _plain(self, status: int, text: str) -> None:
        self._send(status, (text + "\n").encode("utf-8"), "text/plain; charset=utf-8")

    def _json(self, status: int, data, head: bool = False) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                   head=head)

    def _done(self, res: dict) -> None:
        self._json(200, {"ok": True, "line": _told(res.get("line", "")), "next": res.get("command", ""),
                         "result": res.get("result", {})})

    # ---- the way in

    def _go(self, method: str) -> None:
        st: Studio = self.server.studio  # type: ignore[attr-defined]
        self._unread = 0
        if method == "POST" and not self.headers.get("Transfer-Encoding"):
            try:
                self._unread = max(0, int(self.headers.get("Content-Length") or 0))
            except ValueError:
                self._unread = 0
        try:
            if not st.host_ok(self.headers.get("Host", "")):
                return self._plain(403, "The studio answers only at 127.0.0.1 on this computer.")
            split = urllib.parse.urlsplit(self.path)
            parts = split.path.split("/", 2)
            if len(parts) < 2 or not parts[1] or not st.token_ok(parts[1]):
                return self._plain(404, "Nothing here. Open the whole address that si01.py studio printed.")
            if len(parts) == 2:
                return self._send(301, b"", "text/plain", {"Location": f"/{parts[1]}/"})
            rest = urllib.parse.unquote(parts[2])
            query = urllib.parse.parse_qs(split.query, keep_blank_values=True)
            if method == "POST":
                if not st.origin_ok(self.headers):
                    return self._json(403, {"error": "A change is taken only from the studio's own page."})
                return self._post(st, rest, query)
            return self._get(st, rest, query, method == "HEAD")
        except _Answer as a:
            if not self.wfile.closed:
                self._json(a.status, dict(a.more, error=a.message))
        except Problem as exc:
            self._json(400, {"error": _told(str(exc))})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
        except Exception:  # noqa: BLE001 - a bug: the details go to the terminal, plain words to the page
            _terminal().write("si01 studio: a request failed:\n" + traceback.format_exc())
            try:
                self._json(500, {"error": "Something went wrong inside the studio. The terminal that runs it shows "
                                          "the details."})
            except OSError:
                pass

    def _one(self, query: dict, key: str, default: str = "") -> str:
        values = query.get(key) or []
        return values[0] if values else default

    def _get(self, st: Studio, rest: str, query: dict, head: bool) -> None:
        if rest in PAGE_FILES:
            name, ctype = PAGE_FILES[rest]
            path = PAGE_DIR / name
            if not path.is_file():
                return self._plain(500, f"The studio's page is missing from this kit ({name}).")
            return self._send(200, path.read_bytes(), ctype, {"Cache-Control": "no-cache"}, head)
        if rest.startswith("fonts/"):
            name = rest[6:]
            if name not in FONT_FILES or not (FONT_DIR / name).is_file():
                return self._plain(404, "No such font.")
            return self._send(200, (FONT_DIR / name).read_bytes(), "font/ttf",
                              {"Cache-Control": "private, max-age=86400"}, head)
        if rest == "api/state":
            return self._json(200, st.state(self._one(query, "since")), head)
        if rest == "api/approve":
            return self._json(200, st.approve(self._one(query, "name")), head)
        if rest == "api/pictures":
            return self._json(200, st.pictures(), head)
        if rest == "api/picture":
            return self._json(200, st.picture(self._one(query, "file")), head)
        if rest == "api/words":
            return self._json(200, st.words_view(), head)
        if rest == "api/tools":
            return self._json(200, st.tool_choices(self._one(query, "stage")), head)
        if rest == "api/job":
            jid = self._one(query, "id")
            job = st.jobs.get(jid) if jid else st.job
            if job is None:
                return self._json(404, {"error": "No such job."})
            try:
                since = max(0, int(self._one(query, "since", "0") or 0))
            except ValueError:
                since = 0
            return self._json(200, job.view(since), head)
        if rest.startswith("file/"):
            return self._file(st, rest[5:], query, head)
        if rest.startswith("thumb/"):
            try:
                t = float(self._one(query, "t", "0") or 0)
                w = int(float(self._one(query, "w", "480") or 480))
            except (ValueError, OverflowError):
                t, w = 0.0, 480
            data = st.thumb(rest[6:], t, w)
            cache = "private, max-age=86400" if self._one(query, "v") else "no-cache"
            return self._send(200, data, "image/jpeg", {"Cache-Control": cache}, head)
        return self._plain(404, "Nothing here.")

    def _file(self, st: Studio, rel: str, query: dict, head: bool) -> None:
        path = st.rel_path(rel)
        ext = path.suffix.lower()
        ctype = TYPES.get(ext)
        if not ctype:
            return self._plain(404, "The studio shows pictures, video, sound and the film's text, not this file.")
        stat = path.stat()
        size = stat.st_size
        etag = f'"{stat.st_mtime_ns:x}-{size:x}"'
        extra = {"Accept-Ranges": "bytes", "ETag": etag,
                 "Cache-Control": "private, max-age=86400" if self._one(query, "v") else "no-cache"}
        if self._one(query, "download"):
            extra["Content-Disposition"] = "attachment; filename=\"" + re.sub(r"[^A-Za-z0-9._-]", "_", path.name) + "\""
        csp = CSP_FILM_PAGE if ext == ".html" else CSP_PAGE
        if self.headers.get("If-None-Match") == etag and not self.headers.get("Range"):
            return self._send(304, b"", ctype, extra, True, csp)
        start, end = 0, size - 1
        status = 200
        rng = (self.headers.get("Range") or "").strip()
        if rng:
            m = re.match(r"^bytes=(\d*)-(\d*)$", rng)
            if not m or (not m.group(1) and not m.group(2)):
                return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start, end = max(0, size - int(m.group(2))), size - 1
            if start > end or start >= size:
                return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
            status = 206
            extra["Content-Range"] = f"bytes {start}-{end}/{size}"
        length = end - start + 1 if size else 0
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        for k, v in SECURITY.items():
            self.send_header(k, v)
        self.send_header("Content-Security-Policy", csp)
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        if head or not length:
            return
        # The file is open only while one piece of it is read, never while the browser waits: on Windows an open file
        # cannot be replaced, and a paused player would hold it for minutes, so words or deliver could not write it.
        pos, left = start, length
        while left > 0:
            try:
                with open(path, "rb") as fh:
                    if os.fstat(fh.fileno()).st_mtime_ns != stat.st_mtime_ns:
                        break  # a job replaced it meanwhile: stop here, and the player asks again
                    fh.seek(pos)
                    chunk = fh.read(min(CHUNK, left))
            except OSError:
                break
            if not chunk:
                break
            self.wfile.write(chunk)
            pos, left = pos + len(chunk), left - len(chunk)
        if left:
            self.close_connection = True  # the length promised was not sent: this connection cannot go on

    def _body(self) -> dict:
        if self.headers.get("Transfer-Encoding"):
            raise _Answer(411, "Send the request with its length.")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise _Answer(400, "The request's length is not a number.")
        if n > BODY_LIMIT:
            raise _Answer(413, "That request is too large.")
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise _Answer(415, "The studio takes JSON here.")
        raw = self.rfile.read(n) if n else b""
        self._unread = 0
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, ValueError):
            raise _Answer(400, "The request is not valid JSON.")
        if not isinstance(data, dict):
            raise _Answer(400, "The request is not a JSON object.")
        return data

    def _octets(self) -> int:
        """The length of a file sent as it is (application/octet-stream), after the checks every upload gets."""
        if self.headers.get("Transfer-Encoding"):
            raise _Answer(411, "Send the file with its length.")
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/octet-stream":
            raise _Answer(415, "Send the file as it is.")
        try:
            return int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise _Answer(400, "The upload's length is not a number.")

    def _post(self, st: Studio, rest: str, query: dict) -> None:
        if rest == "api/upload":
            length = self._octets()
            return self._done(st.upload(self._one(query, "order"), length, _Counted(self)))
        if rest == "api/start-song":
            length = self._octets()
            return self._done(st.stage_song(self._one(query, "name")[:200], length, _Counted(self)))
        body = self._body()
        if rest == "api/start":
            job = st.start_film(body)
            return self._json(200, {"ok": True, "job": job.view(0)})
        if rest == "api/stop":
            return self._done(st.stop_job(str(body.get("job") or "")))
        if rest == "api/words":
            job = st.save_words(body.get("base"), body.get("times") or {}, bool(body.get("force")))
            return self._json(200, {"ok": True, "job": job.view(0)})
        if rest == "api/shot":
            return self._done(st.edit_shot(str(body.get("shot") or ""), body.get("set") or {}))
        if rest == "api/lock":
            name = str(body.get("name") or "")
            if not re.match(r"^(story|look|board|picks|cut|orders:[A-Za-z0-9._-]{1,60})$", name):
                raise _Answer(400, "A yes is for the story, the look, the board, the picks, the cut or orders:STAGE.")
            return self._done(st.lock(name, str(body.get("hash") or "")))
        if rest == "api/hold":
            return self._done(st.hold(bool(body.get("on"))))
        if rest == "api/pick":
            return self._done(st.pick(str(body.get("id") or ""), str(body.get("file") or ""), body.get("frame"),
                                      str(body.get("crop") or "")))
        if rest in ("api/story", "api/lyrics", "api/post"):
            return self._done(st.save_text(rest[4:], body.get("text"), body.get("base"), bool(body.get("force"))))
        if rest == "api/sheets":
            return self._done(st.bring_sheets())
        if rest == "api/run":
            name = str(body.get("job") or "")
            if name == "start":  # only the start page's own form starts a film, with the paths it checked
                raise _Answer(400, "Start the film from the start page.")
            job = st.start_job(name, body.get("options") or {})
            return self._json(200, {"ok": True, "job": job.view(0)})
        raise _Answer(404, "Nothing here.")


class _Counted:
    """A request's body as a stream that keeps count of what is left to read."""

    def __init__(self, handler: _Handler):
        self.handler = handler

    def read(self, n: int) -> bytes:
        data = self.handler.rfile.read(n)
        self.handler._unread = max(0, getattr(self.handler, "_unread", 0) - len(data))  # noqa: SLF001
        return data


# ------------------------------------------------------------------ starting and stopping

def start(folder, port: int = PORT, tries: int = TRIES, base=None) -> Studio:
    """Serve a film's studio on 127.0.0.1 from a background thread. port 0 takes any free port. folder None serves
    the start page, which makes a new film in base (the current folder by default). Returns the studio, with .url (the
    address with its token) and .stop()."""
    st = Studio(Path(folder) if folder is not None else None, base)
    server, last = None, None
    for p in ([port] + [port + k for k in range(1, tries + 1) if port + k <= 65535]) if port else [0]:
        try:
            server = _Server((HOST, p), _Handler)
            break
        except OSError as exc:
            last = exc
            if exc.errno in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
                continue
            raise Problem(f"The studio could not open port {p} on 127.0.0.1: {exc}.")
    if server is None:
        raise Problem(f"Ports {port} to {port + tries} on 127.0.0.1 are all taken ({last}). Choose another: "
                      "si01.py studio --port 9000")
    server.studio = st  # type: ignore[attr-defined]
    st.server = server
    st.port = server.server_address[1]
    st.url = f"http://127.0.0.1:{st.port}/{st.token}/"
    _install()
    st.thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True,
                                 name="si01-studio")
    st.thread.start()

    def stop():
        try:
            job = st.job
            if job is not None and job.status == "running":
                job.stop_event.set()  # a make waiting for what comes back ends its wait with the studio
            server.shutdown()
            server.server_close()
        finally:
            st.clear_staged()
            _uninstall()

    st.stop = stop  # type: ignore[attr-defined]
    return st


def _quiet_stdin() -> None:
    """ffmpeg reads keys from a terminal on its stdin; the studio's never do, so the terminal stays as it is."""
    try:
        fd = os.open(os.devnull, os.O_RDONLY)
        os.dup2(fd, 0)
        os.close(fd)
    except OSError:
        pass


# Browsers that draw inside the terminal. The studio's page needs a browser window, so it never opens one of these.
TEXT_BROWSERS = ("www-browser", "lynx", "w3m", "links", "elinks", "browsh")


def _refresh_profile() -> None:
    """have's check, run as the studio opens, so the page shows what this computer has now (a ComfyUI running, a key
    added, faster-whisper installed) and not what an older check saved."""
    from . import profile  # noqa: PLC0415
    try:
        profile.cmd_have(argparse.Namespace(film=None, comfyui=None, apps="", agent=""))
    except Exception:  # noqa: BLE001 - the saved check stays as it was
        pass


def _browser_open(url: str) -> str:
    """Open the studio in the person's browser window: '' when one opened, else the sentence to print. Never a
    browser inside the terminal: with no display, as in a tmux pane or over ssh, Python's webbrowser falls back to
    lynx or w3m, which cannot run the page and holds the terminal until it is closed."""
    if os.name == "posix" and sys.platform != "darwin" and not (
            os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return ("This terminal has no display (a tmux pane or ssh, for example), so no browser opened: open the "
                "address above in your browser.")
    try:
        browser = webbrowser.get()
        words = str(getattr(browser, "name", "") or "").split()
        if words and os.path.basename(words[0]).lower().startswith(TEXT_BROWSERS):
            return "Only a text browser can be opened from this terminal, so open the address above in your browser."
        if browser.open(url, new=2):
            return ""
    except Exception:  # noqa: BLE001 - webbrowser.Error, or a browser that fails to start
        pass
    return "No browser opened from here, so open the address above in your browser."


def cmd_studio(args) -> dict:
    asked = getattr(args, "film", None) or os.environ.get("SI01_FILM")
    try:
        folder = film.find(getattr(args, "film", None))
    except Problem:
        if asked:  # a film named on purpose that is not there: say so, as every command does
            raise
        folder = None  # no film here yet: the studio opens on its start page
    data = film.load(folder) if folder is not None else {}
    missing = [n for n, _ in {v for v in PAGE_FILES.values()} if not (PAGE_DIR / n).is_file()]
    if missing:
        raise Problem(f"The studio's page is missing from this kit ({_and(sorted(missing))} in {PAGE_DIR}). Get a "
                      "fresh copy of the kit.")
    try:
        port = int(getattr(args, "port", PORT) or PORT)
    except (TypeError, ValueError):
        port = PORT
    if not 1024 <= port <= 65535:
        raise Problem("--port is a number from 1024 to 65535, such as 8811.")
    st = start(folder, port)
    _refresh_profile()

    def _stop(signum, frame):  # an agent that started the studio stops it like this: it closes the same way
        raise KeyboardInterrupt

    try:
        import signal  # noqa: PLC0415
        for name in ("SIGTERM", "SIGBREAK"):  # SIGBREAK: Ctrl+Break, and what Windows sends a console program
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), _stop)
    except (ValueError, OSError, AttributeError):
        pass
    moved = "" if st.port == port else f" (port {port} was taken)"
    out = sys.stdout
    if folder is not None:
        title = data.get("title") or folder.name
        out.write(f"The studio for \"{title}\" is open{moved}:\n\n  {st.url}\n\n")
    else:
        out.write(f"The studio is open{moved}, on its start page: there is no film here yet, and the page makes one "
                  f"in {st.base}.\n\n  {st.url}\n\n")
    out.write("Only this computer can open it, and only with that whole address. Keep this window open while you "
              "work, and press Ctrl+C here to close the studio.\n")
    out.flush()
    _quiet_stdin()
    if not getattr(args, "no_browser", False):
        said = _browser_open(st.url)
        if said:
            out.write(said + "\n")
            out.flush()
    running = ""
    try:
        while st.thread.is_alive():
            st.thread.join(0.5)
    except KeyboardInterrupt:
        running = st.busy()
    finally:
        st.stop()
    line = "The studio is closed."
    if running:
        line += f" {running} was still running and stopped with it: run it again from the studio or a terminal."
    if st.folder is None:
        return done({"port": st.port, "closed": now()}, line, 'si01.py start "TITLE" --song FILE')
    return done({"port": st.port, "closed": now(), "folder": str(st.folder)}, line,
                f"si01.py where --film {_shown(str(st.folder))}")
