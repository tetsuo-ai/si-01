"""studio: the local page's server, started on a free port against a fixture film in a thread and driven with urllib.

The token on every request (and the host on every request, the origin and the studio's header on every change), the
page's own files and fonts, the state (and "same" while nothing changed), a shot edit through the shot command and
its checks, a yes that shows what it covers first and is refused once that changed, a paste card's upload into drop/
under its own name (refused before the yes, checked for size and for what the file really is, the next number for a
second file) and filed by make as a job, a dry run as a job with its lines, the story saved with a check that nobody
wrote it meanwhile, hold, a change refused while a job runs, paths outside the film refused (a step up, an absolute
path, an encoded step up, a hidden file, a link that leads out, a file of another kind), a range request on a take, a
small picture of a take, the board sheet in its sandbox, nothing of a key in any answer, and the hooks taken off when
the studio stops. Also: what a file's first bytes say it is, and where's next command as the page's next step.

Round 5's studio: the kit's lines worded for the person on the page; paths quoted as every command quotes them; a cut
inside a sung line; her sheets for the film's style; a crop and a take's last frame picked through pick --crop and
--frame; the word times fixed on the page and brought in with map --from manual; a yes on orders that counts only what
is not sent yet, then Send now with a wait that Stop ends at once (a stand-in connector, nothing leaves the computer);
the post text and the end cards; a draft take's final and the way it would be made; the tools for order --tool; a file
open only while each piece is read, and an answer ended when a job replaces the file; a hidden NTFS stream refused;
closed browser connections kept out of the terminal; and the start page: have's findings (names only), a song brought
by upload, Start, and the new film on the same address."""

import json
import os
import sys
import time
import types
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import fixtures

A = types.SimpleNamespace
FAKE_KEY = "si01-test-fake-key-0f3a9c27d4"


