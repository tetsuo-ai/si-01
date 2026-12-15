"""Build the kit from the catalog: the skill, its zip, the reference sheets zip,
and the plugin with the install files every agent reads.

The install files come from the templates in kit/src/manifests/ (index.json
lists them): Claude Code and Grok Build read .claude-plugin/, Codex and other
Agent Plugins 1.0 hosts read plugin.json and mcp.json, Antigravity reads
.antigravity-plugin/plugin.json and mcp_config.json, and Codex finds the plugin
through .agents/plugins/marketplace.json. The same skill is also written to
.agents/skills/si-01, where Codex, Antigravity and other agents look in a
workspace.

The kit's data always carries the public address, also in a --local preview
build, because the plugin folder is committed and installed from the repo.
"""

from __future__ import annotations

import io
import json
import posixpath
import re
import zipfile
from pathlib import Path

import pages

SKILL = "si-01"
FIXED_TIME = (2026, 1, 1, 0, 0, 0)  # the same bytes for the same content
PLUGIN_DIR = f"plugins/{SKILL}"  # from the repository root
WORKSPACE_SKILL = f".agents/skills/{SKILL}"  # the skill again, where agents look in a workspace
MANIFESTS = Path("kit") / "src" / "manifests"
KEEP_OUT = ("catalog", "kit", "build", "_work", "site", ".git")  # folders no install file goes into


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.external_attr = (0o755 if name.endswith(".py") else 0o644) << 16
            stored = name.endswith((".jpg", ".png", ".webp", ".zip", ".woff2"))
            info.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
            zf.writestr(info, files[name])
    return buf.getvalue()


def public_site(site):
    """The same site with public addresses, whatever this build is for."""
    if not site.local:
        return site
    twin = type(site)(site.cat, site.out, False)
    twin.asset_version = site.asset_version
    return twin


def fill(template: str, values: dict[str, str]) -> str:
    def swap(match):
        key = match.group(1)
        if key not in values:
            raise SystemExit(f"kit template: unknown value {{{{{key}}}}}")
        return values[key]

    return re.sub(r"\{\{(\w+)\}\}", swap, template)


def fill_json(node, values: dict, where: str):
    """Fill {{key}} in every key and string of a JSON template. A string that is only {{key}} takes the value as it
    is, so a list stays a list; a {{key}} inside a longer string, or in a key, must be text."""
    def text(s: str) -> str:
        def swap(match):
            key = match.group(1)
            if key not in values:
                raise SystemExit(f"{where}: unknown value {{{{{key}}}}}")
            if not isinstance(values[key], str):
                raise SystemExit(f"{where}: {{{{{key}}}}} is not text, so it must fill a whole value")
            return values[key]
        return re.sub(r"\{\{(\w+)\}\}", swap, s)

    if isinstance(node, dict):
        return {text(k): fill_json(v, values, where) for k, v in node.items()}
    if isinstance(node, list):
        return [fill_json(v, values, where) for v in node]
    if isinstance(node, str):
        whole = re.fullmatch(r"\{\{(\w+)\}\}", node)
        if whole and whole.group(1) in values:
            return values[whole.group(1)]
        return text(node)
    return node


def install_values(cat: dict, site_url: str, root: Path) -> dict:
    """What the install files say: the shared words in kit/src/manifests/index.json, then the catalog's name,
    version and addresses, so every agent's manifest says the same."""
    index = json.loads((root / MANIFESTS / "index.json").read_text(encoding="utf-8"))
    s = cat["site"]
    values = dict(index["values"])
    values.update({
        "name": SKILL,
        "title": s["name"],
        "studio": s["studio"],
        "studio_url": s.get("studio_url") or site_url,
        "version": cat["mcp"]["server"]["version"],
        "site_url": site_url,
        "repo_url": s["repo_url"],
        "repo_slug": s["repo_slug"],
        "plugin_dir": PLUGIN_DIR,
        "server": f"skills/{SKILL}/scripts/si01_mcp.py",
        "logo": "assets/logo.svg",
    })
    return values


