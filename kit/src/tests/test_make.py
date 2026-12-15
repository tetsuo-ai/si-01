"""make: a fake connector stands in for Comfy Router, so the whole path runs offline. Order stills, refuse them
unlocked and held, preview them, lock them, send (first make), collect (second make), never send twice, never pick
by itself, never resend a request a stopped make left half sent; a take from the picked still; a paste card whose
file is dropped and filed; a stray file in drop/; a song through the agent's Suno tools. Then a scripted connector:
the request keeps what send() returned and its take number, a failed take stays in the order and a new take goes
out in its place, --wait sleeps for the connector's own wait, poll info and output meta are kept, a request whose
files could not be saved goes back to "sent", a send that fails at once is not sent again in the same make, and a
later attempt at the same shot takes the failed take's place. Round 4: a dry run before the lock shows each draft's
real request and ends with the lock command; a paste draft changed by hand reaches its card at the next make; a take
refused for its words or pictures (from poll, from send, or a Problem send raises) is never sent again. Audit
(2026-12-14): a make that read its orders while another make sent them reads them again under orders/make.running,
so nothing goes out twice; a request left without an answer is reported unknown, never "not sent"; a locked paste
order changed by hand is named with the lock command; a count changed by hand to a word, or two writers of one card
at once, never stop the cards."""

import hashlib
import json
import os
import time
import types
from pathlib import Path

import fixtures

A = types.SimpleNamespace
COLOURS = ["steelblue", "darkred", "seagreen", "goldenrod", "purple", "teal"]


def _profile(cfg: Path, prof: dict) -> None:
    (cfg / "si01").mkdir(parents=True, exist_ok=True)
    (cfg / "si01" / "have.json").write_text(json.dumps(prof), encoding="utf-8")


def _fake(work: Path, whole: bool = False):
    """A connector module, as adapters/ROUTE.py would be: send, poll, preview, KEY, TESTED. By default it makes one
    take per call, as Comfy Router's does; whole=True posts every take it is given in one call, one id per take, as
    your own ComfyUI's does."""
    from si01kit import cards

    mod = types.ModuleType("si01_test_connector")
    mod.KEY = None
    mod.TESTED = []
    mod.WHOLE_ORDER = whole
    mod.sent, mod.polled, mod.seen, mod.counts = [], [], [], []

    def send(order, folder):
        assert all(r.get("status") != "sending" for r in order["requests"]), "it sees only requests already out"
        mod.sent.append(order["id"])
        mod.seen.append(len(order["requests"]))
        mod.counts.append(order["count"])
        n = order["count"] if whole else 1
        return {"id": " ".join(f"fake-{len(mod.sent)}-{k}" for k in range(n)), "status": "sent"}

    def poll(order, req, folder):
        mod.polled.append(req["id"])
        outputs = []
        for name in req["id"].split():
            if cards.kind_of(order) == "video":
                path = fixtures.take(work, f"{name}.mp4", seconds=2.0)
            else:
                path = fixtures.still(work, f"{name}.png", COLOURS[len(mod.polled) % len(COLOURS)], size="1280x720")
            outputs.append({"data": path.read_bytes(), "ext": path.suffix})
        return {"status": "done", "outputs": outputs}

    def preview(order, folder):
        return {"method": "POST", "url": "https://router.example.invalid/v2/models/" + order["model"],
                "headers": {"X-API-Key": "****"},
                "body": {"prompt": order["prompt"], "image": "data:image/png;base64," + "A" * 6000}}

    mod.send, mod.poll, mod.preview = send, poll, preview
    return mod


def _scripted():
    """A connector that answers as told: mod.sends lists what each send() returns, in turn (an id is added when it
    has none), and mod.polls maps a request id to its answers, in turn (the last one repeats)."""
    mod = types.ModuleType("si01_test_scripted")
    mod.KEY, mod.TESTED, mod.WHOLE_ORDER = None, [], False
    mod.sends, mod.polls, mod.sent, mod.asked, mod.handed = [], {}, [], [], []

    def send(order, folder):
        mod.handed.append(json.loads(json.dumps(order)))
        answer = dict(mod.sends.pop(0)) if mod.sends else {"status": "sent"}
        answer.setdefault("id", f"rq-{len(mod.sent) + 1}")
        mod.sent.append(answer["id"])
        return answer

    def poll(order, req, folder):
        mod.asked.append(req["id"])
        answers = mod.polls.get(req["id"]) or [{"status": "running"}]
        return dict(answers.pop(0) if len(answers) > 1 else answers[0])

    def preview(order, folder):
        return {"url": "https://scripted.example.invalid/requests", "take": len(order.get("requests") or []) + 1}

    mod.send, mod.poll, mod.preview = send, poll, preview
    return mod


def _order(folder: Path, ident: str) -> dict:
    return json.loads((folder / "orders" / f"{ident}.json").read_text(encoding="utf-8"))


