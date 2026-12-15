#!/usr/bin/env python3
"""Make the site's pictures and loops from masters (ffmpeg only).

    media.py poster SLUG SRC [--t SEC]            a film's poster, 1280x720
    media.py loop   SLUG SRC --start SEC [--dur 8]  a silent preview loop, 960x540, no audio track
    media.py still  SLUG ID SRC [--t SEC]         a gallery still: ID.webp (up to 1600 wide) and ID.s.webp (up to 720)
    media.py thumb  SLUG ID SRC [--t SEC]         a small picture beside a prompt: ID.s.webp only (up to 720 wide)
    media.py ref    NAME SRC [--crop W:H:X:Y]     a reference sheet: NAME.png and NAME.full.jpg at full size,
                                                  NAME.jpg (up to 1600 wide, for the skill) and the two web sizes

SRC is an image, or a video with --t. Each command prints the JSON object to
paste into the catalog. Films are never copied here whole: a poster, a silent
loop and stills only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "catalog" / "media"
SAFE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


def run(cmd: list[str]) -> None:
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        sys.exit(f"ffmpeg failed: {' '.join(cmd)}\n{done.stderr[-1500:]}")


def size(path: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "csv=p=0:s=x", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip().split("\n")[0]
    w, h = out.split("x")[:2]
    return int(w), int(h)


def name_ok(value: str, what: str) -> str:
    if not SAFE.match(value):
        sys.exit(f"{what} must be lowercase letters, digits, dot, dash or underscore: {value!r}")
    return value


def source(args) -> list[str]:
    src = Path(args.src)
    if not src.exists():
        sys.exit(f"no such file: {src}")
    seek = ["-ss", str(args.t)] if getattr(args, "t", None) is not None else []
    return ["ffmpeg", "-v", "error", "-y", *seek, "-i", str(src)]


def webp(args, out: Path, vf: str, quality: int = 84) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    run([*source(args), "-frames:v", "1", "-vf", vf, "-c:v", "libwebp", "-quality", str(quality),
         "-compression_level", "6", "-preset", "picture", str(out)])


def fit(width: int) -> str:
    # Never enlarge; keep even dimensions.
    return f"scale='min({width},iw)':-2:flags=lanczos"


def rel(path: Path) -> str:
    return "/media/" + path.relative_to(MEDIA).as_posix()


def cmd_poster(args) -> dict:
    out = MEDIA / "films" / name_ok(args.slug, "slug") / "poster.webp"
    webp(args, out, "scale=1280:720:force_original_aspect_ratio=increase:flags=lanczos,crop=1280:720", 86)
    w, h = size(out)
    return {"src": rel(out), "w": w, "h": h, "alt": ""}


def cmd_loop(args) -> dict:
    out = MEDIA / "films" / name_ok(args.slug, "slug") / "loop.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    src = Path(args.src)
    if not src.exists():
        sys.exit(f"no such file: {src}")
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(args.start), "-t", str(args.dur), "-i", str(src), "-an",
         "-vf", "scale=960:540:force_original_aspect_ratio=increase:flags=lanczos,crop=960:540,fps=24",
         "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", str(out)])
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True, check=True).stdout.split()
    if "audio" in streams:
        sys.exit("the loop has an audio track; it must be silent")
    return {"loop": rel(out), "bytes": out.stat().st_size, "seconds": args.dur}


def cmd_still(args) -> dict:
    folder = MEDIA / "films" / name_ok(args.slug, "slug")
    ident = name_ok(args.id, "id")
    big, small = folder / f"{ident}.webp", folder / f"{ident}.s.webp"
    webp(args, big, fit(1600))
    webp(args, small, fit(720), 80)
    w, h = size(big)
    tw, _ = size(small)
    return {"src": rel(big), "thumb": rel(small), "thumb_w": tw, "w": w, "h": h, "alt": ""}


def cmd_thumb(args) -> dict:
    folder = MEDIA / "films" / name_ok(args.slug, "slug")
    small = folder / f"{name_ok(args.id, 'id')}.s.webp"
    webp(args, small, fit(720), 80)
    w, h = size(small)
    return {"src": rel(small), "w": w, "h": h}


def cmd_ref(args) -> dict:
    folder = MEDIA / "refs"
    name = name_ok(args.name, "name")
    folder.mkdir(parents=True, exist_ok=True)
    crop = f"crop={args.crop}," if args.crop else ""
    full = folder / f"{name}.png"
    run([*source(args), "-frames:v", "1", "-vf", f"{crop}null", "-c:v", "png", "-compression_level", "9", str(full)])
    big, small = folder / f"{name}.webp", folder / f"{name}.s.webp"
    args_full = argparse.Namespace(src=str(full), t=None)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(full), "-frames:v", "1", "-vf", fit(1600), "-q:v", "2",
         str(folder / f"{name}.jpg")])
    run(["ffmpeg", "-v", "error", "-y", "-i", str(full), "-frames:v", "1", "-q:v", "1", "-qmin", "1",
         str(folder / f"{name}.full.jpg")])
    webp(args_full, big, fit(1600), 88)
    webp(args_full, small, fit(720), 82)
    w, h = size(big)
    tw, _ = size(small)
    fw, fh = size(full)
    return {"image": {"src": rel(big), "thumb": rel(small), "thumb_w": tw, "w": w, "h": h, "alt": ""},
            "download": rel(full), "full_w": fw, "full_h": fh, "bytes": full.stat().st_size}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("poster"); p.add_argument("slug"); p.add_argument("src"); p.add_argument("--t", type=float)
    p = sub.add_parser("loop"); p.add_argument("slug"); p.add_argument("src")
    p.add_argument("--start", type=float, required=True); p.add_argument("--dur", type=float, default=8.0)
    p = sub.add_parser("still"); p.add_argument("slug"); p.add_argument("id"); p.add_argument("src"); p.add_argument("--t", type=float)
    p = sub.add_parser("thumb"); p.add_argument("slug"); p.add_argument("id"); p.add_argument("src"); p.add_argument("--t", type=float)
    p = sub.add_parser("ref"); p.add_argument("name"); p.add_argument("src"); p.add_argument("--t", type=float)
    p.add_argument("--crop", help="ffmpeg crop: W:H:X:Y")
    args = ap.parse_args()
    result = {"poster": cmd_poster, "loop": cmd_loop, "still": cmd_still, "thumb": cmd_thumb, "ref": cmd_ref}[args.cmd](args)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
