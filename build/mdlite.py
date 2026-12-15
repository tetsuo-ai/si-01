"""mdlite: a small Markdown renderer for the SI-01 site (standard library only).

It covers the subset the catalog is written in:

  # to #### headings        paragraphs            - and 1. lists (nested by indent)
  ``` fenced code ```       > blockquotes         | pipe | tables |
  --- rules                 ![alt](src) figures   `code` **bold** *italic* [text](url)

Raw HTML is never passed through: every character of the source is escaped.
A fenced block whose language is `prompt` renders as a copyable prompt block.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

__all__ = ["render", "Doc", "slugify", "plain_text"]


@dataclass
class Doc:
    html: str
    toc: list[tuple[int, str, str]] = field(default_factory=list)  # (level, id, text)
    title: str = ""


def slugify(text: str) -> str:
    text = re.sub(r"[`*_]", "", text).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "section"


def plain_text(md: str) -> str:
    """The text of an inline Markdown run, without its markup."""
    md = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"`([^`]*)`", r"\1", md)
    md = re.sub(r"(\*\*|__)(.+?)\1", r"\2", md)
    md = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", md)
    return md.strip()


# No relative links (./ or ../): the same text is a page, a Markdown twin and a kit reference, so a relative link
# lands somewhere else in each, and the link gate cannot follow it. A refused link renders as "#", which the gate fails.
_SAFE_URL = re.compile(r"^(https?://|mailto:|/|#)[^\s<>\"]*$")


def _url(url: str, base: str) -> str:
    url = url.strip()
    if not _SAFE_URL.match(url):
        return "#"
    if url.startswith("/") and not url.startswith("//"):
        url = base + url
    return html.escape(url, quote=True)


def _inline(text: str, base: str) -> str:
    """Render one inline run. Code spans and links are lifted out first so that
    emphasis markers inside them are left alone."""
    stash: list[str] = []

    def keep(fragment: str) -> str:
        stash.append(fragment)
        return f"\x00{len(stash) - 1}\x00"

    def code(m: re.Match) -> str:
        # a flag stays whole at a line's end: no break after its --
        return keep("<code>" + _FLAG.sub(r'<span class="flag">\1</span>', html.escape(m.group(1))) + "</code>")

    text = re.sub(r"`([^`\n]+)`", code, text)

    def image(m: re.Match) -> str:
        alt = html.escape(m.group(1), quote=True)
        return keep(f'<img src="{_url(m.group(2), base)}" alt="{alt}" loading="lazy" decoding="async">')

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", image, text)

    def link(m: re.Match) -> str:
        label = _inline(m.group(1), base)
        href = _url(m.group(2), base)
        ext = ' rel="noopener"' if href.startswith("http") else ""
        return keep(f'<a href="{href}"{ext}>{label}</a>')

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)

    def auto(m: re.Match) -> str:
        href = _url(m.group(1), base)
        return keep(f'<a href="{href}" rel="noopener">{html.escape(m.group(1))}</a>')

    text = re.sub(r"<(https?://[^>\s]+)>", auto, text)

    text = html.escape(text, quote=False)
    text = re.sub(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", r"<strong>\2</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])", r"<em>\1</em>", text)
    text = text.replace("\\\n", "<br>\n")
    text = re.sub(r" {2,}\n", "<br>\n", text)

    def unstash(m: re.Match) -> str:
        return stash[int(m.group(1))]

    # Stashed fragments may hold further placeholders (a code span inside a link label).
    for _ in range(4):
        if "\x00" not in text:
            break
        text = re.sub(r"\x00(\d+)\x00", unstash, text)
    return text


_LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,3}[.)])\s+(.*)$")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^(\s*)(```+|~~~+)\s*([\w+-]*)\s*$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_HR = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")


def _closes(line: str, fence: str) -> bool:
    """A closing fence: only the opening fence's character, at least as many."""
    s = line.strip()
    return len(s) >= len(fence) and s == fence[0] * len(s)


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells = re.split(r"(?<!\\)\|", line)
    return [c.replace("\\|", "|").strip() for c in cells]



_FLAG = re.compile(r"(?<!\S)(--?[A-Za-z][\w-]*)")
_CODE = re.compile(r"<code>(.*?)</code>", re.S)
_SPAN = re.compile(r"</?span[^>]*>")


def _cell(text: str, base: str) -> str:
    """A table cell. Code in it breaks between its words only, so a narrow column never splits a flag at a hyphen."""
    return _CODE.sub(lambda m: "<code>" + " ".join(f"<span>{w}</span>" if w else "" for w in
                                                   _SPAN.sub("", m.group(1)).split(" ")) + "</code>",
                     _inline(text, base))