def _write(folder: Path, order: dict) -> None:
    (folder / "orders" / f"{order['id']}.json").write_text(json.dumps(order, indent=1), encoding="utf-8")


def running_case():
    """orders/make.running left by a make that was killed never blocks the next one: on Linux and macOS the process
    is asked for with signal 0; on Windows (where os.kill would end it) it is opened for a query instead, here through
    a stand-in. A make still running on this computer, or one the system cannot tell about and that is under an hour
    old, still blocks."""
    import subprocess
    import sys
    from si01kit import make
    from si01kit.out import Problem

    work = fixtures.workdir("make-running")
    real_os, real_win = make.os, make._alive_windows
    try:
        (work / "orders").mkdir()
        mark = work / "orders" / make.RUNNING
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        assert make._alive(os.getpid()) is True and make._alive(gone.pid) is False, "signal 0 tells alive from gone"
        assert make._alive("not a pid") is None and make._alive(0) is None
        mark.write_text(json.dumps({"pid": gone.pid, "host": make.platform.node(), "at": "then"}), encoding="utf-8")
        with make._Running(work):  # the killed make's file is taken over at once
            assert json.loads(mark.read_text(encoding="utf-8"))["pid"] == os.getpid()
        assert not mark.exists()
        mark.write_text(json.dumps({"pid": os.getpid(), "host": make.platform.node(), "at": "now"}), encoding="utf-8")
        try:
            with make._Running(work):
                raise AssertionError("a make that still runs must block the next")
        except Problem as exc:
            assert "Another make is running" in str(exc), exc
        # Windows: never os.kill, the query's answer decides; a system that cannot say waits an hour
        asked = []

        def no_kill(*_a):
            raise AssertionError("os.kill ends a process on Windows: it must never be called there")

        make.os = types.SimpleNamespace(name="nt", kill=no_kill, open=os.open, fdopen=os.fdopen, O_CREAT=os.O_CREAT,
                                        O_EXCL=os.O_EXCL, O_WRONLY=os.O_WRONLY, getpid=os.getpid)
        make._alive_windows = lambda pid: asked.append(pid) or False
        assert make._alive(4321) is False and asked == [4321], asked
        mark.write_text(json.dumps({"pid": 4321, "host": make.platform.node(), "at": "then"}), encoding="utf-8")
        assert make._Running(work)._stale(), "a killed make on Windows must not block the next for hours"
        make._alive_windows = lambda pid: True
        assert not make._Running(work)._stale()
        make._alive_windows = lambda pid: None
        assert not make._Running(work)._stale(), "a fresh file the system cannot tell about still blocks"
    finally:
        make.os, make._alive_windows = real_os, real_win
        fixtures.cleanup(work)


