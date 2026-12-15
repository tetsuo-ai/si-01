"""Keys for hosted models: read from the environment or the system's own secret store, never from a file of ours.

A key is never printed, logged, or written into a film folder, an order or the profile. `si01.py key set NAME`
asks for it with hidden typing in the person's own terminal and hands it to the store: Keychain on macOS (through
the security tool's own input, so the key is never on a command line other users can list), the Secret Service
(secret-tool) on Linux, the Credential Manager on Windows. It never reads a key from a pipe or a file, so an agent's
shell cannot store a key pasted into a chat.
"""

from __future__ import annotations

import getpass
import os
import platform
import re
import shutil
import subprocess
import sys

from .out import Problem, done, runnable

SERVICE = "si01"
NAMES = {
    "COMFY_API_KEY": "Comfy: one key for most hosted image, video, voice and sound models",
    "ELEVENLABS_API_KEY": "ElevenLabs: voices, sound effects, music, word timing",
    "FAL_KEY": "fal: many hosted models, including whole-song lip sync",
    "REPLICATE_API_TOKEN": "Replicate: many hosted models",
    "OPENROUTER_API_KEY": "OpenRouter: hosted image and video models",
    "OPENAI_API_KEY": "OpenAI: GPT Image",
    "GEMINI_API_KEY": "Google Gemini: image, video and speech models",
    "XAI_API_KEY": "xAI: Grok Imagine images and video",
    "ARK_API_KEY": "BytePlus ModelArk: Seedream and Seedance",
    "MINIMAX_API_KEY": "MiniMax: H3 video and lip sync",
}


def _run(cmd: list, stdin: str | None = None) -> str | None:
    try:
        res = subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return res.stdout.strip() if res.returncode == 0 else None


