"""Made-up media for the offline tests: a click-track song, coloured stills, takes with known faults, a film folder.

Everything is generated with ffmpeg into a temporary folder; nothing is downloaded and nothing is sent anywhere.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
# In the source tree (kit/src) there is no data/ folder: use the data of the last built plugin.
if not (SCRIPTS.parent / "data").is_dir():
    import os as _os
    _built = SCRIPTS.parents[1] / "plugins" / "si-01" / "skills" / "si-01" / "data"
    if _built.is_dir():
        _os.environ.setdefault("SI01_DATA", str(_built))

BPM = 120.0
SONG_SECONDS = 16.0


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], check=True)


def workdir(name: str) -> Path:
    d = Path(tempfile.mkdtemp(prefix=f"si01-test-{name}-"))
    return d


def song(folder: Path, seconds: float = SONG_SECONDS, bpm: float = BPM) -> Path:
    """A song with a click on every beat (louder on the first of each bar) over a soft tone."""
    beat = 60.0 / bpm
    out = folder / "song.wav"
    expr = (f"if(lt(mod(t,{beat}),0.02),(if(lt(mod(t,{beat * 4}),0.02),0.9,0.5))*sin(2*PI*1500*t),0)"
            f"+0.08*sin(2*PI*220*t)")
    ffmpeg("-f", "lavfi", "-i", f"aevalsrc='{expr}':s=48000:d={seconds}", "-ac", "2", out)
    return out


def still(folder: Path, name: str, colour: str = "steelblue", size: str = "1920x1080") -> Path:
    out = folder / name
    ffmpeg("-f", "lavfi", "-i", f"color=c={colour}:s={size}:d=1", "-frames:v", "1", out)
    return out


def clear_still(folder: Path, name: str) -> Path:
    """A picture whose every pixel is see-through, over hidden white: the cut shows it black."""
    out = folder / name
    ffmpeg("-f", "lavfi", "-i", "color=c=white:s=640x360:d=1,format=rgba,colorchannelmixer=aa=0", "-frames:v", "1", out)
    return out


def brightness(picture) -> int:
    """The middle brightness of a picture (a file, or its bytes), 0 to 255."""
    data = picture if isinstance(picture, (bytes, bytearray)) else Path(picture).read_bytes()
    res = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-frames:v", "1", "-vf",
                          "scale=1:1:flags=area,format=gray", "-f", "rawvideo", "pipe:1"], input=data, check=True,
                         stdout=subprocess.PIPE)
    return res.stdout[0]


def take(folder: Path, name: str, seconds: float = 4.0, fps: int = 24, held_from: int | None = None,
         audio_from: Path | None = None, audio_lag: float = 0.0, size: str = "1280x720") -> Path:
    """A moving test pattern. held_from repeats one frame from that frame on (a frozen tail). audio_from lays a
    piece of a song under it, delayed by audio_lag seconds, so a lag check has a known answer."""
    out = folder / name
    vf = f"testsrc2=s={size}:r={fps}:d={seconds}"
    args = ["-f", "lavfi", "-i", vf]
    filters = []
    if held_from is not None:
        filters.append(f"[0:v]select='lt(n\\,{held_from})+eq(n\\,{held_from})',setpts=N/{fps}/TB,"
                       f"tpad=stop_mode=clone:stop_duration={seconds}[v]")
    if audio_from is not None:
        args += ["-i", str(audio_from)]
        ms = int(round(audio_lag * 1000))
        filters.append(f"[1:a]adelay={ms}|{ms},atrim=0:{seconds}[a]" if ms > 0 else f"[1:a]atrim=0:{seconds}[a]")
    if filters:
        args += ["-filter_complex", ";".join(filters)]
        args += ["-map", "[v]" if held_from is not None else "0:v"]
        if audio_from is not None:
            args += ["-map", "[a]", "-c:a", "aac"]
    args += ["-t", str(seconds), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), out]
    ffmpeg(*args)
    return out


def song_map(seconds: float = SONG_SECONDS, bpm: float = BPM) -> dict:
    beat = 60.0 / bpm
    beats = [round(i * beat, 3) for i in range(int(seconds / beat))]
    words = [{"w": w, "start": round(1.0 + i * 0.5, 3), "end": round(1.4 + i * 0.5, 3), "line": 0}
             for i, w in enumerate("hello world I saw the worst of you".split())]
    return {"source": "grid", "duration": seconds, "bpm": bpm, "beats": beats, "downbeats": beats[::4],
            "sections": [{"name": "verse 1", "start": 0.0, "end": seconds / 2}, {"name": "chorus", "start": seconds / 2, "end": seconds}],
            "lines": [{"text": "hello world I saw the worst of you", "start": 1.0, "end": 4.9}],
            "words": words}


def film(name: str = "film", shots: int = 4) -> Path:
    """A whole film folder made through the kit's own start command, with a map, a board and picks."""
    from si01kit import film as film_mod

    base = workdir(name)
    src = song(base)
    (base / "lyrics.txt").write_text("hello world I saw the worst of you\n", encoding="utf-8")

    class A:  # the parsed arguments start expects
        title = name
        song = str(src)
        lyrics = str(base / "lyrics.txt")
        dir = str(base)
        film = None

    folder = Path(film_mod.cmd_start(A)["result"]["folder"])
    (folder / "song" / "map.json").write_text(json.dumps(song_map()), encoding="utf-8")
    data = json.loads((folder / "film.json").read_text())
    step = SONG_SECONDS / shots
    data["shots"] = []
    for i in range(shots):
        sid = f"s{i + 1:02d}"
        st = still(folder / "stills", f"{sid}.png", ["steelblue", "darkred", "seagreen", "goldenrod"][i % 4])
        tk = take(folder / "takes", f"{sid}.mp4", seconds=step + 0.5)
        data["shots"].append({"id": sid, "start": round(i * step, 3), "end": round((i + 1) * step, 3), "kind": "shot",
                              "section": "", "scene": f"test scene {i + 1}", "action": "", "camera": "hold", "line": "",
                              "cast": ["si01"], "place": "", "still": f"stills/{st.name}", "take": f"takes/{tk.name}",
                              "enter": 0, "keep_audio": False})
    (folder / "film.json").write_text(json.dumps(data, indent=1))
    return folder


def cleanup(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
