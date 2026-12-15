"""What every production command returns, how it is printed, and small file helpers."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import shlex
import sys
import time
import uuid
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "si01.py"  # the command line beside this package


class Problem(Exception):
    """A mistake a person can act on. The command line prints the message and exits with code 2."""


def done(result=None, line: str = "", command: str = "", files=None) -> dict:
    """The one shape every command returns."""
    return {"result": {} if result is None else result, "line": line, "command": command,
            "files": [str(f) for f in (files or [])]}


def emit(res: dict, as_json: bool) -> None:
    """With --json the dict as it is (its command keeps the short si01.py form agents read); else the line, what a bare
    si01.py in it stands for, then the next command as a person pastes it in a terminal in any folder: the launcher and
    this si01.py's full path."""
    if as_json:
        sys.stdout.write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        return
    if res.get("line"):
        sys.stdout.write(res["line"].rstrip() + "\n")
        said = short_form(res["line"])
        if said:
            sys.stdout.write(said + "\n")
    if res.get("command"):
        sys.stdout.write("next: " + runnable(res["command"]) + "\n")


# ------------------------------------------------------------------ commands a person pastes

def _windows() -> bool:
    return os.name == "nt"


_PLAIN = set("_-./:,+=@~")
_DOUBLE_UNSAFE = set('"$`\\!')  # what a POSIX shell still reads inside double quotes


def arg(path) -> str:
    """A path (or any word) as one argument of a printed command: as it is when no shell would split or read it,
    else quoted. Windows (cmd and PowerShell) takes double quotes; a POSIX shell (bash, zsh) takes double quotes too,
    and single quotes when the path holds a character it reads even inside double quotes ($, `, \\, !, ")."""
    text = str(path)
    plain = _PLAIN | ({"\\"} if _windows() else set())
    if text and all(ch.isalnum() or ch in plain for ch in text):
        return text
    if _windows() or not (_DOUBLE_UNSAFE & set(text)):
        return f'"{text}"'
    return shlex.quote(text)


def script() -> str:
    """This kit's command line as the start of a command a person can paste in any folder: python3 and the full path
    of si01.py (py on Windows, the launcher python.org installs)."""
    if not SCRIPT.is_file():
        return "si01.py"
    return f"{'py' if _windows() else 'python3'} {arg(SCRIPT)}"


def pip(package: str) -> str:
    """The install line for a Python package, through the same command that runs the kit (py on Windows): a bare pip
    can belong to another Python than the one the kit looks for the package in."""
    return f"{'py' if _windows() else 'python3'} -m pip install {package}"


_COMMAND = re.compile(r"(?<![\w/\\.-])si01\.py(?=\s|$)")


def runnable(command: str) -> str:
    """A command as the kit names it (si01.py ...), with every si01.py in it made the full form script() gives."""
    if not command:
        return command
    full = script()
    return _COMMAND.sub(lambda _m: full, command)


_NAMED = re.compile(r"(?<![\w/\\.-])si01\.py(?= [a-z])")


def short_form(text, film: bool = True) -> str:
    """What a bare si01.py in a text stands for, when a command is named that way in it: a sentence to print after the
    text (film=False for the commands about her file, which take no film). "" when there is none, or when this copy of
    the kit has no si01.py beside it."""
    full = script()
    if full == "si01.py" or not _NAMED.search(str(text or "")):
        return ""
    return f"(Type si01.py here as {full}" + (", in the film's folder or with --film FOLDER.)" if film else ".)")


# ------------------------------------------------------------------ reading and writing files

def now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _bom_text(raw: bytes) -> str | None:
    """The text of bytes that start with a UTF-32 or UTF-16 byte order mark, else None."""
    if raw[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        return raw.decode("utf-32", "replace")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    return None


def read_text(path, notes: list | None = None) -> str:
    """A text file as a person's editor saved it: UTF-8 with or without a byte order mark, UTF-16 with one (Windows
    PowerShell 5.1, Notepad's Unicode), else Windows-1252 (Word's plain text, older Notepad). Line ends come back as
    \\n, as Python's own text reading gives them. When it was read as Windows-1252, a sentence saying so is added to
    notes, so the command can tell the person to check its letters."""
    p = Path(path)
    raw = p.read_bytes()
    text = _bom_text(raw)
    if text is None:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            if notes is not None:
                notes.append(f"{p.name} is not saved as UTF-8, so it was read as Windows-1252 (Word's plain text and "
                             "older Notepad save that way). Check its accents, dashes and quotes.")
            text = raw.decode("cp1252", "replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        if default is not None:
            return default
        raise Problem(f"{p} is missing.")
    try:
        raw = p.read_bytes()
    except OSError as exc:
        raise Problem(f"{p} cannot be read ({exc.strerror or exc}).")
    try:
        text = _bom_text(raw)
        text = raw.decode("utf-8-sig") if text is None else text
    except UnicodeDecodeError:
        raise Problem(f"{p} is not UTF-8 text. Save it again as UTF-8, then run the command again.")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise Problem(f"{p} is not valid JSON (line {exc.lineno}): {exc.msg}.")


def replace(src, dst) -> None:
    """os.replace(src, dst). On Windows a file another program holds open (a player, the studio page playing it, a
    virus scanner, OneDrive) cannot be replaced for a moment, so it is tried again for up to 3 s; then a plain
    refusal, as anywhere a file cannot be replaced."""
    tries = 31 if _windows() else 1
    for attempt in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            if attempt + 1 < tries:
                time.sleep(0.1)
                continue
            if _windows():
                raise Problem(f"{dst} is open in another program (a player, or the studio page playing it). Close "
                              "it, then run the command again.")
            raise Problem(f"{dst} cannot be replaced ({exc.strerror or exc}). Check that the folder is yours to "
                          "write in, then run the command again.")


def write_json(path, data) -> Path:
    """Write JSON through a temporary file of its own beside it, so a crash never leaves half a file and two writers
    never share one temporary file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{uuid.uuid4().hex[:10]}.tmp")  # opened like any file, so it keeps the usual mode
    try:
        with open(tmp, "x", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
        replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return p


def sha256_files(paths) -> str:
    """One hash over the names and bytes of several files, in a fixed order."""
    h = hashlib.sha256()
    for p in sorted(Path(x) for x in paths):
        h.update(p.name.encode())
        if p.exists():
            with p.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
        else:
            h.update(b"<missing>")
    return h.hexdigest()


def sha256_data(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def r3(x) -> float:
    return round(float(x), 3)
