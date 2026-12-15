"""Install files: every agent's manifest names the same plugin, version and words, keeps to the rules its own docs
give (Claude Code, Agent Plugins 1.0 for Codex, Antigravity), and points at files that are there.

In the source tree (kit/src) the files come from build/kitbuild.py and kit/src/manifests/, the way the build writes
them. In a built plugin (plugins/si-01/skills/si-01/scripts) the test reads the plugin's own files, and the
repository's marketplace files when it sits in a checkout. Anywhere else (the skill unpacked into a skills folder)
there is no install file to check.

In every one of those places SKILL.md's front matter must read as strict YAML (Codex and the Claude apps' upload
read it that way), and the MCP server must answer a wrong call with a message, never a crash or a path on this
machine.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import fixtures

SCRIPTS = fixtures.SCRIPTS
NAME = "si-01"
PLUGIN = f"plugins/{NAME}"
SERVER = f"skills/{NAME}/scripts/si01_mcp.py"
PATHS = {
    "claude_market": ".claude-plugin/marketplace.json",
    "claude_plugin": f"{PLUGIN}/.claude-plugin/plugin.json",
    "claude_mcp": f"{PLUGIN}/.mcp.json",
    "codex_market": ".agents/plugins/marketplace.json",
    "agent_plugin": f"{PLUGIN}/plugin.json",
    "agent_mcp": f"{PLUGIN}/mcp.json",
    "ag_plugin": f"{PLUGIN}/.antigravity-plugin/plugin.json",
    "ag_mcp": f"{PLUGIN}/mcp_config.json",
}
AT_ROOT = ("claude_market", "codex_market")  # outside the plugin folder: only in a checkout of the repository
AP_PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AP_MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
AG_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"
# Agent Plugins 1.0: a closed manifest, and its name rule.
AP_FIELDS = {"$schema", "name", "version", "description", "author", "homepage", "repository", "license", "keywords",
             "extensions"}
AP_NAME = re.compile(r"^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")
AP_STDIO = {"type", "command", "args", "env", "cwd"}
# Antigravity's plugin.json schema (closed), and the kebab-case name that `agy plugin validate --strict` asks for.
AG_FIELDS = {"$schema", "name", "displayName", "display_name", "description", "version", "disabled", "logo",
             "suggestedPrompts", "suggested_prompts", "skills", "author", "homepage", "repository", "license",
             "keywords", "extensions"}
AG_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
AG_LOGO = re.compile(r"^(?![A-Za-z][A-Za-z0-9+.-]*:)(?!/)\S.*\.(png|svg|jpe?g|webp)$", re.I)
AG_STDIO = {"command", "args", "env", "cwd", "disabled", "enabledTools", "disabledTools", "tools", "timeoutSeconds"}
CODEX_INSTALL = {"AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE"}
CODEX_AUTH = {"ON_INSTALL", "ON_USE"}


def _source():
    """(files, exists) as build/kitbuild.py writes them from kit/src, or None outside the source tree."""
    root = SCRIPTS.parents[1]
    if not ((SCRIPTS / "manifests" / "index.json").is_file() and (root / "build" / "kitbuild.py").is_file()):
        return None
    if str(root / "build") not in sys.path:
        sys.path.insert(0, str(root / "build"))
    import kitbuild  # the build's own code, so this test reads what the build writes

    site = json.loads((root / "catalog" / "site.json").read_text(encoding="utf-8"))
    mcp = json.loads((root / "catalog" / "mcp.json").read_text(encoding="utf-8"))
    site_url = site["site_url"].rstrip("/") + site.get("base_path", "").rstrip("/") + "/"
    files = kitbuild.install_files(kitbuild.install_values({"site": site, "mcp": mcp}, site_url, root), root)

    def exists(rel: str) -> bool:  # a path inside the plugin, found where the build copies it from
        skill = f"skills/{NAME}/"
        if rel == skill + "SKILL.md":
            return (SCRIPTS / "SKILL.md").is_file()
        if rel.startswith(skill + "scripts/"):
            return (SCRIPTS / rel[len(skill + "scripts/"):]).is_file()
        return f"{PLUGIN}/{rel}" in files

    return files, exists


def _built():
    """(files, exists) read from a built plugin around this test, or None when it is not in one."""
    plugin = SCRIPTS.parents[2]  # scripts -> si-01 -> skills -> the plugin folder
    if not (plugin / ".claude-plugin" / "plugin.json").is_file():
        return None
    repo = plugin.parents[1]
    files = {}
    for key, rel in PATHS.items():
        path = (repo / rel) if key in AT_ROOT else (plugin / rel[len(PLUGIN) + 1:])
        if key in AT_ROOT and not (repo / PATHS["claude_market"]).is_file():
            continue  # an installed copy of the plugin, away from the repository
        if path.is_file():
            files[rel] = path.read_bytes()
    try:  # the icon the manifests name, so its shape is checked too
        logo = json.loads(files[PATHS["ag_plugin"]]).get("logo", "")
    except (KeyError, ValueError, AttributeError):
        logo = ""
    if isinstance(logo, str) and logo.endswith(".svg") and (plugin / logo).is_file():
        files[f"{PLUGIN}/{logo}"] = (plugin / logo).read_bytes()

    def exists(rel: str) -> bool:
        return (plugin / rel).is_file()

    return files, exists


def problems(files: dict[str, bytes], exists) -> list[str]:
    """Every rule an install file breaks, in plain words. `files` is keyed by the path from the repository root;
    `exists(rel)` says whether a path inside the plugin folder is there."""
    bad: list[str] = []
    docs: dict[str, dict] = {}
    for key, rel in PATHS.items():
        if rel not in files:
            if key not in AT_ROOT or any(PATHS[k] in files for k in AT_ROOT):
                bad.append(f"{rel} is missing")
            continue
        raw = files[rel]
        if not raw.endswith(b"\n"):
            bad.append(f"{rel} does not end with a new line")
        try:
            docs[key] = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            bad.append(f"{rel} is not JSON: {exc}")
            continue
        text = raw.decode("utf-8")
        if "—" in text:
            bad.append(f"{rel} holds an em dash")
        if re.search(r"[$€£]\s?\d", text):
            bad.append(f"{rel} holds a price")

    def server_ok(where: str, args, root_var: str) -> None:
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            bad.append(f"{where}: args must be a list of strings")
            return
        if args[:1] != [f"{root_var}/{SERVER}"]:
            bad.append(f"{where}: the server is {args[:1]}, not {root_var}/{SERVER}")
        elif not exists(SERVER):
            bad.append(f"{where}: {SERVER} is not in the plugin")

    # Claude Code and Grok Build
    cp = docs.get("claude_plugin")
    if cp is not None:
        if cp.get("name") != NAME:
            bad.append(f"{PATHS['claude_plugin']}: name is {cp.get('name')!r}")
        for field in ("version", "description"):
            if not isinstance(cp.get(field), str) or not cp.get(field):
                bad.append(f"{PATHS['claude_plugin']}: no {field}")
    cm = docs.get("claude_mcp")
    if cm is not None:
        entry = (cm.get("mcpServers") or {}).get(NAME) or {}
        if entry.get("command") != "python3":
            bad.append(f"{PATHS['claude_mcp']}: the {NAME} server does not run python3")
        server_ok(PATHS["claude_mcp"], entry.get("args"), "${CLAUDE_PLUGIN_ROOT}")
    cmk = docs.get("claude_market")
    if cmk is not None:
        entry = next((p for p in cmk.get("plugins", []) if p.get("name") == NAME), None)
        if not entry:
            bad.append(f"{PATHS['claude_market']} does not list {NAME}")
        elif entry.get("source") != f"./{PLUGIN}":
            bad.append(f"{PATHS['claude_market']}: {NAME} comes from {entry.get('source')!r}, not ./{PLUGIN}")

    # Agent Plugins 1.0 (Codex, Cursor, VS Code, Copilot)
    ap = docs.get("agent_plugin")
    if ap is not None:
        where = PATHS["agent_plugin"]
        if ap.get("$schema") != AP_PLUGIN_SCHEMA:
            bad.append(f"{where}: $schema must be {AP_PLUGIN_SCHEMA}")
        if set(ap) - AP_FIELDS:
            bad.append(f"{where}: fields outside Agent Plugins 1.0: {sorted(set(ap) - AP_FIELDS)}")
        name = ap.get("name", "")
        if not (isinstance(name, str) and 1 <= len(name) <= 64 and AP_NAME.match(name)):
            bad.append(f"{where}: name {name!r} breaks the Agent Plugins name rule")
        for field in ("version", "description", "homepage", "repository", "license"):
            if field in ap and not isinstance(ap[field], str):
                bad.append(f"{where}: {field} must be text")
        author = ap.get("author", {})
        if not isinstance(author, dict) or set(author) - {"name", "email", "url"} or \
                not all(isinstance(v, str) for v in author.values()):
            bad.append(f"{where}: author must be an object of name, email and url")
        if not (isinstance(ap.get("keywords", []), list) and all(isinstance(k, str) for k in ap.get("keywords", []))):
            bad.append(f"{where}: keywords must be a list of strings")
        ext = ap.get("extensions", {})
        if not isinstance(ext, dict) or not all(isinstance(v, dict) for v in ext.values()):
            bad.append(f"{where}: each extension must be an object")
            ext = {}
        face = (ext.get("com.openai") or {}).get("interface")
        if face is not None:  # Codex's listing; the limits are the ones its submission page gives
            for field, most in (("displayName", 30), ("shortDescription", 30), ("longDescription", 4000),
                                ("developerName", 80), ("category", 80)):
                value = face.get(field)
                if not isinstance(value, str) or not value.strip() or len(value) > most:
                    bad.append(f"{where}: interface.{field} must be text of 1 to {most} characters")
            prompts = face.get("defaultPrompt", [])
            if not isinstance(prompts, list) or len(prompts) > 3 or len(set(prompts)) != len(prompts) or \
                    not all(isinstance(p, str) and 0 < len(p) <= 128 for p in prompts):
                bad.append(f"{where}: interface.defaultPrompt must be up to three different prompts of 128 characters")
            if "brandColor" in face and not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(face["brandColor"])):
                bad.append(f"{where}: interface.brandColor must be #RRGGBB")
            for field in ("composerIcon", "logo"):
                path = face.get(field, "")
                if not (isinstance(path, str) and path.startswith("./") and ".." not in path and exists(path[2:])):
                    bad.append(f"{where}: interface.{field} must be a ./ path to a file in the plugin")
    am = docs.get("agent_mcp")
    if am is not None:
        where = PATHS["agent_mcp"]
        if am.get("$schema") != AP_MCP_SCHEMA:
            bad.append(f"{where}: $schema must be {AP_MCP_SCHEMA}")
        if set(am) != {"$schema", "mcpServers"}:
            bad.append(f"{where}: only $schema and mcpServers belong at the top")
        entry = (am.get("mcpServers") or {}).get(NAME)
        if not isinstance(entry, dict):
            bad.append(f"{where}: no {NAME} server")
        else:
            if entry.get("type") != "stdio" or set(entry) - AP_STDIO:
                bad.append(f"{where}: the {NAME} server must be type stdio with only {sorted(AP_STDIO)}")
            command = entry.get("command")
            if not isinstance(command, str) or not command or "${" in command or " " in command:
                bad.append(f"{where}: command must be one executable name with no variable")
            if set(entry.get("env", {})) & {"PLUGIN_ROOT", "PLUGIN_DATA"}:
                bad.append(f"{where}: env may not set PLUGIN_ROOT or PLUGIN_DATA")
            if "cwd" in entry and not re.match(r"^(?:\./|\$\{PLUGIN_ROOT\}(?:/|$)|\$\{PLUGIN_DATA\}(?:/|$))",
                                                entry["cwd"]):
                bad.append(f"{where}: cwd must start with ./, ${{PLUGIN_ROOT}} or ${{PLUGIN_DATA}}")
            server_ok(where, entry.get("args"), "${PLUGIN_ROOT}")
    cx = docs.get("codex_market")
    if cx is not None:
        where = PATHS["codex_market"]
        if not isinstance(cx.get("name"), str) or not cx.get("name"):
            bad.append(f"{where}: no name")
        entry = next((p for p in cx.get("plugins", []) if p.get("name") == NAME), None)
        if not entry:
            bad.append(f"{where} does not list {NAME}")
        else:
            source = entry.get("source", {})
            path = source.get("path") if isinstance(source, dict) else source
            if isinstance(source, dict) and source.get("source") != "local":
                bad.append(f"{where}: {NAME} must be a local entry")
            if path != f"./{PLUGIN}":
                bad.append(f"{where}: {NAME} comes from {path!r}, not ./{PLUGIN}")
            policy = entry.get("policy", {})
            if policy.get("installation") not in CODEX_INSTALL or policy.get("authentication") not in CODEX_AUTH:
                bad.append(f"{where}: policy needs installation and authentication from the documented values")
            if not isinstance(entry.get("category"), str) or not entry.get("category"):
                bad.append(f"{where}: every plugin entry needs a category")

    # Antigravity
    ag = docs.get("ag_plugin")
    if ag is not None:
        where = PATHS["ag_plugin"]
        if ag.get("$schema", AG_SCHEMA) != AG_SCHEMA:
            bad.append(f"{where}: $schema must be {AG_SCHEMA}")
        if set(ag) - AG_FIELDS:
            bad.append(f"{where}: fields outside Antigravity's schema: {sorted(set(ag) - AG_FIELDS)}")
        if not AG_NAME.match(str(ag.get("name", ""))):
            bad.append(f"{where}: name must be lowercase kebab-case")
        title = ag.get("displayName", "")
        if not isinstance(title, str) or not title or re.match(r"(?i)(antigravity|gemini|claude|cursor)\b", title):
            bad.append(f"{where}: displayName must name the product, with no agent's name in front")
        prompts = ag.get("suggestedPrompts", [])
        if not isinstance(prompts, list) or len(prompts) > 3 or not all(isinstance(p, str) and p.strip() for p in prompts):
            bad.append(f"{where}: suggestedPrompts must be up to three prompts")
        logo = ag.get("logo")
        if logo is not None and not (isinstance(logo, str) and AG_LOGO.match(logo) and ".." not in logo and exists(logo)):
            bad.append(f"{where}: logo must be a relative path to a picture in the plugin")
        author = ag.get("author")
        if isinstance(author, dict):
            if set(author) - {"name", "email", "url"} or not str(author.get("url", "https://")).startswith("https://"):
                bad.append(f"{where}: author takes name, email and an https url")
        elif author is not None and not isinstance(author, str):
            bad.append(f"{where}: author must be text or an object")
        for field in ("version", "description", "homepage", "repository", "license"):
            if field in ag and not isinstance(ag[field], str):
                bad.append(f"{where}: {field} must be text")
        if "skills" in ag:
            bad.append(f"{where}: the skill is in the default skills/ folder, so name no other")
    agm = docs.get("ag_mcp")
    if agm is not None:
        where = PATHS["ag_mcp"]
        if set(agm) != {"mcpServers"}:
            bad.append(f"{where}: only mcpServers belongs at the top")
        entry = (agm.get("mcpServers") or {}).get(NAME)
        if not isinstance(entry, dict):
            bad.append(f"{where}: no {NAME} server")
        else:
            if set(entry) - AG_STDIO or not isinstance(entry.get("command"), str) or not entry.get("command"):
                bad.append(f"{where}: a stdio server takes a command and only {sorted(AG_STDIO)}")
            if set(entry.get("env", {})) & {"PLUGIN_ROOT", "PLUGIN_DATA"}:
                bad.append(f"{where}: env may not repeat PLUGIN_ROOT or PLUGIN_DATA")
            server_ok(where, entry.get("args"), "${PLUGIN_ROOT}")

    # One plugin in every manifest
    plugins = {k: docs[k] for k in ("claude_plugin", "agent_plugin", "ag_plugin") if k in docs}
    for field in ("name", "version", "description", "homepage", "repository", "license", "keywords"):
        seen = {json.dumps(d.get(field)) for d in plugins.values()}
        if len(seen) > 1:
            bad.append(f"the manifests disagree on {field}: {sorted(seen)}")
    if "claude_market" in docs and "claude_plugin" in docs:
        entry = next((p for p in docs["claude_market"].get("plugins", []) if p.get("name") == NAME), {})
        if entry.get("description") != docs["claude_plugin"].get("description"):
            bad.append("the Claude marketplace describes the plugin in other words than its manifest")
    prompts = [json.dumps(d) for d in (((docs.get("agent_plugin") or {}).get("extensions") or {}).get("com.openai", {})
                                       .get("interface", {}).get("defaultPrompt"),
                                       (docs.get("ag_plugin") or {}).get("suggestedPrompts")) if d is not None]
    if len(set(prompts)) > 1:
        bad.append("Codex and Antigravity offer different starter prompts")
    return bad


def _logo_ok(svg: bytes) -> bool:
    """Codex takes an SVG icon with a square viewBox of at least 48 by 48."""
    m = re.search(rb'viewBox="\s*0\s+0\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s*"', svg)
    return bool(m) and float(m.group(1)) == float(m.group(2)) >= 48


def _fill_rules() -> None:
    """kitbuild.fill_json keeps lists whole, fills text inside text, and refuses an unknown or misplaced value."""
    import kitbuild

    values = {"name": "si-01", "keywords": ["a", "b"]}
    got = kitbuild.fill_json({"{{name}}": {"k": "{{keywords}}", "s": "./plugins/{{name}}", "n": 3}}, values, "t")
    assert got == {"si-01": {"k": ["a", "b"], "s": "./plugins/si-01", "n": 3}}, got
    for template in ({"x": "{{nope}}"}, {"x": "see {{keywords}}"}, {"{{keywords}}": 1}):
        try:
            kitbuild.fill_json(template, values, "t")
        except SystemExit as exc:
            assert "t: " in str(exc), exc
        else:
            raise AssertionError(f"fill_json took {template}")


def front_matter_problems(md: str) -> list:
    """What a strict YAML reader refuses in SKILL.md's front matter: a plain value holding ": " or " #", or starting
    with a sign YAML reads as its own, and a quoted value left open. Such a value goes in double quotes."""
    m = re.match(r"\A---\n(.*?)\n---\n", md, re.S)
    if not m:
        return ["SKILL.md has no front matter"]
    bad = []
    for n, line in enumerate(m.group(1).splitlines(), 2):
        key, sep, value = line.partition(":")
        value = value.strip()
        if not sep or not value or not re.fullmatch(r" *[\w-]+", key) or re.fullmatch(r"[|>][+-]?\d*", value):
            continue  # not a key, a key whose value is on the lines below, or a block of text
        where = f"SKILL.md line {n} ({key.strip()})"
        if value[0] == '"':
            if len(value) < 2 or not value.endswith('"') or re.search(r'(?<!\\)"', value[1:-1]):
                bad.append(f"{where}: its double-quoted value is not closed once at the end")
        elif value[0] == "'":
            if len(value) < 2 or not value.endswith("'") or "'" in value[1:-1].replace("''", ""):
                bad.append(f"{where}: its single-quoted value is not closed once at the end")
        elif ": " in value or " #" in value or value.endswith(":") or value[0] in "#[]{}&*!%@`|>" \
                or value[:2] in ("- ", "? ", ": "):
            bad.append(f"{where}: a strict YAML reader stops here; put the value in double quotes")
    return bad


def _skill_front_matter() -> None:
    skill_md = SCRIPTS / "SKILL.md" if (SCRIPTS / "SKILL.md").is_file() else SCRIPTS.parent / "SKILL.md"
    if not skill_md.is_file():
        return
    md = skill_md.read_text(encoding="utf-8")
    bad = front_matter_problems(md)
    assert not bad, "SKILL.md's front matter is not strict YAML:\n  " + "\n  ".join(bad)
    try:  # where PyYAML is at hand, the real reader agrees
        import yaml  # noqa: PLC0415
    except ImportError:
        yaml = None
    if yaml is not None:
        front = yaml.safe_load(re.match(r"\A---\n(.*?)\n---\n", md, re.S).group(1))
        assert front["name"] == NAME and 20 <= len(front["description"]) <= 200, front
    # A broken front matter is caught: the description this file once had, unquoted, and a quote left open.
    for broken in ("description: Make work with SI-01, AgenC Studios' lead character: her ID block.",
                   'description: "Make work with SI-01.', "description: #1 kit"):
        assert front_matter_problems(f"---\nname: si-01\n{broken}\n---\n"), f"not caught: {broken}"
    for fine in ('description: "Make work with SI-01: her file."', "description: Make work with SI-01.",
                 "description: >", "metadata:\n  author: AgenC Studios"):
        assert not front_matter_problems(f"---\nname: si-01\n{fine}\n---\n"), f"refused: {fine}"


def _mcp_cases() -> None:
    """A wrong call to the MCP server gets an answer the model can act on, never "Internal error"; over HTTP no
    answer names a folder on this machine, even with the kit's data missing; a wrong option on its command line is
    a sentence, not a traceback; and si01_check's schema offers every kind the tool takes."""
    server = SCRIPTS / "si01_mcp.py"
    if not server.is_file():
        return
    import si01  # noqa: PLC0415
    import si01_mcp  # noqa: PLC0415

    def call(method: str, params) -> dict:
        return si01_mcp.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})

    def tool(name: str, args) -> dict:
        reply = call("tools/call", {"name": name, "arguments": args})
        assert "result" in reply, f"{name} {args}: {reply}"
        return reply["result"]

    for name, args in (("si01_write_prompt", {"kind": ["still"]}), ("si01_write_prompt", {"kind": "still", "scene": {"a": 1}}),
                       ("si01_manual", {"section": "x"}), ("si01_manual", {"page": ["x"], "section": 5})):
        assert tool(name, args)["isError"], f"{name} {args} was taken"
    for t in si01.load("mcp")["tools"]:
        got = tool(t["name"], {"bogus": 1})
        assert got["isError"] and "Unknown argument: bogus" in got["content"][0]["text"], f"{t['name']}: {got}"
    for method, params in (("tools/call", {"name": ["x"]}), ("resources/read", {"uri": 5}), ("tools/call", "x"),
                           ("prompts/get", {"name": "sung", "arguments": {"line": 5}}),
                           ("prompts/get", {"name": "sung", "arguments": "x"})):
        reply = call(method, params)
        assert reply.get("error", {}).get("code") == -32602, f"{method} {params}: {reply}"

    # si01_check takes the kinds its schema offers, and no other (the catalog's schema in the source tree)
    catalog = SCRIPTS.parents[1] / "catalog" / "mcp.json"
    doc = json.loads(catalog.read_text(encoding="utf-8")) if catalog.is_file() else si01.load("mcp")
    schema = next(t for t in doc["tools"] if t["name"] == "si01_check")["inputSchema"]["properties"]["kind"]
    taken = {k for k in ("still", "shot", "sung", "sheet", "take", "talk", "cut", "sound")
             if not tool("si01_check", {"prompt": "SI-01 on a rooftop.", "kind": k})["isError"]}
    assert taken == set(schema["enum"]), f"si01_check takes {sorted(taken)}, its schema offers {schema['enum']}"

    # Over HTTP, with the kit's data gone (all of it, then all but mcp.json): an answer the client gets, with no
    # folder of this machine in it, and the missing file named in the server's own log.
    saved = (si01.LOCAL_FILES, si01.DATA, dict(si01._cache))
    mcp_json = si01.DATA / "mcp.json"
    with tempfile.TemporaryDirectory() as empty:
        try:
            si01.LOCAL_FILES, si01.DATA = False, Path(empty)
            for method, params in (("tools/list", {}), ("tools/call", {"name": "si01_films", "arguments": {}}),
                                   ("resources/read", {"uri": "si01://films"})):
                if method != "tools/list" and mcp_json.is_file():
                    (Path(empty) / "mcp.json").write_bytes(mcp_json.read_bytes())
                si01._cache.clear()
                log = io.StringIO()
                with contextlib.redirect_stderr(log):
                    reply = call(method, params)
                said = reply.get("error", {}).get("message", "") + "".join(
                    c.get("text", "") for c in reply.get("result", {}).get("content", []))
                assert said and empty not in said and str(si01.KIT) not in said, f"{method}: {reply}"
                assert empty in log.getvalue(), f"{method}: the server's log does not name the missing file"
        finally:
            si01.LOCAL_FILES, si01.DATA = saved[0], saved[1]
            si01._cache.clear()
            si01._cache.update(saved[2])

    # The command line: a wrong option, or a port that is taken, is one sentence and exit 2.
    with socket.socket() as taken_port:
        taken_port.bind(("127.0.0.1", 0))
        taken_port.listen(1)
        port = str(taken_port.getsockname()[1])
        cases = [["--http"], ["--http", "abc"], ["--http", "8765", "--host"], ["--port", "5"], ["--http", "99999"]]
        if os.name != "nt":  # Windows lets a second server take a port in use, so it would start and wait there
            cases.append(["--http", port])
        for argv in cases:
            proc = subprocess.run([sys.executable, "-I", str(server), *argv], capture_output=True, text=True,
                                  timeout=30, stdin=subprocess.DEVNULL)
            assert proc.returncode == 2 and "Traceback" not in proc.stderr and proc.stderr.startswith("si01_mcp: "), \
                f"si01_mcp.py {' '.join(argv)}: exit {proc.returncode}, {proc.stderr[-300:]}"

    # Over HTTP on this computer's own address, a page from another site is refused (the MCP spec's guard against DNS
    # rebinding); an MCP client, which sends no Origin, and a page served from this computer are answered.
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "-I", str(server), "--http", str(port)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy from the environment
    try:
        deadline = time.time() + 20
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                assert proc.poll() is None and time.time() < deadline, f"si01_mcp.py --http {port} did not start"
                time.sleep(0.1)
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode()
        for origin, want in ((None, 200), ("http://localhost:5173", 200), ("http://evil.example", 403)):
            headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
            if origin:
                headers["Origin"] = origin
            req = urllib.request.Request(f"http://127.0.0.1:{port}/mcp", data=body, headers=headers, method="POST")
            try:
                with direct.open(req, timeout=10) as reply:
                    got = reply.status
            except urllib.error.HTTPError as exc:
                got = exc.code
            assert got == want, f"Origin {origin}: {got}, not {want}"
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def run() -> None:
    _skill_front_matter()
    _mcp_cases()
    found = _source()
    if found is not None:
        files, exists = found
        _fill_rules()
        logo = [rel for rel in files if rel.endswith(".svg")]
        assert set(files) == set(PATHS.values()) | set(logo), \
            f"kit/src/manifests/index.json lists files this test does not check: {sorted(set(files) - set(PATHS.values()))}"
    else:
        found = _built()
        if found is None:
            return  # the skill alone, unpacked into a skills folder: no install files around it
        files, exists = found
    bad = problems(files, exists)
    for rel in [r for r in files if r.endswith(".svg")]:
        if not _logo_ok(files[rel]):
            bad.append(f"{rel} needs a square viewBox of at least 48 by 48")
    # A manifest with a broken rule is caught: break three on purpose.
    broken = dict(files)
    ap = json.loads(files[PATHS["agent_plugin"]])
    ap["displayName"] = "SI-01"
    broken[PATHS["agent_plugin"]] = (json.dumps(ap) + "\n").encode()
    ag = json.loads(files[PATHS["ag_plugin"]])
    ag["suggestedPrompts"] = ["one", "two", "three", "four"]
    broken[PATHS["ag_plugin"]] = (json.dumps(ag) + "\n").encode()
    am = json.loads(files[PATHS["agent_mcp"]])
    am["mcpServers"][NAME]["args"] = ["${PLUGIN_ROOT}/skills/si-01/scripts/missing.py"]
    broken[PATHS["agent_mcp"]] = (json.dumps(am) + "\n").encode()
    caught = problems(broken, exists)
    for words in ("fields outside Agent Plugins 1.0", "suggestedPrompts", "the server is"):
        assert any(words in p for p in caught), f"a broken manifest was not caught ({words}): {caught}"
    assert not bad, "install files break their rules:\n  " + "\n  ".join(bad)
