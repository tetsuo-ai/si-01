"""ffmpeg and ffprobe, wrapped: finding them, running them, and reading what a file holds.

The rules every module follows when it hands ffmpeg a path or a text file are kept here, so they hold on Windows and
macOS as they do on Linux:

- filter_value(path) writes a path as one option value inside a filter graph, escaped for both of ffmpeg's parse
  levels (the option parser splits on colons, the graph parser on commas, semicolons and brackets, and both read
  quotes and backslashes), so drive letters, backslashes, colons, quotes and apostrophes all survive.
- write_text(path, text) writes a text file ffmpeg or libass reads in UTF-8 with \\n line ends on every system:
  Windows' \\r\\n breaks a drawtext line twice.
- Text is drawn by an ffmpeg that runs inside its own work folder (run(..., cwd=work)) and names its fonts and text
  files there by short ASCII names (font_in, fonts_in). On Windows FreeType opens a font through the system's code
  page, so a font under a user folder spelled in other letters (C:\\Users\\José) would not open by its full path.
- can_draw_text() and no_text(what) say plainly when this ffmpeg cannot draw text, and how to get one that can.
"""

from __future__ import annotations

import array
import functools
import json
import os
import platform
import re
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path, PurePath

from .out import Problem

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv")
AUDIO_EXT = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus")
FONT_EXT = (".ttf", ".otf", ".ttc", ".woff2", ".woff")
# Homebrew's ffmpeg-full (formulae.brew.sh, read 2026-11-28: 9.1, with libass, freetype, fontconfig and harfbuzz) is
# keg-only, so it is never on PATH by itself; its plain ffmpeg formula has none of the four and cannot draw text.
KEGS = ("/opt/homebrew/opt/ffmpeg-full/bin", "/usr/local/opt/ffmpeg-full/bin")


def install_hint() -> str:
    system = platform.system()
    if system == "Windows":
        return "Install it with: winget install Gyan.FFmpeg   (then open a new terminal)"
    if system == "Darwin":
        return ("Install it with: brew install ffmpeg-full   (Homebrew's plain ffmpeg has no libass or freetype, so it "
                "cannot draw the words; ffmpeg-full has both, and the kit finds it by itself)")
    return "Install it with: sudo apt install ffmpeg   (or your system's package manager)"


def _kegs(name: str) -> list:
    """Homebrew's ffmpeg-full on a Mac, which the kit uses before a plain ffmpeg on PATH."""
    if platform.system() != "Darwin":
        return []
    dirs = list(KEGS)
    prefix = os.environ.get("HOMEBREW_PREFIX", "").strip()
    if prefix:
        dirs.insert(0, str(Path(prefix) / "opt" / "ffmpeg-full" / "bin"))
    return [Path(d) / name for d in dirs]


def _winget(name: str) -> list:
    """winget's own copies on Windows, for a terminal or an agent started before the install put them on PATH."""
    if platform.system() != "Windows":
        return []
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Microsoft" / "WinGet"
    found = [base / "Links" / f"{name}.exe"]
    try:
        found += sorted(base.glob(f"Packages/Gyan.FFmpeg*/*/bin/{name}.exe"), reverse=True)
    except OSError:
        pass
    return found


@functools.lru_cache(maxsize=None)
def tool(name: str) -> str:
    """Where ffmpeg or ffprobe is: Homebrew's ffmpeg-full first on a Mac, then PATH, then winget's copies on
    Windows."""
    for p in _kegs(name):
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    path = shutil.which(name)
    if path:
        return path
    for p in _winget(name):
        if p.is_file():
            return str(p)
    raise Problem(f"{name} is not installed. {install_hint()}")


def run(cmd: list, timeout: float | None = None, what: str = "ffmpeg", capture: bool = True,
        cwd=None) -> subprocess.CompletedProcess:
    """Run a media command. A failure becomes a Problem with the end of its error output. ffmpeg never reads the
    terminal (a key pressed during a long encode would reach it), and with cwd it runs inside that folder, so its
    filters can name their files there by short relative names."""
    cmd = [str(c) for c in cmd]
    if cmd[0] in ("ffmpeg", "ffprobe"):
        cmd[0] = tool(cmd[0])
    try:
        res = subprocess.run(cmd, capture_output=capture, timeout=timeout, stdin=subprocess.DEVNULL,
                             cwd=None if cwd is None else str(cwd))
    except subprocess.TimeoutExpired:
        raise Problem(f"{what} took longer than {timeout:.0f} s and was stopped.")
    except OSError as exc:  # it could not start: a command line too long for Windows, a work folder that is gone
        raise Problem(f"{what} could not start: {exc}")
    if res.returncode != 0:
        tail = (res.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-4:]
        raise Problem(f"{what} failed: " + " / ".join(tail))
    return res


