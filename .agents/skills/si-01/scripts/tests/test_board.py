"""The board sheet: board.html with a card for every shot (its picture as the cut frames it, its times, kind, words
and scene), the board as pictures for an agent, every missing and stale pick named with its reason, notes for a pick
made after the cut, a cropped still and an unused take, thumbnails kept between runs and dropped when no card uses
them, a page that needs no network and prints, --open, and an empty board refused."""

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

import fixtures


class Args:
    def __init__(self, **kw):
        self.film = None
        self.open = False
        self.__dict__.update(kw)


def run():
    from si01kit import board, film, media
    from si01kit.out import Problem

    folder = fixtures.film("board-test", shots=4)
    try:
        f = str(folder)
        data = film.load(folder)
        s01, s02, s03, s04 = data["shots"]
        orders, stills, takes = folder / "orders", folder / "stills", folder / "takes"

        def order(oid, stage, shot, prompt, attach=()):
            (orders / f"{oid}.json").write_text(json.dumps({"id": oid, "stage": stage, "shot": shot, "prompt": prompt,
                                                            "attach": list(attach)}), encoding="utf-8")

        def made(path, oid, stage):  # the record make writes beside each file it saves
            path.with_suffix(".json").write_text(json.dumps({"order": oid, "stage": stage}), encoding="utf-8")

        # s01: its take was made from an older still
        order("tk-s01-01", "take", "s01", "test scene 1. She stands.", [{"file": "stills/old.png", "role": "first_frame"}])
        made(takes / "s01.mp4", "tk-s01-01", "take")
        # s02: a sung shot with a plain take
        s02["kind"] = "sung"
        made(takes / "s02.mp4", "tk-s02-01", "take")
        # s03: its still is gone, and its take is too short from frame 24 (4 s + 1 s against 4.5 s)
        (stills / "s03.png").unlink()
        s03["enter"] = 24
        # s04: a still shot with a take; its scene was written again after its still was ordered; a square still;
        # and the board ends a second before the song does
        s04.update({"kind": "still", "end": 15.0})
        fixtures.still(stills, "s04.png", "goldenrod", size="1080x1080")
        order("st-s04-01", "still", "s04", "SI-01 in an old scene that is no longer on the board.")
        made(stills / "s04.png", "st-s04-01", "still")
        film.save(folder, data)
        # every pick is older than the cut, and the person said yes to them; then s02 gets a new still
        past = time.time() - 100
        for p in list(stills.iterdir()) + list(takes.iterdir()):
            os.utime(p, (past, past))
        (folder / "cut" / "cut.mp4").write_bytes(b"")
        os.utime(folder / "cut" / "cut.mp4", (past + 50, past + 50))

        class Lock:
            name, film = "picks", f

        film.cmd_lock(Lock)
        shutil.copyfile(stills / "s01.png", stills / "s02 new.png")
        data = film.load(folder)
        film.shot(data, "s02")["still"] = "stills/s02 new.png"
        film.save(folder, data)

        # a still whose parts are see-through is drawn as the cut shows it: black there
        seen = {"id": "clear", "still": film.rel(folder, fixtures.clear_still(stills, "clear.png")), "take": "", "enter": 0,
                "kind": "still", "start": 0.0, "end": 1.0}
        board._pictures(folder, seen, (1920, 1080), "24/1", 24.0, set(), [])
        assert fixtures.brightness(seen["pic"]) < 12, seen
        shutil.rmtree(folder / "board")
        (stills / "clear.png").unlink()

        res = board.cmd_board(Args(film=f))
        r = res["result"]
        assert r["board"] == "board.html" and r["pictures"] == ["board/board-1.jpg"], r
        assert (r["shots"], r["stills"], r["takes"], r["moving"]) == (4, 3, 3, 3), r
        assert r["missing"] == {"s03": ["its still stills/s03.png is not there; pick it again"]}, r["missing"]
        stale = r["stale"]
        assert sorted(stale) == ["s01", "s02", "s03", "s04"], stale
        assert stale["s01"] == ["its take was made from stills/old.png, and its still is now stills/s01.png"], stale
        assert any("made as a plain take" in m and "the shot is sung" in m for m in stale["s02"]), stale
        assert any("changed after the person's yes on the picks" in m for m in stale["s02"]), stale
        assert stale["s03"] == ["its take runs 4.50 s and the shot needs 5.00 s from frame 24: the cut holds its last "
                                "frame"], stale
        assert stale["s04"] == ["its scene changed after its still (st-s04-01) was ordered"], stale
        notes = r["notes"]
        assert notes["s02"] == ["its still was picked after cut/cut.mp4 was made: cut again"], notes
        assert "the cut crops 44% of its still (1080x1080)" in notes["s04"], notes
        assert any("still shot" in m for m in notes["s04"]) and "s01" not in notes, notes
        assert r["board_notes"] == ["No shot from 0:15.00 to the song's end at 0:16.00."], r["board_notes"]
        for words in ("Missing: s03", "Stale: s01", "board/board-1.jpg", "board.html"):
            assert words in res["line"], (words, res["line"])
        assert chr(0x2014) not in res["line"], "no em dashes"
        assert (folder / "notes.md").read_text(encoding="utf-8").count("Board sheet:") == 1

        # another page (the studio) reads a shot's marks through _marks, with the yes as film.json holds it: it gets
        # the sheet's answer, and nothing about the yes while the yes still covers the picks
        data = film.load(folder)
        held_yes = {"files": set(data["locks"]["picks"]["files"]), "at": board._when(data["locks"]["picks"]["at"])}
        for sid, still, take in (("s02", "stills/s02 new.png", "takes/s02.mp4"), ("s01", "stills/s01.png", "takes/s01.mp4")):
            s = film.shot(data, sid)
            card = {"id": sid, "kind": s["kind"], "start": s["start"], "end": s["end"], "still": still, "take": take,
                    "enter": 0}
            approved = [m for m in board._marks(folder, data, s, card, {}, 24.0, None, held_yes) if m[1] == "not approved"]
            assert approved == ([("stale", "not approved", "its still changed after the person's yes on the picks")]
                                if sid == "s02" else []), (sid, approved)

        # the page: a card per shot with its marks, pictures by relative path that are there, no script, no network
        page = (folder / "board.html").read_text(encoding="utf-8")
        for sid in ("s01", "s02", "s03", "s04"):
            assert f'id="{sid}"' in page, sid
        for short in ("old still", "wrong kind", "not approved", "still gone", "too short", "scene changed",
                      "after the cut", "cropped", "take unused"):
            assert f">{short}</span>" in page, short
        assert "<script" not in page and not re.search(r'(?:src|href)="(?:https?:)?//', page), "no network"
        assert "@media print" in page and "@page" in page and "font/ttf;base64" in page
        assert '<h2>verse 1</h2>' in page and '<h2>chorus</h2>' in page
        srcs = re.findall(r'src="([^"]+)"', page)
        assert len(srcs) == 4 + 3 and all((folder / s.replace("%20", " ")).is_file() for s in srcs), srcs
        assert 'href="stills/s02%20new.png"' in page, "a name with a space is linked whole"
        quoted = page.replace("&ldquo;", '"').replace("&rdquo;", '"')
        assert '"hello world I saw the worst"' in quoted and '"of you"' in quoted, "each shot's own sung words"

        # the pictures: each card's (s03 shows its take's frame at enter), three frames of each moving shot's take,
        # and the board drawn for an agent
        pics = folder / "board"
        names = sorted(p.name for p in pics.iterdir())
        assert [n.rsplit("-", 1)[0] for n in names] == ["board", "s01-still", "s01-take", "s02-still", "s02-take",
                                                        "s03-frame", "s03-take", "s04-still"], names
        three = media.info(next(pics.glob("s01-take-*.jpg")))
        assert (three["width"], three["height"]) == (3 * board.TAKE_W + 2 * 4, 180), three
        sheet = media.info(pics / "board-1.jpg")
        cols, rows, tile_w, pic_h = board._sheet_layout(1920, 1080)
        assert (cols, rows) == (3, 3) and sheet["width"] == board.SHEET_W, sheet
        assert sheet["height"] == board.SHEET_HEAD + 2 * board.SHEET_MARGIN + 2 * (pic_h + board.SHEET_BAND) + board.SHEET_PAD
        assert board._sheet_layout(1080, 1920)[:2] == (5, 2), "a tall film: five shots a row"

        # a second run reuses every thumbnail; a new pick replaces its own and the old one goes; a file of the
        # person's own in board/ stays
        (pics / "my notes.txt").write_text("mine", encoding="utf-8")
        before = {p.name: p.stat().st_mtime_ns for p in pics.glob("s0*.jpg")}
        board.cmd_board(Args(film=f))
        assert {p.name: p.stat().st_mtime_ns for p in pics.glob("s0*.jpg")} == before
        fixtures.still(stills, "s01-alt.png", "darkviolet")
        data = film.load(folder)
        film.shot(data, "s01")["still"] = "stills/s01-alt.png"
        film.save(folder, data)
        opened = []

        class Window:  # the browser webbrowser.get() gives where there is a display
            name = "xdg-open"

            def open(self, url, new=0, autoraise=True):
                opened.append(url)
                return True

        real_get = board.webbrowser.get
        shown = {k: os.environ.get(k) for k in ("DISPLAY", "WAYLAND_DISPLAY")}
        board.webbrowser.get = lambda *_a: Window()
        os.environ["DISPLAY"] = ":0"
        try:
            res = board.cmd_board(Args(film=f, open=True))
            # never a browser inside the terminal, which shows no pictures and holds it until it is closed: not when
            # only a text browser is there, and none with no display (a tmux pane, ssh), where Python falls back to one
            Window.name = "www-browser"
            assert "text browser" in board._open_page(folder / "board.html")
            Window.name = "xdg-open"
            if os.name == "posix" and sys.platform != "darwin":
                del os.environ["DISPLAY"]
                os.environ.pop("WAYLAND_DISPLAY", None)
                assert "no display" in board._open_page(folder / "board.html")
        finally:
            board.webbrowser.get = real_get
            for k, v in shown.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        assert opened == [(folder / "board.html").resolve().as_uri()] and "Opened it" in res["line"], opened
        after = sorted(p.name for p in pics.glob("s01-still-*.jpg"))
        assert len(after) == 1 and after[0] not in before, (after, before)
        assert (pics / "my notes.txt").exists()

        # the yes again, then a pick replaced in place: no pick is new, so its file's time names it, and only it
        film.cmd_lock(Lock)
        fixtures.still(stills, "s04.png", "olive", size="1080x1080")
        later = time.time() + 5
        os.utime(stills / "s04.png", (later, later))
        stale = board.cmd_board(Args(film=f))["result"]["stale"]
        assert stale["s04"][-1] == "its still changed after the person's yes on the picks", stale
        assert not [m for sid, ms in stale.items() if sid != "s04" for m in ms if "yes on the picks" in m], stale

        # a vertical film's board, and an empty board is refused
        data = film.load(folder)
        data["frame"].update({"aspect": "9:16", "width": 1080, "height": 1920})
        film.save(folder, data)
        res = board.cmd_board(Args(film=f))
        assert media.info(folder / res["result"]["pictures"][0])["width"] == board.SHEET_W
        assert "--aspect:1080 / 1920" in (folder / "board.html").read_text(encoding="utf-8")
        data["shots"] = []
        film.save(folder, data)
        try:
            board.cmd_board(Args(film=f))
            raise AssertionError("an empty board must be refused")
        except Problem as exc:
            assert "si01.py plan" in str(exc)

        import si01
        args = si01.parser().parse_args(["board", "--open", "--film", f])
        assert args.cmd == "board" and args.open is True
    finally:
        fixtures.cleanup(folder.parent)