class _Renderer:
    def __init__(self, base: str, heading_shift: int = 0):
        self.base = base
        self.shift = heading_shift
        self.toc: list[tuple[int, str, str]] = []
        self.ids: dict[str, int] = {}
        self.title = ""

    def heading_id(self, text: str) -> str:
        base = slugify(plain_text(text))
        n = self.ids.get(base, 0)
        self.ids[base] = n + 1
        return base if n == 0 else f"{base}-{n + 1}"

    def blocks(self, lines: list[str]) -> str:
        out: list[str] = []
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue

            m = _FENCE.match(line)
            if m:
                indent, fence, lang = m.group(1), m.group(2), m.group(3)
                body: list[str] = []
                i += 1
                while i < n and not _closes(lines[i], fence):
                    body.append(lines[i][len(indent):] if lines[i].startswith(indent) else lines[i])
                    i += 1
                i += 1  # closing fence
                out.append(self.code_block("\n".join(body), lang))
                continue

            m = _HEADING.match(line)
            if m:
                level = min(6, len(m.group(1)) + self.shift)
                text = m.group(2)
                hid = self.heading_id(text)
                if not self.title and len(m.group(1)) == 1:
                    self.title = plain_text(text)
                self.toc.append((len(m.group(1)), hid, plain_text(text)))
                out.append(f'<h{level} id="{hid}">{_inline(text, self.base)}</h{level}>')
                i += 1
                continue

            if _HR.match(line):
                out.append("<hr>")
                i += 1
                continue

            if line.lstrip().startswith(">"):
                quote: list[str] = []
                while i < n and lines[i].lstrip().startswith(">"):
                    quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                out.append(f"<blockquote>{self.blocks(quote)}</blockquote>")
                continue

            if "|" in line and i + 1 < n and _TABLE_SEP.match(lines[i + 1]) and "|" in lines[i + 1]:
                header = _split_row(line)
                aligns = []
                for cell in _split_row(lines[i + 1]):
                    left, right = cell.startswith(":"), cell.endswith(":")
                    aligns.append("center" if left and right else "right" if right else "")
                i += 2
                rows: list[list[str]] = []
                while i < n and lines[i].strip() and "|" in lines[i]:
                    rows.append(_split_row(lines[i]))
                    i += 1
                out.append(self.table(header, aligns, rows))
                continue

            if _LIST_ITEM.match(line):
                block: list[str] = []
                lead = _LIST_ITEM.match(line)
                lead_indent = len(lead.group(1).expandtabs(4))
                lead_ordered = lead.group(2)[0].isdigit()
                while i < n:
                    again = _LIST_ITEM.match(lines[i])
                    if (
                        block
                        and again
                        and len(again.group(1).expandtabs(4)) <= lead_indent + 1
                        and again.group(2)[0].isdigit() != lead_ordered
                    ):
                        break  # a bullet list followed by a numbered one (or the reverse)
                    if lines[i].strip() == "":
                        # A blank line ends the list unless an indented or list line follows.
                        j = i + 1
                        while j < n and lines[j].strip() == "":
                            j += 1
                        if j < n and (lines[j].startswith((" ", "\t")) or _LIST_ITEM.match(lines[j])):
                            block.append("")
                            i += 1
                            continue
                        break
                    if not (_LIST_ITEM.match(lines[i]) or lines[i].startswith((" ", "\t")) or block):
                        break
                    if (
                        not _LIST_ITEM.match(lines[i])
                        and not lines[i].startswith((" ", "\t"))
                        and (_HEADING.match(lines[i]) or _FENCE.match(lines[i]) or lines[i].lstrip().startswith(">"))
                    ):
                        break
                    block.append(lines[i])
                    i += 1
                out.append(self.list_block(block))
                continue

            para: list[str] = []
            while i < n and lines[i].strip():
                if para and (
                    _HEADING.match(lines[i])
                    or _FENCE.match(lines[i])
                    or _HR.match(lines[i])
                    or lines[i].lstrip().startswith(">")
                    or _LIST_ITEM.match(lines[i])
                ):
                    break
                para.append(lines[i].strip() if not lines[i].endswith("  ") else lines[i].lstrip())
                i += 1
            text = "\n".join(para)
            only_image = re.fullmatch(r"!\[([^\]]*)\]\(([^)\s]+)\)", text.strip())
            if only_image:
                alt = html.escape(only_image.group(1), quote=True)
                cap = f"<figcaption>{html.escape(only_image.group(1))}</figcaption>" if only_image.group(1) else ""
                out.append(
                    f'<figure><img src="{_url(only_image.group(2), self.base)}" alt="{alt}" '
                    f'loading="lazy" decoding="async">{cap}</figure>'
                )
            else:
                out.append(f"<p>{_inline(text, self.base)}</p>")
        return "\n".join(out)

    def code_block(self, body: str, lang: str) -> str:
        escaped = html.escape(body)
        if lang == "prompt":
            return (
                '<div class="copyblock" data-copy-block>'
                '<button class="copybtn" type="button" data-copy>Copy</button>'
                f'<pre class="prompt" data-copy-text>{escaped}</pre></div>'
            )
        cls = f' class="language-{html.escape(lang, quote=True)}"' if lang else ""
        return (
            '<div class="copyblock code" data-copy-block>'
            '<button class="copybtn" type="button" data-copy>Copy</button>'
            f"<pre data-copy-text><code{cls}>{escaped}</code></pre></div>"
        )

    def table(self, header: list[str], aligns: list[str], rows: list[list[str]]) -> str:
        def attr(k: int) -> str:
            a = aligns[k] if k < len(aligns) else ""
            return f' style="text-align:{a}"' if a else ""

        head = "".join(f"<th{attr(k)}>{_inline(c, self.base)}</th>" for k, c in enumerate(header))
        # Each cell carries its column's name, so a phone can show the rows as stacked cards.
        labels = [html.escape(plain_text(c), quote=True) for c in header]
        body = []
        for row in rows:
            row = row + [""] * (len(header) - len(row))
            body.append(
                "<tr>" + "".join(f'<td data-label="{labels[k]}"{attr(k)}>{_cell(c, self.base)}</td>'
                                 for k, c in enumerate(row[: len(header)])) + "</tr>"
            )
        return (
            '<div class="tablewrap"><table><thead><tr>'
            + head
            + "</tr></thead><tbody>"
            + "".join(body)
            + "</tbody></table></div>"
        )

    def list_block(self, lines: list[str]) -> str:
        first = _LIST_ITEM.match(lines[0])
        assert first
        base_indent = len(first.group(1).expandtabs(4))
        ordered = first.group(2)[0].isdigit()
        items: list[list[str]] = []
        for raw in lines:
            m = _LIST_ITEM.match(raw)
            if m and len(m.group(1).expandtabs(4)) <= base_indent + 1:
                items.append([m.group(3)])
            elif items:
                # Continuation or nested content: drop the item's indent.
                stripped = raw.expandtabs(4)
                cut = min(len(stripped) - len(stripped.lstrip()), base_indent + 2) if stripped.strip() else 0
                # Nested list markers keep their relative indent.
                items[-1].append(stripped[cut:] if stripped.strip() else "")
        tag = "ol" if ordered else "ul"
        start = ""
        if ordered:
            num = re.match(r"\d+", first.group(2))
            if num and int(num.group(0)) != 1:
                start = f' start="{int(num.group(0))}"'
        rendered = []
        for item in items:
            head, rest = item[0], item[1:]
            while rest and rest[-1] == "":
                rest.pop()
            if not rest:
                rendered.append(f"<li>{_inline(head, self.base)}</li>")
                continue
            # Lines that continue the first paragraph (no blank line, not a block start) join it.
            k = 0
            head_lines = [head]
            while k < len(rest) and rest[k].strip() and not (
                _LIST_ITEM.match(rest[k]) or _FENCE.match(rest[k]) or rest[k].lstrip().startswith(">")
            ):
                head_lines.append(rest[k].strip())
                k += 1
            inner = self.blocks(_dedent(rest[k:])) if k < len(rest) else ""
            rendered.append(f"<li>{_inline(chr(10).join(head_lines), self.base)}{inner}</li>")
        return f"<{tag}{start}>" + "".join(rendered) + f"</{tag}>"


def _dedent(lines: list[str]) -> list[str]:
    indents = [len(l) - len(l.lstrip()) for l in lines if l.strip()]
    cut = min(indents) if indents else 0
    return [l[cut:] if l.strip() else "" for l in lines]


def render(md: str, base: str = "", heading_shift: int = 0) -> Doc:
    """Render Markdown to HTML. `base` is prefixed to site-absolute links
    (those starting with "/"); `heading_shift` demotes every heading by that
    many levels (a page that supplies its own <h1> passes 0 and strips the
    document's first heading itself)."""
    md = md.replace("\r\n", "\n").replace("\r", "\n")
    r = _Renderer(base, heading_shift)
    body = r.blocks(md.split("\n"))
    return Doc(html=body, toc=r.toc, title=r.title)