def ffmpeg(args: list, timeout: float | None = None, what: str = "ffmpeg", cwd=None) -> subprocess.CompletedProcess:
    return run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + list(args), timeout=timeout, what=what, cwd=cwd)


# ------------------------------------------------------------------ paths and text files that ffmpeg reads

def filter_value(value, path: bool = True) -> str:
    """One option value inside an ffmpeg filter graph, so both of ffmpeg's parse levels give it back whole: quoted
    for the option parser, then every quote, backslash, comma, semicolon and bracket escaped for the graph parser.
    A path gets forward slashes, which ffmpeg takes on every system (C:/Users/... and //server/share/...); with
    path=False the value is any text and is kept as it is."""
    text = PurePath(value).as_posix() if path else str(value)
    quoted = "'" + text.replace("'", "'\\''") + "'"
    return "".join("\\" + c if c in "\\'[],;" else c for c in quoted)


def write_text(path, text: str) -> Path:
    """A text file that ffmpeg or libass reads: UTF-8, and \\n line ends on every system."""
    p = Path(path)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def _ascii_name(stem: str, suffix: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-") or "font"
    tail = suffix.lower() if re.fullmatch(r"\.[a-z0-9]{1,5}", suffix.lower()) else ".ttf"
    return clean[:40] + tail


def font_in(work, font, name: str = "") -> str:
    """Copy a font into the work folder under a short ASCII name, and give that name, for an ffmpeg run inside the
    folder (fontfile=NAME). '' when there is no font or it cannot be copied."""
    if not font:
        return ""
    src = Path(font)
    if not src.is_file():
        return ""
    target = _ascii_name(Path(name).stem if name else src.stem, Path(name).suffix if name else src.suffix)
    dest = Path(work) / target
    try:
        if not (dest.is_file() and dest.stat().st_size == src.stat().st_size):
            shutil.copyfile(src, dest)
    except OSError:
        return ""
    return target


def fonts_in(work, folder, sub: str = "fonts") -> str:
    """Copy every font of a folder into work/SUB under ASCII names, for libass's fontsdir=SUB in an ffmpeg run
    inside the work folder (libass reads each font's own family name, not its file name). '' when none is there."""
    if not folder or not Path(folder).is_dir():
        return ""
    dest = Path(work) / sub
    copied = 0
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for k, f in enumerate(sorted(Path(folder).iterdir())):
            if f.is_file() and f.suffix.lower() in FONT_EXT and not f.name.startswith("."):
                shutil.copyfile(f, dest / _ascii_name(f"font-{k:02d}", f.suffix))
                copied += 1
    except OSError:
        return ""
    return sub if copied else ""


# ------------------------------------------------------------------ what this ffmpeg can draw text with

def text_filters() -> dict:
    """{"libass": the subtitles filter, "drawtext": the drawtext filter}: what this ffmpeg draws text with."""
    have = filters()
    return {"libass": "subtitles" in have, "drawtext": "drawtext" in have}


def can_draw_text() -> bool:
    return any(text_filters().values())


def no_text(what: str = "", need: str = "") -> str:
    """The plain sentence for an ffmpeg that cannot draw text, with what is lost and how to get one that can. need:
    "drawtext" where only that filter will do (the labels of the cut's review copy and cards, the check strips and the
    board), so an ffmpeg with libass and no drawtext is not sent looking for fonts."""
    lost = f", so {what}" if what else ""
    if need == "drawtext" and can_draw_text() and not text_filters()["drawtext"]:
        return f"This ffmpeg has no drawtext filter{lost}. {install_hint()}"
    if can_draw_text():  # the filters are there, but no font they can open
        return f"This ffmpeg could not draw text with any font it can open{lost}. {install_hint()}"
    return (f"This ffmpeg cannot draw text (it was built without libass and freetype: no subtitles filter and no "
            f"drawtext){lost}. {install_hint()}")


# ------------------------------------------------------------------ reading files

def probe(path) -> dict:
    p = Path(path)
    if not p.exists():
        raise Problem(f"{p} does not exist.")
    res = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(p)],
              what=f"reading {p.name}")
    return json.loads(res.stdout or b"{}")


