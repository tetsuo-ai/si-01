"""`si01.py have`: what this computer and this person have, and what each thing unlocks.

It checks Python, ffmpeg (and the parts the cut and the words need), free disk space, which keys exist (by name and
where they were found, never their values), and whether a ComfyUI server answers. It writes the profile, have.json,
in the person's config folder, so every later command knows which route to take.

A ComfyUI address the person names (--comfyui, else $SI01_COMFYUI, else the one given with --comfyui last time) is
the only one tried: when it does not answer, have says so and the kit sends to no ComfyUI, never to another server in
its place. With none named, the usual ports on this computer are tried (ComfyUI's 8188, the desktop app's 8000,
then 8189 to 8199), and the first that answers is used. --comfyui none forgets the address given.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import ssl
import sys
import urllib.request
from pathlib import Path

from . import keys, media
from .out import Problem, arg, done, now, read_json, runnable, write_json

LOCAL_COMFYUI = "http://127.0.0.1:8188"
NONE = ("none", "off", "no")


def config_dir() -> Path:
    if platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "si01"


def path() -> Path:
    return config_dir() / "have.json"


def load() -> dict:
    """The saved profile, or an empty one when `have` has not run yet."""
    return read_json(path(), default={})


def _answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "/system_stats", timeout=1.5) as res:
            return res.status == 200 and bool(json.loads(res.read() or b"{}"))
    except Exception:  # noqa: BLE001 - nothing answering is the normal case
        return False


# Where a ComfyUI on this computer listens when nobody named one: ComfyUI's own default, the desktop app's, then the
# ports a second or third copy takes
LOCAL_PORTS = (8188, 8000, *range(8189, 8200))


def _comfyui(address: str | None) -> tuple:
    """(the ComfyUI that answers, the others that answer too). With addresses named (comma separated, as
    $SI01_COMFYUI may hold several) only those are tried, and the first that answers is used; with none named, every
    usual port on this computer, in that order. ('', []) when none answers."""
    named = [x.strip().rstrip("/") for x in (address or "").split(",") if x.strip()]
    if named:
        return next((url for url in named if _answers(url)), ""), []
    found = [url for url in (f"http://127.0.0.1:{p}" for p in LOCAL_PORTS) if _answers(url)]
    return (found[0], found[1:]) if found else ("", [])


def _named_comfyui(args, last: dict) -> tuple:
    """(the ComfyUI address the person named, the one the profile keeps for the next run): --comfyui, else
    $SI01_COMFYUI (read again each run, so not kept), else the one given last time. '' when none is named, and
    --comfyui none forgets the one kept."""
    given = (getattr(args, "comfyui", None) or "").strip()
    kept = str(last.get("comfyui_named") or "").strip().rstrip("/")
    if given.lower() in NONE:
        return "", ""
    if given:
        return given.rstrip("/"), given.rstrip("/")
    env = (os.environ.get("SI01_COMFYUI") or "").strip()
    return (env.rstrip("/") if env else kept), kept


def _say_named(named: str) -> str:
    """The addresses named, for a sentence: one, or each of several."""
    found = [x.strip().rstrip("/") for x in named.split(",") if x.strip()]
    return found[0] if len(found) == 1 else ", ".join(found[:-1]) + " or " + found[-1]


AGENT_NAMES = {"claude-code": "Claude Code", "codex": "Codex", "grok-build": "Grok Build"}


def _agent() -> str:
    """The AI agent running this command, from a sign it sets on the commands it runs, never from an install or a
    setting of the person's (CODEX_MANAGED_BY_NPM, GROK_HOME and the like): Claude Code sets CLAUDECODE, and Codex
    sets CODEX_SANDBOX or CODEX_SANDBOX_NETWORK_DISABLED on a command in its sandbox. '' when it cannot tell: an
    agent then names itself once with have --agent."""
    env = os.environ
    if env.get("CLAUDECODE") or env.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude-code"
    if env.get("CODEX_SANDBOX") or env.get("CODEX_SANDBOX_NETWORK_DISABLED"):
        return "codex"
    return ""


def agent_id(name: str) -> str:
    """An agent's name as the routing table writes it: Grok Build is grok-build."""
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")


def agent_name(profile: dict | None = None) -> str:
    """The AI agent the kit is run by, for a person to read: the one running this command, else the one named with
    have --agent, as it was written. '' when neither says."""
    found = _agent()
    if found:
        return AGENT_NAMES[found]
    named = re.sub(r"\s+", " ", str((profile or {}).get("agent_named") or "")).strip()
    return AGENT_NAMES.get(agent_id(named), named)


def _unlocks(profile: dict) -> list:
    """Plain lines saying what the person can do now. The routing table refines this when it is present."""
    try:
        from . import tools  # written by the routing work; optional here
        lines = tools.unlocks(profile)
        if lines:
            return lines
    except (ImportError, AttributeError, Problem):
        pass
    have = {k for k, v in profile.get("keys", {}).items() if v != "none"}
    lines = ["Every stage works with no key: the kit writes a paste card for each still, take and line, you run it in "
             "the app and drop the file in the film's drop/ folder."]
    if "COMFY_API_KEY" in have:
        lines.append("Comfy key: stills, sheets and repairs (Seedream, GPT Image, Nano Banana, Grok Imagine), moving shots "
                     "(Seedance 2.5, Gemini Omni, MiniMax H3), sung shots (MiniMax H3), voices and sound effects (ElevenLabs).")
    if "ELEVENLABS_API_KEY" in have:
        lines.append("ElevenLabs key: voices, sound effects, music, and word timing for the song map.")
    if "FAL_KEY" in have:
        lines.append("fal key: many hosted models, including lip sync for a whole song from one picture.")
    if profile.get("comfyui"):
        lines.append(f"ComfyUI at {profile['comfyui']}: the kit can post its graphs there.")
    if not profile.get("ffmpeg", {}).get("path"):
        lines.append("Without ffmpeg there is no cut, words or delivery. " + media.install_hint())
    return lines