def install_files(values: dict, root: Path) -> dict[str, bytes]:
    """Every install file, keyed by its path from the repository root, as kit/src/manifests/index.json lists them."""
    folder = root / MANIFESTS
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    out: dict[str, bytes] = {}
    for entry in index["files"]:
        to = fill_json(entry["to"], values, "kit/src/manifests/index.json")
        if not isinstance(to, str) or to.startswith("/") or ".." in to.split("/"):
            raise SystemExit(f"kit/src/manifests/index.json: {to!r} is not a path inside the repository")
        # build_all writes each folder of install files whole and removes every other file in it, so an install
        # file at the top of the repository, or among its sources, would take everything else there with it.
        if "/" not in to or to.split("/")[0] in KEEP_OUT:
            raise SystemExit(f"kit/src/manifests/index.json: {to} would be written into a folder of the repository's "
                             "own files, and the build removes every other file in a folder it writes; give an "
                             "install file a folder of its own, such as .claude-plugin/ or .agents/plugins/")
        if to in out:
            raise SystemExit(f"kit/src/manifests/index.json: two install files go to {to}")
        if "copy" in entry:
            source = root / entry["copy"]
            if not source.is_file():
                raise SystemExit(f"kit/src/manifests/index.json: {entry['copy']} is missing")
            out[to] = source.read_bytes()
            continue
        where = f"kit/src/manifests/{entry['from']}"
        try:
            template = json.loads((folder / entry["from"]).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"{where}: {exc}") from None
        out[to] = (json.dumps(fill_json(template, values, where), indent=1) + "\n").encode()
    return out


def kit_links(pub, md: str, here: str) -> str:
    """Point the site's links at the skill's own files where it has them, else at the public site.
    `here` is the folder of the file inside the skill: "", "references" or "references/manual"."""
    def target(path: str) -> str:
        page = path.split("#", 1)[0]
        local = {"/using/": "references/using.md", "/universe/": "references/universe.md", "/make/": "references/make.md",
                 "/films/": "references/films.md"}.get(page)
        if page.startswith("/character/"):
            local = "references/character.md"
        m = re.fullmatch(r"/manual/([\w-]+)/", page)
        if m:
            local = f"references/manual/{m.group(1)}.md"
        if local:
            return posixpath.relpath(local, here or ".")
        return pub.abs(path)
    return re.sub(r"\]\((/[^)\s]*)\)", lambda m: "](" + target(m.group(1)) + ")", md)


LICENSE_NOTE = """Everything in scripts/ is under the MIT licence below, except the fonts in scripts/fonts, which are under the
SIL Open Font License: its text is beside them.

SI-01, her name, her reference sheets and pictures, the prompts, the lyric sheets and the films belong to
AgenC Studios and are not under the MIT licence. What you may make with them: references/using.md
({using_url}).

"""