def run():
    from si01kit import adapters, film, make, media, order, studio
    from si01kit.out import Problem

    sniffing(studio)
    next_steps(studio)
    job_lines(studio)
    page_words(studio)
    page_files(studio)
    browser_opening(studio)
    folder = fixtures.film("studio-test", shots=4)
    cfg = fixtures.workdir("studio-config")
    outside = fixtures.workdir("studio-outside")
    keep = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "COMFY_API_KEY")}
    real_run, real_err, real_sha = media.run, sys.stderr, film.sha256_files
    st = None
    bodies = []
    try:
        os.environ["XDG_CONFIG_HOME"] = str(cfg)  # no profile of this computer: the still orders go by paste
        os.environ["COMFY_API_KEY"] = FAKE_KEY  # never in any answer
        (folder / "story.md").write_text("# Test\n\nShe stands at the rail of a ferry.\n", encoding="utf-8")
        order.cmd_order(A(film=str(folder), stage="still", shots="s01", tool="", route="paste", count=None))
        try:
            studio.cmd_studio(A(film=str(folder), port=80, no_browser=True))
            raise AssertionError("a port under 1024 is refused")
        except Problem as exc:
            assert "--port is a number from 1024" in str(exc), exc
        st = studio.start(folder, port=0)
        assert st.url.startswith(f"http://127.0.0.1:{st.port}/") and st.token in st.url, st.url
        assert media.run is not real_run and isinstance(sys.stderr, studio._Err), "the studio hears its jobs"
        story = [folder / "story.md"]
        assert film.sha256_files(story) == real_sha(story), "outside the state's own thread every byte is hashed"
        base, origin = st.url, f"http://127.0.0.1:{st.port}"

        def req(path, data=None, raw=None, headers=None, url=None, method=None, change=True):
            body = raw if raw is not None else (json.dumps(data).encode() if data is not None else None)
            hdrs = {"Origin": origin, "X-SI01-Studio": "1"} if change and body is not None else {}
            if data is not None:
                hdrs["Content-Type"] = "application/json"
            hdrs.update(headers or {})
            r = urllib.request.Request((url or base) + path, data=body, headers=hdrs,
                                       method=method or ("POST" if body is not None else "GET"))
            try:
                with urllib.request.urlopen(r, timeout=90) as resp:
                    out = (resp.status, resp.read(), {k.lower(): v for k, v in resp.headers.items()})
            except urllib.error.HTTPError as e:
                out = (e.code, e.read(), {k.lower(): v for k, v in e.headers.items()})
            bodies.append(out[1])
            return out

        def js(path, data=None, **kw):
            code, raw, hdrs = req(path, data, **kw)
            try:
                return code, json.loads(raw.decode("utf-8") or "{}"), hdrs
            except ValueError:
                raise AssertionError(f"{path} answered {code} with no JSON: {raw[:200]!r}")

        def wait_job(job_id, limit=120.0):
            t0, since, lines = time.time(), 0, []
            while time.time() - t0 < limit:
                code, v, _ = js(f"api/job?id={job_id}&since={since}")
                assert code == 200, v
                lines += v["lines"]
                since = v["count"]
                if v["status"] != "running":
                    return v, lines
                time.sleep(0.2)
            raise AssertionError(f"job {job_id} did not end in {limit:.0f} s")

        def job(name, options=None):
            code, r, _ = js("api/run", {"job": name, "options": options or {}})
            assert code == 200 and r["ok"], r
            return wait_job(r["job"]["id"])

        # ---- the token on every request, the host too; no CORS
        root = f"http://127.0.0.1:{st.port}/"
        assert req("", url=root)[0] == 404
        assert req("api/state", url=root + "x" * len(st.token) + "/")[0] == 404
        assert req("api/state", url=root + st.token[:-1] + "/")[0] == 404
        assert req("api/state", headers={"Host": f"evil.example:{st.port}"})[0] == 403  # a rebound name
        code, raw, hdrs = req("")
        assert code == 200 and b"studio.js" in raw and "content-security-policy" in hdrs, (code, hdrs)
        assert "default-src 'none'" in hdrs["content-security-policy"] and hdrs.get("x-frame-options") == "DENY"
        assert not any(k.startswith("access-control") for k in hdrs), hdrs
        assert req("", url=root + st.token)[0] in (200, 301)  # the address without its last slash leads in
        for name in ("studio.js", "studio.css", "fonts/Archivo-SemiBold.ttf", "fonts/JetBrainsMono-Regular.ttf"):
            code, raw, _ = req(name)
            assert code == 200 and raw, name
        assert req("fonts/../si01kit/studio.py")[0] == 404
        assert req("api/state", method="OPTIONS")[0] == 405

        # ---- the state, then "same" while nothing changed
        code, s, hdrs = js("api/state")
        assert code == 200 and not s.get("broken"), s
        assert hdrs.get("cache-control") == "no-store"
        assert [x["id"] for x in s["shots"]] == ["s01", "s02", "s03", "s04"], s["shots"]
        assert s["next"]["title"] and s["next"]["action"]["kind"], s["next"]
        assert {x["name"] for x in s["stages"]} >= {"song", "story", "board", "cut", "deliver"}
        o1 = next(o for o in s["orders"] if o["id"] == "st-s01-01")
        assert o1["route"] == "paste" and o1["status"] == "draft" and o1["card"]["save_as"] == "st-s01-01.png", o1
        assert o1["card"]["blocks"] and o1["card"]["blocks"][0]["label"] == "Prompt", o1["card"]
        assert js(f"api/state?since={s['fp']}")[1] == {"same": True, "fp": s["fp"]}

        # ---- a change needs the studio's own origin, its header and JSON
        edit = {"shot": "s02", "set": {"camera": "push", "scene": "A new scene at the rail"}}
        assert req("api/shot", edit, headers={"Origin": "http://evil.example"})[0] == 403
        assert req("api/shot", edit, headers={"Origin": f"http://127.0.0.1:{st.port + 1}"})[0] == 403
        assert req("api/shot", edit, change=False, headers={"Content-Type": "application/json"})[0] == 403
        assert req("api/shot", edit, headers={"X-SI01-Studio": "0"})[0] == 403
        assert req("api/shot", edit, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
        assert req("api/shot", raw=json.dumps(edit).encode(), headers={"Content-Type": "text/plain"})[0] == 415
        assert film.shot(film.load(folder), "s02")["camera"] == "hold", "nothing changed by a refused request"

        # ---- a shot edit, through the shot command and its checks
        code, r, _ = js("api/shot", edit)
        assert code == 200 and r["ok"] and "s02 now has" in r["line"], r
        s02 = film.shot(film.load(folder), "s02")
        assert s02["camera"] == "push" and s02["scene"] == "A new scene at the rail", s02
        code, r, _ = js("api/shot", {"shot": "s02", "set": {"camera": "sideways"}})
        assert code == 400 and "camera is one of" in r["error"], r
        code, r, _ = js("api/shot", {"shot": "s02", "set": {"take": "takes/x.mp4"}})
        assert code == 400 and "no field" in r["error"], r
        code, r, _ = js("api/shot", {"shot": "s09", "set": {"camera": "hold"}})
        assert code == 400 and "No shot" in r["error"], r
        for sid in ("--help", "-h"):  # read as the shot command's own option, it ended the request with no answer
            code, r, _ = js("api/shot", {"shot": sid, "set": {"camera": "hold"}})
            assert code == 400 and "not an id" in r["error"], (sid, r)
        for path, data in (("api/run", {"job": "plan", "options": {"shots": float("inf")}}),
                           ("api/run", {"job": "order", "options": {"stage": "still", "count": float("inf")}}),
                           ("api/pick", {"id": "s01", "file": "takes/s01.mp4", "frame": float("inf")})):
            assert js(path, data)[0] == 400, ("an endless number is refused, not a fault", path, data)
        code, r, _ = js("api/shot", {"shot": "s03", "set": {"end": "9.5"}})  # moves the cut s04 shares with it
        assert code == 200 and abs(film.shot(film.load(folder), "s04")["start"] - 9.5) < 1e-6, r

        # ---- a yes: it shows what it covers first, and is refused once that changed
        code, a, _ = js("api/approve?name=board")
        assert code == 200 and a["hash"] and len(a["shots"]) == 4 and a["ask"], a
        code, r, _ = js("api/lock", {"name": "board", "hash": "0" * 64})
        assert code == 409 and r.get("stale"), r
        assert film.lock_state(folder, film.load(folder), "board") == "none"
        code, r, _ = js("api/lock", {"name": "board", "hash": a["hash"]})
        assert code == 200 and "Your yes is recorded" in r["line"], r  # in the person's words, not the kit's
        assert film.lock_state(folder, film.load(folder), "board") == "locked"
        js("api/shot", {"shot": "s01", "set": {"scene": "Changed after the yes"}})
        code, again, _ = js("api/approve?name=board")
        assert again["state"] == "stale" and again["hash"] != a["hash"] and again.get("changed"), again
        code, r, _ = js("api/lock", {"name": "board", "hash": a["hash"]})
        assert code == 409, "a yes on what was shown before the change is refused"
        assert js("api/approve?name=../film.json")[0] == 400
        code, story_yes, _ = js("api/approve?name=story")
        assert "ferry" in story_yes["story"], story_yes

        # ---- a paste card's upload: after the yes, under the card's name, checked
        png = fixtures.still(outside, "up.png").read_bytes()
        up = "api/upload?order=st-s01-01"
        octet = {"Content-Type": "application/octet-stream"}
        code, r, _ = js(up, raw=png, headers=octet)
        assert code == 409 and r.get("needs_yes"), r
        code, a, _ = js("api/approve?name=orders:still")
        assert [o["id"] for o in a["orders"]] == ["st-s01-01"] and "dry_text" in a, a
        assert js("api/lock", {"name": "orders:still", "hash": a["hash"]})[0] == 200
        assert json.loads((folder / "orders" / "st-s01-01.json").read_text())["status"] == "locked"
        code, r, _ = js(up, raw=b"this is not a picture at all", headers=octet)
        assert code == 415 and "not a picture" in r["error"], r
        code, r, _ = js(up, raw=png, headers={"Content-Type": "application/json"})
        assert code == 415, r
        code, r, _ = js("api/upload?order=..%2Ffilm", raw=png, headers=octet)
        assert code == 400, r
        code, r, _ = js("api/upload?order=st-s09-01", raw=png, headers=octet)
        assert code == 404, r
        limit = studio.LIMIT["picture"]
        studio.LIMIT["picture"] = len(png) - 1  # one byte over: refused before a byte is saved
        try:
            code, r, _ = js(up, raw=png, headers=octet)
        finally:
            studio.LIMIT["picture"] = limit
        assert code == 413 and "at most" in r["error"] and not list((folder / "drop").iterdir()), r
        code, r, _ = js(up, raw=png, headers=octet)
        assert code == 200 and r["result"]["file"] == "drop/st-s01-01.png", r
        assert (folder / "drop" / "st-s01-01.png").read_bytes() == png
        code, r, _ = js(up, raw=png, headers=octet)
        assert code == 200 and r["result"]["file"] == "drop/st-s01-01-2.png", r
        assert not [p.name for p in (folder / "drop").iterdir() if p.name.startswith(".")], "no part file is left"
        v, lines = job("make", {"orders": ["st-s01-01"]})
        assert v["status"] == "done", lines
        o = json.loads((folder / "orders" / "st-s01-01.json").read_text())
        assert sorted(o["results"]) == ["stills/st-s01-01-1.png", "stills/st-s01-01-2.png"], o["results"]
        assert any("Filed 2 files from drop/" in x["text"] for x in lines), lines
        code, s, _ = js("api/state")
        assert {r["file"] for r in next(x for x in s["shots"] if x["id"] == "s01")["results"]} == set(o["results"])

        # ---- a dry run as a job: it streams its lines, sends nothing and changes no order
        v, lines = job("order", {"stage": "still", "shots": ["s02"]})
        assert v["status"] == "done" and (folder / "orders" / "st-s02-01.json").exists(), lines
        said = " ".join(x["text"] for x in lines)
        assert "the person" not in said and "say yes" in said, "the order's lines are worded for the person on the page"
        assert v["orders"] == ["st-s02-01"] and v["stage"] == "still", v
        before = (folder / "orders" / "st-s02-01.json").read_bytes()
        v, lines = job("make", {"dry_run": True})
        assert v["status"] == "done" and v["dry_run"], v
        assert lines[0]["kind"] == "start" and any("This was a dry run" in x["text"] for x in lines), lines
        assert v["next_action"]["kind"] == "yes" and v["next_action"]["name"] == "orders:still", v["next_action"]
        assert (folder / "orders" / "st-s02-01.json").read_bytes() == before
        code, r, _ = js("api/run", {"job": "rm", "options": {}})
        assert code == 400, r
        code, r, _ = js("api/run", {"job": "make", "options": {"orders": ["../x"]}})
        assert code == 400, r

        # ---- the story, saved only over what the page read
        code, s, _ = js("api/state")
        sha = s["story"]["sha"]
        code, r, _ = js("api/story", {"text": "# Test\n\nShe crosses the harbour at night.", "base": sha})
        assert code == 200 and "Saved story.md" in r["line"], r
        assert (folder / "story.md").read_text(encoding="utf-8").endswith("harbour at night.\n")
        code, r, _ = js("api/story", {"text": "an older copy", "base": sha})
        assert code == 409 and r.get("changed") and "harbour" in r["text"], r
        code, r, _ = js("api/lyrics", {"text": "hello world I saw the worst of you", "base": None})
        assert code == 200 and (folder / "song" / "lyrics.txt").exists(), r

        # ---- hold, and a change refused while a job runs
        assert js("api/hold", {"on": True})[0] == 200 and film.load(folder)["held"] is True
        v, lines = job("make", {})
        assert v["status"] == "failed" and any("Hold is on" in x["text"] for x in lines), lines
        assert js("api/hold", {"on": False})[0] == 200 and film.load(folder)["held"] is False
        st.job = studio.Job("cut", ["cut"], "Making the cut")  # a job still running
        try:
            code, r, _ = js("api/shot", {"shot": "s02", "set": {"camera": "hold"}})
            assert code == 409 and r.get("busy"), r
            assert js("api/run", {"job": "cut", "options": {}})[0] == 409
        finally:
            st.job.status = "done"
            st.job = None

        # ---- no path outside the film
        (outside / "secret.txt").write_text("not the film's", encoding="utf-8")
        (folder / ".hidden.txt").write_text("hidden", encoding="utf-8")
        (folder / "tool.sh").write_text("echo", encoding="utf-8")
        for path in ("file/../film.json", "file/stills/../../secret.txt", "file/%2e%2e/%2e%2e/etc/passwd",
                     "file//etc/passwd", "file/.hidden.txt", "file/tool.sh", "file/stills/nothing.png",
                     "file/C:/Windows/win.ini", "file/stills%5c..%5c..%5cfilm.json", "thumb/../takes/s01.mp4",
                     f"file/{outside.as_posix().lstrip('/')}/secret.txt"):
            code, raw, _ = req(path)
            assert code == 404 and b"not the film" not in raw, (path, code, raw[:200])
        try:
            os.symlink(outside / "secret.txt", folder / "stills" / "link.txt")
            os.symlink(outside, folder / "stills" / "away")
        except (OSError, NotImplementedError):
            pass  # no links on this system
        else:
            for path in ("file/stills/link.txt", "file/stills/away/secret.txt"):
                assert req(path)[0] == 404, path
        code, raw, _ = req("file/film.json")
        assert code == 200 and json.loads(raw)["title"] == "studio-test"

        # ---- a take in ranges, and a small picture of it
        take = folder / "takes" / "s01.mp4"
        code, raw, hdrs = req("file/takes/s01.mp4", headers={"Range": "bytes=0-99"})
        assert code == 206 and len(raw) == 100 and hdrs["content-range"] == f"bytes 0-99/{take.stat().st_size}"
        assert raw == take.read_bytes()[:100]
        code, raw, hdrs = req("file/takes/s01.mp4", headers={"Range": "bytes=-10"})
        assert code == 206 and raw == take.read_bytes()[-10:]
        assert req("file/takes/s01.mp4", headers={"Range": f"bytes={take.stat().st_size + 5}-"})[0] == 416
        code, raw, hdrs = req("thumb/takes/s01.mp4?t=0.5&w=320")
        assert code == 200 and raw[:2] == b"\xff\xd8" and hdrs["content-type"] == "image/jpeg", (code, raw[:20])
        code, raw, _ = req("thumb/stills/s01.png?w=200")
        assert code == 200 and raw[:2] == b"\xff\xd8"
        assert req("thumb/stills/s01.png?w=inf")[0] == 200, "a width past any number is the usual width"
        clear = fixtures.clear_still(folder / "stills", "clear.png")
        code, raw, _ = req("thumb/stills/clear.png?w=200")
        assert code == 200 and fixtures.brightness(raw) < 12, "a see-through still looks here as the cut shows it"
        clear.unlink()

        # ---- the board sheet, served in a sandbox
        if st.features.get("board"):
            v, lines = job("board")
            assert v["status"] == "done" and (folder / "board.html").exists(), lines
            code, raw, hdrs = req("file/board.html")
            assert code == 200 and hdrs["content-security-policy"].startswith("sandbox"), hdrs

        # ---- a cut as a job: its lines come while it runs, then its result
        v, lines = job("cut", {"review": False})
        assert v["status"] == "done" and (folder / "cut" / "cut.mp4").exists(), lines
        assert any(x["kind"] == "result" and "Made the cut" in x["text"] for x in lines), lines
        code, s, _ = js("api/state")
        assert s["media"]["cut"]["exists"] and s["media"]["cut"]["file"] == "cut/cut.mp4", s["media"]["cut"]

        # ---- the board: a cut inside a sung line is named, with the line's edges to move it to
        s01 = next(x for x in s["shots"] if x["id"] == "s01")  # the fixture's line runs 1.0 to 4.9 s; s01 ends at 4.0
        assert s01["cut_in"] and s01["cut_in"]["start"] == 1.0 and s01["cut_in"]["next"] == "s02", s01["cut_in"]
        assert any(f["short"] == "cut in a line" for f in s01["flags"]), s01["flags"]
        assert 0.31 < s["film"]["band"] < 0.32, "a 16:9 film's vertical keeps 9:16 of its height: 0.316 of its width"
        assert s["counts"]["stills"] == 4 and s["counts"]["takes"] == 4, s["counts"]

        # ---- her sheets for the film's style: the ones a still order attaches (2.5D: her model sheet)
        look = s["look_sheets"]
        assert [x["stem"] for x in look] == ["si01-hw-look", "si01-hw-face", "si01-hw-sheet"], look
        kit = next((d for d in order._kit_sheet_dirs() if (d / "si01-sheet.jpg").is_file()), None)
        if not look[0]["ok"] and kit is not None:  # start copies her sheets in where the kit has them
            assert look[0]["kit"], "not in this film yet, and it comes with the kit"
            (folder / "sheets" / "si01-sheet.jpg").write_bytes((kit / "si01-sheet.jpg").read_bytes())
        if look[0]["ok"] or kit is not None:
            code, a, _ = js("api/approve?name=look")
            first = a["sheets"][0]
            assert code == 200 and first["ok"] and first["file"] == "sheets/si01-hw-look.jpg", a["sheets"]
            assert [x["stem"] for x in a["sheets"]] == ["si01-hw-look", "si01-hw-face", "si01-hw-sheet"], \
                "the look's yes shows the sheets for its style"

        # ---- part of a picture, or one frame of a take, as a shot's still, through pick --crop and --frame
        code, pics, _ = js("api/pictures")
        assert code == 200 and "takes/s01.mp4" in [x["file"] for x in pics["takes"]], pics
        assert not [x for x in pics["stills"] if x["file"].endswith("-strip.jpg")]
        code, facts, _ = js("api/picture?file=takes/s02.mp4")
        assert facts["width"] == 1280 and facts["kind"] == "video" and facts["frames"] >= 90, facts
        assert facts["frame"] == {"width": 1920, "height": 1080, "fps": 24.0} and facts["soft"] == 1.5, facts
        code, r, _ = js("api/pick", {"id": "s03", "file": "takes/s02.mp4", "frame": -1, "crop": "320,180,960,540"})
        assert code == 200 and "crop" in r["line"] and "soft" in r["line"], r
        s03 = film.shot(film.load(folder), "s03")
        assert s03["source"]["file"] == "takes/s02.mp4" and s03["source"]["crop"] == [320, 180, 960, 540], s03
        assert s03["source"]["frame"] == facts["frames"] - 1 or s03["source"]["frame"] >= 90, "-1 is its last frame"
        assert (folder / s03["still"]).is_file()
        code, r, _ = js("api/pick", {"id": "s03", "file": "stills/s01.png", "crop": "0.1,0.1,0.5,0.5"})
        assert code == 200 and film.shot(film.load(folder), "s03")["source"]["crop"] == [192, 108, 960, 540], r
        assert js("api/pick", {"id": "s03", "file": "stills/s01.png", "crop": "x"})[0] == 400

        # ---- the sung words and their times, fixed on the page: song/words.txt, then map --from manual
        words_txt = folder / "song" / "words.txt"
        words_txt.write_text("# The sung words of studio-test, by hand.\n# Play the song and check each time.\n"
                             "# A ? at the end of a row marks a guess.\n\n# hello world I saw the worst of you\n"
                             + "".join(f"0:{1.0 + 0.5 * i:06.3f}  {w}" + ("  ?" if i == 3 else "") + "\n"
                                       for i, w in enumerate("hello world I saw the worst of you".split())),
                             encoding="utf-8")
        code, wv, _ = js("api/words")
        assert code == 200 and wv["exists"] and wv["guesses"] == 1 and len(wv["lines"]) == 1, wv
        row = wv["lines"][0]["words"]
        assert [w["w"] for w in row][:2] == ["hello", "world"] and row[3]["guess"], row
        code, r, _ = js("api/words", {"base": "0" * 64, "times": {str(row[1]["row"]): "0:01.600"}})
        assert code == 409 and r.get("changed"), "a word list changed since the page read it is not written over"
        code, r, _ = js("api/words", {"base": wv["sha"], "times": {str(row[1]["row"]): "abc"}})
        assert code == 400, r
        code, r, _ = js("api/words", {"base": wv["sha"], "times": {str(row[1]["row"]): "0:01.600",
                                                                   str(row[3]["row"]): 2.65}})
        assert code == 200 and r["ok"], r
        v, lines = wait_job(r["job"]["id"])
        assert v["status"] == "done" and "--from manual --file song/words.txt" in v["command"], (v, lines)
        got = {w["w"]: w for w in json.loads((folder / "song" / "map.json").read_text())["words"]}
        assert abs(got["world"]["start"] - 1.6) < 0.002 and abs(got["saw"]["start"] - 2.65) < 0.002, got
        assert not got["saw"].get("guess"), "a time set by ear is no longer a guess"

        # ---- a yes on orders counts only what is not sent yet; then Send now waits, and Stop ends the wait at once
        assert getattr(make._held, "studio_wraps", None), "make's hold check is wrapped while the studio runs"
        assert isinstance(make.time, studio._Clock), "make sleeps on the job's own stop"
        fake = _waiting_connector()
        routes = dict(adapters.ROUTES)
        adapters.ROUTES["router"] = fake
        try:
            (folder / "orders" / "st-s04-01.json").write_text(json.dumps({
                "id": "st-s04-01", "stage": "still", "shot": "s04", "target": "s04", "tool": "gpt-image-2.6",
                "route": "router", "model": "openai/gpt-image-2.6", "prompt": "SI-01 at the rail, a test.",
                "fields": {}, "attach": [], "count": 1, "unit": "image", "quantity": 1, "status": "draft",
                "requests": [], "results": [], "note": ""}, indent=1), encoding="utf-8")
            code, a, _ = js("api/approve?name=orders:still")
            fresh = [o["id"] for o in a["orders"]]
            assert "st-s04-01" in fresh and "st-s01-01" not in fresh, "an order made already is not counted again"
            assert any("st-s01-01" in x and "not sent again" in x for x in a["made_said"]), a["made_said"]
            assert a["ask"].startswith("Send these") and "new still orders" in a["ask"], a["ask"]
            assert a["yes"] == "Yes, these may be sent" and a["send"] == ["st-s04-01"] and not a["covered"], a
            code, one, _ = js("api/approve?name=orders:st-s04-01")
            assert one["ask"] == "Send this 1 still order?" and one["title"] == "The still order", one
            assert js("api/lock", {"name": "orders:st-s04-01", "hash": one["hash"]})[0] == 200
            code, ready, _ = js("api/approve?name=orders:st-s04-01")
            assert ready["covered"] and ready["send"] == ["st-s04-01"] and ready["wait"] == studio.WAIT, ready
            code, r, _ = js("api/run", {"job": "make", "options": {"orders": ["st-s04-01"], "wait": studio.WAIT}})
            assert code == 200 and r["job"]["waits"] and "--wait" in r["job"]["command"], r
            jid = r["job"]["id"]
            t0 = time.time()
            while not fake.sent and time.time() - t0 < 30:
                time.sleep(0.1)
            assert fake.sent == ["st-s04-01"], "Send now sent the order"
            time.sleep(0.6)
            code, r, _ = js("api/stop", {"job": jid})
            assert code == 200, r
            stopped = time.time()
            v, lines = wait_job(jid, 20)
            assert time.time() - stopped < 5, "Stop ends the wait at once, not after the provider's wait"
            assert v["status"] == "done" and "You stopped the wait" in v["line"], v["line"]
            assert v["waiting"] == ["st-s04-01"], "what is out is still being made, and Collect asks for it"
            assert json.loads((folder / "orders" / "st-s04-01.json").read_text())["status"] == "sent"
            assert js("api/stop", {"job": jid})[0] == 409, "nothing is running to stop"
            assert not film.load(folder).get("held"), "Stop is not a hold: the film is not held"
        finally:
            adapters.ROUTES.clear()
            adapters.ROUTES.update(routes)

        # ---- the post text, saved only over what the page read; the end cards and the poster in Watch
        (folder / "out").mkdir(exist_ok=True)
        (folder / "out" / "post.txt").write_text("studio-test\n\nThe pictures were generated.\n", encoding="utf-8")
        fixtures.still(folder / "out", "card.png", "navy")
        code, s, _ = js("api/state")
        assert s["media"]["card"]["exists"] and s["media"]["card"]["file"] == "out/card.png", s["media"]["card"]
        assert not s["media"]["card_vertical"]["exists"]
        code, r, _ = js("api/post", {"text": "My own words.", "base": s["post"]["sha"]})
        assert code == 200 and (folder / "out" / "post.txt").read_text() == "My own words.\n", r
        assert js("api/post", {"text": "older", "base": s["post"]["sha"]})[0] == 409

        # ---- a finished draft take, and how its final would be made, before anything is written
        (folder / "takes" / "tk-s02-01-1.mp4").write_bytes((folder / "takes" / "s02.mp4").read_bytes())
        (folder / "orders" / "tk-s02-01.json").write_text(json.dumps({
            "id": "tk-s02-01", "stage": "take", "shot": "s02", "target": "s02", "tool": "seedance-2.5",
            "route": "paste", "model": "dreamina", "prompt": "a test", "fields": {"quality": "draft"},
            "attach": [], "count": 1, "unit": "second", "quantity": 5, "status": "done", "requests": [],
            "results": ["takes/tk-s02-01-1.mp4"], "note": ""}, indent=1), encoding="utf-8")
        code, s, _ = js("api/state")
        if s["features"]["final_from"]:
            row = next(o for o in s["orders"] if o["id"] == "tk-s02-01")
            assert row["final"] and row["final"]["way"] == "new" and row["final"]["ref"] == "tk-s02-01-1", row["final"]
            assert next(x for x in s["shots"] if x["id"] == "s02")["finals"][0]["order"] == "tk-s02-01"

        # ---- the tools a stage can be ordered with, for order --tool
        code, tl, _ = js("api/tools?stage=still")
        assert code == 200 and tl["stage"] == "still" and all(t["tool"] and t["name"] for t in tl["tools"]), tl
        assert js("api/tools?stage=nothing")[0] == 400

        # ---- a file is open only while one piece of it is read, and a job may replace it meanwhile
        files_read(st, folder)

        # ---- a hidden stream of a file (x.png:Zone.Identifier) is never served
        assert req("file/stills/s01.png:Zone.Identifier")[0] == 404
        assert req("file/stills/s01.png")[0] == 200

        # ---- nothing of a key in any answer
        assert not [b for b in bodies if FAKE_KEY.encode() in b], "a key reached the page"
    finally:
        if st is not None:
            st.stop()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(cfg)
        fixtures.cleanup(outside)
    assert media.run is real_run and sys.stderr is real_err and film.sha256_files is real_sha, \
        "the studio's hooks are off once it stops"
    assert not isinstance(make.time, studio._Clock) and not getattr(make._held, "studio_wraps", None), \
        "make's own sleep and hold check are back once the studio stops"
    quiet_errors(studio)
    start_page(studio)
    try:
        studio.Studio(folder).rel_path("../x")
        raise AssertionError("a step up is refused")
    except studio._Answer as exc:
        assert exc.status == 404


def _waiting_connector():
    """A Router stand-in that takes an order and then says it is still being made, with a long wait: a make that waits
    sleeps through it unless Stop ends the wait."""
    mod = types.ModuleType("si01_test_waiting")
    mod.KEY, mod.TESTED, mod.WHOLE_ORDER = None, [], False
    mod.sent = []

    def send(order, folder):
        mod.sent.append(order["id"])
        return {"id": f"wait-{len(mod.sent)}", "status": "sent"}

    def poll(order, req, folder):
        return {"status": "running", "wait": 30}

    def preview(order, folder):
        return {"url": "https://waiting.example.invalid/requests"}

    mod.send, mod.poll, mod.preview = send, poll, preview
    return mod


def files_read(st, folder: Path) -> None:
    """A served file is open only while one piece of it is read, never while the browser waits (Windows cannot
    replace an open file), and a file a job replaces meanwhile ends the answer early."""
    import socket
    big = folder / "takes" / "big.mp4"
    size = 48 << 20  # past what the sockets hold, so the studio waits on the browser partway
    big.write_bytes(b"\0" * size)
    s = socket.create_connection(("127.0.0.1", st.port), timeout=10)
    try:
        s.sendall(f"GET /{st.token}/file/takes/big.mp4 HTTP/1.1\r\nHost: 127.0.0.1:{st.port}\r\n\r\n".encode())
        got = s.recv(65536)
        assert got.split(b"\r\n", 1)[0].endswith(b"200 OK"), got[:80]
        time.sleep(0.8)  # the studio waits on the socket now, with the pieces it read already sent
        fds = Path("/proc/self/fd")
        if fds.is_dir():
            held = []
            for p in list(fds.iterdir()):
                try:
                    if os.readlink(p).endswith("/takes/big.mp4"):
                        held.append(p)
                except OSError:
                    continue
            assert not held, "the studio holds the file open while the browser waits"
        other = folder / "takes" / "big-new.mp4"
        other.write_bytes(b"\1" * 1024)
        os.replace(other, big)  # what words or deliver do to a file the page plays
        total = len(got)
        while True:
            chunk = s.recv(1 << 20)
            if not chunk:
                break
            total += len(chunk)
        assert total < size, "a file replaced meanwhile ends the answer, so the player asks again"
    finally:
        s.close()
        big.unlink()


def quiet_errors(studio) -> None:
    """A browser that closes a connection says nothing in the terminal; any other fault is still reported."""
    import io
    srv = studio._Server.__new__(studio._Server)
    err, keep = io.StringIO(), sys.stderr
    sys.stderr = err
    try:
        for exc in (ConnectionResetError(104, "reset"), BrokenPipeError(32, "pipe"), ConnectionAbortedError(103, "x")):
            try:
                raise exc
            except OSError:
                srv.handle_error(None, ("127.0.0.1", 5))
        assert err.getvalue() == "", err.getvalue()
        try:
            raise ValueError("a real fault")
        except ValueError:
            srv.handle_error(None, ("127.0.0.1", 5))
        assert "ValueError" in err.getvalue()
    finally:
        sys.stderr = keep


def page_words(studio) -> None:
    """The kit's lines are written for an agent; on the page they speak to the person, and name the page's buttons."""
    f = studio._for_page
    assert f("Show the orders to the person, with the requests si01.py make --dry-run prints for them before the lock: "
             "the prompts, the files and the quantities. On their yes, lock the batch.").startswith("Read each order")
    assert f("The review copy is cut/review.mp4. Show it to the person.") == \
        "The review copy is cut/review.mp4. Watch it here."
    assert f("Nothing becomes a pick by itself: look at each file, and pick one per shot with the person's yes.") == \
        "Nothing becomes a pick by itself: look at each file and choose one for each shot."
    assert f("Play the song with song/words.txt open and check each time. Fix any there, then run: si01.py map --from "
             "manual --file song/words.txt").endswith("then press Save the times.")
    assert f("Still being made: st-s01-01. Run make again to collect it.") == \
        "Still being made: st-s01-01. Collect asks for it again."
    assert f("2 orders wait for the person's yes") == "2 orders wait for your yes"
    assert f('Not locked, so not sent: st-s01-01. Show them to the person; on their yes: si01.py lock orders:still '
             '--film "/x/My Films"') == "Not said yes to, so not sent: st-s01-01. Say yes to them first."
    assert f("Locked orders:still. A change to it from now on sends what depends on it back.").startswith("Your yes is")
    assert f('then: si01.py where --film "/tmp/My Films/x" and on') == "then: si01.py where and on"
    for text in ("Made the cut, cut/cut.mp4.", "Saved 2 files.", ""):
        assert f(text) == text
    import shlex
    for folder in ("My Films (2026)", "a&b", "plain", "it's", "C:\\Users\\Ann Smith"):
        assert shlex.split(f"si01.py where --film {studio._shown(folder)}", posix=os.name != "nt")[-1] == folder \
            or os.name == "nt", folder


def _blank_js(src: str) -> str:
    """The script with its strings, comments and regular expressions blanked (same length), so brackets can be counted."""
    out, i, n, last = [], 0, len(src), ""
    while i < n:
        c = src[i]
        if src.startswith("//", i) or src.startswith("/*", i):
            j = src.find("\n", i) if src[i + 1] == "/" else src.find("*/", i + 2) + 2
            j = n if j < 2 else j
            out.append("".join(ch if ch == "\n" else " " for ch in src[i:j]))
            i = j
            continue
        if c in "'\"" or (c == "/" and last in "(,=:[!&|?{};+"):
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            out.append(c + " " * (j - i - 1) + c)
            i, last = j + 1, "x"
            continue
        out.append(c)
        last = c if not c.isspace() else last
        i += 1
    return "".join(out)


def page_files(studio) -> None:
    """The page writes no "null" as text (replaceChildren and append write it, h() skips it); a narrow dialog fills
    a phone as the others do; the chosen film that is not made yet keeps its light text on the dark fill."""
    import re
    src = (studio.PAGE_DIR / "studio.js").read_text(encoding="utf-8")
    s = _blank_js(src)
    assert len(s) == len(src)
    bad = []
    for m in re.finditer(r"\.(replaceChildren|append|prepend|before|after|replaceWith)\(", s):
        depth, j, start, args = 1, m.end(), m.end(), []
        while j < len(s) and depth:
            depth += 1 if s[j] in "([{" else -1 if s[j] in ")]}" else 0
            if (s[j] == "," and depth == 1) or depth == 0:
                args.append(s[start:j].strip())
                start = j + 1
            j += 1
        if any(a == "null" or re.search(r":\s*null$|\?\s*null\s*:", a) for a in args):
            bad.append(src.count("\n", 0, m.start()) + 1)
    assert not bad, ("a DOM call given null writes the word null on the page, at lines", bad)
    css = (studio.PAGE_DIR / "studio.css").read_text(encoding="utf-8")
    assert re.search(r"\.dialog,\s*\.dialog\.narrow\s*\{\s*width:\s*100vw", css), "a narrow dialog on a phone"
    assert re.search(r'\.filmBtn\.absent\[aria-current="true"\]\s*\{\s*color:\s*var\(--on-fill\)', css), \
        "the chosen film that is not made yet"


def start_page(studio) -> None:
    """With no film, the studio serves its start page: what have found (names only), the song brought by upload, the
    lyric sheet, a title and Start, which runs start and then opens the new film on the same address."""
    from si01kit import film, profile
    from si01kit.out import Problem
    base = fixtures.workdir("studio-start")
    cfg = fixtures.workdir("studio-start-config")
    keep = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "SI01_FILM")}
    real_comfy = profile._comfyui
    st = None
    try:
        os.environ["XDG_CONFIG_HOME"] = str(cfg)
        os.environ.pop("SI01_FILM", None)
        profile._comfyui = lambda address: ("", [])  # no ComfyUI is asked for in a test
        try:
            studio.cmd_studio(A(film=str(base / "no-film-here"), port=8811, no_browser=True))
            raise AssertionError("a film named on purpose that is not there is refused")
        except Problem as exc:
            assert "No film at" in str(exc), exc
        st = studio.start(None, port=0, base=base)
        origin = f"http://127.0.0.1:{st.port}"

        def js(path, data=None, raw=None, headers=None):
            body = raw if raw is not None else (json.dumps(data).encode() if data is not None else None)
            hdrs = {"Origin": origin, "X-SI01-Studio": "1"} if body is not None else {}
            if data is not None:
                hdrs["Content-Type"] = "application/json"
            hdrs.update(headers or {})
            r = urllib.request.Request(st.url + path, data=body, headers=hdrs,
                                       method="POST" if body is not None else "GET")
            try:
                with urllib.request.urlopen(r, timeout=90) as resp:
                    return resp.status, json.loads(resp.read() or b"{}")
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read() or b"{}")

        def wait(jid):
            t0 = time.time()
            while time.time() - t0 < 90:
                code, v = js(f"api/job?id={jid}&since=0")
                if v["status"] != "running":
                    return v
                time.sleep(0.2)
            raise AssertionError("the job did not end")

        code, s = js("api/state")
        assert code == 200 and s["mode"] == "start" and s["dir"] == str(base.resolve()), s
        assert s["have"]["checked"] == "" and s["have"]["python"] and isinstance(s["have"]["demucs"], bool), s["have"]
        assert {k["name"] for k in s["have"]["keys"]} >= {"COMFY_API_KEY", "ELEVENLABS_API_KEY"}
        assert all(set(k) == {"name", "what", "where"} for k in s["have"]["keys"]), "names and where, never a key"
        assert js("api/approve?name=story")[0] == 409, "no film yet"
        assert js("api/run", {"job": "cut", "options": {}})[0] == 409
        assert js("api/run", {"job": "start", "options": {"argv": ["start", "x"]}})[0] == 400, "only the start form"
        for title in ("--help", "-x", "-5 degrees"):  # "--help" ended the request with no answer, "-x" was refused
            argv, said = st.job_argv("start", {"argv": ["start", title, "--song", str(base / "s.wav"), "--dir",
                                                        str(base)]})
            try:
                got = st.parse(argv).title
            except SystemExit:  # argparse's own help and exit
                got = None
            assert got == title and title in said, (title, argv)
        code, r = js("api/run", {"job": "have", "options": {}})
        assert code == 200, r
        v = wait(r["job"]["id"])
        assert v["status"] == "done", v
        code, s = js("api/state")
        assert s["have"]["checked"] and s["have"]["ffmpeg"]["found"], s["have"]
        octet = {"Content-Type": "application/octet-stream"}
        code, r = js("api/start-song?name=notes.txt", raw=b"not a song at all, just words", headers=octet)
        assert code == 415, r
        song = fixtures.song(base, seconds=4.0)
        code, r = js("api/start-song?name=" + urllib.parse.quote("My Song (demo).wav"), raw=song.read_bytes(),
                     headers=octet)
        assert code == 200 and r["result"]["seconds"] == 4.0, r
        code, s = js("api/state")
        assert s["staged"]["song"]["name"] == "My Song (demo).wav", s["staged"]
        assert js("api/start", {"title": "", "song": "staged"})[0] == 400
        assert js("api/start", {"title": "x", "song_path": str(base / "nothing.mp3")})[0] == 400
        code, r = js("api/start", {"title": "Studio Start", "song": "staged", "dir": str(base),
                                   "lyrics": "first sung line\r\nsecond sung line"})
        assert code == 200, r
        v = wait(r["job"]["id"])
        assert v["status"] == "done" and v["folder"], v
        made = base / "studio-start"
        assert st.folder == made.resolve() and (made / "film.json").is_file()
        assert (made / "song" / "lyrics.txt").read_text(encoding="utf-8") == "first sung line\nsecond sung line\n"
        assert st._stage_dir is None, "what the start page kept for start is gone once the film is made"
        code, s = js("api/state")
        assert code == 200 and "mode" not in s and s["film"]["title"] == "Studio Start", s.get("film")
        assert js("api/start", {"title": "again", "song": "staged"})[0] == 409, "one film per studio"
    finally:
        profile._comfyui = real_comfy
        if st is not None:
            st.stop()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(base)
        fixtures.cleanup(cfg)