def audit_case():
    """Audit (2026-12-14), each a defect found and fixed: see the module's docstring."""
    from si01kit import adapters, cards, film, make, order

    folder = fixtures.film("make-audit", shots=2)
    work = fixtures.workdir("make-audit-fake")
    cfg = fixtures.workdir("make-audit-config")
    env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "APPDATA")}
    routes = dict(adapters.ROUTES)
    real_enter, real_replace = make._Running.__enter__, cards.replace
    f = str(folder)

    def make_(*ids, dry=False):
        return make.cmd_make(A(film=f, orders=list(ids), dry_run=dry))

    def order_(stage, shots="", route=""):
        return order.cmd_order(A(film=f, stage=stage, shots=shots, tool="", route=route, count=None))

    try:
        os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = str(cfg)
        _profile(cfg, {"keys": {"COMFY_API_KEY": "env"}, "local": []})
        fake = _fake(work)
        adapters.ROUTES["router"] = fake
        data = film.load(folder)
        for s in data["shots"]:
            s["still"], s["take"] = "", ""
        film.save(folder, data)
        ids = order_("still")["result"]["orders"]
        film.cmd_lock(A(film=f, name="orders:still"))

        # two makes at once: this one read its orders, then another ran from start to end before this one took
        # orders/make.running. Each take still goes out once, and the other make's request records stay.
        turn = []

        def enter(self):
            turn.append(self)
            if len(turn) == 1:
                make_()
            return real_enter(self)

        make._Running.__enter__ = enter
        try:
            make_()
        finally:
            make._Running.__enter__ = real_enter
        assert len(turn) == 2 and sorted(fake.sent) == ids, fake.sent
        assert [_order(folder, i)["requests"][0]["id"] for i in ids] == ["fake-1-0", "fake-2-0"], \
            [_order(folder, i)["requests"] for i in ids]

        # no answer came back (an exception that is not a Problem, as adapters.Unanswered): the request is unknown,
        # never sent again, and never reported as "not sent"
        o = order_("still", shots="s01")["result"]["orders"][0]
        film.cmd_lock(A(film=f, name="orders:still"))
        real_send = fake.send

        class Unanswered(Exception):
            pass

        def silent(*_a):
            raise Unanswered("POST went out and no whole answer came back (timed out), so the provider may have made "
                             "it.")

        fake.send = silent
        try:
            res = make_(o)
        finally:
            fake.send = real_send
        assert [r["status"] for r in _order(folder, o)["requests"]] == ["unknown"], _order(folder, o)["requests"]
        assert res["result"]["unknown"] == [o] and f"{o}: not sent" not in res["line"], res["line"]
        assert "may have reached the provider" in res["line"], res["line"]
        sent = len(fake.sent)
        make_(o)
        assert len(fake.sent) == sent, fake.sent

        # a locked paste order changed by hand: its card follows the change, and make names it with the lock
        # command instead of sending the person to run it
        p = order_("still", shots="s02", route="app")["result"]["orders"][0]
        film.cmd_lock(A(film=f, name=f"orders:{p}"))
        res = make_(p)
        assert "Changed since" not in res["line"] and "Not locked yet" not in res["line"], res["line"]
        po = _order(folder, p)
        po["prompt"] += "\n\nAt dawn, on the watch deck."
        _write(folder, po)
        res = make_(p)
        assert f"Changed since the person's yes: {p}. Show this card to the person again" in res["line"], res["line"]
        assert res["command"] == f"si01.py lock orders:still --film {folder}", res["command"]
        assert "At dawn, on the watch deck." in (folder / "orders" / "cards" / f"{p}.md").read_text(encoding="utf-8")

        # a count changed by hand to a word: the card reads it as make does (1), and the cards never stop a make
        po = _order(folder, p)
        po["count"] = "two"
        _write(folder, po)
        make_(p, dry=True)
        make_(p)
        assert "- Keep: 1 picture" in (folder / "orders" / "cards" / f"{p}.md").read_text(encoding="utf-8")

        # two writers of one card at once (a make in the studio, an order from the agent): each has its own
        # temporary file, so the second never finds the first one's gone
        page = folder / "orders" / "cards.html"

        def between(src, dst):
            if dst == page and not getattr(between, "done", False):
                between.done = True
                cards._write(page, "the other writer\n")  # another writer's whole write, between this one's steps
            real_replace(src, dst)

        cards.replace = between
        try:
            cards._write(page, "this writer\n")
        finally:
            cards.replace = real_replace
        assert page.read_text(encoding="utf-8") == "this writer\n"
        assert not [x for x in (folder / "orders").iterdir() if x.name.endswith(".tmp")], "no temporary file is left"
        assert not (folder / "orders" / make.RUNNING).exists()
    finally:
        make._Running.__enter__, cards.replace = real_enter, real_replace
        adapters.ROUTES.clear()
        adapters.ROUTES.update(routes)
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(work)
        fixtures.cleanup(cfg)