def _windows_read(name: str) -> str | None:
    import ctypes
    import ctypes.wintypes as wt

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", wt.DWORD), ("Type", wt.DWORD), ("TargetName", wt.LPWSTR), ("Comment", wt.LPWSTR),
                    ("LastWritten", wt.FILETIME), ("CredentialBlobSize", wt.DWORD), ("CredentialBlob", ctypes.c_void_p),
                    ("Persist", wt.DWORD), ("AttributeCount", wt.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", wt.LPWSTR), ("UserName", wt.LPWSTR)]

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    ptr = ctypes.POINTER(CREDENTIAL)()
    if not advapi.CredReadW(f"{SERVICE}:{name}", 1, 0, ctypes.byref(ptr)):
        return None
    try:
        cred = ptr.contents
        blob = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        return blob.decode("utf-16-le")
    finally:
        advapi.CredFree(ptr)


def _store_get(name: str) -> str | None:
    system = platform.system()
    if system == "Darwin" and shutil.which("security"):
        return _run(["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"])
    if system == "Linux" and shutil.which("secret-tool"):
        return _run(["secret-tool", "lookup", "service", SERVICE, "key", name])
    if system == "Windows":
        try:
            return _windows_read(name)
        except Exception:  # noqa: BLE001 - a broken store reads as no key
            return None
    return None


def get(name: str) -> str | None:
    """The key, from the environment first, then the store. None when it is nowhere."""
    value = (os.environ.get(name) or "").strip()
    if value:
        return value
    value = _store_get(name)
    return value.strip() if value else None


def where(name: str) -> str:
    if (os.environ.get(name) or "").strip():
        return "env"
    return "store" if _store_get(name) else "none"


def need(name: str, for_what: str) -> str:
    value = get(name)
    if not value:
        raise Problem(f"{for_what} needs {name}. Add it once, in your own terminal: "
                      f"{runnable('si01.py key set ' + name)}  (or set the environment variable {name}).")
    return value


# Every key form the kit names: letters, digits and . _ ~ + / = : - (fal's id:secret, MiniMax's dotted token, the
# sk- and base64 forms). The macOS store takes the key on the security tool's own input line, where a space or a quote
# would end it early, so a key with one is refused rather than stored cut short.
KEY_CHARS = re.compile(r"[A-Za-z0-9._~+/=:-]+")


def _store_set(name: str, value: str) -> bool:
    system = platform.system()
    if system == "Darwin" and shutil.which("security"):
        if not KEY_CHARS.fullmatch(value):
            raise Problem("That key has a character keys do not have (such as a space or a quote). Copy it again and "
                          "paste only the key.")
        # security -i reads its command from its input, so the key never sits on a command line that ps shows
        # every user of the Mac; -i can end well after a failed command, so the key is read back to be sure
        _run(["security", "-i"], stdin=f"add-generic-password -U -s {SERVICE} -a {name} -w {value}\n")
        if _store_get(name) != value:
            raise Problem("The Keychain did not take the key (it may be locked). Unlock it, then run key set again.")
        return True
    if system == "Linux" and shutil.which("secret-tool"):
        return _run(["secret-tool", "store", f"--label={SERVICE} {name}", "service", SERVICE, "key", name], stdin=value) is not None
    if system == "Windows":
        import ctypes
        import ctypes.wintypes as wt

        class CREDENTIAL(ctypes.Structure):
            _fields_ = [("Flags", wt.DWORD), ("Type", wt.DWORD), ("TargetName", wt.LPWSTR), ("Comment", wt.LPWSTR),
                        ("LastWritten", wt.FILETIME), ("CredentialBlobSize", wt.DWORD), ("CredentialBlob", ctypes.c_void_p),
                        ("Persist", wt.DWORD), ("AttributeCount", wt.DWORD), ("Attributes", ctypes.c_void_p),
                        ("TargetAlias", wt.LPWSTR), ("UserName", wt.LPWSTR)]

        blob = value.encode("utf-16-le")
        buf = ctypes.create_string_buffer(blob, len(blob))
        cred = CREDENTIAL(0, 1, f"{SERVICE}:{name}", None, wt.FILETIME(), len(blob),
                          ctypes.cast(buf, ctypes.c_void_p), 2, 0, None, None, name)
        return bool(ctypes.WinDLL("advapi32").CredWriteW(ctypes.byref(cred), 0))
    return False


def _store_forget(name: str) -> bool:
    system = platform.system()
    if system == "Darwin" and shutil.which("security"):
        return _run(["security", "delete-generic-password", "-s", SERVICE, "-a", name]) is not None
    if system == "Linux" and shutil.which("secret-tool"):
        return _run(["secret-tool", "clear", "service", SERVICE, "key", name]) is not None
    if system == "Windows":
        import ctypes
        return bool(ctypes.WinDLL("advapi32").CredDeleteW(f"{SERVICE}:{name}", 1, 0))
    return False


def _own_terminal() -> bool:
    """True when this command reads from a person's terminal: a pipe, a file or an agent's shell is not one."""
    stdin = sys.stdin
    try:
        return bool(stdin is not None and stdin.isatty())
    except (AttributeError, ValueError, OSError):
        return False


def _needs_terminal(name: str) -> Problem:
    line = runnable(f"si01.py key set {name}")
    say = (f"key set reads your key with hidden typing, so it runs in your own terminal, and this one has no keyboard "
           f"to read from (an agent's shell, a pipe or a file). A key is never taken from a pipe or a chat. Open a "
           f"terminal and run: {line}")
    if platform.system() == "Windows":
        say += f"  (In Git Bash's own window, start it with winpty: winpty {line})"
    return Problem(say)


def cmd_key(args) -> dict:
    action = args.action
    if action == "list":
        rows = {n: where(n) for n in NAMES}
        found = [f"{n}: {'environment' if w == 'env' else 'secret store'}" for n, w in rows.items() if w != "none"]
        return done(rows, ("Keys found: " + "; ".join(found)) if found else
                    "No keys yet. Every stage still works through paste cards. Add one, in your own terminal, with: "
                    + runnable("si01.py key set NAME"), "si01.py have")
    name = (args.name or "").upper()
    if name not in NAMES:
        raise Problem(f"Unknown key {name or '(none)'}. Known: {', '.join(NAMES)}")
    if action == "forget":
        ok = _store_forget(name)
        return done({"name": name, "forgotten": ok}, f"Removed {name} from the secret store." if ok else
                    f"{name} was not in the secret store (an environment variable is yours to remove).", "si01.py have")
    if action == "set":
        if not _own_terminal():
            raise _needs_terminal(name)
        try:
            value = getpass.getpass(f"Paste {name} (hidden), then Enter: ").strip()
        except (EOFError, KeyboardInterrupt):
            raise Problem("Stopped before a key was pasted, so nothing was stored.")
        if not value:
            raise Problem("Nothing was pasted, so nothing was stored.")
        if not _store_set(name, value):
            raise Problem(f"This system has no secret store the kit can use. Set the environment variable {name} "
                          "in your shell profile instead, and never paste the key into a chat.")
        return done({"name": name, "stored": True}, f"Stored {name} in the system's secret store. It is never shown again.",
                    "si01.py have")
    raise Problem("Use: si01.py key set NAME, key list, or key forget NAME")
