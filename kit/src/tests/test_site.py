"""The site's build (build/ beside kit/src): the faults the audit of 2026-12-14 found there stay fixed.

- Every build file compiles on the Python the kit asks for (3.10): no f-string written the way only 3.12 allows.
- The API index, the film pages and the library's filter name the prompt kinds the catalog really has.
- The home page's count of reference sheets is the count of her sheets.
- The gates fail what they should: a dash that looks like an em dash, words of the site and the builder that have
  no Markdown twin, a phrase that is not ours in code or broken over two lines, a relative link, a local server
  on any name for this computer or for one on the home network.
- An install file never goes where the build would remove the repository's own files.

In the source tree the test reads the build's own code. Anywhere else (a built plugin, the skill unpacked into a
skills folder) there is no build beside it, and there is nothing to check.
"""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import tokenize
from pathlib import Path

import fixtures

ROOT = fixtures.SCRIPTS.parents[1]
BUILD = ROOT / "build"
NUMBER_WORDS = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}


def _newer_fstrings(source: str) -> list:
    """(line, what) for each f-string field written the way Python 3.12 allows and 3.10 and 3.11 refuse: a backslash,
    a comment or (in a one-line f-string) a line break inside the braces, or the f-string's own quote reused there.
    Python 3.12's tokens show the fields; on 3.10 and 3.11 compile() refuses these anyway."""
    found, stack = [], []  # per open f-string: [its quote, the depth of braces in its current field]
    fstring_tokens = (tokenize.FSTRING_START, tokenize.FSTRING_MIDDLE, tokenize.FSTRING_END)
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.FSTRING_START:
            quote = tok.string.lstrip("rRfFbBuU")
            if stack and stack[-1][1] > 0 and len(stack[-1][0]) == 1 and quote[0] == stack[-1][0]:
                found.append((tok.start[0], "the f-string's own quote reused inside a field"))
            stack.append([quote, 0])
        elif tok.type == tokenize.FSTRING_END:
            stack.pop()
        elif stack:
            level = stack[-1]
            if tok.type in fstring_tokens:  # the literal text of an f-string nested inside an outer field
                if "\\" in tok.string and any(outer[1] > 0 for outer in stack[:-1]):
                    found.append((tok.start[0], "a backslash inside a field"))
            elif tok.type == tokenize.OP and tok.string in "{}":
                level[1] += 1 if tok.string == "{" else -1
            elif level[1] > 0:
                if tok.type == tokenize.STRING:
                    if "\\" in tok.string:
                        found.append((tok.start[0], "a backslash inside a field"))
                    if len(level[0]) == 1 and tok.string.lstrip("rRbBuU")[:1] == level[0]:
                        found.append((tok.start[0], "the f-string's own quote reused inside a field"))
                elif tok.type == tokenize.COMMENT:
                    found.append((tok.start[0], "a comment inside a field"))
                elif tok.type in (tokenize.NL, tokenize.NEWLINE) and len(level[0]) == 1:
                    found.append((tok.start[0], "a line break inside a field of a one-line f-string"))
    return found


def _python_310() -> None:
    sources = sorted(BUILD.glob("*.py"))
    assert len(sources) >= 8, sources
    for path in sources:
        text = path.read_text(encoding="utf-8")
        compile(text, str(path), "exec")  # on 3.10 and 3.11 this alone refuses a backslash inside a field
        if sys.version_info >= (3, 12):
            bad = _newer_fstrings(text)
            assert not bad, f"{path.name}: {bad[:3]}: Python 3.10 cannot read this file"
    # the checker itself: the line that broke pages.py on 3.10, and what 3.10 does allow
    assert sys.version_info < (3, 12) or _newer_fstrings(
        "x = f'<b{\"\" if k == 0 else \" tabindex=\\\"-1\\\"\"}>'\n")
    assert sys.version_info < (3, 12) or not _newer_fstrings(
        "x = f'<b{tabindex}>{d[\"a\"]}{x:>{w}}{{literal}}'\ny = f'''{d['a']}'''\n")


def _prompt_kinds() -> None:
    import build  # noqa: PLC0415 - the build's own code, from the source tree
    import check_catalog  # noqa: PLC0415
    import pages  # noqa: PLC0415

    assert set(pages.PROMPT_KIND_ORDER) == check_catalog.PROMPT_KINDS, (pages.PROMPT_KIND_ORDER,
                                                                        check_catalog.PROMPT_KINDS)
    cat = build.load_catalog()
    used = {p["kind"] for f in cat["films"] for p in f["prompts"]} | {p["kind"] for p in cat["extra_prompts"]}
    site = build.Site(cat, Path(tempfile.gettempdir()) / "si01-never-written", local=False)
    pages.machine_files(site)  # in memory: nothing is written until site.write()
    listed = json.loads(site.files["api/index.json"])["prompt_fields"]["kind"].split(" | ")
    assert used <= set(listed) and set(listed) == check_catalog.PROMPT_KINDS, (listed, used)
    # every kind has its name on the film pages and in the library's filter
    assert set(pages.PROMPT_KIND_LABEL) == check_catalog.PROMPT_KINDS, pages.PROMPT_KIND_LABEL
    js = (BUILD / "static" / "assets" / "library.js").read_text(encoding="utf-8")
    block = js[js.index("var KIND = {"):]
    block = block[:block.index("}")]
    named = set(re.findall(r'^\s*"?([a-z-]+)"?\s*:', block, re.M))
    assert named == check_catalog.PROMPT_KINDS, named

    sheets = cat["site"]["quick"][1].split()[0].lower()
    if sheets in NUMBER_WORDS:
        assert NUMBER_WORDS[sheets] == len(cat["character"]["refs"]), (cat["site"]["quick"][1],
                                                                        len(cat["character"]["refs"]))