def run():
    from si01kit import adapters, film, make, media, order
    from si01kit.out import Problem

    running_case()
    audit_case()
    folder = fixtures.film("make-test", shots=4)
    work = fixtures.workdir("make-fake")
    cfg = fixtures.workdir("make-config")
    env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "APPDATA")}
    routes = dict(adapters.ROUTES)
    f = str(folder)

    def make_(*ids, dry=False):
        return make.cmd_make(A(film=f, orders=list(ids), dry_run=dry))

    def order_(stage, shots="", route="", tool=""):
        return order.cmd_order(A(film=f, stage=stage, shots=shots, tool=tool, route=route, count=None))

    try:
        os.environ["XDG_CONFIG_HOME"] = str(cfg)
        os.environ["APPDATA"] = str(cfg)
        _profile(cfg, {"keys": {"COMFY_API_KEY": "env"}, "local": []})
        fake = _fake(work)
        adapters.ROUTES["router"] = fake  # the route's connector, as make finds it
        data = film.load(folder)
        for s in data["shots"]:
            s["still"], s["take"] = "", ""
            s["action"] = "0-2 s: she turns her head to the camera and holds its gaze."
        film.save(folder, data)

        res = order_("still")
        ids = res["result"]["orders"]
        assert ids == [f"st-s0{i}-01" for i in range(1, 5)], ids
        assert all(_order(folder, i)["route"] == "router" for i in ids)

        # a dry run before the lock: each draft's real request (the key masked), nothing sent, then the lock command
        before = {i: (folder / "orders" / f"{i}.json").read_text(encoding="utf-8") for i in ids}
        res = make_(dry=True)
        pv = res["result"]["previews"]
        assert [p["order"] for p in pv] == ids and not any(p["locked"] for p in pv), pv
        assert ("st-s01-01 is not sent, since it is not locked yet. On the person's yes it would go to Comfy Router "
                "for 1 take:") in res["line"], res["line"][:600]
        assert "router.example.invalid" in res["line"] and '"X-API-Key": "****"' in res["line"], res["line"][:600]
        assert res["command"] == f"si01.py lock orders:still --film {folder}", res["command"]
        assert "Nothing is sent and no card is run without the person's yes" in res["line"], res["line"][-400:]
        assert fake.sent == [] and all((folder / "orders" / f"{i}.json").read_text(encoding="utf-8") == before[i]
                                       for i in ids)

        # not locked: refused with the exact lock command, nothing sent
        try:
            make_()
            raise AssertionError("make sent orders that were not locked")
        except Problem as exc:
            assert f"si01.py lock orders:still --film {folder}" in str(exc), exc
        assert fake.sent == []

        # held: refused, nothing sent, even once locked
        film.cmd_hold(A(film=f, off=False))
        film.cmd_lock(A(film=f, name="orders:still"))
        try:
            make_()
            raise AssertionError("make ran on a held film")
        except Problem as exc:
            assert "Hold is on" in str(exc), exc
        assert fake.sent == []
        film.cmd_hold(A(film=f, off=True))

        # a dry run prints each connector's preview and changes nothing
        before = {i: (folder / "orders" / f"{i}.json").read_text(encoding="utf-8") for i in ids}
        res = make_(dry=True)
        pv = res["result"]["previews"]
        assert len(pv) == 4 and all(p["locked"] for p in pv), res["result"]
        assert "6022 characters" in res["line"] and "router.example.invalid" in res["line"], res["line"][:400]
        assert "st-s01-01 would go to Comfy Router" in res["line"], res["line"][:400]
        assert "not locked" not in res["line"], res["line"][:400]
        assert res["command"] == f"si01.py make --film {folder}", res["command"]
        assert fake.sent == [] and all((folder / "orders" / f"{i}.json").read_text(encoding="utf-8") == before[i]
                                       for i in ids)

        # the first make sends, writing each request id into its order
        res = make_()
        assert sorted(fake.sent) == ids and fake.polled == [], (fake.sent, fake.polled)
        assert sorted(res["result"]["waiting"]) == ids, res["result"]
        for i in ids:
            o = _order(folder, i)
            assert o["status"] == "sent" and len(o["requests"]) == 1 and o["requests"][0]["id"].startswith("fake-"), o
        assert "make" in res["command"], res["command"]

        # the second make collects and sends nothing more
        res = make_()
        assert len(fake.sent) == 4 and len(fake.polled) == 4, (fake.sent, fake.polled)
        assert len(res["result"]["saved"]) == 4, res["result"]
        for i in ids:
            o = _order(folder, i)
            assert o["status"] == "done" and o["results"] == [f"stills/{i}-1.png"], o
            side = json.loads((folder / "stills" / f"{i}-1.json").read_text(encoding="utf-8"))
            assert side["order"] == i and side["request"] == o["requests"][0]["id"] and side["route"] == "router"
            assert side["prompt_hash"] == hashlib.sha256(o["prompt"].encode("utf-8")).hexdigest()
            assert media.info(folder / o["results"][0])["width"] == 1280
        assert any("not the film's" in x for x in res["line"].splitlines()) is False  # 1280x720 is 16:9 too
        # results never become picks by themselves
        assert all(not s["still"] for s in film.load(folder)["shots"])
        assert res["command"].startswith("si01.py pick s01 stills/st-s01-01-1.png"), res["command"]

        # a rerun never sends twice and asks nothing again
        res = make_()
        assert len(fake.sent) == 4 and len(fake.polled) == 4, (fake.sent, fake.polled)
        assert not res["result"]["sent"] and not res["result"]["saved"], res["result"]
        film.cmd_pick(A(film=f, shot="s01", file="stills/st-s01-01-1.png"))
        assert film.shot(film.load(folder), "s01")["still"] == "stills/st-s01-01-1.png"

        # a request a stopped make left half sent is never sent again
        res = order_("still", shots="s02")
        assert res["result"]["orders"] == ["st-s02-02"], res["result"]
        film.cmd_lock(A(film=f, name="orders:still"))
        o = _order(folder, "st-s02-02")
        assert o["status"] == "locked", o["status"]
        o["requests"] = [{"id": "", "at": "2026-11-27T00:00:00+00:00", "status": "sending"}]
        o["status"] = "sent"
        _write(folder, o)
        res = make_("st-s02-02")
        assert len(fake.sent) == 4, fake.sent
        o = _order(folder, "st-s02-02")
        assert o["requests"][0]["status"] == "unknown" and o["status"] == "failed", o
        assert res["result"]["unknown"] == ["st-s02-02"] and "never sent again" in res["line"], res["line"]
        make_("st-s02-02")
        assert len(fake.sent) == 4, fake.sent

        # a take from the picked still: sent, then collected as a video
        res = order_("take", shots="s01")
        assert res["result"]["orders"] == ["tk-s01-01"], res["result"]
        tk = _order(folder, "tk-s01-01")
        assert tk["attach"][0] == {"name": "the first frame, the shot's picked still", "file": "stills/st-s01-01-1.png",
                                   "role": "first_frame"}, tk["attach"]
        # a 4 s shot, and Seedance springs in over its first 3 frames: the cut enters it 3 in, so it runs longer
        assert tk["fields"]["duration"] == 5 and tk["unit"] == "second" and tk["quantity"] == 5, tk
        assert tk["info"]["enter"] == 3 and tk["info"]["her"] is True, tk["info"]
        film.cmd_lock(A(film=f, name="orders:take"))
        make_()
        assert fake.sent[-1] == "tk-s01-01" and len(fake.sent) == 5, fake.sent
        res = make_()
        tk = _order(folder, "tk-s01-01")
        assert tk["status"] == "done" and tk["results"] == ["takes/tk-s01-01-1.mp4"], tk
        info = media.info(folder / tk["results"][0])
        assert info["has_video"] and abs(info["duration"] - 2.0) < 0.2, info
        assert any("shorter than the 5 s" in x for x in res["line"].splitlines()), res["line"]
        assert not film.shot(film.load(folder), "s01")["take"]
        before = (folder / "film.json").read_text(encoding="utf-8")
        res = film.cmd_pick(A(film=f, shot="s01", file=str(folder / tk["results"][0])))
        assert film.shot(film.load(folder), "s01")["enter"] == 3 and "enters it 3 frames in" in res["line"], res
        (folder / "film.json").write_text(before, encoding="utf-8")

        # two takes in one order: two requests, each numbered past the ones already out, two files
        res = order.cmd_order(A(film=f, stage="still", shots="s04", tool="", route="", count=2))
        assert res["result"]["orders"] == ["st-s04-02"] and _order(folder, "st-s04-02")["quantity"] == 2, res["result"]
        film.cmd_lock(A(film=f, name="orders:still"))
        make_("st-s04-02")
        assert fake.sent[-2:] == ["st-s04-02", "st-s04-02"] and fake.seen[-2:] == [0, 1], (fake.sent, fake.seen)
        assert fake.counts[-2:] == [2, 2], fake.counts  # the order's own count: the take number comes from requests
        make_("st-s04-02")
        o = _order(folder, "st-s04-02")
        assert o["status"] == "done" and o["results"] == ["stills/st-s04-02-1.png", "stills/st-s04-02-2.png"], o
        assert len(fake.sent) == 7, fake.sent

        # a connector that posts every take in one call: called once with the takes missing, never again
        whole = _fake(work, whole=True)
        adapters.ROUTES["router"] = whole
        res = order.cmd_order(A(film=f, stage="still", shots="s02", tool="", route="", count=3))
        assert res["result"]["orders"] == ["st-s02-03"], res["result"]
        film.cmd_lock(A(film=f, name="orders:still"))
        make_("st-s02-03")
        o = _order(folder, "st-s02-03")
        assert whole.sent == ["st-s02-03"] and whole.counts == [3], (whole.sent, whole.counts)
        assert len(o["requests"]) == 1 and o["requests"][0]["takes"] == 3 and o["status"] == "sent", o["requests"]
        make_("st-s02-03")
        o = _order(folder, "st-s02-03")
        assert whole.sent == ["st-s02-03"] and len(o["results"]) == 3 and o["status"] == "done", (whole.sent, o)
        adapters.ROUTES["router"] = fake

        # the app route: a paste card, a file saved in drop/, filed by make
        res = order_("still", shots="s03", route="app")
        assert res["result"]["orders"] == ["st-s03-02"] and res["result"]["route"] == "paste", res["result"]
        card = (folder / "orders" / "cards" / "st-s03-02.md").read_text(encoding="utf-8")
        assert "st-s03-02.png" in card and "```prompt" in card and "ChatGPT" in card, card[:400]
        page = (folder / "orders" / "cards.html").read_text(encoding="utf-8")
        assert 'id="st-s03-02"' in page and page.count("data-copy=") >= 3, page[:400]
        assert "src=\"http" not in page and "href=\"http" not in page and "<link" not in page and "<script src" not in page
        # the draft's prompt changed by hand: a dry run writes its card and the page again before anyone pastes it,
        # and says the card waits for the person's yes
        o = _order(folder, "st-s03-02")
        o["prompt"] = o["prompt"].replace("test scene 3", "test scene 3, at dawn on the watch deck")
        _write(folder, o)
        dry = make_(dry=True)
        card = (folder / "orders" / "cards" / "st-s03-02.md").read_text(encoding="utf-8")
        assert "at dawn on the watch deck" in card, card[:600]
        assert "at dawn on the watch deck" in (folder / "orders" / "cards.html").read_text(encoding="utf-8")
        assert "Wrote the paste card of st-s03-02 again" in dry["line"], dry["line"]
        assert "st-s03-02: a paste card" in dry["line"] and "only after their yes: it is not locked yet" in dry["line"]
        assert dry["command"] == f"si01.py lock orders:still --film {folder}", dry["command"]
        assert "Wrote the paste card" not in make_(dry=True)["line"]  # nothing changed since: the card stays
        fixtures.still(folder / "drop", "st-s03-02.png", "purple")
        fixtures.still(folder / "drop", "holiday.png", "teal")
        res = make_()
        filed = res["result"]["filed"]
        assert filed == [{"order": "st-s03-02", "shot": "s03", "file": "stills/st-s03-02-1.png",
                          "from": "drop/st-s03-02.png"}], filed
        assert not (folder / "drop" / "st-s03-02.png").exists() and (folder / "stills" / "st-s03-02-1.png").exists()
        assert (folder / "stills" / "st-s03-02-1.json").exists()
        assert _order(folder, "st-s03-02")["status"] == "done"
        assert res["result"]["stray"] == ["holiday.png"] and (folder / "drop" / "holiday.png").exists(), res["result"]
        assert 'id="st-s03-02"' not in (folder / "orders" / "cards.html").read_text(encoding="utf-8")
        assert len(fake.sent) == 7, fake.sent

        # the agent route: a song through Suno's MCP tools, handed out once, then filed from drop/
        _profile(cfg, {"keys": {}, "apps": ["suno-mcp"], "local": []})
        data = film.load(folder)
        data["song"]["style"] = {"genre": "synthpop at 120 BPM", "voice": "a soft alto", "sounds": "warm pads",
                                 "exclude": "rap"}
        film.save(folder, data)
        res = order_("song")
        assert res["result"]["orders"] == ["sn-song-01"] and res["result"]["route"] == "agent", res["result"]
        try:
            make_("sn-song-01")
            raise AssertionError("make handed out an agent order that was not locked")
        except Problem as exc:
            assert "si01.py lock orders:song" in str(exc), exc
        film.cmd_lock(A(film=f, name="orders:song"))
        res = make_()
        call = res["result"]["agent"][0]
        assert call["tool"] == "audio-create" and "hello world" in call["fields"]["lyrics"], call
        assert call["fields"]["style"] == "synthpop at 120 BPM, a soft alto, warm pads", call["fields"]
        assert call["fields"]["negative_style"] == "rap" and call["fields"]["idempotency_key"].endswith("-sn-song-01")
        assert call["save_as"][0] == str(folder / "drop" / "sn-song-01-1.wav"), call["save_as"]
        assert _order(folder, "sn-song-01")["status"] == "sent"
        res = make_()
        assert res["result"]["agent"][0].get("again") and "call it again only if" in res["line"], res["line"][:300]
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1", folder / "drop" / "sn-song-01-1.wav")
        res = make_()
        assert res["result"]["filed"][0]["file"] == "song/made/sn-song-01-1.wav", res["result"]
        assert _order(folder, "sn-song-01")["status"] == "done"
        assert len(fake.sent) == 7, fake.sent
        assert not (folder / "orders" / make.RUNNING).exists()

        # ---- a scripted connector: the request record, failed takes, the connector's wait, info and meta
        _profile(cfg, {"keys": {"COMFY_API_KEY": "env"}, "local": []})
        sc = _scripted()
        adapters.ROUTES["router"] = sc
        png = fixtures.still(work, "scripted.png", "teal", size="1280x720").read_bytes()
        a = order_("still", shots="s03")["result"]["orders"][0]
        assert a == "st-s03-03", a
        film.cmd_lock(A(film=f, name="orders:still"))

        # the request keeps what send() returned (never its files; bytes become a note), with its take number
        sc.sends = [{"id": "rq-a", "status": "sent", "model": "maker/model-1", "take": 1, "held": "",
                     "check": "https://scripted.example.invalid/rq-a/status", "raw": b"\x00\x01", "outputs": [],
                     "idempotency_key": "k-1", "api_key": "made-up-secret", "headers": {"X-API-Key": "made-up-secret"},
                     "extra": {"token": "made-up-secret", "seed": 3}}]
        make_(a)
        r = _order(folder, a)["requests"][0]
        assert (r["id"], r["take"], r["takes"], r["status"]) == ("rq-a", 1, 1, "sent"), r
        assert r["model"] == "maker/model-1" and r["check"].endswith("/rq-a/status") and r["raw"] == "(2 bytes)", r
        assert "outputs" not in r and r["at"] and r["idempotency_key"] == "k-1" and r["extra"] == {"seed": 3}, r
        assert "made-up-secret" not in (folder / "orders" / f"{a}.json").read_text(encoding="utf-8"), r

        # take 1 fails: it stays in the order, and the same make sends take 2 in its place
        sc.polls["rq-a"] = [{"status": "failed", "error": "The provider failed to make it.",
                             "error_type": "provider_error"}]
        sc.sends = [{"id": "rq-b", "status": "sent"}]
        res = make_(a)
        o = _order(folder, a)
        got = [(x["id"], x["take"], x["status"]) for x in o["requests"]]
        assert got == [("rq-a", 1, "failed"), ("rq-b", 2, "sent")], got
        assert o["requests"][0]["error_type"] == "provider_error" and o["status"] == "sent", o
        assert [x["id"] for x in sc.handed[-1]["requests"]] == ["rq-a"], sc.handed[-1]["requests"]
        assert "(take 1) failed: The provider failed to make it. The failed request stays" in res["line"], res["line"]
        assert "take 2 went out in its place" in res["line"] and res["result"]["waiting"] == [a], res["line"]

        # --wait sleeps for the wait the connector gave (Retry-After), keeps poll info and writes output meta
        clock, naps = [1000.0], []

        def nap(s):
            naps.append(round(s, 3))
            clock[0] += s

        make.time = types.SimpleNamespace(monotonic=lambda: clock[0], sleep=nap, time=time.time)
        sc.polls["rq-b"] = [{"status": "running", "wait": 7, "info": {"draft_task_id": "cgt-1"}},
                            {"status": "done", "facts": {"seed": 5},
                             "outputs": [{"data": png, "ext": ".png", "meta": {"generated_voice_id": "gv-1"}}]}]
        try:
            make.cmd_make(A(film=f, orders=[a], dry_run=False, wait=60))
        finally:
            make.time = time
        assert naps == [7.0], naps
        o = _order(folder, a)
        rb = o["requests"][1]
        assert rb["status"] == "done" and rb["info"] == {"draft_task_id": "cgt-1"} and rb["facts"] == {"seed": 5}, rb
        assert o["status"] == "done" and o["results"] == [f"stills/{a}-1.png"], o
        side = json.loads((folder / "stills" / f"{a}-1.json").read_text(encoding="utf-8"))
        assert side["meta"] == {"generated_voice_id": "gv-1"} and side["take"] == 2 and side["request"] == "rq-b", side

        # a Seedance draft take: its draft task id goes into the take's own record, and make says its final keeps
        # the draft's motion (si01.py order take --final-from)
        d = order.cmd_order(A(film=f, stage="take", shots="s03", tool="", route="", count=None,
                              quality="draft"))["result"]["orders"][0]
        assert _order(folder, d)["route"] == "router" and _order(folder, d)["fields"]["quality"] == "draft"
        film.cmd_lock(A(film=f, name=f"orders:{d}"))
        clip = fixtures.take(work, "draft.mp4", seconds=1.0, size="320x180").read_bytes()
        sc.sends = [{"id": "rq-d", "status": "done",
                     "outputs": [{"data": clip, "ext": ".mp4", "meta": {"draft_task_id": "cgt-made-9"}}]}]
        res = make_(d)
        side = json.loads((folder / "takes" / f"{d}-1.json").read_text(encoding="utf-8"))
        assert side["meta"] == {"draft_task_id": "cgt-made-9"}, side
        assert f"{d} is a draft, and its final keeps its motion" in res["line"], res["line"]
        assert f"si01.py order take --final-from {d}" in res["line"], res["line"]

        # a request whose files could not be saved goes back to "sent", and the next make collects it again
        b = order_("still", shots="s04")["result"]["orders"][0]
        film.cmd_lock(A(film=f, name="orders:still"))
        sc.sends = [{"id": "rq-c", "status": "done", "outputs": [{"data": png, "ext": ".png"}]}]
        real_save = adapters.save_output

        def broken(output, stem, secret=None):
            raise Problem("the disk is full (made up for this test)")

        adapters.save_output = broken
        try:
            res = make_(b)
        finally:
            adapters.save_output = real_save
        o = _order(folder, b)
        assert o["requests"][0]["status"] == "sent" and o["status"] == "sent", o
        assert "could not be saved" in o["requests"][0]["error"] and res["result"]["waiting"] == [b], res["result"]
        assert not list((folder / "stills").glob(f"{b}-*")), list((folder / "stills").glob(f"{b}-*"))
        sc.polls["rq-c"] = [{"status": "done", "outputs": [{"data": png, "ext": ".png"}]}]
        make_(b)
        o = _order(folder, b)
        assert o["status"] == "done" and o["results"] == [f"stills/{b}-1.png"] and "error" not in o["requests"][0], o

        # a send that fails at once is not sent again in the same make; the next make sends a new take
        c = order_("still", shots="s02")["result"]["orders"][0]
        film.cmd_lock(A(film=f, name="orders:still"))
        before = len(sc.sent)
        sc.sends = [{"id": "rq-d", "status": "failed", "error": "refused under its content rules"}] * 3
        res = make_(c)
        o = _order(folder, c)
        assert len(sc.sent) == before + 1 and o["status"] == "locked", (sc.sent, o["status"])
        assert "the next make sends a new take in its place" in res["line"], res["line"]
        sc.sends = [{"id": "rq-e", "status": "failed", "error": "refused under its content rules"}]
        make_(c)
        o = _order(folder, c)
        assert [(x["id"], x["take"]) for x in o["requests"]] == [("rq-d", 1), ("rq-e", 2)], o["requests"]
        assert len(sc.sent) == before + 2, sc.sent

        # the next attempt at that shot takes the failed take's place: only the new attempt is sent
        d = order_("still", shots="s02")["result"]["orders"][0]
        assert d == "st-s02-05" and c == "st-s02-04", (c, d)
        dry = make_(dry=True)
        assert f"{c}: its failed take is not made again, since {d} is its next attempt." in dry["line"], dry["line"]
        film.cmd_lock(A(film=f, name="orders:still"))
        sc.sends = [{"id": "rq-f", "status": "sent"}]
        res = make_()
        assert sc.sent[-1] == "rq-f" and len(sc.sent) == before + 3, sc.sent
        assert _order(folder, c)["status"] == "failed" and len(_order(folder, c)["requests"]) == 2
        assert {"order": c, "by": d} in res["result"]["replaced"], res["result"]
        assert _order(folder, d)["requests"][0]["take"] == 1, _order(folder, d)["requests"]

        # a take refused for its words or pictures is never sent again: the order ends failed, and make says to
        # rewrite the prompt and order a new attempt. Found by poll():
        e = order_("still", shots="s01")["result"]["orders"][0]
        film.cmd_lock(A(film=f, name="orders:still"))
        sc.sends = [{"id": "rq-g", "status": "sent"}]
        sc.polls["rq-g"] = [{"status": "failed", "error": "The provider refused it under its content rules.",
                             "error_type": "content_policy_violation"}]
        make_(e)
        res = make_(e)
        o = _order(folder, e)
        assert o["status"] == "failed" and o["requests"][0]["error_type"] == "content_policy_violation", o
        assert f"{e} (take 1) was refused for its words or pictures: The provider refused it" in res["line"], \
            res["line"]
        assert "It is not sent again, so the order ends failed. Rewrite the prompt" in res["line"], res["line"]
        again = f"si01.py order still --shots s01 --tool {o['tool']} --route {o['route']} --film {folder}"
        assert again in res["line"] and res["result"]["refused"] == [e], res["line"]
        assert res["command"] == again, res["command"]
        sent = len(sc.sent)
        make_(e)
        assert len(sc.sent) == sent and _order(folder, e)["status"] == "failed", sc.sent
        # ...by send() itself, which answers failed with the error type
        g = order_("still", shots="s01")["result"]["orders"][0]
        film.cmd_lock(A(film=f, name="orders:still"))
        sc.sends = [{"id": "rq-h", "status": "failed", "error": "The provider refused the request as written.",
                     "error_type": "invalid_input"}] * 2
        res = make_(g)
        o = _order(folder, g)
        assert o["status"] == "failed" and len(o["requests"]) == 1 and len(sc.sent) == sent + 1, (o, sc.sent)
        assert f"{g} (take 1) was refused as written" in res["line"], res["line"]
        make_(g)
        assert len(sc.sent) == sent + 1, sc.sent
        # ...and by a Problem that send() raises with the error type: kept as a failed take, not a route's stop
        h = order_("still", shots="s01")["result"]["orders"][0]
        film.cmd_lock(A(film=f, name="orders:still"))
        real_send = sc.send

        def refusing(order, folder):
            exc = Problem("The provider refused it under its content rules (a real face in the picture).")
            exc.error_type = "content_policy_violation"
            raise exc

        sc.send = refusing
        try:
            res = make_(h)
            again = make_(h)
        finally:
            sc.send = real_send
        o = _order(folder, h)
        assert o["status"] == "failed" and [(r["status"], r["error_type"]) for r in o["requests"]] == [
            ("failed", "content_policy_violation")], o["requests"]
        assert "was refused for its words or pictures" in res["line"] and "not sent:" not in res["line"], res["line"]
        assert not again["result"]["failed"] and len(o["requests"]) == 1, again["result"]
        assert "the next make sends a new take in its place" not in res["line"]  # a refusal never promises a new take
        # a refused voice design: its new attempt is written with --design
        vd = {"id": "vo-design-01", "stage": "voice", "shot": "", "tool": "elevenlabs-v4", "route": "router",
              "model": "eleven_ttv_v3", "form": "voice-design", "prompt": "A soft alto.\n\nSample text: Stand down.",
              "fields": {"mode": "voice-design"}, "attach": [], "count": 1, "unit": "character", "quantity": 11,
              "status": "draft", "requests": [], "results": [], "note": "", "target": "design"}
        _write(folder, vd)
        film.cmd_lock(A(film=f, name="orders:voice"))
        sc.sends = [{"id": "rq-i", "status": "failed", "error": "The provider refused it under its content rules.",
                     "error_type": "content_policy_violation"}]
        res = make_("vo-design-01")
        assert (f"order a new attempt (si01.py order voice --design --tool elevenlabs-v4 --route router --film {folder})"
                in res["line"]), res["line"]
        assert res["command"] == (f"si01.py order voice --design --tool elevenlabs-v4 --route router --film {folder}"), \
            res["command"]
        assert not (folder / "orders" / make.RUNNING).exists()
    finally:
        adapters.ROUTES.clear()
        adapters.ROUTES.update(routes)
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(folder.parent)
        fixtures.cleanup(work)
        fixtures.cleanup(cfg)