def sniffing(studio):
    """What a file's first bytes say it is, among the endings its kind takes."""
    sn = studio._sniff
    assert sn(b"\x89PNG\r\n\x1a\n" + b"\0" * 8, "picture") == ".png"
    assert sn(b"\xff\xd8\xff\xe0" + b"\0" * 8, "picture") == ".jpg"
    assert sn(b"RIFF\0\0\0\0WEBPVP8 ", "picture") == ".webp"
    assert sn(b"RIFF\0\0\0\0WAVEfmt ", "sound") == ".wav"
    assert sn(b"RIFF\0\0\0\0WAVEfmt ", "picture") == ""
    assert sn(b"\0\0\0\x18ftypisom\0\0\0\0", "video") == ".mp4"
    assert sn(b"\0\0\0\x14ftypqt  \0\0\0\0", "video") == ".mov"
    assert sn(b"\0\0\0\x1cftypM4A \0\0\0\0", "sound") == ".m4a"
    assert sn(b"\0\0\0\x18ftypisom\0\0\0\0", "sound") == ".m4a"
    assert sn(b"\x1a\x45\xdf\xa3\x01\0\0\0\0\0\0\x1f\x42\x86\x81\x01webm", "video") == ".webm"
    assert sn(b"\x1a\x45\xdf\xa3\x01\0\0\0\0\0\0\x1f\x42\x86\x81\x01matroska", "video") == ".mkv"
    assert sn(b"fLaC\0\0\0\x22", "sound") == ".flac"
    assert sn(b"OggS\0\x02" + b"\0" * 22 + b"OpusHead", "sound") == ".opus"
    assert sn(b"OggS\0\x02" + b"\0" * 22 + b"\x01vorbis", "sound") == ".ogg"
    assert sn(b"ID3\x04\0\0\0\0\0\0", "sound") == ".mp3"
    assert sn(b"\xff\xfb\x90\x64" + b"\0" * 8, "sound") == ".mp3"
    assert sn(b"\xff\xf1\x50\x80" + b"\0" * 8, "sound") == ".aac"
    assert sn(b"<html><script>", "picture") == "" and sn(b"", "video") == ""
    assert sn(b"\x89PNG\r\n\x1a\n", "video") == ""


