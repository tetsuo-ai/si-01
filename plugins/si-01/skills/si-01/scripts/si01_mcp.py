#!/usr/bin/env python3
"""SI-01's file as an MCP server. Python 3.10 or newer, standard library only, read-only.

    python3 si01_mcp.py                    stdio (what an MCP client starts)
    python3 si01_mcp.py --http 8765        the same server over HTTP on 127.0.0.1:8765/mcp
    python3 si01_mcp.py --http 8765 --host 0.0.0.0     behind your own proxy

It answers from the data folder beside it: no network, no state, no key. The
tools are listed in data/mcp.json; each one is a thin layer over si01.py.

Protocol: JSON-RPC 2.0. It answers both the 2026-07-28 revision (server/discover,
no handshake) and the 2025-11-25 one (initialize, notifications/initialized, ping).
Over stdio, stdout carries only protocol messages; anything else goes to stderr.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # leave no __pycache__ in the plugin folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import si01  # noqa: E402

REFERENCES = si01.KIT / "references"

MODERN = "2026-07-28"
SUPPORTED = [MODERN, "2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]


class ToolError(Exception):
    """A mistake in how a tool was called. Sent back as the tool's result so the model can correct it."""


def _text(text: str, **extra) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": False, **extra}


def _info() -> dict:
    return si01.load("mcp")["server"]


# ------------------------------------------------------------------- tools

def tool_character(args: dict) -> dict:
    _unknown("si01_character", args)
    part = args.get("part") or "all"
    if part not in ["all"] + si01.PARTS:
        raise ToolError(f"part must be one of: all, {', '.join(si01.PARTS)}")
    return _text(si01.character_text(part))


def _schema(name: str) -> dict:
    return next((t["inputSchema"] for t in si01.load("mcp")["tools"] if t["name"] == name), {})


def _unknown(name: str, args: dict) -> None:
    known = set((_schema(name).get("properties") or {}).keys())
    extra = sorted(k for k in args if k not in known)
    if known and extra:
        raise ToolError(f"Unknown argument{'s' if len(extra) > 1 else ''}: {', '.join(extra)}. "
                        f"This tool takes: {', '.join(sorted(known))}.")