class _Site:
    """Just enough of build.Site for one gate."""

    def __init__(self, files: dict, cat: dict | None = None) -> None:
        self.files = {k: v.encode() if isinstance(v, str) else v for k, v in files.items()}
        self.cat = cat or {"site": {}, "builder": {}}
        self.local = True
        self.origin, self.base = "https://example.org", ""


def _gates() -> None:
    import gates  # noqa: PLC0415
    import lint  # noqa: PLC0415
    import mdlite  # noqa: PLC0415

    # dashes: the em dash and its look-alikes fail, a figure dash between words fails, a range of numbers passes
    for text in ("a — b", "a ― b", "a ⸺ b", "a ⸻ b", "a ﹘ b"):
        assert any("em dash" in p for p in lint.style(text)), text
    assert any("en dash" in p for p in lint.style("a ‒ b")) and not lint.style("pages 3–4, 1‒2")

    # a local server: every name for this computer, ComfyUI's public default port left alone (the addresses are put
    # together at run time, so this file passes the same gate)
    private, public = 8100 + 90, 8100 + 88
    for host in ("127.0.0.1", "localhost", "0.0.0.0", "[::1]", "192.168.1.20", "10.0.0.5", "172.16.4.2"):
        assert any("local server" in p for p in lint.leaks(f"http://{host}:{private}")), host
    for text in (f"http://127.0.0.1:{public}", "--host 0.0.0.0", f"http://[::1]:{public}",
                 f"http://192.168.1.20:{public}", f"110.0.0.1:{private}", f"172.32.0.1:{private}"):
        assert not any("local server" in p for p in lint.leaks(text)), text

    # a relative link is refused, so the link gate fails it; a link from the site's root is kept
    html = mdlite.render("[a](../no-such-page/) and [b](./x/) and [c](/manual/cut/)").html
    assert html.count('href="#"') == 2 and 'href="/manual/cut/"' in html, html
    rep = gates.Report()
    gates.gate_links(_Site({"p/index.html": f"<html><body><h1>p</h1>{html}</body></html>",
                            "manual/cut/index.html": "<html><h1>c</h1></html>"}), rep)
    assert rep.count("links") == 2 and all("relative" in m for _, m in rep.problems), rep.problems

    # a phrase that is not ours: broken over two lines, in code, in a Python file; a test phrase, never a real one
    kept = lint.NOT_OURS
    lint.NOT_OURS = ["plain test phrase"]
    try:
        assert lint.not_ours("we used plain test\nphrase once") and lint.not_ours("PLAIN  TEST PHRASE")
        with tempfile.TemporaryDirectory() as tmp:
            rep = gates.Report()
            gates.gate_leaks(_Site({"kit/x.md": "Use `plain test phrase` here.\n", "api/x.json": "{}"}), Path(tmp),
                             rep)
            folder = Path(tmp) / "kit" / "src"
            folder.mkdir(parents=True)
            (folder / "other.py").write_text('PROMPT = "a plain test phrase"\n', encoding="utf-8")
            gates.gate_leaks(_Site({}), Path(tmp), rep)
            hits = sorted(m.split(":")[0] for g, m in rep.problems if g == "private" and "not ours" in m)
            assert hits == ["kit/src/other.py", "kit/x.md"], rep.problems
        # the site's and the builder's own words, which have no Markdown twin
        rep = gates.Report()
        gates.gate_prose(_Site({}, {"site": {"quick": ["ok", "Sheets — ten."]},
                                    "builder": {"kinds": {"still": {"notes": ["Use the plain test phrase."]}}}}), rep)
        where = sorted(m.split(":")[0] for _, m in rep.problems)
        assert where == ["catalog/builder.json.kinds.still.notes[0]", "catalog/site.json.quick[1]"], rep.problems
    finally:
        lint.NOT_OURS = kept


def _install_files() -> None:
    import kitbuild  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        manifests = root / kitbuild.MANIFESTS
        manifests.mkdir(parents=True)
        (root / "x.json").write_text("{}\n", encoding="utf-8")
        for to, ok in (("AGENTS.md", False), ("catalog/x.json", False), (".git/x", False), ("kit/x.json", False),
                       (".claude-plugin/x.json", True), (".agents/plugins/x.json", True)):
            (manifests / "index.json").write_text(json.dumps({"files": [{"to": to, "copy": "x.json"}]}),
                                                  encoding="utf-8")
            try:
                files = kitbuild.install_files({}, root)
            except SystemExit as exc:
                assert not ok, f"{to}: {exc}"
                assert "folder of its own" in str(exc), exc
            else:
                assert ok and list(files) == [to], (to, files)


def run() -> None:
    if not ((BUILD / "gates.py").is_file() and (ROOT / "catalog" / "site.json").is_file()):
        return  # not in the source tree: there is no build to test
    if str(BUILD) not in sys.path:
        sys.path.insert(0, str(BUILD))
    _python_310()
    _prompt_kinds()
    _gates()
    _install_files()