def job_lines(studio):
    """What a job's thread writes to its terminal: a line rewritten with \\r is its progress, whole lines are lines,
    and each kind of ffmpeg step is said once."""
    j = studio.Job("cut", ["cut", "--review"], "Making the cut")
    assert j.command == "si01.py cut --review"
    j.feed("\rcutting: 24 of 96 frames ")
    assert j.progress == "cutting: 24 of 96 frames" and not j.lines
    j.feed("\rcutting: 72 of 96 frames \r" + " " * 40 + "\r")
    assert j.progress == "cutting: 72 of 96 frames" and not j.lines
    j.feed("Splitting the song (16 s) with Demucs")
    j.feed(" on the CPU...\n")
    assert [x["text"] for x in j.lines] == ["Splitting the song (16 s) with Demucs on the CPU..."], j.lines
    j.doing("making the master")
    j.doing("making the master")
    j.doing("reading master.mp4")
    j.doing("ffmpeg")
    assert [x["text"] for x in j.lines][1:] == ["Making the master."], j.lines
    assert j.progress == "Reading master.mp4"
    v = j.view(1)
    assert v["count"] == 2 and [x["text"] for x in v["lines"]] == ["Making the master."] and v["status"] == "running"
    assert studio._shown('film folder') == '"film folder"' and studio._shown("s01") == "s01"


