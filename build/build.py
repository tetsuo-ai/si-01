#!/usr/bin/env python3
"""Build the SI-01 site and kit from catalog/ (standard library only).

    python3 build/build.py                 # site/ and the plugin (plugins/, .claude-plugin/, .agents/), public links
    python3 build/build.py --local         # links for a local preview (python3 -m http.server in site/)
    python3 build/build.py --check         # build, then run the gates (links, leaks, parity)

Everything public comes from catalog/: the character (character.json), the films
(films/*.json), their prompts (prompts/*.json), the manual and the making-of
records (Markdown), and the builder's templates (builder.json). The site, the
Markdown twins, the JSON API, llms.txt, the skill and the MCP server's data are
all written from those files, so they cannot disagree.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))

import mdlite  # noqa: E402
import pages  # noqa: E402
import kitbuild  # noqa: E402

CATALOG = ROOT / "catalog"
SRC = ROOT / "build" / "static"
OUT = ROOT / "site"


def read_json(path: Path):
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def split_front_matter(text: str) -> tuple[dict, str]:
    """`---` front matter of simple `key: value` lines, then the body."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 4)
    if end < 0:
        return {}, text
    meta: dict = {}
    for line in text[4:end].splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if re.fullmatch(r"-?\d+", value):
            meta[key.strip()] = int(value)
        else:
            meta[key.strip()] = value
    return meta, text[end + 5 :].lstrip("\n")


def load_markdown_dir(folder: Path) -> list[dict]:
    docs = []
    for path in sorted(folder.glob("*.md")):
        meta, body = split_front_matter(path.read_text(encoding="utf-8"))
        slug = meta.get("slug") or re.sub(r"^\d+[-_]", "", path.stem)
        docs.append({"slug": slug, "meta": meta, "body": body, "path": path})
    docs.sort(key=lambda d: (d["meta"].get("order", 999), d["slug"]))
    return docs


def load_catalog() -> dict:
    site = read_json(CATALOG / "site.json")
    character = read_json(CATALOG / "character.json")
    builder = read_json(CATALOG / "builder.json")
    mcp = read_json(CATALOG / "mcp.json")
    order = read_json(CATALOG / "films.json")
    films = []
    missing = []
    for slug in order["order"]:
        if not (CATALOG / "films" / f"{slug}.json").exists():
            missing.append(slug)  # the gates fail on this; a preview build carries on
            continue
        film = read_json(CATALOG / "films" / f"{slug}.json")
        if film.get("slug") != slug:
            raise SystemExit(f"films/{slug}.json: slug is {film.get('slug')!r}")
        prompts_path = CATALOG / "prompts" / f"{slug}.json"
        film["prompts"] = read_json(prompts_path) if prompts_path.exists() else []
        record_path = CATALOG / "records" / f"{slug}.md"
        if record_path.exists():
            meta, body = split_front_matter(record_path.read_text(encoding="utf-8"))
            film["record"] = {"meta": meta, "body": body}
        films.append(film)
    extra_prompts = []
    for path in sorted((CATALOG / "prompts").glob("_*.json")):
        extra_prompts.extend(read_json(path))  # character sheets and other prompts that belong to no film
    pages_md = {}
    for path in sorted((CATALOG / "pages").glob("*.md")):
        meta, body = split_front_matter(path.read_text(encoding="utf-8"))
        pages_md[path.stem] = {"meta": meta, "body": body}
    return {
        "site": site,
        "character": character,
        "builder": builder,
        "mcp": mcp,
        "films": films,
        "featured": order.get("featured"),
        "missing_films": missing,
        "shelf": order.get("shelf", []),
        "extra_prompts": extra_prompts,
        "manual": load_markdown_dir(CATALOG / "manual"),
        "pages": pages_md,
    }