def tool_build_prompt(args: dict) -> dict:
    _unknown("si01_write_prompt", args)
    data = si01.load("builder")
    fields = args.get("fields") or {}
    if not isinstance(fields, dict):
        raise ToolError("fields must be an object of field names and text.")
    spec = {k: (str(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
            for k, v in {**{k: v for k, v in args.items() if k != "fields"}, **fields}.items() if v not in (None, "")}
    bad = sorted(k for k, v in spec.items() if not isinstance(v, str))
    if bad:
        raise ToolError(f"{', '.join(bad)} must be text.")
    errors = si01.validate(spec, data)
    if errors:
        raise ToolError("; ".join(errors) + ".")
    k = data["kinds"][spec["kind"]]
    result = si01.build(spec, data)
    attach = []
    for a in result["attach"]:
        item = {"name": a["name"], "url": si01.site_url(a["url"])}
        if si01.LOCAL_FILES:
            item["file"] = si01.local_sheet(a["url"])
        attach.append(item)
    result["attach"] = attach
    missing = [name for name in (k.get("required") or []) if not spec.get(name)]
    lines = [result["prompt"], ""]
    if missing:
        lines.append("Still to write, marked in square brackets above: " + ", ".join(missing) + ".")
    if attach:
        lines.append("Attach: " + "; ".join(f"{a['name']} ({a.get('file') or a['url']})" for a in attach))
    lines += result["settings"] + result["notes"]
    if result["checks"]:
        lines.append("Check the result:")
        lines += [f"- {c}" for c in result["checks"]]
    return _text("\n".join(lines), structuredContent=result)


def _int(args: dict, name: str, default: int, low: int, high: int) -> int:
    value = args.get(name, default)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ToolError(f"{name} must be a whole number from {low} to {high}.")
    try:
        number = int(value)
    except ValueError:
        raise ToolError(f"{name} must be a whole number from {low} to {high}.")
    return max(low, min(high, number))


def tool_find_prompts(args: dict) -> dict:
    _unknown("si01_find_prompts", args)
    limit = _int(args, "limit", 10, 1, 50)
    offset = _int(args, "offset", 0, 0, 100000)
    film = args.get("film") or ""
    kind = args.get("kind") or ""
    films = [f["slug"] for f in si01.load("films")["films"]]
    if film and film not in films:
        raise ToolError(f"No film {film!r}. The films: {', '.join(films)}.")
    kinds = sorted({p.get("kind", "") for p in si01.load("prompts")["prompts"]})
    if kind and kind not in kinds:
        raise ToolError(f"No kind {kind!r}. The kinds: {', '.join(kinds)}.")
    total, items = si01.find(str(args.get("query") or ""), film, kind, str(args.get("model") or ""), limit, offset)
    if not total:
        return _text("No prompt matches. Try fewer words, or drop a filter. si01_films lists the film slugs.")
    first = min(offset, max(0, total - 1)) + 1
    out = [f"{total} prompt{'s' if total != 1 else ''}; showing {first} to {first + len(items) - 1}."]
    if not si01.LAST_SEARCH["exact"]:
        out.append("No prompt has every word. These have some of them.")
    out.append("")
    second = si01.second_design_films()
    for p in items:
        mark = ", in the film" if p.get("in_cut") else ""
        design = " (her second design: do not copy her description from it)" if p.get("film") in second else ""
        out.append(f"- `{p['id']}` [{p.get('kind', '')}, {p.get('model', '')}{mark}] {p.get('title', '')}{design}: {si01.opening(p, 240)}")
    out += ["", "Read one in full with si01_prompt."]
    if first - 1 + len(items) < total:
        out.append(f"More: call again with offset {first - 1 + len(items)}.")
    return _text("\n".join(out))


def tool_prompt(args: dict) -> dict:
    _unknown("si01_prompt", args)
    ident = str(args.get("id") or "").strip()
    if not ident:
        raise ToolError("Give a prompt id, such as hello-world.s01. si01_find_prompts finds them.")
    p = si01.get_prompt(ident)
    if not p:
        near = []
        film = ident.split(".", 1)[0]
        if any(f["slug"] == film for f in si01.load("films")["films"]):
            near = [x["id"] for x in si01.load("prompts")["prompts"] if x.get("film") == film and x["id"].startswith(ident[:len(film) + 2])][:5]
        hint = ("Close ids: " + ", ".join(near)) if near else "Search with si01_find_prompts."
        raise ToolError(f"No prompt with the id {ident!r}. {hint}")
    return _text(si01.prompt_text(p), structuredContent=p)


def _said(exc: SystemExit) -> str:
    """What si01 said as it stopped, for the client. Over HTTP a message that names a folder on this machine (the
    kit's data missing) goes to this server's log, and the client is told only that the kit is incomplete."""
    text = str(exc).replace("si01: ", "")
    if not si01.LOCAL_FILES and any(str(p) in text for p in (si01.DATA, si01.KIT)):
        print(f"si01_mcp: {text}", file=sys.stderr)
        return "The kit on this server is incomplete: its log names the missing file."
    return text


def tool_films(args: dict) -> dict:
    _unknown("si01_films", args)
    try:
        return _text(si01.films_text(str(args.get("slug") or ""), bool(args.get("log"))))
    except SystemExit as exc:
        raise ToolError(_said(exc))


def tool_manual(args: dict) -> dict:
    _unknown("si01_manual", args)
    page, section = str(args.get("page") or ""), str(args.get("section") or "")
    if section and not page:
        raise ToolError("section needs a page: give page too. si01_manual with no arguments lists the pages.")
    try:
        return _text(si01.manual_text(page, section))
    except SystemExit as exc:
        raise ToolError(_said(exc))


def tool_check(args: dict) -> dict:
    _unknown("si01_check", args)
    prompt = args.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ToolError("Give the prompt text to check, as the string argument prompt.")
    kind = args.get("kind")
    if kind not in (None, "", "still", "shot", "sung", "sheet"):
        raise ToolError("kind must be one of: still, shot, sung, sheet (or leave it out and it is guessed).")
    findings = si01.check(prompt, kind or None)
    for f in findings:  # this agent has tools, not a terminal
        f["message"] = (f["message"].replace("`si01.py character id`", "si01_character with part id")
                        .replace("`si01.py id`", "si01_character with part id"))
    if not findings:
        return _text(si01.CLEAN, structuredContent={"findings": []})
    fixes = [f["message"] for f in findings if f["level"] == "fix"]
    adds = [f["message"] for f in findings if f["level"] == "add"]
    out = []
    if fixes:
        out += ["Fix before you run it:"] + [f"- {m}" for m in fixes]
    if adds:
        out += (["", "Lines our own prompts carry that this one lacks:"] if fixes else
                ["Lines our own prompts carry that this one lacks:"]) + [f"- {m}" for m in adds]
    return _text("\n".join(out), structuredContent={"findings": findings})


TOOLS = {
    "si01_character": tool_character,
    "si01_write_prompt": tool_build_prompt,
    "si01_find_prompts": tool_find_prompts,
    "si01_prompt": tool_prompt,
    "si01_films": tool_films,
    "si01_manual": tool_manual,
    "si01_check": tool_check,
}


def list_tools() -> list[dict]:
    out = []
    for tool in si01.load("mcp")["tools"]:
        if tool["name"] not in TOOLS:
            continue
        out.append({
            "name": tool["name"],
            "title": tool["name"].replace("si01_", "SI-01: ").replace("_", " "),
            "description": tool["summary"],
            "inputSchema": tool["inputSchema"],
            "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        })
    return out


# --------------------------------------------------------------- resources

def list_resources() -> list[dict]:
    out = [
        {"uri": "si01://character", "name": "character", "title": "SI-01: her file", "mimeType": "text/markdown",
         "description": "Her ID block, outfits, looks, what is the same in every frame, what breaks her, her rules."},
        {"uri": "si01://films", "name": "films", "title": "SI-01: the films", "mimeType": "text/markdown",
         "description": "The films with loglines, dates and links."},
        {"uri": "si01://manual", "name": "manual", "title": "SI-01: the manual", "mimeType": "text/markdown",
         "description": "The list of manual pages."},
        {"uri": "si01://using", "name": "using", "title": "SI-01: what you may make with her", "mimeType": "text/markdown",
         "description": "What a person may make and share with her, what is asked, and what is not ours to give."},
        {"uri": "si01://universe", "name": "universe", "title": "SI-01: her story", "mimeType": "text/markdown",
         "description": "The order of her story, the single nights and the people around her."},
    ]
    for sheet in si01.load("character")["reference_sheets"]:
        name = Path(sheet["url"]).stem
        if (si01.SHEETS / f"{name}.jpg").exists():
            out.append({"uri": f"si01://sheets/{name}", "name": f"sheet-{name}", "title": f"Sheet: {sheet['title']}",
                        "mimeType": "image/jpeg", "description": sheet["about"]})
    for page in si01.load("manual")["manual"]:
        out.append({"uri": f"si01://manual/{page['slug']}", "name": f"manual-{page['slug']}",
                    "title": f"Manual: {page['title']}", "mimeType": "text/markdown", "description": page["summary"]})
    for film in si01.load("films")["films"]:
        out.append({"uri": f"si01://films/{film['slug']}", "name": f"film-{film['slug']}",
                    "title": f"Film: {film['title']}", "mimeType": "text/markdown",
                    "description": film.get("logline", "")})
    return out


def read_contents(uri: str) -> dict:
    """One resource as MCP contents: text for pages, a base64 blob for a sheet."""
    if uri.startswith("si01://sheets/"):
        name = uri.rsplit("/", 1)[1]
        path = si01.SHEETS / f"{name}.jpg"
        if not re.fullmatch(r"[\w-]+", name) or not path.exists():
            raise ToolError(f"Unknown sheet: {name}. si01_character with part sheets lists them.")
        return {"uri": uri, "mimeType": "image/jpeg", "blob": base64.b64encode(path.read_bytes()).decode("ascii")}
    return {"uri": uri, "mimeType": "text/markdown", "text": read_resource(uri)}


def read_resource(uri: str) -> str:
    try:
        if uri in ("si01://using", "si01://universe"):
            return (REFERENCES / (uri.rsplit("/", 1)[1] + ".md")).read_text(encoding="utf-8")
        if uri == "si01://character":
            return si01.character_text("all")
        if uri == "si01://films":
            return si01.films_text()
        if uri == "si01://manual":
            return si01.manual_text()
        if uri.startswith("si01://manual/"):
            return si01.manual_text(uri.rsplit("/", 1)[1])
        if uri.startswith("si01://films/"):
            return si01.films_text(uri.rsplit("/", 1)[1], True)
    except SystemExit as exc:
        raise ToolError(_said(exc))
    raise ToolError(f"Unknown resource: {uri}")


# ----------------------------------------------------------------- prompts

PROMPTS = [
    {"name": "still", "title": "A still of SI-01", "description": "Write and check a prompt for one still of her.",
     "arguments": [{"name": "scene", "description": "Where she is and what she is doing.", "required": True}]},
    {"name": "shot", "title": "A moving shot of SI-01", "description": "Write and check a prompt for one moving shot.",
     "arguments": [{"name": "action", "description": "What happens in the shot.", "required": True}]},
    {"name": "sung", "title": "A singing shot of SI-01", "description": "Write and check a prompt for a shot where she sings a line.",
     "arguments": [{"name": "line", "description": "The words she sings.", "required": True},
                   {"name": "scene", "description": "Where she is.", "required": False}]},
    {"name": "film", "title": "A film with SI-01", "description": "Plan a film the way the manual does it.",
     "arguments": [{"name": "idea", "description": "The song or the story, in a sentence.", "required": True}]},
]


def get_prompt_message(name: str, args: dict) -> str:
    spec = next((p for p in PROMPTS if p["name"] == name), None)
    if spec is None:
        raise ToolError(f"Unknown prompt: {name}. The prompts: {', '.join(p['name'] for p in PROMPTS)}")
    missing = [a["name"] for a in spec["arguments"] if a.get("required") and not str(args.get(a["name"]) or "").strip()]
    if missing:
        raise ToolError(f"The prompt {name} needs: {', '.join(missing)}.")
    if name == "sung":
        return ("Make a singing shot of SI-01. The line: " + args["line"] + ("\n\nWhere: " + args["scene"] if args.get("scene") else "") + "\n\n"
                "Read the manual page singing-shot with si01_manual. Write the prompt with si01_write_prompt (kind sung), "
                "run si01_check on it, and tell me which still it needs as its first frame and which slice of the vocal to attach.")
    if name == "still":
        return ("Make a still of SI-01. The scene: " + (args.get("scene") or "") + "\n\n"
                "Call si01_character with part id, then si01_find_prompts for two stills from the films that are close "
                "to this scene and read them with si01_prompt. Write the prompt with si01_write_prompt (kind still), "
                "run si01_check on it, and show me the prompt, what to attach and what to check before you run anything.")
    if name == "shot":
        return ("Make one moving shot of SI-01. What happens: " + (args.get("action") or "") + "\n\n"
                "Read the manual page first-shot with si01_manual. Write what happens by the second, with one camera "
                "move or none, using si01_write_prompt (kind shot). Run si01_check on it. Show me the prompt and say "
                "which still it needs as its first frame.")
    if name == "film":
        return ("Plan a film with SI-01. The idea: " + (args.get("idea") or "") + "\n\n"
                "Read the manual pages whole-film and board with si01_manual, and her five rules with si01_character "
                "(part rules). Give me the stages in order, what I must decide at each lock, and the first three things "
                "to make. Do not write prompts yet.")
    raise ToolError(f"Unknown prompt: {name}")


# ---------------------------------------------------------------- protocol

def _result(req_id, body: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": body}


def _error(req_id, code: int, message: str, data=None) -> dict:
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


CAPABILITIES = {"tools": {"listChanged": False}, "resources": {"listChanged": False, "subscribe": False},
                "prompts": {"listChanged": False}}


def handle(msg) -> dict | None:
    """Answer one JSON-RPC message. None for a notification."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
    method = msg["method"]
    req_id = msg.get("id")
    params = msg.get("params") or {}
    if "id" not in msg:
        return None  # a notification (notifications/initialized, notifications/cancelled ...)
    if not isinstance(params, dict):
        return _error(req_id, -32602, "params must be an object")
    try:
        info = _info()
        if method == "initialize":
            asked = params.get("protocolVersion")
            version = asked if asked in SUPPORTED else "2025-11-25"
            return _result(req_id, {
                "protocolVersion": version,
                "capabilities": CAPABILITIES,
                "serverInfo": {"name": info["name"], "title": info["title"], "version": info["version"]},
                "instructions": si01.load("mcp")["instructions"],
            })
        if method == "server/discover":
            return _result(req_id, {
                "resultType": "complete",
                "supportedVersions": SUPPORTED[:2],
                "capabilities": CAPABILITIES,
                "instructions": si01.load("mcp")["instructions"],
                "_meta": {"io.modelcontextprotocol/serverInfo":
                          {"name": info["name"], "title": info["title"], "version": info["version"]}},
                "ttlMs": 3600000,
                "cacheScope": "public",
            })
        if method == "ping":
            return _result(req_id, {})
        if method == "tools/list":
            return _result(req_id, {"tools": list_tools()})
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str) or name not in TOOLS:
                return _error(req_id, -32602, f"Unknown tool: {name}")
            args = params.get("arguments") or {}
            if not isinstance(args, dict):
                return _error(req_id, -32602, "arguments must be an object")
            try:
                return _result(req_id, TOOLS[name](args))
            except ToolError as exc:
                return _result(req_id, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        if method == "resources/list":
            return _result(req_id, {"resources": list_resources()})
        if method == "resources/templates/list":
            return _result(req_id, {"resourceTemplates": [
                {"uriTemplate": "si01://manual/{page}", "name": "manual-page", "title": "A manual page",
                 "mimeType": "text/markdown"},
                {"uriTemplate": "si01://films/{slug}", "name": "film", "title": "A film and its production log",
                 "mimeType": "text/markdown"}]})
        if method == "resources/read":
            uri = params.get("uri") or ""
            if not isinstance(uri, str):
                return _error(req_id, -32602, "uri must be a string")
            try:
                return _result(req_id, {"contents": [read_contents(uri)]})
            except ToolError as exc:
                return _error(req_id, -32002, str(exc), {"uri": uri})
        if method == "prompts/list":
            return _result(req_id, {"prompts": PROMPTS})
        if method == "prompts/get":
            pargs = params.get("arguments") or {}
            if not isinstance(pargs, dict) or not all(isinstance(v, str) for v in pargs.values()):
                return _error(req_id, -32602, "arguments must be an object of strings")
            try:
                text = get_prompt_message(params.get("name"), pargs)
            except ToolError as exc:
                return _error(req_id, -32602, str(exc))
            return _result(req_id, {"messages": [{"role": "user", "content": {"type": "text", "text": text}}]})
        return _error(req_id, -32601, f"Method not found: {method}")
    except SystemExit as exc:  # the kit's data is missing or broken
        return _error(req_id, -32603, _said(exc))
    except Exception as exc:  # never let one bad call end the server
        print(f"si01_mcp: {type(exc).__name__}: {exc}", file=sys.stderr)
        return _error(req_id, -32603, "Internal error")


def handle_payload(payload):
    """A single message or a batch. Returns the reply, a list of replies, or None."""
    if isinstance(payload, list):
        if not payload:
            return _error(None, -32600, "Invalid request")
        replies = [r for r in (handle(m) for m in payload) if r is not None]
        return replies or None
    return handle(payload)


def serve_stdio() -> None:
    out = sys.stdout
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            reply = _error(None, -32700, "Parse error")
        else:
            reply = handle_payload(payload)
        if reply is not None:
            out.write(json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n")
            out.flush()


def _loopback(name: str) -> bool:
    """Whether a host name or address is this computer's own."""
    name = (name or "").strip().strip("[]").lower()
    return name in ("localhost", "::1") or name.startswith("127.")


def serve_http(port: int, host: str = "127.0.0.1") -> None:
    si01.LOCAL_FILES = False  # a remote client cannot open this machine's paths
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlsplit
    local = _loopback(host)

    class Handler(BaseHTTPRequestHandler):
        server_version = "si01-mcp/1"

        def _origin(self) -> str | None:
            """The page's Origin when it may call: any origin on a public address (behind the person's proxy); on
            this computer's own address, only a page served from this computer, as the MCP spec asks against DNS
            rebinding. "" when there is no Origin (an MCP client, not a browser); None when it may not call."""
            origin = self.headers.get("Origin")
            if not origin:
                return ""
            if not local:
                return origin
            try:
                return origin if _loopback(urlsplit(origin).hostname or "") else None
            except ValueError:
                return None

        def _send(self, status: int, body: bytes = b"", content_type: str = "application/json") -> None:
            self.send_response(status)
            origin = self._origin()
            if not local:
                self.send_header("Access-Control-Allow-Origin", "*")
            elif origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers",
                             "Content-Type, Accept, MCP-Protocol-Version, Mcp-Session-Id, Mcp-Method, Mcp-Name, Authorization")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            if body:
                self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_OPTIONS(self):  # noqa: N802
            self._send(204 if self._origin() is not None else 403)

        def do_GET(self):  # noqa: N802
            # No server-to-client stream: this server only answers requests.
            self.send_response(405)
            self.send_header("Allow", "POST, OPTIONS")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_DELETE = do_GET  # noqa: N815

        def do_POST(self):  # noqa: N802
            if self.path.split("?")[0].rstrip("/") not in ("/mcp", "/api/mcp", ""):
                self._send(404)
                return
            if self._origin() is None:
                self._send(403, json.dumps(_error(None, -32600, "This server answers pages on this computer only")).encode())
                return
            version = self.headers.get("MCP-Protocol-Version")
            if version and version not in SUPPORTED:
                body = json.dumps(_error(None, -32022, "Unsupported protocol version", {"supported": SUPPORTED[:2]}))
                self._send(400, body.encode())
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0 or length > 1_000_000:
                self._send(400, json.dumps(_error(None, -32600, "Invalid request")).encode())
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, json.dumps(_error(None, -32700, "Parse error")).encode())
                return
            reply = handle_payload(payload)
            if reply is None:
                self._send(202)  # a notification: accepted, nothing to say
            else:
                self._send(200, json.dumps(reply, ensure_ascii=False).encode("utf-8"))

        def log_message(self, fmt, *args):  # quiet: one line per request on stderr
            print("si01_mcp: " + fmt % args, file=sys.stderr)

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"si01_mcp: listening on http://{host}:{port}/mcp", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def main() -> int:
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    if not args:
        try:
            serve_stdio()
        except KeyboardInterrupt:
            pass
        return 0
    opts = dict(zip(args[::2], args[1::2]))
    port = opts.get("--http", "")
    if len(args) % 2 or set(opts) - {"--http", "--host"} or not port.isdecimal() or not 1 <= int(port) <= 65535:
        print("si01_mcp: run it with no options for stdio, or with --http PORT [--host ADDRESS] for HTTP, "
              "such as --http 8765. si01_mcp.py --help says more.", file=sys.stderr)
        return 2
    host = opts.get("--host", "127.0.0.1")
    try:
        serve_http(int(port), host)
    except OSError as exc:  # the port is taken, or the address is not this machine's
        print(f"si01_mcp: cannot listen on {host} port {port}: {exc.strerror or exc}. Give another --http PORT.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