def _rate(text: str) -> float:
    try:
        return float(Fraction(text)) if text and text != "0/0" else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0


def info(path) -> dict:
    """The facts a check needs about a picture, a take or a song."""
    data = probe(path)
    fmt = data.get("format", {})
    out = {"file": str(path), "duration": float(fmt.get("duration") or 0.0), "format": fmt.get("format_name", ""),
           "tags": fmt.get("tags", {}), "has_video": False, "has_audio": False}
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and not out["has_video"]:
            fps = _rate(s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/0")
            frames = int(s.get("nb_frames") or 0) if str(s.get("nb_frames") or "").isdigit() else 0
            out.update({"has_video": True, "width": int(s.get("width") or 0), "height": int(s.get("height") or 0),
                        "fps": round(fps, 3), "frames": frames, "vcodec": s.get("codec_name", ""),
                        "profile": s.get("profile", ""), "pix_fmt": s.get("pix_fmt", ""),
                        "color_space": s.get("color_space", ""), "color_primaries": s.get("color_primaries", ""),
                        "color_transfer": s.get("color_transfer", ""),
                        "vduration": float(s.get("duration") or 0.0)})
        elif s.get("codec_type") == "audio" and not out["has_audio"]:
            out.update({"has_audio": True, "acodec": s.get("codec_name", ""), "sample_rate": int(s.get("sample_rate") or 0),
                        "channels": int(s.get("channels") or 0), "aprofile": s.get("profile", ""),
                        "aduration": float(s.get("duration") or 0.0)})
    return out


def count_frames(path) -> int:
    """Frames by decoding, for files whose header does not say."""
    res = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
               "stream=nb_read_frames", "-of", "csv=p=0", str(path)], what=f"counting frames of {Path(path).name}")
    text = (res.stdout or b"").decode().strip().split(",")[0]
    return int(text) if text.isdigit() else 0


def pcm(path, rate: int = 8000, start: float | None = None, duration: float | None = None, stream: str = "a:0") -> array.array:
    """Mono 16-bit samples, decoded by ffmpeg, as an array of ints."""
    args = []
    if start is not None:
        args += ["-ss", f"{start:.3f}"]
    args += ["-i", str(path)]
    if duration is not None:
        args += ["-t", f"{duration:.3f}"]
    args += ["-map", stream, "-ac", "1", "-ar", str(rate), "-f", "s16le", "-acodec", "pcm_s16le", "-"]
    res = run(["ffmpeg", "-hide_banner", "-loglevel", "error"] + args, what=f"decoding {Path(path).name}")
    samples = array.array("h")
    samples.frombytes(res.stdout[: len(res.stdout) // 2 * 2])
    return samples


@functools.lru_cache(maxsize=None)
def encoders() -> frozenset:
    res = run(["ffmpeg", "-hide_banner", "-encoders"], what="listing ffmpeg encoders")
    names = set()
    for line in (res.stdout or b"").decode("utf-8", "replace").splitlines():
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 6 and parts[0][0] in "VAS":
            names.add(parts[1])
    return frozenset(names)


@functools.lru_cache(maxsize=None)
def filters() -> frozenset:
    res = run(["ffmpeg", "-hide_banner", "-filters"], what="listing ffmpeg filters")
    names = set()
    for line in (res.stdout or b"").decode("utf-8", "replace").splitlines():
        parts = line.split()
        if len(parts) >= 3 and len(parts[0]) == 3:
            names.add(parts[1])
    return frozenset(names)


def x264(crf: int = 16, preset: str = "slow", fps: int | None = None) -> list:
    """The one H.264 setting the kit encodes with: High profile, 4:2:0, tagged BT.709, index at the front."""
    args = ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart"]
    if fps:
        args += ["-r", str(fps)]
    return args


def aac() -> list:
    return ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]


def strip_meta() -> list:
    """Never carry the source's tags (titles, comments, tool notes) into a file we write."""
    return ["-map_metadata", "-1", "-map_chapters", "-1"]