def skill_files(site, root: Path) -> dict[str, bytes]:
    """Every file of the skill, keyed by its path inside the skill folder."""
    pub = public_site(site)
    cat = pub.cat
    ch = cat["character"]
    films = cat["films"]
    files: dict[str, bytes] = {}

    def put(path: str, content) -> None:
        files[path] = content.encode("utf-8") if isinstance(content, str) else content

    def put_json(path: str, data) -> None:
        put(path, json.dumps(data, ensure_ascii=False, indent=1) + "\n")

    # data: what the script and the server read
    prompts = [pages.public_prompt(pub, p) for p in pages.all_prompts(pub)]
    film_data = []
    for film in films:
        entry = pages.public_film(pub, film)
        entry["story"] = pages.subst(pub, film.get("story", ""))
        if film.get("record"):
            entry["log"] = pages.subst(pub, pages.strip_first_h1(film["record"]["body"]))
        film_data.append(entry)
    manual = [{"slug": d["slug"], "title": d["meta"].get("title", ""), "summary": d["meta"].get("summary", ""),
               "group": d["meta"].get("group", ""), "url": pub.abs(f"/manual/{d['slug']}/"),
               "body": pages.subst(pub, pages.strip_first_h1(d["body"]))} for d in cat["manual"]]
    put_json("data/character.json", pages.public_character(pub))
    put_json("data/builder.json", pages.builder_data(pub))
    put_json("data/prompts.json", {"count": len(prompts), "prompts": prompts})
    put_json("data/films.json", {"films": film_data})
    put_json("data/manual.json", {"manual": manual})
    put_json("data/mcp.json", cat["mcp"])
    put_json("data/site.json", {"name": cat["site"]["name"], "studio": cat["site"]["studio"],
                                "url": pub.origin + pub.base + "/", "repo": cat["site"]["repo_url"],
                                "counts": {"films": len(films), "prompts": len(prompts), "manual": len(manual)}})

    # scripts
    for name in ("si01.py", "si01_mcp.py"):
        put(f"scripts/{name}", (root / "kit" / "src" / name).read_bytes())
    # the production package, its offline tests, the fonts the words layer draws with, and the studio's page
    for folder in ("si01kit", "tests", "fonts", "studio"):
        src_dir = root / "kit" / "src" / folder
        if src_dir.is_dir():
            for f in sorted(src_dir.rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts and not f.name.endswith((".pyc", ".tmp")):
                    put(f"scripts/{folder}/{f.relative_to(src_dir).as_posix()}", f.read_bytes())
    # the routing data: every tool, and the tools ranked per stage
    for name in ("tools.json", "routes.json"):
        f = root / "catalog" / name
        if f.exists():
            put(f"data/{name}", f.read_bytes())

    # sheets: 1600-pixel copies; the full-size ones are in the reference sheets zip
    for ref in ch["refs"]:
        stem = Path(ref["download"]).stem
        jpg = root / "catalog" / "media" / "refs" / f"{stem}.jpg"
        if not jpg.exists():
            raise SystemExit(f"kit: {jpg} is missing (build/media.py ref makes it)")
        put(f"sheets/{stem}.jpg", jpg.read_bytes())

    # references: the pages an agent reads on demand
    put("references/character.md", kit_links(pub, pages.character_md(pub), "references") + "\n")
    for key in ("make", "universe", "using"):
        page = cat["pages"][key]
        put(f"references/{key}.md", kit_links(pub,
            f"# {page['meta'].get('title', key)}\n\n{page['meta'].get('summary', '')}\n\n"
            + pages.subst(pub, pages.strip_first_h1(page["body"])).rstrip() + "\n", "references"))
    for d in cat["manual"]:
        put(f"references/manual/{d['slug']}.md", kit_links(pub,
            f"# {d['meta'].get('title', d['slug'])}\n\n{d['meta'].get('summary', '')}\n\n"
            + pages.subst(pub, pages.strip_first_h1(d["body"])).rstrip() + "\n", "references/manual"))
    # the stage guides for making a whole film
    guides = root / "kit" / "src" / "guides"
    if guides.is_dir():
        for f in sorted(guides.glob("*.md")):
            put(f"references/{f.name}", kit_links(pub, pages.subst(pub, f.read_text(encoding="utf-8")), "references"))
    film_lines = ["# The films", "",
                  "Each film's story, numbers and production log: `python3 scripts/si01.py films SLUG --log`.",
                  "Each film's prompts: `python3 scripts/si01.py find --film SLUG`.", ""]
    for film in films:
        film_lines.append(f"- **{film['title']}** (`{film['slug']}`, {film.get('released', '')}): {film.get('logline', '')} "
                          f"{len(film['prompts'])} prompts. {pub.abs('/films/' + film['slug'] + '/')}")
    put("references/films.md", "\n".join(film_lines) + "\n")

    # SKILL.md
    blocks = {b["id"]: b for b in ch["id_block"]["blocks"]}
    lines = {x["id"]: x for x in ch["id_block"]["lines"]}
    manual_rows = "\n".join(
        f"| {d['meta'].get('title', d['slug'])}: {d['meta'].get('summary', '').rstrip('.')[0].lower()}{d['meta'].get('summary', '').rstrip('.')[1:]} "
        f"| `references/manual/{d['slug']}.md` |"
        for d in cat["manual"])
    values = {
        "summary": ch["summary"],
        "id_full": blocks["full"]["text"],
        "id_short": blocks["short"]["text"],
        "line_sword": lines["sword"]["text"],
        "line_nosword": lines["nosword"]["text"],
        "line_lock": lines["lock"]["text"],
        "regulation": "\n".join(f"- **{k['title']}.** {pages.subst(pub, k['text'])}" for k in ch["regulation"]),
        "breaks": "\n".join(f"- **{n['title']}** {pages.subst(pub, n['text'])}" for n in ch["breaks"]),
        "rules": "\n".join(f"{k}. {pages.subst(pub, r)}" for k, r in enumerate(ch["rules"], 1)),
        "sheets": "\n".join(f"- `sheets/{Path(r['download']).stem}.jpg`: {r['title']}. {r['about']}" for r in ch["refs"]),
        "manual_rows": manual_rows,
        "film_count": str(len(films)),
        "prompt_count": f"{len(prompts):,}",
        "site_url": pub.origin + pub.base + "/",
        "using_url": pub.abs("/using/"),
        "sheets_zip_url": pub.abs("/kit/si-01-reference-sheets.zip"),
    }
    put("SKILL.md", kit_links(pub, fill((root / "kit" / "src" / "SKILL.md").read_text(encoding="utf-8"), values), ""))
    put("LICENSE.txt", LICENSE_NOTE.format(using_url=pub.abs("/using/")) + "MIT License" + (root / "LICENSE").read_text(encoding="utf-8").split("MIT License", 1)[-1])
    return files


def build_all(site, root: Path) -> None:
    pub = public_site(site)
    cat = site.cat
    files = skill_files(site, root)

    # the site's downloads
    site.put("kit/si-01-skill.zip", zip_bytes({f"{SKILL}/{k}": v for k, v in files.items()}))
    site.put("kit/SKILL.md", files["SKILL.md"])
    sheets: dict[str, bytes] = {}
    listing = ["SI-01: reference sheets", "", "Attach one or two of these to a prompt.",
               "They are full-size JPEGs. The same sheets as PNG are on the character page.", ""]
    for ref in cat["character"]["refs"]:
        png = root / "catalog" / ref["download"].lstrip("/")
        full = png.with_name(png.stem + ".full.jpg")
        if not full.exists():
            raise SystemExit(f"kit: {full} is missing (ffmpeg -i {png.name} -q:v 1 {full.name})")
        sheets[f"si-01-reference-sheets/{png.stem}.jpg"] = full.read_bytes()
        listing.append(f"{png.stem}.jpg: {ref['title']}. {ref['about']}")
    listing += ["", f"Her ID block and how to use these: {pub.abs('/character/')}",
                f"What you may do with them: {pub.abs('/using/')}", ""]
    sheets["si-01-reference-sheets/README.txt"] = "\n".join(listing).encode("utf-8")
    site.put("kit/si-01-reference-sheets.zip", zip_bytes(sheets))

    # the plugin and every agent's install files, written into the repo so it installs straight from it
    src = root / "kit" / "src"
    values = install_values(cat, pub.origin + pub.base + "/", root)
    values.update({"skill_zip_url": pub.abs("/kit/si-01-skill.zip"), "using_url": pub.abs("/using/")})
    plugin: dict[str, bytes] = {f"skills/{SKILL}/{k}": v for k, v in files.items()}
    plugin["README.md"] = fill((src / "PLUGIN_README.md").read_text(encoding="utf-8"),
                               {k: v for k, v in values.items() if isinstance(v, str)}).encode()
    elsewhere: dict[str, dict[str, bytes]] = {}  # install files outside the plugin, by folder
    for path, data in install_files(values, root).items():
        if path.startswith(PLUGIN_DIR + "/"):
            rel = path[len(PLUGIN_DIR) + 1:]
            if rel in plugin:
                raise SystemExit(f"kit/src/manifests/index.json: {path} would replace a file of the plugin")
            plugin[rel] = data
        else:
            folder, _, name = path.rpartition("/")
            elsewhere.setdefault(folder, {})[name] = data
    write_tree(root / PLUGIN_DIR, plugin)
    for folder, tree in sorted(elsewhere.items()):
        write_tree(root / folder, tree)
    write_tree(root / WORKSPACE_SKILL, files)


def write_tree(folder: Path, files: dict[str, bytes]) -> None:
    """Write exactly these files into the folder, removing anything else that was there."""
    keep = set()
    for rel, data in files.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != data:
            target.write_bytes(data)
        if rel.endswith(".py"):
            target.chmod(0o755)
        keep.add(target.resolve())
    for path in sorted(folder.rglob("*"), reverse=True):
        if path.is_file() and path.resolve() not in keep:
            path.unlink()
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