def next_steps(studio):
    """where's next command, read as the page's next step: what kind of action, and what it needs."""
    act = studio._action
    assert act("Save the lyric sheet (as sung, one line per line) as /f/song/lyrics.txt", {})["kind"] == "lyrics"
    assert act("Install faster-whisper so the song map hears the words (ask the person first): pip install "
               "faster-whisper. Or save the lyric sheet (as sung, one line per line) as /f/song/lyrics.txt",
               {})["kind"] == "lyrics", "where's lyric step as it is worded now still opens the lyric sheet"
    assert act("Write story.md on one page with the person, then: si01.py lock story --film /f", {})["kind"] == "story"
    a = act('Write the scene of s01 and s05 (si01.py shot s01 scene="..."), then: si01.py order still --shots '
            's01,s05 --film /f', {})
    assert a == {"kind": "scenes", "shots": ["s01", "s05"]}, a
    assert act("si01.py order still --shots s01,s04 --film /f", {}) == {"kind": "order", "stage": "still",
                                                                        "shots": ["s01", "s04"]}
    assert act("si01.py lock orders:take --film /f", {}) == {"kind": "yes", "name": "orders:take"}
    assert act('Show the stills at full size beside her sheet, name the style and the outfit, and ask: "Is this how '
               'the film looks?" On a yes: si01.py lock look --film /f', {}) == {"kind": "yes", "name": "look"}
    data = {"shots": [{"id": "s02"}], "cast": [{"id": "si01"}]}
    assert act("si01.py pick s02 FILE --film /f", data) == {"kind": "pick", "id": "s02", "target": "shot"}
    assert act("si01.py pick si01 FILE --film /f", data)["target"] == "cast"
    assert act("si01.py cut --review --film /f", {}) == {"kind": "cut", "board": False, "review": True}
    assert act("Write every shot (si01.py shot SHOT FIELD=VALUE ...), show the board on the song (si01.py cut --board "
               "--review), then on the person's yes: si01.py lock board --film /f", {})["kind"] == "board"
    assert act('si01.py slice s07 --from "voice/l01 take.mp3" --film /f', {}) == {"kind": "slice", "shot": "s07",
                                                                                  "from": "voice/l01 take.mp3"}
    assert act('Give fx01 an "at" time in film.json (seconds of the song), then: si01.py where --film /f',
               {})["kind"] == "text"
    title, text, button = studio._next_words("look", {"kind": "yes", "name": "look"}, "", {})
    assert title == "Is this how the film looks?" and button and "\u2014" not in title + text