def _tool(name: str) -> str:
    """The ffmpeg or ffprobe the kit will run (media.tool's own lookup), or '' when there is none."""
    try:
        return media.tool(name)
    except Problem:
        return ""


def _no_certificates() -> bool:
    """macOS with Python from python.org before its Install Certificates step: no root certificate to check a hosted
    model's address against, so every request to one fails."""
    if platform.system() != "Darwin":
        return False
    try:
        found = ssl.get_default_verify_paths()
        if (found.cafile and os.path.isfile(found.cafile)) or (found.capath and os.path.isdir(found.capath)
                                                               and any(os.scandir(found.capath))):
            return False
        return not ssl.create_default_context().cert_store_stats().get("x509_ca")
    except (OSError, ssl.SSLError, ValueError):
        return False


def _short_paths_only() -> bool:
    """Windows without long paths turned on: a path past 260 characters fails."""
    if platform.system() != "Windows":
        return False
    try:
        import winreg  # noqa: PLC0415 - Windows only
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as key:
            return winreg.QueryValueEx(key, "LongPathsEnabled")[0] != 1
    except (ImportError, OSError):
        return True


def cmd_have(args) -> dict:
    ff = {"path": _tool("ffmpeg"), "ffprobe": _tool("ffprobe")}
    if ff["path"] and ff["ffprobe"]:
        try:
            enc, flt = media.encoders(), media.filters()
            ff.update({"libx264": "libx264" in enc, "aac": "aac" in enc, "libass": "subtitles" in flt or "ass" in flt,
                       "drawtext": "drawtext" in flt})
        except Problem:
            pass
    target = Path(args.film or ".").expanduser()
    free_gb = round(shutil.disk_usage(target if target.exists() else Path.home()).free / 1e9, 1)
    try:
        last = load()
    except Problem:
        last = {}
    last = last if isinstance(last, dict) else {}
    named, kept = _named_comfyui(args, last)
    comfyui, also = _comfyui(named)
    given = re.sub(r"\s+", " ", getattr(args, "agent", None) or "").strip()[:60]
    agent = "" if given.lower() in NONE else (given or str(last.get("agent_named") or "").strip())
    profile = {
        "checked": now(),
        "system": platform.system(),
        "python": platform.python_version(),
        "ffmpeg": ff,
        "free_gb": free_gb,
        "keys": {name: keys.where(name) for name in keys.NAMES},
        "comfyui": comfyui,
        "comfyui_named": kept,
        "agent": _agent() or agent_id(agent),
        "agent_named": agent,
        "apps": sorted(set((last.get("apps") or []) + [a.strip() for a in (getattr(args, "apps", "") or "").split(",") if a.strip()])),
    }
    write_json(path(), profile)
    problems, notes = [], []
    if sys.version_info < (3, 10):
        problems.append(f"Python {profile['python']} is too old: the kit needs 3.10 or newer.")
    if not ff["path"] or not ff["ffprobe"]:
        problems.append("ffmpeg is missing. " + media.install_hint())
    elif not ff.get("libx264"):
        problems.append("This ffmpeg has no libx264, so cuts cannot be encoded. Install a full build. " + media.install_hint())
    if ff.get("path") and not ff.get("libass") and not ff.get("drawtext"):
        problems.append("This ffmpeg can draw no text (no libass, no drawtext), so the words layer will not work. "
                        + media.install_hint())
    if free_gb < 5:
        problems.append(f"Only {free_gb} GB free: a film needs about 5 to 20 GB.")
    if named and not comfyui:
        notes.append(f"No ComfyUI answered at {_say_named(named)}, so the kit sends nothing to a ComfyUI (and never "
                     f"to another one in its place). Start it, or check the address and its port, then run: "
                     f"{runnable('si01.py have --comfyui ' + arg(named))}")
    if also:
        notes.append(f"A ComfyUI also answers at {', '.join(also)}. The kit uses {comfyui}; to use another one: "
                     f"{runnable('si01.py have --comfyui ' + also[0])}")
    if _no_certificates():
        notes.append("This Python has no root certificates yet, so every request to a hosted model would fail its "
                     "safety check. With Python from python.org, run Install Certificates.command once (in "
                     f"/Applications/Python {sys.version_info.major}.{sys.version_info.minor}/), then run have again. "
                     "Paste cards work without it.")
    if _short_paths_only():
        notes.append("Windows limits paths to 260 characters on this computer: keep films in a short folder such as "
                     "C:\\Films, or turn on long paths.")
    key_names = [n for n, w in profile["keys"].items() if w != "none"]
    lines = [f"Python {profile['python']} on {profile['system']}, ffmpeg {'found' if ff['path'] else 'missing'}, "
             f"{free_gb} GB free, keys: {', '.join(key_names) or 'none'}"
             + (f", ComfyUI at {profile['comfyui']}" if profile["comfyui"] else "")
             + (f", agent: {agent_name(profile)}" if agent_name(profile) else "") + "."]
    lines += problems + notes
    lines += [runnable(re.sub(r"( on this computer)+", " on this computer", u)) for u in _unlocks(profile)]
    lines.append(f"Saved what was found (never a key) in {path()}.")
    return done(profile, "\n".join(lines), "si01.py start \"TITLE\" --song FILE" if not problems else "", [path()])
