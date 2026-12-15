"""The gates a build passes before it is shown or shipped.

    python3 build/build.py --check

Every gate reads what the build actually wrote, never what it meant to write.
A gate that cannot run on this machine (no node, no claude) says so in the
report instead of passing silently.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path

import check_catalog
import lint

TEXT_EXT = (".html", ".md", ".txt", ".json", ".xml", ".js", ".css", ".py")
PROSE_EXT = (".html", ".md", ".txt", ".json")


class Report:
    def __init__(self) -> None:
        self.problems: list[tuple[str, str]] = []
        self.notes: list[tuple[str, str]] = []
        self.passed: list[str] = []

    def fail(self, gate: str, message: str) -> None:
        self.problems.append((gate, message))

    def note(self, gate: str, message: str) -> None:
        self.notes.append((gate, message))

    def count(self, gate: str) -> int:
        return sum(1 for g, _ in self.problems if g == gate)


class PageScan(HTMLParser):
    """Links, ids and a few facts of one HTML page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.h1 = 0
        self.img_without_alt = 0
        self.title = ""
        self.description: str | None = None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "h1":
            self.h1 += 1
        if tag == "title":
            self._in_title = True
        if tag == "img" and "alt" not in a:
            self.img_without_alt += 1
        if tag == "meta" and a.get("name") == "description":
            self.description = a.get("content") or ""
        if tag == "meta" and a.get("property") == "og:image" and a.get("content"):
            self.links.append(a["content"])
        for key in ("href", "src", "poster"):
            if a.get(key):
                self.links.append(a[key])
        if a.get("srcset"):
            for part in a["srcset"].split(","):
                part = part.strip().split(" ")[0]
                if part:
                    self.links.append(part)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def text_of(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


# ------------------------------------------------------------------ gates

def gate_films(site, root: Path, rep: Report) -> None:
    gate = "films"
    for slug in site.cat.get("missing_films", []):
        rep.fail(gate, f"{slug}: listed in catalog/films.json but catalog/films/{slug}.json is missing")
    ch = site.cat["character"]
    ids = {"styles": {s["id"] for s in ch["styles"]}, "looks": {x["id"] for x in ch["looks"]}}
    for film in site.cat["films"]:
        result = check_catalog.check_film(film["slug"], ids)
        for err in result.errors:
            rep.fail(gate, f"{film['slug']}: {err}")
        for warn in result.warnings:
            rep.note(gate, f"{film['slug']}: {warn}")


def resolve(site, target: str) -> tuple[str, str] | None:
    """A site file path and fragment for an internal link; None for anything outside the site."""
    origin = site.origin + site.base
    if target.startswith(origin):
        target = target[len(origin):] or "/"
    elif target.startswith(("http://", "https://", "mailto:", "data:", "#", "javascript:")):
        return None
    elif site.base and target.startswith(site.base + "/"):
        target = target[len(site.base):]
    if not target.startswith("/"):
        return None
    path, _, frag = target.partition("#")
    path = path.split("?")[0]
    if path.endswith("/"):
        path += "index.html"
    return path.lstrip("/"), frag


def gate_links(site, rep: Report) -> None:
    gate = "links"
    scans: dict[str, PageScan] = {}
    for path, data in site.files.items():
        if path.endswith(".html"):
            scan = PageScan()
            scan.feed(text_of(data))
            scans[path] = scan
    checked = 0
    external: set[str] = set()
    for path, scan in scans.items():
        for link in scan.links:
            if link in ("#", ""):
                rep.fail(gate, f"{path}: an empty link (a link in the source was refused as unsafe or relative: "
                               f"write it from the site's root, /manual/cut/, or as a full https:// address)")
                continue
            if link.startswith("#"):
                if link[1:] not in scan.ids:
                    rep.fail(gate, f"{path}: no element with the id {link}")
                continue
            hit = resolve(site, link)
            if hit is None:
                if link.startswith("http"):
                    external.add(link)
                continue
            target, frag = hit
            checked += 1
            if target not in site.files:
                rep.fail(gate, f"{path}: link to {link}, but {target} is not in the build")
            elif frag and target in scans and frag not in scans[target].ids:
                rep.fail(gate, f"{path}: link to {link}, but {target} has no element with that id")
    # Addresses inside the Markdown twins, llms.txt and the JSON.
    url_rx = re.compile(re.escape(site.origin + site.base) + r"[^\s\"'<>)\]]*")
    for path, data in site.files.items():
        if path.endswith((".md", ".txt", ".json")):
            for url in set(url_rx.findall(text_of(data))):
                url = url.rstrip(".,;:")
                if "{" in url or url.rstrip("/").endswith("/mcp"):
                    continue
                hit = resolve(site, url)
                if hit is None:
                    continue
                checked += 1
                if hit[0] not in site.files:
                    rep.fail(gate, f"{path}: address {url} is not in the build")
    md_link = re.compile(r"\]\((/[^)\s]*)\)")
    for path, data in site.files.items():
        if path.endswith(".md"):
            for target in set(md_link.findall(text_of(data))):
                hit = resolve(site, site.base + target)
                if hit and hit[0] not in site.files:
                    rep.fail(gate, f"{path}: link to {target} is not in the build")
    rep.note(gate, f"{checked} internal links checked across {len(scans)} pages; {len(external)} outside links not followed")


def gate_leaks(site, root: Path, rep: Report) -> None:
    gate = "private"
    files: dict[str, bytes] = {p: d for p, d in site.files.items() if p.endswith(TEXT_EXT) and not p.startswith("fonts/")}
    for folder in (root / "plugins", root / ".claude-plugin", root / ".agents", root / "kit" / "src", root / "build"):
        if folder.exists():
            for path in folder.rglob("*"):
                if path.is_file() and path.suffix in TEXT_EXT + (".tmpl",) and "__pycache__" not in path.parts:
                    files[str(path.relative_to(root))] = path.read_bytes()
    for name in ("README.md", "LICENSE"):
        if (root / name).exists():
            files[name] = (root / name).read_bytes()
    # The same scan inside the skill zip, as shipped.
    if "kit/si-01-skill.zip" in site.files:
        with zipfile.ZipFile(io.BytesIO(site.files["kit/si-01-skill.zip"])) as zf:
            for name in zf.namelist():
                if name.endswith(TEXT_EXT):
                    files["skill.zip:" + name] = zf.read(name)
    scanned = 0
    for path, data in sorted(files.items()):
        text = text_of(data)
        scanned += 1
        prose = path.endswith(PROSE_EXT)
        for rx, what in lint.LEAKS:
            if what == "a price" and not prose:
                continue
            m = rx.search(text)
            if m:
                rep.fail(gate, f"{path}: {what}: {m.group(0)[:70]!r}")
        # Other projects' names are kept out of everything public: code, prompts and data as well as prose.
        for problem in lint.not_ours(text):
            rep.fail(gate, f"{path}: {problem}")
    # A public build carries no local address at all; the one exception is the documented example
    # for running the MCP server over HTTP on your own machine.
    if not site.local:
        local = re.compile(r"\b(127\.0\.0\.1|localhost)(?!:8765/mcp)(:\d+)?\b")
        for path, data in sorted(site.files.items()):
            if path.endswith(TEXT_EXT):
                m = local.search(text_of(data))
                if m:
                    rep.fail(gate, f"{path}: a local address in a public build: {m.group(0)!r}")
    else:
        rep.note(gate, "preview build: local addresses allowed in site/; run without --local before publishing")
    rep.note(gate, f"{scanned} text files scanned for local paths, addresses, keys, prices and other projects' names")


def gate_prose(site, rep: Report) -> None:
    gate = "voice"
    n = 0
    for path, data in sorted(site.files.items()):
        if not path.endswith(".md") and path not in ("llms.txt", "llms-full.txt"):
            continue
        n += 1
        body = lint.strip_code(text_of(data))
        for problem in lint.not_ours(body) + lint.style(body):
            rep.fail(gate, f"{path}: {problem}")
    # Our words with no Markdown twin: the site's own lines (some are only on the HTML pages) and the builder's.
    for name in ("site", "builder"):
        for where, text in json_strings(site.cat[name], f"catalog/{name}.json"):
            for problem in lint.not_ours(text) + lint.style(lint.strip_code(text)):
                rep.fail(gate, f"{where}: {problem}")
    rep.note(gate, f"{n} Markdown pages, site.json and builder.json read for style and for words that are not ours")


def json_strings(node, where: str):
    """(where, text) for every string in a JSON value."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield from json_strings(value, f"{where}.{key}")
    elif isinstance(node, list):
        for k, value in enumerate(node):
            yield from json_strings(value, f"{where}[{k}]")
    elif isinstance(node, str):
        yield where, node


def gate_html(site, rep: Report) -> None:
    gate = "pages"
    titles: dict[str, str] = {}
    for path, data in sorted(site.files.items()):
        if not path.endswith(".html"):
            continue
        scan = PageScan()
        scan.feed(text_of(data))
        if scan.h1 != 1:
            rep.fail(gate, f"{path}: {scan.h1} h1 headings (one is right)")
        if scan.img_without_alt:
            rep.fail(gate, f"{path}: {scan.img_without_alt} images with no alt attribute")
        if not scan.title.strip():
            rep.fail(gate, f"{path}: no title")
        if not scan.description:
            rep.fail(gate, f"{path}: no description")
        elif len(scan.description) > 330:
            rep.fail(gate, f"{path}: description is {len(scan.description)} characters")
        if scan.title in titles and path != "404.html":
            rep.fail(gate, f"{path}: same title as {titles[scan.title]}")
        titles[scan.title] = path


def gate_counts(site, rep: Report) -> None:
    gate = "counts"
    films = site.cat["films"]
    n_prompts = sum(len(f["prompts"]) for f in films) + len(site.cat["extra_prompts"])
    index = json.loads(text_of(site.files["api/index.json"]))
    api_prompts = json.loads(text_of(site.files["api/prompts.json"]))
    api_films = json.loads(text_of(site.files["api/films.json"]))
    pairs = [
        ("films in api/index.json", index["counts"]["films"], len(films)),
        ("films in api/films.json", len(api_films["films"]), len(films)),
        ("prompts in api/index.json", index["counts"]["prompts"], n_prompts),
        ("prompts in api/prompts.json", len(api_prompts["prompts"]), n_prompts),
        ("prompt count field", api_prompts["count"], n_prompts),
        ("manual pages in api/index.json", index["counts"]["manual"], len(site.cat["manual"])),
    ]
    with zipfile.ZipFile(io.BytesIO(site.files["kit/si-01-skill.zip"])) as zf:
        skill_site = json.loads(zf.read("si-01/data/site.json"))
        skill_prompts = json.loads(zf.read("si-01/data/prompts.json"))
        skill_films = json.loads(zf.read("si-01/data/films.json"))
        manual_refs = [n for n in zf.namelist() if n.startswith("si-01/references/manual/")]
    pairs += [
        ("prompts in the skill", len(skill_prompts["prompts"]), n_prompts),
        ("films in the skill", len(skill_films["films"]), len(films)),
        ("the skill's own count of prompts", skill_site["counts"]["prompts"], n_prompts),
        ("manual pages in the skill", len(manual_refs), len(site.cat["manual"])),
    ]
    ids = [p["id"] for p in api_prompts["prompts"]]
    if len(ids) != len(set(ids)):
        dupes = sorted({i for i in ids if ids.count(i) > 1})[:5]
        rep.fail(gate, f"prompt ids repeat across films: {dupes}")
    for what, got, want in pairs:
        if got != want:
            rep.fail(gate, f"{what}: {got}, but the catalog has {want}")
    for film in films:
        page = text_of(site.files.get(f"films/{film['slug']}/index.html", b""))
        if film["prompts"] and f"All {len(film['prompts'])} prompts" not in page:
            rep.fail(gate, f"{film['slug']}: its page does not show its {len(film['prompts'])} prompts")
    rep.note(gate, f"{len(films)} films, {n_prompts} prompts, {len(site.cat['manual'])} manual pages: the same on every surface")


BUILDER_JS = r"""
const fs = require('fs');
require(process.argv[2]);
const data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const specs = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));
process.stdout.write(JSON.stringify(specs.map(s => globalThis.SI01Builder.build(data, s))));
"""


def builder_specs(data: dict) -> list[dict]:
    """Every model with every choice once, each outfit and look, and text with awkward spacing."""
    specs: list[dict] = [{}, {"kind": "nonsense"}]
    for kind_id, kind in data["kinds"].items():
        text = {name: f"  A  test {name}\twith   odd spacing.\n" for name in kind.get("text", [])}
        for model in kind["models"]:
            specs.append({"kind": kind_id, "model": model["id"]})
            specs.append({"kind": kind_id, "model": model["id"], **text})
            for name, options in (kind.get("choices") or {}).items():
                for option in options:
                    specs.append({"kind": kind_id, "model": model["id"], name: option["id"], **text})
            for look in data["looks"]:
                for style in data["styles"]:
                    specs.append({"kind": kind_id, "model": model["id"], "look": look["id"], "style": style["id"], **text})
            specs.append({"kind": kind_id, "model": model["id"], "wardrobe": "A plain grey coat.", **text})
        for aspect in kind.get("aspects", []):
            specs.append({"kind": kind_id, "aspect": aspect, **text})
        for duration in kind.get("durations", []):
            specs.append({"kind": kind_id, "duration": str(duration), **text})
        specs.append({"kind": kind_id, "model": "no-such-model", "look": "no-such-look", "style": "x", **text})
        # the spacing the two builders must read alike: a byte-order mark, NEL and the separators Python counts as space
        odd = {name: f"\ufeff A\u0085test {name}\u001fwith\u001c\u001dspacing.\ufeff" for name in kind.get("text", [])}
        if odd:
            specs.append({"kind": kind_id, "model": kind["models"][0]["id"], **odd})
    return specs


def gate_builder(site, root: Path, rep: Report) -> None:
    gate = "builder"
    data = json.loads(text_of(site.files["api/builder.json"]))
    sys.dont_write_bytecode = True  # importing the kit's source here must leave no __pycache__ in the repo
    sys.path.insert(0, str(root / "kit" / "src"))
    import si01  # noqa: PLC0415

    specs = builder_specs(data)
    py = [si01.build(dict(s), data) for s in specs]
    for spec, result in zip(specs, py):
        if "{" in re.sub(r"\[[^\]]*\]", "", result["prompt"]) and "{line" in result["prompt"]:
            rep.fail(gate, f"an unfilled value in the prompt for {spec}")
        if not result["prompt"].strip():
            rep.fail(gate, f"an empty prompt for {spec}")
        if (result["kind"] in ("still", "sheet") and "--ar " not in result["prompt"]
                and "\nShape: " not in "\n" + result["prompt"]):
            rep.fail(gate, f"a still or sheet prompt does not say its shape in words for {spec}")
    # Every prompt the builder writes must pass the kit's own checker with nothing to fix.
    flagged = 0
    for spec, result in zip(specs, py):
        fixes = [f["message"] for f in si01.check(result["prompt"], result["kind"]) if f["level"] == "fix"]
        if fixes:
            flagged += 1
            if flagged <= 5:
                rep.fail(gate, f"the checker flags a built prompt {spec}: {fixes[0]}")
    if flagged > 5:
        rep.fail(gate, f"... and {flagged - 5} more built prompts flagged")
    films_prompts = json.loads(text_of(site.files["api/prompts.json"]))["prompts"]
    film_flags = sum(1 for p in films_prompts if "si-01" in p["prompt"].lower()
                     and any(f["level"] == "fix" for f in si01.check(p["prompt"], p.get("kind") if p.get("kind") in ("still", "shot") else None)))
    rep.note(gate, f"{len(specs)} built prompts pass the checker; it flags {film_flags} of the films' "
                   f"{sum(1 for p in films_prompts if 'si-01' in p['prompt'].lower())} prompts that name her (as they ran, some on purpose)")
    node = shutil.which("node")
    if not node:
        rep.note(gate, f"{len(specs)} requests built in Python; node is not installed, so the site's builder was not compared")
        return
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        (tmp_path / "run.js").write_text(BUILDER_JS)
        (tmp_path / "data.json").write_text(json.dumps(data))
        (tmp_path / "specs.json").write_text(json.dumps(specs))
        done = subprocess.run([node, str(tmp_path / "run.js"), str(root / "build" / "static" / "assets" / "builder.js"),
                               str(tmp_path / "data.json"), str(tmp_path / "specs.json")],
                              capture_output=True, text=True, timeout=60)
    if done.returncode != 0:
        rep.fail(gate, f"the site's builder failed under node: {done.stderr.strip()[:300]}")
        return
    js = json.loads(done.stdout)
    differ = 0
    for spec, a, b in zip(specs, py, js):
        if a != b:
            differ += 1
            if differ <= 3:
                keys = [k for k in a if a.get(k) != b.get(k)]
                rep.fail(gate, f"Python and the site disagree on {keys} for {spec}")
    if differ > 3:
        rep.fail(gate, f"...and {differ - 3} more requests where Python and the site disagree")
    rep.note(gate, f"{len(specs)} requests built twice, by the site's builder and by the kit's: {len(specs) - differ} identical")


def rpc(proc, payload) -> dict | list | None:
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    if isinstance(payload, dict) and "id" not in payload:
        return None
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError("the server closed without answering " + str(payload.get("method")))
    return json.loads(line)


def gate_kit(site, root: Path, rep: Report) -> None:
    gate = "kit"
    blob = site.files["kit/si-01-skill.zip"]
    py = sys.executable
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            names = zf.namelist()
            zf.extractall(tmp)
        skill = Path(tmp) / "si-01"
        if not (skill / "SKILL.md").exists():
            rep.fail(gate, "the zip does not unpack to si-01/SKILL.md")
            return
        md = (skill / "SKILL.md").read_text(encoding="utf-8")
        front = re.match(r"\A---\n(.*?)\n---\n", md, re.S)
        if not front:
            rep.fail(gate, "SKILL.md has no front matter")
        else:
            fields = dict(line.split(":", 1) for line in front.group(1).splitlines() if ":" in line and not line.startswith(" "))
            for key, raw in fields.items():  # YAML reads ": " in a plain value as a new key, and " #" as a comment
                value = raw.strip()
                if value and value[0] not in "\"'" and (": " in value or " #" in value):
                    rep.fail(gate, f"SKILL.md's {key.strip()} holds ': ' or ' #' without quotes; quote the value")
            name = fields.get("name", "").strip()
            desc = fields.get("description", "").strip()
            if len(desc) >= 2 and desc[0] == desc[-1] and desc[0] in "\"'":
                desc = desc[1:-1]  # the length the app reads, without the quotes
            if name != "si-01":
                rep.fail(gate, f"SKILL.md name is {name!r}; it must match the folder, si-01")
            if not 20 <= len(desc) <= 200:
                rep.fail(gate, f"SKILL.md description is {len(desc)} characters; keep it between 20 and 200")
            if "<" in desc or ">" in desc:
                rep.fail(gate, "SKILL.md description holds an angle bracket")
        if md.count("\n") > 500:
            rep.fail(gate, f"SKILL.md is {md.count(chr(10))} lines; keep it under 500")
        if "{{" in md:
            rep.fail(gate, "SKILL.md still holds a template value")
        for match in re.findall(r"`((?:references|sheets|scripts|data)/[\w./-]+)`", md):
            if not (skill / match).exists():
                rep.fail(gate, f"SKILL.md points at {match}, which is not in the skill")

        def run(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
            # -I: no user site, no environment: the way a stranger's machine runs it.
            return subprocess.run([py, "-I", str(skill / "scripts" / "si01.py"), *args], input=stdin,
                                  capture_output=True, text=True, timeout=60, cwd=tmp)

        first_film = site.cat["films"][0]["slug"] if site.cat["films"] else ""
        first_page = site.cat["manual"][0]["slug"] if site.cat["manual"] else ""
        commands = [("id",), ("id", "--short"), ("character",), ("character", "breaks"), ("sheets",),
                    ("build", "still", "--scene", "She stands at the rail of a rooftop at dawn."),
                    ("build", "shot", "--scene", "A rooftop.", "--action", "0-5 s: she turns.", "--json"),
                    ("build", "sung", "--line", "Hello, world"), ("find", "her"), ("find", "--kind", "still", "--json"),
                    ("films",), ("manual",)]
        if first_film:
            commands += [("films", first_film, "--log")]
        if first_page:
            commands += [("manual", first_page)]
        for cmd in commands:
            done = run(*cmd)
            if done.returncode != 0 or not done.stdout.strip():
                rep.fail(gate, f"si01.py {' '.join(cmd)} failed: {done.stderr.strip()[-200:] or 'no output'}")
            elif "--json" in cmd:
                try:
                    json.loads(done.stdout)
                except json.JSONDecodeError:
                    rep.fail(gate, f"si01.py {' '.join(cmd)} did not print JSON")
        clean = run("check", "-", stdin=run("build", "still", "--scene", "She stands on a rooftop at dawn.").stdout.split("\n-- ")[0])
        if clean.returncode != 0 or not clean.stdout.startswith("No listed fault found"):
            rep.fail(gate, f"a prompt the kit built does not pass the kit's own check: {clean.stdout.strip()[:240]}")
        broken = run("check", "-", stdin="SI-01 stands bareheaded with glowing eyes and white wings, a katana on her right hip.")
        if broken.returncode != 1 or broken.stdout.count("[fix]") < 4:
            rep.fail(gate, f"the check missed a prompt that breaks her four ways: {broken.stdout.strip()[:240]}")
        sheets = json.loads(run("sheets", "--json").stdout or "[]")
        for sheet in sheets:
            if not Path(sheet["file"]).exists():
                rep.fail(gate, f"the kit lists a sheet that is not in it: {sheet['file']}")
        # the studio's page ships in the kit and opens there, as a person gets it (a build once left it out)
        missing = [n for n in ("index.html", "studio.css", "studio.js") if not (skill / "scripts" / "studio" / n).is_file()]
        if missing:
            rep.fail(gate, f"the kit has no scripts/studio/{', '.join(missing)}, so si01.py studio cannot open")
        else:
            studio = subprocess.run([py, "-I", str(skill / "scripts" / "tests" / "run.py"), "studio"], capture_output=True,
                                    text=True, timeout=600, cwd=tmp)
            if "1 of 1 passed" not in studio.stdout:
                rep.fail(gate, "the studio's own test fails in the kit as a person gets it: "
                         + (studio.stdout + studio.stderr).strip()[-240:])

        # A whole conversation with the server over stdio.
        proc = subprocess.Popen([py, "-I", str(skill / "scripts" / "si01_mcp.py")], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=tmp)
        calls = 0
        try:
            init = rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                              "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                         "clientInfo": {"name": "gate", "version": "1"}}})
            if init.get("result", {}).get("protocolVersion") != "2025-11-25":
                rep.fail(gate, f"initialize did not agree on the protocol version: {str(init)[:200]}")
            rpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
            if "result" not in rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "ping"}):
                rep.fail(gate, "ping was not answered")
            disc = rpc(proc, {"jsonrpc": "2.0", "id": 3, "method": "server/discover"})
            if "2026-07-28" not in disc.get("result", {}).get("supportedVersions", []):
                rep.fail(gate, "server/discover does not list the 2026-07-28 revision")
            tools = rpc(proc, {"jsonrpc": "2.0", "id": 4, "method": "tools/list"})["result"]["tools"]
            listed = {t["name"] for t in tools}
            wanted = {t["name"] for t in site.cat["mcp"]["tools"]}
            if listed != wanted:
                rep.fail(gate, f"the server lists {sorted(listed)}, the catalog names {sorted(wanted)}")
            for tool in tools:
                if len(tool["description"]) > 300:
                    rep.fail(gate, f"{tool['name']}: its description is {len(tool['description'])} characters (300 at most)")
            some_id = site.cat["films"][0]["prompts"][0]["id"] if site.cat["films"] and site.cat["films"][0]["prompts"] else "none.none"
            samples = [
                ("si01_character", {}), ("si01_character", {"part": "id"}),
                ("si01_write_prompt", {"kind": "still", "scene": "She stands at a rail at dawn.", "framing": "close"}),
                ("si01_write_prompt", {"kind": "shot", "scene": "A rooftop.", "action": "0-5 s: she turns.", "camera": "push"}),
                ("si01_write_prompt", {"kind": "sung", "line": "Hello, world", "scene": "The vault."}),
                ("si01_find_prompts", {"query": "her", "limit": 3}), ("si01_find_prompts", {"kind": "still", "limit": 2}),
                ("si01_prompt", {"id": some_id}), ("si01_films", {}), ("si01_manual", {}),
                ("si01_check", {"prompt": "SI-01 with glowing eyes and wings."}),
            ]
            if first_film:
                samples.append(("si01_films", {"slug": first_film, "log": True}))
            if first_page:
                samples.append(("si01_manual", {"page": first_page}))
            for n, (name, args) in enumerate(samples, 10):
                reply = rpc(proc, {"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {"name": name, "arguments": args}})
                calls += 1
                result = reply.get("result")
                if not result or result.get("isError") or not result["content"][0]["text"].strip():
                    rep.fail(gate, f"{name} {args} did not answer: {str(reply)[:240]}")
            wrong = rpc(proc, {"jsonrpc": "2.0", "id": 90, "method": "tools/call",
                               "params": {"name": "si01_write_prompt", "arguments": {"kind": "still", "framing": "sideways"}}})
            if not wrong.get("result", {}).get("isError"):
                rep.fail(gate, "a wrong choice was accepted in silence by si01_write_prompt")
            unknown = rpc(proc, {"jsonrpc": "2.0", "id": 91, "method": "no/such"})
            if unknown.get("error", {}).get("code") != -32601:
                rep.fail(gate, "an unknown method did not get -32601")
            resources = rpc(proc, {"jsonrpc": "2.0", "id": 92, "method": "resources/list"})["result"]["resources"]
            for res in resources[:4] + resources[-2:]:
                read = rpc(proc, {"jsonrpc": "2.0", "id": 93, "method": "resources/read", "params": {"uri": res["uri"]}})
                if not read.get("result", {}).get("contents", [{}])[0].get("text", "").strip():
                    rep.fail(gate, f"resource {res['uri']} is empty")
            prompts = rpc(proc, {"jsonrpc": "2.0", "id": 94, "method": "prompts/list"})["result"]["prompts"]
            for prompt in prompts:
                got = rpc(proc, {"jsonrpc": "2.0", "id": 95, "method": "prompts/get",
                                 "params": {"name": prompt["name"], "arguments": {prompt["arguments"][0]["name"]: "a test"}}})
                if not got.get("result", {}).get("messages"):
                    rep.fail(gate, f"prompt {prompt['name']} returned no message")
        except Exception as exc:  # the gate reports; it does not crash the build
            rep.fail(gate, f"the MCP conversation broke: {type(exc).__name__}: {exc}")
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            stray = proc.stderr.read().strip()
            if stray:
                rep.note(gate, f"the server wrote to stderr: {stray[:200]}")
        rep.note(gate, f"the skill unpacks to {len(names)} files, {len(blob) / 1e6:.1f} MB; "
                       f"{len(commands) + 3} commands and {calls} tool calls answered from a clean folder")

    claude = shutil.which("claude")
    if not claude:
        rep.note(gate, "claude is not installed here: the plugin and marketplace manifests were not validated")
        return
    for what, target in (("the plugin", root / "plugins" / "si-01"), ("the marketplace", root)):
        done = subprocess.run([claude, "plugin", "validate", "--strict", str(target)], capture_output=True, text=True, timeout=120)
        out = (done.stdout + done.stderr).strip()
        if done.returncode != 0:
            rep.fail(gate, f"claude plugin validate --strict refused {what}: {out[-400:]}")
        else:
            rep.note(gate, f"claude plugin validate --strict passed {what}")


GATES = [("films", gate_films), ("links", gate_links), ("private", gate_leaks), ("voice", gate_prose),
         ("pages", gate_html), ("counts", gate_counts), ("builder", gate_builder), ("kit", gate_kit)]


def run(site, root: Path) -> int:
    rep = Report()
    for name, gate in GATES:
        try:
            if name in ("films", "private", "builder", "kit"):
                gate(site, root, rep)
            else:
                gate(site, rep)
        except Exception as exc:
            rep.fail(name, f"the gate itself failed: {type(exc).__name__}: {exc}")
    print()
    for name, _ in GATES:
        n = rep.count(name)
        print(f"  {'FAIL' if n else 'pass'}  {name:8s} {str(n) + ' problems' if n else ''}")
        for gate, note in rep.notes:
            if gate == name:
                print(f"          {note}")
    if rep.problems:
        print()
        shown: dict[str, int] = {}
        for gate, message in rep.problems:
            shown[gate] = shown.get(gate, 0) + 1
            if shown[gate] <= 25:
                print(f"  [{gate}] {message}")
        for gate, n in shown.items():
            if n > 25:
                print(f"  [{gate}] ...and {n - 25} more")
    print(f"\n{'NOT READY' if rep.problems else 'READY'}: {len(rep.problems)} problems")
    return 1 if rep.problems else 0