class Site:
    """Collects every output file, then writes them in one pass."""

    def __init__(self, cat: dict, out: Path, local: bool):
        self.cat = cat
        self.out = out
        self.local = local
        site = cat["site"]
        self.base = "" if local else site.get("base_path", "").rstrip("/")
        self.origin = "http://127.0.0.1:8801" if local else site["site_url"].rstrip("/")
        self.files: dict[str, bytes] = {}
        self.pages: list[dict] = []  # for the sitemap, llms.txt and the link gate
        self.asset_version = ""

    # -- addressing -------------------------------------------------------
    def url(self, path: str) -> str:
        """A site-absolute path for href/src."""
        if path.startswith(("http://", "https://", "#", "mailto:")):
            return path
        return self.base + (path if path.startswith("/") else "/" + path)

    def abs(self, path: str) -> str:
        return self.origin + self.url(path)

    # -- output -----------------------------------------------------------
    def put(self, path: str, content: str | bytes) -> None:
        path = path.lstrip("/")
        if path in self.files:
            raise SystemExit(f"two outputs for {path}")
        self.files[path] = content.encode("utf-8") if isinstance(content, str) else content

    def put_json(self, path: str, data) -> None:
        self.put(path, json.dumps(data, ensure_ascii=False, indent=1) + "\n")

    def page(self, path: str, *, title: str, description: str, body: str, md: str | None = None,
             section: str = "", image: str | None = None, kind: str = "page", listed: bool = True,
             wide: bool = False, scripts: tuple[str, ...] = ()) -> None:
        """Register an HTML page at a clean URL (`/x/` writes x/index.html) and
        its Markdown twin (`/x.md`)."""
        path = "/" + path.strip("/") + ("/" if path.strip("/") else "")
        file_path = (path.strip("/") + "/index.html") if path != "/" else "index.html"
        md_path = None
        if md is not None:
            md_path = (path.strip("/") + ".md") if path != "/" else "index.md"
            self.put(md_path, md.rstrip() + "\n")
        doc = pages.shell(self, path=path, title=title, description=description, body=body,
                          section=section, image=image, md_path=md_path, wide=wide, scripts=scripts)
        self.put(file_path, doc)
        self.pages.append({"path": path, "title": title, "description": description, "md": md_path,
                           "kind": kind, "listed": listed})

    def copy_tree(self, src: Path, dest: str) -> int:
        count = 0
        if not src.exists():
            return 0
        for path in sorted(src.rglob("*")):
            if path.is_file() and not path.name.startswith("."):
                self.put(f"{dest.strip('/')}/{path.relative_to(src).as_posix()}", path.read_bytes())
                count += 1
        return count

    def write(self) -> None:
        """Bring the output folder in line with this build: write what changed, remove what is gone.
        The folder is never emptied, so a preview server keeps answering during a build."""
        keep = set()
        for rel, data in sorted(self.files.items()):
            target = self.out / rel
            keep.add(target)
            if target.exists() and target.stat().st_size == len(data) and target.read_bytes() == data:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if self.out.exists():
            for path in sorted(self.out.rglob("*"), reverse=True):
                if path.is_file() and path not in keep:
                    path.unlink()
                elif path.is_dir() and not any(path.iterdir()):
                    path.rmdir()


def static_assets(site: Site) -> None:
    """CSS, JS and fonts. The stylesheet and scripts carry a content hash in
    their query string so a deploy never serves a stale copy."""
    digest = hashlib.sha256()
    for path in sorted((SRC / "assets").rglob("*")):
        if path.is_file():
            digest.update(path.read_bytes())
    site.asset_version = digest.hexdigest()[:10]
    site.copy_tree(SRC / "assets", "assets")
    site.copy_tree(SRC / "fonts", "fonts")
    site.copy_tree(SRC / "root", "")
    site.copy_tree(CATALOG / "media", "media")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--local", action="store_true", help="links for a local preview on 127.0.0.1:8801")
    ap.add_argument("--check", action="store_true", help="run the gates after the build")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    cat = load_catalog()
    site = Site(cat, Path(args.out), args.local)
    static_assets(site)
    pages.build_all(site)
    kitbuild.build_all(site, ROOT)
    pages.machine_files(site)
    site.write()

    n_html = sum(1 for p in site.files if p.endswith(".html"))
    n_md = sum(1 for p in site.files if p.endswith(".md"))
    n_json = sum(1 for p in site.files if p.endswith(".json"))
    size = sum(len(b) for b in site.files.values())
    print(f"built {len(site.files)} files ({n_html} pages, {n_md} markdown, {n_json} json, {size / 1e6:.1f} MB) -> {site.out}")

    if args.check:
        import gates  # noqa: PLC0415

        raise SystemExit(gates.run(site, ROOT))


if __name__ == "__main__":
    main()
