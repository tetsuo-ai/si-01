"""media: the rules every module follows when it hands ffmpeg a path or a text file, checked offline with real ffmpeg.

One escaper for a path inside a filter graph, measured through both of ffmpeg's parse levels on folders named with an
apostrophe, a colon, a comma, a semicolon and brackets, and on a Windows path written the Windows way; text files with
\\n line ends whatever the system writes; a font copied into a work folder under a short ASCII name, so text is
drawn from a folder spelled in other letters; the keg-only ffmpeg-full found on a Mac before a plain ffmpeg on PATH,
and the install hint that names it; a run that never reads the terminal, starts in its folder, and says plainly when
a program cannot start; and the plain sentence for an ffmpeg that cannot draw text.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path, PureWindowsPath

import fixtures


def _bright(path: Path) -> int:
    """How many pixels of a small picture are bright: drawn white text on black."""
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True)
    return sum(1 for v in res.stdout if v > 128)


def run():
    from si01kit import checks, media
    from si01kit.out import Problem

    # ---- the one escaper: a value comes back whole through ffmpeg's option parser and its graph parser
    assert media.filter_value(PureWindowsPath(r"C:\Users\Ann Smith\it's [1], a; b.ttf")) == \
        "\\'C:/Users/Ann Smith/it\\'\\\\\\'\\'s \\[1\\]\\, a\\; b.ttf\\'"
    assert media.filter_value(PureWindowsPath(r"\\server\share\f.ttf")).startswith("\\'//server/share/")
    assert media.filter_value("a\\b'c", path=False) == "\\'a\\\\b\\'\\\\\\'\\'c\\'", "text keeps its backslash"
    work = fixtures.workdir("media")
    try:
        font = checks.font_file("mono")
        if font is not None and "drawtext" in media.filters():
            odd = work / "Tom's songs: [one], two; three"
            odd.mkdir()
            shutil.copyfile(font, odd / "label font.ttf")
            media.write_text(odd / "label.txt", "SEEN")
            out = work / "escaped.png"
            media.ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=320x120:d=1", "-vf",
                          f"drawtext=fontfile={media.filter_value(odd / 'label font.ttf')}:textfile="
                          f"{media.filter_value(odd / 'label.txt')}:expansion=none:fontsize=60:fontcolor=white:x=10:y=20",
                          "-frames:v", "1", "-update", "1", str(out)], what="drawing through odd folder names")
            assert _bright(out) > 300, "the label should be drawn from a folder with every separator in its name"

            # ---- the work folder: a font under a folder spelled in other letters, copied in under an ASCII name
            far = work / "José 日本 ünï"
            far.mkdir()
            shutil.copyfile(font, far / "Läbel Fönt.ttf")
            run_in = work / "run"
            run_in.mkdir()
            name = media.font_in(run_in, far / "Läbel Fönt.ttf")
            assert name and name.isascii() and (run_in / name).is_file(), name
            assert media.font_in(run_in, far / "Läbel Fönt.ttf") == name, "the same font is copied once"
            assert media.font_in(run_in, far / "missing.ttf") == "" and media.font_in(run_in, None) == ""
            media.write_text(run_in / "t.txt", "SEEN")
            out2 = work / "in work.png"
            media.ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=320x120:d=1", "-vf",
                          f"drawtext=fontfile={name}:textfile=t.txt:expansion=none:fontsize=60:fontcolor=white:x=10:y=20",
                          "-frames:v", "1", "-update", "1", os.path.abspath(out2)], what="drawing in a work folder",
                         cwd=run_in)
            assert _bright(out2) > 300, "text drawn inside the work folder by short names"
            sub = media.fonts_in(run_in, font.parent)
            assert sub == "fonts" and all(f.name.isascii() for f in (run_in / "fonts").iterdir()), sub
            assert media.fonts_in(run_in, work / "no such folder") == ""

        # ---- text files ffmpeg reads: \n line ends, even where Python writes \r\n by default
        real = Path.write_text

        def crlf(self, data, encoding=None, errors=None, newline=None):
            return real(self, data.replace("\n", "\r\n") if newline is None else data, encoding=encoding,
                        errors=errors, newline=newline)

        Path.write_text = crlf
        try:
            media.write_text(work / "lines.txt", "one\ntwo\n")
        finally:
            Path.write_text = real
        assert (work / "lines.txt").read_bytes() == b"one\ntwo\n", (work / "lines.txt").read_bytes()

        # ---- a run: never the terminal's input, inside its folder when asked, and a plain sentence when it cannot start
        res = media.run([sys.executable, "-I", "-c", "import os, sys; print(len(sys.stdin.read()), os.getcwd())"],
                        what="a child", cwd=work)
        said = res.stdout.decode().split(None, 1)
        assert said[0] == "0" and Path(said[1].strip()).resolve() == work.resolve(), said
        try:
            media.run([str(work / "no-such-program")], what="a program that is not there")
            raise AssertionError("a program that cannot start must be a Problem")
        except Problem as exc:
            assert "a program that is not there could not start" in str(exc), exc

        # ---- a Mac: Homebrew's ffmpeg-full is keg-only, so the kit looks in the keg before PATH
        keg = work / "keg"
        keg.mkdir()
        fake = keg / "ffmpeg"
        fake.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        real_system, real_kegs = media.platform.system, media.KEGS
        prefix = os.environ.pop("HOMEBREW_PREFIX", None)
        try:
            media.platform.system = lambda: "Darwin"
            media.KEGS = (str(keg),)
            media.tool.cache_clear()
            assert media.tool("ffmpeg") == str(fake), "ffmpeg-full in its keg comes before a plain ffmpeg on PATH"
            assert "brew install ffmpeg-full" in media.install_hint() and "libass" in media.install_hint()
            media.KEGS = (str(work / "empty"),)
            media.tool.cache_clear()
            assert media.tool("ffmpeg") == shutil.which("ffmpeg"), "with no keg, PATH as before"
            media.platform.system = lambda: "Windows"
            assert "winget install Gyan.FFmpeg" in media.install_hint()
        finally:
            media.platform.system, media.KEGS = real_system, real_kegs
            if prefix is not None:
                os.environ["HOMEBREW_PREFIX"] = prefix
            media.tool.cache_clear()

        # ---- an ffmpeg that cannot draw text says so plainly, with how to get one that can
        real_filters = media.filters
        try:
            media.filters = lambda: frozenset({"scale", "crop"})
            assert not media.can_draw_text() and media.text_filters() == {"libass": False, "drawtext": False}
            said = media.no_text("the words cannot be drawn")
            assert said.startswith("This ffmpeg cannot draw text (it was built without libass and freetype")
            assert "so the words cannot be drawn." in said and media.install_hint() in said, said
        finally:
            media.filters = real_filters
    finally:
        fixtures.cleanup(work)
