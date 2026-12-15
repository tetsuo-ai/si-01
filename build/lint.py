"""Checks every public word passes: nothing private, nothing that names another
project, and our own plain style. Used by check_catalog.py and by the gates."""

from __future__ import annotations

import json
import re
from pathlib import Path

# Never in anything public, in any field.
LEAKS = [
    (re.compile(r"/home/[a-z_][\w-]*/", re.I), "a local path"),
    (re.compile(r"/mnt/da[t]a|/tm[p]/user|/op[t]/resolve", re.I), "a local path"),
    (re.compile(r"\b[\w.+-]+@(?!users\.noreply)[\w-]+\.(com|ag|org|net|io)\b", re.I), "an email address"),
    (re.compile(r"\b(sk|xai|fal|key)-[A-Za-z0-9_-]{16,}\b"), "something shaped like an API key"),
    # ComfyUI's own default address (port 8188) is public knowledge; any other port in the range is ours,
    # on any name for this computer or for one on the home network.
    (re.compile(r"(?:\b(?:127\.0\.0\.1|localhost|0\.0\.0\.0|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
                r"172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})|\[::1\]):81(?!88\b)\d\d\b"), "a local server address"),
    (re.compile(r"(?<![\w.])\$\s?\d[\d,.]*(?![\w])"), "a price"),
    (re.compile(r"\b(cost|costs|priced?|spend|spent|budget)\b[^.\n]{0,40}\b(usd|dollars?|cents?)\b", re.I), "a price"),
]

# Extra names and phrases kept out of everything public. The list lives in a private file
# (_work/lint_private.json) that is not part of the repository; without it these checks are skipped.
NOT_OURS: list[str] = []
_PRIVATE = Path(__file__).resolve().parent.parent / "_work" / "lint_private.json"
if _PRIVATE.exists():
    _extra = json.loads(_PRIVATE.read_text(encoding="utf-8"))
    for _item in _extra.get("leaks", []):
        LEAKS.append((re.compile(_item["pattern"], re.I if "i" in _item.get("flags", "") else 0), _item["what"]))
    NOT_OURS = [" ".join(p.lower().split()) for p in _extra.get("not_ours", [])]

# The plain style: tics that read as machine writing.
STYLE = [
    # The em dash and the characters that look like one (horizontal bar, two- and three-em dash, small em dash).
    (re.compile(r"[—―⸺⸻﹘]"), "an em dash (use a comma, a colon or a full stop)"),
    (re.compile(r"[–‒](?!\d)"), "an en dash used as punctuation"),
    (re.compile(r"\bnot (just|only|merely) [^.;:\n]{2,60}[,;] (but|it'?s)\b", re.I), "a 'not just X, but Y' turn"),
    (re.compile(r"\b(delve|tapestry of|testament to|game-?chang|seamless(ly)?|unleash|elevate your|supercharge|"
                r"effortless(ly)?|cutting-edge|state-of-the-art|revolutioni[sz]e|unlock the|dive into|deep dive|"
                r"in today's|ever-evolving|whether you're|look no further|buckle up|let's face it)\b", re.I), "a stock phrase"),
    (re.compile(r"\b(dead simple|super easy|insanely|mind-?blowing|jaw-?dropping|stunning(ly)?|breathtaking|"
                r"next-level|magic(al)?ly)\b", re.I), "a hype word"),
    (re.compile(r"\bis (just|simply) (a|an|the)\b", re.I), "an 'is just X' reveal"),
    (re.compile(r"\bevery single\b", re.I), "an emphatic quantifier"),
    (re.compile(r"\bthat's the (whole )?(point|magic|trick|secret)\b", re.I), "a closing zinger"),
    (re.compile(r"[\U0001F300-\U0001FAFF☀-➿]"), "an emoji"),
]


def leaks(text: str) -> list[str]:
    found = []
    for rx, what in LEAKS:
        m = rx.search(text)
        if m:
            found.append(f"{what}: {m.group(0)[:60]!r}")
    return found


def not_ours(text: str) -> list[str]:
    low = " ".join(text.lower().split())  # a phrase broken over two lines, or with a double space, still counts
    return [f"a phrase that is not ours: {p!r}" for p in NOT_OURS if p in low]


def style(text: str) -> list[str]:
    found = []
    for rx, what in STYLE:
        m = rx.search(text)
        if m:
            start = max(0, m.start() - 30)
            found.append(f"{what}: ...{text[start:m.end() + 20]!r}")
    return found


def strip_code(md: str) -> str:
    """Prose only: fenced blocks (prompts, commands) are quoted as they ran."""
    md = re.sub(r"(?ms)^(```+|~~~+).*?^\1[ \t]*$", "", md)
    return re.sub(r"`[^`\n]*`", "", md)


def prose(text: str) -> list[str]:
    """Everything a paragraph we wrote must pass."""
    body = strip_code(text)
    return leaks(text) + not_ours(body) + style(body)