def browser_opening(studio) -> None:
    """The studio opens a browser window or none: never a text browser inside the terminal (lynx, w3m, links,
    www-browser), which is what Python falls back to in a tmux pane or over ssh with no display."""
    keep = {k: os.environ.get(k) for k in ("DISPLAY", "WAYLAND_DISPLAY")}
    real_get = studio.webbrowser.get
    opened = []

    class Browser:
        def __init__(self, name):
            self.name = name

        def open(self, url, new=0):
            opened.append((self.name, url))
            return True

    def none(*_a):
        raise studio.webbrowser.Error("no runnable browser")

    url = "http://127.0.0.1:1/token/"
    try:
        for k in keep:
            os.environ.pop(k, None)
        studio.webbrowser.get = lambda *_a: Browser("xdg-open")
        if os.name == "posix" and sys.platform != "darwin":  # a tmux pane or ssh: nothing is opened at all
            said = studio._browser_open(url)
            assert "no display" in said and opened == [], (said, opened)
        os.environ["DISPLAY"] = ":0"
        for name in ("www-browser", "lynx", "w3m -o x=1", "links2", "elinks", "/usr/bin/lynx"):
            studio.webbrowser.get = lambda *_a, n=name: Browser(n)
            said = studio._browser_open(url)
            assert "text browser" in said and opened == [], (name, said, opened)
        studio.webbrowser.get = lambda *_a: Browser("xdg-open")
        assert studio._browser_open(url) == "" and opened == [("xdg-open", url)], opened
        studio.webbrowser.get = none
        assert "open the address above" in studio._browser_open(url)
    finally:
        studio.webbrowser.get = real_get
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
