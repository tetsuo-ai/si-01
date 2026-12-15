"""Page templates for the SI-01 site. Every page is plain HTML plus one small
script; the same data also renders a Markdown twin of each page."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

import mdlite

e = html.escape

NAV = [
    ("character", "Character", "/character/"),
    ("films", "Films", "/films/"),
    ("universe", "Universe", "/universe/"),
    ("make", "Make", "/make/"),
    ("manual", "Manual", "/manual/"),
    ("prompts", "Prompts", "/prompts/"),
    ("tools", "Tools", "/tools/"),
    ("kit", "Kit", "/kit/"),
]

KIND_LABEL = {
    "music-video": "Music video",
    "film": "Short film",
    "monologue": "Monologue",
    "broadcast": "Broadcast",
    "address": "Address",
    "teaser": "Teaser",
    "edit": "Edit",
}

PROMPT_KIND_LABEL = {
    "still": "Stills",
    "shot": "Shots",
    "sheet": "Sheets and references",  # people, places, objects and look frames, not only characters
    "lyrics": "Lyrics",
    "song-style": "Song style",
    "monologue": "Monologue",
    "edit": "Edits",
}
PROMPT_KIND_ORDER = ["sheet", "still", "shot", "edit", "song-style", "lyrics", "monologue"]


# ---------------------------------------------------------------- helpers

def runtime(seconds: float) -> str:
    total = int(round(seconds))
    h, m, s = total // 3600, (total % 3600) // 60, total % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def nice_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}, {y}"


def subst(site, text: str) -> str:
    """{{name}} variables in catalog Markdown and JSON strings."""
    s = site.cat["site"]
    values = {
        "site_url": site.origin + site.base,
        "repo_url": s["repo_url"],
        "repo_slug": s.get("repo_slug", ""),
        "studio_url": s["studio_url"],
        "x_url": s["x_url"],
        "x_handle": s["x_handle"],
        "skill_zip_url": site.abs("/kit/si-01-skill.zip"),
        "refs_zip_url": site.abs("/kit/si-01-reference-sheets.zip"),
        "mcp_url": site.origin + site.base + "/mcp",
        "llms_url": site.abs("/llms.txt"),
        "film_count": str(len(site.cat["films"])),
        "prompt_count": f"{total_prompts(site):,}",
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), text)


def total_prompts(site) -> int:
    return sum(len(f["prompts"]) for f in site.cat["films"]) + len(site.cat["extra_prompts"])


def md_html(site, text: str, shift: int = 0) -> mdlite.Doc:
    return mdlite.render(subst(site, text), base=site.base, heading_shift=shift)


def label(text: str, tag: str = "p") -> str:
    return f'<{tag} class="label">{e(text)}</{tag}>'


def copyblock(text: str, *, name: str = "", cls: str = "prompt", note: str = "") -> str:
    """A block of text with a Copy button. `name` labels it for screen readers."""
    aria = f' aria-label="Copy {e(name, quote=True)}"' if name else ""
    note_html = f'<p class="copynote">{e(note)}</p>' if note else ""
    return (
        '<div class="copyblock" data-copy-block>'
        f'<button class="copybtn" type="button" data-copy{aria}>Copy</button>'
        f'<pre class="{cls}" data-copy-text>{e(text)}</pre>{note_html}</div>'
    )


def img(site, image: dict, *, cls: str = "", sizes: str = "", eager: bool = False, alt: str | None = None) -> str:
    """An <img> from a catalog image object {src, thumb?, w, h, alt}."""
    src = site.url(image["src"])
    attrs = [f'src="{e(src, quote=True)}"']
    if image.get("thumb"):
        attrs.append(
            f'srcset="{e(site.url(image["thumb"]), quote=True)} {image.get("thumb_w", 720)}w, '
            f'{e(src, quote=True)} {image["w"]}w"'
        )
        attrs.append(f'sizes="{sizes or "(max-width: 760px) 100vw, 50vw"}"')
    if image.get("w") and image.get("h"):
        attrs.append(f'width="{image["w"]}" height="{image["h"]}"')
    text = image.get("alt", "") if alt is None else alt
    attrs.append(f'alt="{e(text, quote=True)}"')
    attrs.append('decoding="async"')
    attrs.append('fetchpriority="high"' if eager else 'loading="lazy"')
    if cls:
        attrs.append(f'class="{cls}"')
    return "<img " + " ".join(attrs) + ">"


def button(site, href: str, text: str, kind: str = "ghost", external: bool = False) -> str:
    rel = ' rel="noopener" target="_blank"' if external else ""
    arrow = '<span aria-hidden="true"> ↗</span>' if external else ""
    return f'<a class="btn btn-{kind}" href="{e(site.url(href), quote=True)}"{rel}>{e(text)}{arrow}</a>'


def kv(rows: list[tuple], cls: str = "kv") -> str:
    """A definition list. A row is (name, html) or (name, html, "wideCell") for one that spans the grid."""
    cells = []
    for row in rows:
        extra = f' class="{row[2]}"' if len(row) > 2 and row[2] else ""
        cells.append(f"<div{extra}><dt>{e(row[0])}</dt><dd>{row[1]}</dd></div>")
    return f'<dl class="{cls}">' + "".join(cells) + "</dl>"


def film_meta(film: dict) -> str:
    bits = [KIND_LABEL.get(film.get("kind", ""), film.get("kind", "").replace("-", " ").title())]
    if film.get("runtime"):
        bits.append(runtime(film["runtime"]))
    if film.get("released"):
        bits.append(film["released"][:4])
    return " · ".join(b for b in bits if b)


def film_card(site, film: dict, *, big: bool = False) -> str:
    poster = film.get("poster")
    media = img(site, poster, cls="cardPoster", sizes="(max-width: 760px) 100vw, 640px", alt="") if poster else ""
    loop = ""
    if film.get("loop"):
        loop = (
            f'<video class="cardLoop" muted loop playsinline preload="none" tabindex="-1" aria-hidden="true" '
            f'data-loop src="{e(site.url(film["loop"]), quote=True)}"></video>'
        )
    tint = f' style="--tint:{e(film["tint"], quote=True)}"' if film.get("tint") else ""
    return (
        f'<a class="card{" cardBig" if big else ""}" href="{site.url("/films/" + film["slug"] + "/")}"{tint}>'
        f'<span class="cardFrame">{media}{loop}</span>'
        f'<span class="cardBody"><span class="label">{e(film_meta(film))}</span>'
        f'<span class="cardTitle">{e(film["title"])}</span>'
        f'<span class="cardLine">{e(film.get("logline", ""))}</span></span></a>'
    )


def section(title: str, body: str, *, tag: str = "", ident: str = "", lede: str = "", cls: str = "") -> str:
    head = (label(tag) if tag else "") + f"<h2>{e(title)}</h2>" + (f'<p class="sectionLede">{lede}</p>' if lede else "")
    attr = f' id="{ident}"' if ident else ""
    return f'<section class="section {cls}"{attr}><div class="sectionHead">{head}</div>{body}</section>'


def toc_html(doc: mdlite.Doc, levels: tuple[int, ...] = (2,)) -> str:
    items = [(lvl, hid, text) for lvl, hid, text in doc.toc if lvl in levels]
    if len(items) < 3:
        return ""
    links = "".join(f'<li class="toc{lvl}"><a href="#{hid}">{e(text)}</a></li>' for lvl, hid, text in items)
    return f'<nav class="toc" aria-label="On this page"><p class="label">On this page</p><ol>{links}</ol></nav>'


def strip_first_h1(md: str) -> str:
    return re.sub(r"\A\s*# .+\n+", "", md, count=1)


# ------------------------------------------------------------------ shell

def shell(site, *, path: str, title: str, description: str, body: str, section: str = "",
          image: str | None = None, md_path: str | None = None, wide: bool = False,
          scripts: tuple[str, ...] = (), listed: bool = True) -> str:
    # listed=False: the not-found page, served at every missing address, so it names no address of its own and asks
    # search engines not to list it
    s = site.cat["site"]
    v = site.asset_version
    full_title = s["name"] + " · " + s["studio"] if path == "/" else f"{title} · {s['name']}"
    og_image = site.abs(image or "/media/og.jpg")
    current = ' aria-current="page"'  # outside the f-string: Python 3.10 allows no backslash inside one
    nav = "".join(
        f'<a href="{site.url(href)}"{current if key == section else ""}>{e(text)}</a>'
        for key, text, href in NAV
    )
    alt_md = f'<link rel="alternate" type="text/markdown" href="{site.url("/" + md_path)}">' if md_path else ""
    own_address = (f'<link rel="canonical" href="{e(site.abs(path), quote=True)}">' if listed else
                   '<meta name="robots" content="noindex">')
    og_address = f'<meta property="og:url" content="{e(site.abs(path), quote=True)}">\n' if listed else ""
    extra = "".join(f'<script src="{site.url("/assets/" + name)}?v={v}" defer></script>' for name in scripts)
    md_link = (
        f'<a href="{site.url("/" + md_path)}">This page as Markdown</a>' if md_path else ""
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(description, quote=True)}">
{own_address}
{alt_md}
<meta property="og:title" content="{e(full_title, quote=True)}">
<meta property="og:description" content="{e(description, quote=True)}">
{og_address}<meta property="og:site_name" content="{e(s['name'], quote=True)}">
<meta property="og:type" content="website">
<meta property="og:image" content="{e(og_image, quote=True)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:creator" content="{e(s['x_handle'], quote=True)}">
<meta name="theme-color" content="#14151e">
<link rel="icon" href="{site.url('/favicon.svg')}" type="image/svg+xml">
<link rel="preload" href="{site.url('/fonts/archivo-latin.woff2')}" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{site.url('/assets/site.css')}?v={v}">
<script>try{{var t=new URLSearchParams(location.search).get("theme")||localStorage.getItem("si01-theme");if(t==="dark"||t==="light")document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
</head>
<body class="s-{e(section or 'home')}{' wide' if wide else ''}" data-base="{e(site.base, quote=True)}">
<a class="skip" href="#main">Skip to content</a>
<header class="bar">
<a class="brand" href="{site.url('/')}" aria-label="SI-01, AgenC Studios: home">
<span class="mark" aria-hidden="true"></span>
<span class="brandWord">AgenC Studios</span>
<span class="brandSep" aria-hidden="true">//</span>
<span class="tag">SI-<span class="o1">01</span></span>
</a>
<button class="menuBtn" type="button" aria-expanded="false" aria-controls="nav">Menu</button>
<nav class="nav" id="nav" aria-label="Site">{nav}</nav>
</header>
<main id="main">
{body}
</main>
<footer class="foot">
<div class="footGrid">
<div class="footLead">
<p class="tag footTag">SI-<span class="o1">01</span></p>
<p>{e(s['footer_line'])}</p>
</div>
<nav aria-label="SI-01"><p class="label">SI-01</p>
<a href="{site.url('/character/')}">Character</a>
<a href="{site.url('/universe/')}">Universe</a>
<a href="{site.url('/films/')}">Films</a>
<a href="{site.url('/using/')}">Using SI-01</a></nav>
<nav aria-label="Make"><p class="label">Make</p>
<a href="{site.url('/make/')}">Make something</a>
<a href="{site.url('/manual/')}">Manual</a>
<a href="{site.url('/prompts/')}">Prompts</a>
<a href="{site.url('/tools/')}">Tools</a>
<a href="{site.url('/kit/')}">Kit</a></nav>
<nav aria-label="For your agent"><p class="label">For your agent</p>
<a href="{site.url('/llms.txt')}">llms.txt</a>
<a href="{site.url('/api/index.json')}">JSON</a>
<a href="{site.url('/kit/')}#mcp">MCP server</a>
{md_link}</nav>
<nav aria-label="Studio"><p class="label">Studio</p>
<a href="{e(s['studio_url'], quote=True)}" rel="noopener">AgenC Studios<span aria-hidden="true"> ↗</span></a>
<a href="{e(s['x_url'], quote=True)}" rel="noopener">{e(s['x_handle'])} on X<span aria-hidden="true"> ↗</span></a>
<a href="{e(s['repo_url'], quote=True)}" rel="noopener">Source<span aria-hidden="true"> ↗</span></a></nav>
</div>
<p class="footNote"><span class="clock">03:00:00</span> {e(s['footer_note'])}<button class="themeBtn" type="button" data-theme-toggle aria-pressed="false">Night / day</button></p>
</footer>
<script src="{site.url('/assets/site.js')}?v={v}" defer></script>
{extra}
</body>
</html>
"""


def page_head(tag: str, title: str, lede: str = "", actions: str = "", sub: str = "") -> str:
    lede_html = f'<p class="lede">{lede}</p>' if lede else ""
    sub_html = f'<p class="headSub">{e(sub)}</p>' if sub else ""
    act = f'<div class="actions">{actions}</div>' if actions else ""
    shown = '<span class="tag">SI-<span class="o1">01</span></span>' if title == "SI-01" else e(title)
    return f'<header class="pageHead">{label(tag)}<h1>{shown}</h1>{sub_html}{lede_html}{act}</header>'


# ------------------------------------------------------------------- home

def identity_tabs(site, ident: str = "identity") -> str:
    ch = site.cat["character"]
    blocks = ch["id_block"]["blocks"]
    tabs, panels = [], []
    for k, block in enumerate(blocks):
        selected = "true" if k == 0 else "false"
        tabindex = "" if k == 0 else ' tabindex="-1"'  # outside the f-string: Python 3.10 allows no backslash inside one
        tabs.append(
            f'<button role="tab" type="button" id="{ident}-tab-{block["id"]}" aria-controls="{ident}-panel-{block["id"]}" '
            f'aria-selected="{selected}"{tabindex}>{e(block["name"])}</button>'
        )
        panels.append(
            f'<div role="tabpanel" id="{ident}-panel-{block["id"]}" aria-labelledby="{ident}-tab-{block["id"]}"'
            f'{"" if k == 0 else " hidden"}>'
            + copyblock(block["text"], name=block["name"], note=block.get("use", ""))
            + "</div>"
        )
    return f'<div class="tabs" data-tabs><div class="tablist" role="tablist" aria-label="Her ID block">{"".join(tabs)}</div>{"".join(panels)}</div>'


def home(site) -> None:
    cat = site.cat
    s, ch = cat["site"], cat["character"]
    films = cat["films"]
    featured = next((f for f in films if f["slug"] == cat.get("featured")), films[0] if films else None)
    hero = s.get("hero")
    hero_img = img(site, hero, cls="heroArt", eager=True, sizes="100vw", alt=hero.get("alt", "")) if hero else ""
    hero_style = ""
    if hero and hero.get("focus"):
        fx, fy = hero["focus"]
        hero_style = f' style="--hero-x:{fx}%;--hero-y:{fy}%;--hero-x-phone:{hero.get("focus_phone", fx)}%"'
    first = ch["id_block"]["blocks"][0]
    stats = [
        (str(len(films)), "films"),
        (f"{total_prompts(site):,}", "prompts, as they ran"),
        (str(len(ch["looks"])), "outfits with sheets"),
        (str(len(cat["manual"])), "manual pages"),
    ]
    stats_html = "".join(f"<li><strong>{e(n)}</strong><span class=\"label\">{e(t)}</span></li>" for n, t in stats)
    body = f"""
<section class="hero"{hero_style}>
{hero_img}
<div class="heroShade" aria-hidden="true"></div>
<div class="heroBody">
{label(s['hero_tag'])}
<h1 class="heroTitle"><span class="tag">SI-<span class="o1">01</span></span></h1>
<p class="heroLine">{e(s['hero_line'])}</p>
<p class="heroLede">{e(s['hero_lede'])}</p>
</div>
</section>

<div class="quick">
<button type="button" aria-label="Copy her ID block" aria-describedby="quick-id-text" data-copy-value="{e(first['text'], quote=True)}" data-copy-toast="Her ID block is on your clipboard. Paste it into any image prompt.">
{label('One click')}<strong>Copy her ID block</strong><span id="quick-id-text">{e(s['quick'][0])}</span></button>
<a href="{site.url('/kit/si-01-reference-sheets.zip')}" download>
{label('One click')}<strong>Download her sheets</strong><span>{e(s['quick'][1])}</span></a>
<a href="{'#film' if s.get('film') else site.url('/kit/') + '#install'}">
{label('Two lines')}<strong>{e((s.get('film') or {}).get('quick') or 'Connect your agent')}</strong><span>{e(s['quick'][2])}</span></a>
</div>

<section class="section start" id="make">
<div class="sectionHead">{label('Make')}<h2>{e(s['start_title'])}</h2>
<p class="sectionLede">{e(s['start_lede'])}</p></div>
<div class="startGrid">
<div class="startText">
{identity_tabs(site)}
</div>
<ol class="steps">
{''.join(f'<li><strong>{e(st["title"])}</strong><span>{md_html(site, st["text"]).html[3:-4]}</span></li>' for st in s['steps'])}
</ol>
</div>
<p class="more">{button(site, '/make/', 'Open the prompt builder', 'solid')} {button(site, '/character/', 'Read her file')}</p>
</section>
{film_path(site)}
<section class="section" id="films">
<div class="sectionHead">{label('Now screening')}<h2>The films</h2>
<p class="sectionLede">{e(s['films_lede'])}</p></div>
{film_card(site, featured, big=True) if featured else ''}
<div class="grid">
{''.join(film_card(site, f) for f in films if f is not featured)}
</div>
<ul class="stats">{stats_html}</ul>
</section>

<section class="section" id="kit">
<div class="sectionHead">{label('Kit')}<h2>{e(s['kit_title'])}</h2>
<p class="sectionLede">{e(s['kit_lede'])}</p></div>
{install_tabs(site, 'home-install')}
<p class="more">{button(site, '/kit/', 'Everything in the kit')}</p>
</section>

<section class="section" id="manual">
<div class="sectionHead">{label('Manual')}<h2>{e(s['manual_title'])}</h2>
<p class="sectionLede">{e(s['manual_lede'])}</p></div>
{manual_list(site)}
</section>
"""
    md = home_md(site)
    site.page("/", title=s["name"], description=s["description"], body=body, md=md, section="", wide=True)


def home_md(site) -> str:
    cat = site.cat
    s = cat["site"]
    lines = [f"# {s['name']}", "", s["description"], "", s["hero_lede"], "", "## Start", ""]
    for block in cat["character"]["id_block"]["blocks"]:
        lines += [f"### {block['name']}", "", "```prompt", block["text"], "```", ""]
    lines += film_path_md(site)
    lines += ["## Films", ""]
    for f in cat["films"]:
        lines.append(f"- [{f['title']}]({site.abs('/films/' + f['slug'] + '.md')}): {f.get('logline', '')}")
    lines += ["", "## Make", "",
              f"- [Make something with her]({site.abs('/make.md')})",
              f"- [The character]({site.abs('/character.md')})",
              f"- [The tools]({site.abs('/tools.md')})",
              f"- [The kit]({site.abs('/kit.md')})", "", "## Manual", ""]
    for d in cat["manual"]:
        lines.append(f"- [{d['meta'].get('title', d['slug'])}]({site.abs('/manual/' + d['slug'] + '.md')}): {d['meta'].get('summary', '')}")
    return "\n".join(lines)


def manual_list(site) -> str:
    items = []
    for d in site.cat["manual"]:
        group = d["meta"].get("group", "")
        items.append(
            f'<li><a href="{site.url("/manual/" + d["slug"] + "/")}">'
            + (f'<span class="num">{e(group)}</span>' if group else "")
            + f'<span class="mTitle">{e(d["meta"].get("title", d["slug"]))}</span>'
            f'<span class="mSum">{e(d["meta"].get("summary", ""))}</span></a></li>'
        )
    return f'<ul class="manualList">{"".join(items)}</ul>'


def install_tabs(site, ident: str, items: list | None = None, aria: str = "Install") -> str:
    """The install commands, one tab per client. The text comes from site.json
    so the page, the README and the kit page agree. `items` gives other tabs of
    the same shape (the home page's ways into a film)."""
    tabs, panels = [], []
    for k, item in enumerate(site.cat["site"]["install"] if items is None else items):
        selected = "true" if k == 0 else "false"
        tabindex = "" if k == 0 else ' tabindex="-1"'  # outside the f-string: Python 3.10 allows no backslash inside one
        tabs.append(
            f'<button role="tab" type="button" id="{ident}-tab-{item["id"]}" aria-controls="{ident}-panel-{item["id"]}" '
            f'aria-selected="{selected}"{tabindex}>{e(item["name"])}</button>'
        )
        steps = []
        for step in item["steps"]:
            text = md_html(site, step.get("text", "")).html if step.get("text") else ""
            code_text = step.get("code") or ""
            what = (step.get("copy_name") or ("the install commands" if "install" in code_text or "add " in code_text else "this line"))
            code = copyblock(subst(site, step["code"]), cls="prompt" if step.get("wrap") else "code",
                             name=f"{what} for {item['name']}") if step.get("code") else ""
            steps.append(f"<li>{text}{code}</li>")
        panels.append(
            f'<div role="tabpanel" id="{ident}-panel-{item["id"]}" aria-labelledby="{ident}-tab-{item["id"]}"'
            f'{"" if k == 0 else " hidden"}><ol class="installSteps">{"".join(steps)}</ol></div>'
        )
    return (f'<div class="tabs" data-tabs><div class="tablist" role="tablist" aria-label="{e(aria, quote=True)}">'
            f'{"".join(tabs)}</div>{"".join(panels)}</div>')


def film_path(site) -> str:
    """The home page's way to a whole film: install, then the agent or the studio, the stages, and the three ways
    to run it with what each one needs. The words are site.json's "film"."""
    f = site.cat["site"].get("film")
    if not f:
        return ""
    steps = "".join(f'<li><strong>{e(st["title"])}</strong><span>{md_html(site, st["text"]).html[3:-4]}</span></li>'
                    for st in f["steps"])
    ways = "".join(f'<a href="{e(site.url(w["href"]), quote=True)}">{label(w["label"])}<strong>{e(w["name"])}</strong>'
                   f'<span>{e(w["text"])}</span></a>' for w in f["ways"])
    more = " ".join(button(site, b["href"], b["text"], "solid" if k == 0 else "ghost")
                    for k, b in enumerate(f.get("more") or []))
    return f"""
<section class="section start" id="film">
<div class="sectionHead">{label(f.get('tag') or 'Film')}<h2>{e(f['title'])}</h2>
<p class="sectionLede">{e(f['lede'])}</p></div>
<div class="startGrid">
<div class="startText">
{install_tabs(site, 'home-film', f['start'], aria=f.get('start_label') or 'Ways to work')}
</div>
<ol class="steps">
{steps}
</ol>
</div>
<h3 class="subhead">{e(f['ways_title'])}</h3>
<div class="quick">
{ways}
</div>
<p class="more">{more}</p>
</section>
"""


def film_path_md(site) -> list[str]:
    """The film section in the home page's Markdown twin."""
    f = site.cat["site"].get("film")
    if not f:
        return []
    out = [f"## {f['title']}", "", f["lede"], ""]
    for k, st in enumerate(f["steps"], 1):
        text = re.sub(r"\]\((#[\w-]+)\)", lambda m: "](" + site.abs("/" + m.group(1)) + ")", st["text"])
        out.append(f"{k}. **{st['title']}.** {subst(site, text)}")
    out.append("")
    for item in f["start"]:
        out += [f"### {item['name']}", ""]
        for step in item["steps"]:
            text = re.sub(r"\]\((#[\w-]+)\)", lambda m: "](" + site.abs("/" + m.group(1)) + ")", step.get("text", ""))
            if text:
                out += [subst(site, text).strip(), ""]
            if step.get("code"):
                out += ["```", subst(site, step["code"]), "```", ""]
    out += [f"### {f['ways_title']}", ""]
    out += [f"- **{w['name']}.** {w['text']}" for w in f["ways"]]
    out += [""] + [f"- [{b['text']}]({site.abs(b['href'])})" for b in f.get("more") or []] + [""]
    return out


# -------------------------------------------------------------- character

def character(site) -> None:
    ch = site.cat["character"]
    films = {f["slug"]: f for f in site.cat["films"]}

    def film_links(slugs: list[str]) -> str:
        links = [
            f'<a href="{site.url("/films/" + s + "/")}">{e(films[s]["title"])}</a>' for s in slugs if s in films
        ]
        return ", ".join(links)

    sheet = ch["sheet"]
    cells = []
    for row in ch["card"]:
        cls = ' class="wideCell"' if row.get("wide") else ""
        big = ' class="big"' if row.get("big") else ""
        cells.append(f'<div{cls}><dt>{e(row["k"])}</dt><dd{big}>{e(row["v"])}</dd></div>')
    card_html = '<dl class="kv card">' + "".join(cells) + "</dl>"
    intro = "".join(f"<p>{md_html(site, p).html[3:-4]}</p>" for p in ch["intro"])

    constants = "".join(
        f'<li><h3>{e(c["title"])}</h3><p>{md_html(site, c["text"]).html[3:-4]}</p></li>' for c in ch["regulation"]
    )

    looks = []
    for look in ch["looks"]:
        pic = img(site, look["image"], cls="lookImg", sizes="(max-width: 760px) 100vw, 420px") if look.get("image") else ""
        used = film_links(look.get("films", []))
        used_html = f'<p class="used"><span class="label">Worn in</span> {used}</p>' if used else ""
        dl = (
            f'<a class="dl" href="{site.url(look["download"])}" download>Download the sheet</a>' if look.get("download") else ""
        )
        looks.append(
            f'<article class="look" id="look-{e(look["id"], quote=True)}">'
            f'<div class="lookPic">{pic}</div><div class="lookBody">'
            f'<h3>{e(look["name"])}</h3><p>{md_html(site, look["summary"]).html[3:-4]}</p>'
            + copyblock(look["wardrobe"], name=look["name"] + " wardrobe text")
            + used_html + dl + "</div></article>"
        )

    styles = []
    for style in ch["styles"]:
        pic = img(site, style["image"], cls="lookImg", sizes="(max-width: 760px) 100vw, 420px") if style.get("image") else ""
        used = film_links(style.get("films", []))
        used_html = f'<p class="used"><span class="label">Seen in</span> {used}</p>' if used else ""
        styles.append(
            f'<article class="look" id="style-{e(style["id"], quote=True)}">'
            f'<div class="lookPic">{pic}</div><div class="lookBody">'
            f'<h3>{e(style["name"])}</h3><p>{md_html(site, style["summary"]).html[3:-4]}</p>'
            + copyblock(style["text"], name=style["name"] + " style text")
            + used_html + "</div></article>"
        )

    props = "".join(
        f'<li><h3>{e(p["title"])}</h3><p>{md_html(site, p["text"]).html[3:-4]}</p></li>' for p in ch["props"]
    )
    who = "".join(f"<li>{md_html(site, w).html[3:-4]}</li>" for w in ch["who"])
    rules = "".join(f"<li>{md_html(site, r).html[3:-4]}</li>" for r in ch["rules"])
    never = "".join(
        f'<li><strong>{e(n["title"])}</strong> {md_html(site, n["text"]).html[3:-4]}</li>' for n in ch["breaks"]
    )
    lines = "".join(
        f'<div class="line" id="line-{e(x["id"], quote=True)}"><h4>{e(x["name"])}</h4>'
        + copyblock(x["text"], name=x["name"], note=x.get("use", "")) + "</div>"
        for x in ch["id_block"]["lines"]
    )
    variants = "".join(
        f'<aside class="variant"><h3>{e(v["title"])}</h3><p>{md_html(site, v["text"]).html[3:-4]}</p></aside>'
        for v in ch.get("variants", [])
    )
    fc = ch.get("file_card")
    file_card = ""
    if fc:
        file_card = (
            '<section class="section" id="file-001"><div class="sectionHead">' + label("Artefact") + "<h2>File 001</h2></div>"
            f'<figure class="fileCard"><a href="{site.url(fc["download"])}">'
            + img(site, fc["image"], sizes="(max-width: 760px) 100vw, 520px")
            + f'</a><figcaption>{e(fc["caption"])}</figcaption></figure></section>'
        )
    refs = "".join(
        f'<figure class="ref"><a href="{site.url(r["download"])}" download>'
        + img(site, r["image"], sizes="(max-width: 760px) 50vw, 300px")
        + f'</a><figcaption><strong>{e(r["title"])}</strong>{e(r["about"])}</figcaption></figure>'
        for r in ch["refs"]
    )

    body = f"""
{page_head('SI-01 // Unit file', ch['name'], sub=ch['reading'])}
<section class="split">
<figure class="sheet"><a href="{site.url(sheet['download'])}">{img(site, sheet['image'], eager=True, sizes='(max-width: 900px) 100vw, 58vw')}</a>
<figcaption>{e(sheet['caption'])}</figcaption></figure>
<div class="dossier">
{card_html}
<div class="prose">{intro}</div>
</div>
</section>

{section('Her ID block', identity_tabs(site, 'char-identity') + f'<p class="after">{md_html(site, ch["id_block"]["note"]).html[3:-4]}</p>'
         + f'<h3 class="subhead">Lines to add</h3><p class="after">{e(ch["id_block"]["lines_lede"])}</p><div class="lines">{lines}</div>',
         tag='Description', ident='id', lede=e(ch['id_block']['lede']))}

{section('The same in every frame', f'<ul class="facts">{constants}</ul>', tag='Regulation', ident='regulation',
         lede=e(ch['regulation_lede']))}

{section('What she wears', ''.join(looks), tag='Issue', ident='wears', lede=e(ch['looks_lede']), cls='looks')}

{section('How she is drawn', ''.join(styles) + variants, tag='Drawn as', ident='drawn', lede=e(ch['styles_lede']), cls='looks')}

{section('What she carries', f'<ul class="facts">{props}</ul>', tag='Carried', ident='carries')}

{section('How she behaves', f'<ul class="plain">{who}</ul>', tag='Disposition', ident='behaves')}

{section('Her five rules', f'<ol class="rules">{rules}</ol>', tag='Standing orders', ident='rules', lede=e(ch['rules_lede']))}

{section('What breaks her', f'<ul class="never">{never}</ul>', tag='Out of uniform', ident='breaks', lede=e(ch['breaks_lede']))}

{section('Reference sheets', f'<div class="refs">{refs}</div><p class="more">'
         + f'<a class="btn btn-solid" href="{site.url("/kit/si-01-reference-sheets.zip")}" download>Download every sheet (zip)</a></p>',
         tag='Attach these', ident='sheets', lede=e(ch['refs_lede']))}
{file_card}
"""
    site.page("/character/", title="Character", description=ch["summary"], body=body,
              md=character_md(site), section="character", image=sheet["image"]["src"])


def character_md(site) -> str:
    c = site.cat["character"]
    out = [f"# {c['name']}", "", f"*{c['reading']}*", "", c["summary"], ""]
    out += [subst(site, p) for p in c["intro"]]
    out += ["", "## Card", ""]
    out += [f"- **{row['k']}**: {row['v']}" for row in c["card"]]
    out += ["", "## Her ID block", "", c["id_block"]["lede"], ""]
    for block in c["id_block"]["blocks"]:
        out += [f"### {block['name']}", "", block.get("use", ""), "", "```prompt", block["text"], "```", ""]
    out += [subst(site, c["id_block"]["note"]), "", "### Lines to add", "", c["id_block"]["lines_lede"], ""]
    for line in c["id_block"]["lines"]:
        out += [f"**{line['name']}.** {line.get('use', '')}", "", "```prompt", line["text"], "```", ""]
    out += ["## The same in every frame", "", c["regulation_lede"], ""]
    out += [f"- **{k['title']}.** {subst(site, k['text'])}" for k in c["regulation"]]
    out += ["", "## What she wears", "", c["looks_lede"], ""]
    for look in c["looks"]:
        out += [f"### {look['name']}", "", subst(site, look["summary"]), "", "```prompt", look["wardrobe"], "```", ""]
        if look.get("download"):
            out += [f"Sheet: {site.abs(look['download'])}", ""]
    out += ["## How she is drawn", "", c["styles_lede"], ""]
    for style in c["styles"]:
        out += [f"### {style['name']}", "", subst(site, style["summary"]), "", "```prompt", style["text"], "```", ""]
    for v in c.get("variants", []):
        out += [f"### {v['title']}", "", subst(site, v["text"]), ""]
    out += ["## What she carries", ""]
    out += [f"- **{p['title']}.** {subst(site, p['text'])}" for p in c["props"]]
    out += ["", "## How she behaves", ""]
    out += [f"- {subst(site, w)}" for w in c["who"]]
    out += ["", "## Her five rules", "", c["rules_lede"], ""]
    out += [f"{k}. {subst(site, r)}" for k, r in enumerate(c["rules"], 1)]
    out += ["", "## What breaks her", "", c["breaks_lede"], ""]
    out += [f"- **{n['title']}** {subst(site, n['text'])}" for n in c["breaks"]]
    out += ["", "## Reference sheets", "", c["refs_lede"], ""]
    out += [f"- {r['title']}: {site.abs(r['download'])} ({r['about']})" for r in c["refs"]]
    out += ["", f"All of them in one file: {site.abs('/kit/si-01-reference-sheets.zip')}"]
    return "\n".join(out)


# ------------------------------------------------------------------ films

def films_index(site) -> None:
    cat = site.cat
    s = cat["site"]
    films = cat["films"]
    featured = next((f for f in films if f["slug"] == cat.get("featured")), films[0] if films else None)
    total = sum(f.get("runtime", 0) for f in films)
    shelf = ""
    if cat.get("shelf"):
        def shelf_title(x: dict) -> str:
            if x.get("post"):
                return (f'<a class="mTitle" href="{e(x["post"], quote=True)}" rel="noopener" target="_blank">'
                        f'{e(x["title"])}<span aria-hidden="true"> ↗</span></a>')
            return f'<span class="mTitle">{e(x["title"])}</span>'

        rows = "".join(f'<li>{shelf_title(x)}<span class="mSum">{e(x["note"])}</span></li>' for x in cat["shelf"])
        shelf = section("She is also in", f'<ul class="shelf">{rows}</ul>', tag="Elsewhere", ident="elsewhere",
                        lede="Films and shorts outside the series where she appears. Each links to its post.")
    body = f"""
{page_head('SI-01 // Films', 'The films', lede=e(s['films_lede']),
           sub=f"{len(films)} films · {runtime(total)} in all")}
{film_card(site, featured, big=True) if featured else ''}
<div class="grid">
{''.join(film_card(site, f) for f in films if f is not featured)}
</div>
{shelf}
"""
    md = ["# The films", "", s["films_lede"], ""]
    for f in films:
        md.append(f"- [{f['title']}]({site.abs('/films/' + f['slug'] + '.md')}) ({film_meta(f)}): {f.get('logline', '')}")
    site.page("/films/", title="Films", description=s["films_lede"], body=body, md="\n".join(md), section="films", wide=True)


def film_tabs(site, film: dict, current: str) -> str:
    base = f"/films/{film['slug']}/"
    items = [("film", "The film", base)]
    if film.get("record"):
        items.append(("record", "Production log", base + "record/"))
    if film["prompts"]:
        items.append(("prompts", f"Prompts ({len(film['prompts'])})", base + "prompts/"))
    here = ' aria-current="page"'  # outside the f-string: Python 3.10 allows no backslash inside one
    links = "".join(
        f'<a href="{site.url(href)}"{here if key == current else ""}>{e(text)}</a>'
        for key, text, href in items
    )
    return f'<nav class="subnav" aria-label="{e(film["title"], quote=True)}">{links}</nav>'


def theater(site, film: dict) -> str:
    poster = film.get("poster")
    poster_html = img(site, poster, cls="theaterPoster", eager=True, sizes="(max-width: 1280px) 100vw, 1280px", alt="") if poster else ""
    loop = (
        f'<video class="theaterLoop" muted loop playsinline autoplay preload="metadata" aria-hidden="true" tabindex="-1" '
        f'data-autoloop src="{e(site.url(film["loop"]), quote=True)}"></video>'
        if film.get("loop") else ""
    )
    play = ""
    if film.get("youtube"):
        play = (
            f'<button class="play" type="button" data-youtube="{e(film["youtube"], quote=True)}" '
            f'aria-label="Play {e(film["title"], quote=True)}"><span aria-hidden="true"></span>Play</button>'
        )
    elif film.get("post"):
        play = (
            f'<a class="play" href="{e(film["post"], quote=True)}" rel="noopener" target="_blank" '
            f'aria-label="Watch {e(film["title"], quote=True)} on X"><span aria-hidden="true"></span>Watch on X</a>'
        )
    tint = f' style="--tint:{e(film["tint"], quote=True)}"' if film.get("tint") else ""
    return f'<div class="theater"{tint}>{poster_html}{loop}{play}</div>'


def gallery_html(site, film: dict) -> str:
    items = film.get("gallery") or []
    if not items:
        return ""
    by_id = {p["id"]: p for p in film["prompts"]}
    figures, data = [], []
    for k, g in enumerate(items):
        prompt = by_id.get(g.get("prompt", ""))
        data.append({
            "src": site.url(g["src"]),
            "w": g.get("w"), "h": g.get("h"),
            "alt": g.get("alt", ""),
            "prompt": prompt["prompt"] if prompt else "",
            "model": prompt.get("model", "") if prompt else "",
            "id": g.get("prompt", ""),
        })
        figures.append(
            f'<button class="shot" type="button" data-gallery="{k}" aria-label="Open: {e(g.get("alt", ""), quote=True)}">'
            + img(site, g, sizes="(max-width: 760px) 50vw, 420px")
            + "</button>"
        )
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (
        f'<div class="gallery">{"".join(figures)}</div>'
        f'<script type="application/json" id="gallery-data">{blob}</script>'
        '<dialog class="lightbox" id="lightbox" aria-label="Still">'
        '<form method="dialog"><button class="lightboxClose" aria-label="Close">Close</button></form>'
        '<div class="lightboxBody"><img alt="" id="lightbox-img"><div class="lightboxSide">'
        '<p class="label" id="lightbox-meta"></p><p id="lightbox-alt"></p>'
        '<div class="copyblock" data-copy-block id="lightbox-prompt" hidden>'
        '<button class="copybtn" type="button" data-copy aria-label="Copy this still\'s prompt">Copy</button>'
        '<pre class="prompt" data-copy-text></pre></div></div></div></dialog>'
    )


def film_page(site, film: dict, prev: dict | None, nxt: dict | None) -> None:
    ch = site.cat["character"]
    looks = {x["id"]: x for x in ch["looks"]}
    styles = {x["id"]: x for x in ch["styles"]}
    actions = []
    if film.get("post"):
        actions.append(button(site, film["post"], "Watch the premiere on X", "solid", external=True))
    if film.get("youtube"):
        actions.append(button(site, f"https://www.youtube.com/watch?v={film['youtube']}", "YouTube", external=True))
    if film.get("record"):
        actions.append(button(site, f"/films/{film['slug']}/record/", "Production log"))
    if film["prompts"]:
        actions.append(button(site, f"/films/{film['slug']}/prompts/", f"All {len(film['prompts'])} prompts"))

    facts: list[tuple] = []
    if film.get("released"):
        facts.append(("Released", e(nice_date(film["released"]))))
    if film.get("runtime"):
        facts.append(("Runtime", runtime(film["runtime"])))
    if film.get("style") in styles:
        facts.append(("Drawn as", f'<a href="{site.url("/character/#style-" + film["style"])}">{e(styles[film["style"]]["name"])}</a>'))
    if film.get("wardrobe") in looks:
        facts.append(("She wears", f'<a href="{site.url("/character/#look-" + film["wardrobe"])}">{e(looks[film["wardrobe"]]["name"])}</a>'))
    for row in film.get("made_with", []):
        facts.append((row["role"], e(row["tool"])))
    for row in film.get("numbers", []):
        facts.append((row["k"], e(str(row["v"]))))
    if film.get("credit"):
        facts.append(("Credits", md_html(site, film["credit"]).html[3:-4], "wideCell"))

    if film.get("wardrobe_note"):
        facts.insert(next((k for k, f in enumerate(facts) if f[0] == "Drawn as"), len(facts) - 1) + 1,
                     ("She wears", e(film["wardrobe_note"]), "wideCell"))
    if film.get("look_name"):
        facts.insert(0, ("The look", e(film["look_name"]), "wideCell"))
    halves = [f for f in facts if len(f) < 3]
    if len(halves) % 2:
        last = facts.index(halves[-1])
        facts[last] = (halves[-1][0], halves[-1][1], "wideCell")
    story = md_html(site, film.get("story", ""), shift=1).html
    look_block = ""
    if film.get("look_text"):
        look_block = section("The look, in words", copyblock(film["look_text"], name="the look text"),
                             tag=film.get("look_name") or "Look", ident="look",
                             lede="The look block this film's prompts carried.")
    gallery = gallery_html(site, film)
    gallery_section = section("Stills", gallery, tag="From the film", ident="stills",
                              lede="Open one to read the prompt it was made from.") if gallery else ""
    pager = ""
    if prev or nxt:
        left = (f'<a class="pagerPrev" href="{site.url("/films/" + prev["slug"] + "/")}"><span class="label">Previous</span>{e(prev["title"])}</a>'
                if prev else "<span></span>")
        right = (f'<a class="pagerNext" href="{site.url("/films/" + nxt["slug"] + "/")}"><span class="label">Next</span>{e(nxt["title"])}</a>'
                 if nxt else "<span></span>")
        pager = f'<nav class="pager" aria-label="More films">{left}{right}</nav>'

    body = f"""
{theater(site, film)}
<header class="pageHead filmHead">
{label('SI-01 // ' + film_meta(film))}
<h1>{e(film['title'])}</h1>
<p class="lede">{e(film.get('logline', ''))}</p>
<div class="actions">{''.join(actions)}</div>
</header>
{film_tabs(site, film, 'film')}
<section class="split filmSplit">
<div class="prose">{story}</div>
<aside class="dossier">{kv(facts, 'kv card')}</aside>
</section>
{gallery_section}
{look_block}
{pager}
"""
    scripts = ("gallery.js",) if gallery else ()
    site.page(f"/films/{film['slug']}/", title=film["title"], description=film.get("logline", ""), body=body,
              md=film_md(site, film), section="films", image=(film.get("poster") or {}).get("src"), kind="film",
              wide=True, scripts=scripts)


def film_md(site, film: dict) -> str:
    out = [f"# {film['title']}", "", film_meta(film), "", film.get("logline", ""), ""]
    if film.get("post"):
        out.append(f"- Premiere: {film['post']}")
    if film.get("youtube"):
        out.append(f"- YouTube: https://www.youtube.com/watch?v={film['youtube']}")
    if film.get("released"):
        out.append(f"- Released: {film['released']}")
    if film.get("runtime"):
        out.append(f"- Runtime: {runtime(film['runtime'])}")
    for row in film.get("made_with", []):
        out.append(f"- {row['role']}: {row['tool']}")
    for row in film.get("numbers", []):
        out.append(f"- {row['k']}: {row['v']}")
    if film.get("credit"):
        out.append(f"- Credits: {subst(site, film['credit'])}")
    if film.get("wardrobe_note"):
        out.append(f"- She wears: {film['wardrobe_note']}")
    out += ["", "## Story", "", subst(site, film.get("story", "")), ""]
    if film.get("look_text"):
        out += [f"## The look: {film.get('look_name', '')}".rstrip(": "), "", "```prompt", film["look_text"], "```", ""]
    if film.get("record"):
        out.append(f"- [Production log]({site.abs('/films/' + film['slug'] + '/record.md')})")
    if film["prompts"]:
        out.append(f"- [All {len(film['prompts'])} prompts]({site.abs('/films/' + film['slug'] + '/prompts.md')})")
    return "\n".join(out)


def prompt_item(site, p: dict, film: dict | None = None) -> str:
    """One prompt: its id, what it made, the model, and the text with a Copy button."""
    thumb = ""
    if p.get("image"):
        thumb = f'<a class="pThumb" href="{site.url(p["image"]["src"])}">{img(site, p["image"], sizes="220px")}</a>'
    meta_bits = [p.get("model", "")]
    for key in ("aspect", "duration", "quality"):
        if p.get(key):
            meta_bits.append(str(p[key]))
    if p.get("in_cut"):
        meta_bits.append("in the film")
    meta = " · ".join(b for b in meta_bits if b)
    note = f'<p class="pNote">{md_html(site, p["note"]).html[3:-4]}</p>' if p.get("note") else ""
    refs = ""
    if p.get("refs"):
        refs = '<p class="pRefs"><span class="label">References passed</span> ' + ", ".join(e(r) for r in p["refs"]) + "</p>"
    title = p.get("title") or p["id"]
    return (
        f'<article class="pItem" id="{e(p["id"], quote=True)}">{thumb}<div class="pBody">'
        f'<header><h3><a href="#{e(p["id"], quote=True)}">{e(title)}</a></h3><p class="label">{e(meta)}</p></header>'
        + note + copyblock(p["prompt"], name=title) + refs + "</div></article>"
    )


def film_prompts_page(site, film: dict) -> None:
    groups: dict[str, list[dict]] = {}
    for p in film["prompts"]:
        groups.setdefault(p["kind"], []).append(p)
    sections, md = [], [f"# {film['title']}: prompts", "", f"The prompts kept from {film['title']}, as they ran.", ""]
    jump = []
    for kind in PROMPT_KIND_ORDER + sorted(k for k in groups if k not in PROMPT_KIND_ORDER):
        if kind not in groups:
            continue
        name = PROMPT_KIND_LABEL.get(kind, kind.title())
        jump.append(f'<a href="#k-{kind}">{e(name)} <span>{len(groups[kind])}</span></a>')
        sections.append(
            f'<section class="pGroup" id="k-{kind}"><h2>{e(name)} <span class="count">{len(groups[kind])}</span></h2>'
            + "".join(prompt_item(site, p, film) for p in groups[kind])
            + "</section>"
        )
        md += [f"## {name}", ""]
        for p in groups[kind]:
            head = f"### {p.get('title') or p['id']}"
            bits = [b for b in (p.get("model"), p.get("aspect"), p.get("duration")) if b]
            md += [head, "", f"`{p['id']}`" + (" · " + " · ".join(str(b) for b in bits) if bits else ""), ""]
            if p.get("note"):
                md += [subst(site, p["note"]), ""]
            md += ["```prompt", p["prompt"], "```", ""]
    body = f"""
<header class="pageHead filmHead">
{label('SI-01 // ' + film['title'])}
<h1>Prompts</h1>
<p class="lede">The prompts kept from {e(film['title'])}, as they ran. Copy one, change the scene, keep her.</p>
</header>
{film_tabs(site, film, 'prompts')}
<nav class="jump" aria-label="Kinds">{''.join(jump)}</nav>
{''.join(sections)}
"""
    site.page(f"/films/{film['slug']}/prompts/", title=f"{film['title']}: prompts",
              description=f"The prompts kept from {film['title']}, as they ran.", body=body, md="\n".join(md),
              section="films", kind="prompts")


def film_record_page(site, film: dict) -> None:
    rec = film["record"]
    doc = md_html(site, strip_first_h1(rec["body"]))
    title = rec["meta"].get("title", f"{film['title']}: production log")
    summary = rec["meta"].get("summary", f"How {film['title']} was made.")
    body = f"""
<header class="pageHead filmHead">
{label('SI-01 // ' + film['title'])}
<h1>Production log</h1>
<p class="lede">{e(summary)}</p>
</header>
{film_tabs(site, film, 'record')}
<div class="article">
{toc_html(doc)}
<div class="prose">{doc.html}</div>
</div>
"""
    md = f"# {title}\n\n{summary}\n\n" + subst(site, strip_first_h1(rec["body"]))
    site.page(f"/films/{film['slug']}/record/", title=title, description=summary, body=body, md=md,
              section="films", kind="record")


# ----------------------------------------------------- markdown-led pages

def article_page(site, *, path: str, tag: str, page: dict, section_key: str, kind: str = "page",
                 before: str = "", after: str = "", scripts: tuple[str, ...] = (), pager: str = "",
                 actions: str = "") -> None:
    meta = page["meta"]
    raw = strip_first_h1(page["body"])
    doc = md_html(site, raw)
    title = meta.get("title", "")
    summary = meta.get("summary", "")
    body = f"""
{page_head(tag, title, lede=e(summary), actions=actions)}
{before}
<div class="article">
{toc_html(doc)}
<div class="prose">{doc.html}</div>
</div>
{after}
{pager}
"""
    md = f"# {title}\n\n{summary}\n\n" + subst(site, raw)
    site.page(path, title=title, description=summary, body=body, md=md, section=section_key, kind=kind, scripts=scripts)


def manual(site) -> None:
    docs = site.cat["manual"]
    s = site.cat["site"]
    body = f"""
{page_head('SI-01 // Manual', s['manual_title'], lede=e(s['manual_lede']))}
{manual_list(site)}
"""
    md = [f"# {s['manual_title']}", "", s["manual_lede"], ""]
    for d in docs:
        md.append(f"- [{d['meta'].get('title', d['slug'])}]({site.abs('/manual/' + d['slug'] + '.md')}): {d['meta'].get('summary', '')}")
    site.page("/manual/", title="Manual", description=s["manual_lede"], body=body, md="\n".join(md), section="manual")
    for k, d in enumerate(docs):
        prev = docs[k - 1] if k > 0 else None
        nxt = docs[k + 1] if k + 1 < len(docs) else None
        left = (f'<a class="pagerPrev" href="{site.url("/manual/" + prev["slug"] + "/")}"><span class="label">Previous</span>{e(prev["meta"].get("title", ""))}</a>'
                if prev else "<span></span>")
        right = (f'<a class="pagerNext" href="{site.url("/manual/" + nxt["slug"] + "/")}"><span class="label">Next</span>{e(nxt["meta"].get("title", ""))}</a>'
                 if nxt else "<span></span>")
        article_page(site, path=f"/manual/{d['slug']}/", tag=f"SI-01 // Manual {k + 1:02d}", page=d,
                     section_key="manual", kind="manual",
                     pager=f'<nav class="pager" aria-label="More of the manual">{left}{right}</nav>')


def universe(site) -> None:
    ch = site.cat["character"]
    films = {f["slug"]: f for f in site.cat["films"]}
    rows = []
    for t in ch.get("timeline", []):
        link = ""
        if t.get("film") in films:
            link = f'<a class="tlFilm" href="{site.url("/films/" + t["film"] + "/")}">{e(films[t["film"]]["title"])}</a>'
        rows.append(
            f'<li><span class="tlWhen">{e(t["when"])}</span><div><h3>{e(t["title"])}</h3>'
            f'<p>{md_html(site, t["text"]).html[3:-4]}</p>{link}</div></li>'
        )
    timeline = f'<ol class="timeline">{"".join(rows)}</ol>' if rows else ""
    article_page(site, path="/universe/", tag="SI-01 // Universe", page=site.cat["pages"]["universe"],
                 section_key="universe", before=timeline)


def make(site) -> None:
    builder = (
        '<section class="builder" id="builder" data-builder aria-label="Prompt builder">'
        '<noscript><p>The builder needs JavaScript. The same text is on the '
        f'<a href="{site.url("/character/")}#id">character page</a>, ready to copy.</p></noscript>'
        "</section>"
    )
    # The two ways in, on the first screen: a whole film with the kit, or one prompt with the builder below.
    actions = (button(site, "#a-whole-film", "Make a whole film", "solid") + " "
               + button(site, "#builder", "Build one prompt"))
    article_page(site, path="/make/", tag="SI-01 // Make", page=site.cat["pages"]["make"], section_key="make",
                 before=builder, scripts=("builder.js", "builder-ui.js"), actions=actions)


def kit(site) -> None:
    tools = site.cat["mcp"]["tools"]
    rows = "".join(
        f"<tr><td data-label=\"Tool\"><code>{e(t['name'])}</code></td><td data-label=\"What it does\">{e(t['summary'])}</td>"
        f"<td data-label=\"Arguments\">{e(', '.join(t.get('args', [])) or 'none')}</td></tr>"
        for t in tools
    )
    tools_table = (
        '<div class="tablewrap"><table><thead><tr><th>Tool</th><th>What it does</th><th>Arguments</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )
    endpoints = site.cat["site"]["endpoints"]
    ep_rows = "".join(
        f'<tr><td data-label="Address"><a href="{site.url(ep["path"])}"><code>{e(ep["path"])}</code></a></td><td data-label="What">{e(subst(site, ep["what"]))}</td></tr>'
        for ep in endpoints if "{" not in ep["path"]
    ) + "".join(
        f'<tr><td data-label="Address"><code>{e(ep["path"])}</code></td><td data-label="What">{e(subst(site, ep["what"]))}</td></tr>'
        for ep in endpoints if "{" in ep["path"]
    )
    ep_table = (
        '<div class="tablewrap"><table><thead><tr><th>Address</th><th>What</th></tr></thead>'
        f"<tbody>{ep_rows}</tbody></table></div>"
    )
    before = (
        '<section class="section" id="install"><div class="sectionHead">' + label("Install")
        + "<h2>Pick where you work</h2></div>" + install_tabs(site, "kit-install") + "</section>"
    )
    after = (
        section("The MCP server's tools", tools_table, tag="For your agent", ident="mcp",
                lede=e(subst(site, site.cat["site"]["mcp_lede"])))
        + section("Files and JSON", ep_table, tag="For your agent", ident="api",
                  lede="Every page has a Markdown twin: add .md to its address without the trailing slash "
                       "(the home page's is /index.md).")
    )
    page = site.cat["pages"]["kit"]
    meta = page["meta"]
    raw = strip_first_h1(page["body"])
    doc = md_html(site, raw)
    body = f"""
{page_head('SI-01 // Kit', meta.get('title', 'The kit'), lede=e(meta.get('summary', '')))}
{before}
<div class="article"><div class="prose">{doc.html}</div></div>
{after}
"""
    md = [f"# {meta.get('title', 'The kit')}", "", meta.get("summary", ""), "", "## Install", ""]
    for item in site.cat["site"]["install"]:
        md += [f"### {item['name']}", ""]
        for k, step in enumerate(item["steps"], 1):
            md.append(f"{k}. {subst(site, step.get('text', '')).strip()}")
            if step.get("code"):
                md += ["", "   ```", *("   " + line for line in subst(site, step["code"]).splitlines()), "   ```", ""]
        md.append("")
    md += [subst(site, raw), "", "## The MCP server's tools", ""]
    md += [f"- `{t['name']}`: {t['summary']} Arguments: {', '.join(t.get('args', [])) or 'none'}." for t in tools]
    md += ["", "## Files and JSON", ""]
    md += [f"- `{ep['path']}`: {subst(site, ep['what'])}" for ep in endpoints]
    site.page("/kit/", title=meta.get("title", "The kit"), description=meta.get("summary", ""), body=body,
              md="\n".join(md), section="kit")


def using(site) -> None:
    article_page(site, path="/using/", tag="SI-01 // Clearance", page=site.cat["pages"]["using"], section_key="use")


# ------------------------------------------------------------------ tools
#
# The tools page is written from catalog/tools.json (every tool: routes, limits, what we measured, what we ran)
# and catalog/routes.json (per stage, the tools ranked for her on each way in). The kit's router reads the same
# two files, so the page and the kit cannot rank differently.

# The ways in, in the order the page shows them: the one with least to set up first.
WAYS = ("app", "one-key", "comfy-key", "own-comfyui")
WAY_TAB = {"app": "Free apps", "one-key": "One key", "comfy-key": "Comfy key", "own-comfyui": "Own ComfyUI"}
WAY_TELL = {
    "app": "`si01.py have --apps chatgpt,dreamina,suno`, naming the apps you use",
    "one-key": "`si01.py key set FAL_KEY`, or the key your service names, then `si01.py have`",
    "comfy-key": "`si01.py key set COMFY_API_KEY`, then `si01.py have`",
    "own-comfyui": "`si01.py key set COMFY_API_KEY`, then `si01.py have --comfyui ADDRESS`",
}
WAY_HOME = {"comfy-key": "Comfy Router", "own-comfyui": "your ComfyUI"}  # left unsaid in the table at a glance
# The stages in the order a person looks them up, each with its anchor on the page.
TOOL_STAGES = (("still", "stills"), ("sheet", "sheets"), ("edit", "repairs"), ("take", "moving-shots"),
               ("sung", "sung-shots"), ("talk", "talking-shots"), ("voice", "voice"), ("sfx", "sound-effects"),
               ("song", "song"), ("map", "song-map"), ("watch", "watching-takes"))
STAGE_TAG = {"still": "Pictures", "sheet": "Pictures", "edit": "Pictures", "take": "Moving pictures",
             "sung": "Moving pictures", "talk": "Moving pictures", "voice": "Sound", "sfx": "Sound", "song": "Sound",
             "map": "Sound", "watch": "Checks"}
TOOL_KIND_TITLE = {"image": "Pictures", "video": "Moving pictures", "lipsync": "Lip sync", "song": "Songs",
                   "voice": "Voices", "sfx": "Sound effects", "map": "Song maps and stems", "watch": "Watching takes"}
MEASURED_ON = {"SI-01": "On her", "our films": "In our films", "our tests": "In our tests",
               "our other films": "In our other films"}
LIMITS = (("references", "References"), ("sizes", "Sizes"), ("resolutions", "Resolutions"), ("durations", "Lengths"),
          ("audio_input", "Sound in"), ("lip_sync", "Lip sync"), ("editing", "Editing"), ("text", "Text in the picture"))
ROUTE_SHORT = {"comfyui": "your ComfyUI", "gemini": "Gemini API", "byteplus": "BytePlus", "local": "this computer"}
STATUS_WORD = {"ruled out": "Ruled out", "shut": "Shut"}
# A clause about paying is left off the page: the site never talks money.
MONEY = re.compile(r"\b(credits?|bill(s|ed|ing)?|charged?|prices?|costs?|paid|prepaid|invoices?|subscriptions?|"
                   r"balance|free)\b", re.I)

# Choosing a way in on one stage chooses it on every stage, and the page remembers it in this browser.
TOOLS_SCRIPT = """<script>
document.addEventListener("DOMContentLoaded", function () {
  var KEY = "si01-way", busy = false;
  function tabsFor(way) {
    return document.querySelectorAll('[role="tab"][data-way="' + way + '"]');
  }
  function choose(way, from) {
    busy = true;
    var top = from ? from.getBoundingClientRect().top : 0;
    Array.prototype.forEach.call(tabsFor(way), function (tab) {
      if (tab !== from && tab.getAttribute("aria-selected") !== "true") tab.click();
    });
    if (from) window.scrollBy(0, from.getBoundingClientRect().top - top);
    busy = false;
  }
  document.addEventListener("click", function (event) {
    var tab = event.target.closest && event.target.closest('[role="tab"][data-way]');
    if (!tab || busy) return;
    choose(tab.getAttribute("data-way"), tab);
    try { localStorage.setItem(KEY, tab.getAttribute("data-way")); } catch (err) {}
  });
  var saved = null;
  try { saved = localStorage.getItem(KEY); } catch (err) {}
  if (saved && /^[a-z-]+$/.test(saved) && tabsFor(saved).length) {
    choose(saved, null);
    var target = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (target) target.scrollIntoView();
  }
});
</script>"""

_REGISTRY: dict = {}


def registry() -> dict:
    """catalog/tools.json and catalog/routes.json, read once and checked against each other. A ranking that names a
    tool or a route the registry does not hold stops the build, so the page never points at nothing.

    doc      tools.json: kinds, routes, apps, connectors, tools
    ranking  routes.json: paths, path_order, stages
    by_id    the tools by id
    stages   the stages in the page's order; ways: the ways in, in the page's order
    ran      every (tool, route) pair we have run ourselves, by either file"""
    if _REGISTRY:
        return _REGISTRY
    folder = Path(__file__).resolve().parent.parent / "catalog"
    doc = json.loads((folder / "tools.json").read_text(encoding="utf-8"))
    ranking = json.loads((folder / "routes.json").read_text(encoding="utf-8"))
    by_id = {t["id"]: t for t in doc["tools"]}
    order = list(ranking.get("path_order") or WAYS)
    wrong = []
    ran = {(t["id"], r) for t in doc["tools"] for r in t.get("tested") or []}
    for t in doc["tools"]:
        routes = set(t.get("routes", {})) | {r for mode in (t.get("modes") or {}).values() for r in mode}
        wrong += [f"{t['id']} names the route {r!r}" for r in sorted(routes) if r not in doc["routes"]]
    for stage, info in ranking["stages"].items():
        for way in order:
            for entry in info.get(way, []):
                if entry.get("tool") not in by_id:
                    wrong.append(f"{stage} on {way} names the tool {entry.get('tool')!r}")
                elif entry.get("route") not in doc["routes"]:
                    wrong.append(f"{stage} on {way} names the route {entry.get('route')!r}")
                elif entry.get("tested"):
                    ran.add((entry["tool"], entry["route"]))
    if wrong:
        raise SystemExit("the tools page: tools.json and routes.json disagree: " + "; ".join(wrong[:6]))
    known = [s for s, _ in TOOL_STAGES]
    stages = [s for s in known if s in ranking["stages"]] + [s for s in ranking["stages"] if s not in known]
    ways = [w for w in WAYS if w in order] + [w for w in order if w not in WAYS]
    _REGISTRY.update(doc=doc, ranking=ranking, by_id=by_id, stages=stages, ways=ways, ran=ran)
    return _REGISTRY


def stage_anchor(stage: str) -> str:
    return dict(TOOL_STAGES).get(stage, "stage-" + stage)


def wbr(text: str) -> str:
    """Escaped text that may break after a slash, so a long model id fits a phone."""
    return e(text).replace("/", "/<wbr>")


def num(x) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


def no_money(text: str) -> str:
    """The text without its clauses about paying."""
    kept = []
    for sentence in re.split(r"(?<=\.)\s+", (text or "").strip()):
        clauses = [c for c in re.split(r";\s+", sentence.rstrip(".")) if c.strip() and not MONEY.search(c)]
        if clauses:
            joined = "; ".join(clauses)
            kept.append(joined[0].upper() + joined[1:] + ".")
    return " ".join(kept)


def ranked(entries: list) -> list:
    """Each entry with its rank: 1, 2, 3 for the ranked ones in their order, "also" for a further route."""
    out, n = [], 0
    for entry in entries:
        if entry.get("ranked"):
            n += 1
            out.append((str(n), entry))
        else:
            out.append(("also", entry))
    return out


def route_name(doc: dict, tool: dict, route: str) -> str:
    """Where a route goes, in words: the app, the agent's connector, the service."""
    value = tool.get("routes", {}).get(route, "")
    if route == "app":
        return doc.get("apps", {}).get(value, {}).get("name") or value or "an app"
    if route == "agent":
        conn = doc.get("connectors", {}).get(value.partition(":")[0], {})
        return "your agent" if conn.get("always") else conn.get("name") or "your agent"
    return ROUTE_SHORT.get(route) or doc["routes"].get(route, {}).get("name", route)


def capital(text: str) -> str:
    """A route's name at the start of a line: "your ComfyUI" becomes "Your ComfyUI", "fal" stays "fal"."""
    return text[0].upper() + text[1:] if text.startswith(("your ", "this ", "an ")) else text


def app_name(doc: dict, app_id: str) -> str:
    """An app as a sentence names it: "ChatGPT", "the Gemini app"."""
    name = doc.get("apps", {}).get(app_id, {}).get("name") or app_id or "the app"
    return "the " + name if name.endswith(" app") else name


def word_list(items: list[str]) -> str:
    """Names joined as a sentence would: "a, b and c"."""
    if len(items) < 2:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def connect(doc: dict, tool: dict, route: str) -> tuple[str, str]:
    """How a person reaches this tool on this route, as (HTML, Markdown)."""
    info = doc["routes"].get(route, {})
    value = tool.get("routes", {}).get(route, "")
    if route == "app":
        site_ = doc.get("apps", {}).get(value, {}).get("site", "")
        text = "A paste card for " + app_name(doc, value) + (f" ({site_})" if site_ else "")
        return e(text), text
    if route == "agent":
        conn_id, _, call = value.partition(":")
        conn = doc.get("connectors", {}).get(conn_id, {})
        if conn.get("always") or not call:
            text = "Your agent looks at the contact sheets the kit writes"
            return e(text), text
        name = conn.get("name") or conn_id
        return f"Your agent calls <code>{wbr(call)}</code> on {e(name)}", f"Your agent calls `{call}` on {name}"
    if route == "local":
        install = (tool.get("needs") or {}).get("install", "")
        return (f"On this computer: <code>{wbr(value)}</code>" + (f"<br>{e(install)}" if install else ""),
                f"On this computer: `{value}`" + (f". To install: {install}" if install else ""))
    name = "Your ComfyUI" if route == "comfyui" else info.get("name", route)
    key = info.get("key", "")
    head_html = e(name) + (f", <code>{e(key)}</code>" if key else "")
    head_md = name + (f", `{key}`" if key else "")
    if not value:
        return head_html + "<br>no model id yet", head_md + ": no model id yet"
    return head_html + f"<br><code>{wbr(value)}</code>", head_md + f": `{value}`"


def for_her(entry: dict, tool: dict) -> tuple[str, str]:
    """Why the tool sits where it does on this way in, and the route's caveat, as (HTML, Markdown)."""
    why = entry.get("why", "")
    note = entry.get("note") or (tool.get("unverified") or {}).get(entry.get("route", ""), "")
    words = set(re.findall(r"[\w'./-]+", note.lower()))
    if words and len(words & set(re.findall(r"[\w'./-]+", why.lower()))) >= 0.6 * len(words):
        note = ""  # the line above already says it
    return e(why) + (f"<br><em>{e(note)}</em>" if note else ""), why + (f" Note: {note}" if note else "")


def tools_table(head: list[str], rows: list[list[str]]) -> str:
    """A table in the site's form: every cell carries its column's name for the phone layout."""
    th = "".join(f"<th>{e(h)}</th>" for h in head)
    # An empty cell carries an empty label, so the phone layout shows no name over nothing.
    body = "".join("<tr>" + "".join(f'<td data-label="{e(h, quote=True) if c else ""}">{c}</td>' for h, c in zip(head, row))
                   + "</tr>" for row in rows)
    return f'<div class="tablewrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def tools_ways(site, reg) -> tuple[str, list[str]]:
    doc, ranking = reg["doc"], reg["ranking"]
    lede = ("Four ways to reach the models. None needs a GPU, and they mix: the kit takes the best one you have for "
            "each stage. Routes we ran counts the routes on that way in that we have run ourselves.")
    head = ["Way in", "What you need", "Tell the kit", "Through", "Routes we ran"]
    rows, md = [], ["## Ways in", "", lede, "", "| " + " | ".join(head) + " |", "|---|---|---|---|---|"]
    for way in reg["ways"]:
        path = ranking["paths"].get(way, {})
        pairs = {(x["tool"], x["route"]) for s in reg["stages"] for x in ranking["stages"][s].get(way, [])}
        ran = sum(1 for pair in pairs if pair in reg["ran"])
        names = [doc["routes"][r]["name"] for r in path.get("routes", []) if r in doc["routes"]]
        through = "; ".join(n if k == 0 or not n.startswith(("A ", "Your ")) else n[0].lower() + n[1:]
                            for k, n in enumerate(names))
        tell = WAY_TELL.get(way, "`si01.py have`")
        name = path.get("name") or WAY_TAB.get(way, way)
        rows.append([f"<strong>{e(name)}</strong>", e(path.get("needs", "")), md_html(site, tell).html[3:-4],
                     e(through), f"{ran} of {len(pairs)}"])
        md.append(f"| {name} | {path.get('needs', '')} | {tell} | {through} | {ran} of {len(pairs)} |")
    return section("Ways in", tools_table(head, rows), tag="Pick yours", ident="ways-in", lede=e(lede)), md + [""]


def glance_cell(reg, stage: str, way: str, limit: int = 3) -> tuple[str, str]:
    """The first ranked tools of one stage on one way in, with where they run and a mark when we have not run them."""
    doc, by_id = reg["doc"], reg["by_id"]
    entries = reg["ranking"]["stages"][stage].get(way, [])
    order, where, ran = [], {}, {}
    for entry in entries:
        if not entry.get("ranked"):
            continue
        tid = entry["tool"]
        if tid not in where:
            order.append(tid)
            where[tid], ran[tid] = [], False
        place = route_name(doc, by_id[tid], entry["route"])
        if place not in where[tid]:
            where[tid].append(place)
        ran[tid] = ran[tid] or (tid, entry["route"]) in reg["ran"]
    anchor = stage_anchor(stage)
    if not order:
        if entries:
            return f'<a href="#{anchor}">No ranked tool: see the stage</a>', "No ranked tool: see the stage"
        return "None listed", "None listed"
    parts_html, parts_md = [], []
    for tid in order[:limit]:
        name = by_id[tid]["name"]
        # Where it runs, unless the way in says it already or the tool's own name does ("faster-whisper on this computer").
        places = [p for p in where[tid] if p != WAY_HOME.get(way)
                  and not (p in ("this computer", "your agent") and p in name.lower())]
        shown = (": " + ", ".join(places)) if places else ""
        mark = "" if ran[tid] else ' <span class="label">untested</span>'
        parts_html.append(f'<a href="#tool-{e(tid, quote=True)}">{e(name)}</a>{e(shown)}{mark}')
        parts_md.append(name + shown + ("" if ran[tid] else " (untested)"))
    if len(order) > limit:
        more = len(order) - limit
        parts_html.append(f'<a href="#{anchor}">and {more} more</a>')
        parts_md.append(f"and {more} more")
    return "<br>".join(parts_html), "; ".join(parts_md)


def tools_glance(reg) -> tuple[str, list[str]]:
    lede = ("The first tools for her at each stage, best first, on each way in. Untested marks a tool we have not run "
            "on that way in yet.")
    head = ["Stage"] + [WAY_TAB.get(w, w) for w in reg["ways"]]
    rows, md = [], ["## At a glance", "", lede, "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for stage in reg["stages"]:
        info = reg["ranking"]["stages"][stage]
        cells = [glance_cell(reg, stage, way) for way in reg["ways"]]
        rows.append([f'<a href="#{stage_anchor(stage)}"><strong>{e(info.get("name", stage))}</strong></a>']
                    + [c[0] for c in cells])
        md.append(f"| {info.get('name', stage)} | " + " | ".join(c[1] for c in cells) + " |")
    return section("At a glance", tools_table(head, rows), tag="Best first", ident="at-a-glance", lede=e(lede)), md + [""]


def tools_stage(reg, stage: str, number: int) -> tuple[str, list[str]]:
    """One stage: a tab for each way in with its tools ranked for her, then what to know."""
    doc, by_id = reg["doc"], reg["by_id"]
    info = reg["ranking"]["stages"][stage]
    anchor = stage_anchor(stage)
    name = info.get("name", stage)
    md = [f"## {name}", "", info.get("about", ""), ""]
    tabs, panels = [], []
    for k, way in enumerate(reg["ways"]):
        on = k == 0
        tab_id, panel_id = f"{anchor}-tab-{way}", f"{anchor}-panel-{way}"
        focus = "" if on else ' tabindex="-1"'
        tabs.append(f'<button role="tab" type="button" id="{tab_id}" aria-controls="{panel_id}" '
                    f'aria-selected="{"true" if on else "false"}"{focus} data-way="{way}">{e(WAY_TAB.get(way, way))}</button>')
        entries = info.get(way, [])
        md += [f"### {name}: {WAY_TAB.get(way, way)}", ""]
        if not entries:
            body = '<p class="after">No tool is listed on this way in for this stage.</p>'
            md += ["No tool is listed on this way in for this stage.", ""]
        else:
            rows = []
            for rank, entry in ranked(entries):
                tool = by_id[entry["tool"]]
                how = connect(doc, tool, entry["route"])
                her = for_her(entry, tool)
                ran = (tool["id"], entry["route"]) in reg["ran"]
                rows.append([rank, f'<a href="#tool-{e(tool["id"], quote=True)}">{e(tool["name"])}</a>',
                             how[0], her[0], "yes" if ran else "not yet"])
                lead = f"{rank}." if rank != "also" else "- Also:"
                md.append(f"{lead} **{tool['name']}**. {how[1]}. {her[1]} Run by us: {'yes' if ran else 'not yet'}.")
            body = tools_table(["Rank", "Tool", "How to connect", "For her", "Run by us"], rows)
            md.append("")
        hidden = "" if on else " hidden"
        panels.append(f'<div role="tabpanel" id="{panel_id}" aria-labelledby="{tab_id}"{hidden}>{body}</div>')
    tabs_html = (f'<div class="tabs" data-tabs><div class="tablist" role="tablist" '
                 f'aria-label="{e("Ways in for " + name.lower(), quote=True)}">{"".join(tabs)}</div>{"".join(panels)}</div>')
    notes = info.get("notes") or []
    notes_html = ""
    if notes:
        notes_html = ('<h3 class="subhead">What to know</h3><ul class="plain">'
                      + "".join(f"<li>{e(n)}</li>" for n in notes) + "</ul>")
        md += [f"### {name}: what to know", ""] + [f"- {n}" for n in notes] + [""]
    html_ = section(name, tabs_html + notes_html, tag=f"{STAGE_TAG.get(stage, 'Stage')} {number:02d}", ident=anchor,
                    lede=e(info.get("about", "")))
    return html_, md


def tools_services(site, reg) -> tuple[str, list[str]]:
    """Where each way in goes: the services that take a key, the apps the kit writes cards for, the agent's tools."""
    doc, ranking = reg["doc"], reg["ranking"]
    lede = ("Where each way in goes, the key each service reads, and what to know before you connect. "
            "`si01.py key set NAME` puts a key in your computer's own key store.")
    md = ["## Services and keys", "", lede, ""]

    def tools_on(match) -> list[dict]:
        return [t for t in doc["tools"] if match(t)]

    def links(on: list[dict]) -> str:
        return "<br>".join(f'<a href="#tool-{e(t["id"], quote=True)}">{e(t["name"])}</a>' for t in on)

    ways_of: dict[str, list[str]] = {}
    for way in reg["ways"]:
        for r in ranking["paths"].get(way, {}).get("routes", []):
            ways_of.setdefault(r, []).append(WAY_TAB.get(way, way))
    head = ["Service", "Key", "Way in", "What to know", "Docs"]
    rows = []
    md += ["### Services that take a key", "", "| " + " | ".join(head) + " |", "|---|---|---|---|---|"]
    for route, info in doc["routes"].items():
        if not info.get("key"):
            continue
        know = " ".join(x for x in [no_money(" ".join(info.get("notes", []))),
                                     (f"Needs {info['needs']}." if info.get("needs") else "")] if x)
        docs = next((s for s in info.get("sources", []) if s.startswith("https://")), "")
        host = re.sub(r"^https://(www\.)?", "", docs).split("/")[0]
        rows.append([f"<strong>{e(info['name'])}</strong>", f"<code>{e(info['key'])}</code>",
                     e(", ".join(ways_of.get(route, []))), e(know),
                     f'<a href="{e(docs, quote=True)}" rel="noopener">{e(host)}</a>' if docs else ""])
        md.append(f"| {info['name']} | `{info['key']}` | {', '.join(ways_of.get(route, []))} | {know} | {docs} |")
    services_html = tools_table(head, rows)

    head2 = ["App", "Where", "Free tier", "Tools on it"]
    rows2 = []
    md += ["", "### Apps the kit writes paste cards for", "", "| " + " | ".join(head2) + " |", "|---|---|---|---|"]
    for app_id, app in doc.get("apps", {}).items():
        on = tools_on(lambda t, a=app_id: t.get("routes", {}).get("app") == a)
        rows2.append([f"<strong>{e(app.get('name', app_id))}</strong>", e(app.get("site", "")), e(app.get("free", "")),
                      links(on)])
        md.append(f"| {app.get('name', app_id)} | {app.get('site', '')} | {app.get('free', '')} | "
                  + "; ".join(t["name"] for t in on) + " |")
    head3 = ["Tool", "Where", "What it makes", "What to know"]
    rows3 = []
    md += ["", "### Tools your agent calls", "", "| " + " | ".join(head3) + " |", "|---|---|---|---|"]
    for conn_id, conn in doc.get("connectors", {}).items():
        on = tools_on(lambda t, c=conn_id: (t.get("routes", {}).get("agent") or "").partition(":")[0] == c)
        if conn.get("address"):
            where = conn["address"]
        elif conn.get("always"):
            where = "your agent"
        else:
            where = "built into " + conn.get("name", conn_id)
        know = no_money(conn.get("sign_in", ""))
        rows3.append([f"<strong>{e(conn.get('name', conn_id))}</strong>", wbr(where), links(on), e(know)])
        md.append(f"| {conn.get('name', conn_id)} | {where} | {'; '.join(t['name'] for t in on)} | {know} |")
    body = (services_html
            + f'<h3 class="subhead">Apps the kit writes paste cards for</h3><div class="more">{tools_table(head2, rows2)}</div>'
            + f'<h3 class="subhead">Tools your agent calls</h3><div class="more">{tools_table(head3, rows3)}</div>')
    return (section("Services and keys", body, tag="Connect", ident="services", lede=md_html(site, lede).html[3:-4]),
            md + [""])


def tool_sources(site, tool: dict, films: dict, manual: dict) -> tuple[str, str]:
    """A tool's sources: the pages we read, the kit's own manual pages and logs. Our private notes are not named."""
    items_html, items_md, private = [], [], False
    for src in tool.get("sources", []):
        if src.startswith("our note"):
            private = True
            continue
        if src.startswith(("http://", "https://")):
            url, _, rest = src.partition(" ")
            text = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
            items_html.append(f'<a href="{e(url, quote=True)}" rel="noopener">{wbr(text)}</a>' + (f" {e(rest)}" if rest else ""))
            items_md.append(url + (f" {rest}" if rest else ""))
            continue
        m = re.match(r"the kit's manual page ([\w-]+)", src)
        if m and m.group(1) in manual:
            title = manual[m.group(1)]["meta"].get("title", m.group(1))
            items_html.append(f'<a href="{site.url("/manual/" + m.group(1) + "/")}">the manual: {e(title)}</a>')
            items_md.append(f"[the manual: {title}]({site.abs('/manual/' + m.group(1) + '.md')})")
            continue
        m = re.match(r"the record of ([\w-]+)", src)
        if m and m.group(1) in films and films[m.group(1)].get("record"):
            title = films[m.group(1)]["title"]
            items_html.append(f'<a href="{site.url("/films/" + m.group(1) + "/record/")}">the production log of {e(title)}</a>')
            items_md.append(f"[the production log of {title}]({site.abs('/films/' + m.group(1) + '/record.md')})")
            continue
        items_html.append(e(src))
        items_md.append(src)
    if private:
        items_html.append("our own production notes")
        items_md.append("our own production notes")
    return ", ".join(items_html), ", ".join(items_md)


def tool_entry(site, reg, tool: dict, places: list) -> tuple[str, list[str]]:
    """One tool: what it is, its limits, what we measured, every route to it, where it ranks, its sources."""
    doc = reg["doc"]
    stages = reg["ranking"]["stages"]
    films = {f["slug"]: f for f in site.cat["films"]}
    manual = {d["slug"]: d for d in site.cat["manual"]}
    tid = "tool-" + tool["id"]
    status = STATUS_WORD.get(tool.get("status", ""), "")
    names = [stages[s]["name"] for s in tool.get("stages", []) if s in stages]
    names = [n if k == 0 else n[0].lower() + n[1:] for k, n in enumerate(names)]
    meta = " · ".join(b for b in (tool.get("maker", ""), ", ".join(names), status) if b)
    line = ". ".join(b for b in (tool.get("maker", ""), ("For " + word_list([n[0].lower() + n[1:] for n in names]))
                                 if names else "", status) if b)
    md = [f"#### {tool['name']}", "", line + ".", ""]
    parts = []
    if tool.get("why_not"):
        parts.append(f'<p class="pNote"><strong>{e(status or "Not used")}.</strong> {e(tool["why_not"])}</p>')
        md += [f"**{status or 'Not used'}.** {tool['why_not']}", ""]

    limits = []
    lim = tool.get("limits") or {}
    for key, name in LIMITS:
        if key == "references":
            n, note = lim.get("references"), lim.get("references_note", "")
            if n is None and not note:
                continue
            text = note if note and (n is None or note.startswith(str(n))) else (f"{n}. {note}" if note else f"{n}.")
        elif key == "durations":
            if not lim.get("durations"):
                continue
            ds = [num(x) for x in lim["durations"]]
            text = (f"{', '.join(ds[:-1])} or {ds[-1]} s." if lim.get("durations_listed") or len(ds) > 2 else
                    f"{ds[0]} to {ds[-1]} s.")
        elif key == "resolutions":
            if not lim.get("resolutions"):
                continue
            text = ", ".join(lim["resolutions"]) + "."
        else:
            if not lim.get(key):
                continue
            text = lim[key]
        limits.append((name, text))
    limits += [("", x) for x in lim.get("other") or []]
    if limits:
        parts.append('<p class="label after">Limits</p><ul class="plain">' + "".join(
            f"<li>{f'<strong>{e(n)}.</strong> ' if n else ''}{e(t)}</li>" for n, t in limits) + "</ul>")
        md += ["Limits:", ""] + [f"- {n + ': ' if n else ''}{t}" for n, t in limits] + [""]

    groups: dict[str, list] = {}
    for m in tool.get("measured") or []:
        groups.setdefault(m.get("on", ""), []).append(m)
    for on in list(MEASURED_ON) + [o for o in groups if o not in MEASURED_ON]:
        if on not in groups:
            continue
        label_text = MEASURED_ON.get(on, f"In {on}")
        items_html, items_md = [], []
        for m in groups[on]:
            src_html = src_md = ""
            note = m.get("note", "")
            if note.startswith("manual/") and note[7:] in manual:
                title = manual[note[7:]]["meta"].get("title", note[7:])
                src_html = f' (<a href="{site.url("/manual/" + note[7:] + "/")}">{e(title)}</a>)'
                src_md = f" ([{title}]({site.abs('/manual/' + note[7:] + '.md')}))"
            elif note.startswith("films/") and note[6:] in films:
                title = films[note[6:]]["title"]
                src_html = f' (<a href="{site.url("/films/" + note[6:] + "/")}">{e(title)}</a>)'
                src_md = f" ([{title}]({site.abs('/films/' + note[6:] + '.md')}))"
            items_html.append(f"<li>{e(m['text'])}{src_html}</li>")
            items_md.append(f"- {m['text']}{src_md}")
        parts.append(f'<p class="label after">{e(label_text)}</p><ul class="plain">{"".join(items_html)}</ul>')
        md += [f"{label_text}:", ""] + items_md + [""]
    if not groups:
        parts.append('<p class="pNote after">We have not measured it, on her or in our other films.</p>')
        md += ["We have not measured it, on her or in our other films.", ""]

    rows = []
    md += ["Routes:", ""]
    for route, value in tool.get("routes", {}).items():
        ran = (tool["id"], route) in reg["ran"]
        note = (tool.get("unverified") or {}).get(route, "")
        where = capital(route_name(doc, tool, route))
        if route == "app":
            site_ = doc.get("apps", {}).get(value, {}).get("site", "")
            what_html = what_md = "a paste card" + (f" ({site_})" if site_ else "")
            what_html = e(what_html)
        elif route == "agent":
            conn_id, _, call = value.partition(":")
            if doc.get("connectors", {}).get(conn_id, {}).get("always") or not call:
                what_html = what_md = "the contact sheets the kit writes"
            else:
                what_html, what_md = f"<code>{wbr(call)}</code>", f"`{call}`"
        else:
            what_html, what_md = f"<code>{wbr(value)}</code>", f"`{value}`"
        rows.append([e(where), what_html, "yes" if ran else "not yet", e(note)])
        md.append(f"- {where}: {what_md}. Run by us: {'yes' if ran else 'not yet'}." + (f" {note}" if note else ""))
    if rows:
        parts.append('<p class="label after">Routes</p>'
                     + tools_table(["Route", "Model, node or tool", "Run by us", "Note"], rows))
    md.append("")

    modes = []
    for mode, by_route in (tool.get("modes") or {}).items():
        for route, value in by_route.items():
            modes.append((mode, route_name(doc, tool, route), value))
    if modes:
        parts.append('<p class="pRefs"><span class="label">Modes</span> ' + "; ".join(
            f"{e(mode)} on {e(where)}: <code>{wbr(value)}</code>" for mode, where, value in modes) + "</p>")
        md += ["Modes: " + "; ".join(f"{mode} on {where}: `{value}`" for mode, where, value in modes) + ".", ""]

    if places:
        by_stage: dict[str, list] = {}
        for stage, way, rank in places:
            by_stage.setdefault(stage, []).append(f"{WAY_TAB.get(way, way)} {rank}" if rank != "also"
                                                  else f"{WAY_TAB.get(way, way)} (also)")
        parts.append('<p class="pRefs"><span class="label">Ranked for</span> ' + "; ".join(
            f'<a href="#{stage_anchor(s)}">{e(stages[s]["name"])}</a>: {e(", ".join(r))}' for s, r in by_stage.items()) + "</p>")
        md += ["Ranked for: " + "; ".join(f"{stages[s]['name']}: {', '.join(r)}" for s, r in by_stage.items()) + ".", ""]
    else:
        parts.append('<p class="pRefs"><span class="label">Ranked for</span> no stage</p>')
        md += ["Ranked for: no stage.", ""]
    if (tool.get("automation") or {}).get("note"):
        parts.append(f'<p class="pRefs"><span class="label">Automation</span> {e(tool["automation"]["note"])}</p>')
        md += [f"Automation: {tool['automation']['note']}", ""]
    src_html, src_md = tool_sources(site, tool, films, manual)
    if src_html:
        parts.append(f'<p class="pRefs"><span class="label">Sources</span> {src_html}</p>')
        md += [f"Sources: {src_md}", ""]
    html_ = (f'<article class="pItem" id="{e(tid, quote=True)}"><div class="pBody"><header><h3>'
             f'<a href="#{e(tid, quote=True)}">{e(tool["name"])}</a></h3><p class="label">{e(meta)}</p></header>'
             + "".join(parts) + "</div></article>")
    return html_, md


def tools(site) -> None:
    reg = registry()
    doc, ranking = reg["doc"], reg["ranking"]
    page = site.cat["pages"].get("tools") or {"meta": {}, "body": ""}
    meta = page["meta"]
    title = meta.get("title", "The tools")
    summary = meta.get("summary", "")
    raw = strip_first_h1(page["body"])
    intro = md_html(site, raw)

    # Where each tool ranks, for its own entry.
    places: dict[str, list] = {}
    for stage in reg["stages"]:
        for way in reg["ways"]:
            seen = set()
            for rank, entry in ranked(ranking["stages"][stage].get(way, [])):
                if entry["tool"] in seen:
                    continue
                seen.add(entry["tool"])
                places.setdefault(entry["tool"], []).append((stage, way, rank))

    md = [f"# {title}", "", summary, "", subst(site, raw).rstrip(), ""]
    ways_html, ways_md = tools_ways(site, reg)
    glance_html, glance_md = tools_glance(reg)
    md += ways_md + glance_md
    stage_html = []
    for number, stage in enumerate(reg["stages"], 1):
        h, m = tools_stage(reg, stage, number)
        stage_html.append(h)
        md += m
    services_html, services_md = tools_services(site, reg)
    md += services_md

    kinds = list(doc.get("kinds", {})) + sorted({t["kind"] for t in doc["tools"]} - set(doc.get("kinds", {})))
    kind_html = []
    md += ["## Every tool", "", "Each tool's limits, what we measured on her and in our other films, every route to it "
           "and where it ranks.", ""]
    for kind in kinds:
        members = [t for t in doc["tools"] if t.get("kind") == kind]
        if not members:
            continue
        name = TOOL_KIND_TITLE.get(kind, kind.title())
        md += [f"### {name}", "", doc.get("kinds", {}).get(kind, ""), ""]
        items = []
        for t in members:
            h, m = tool_entry(site, reg, t, places.get(t["id"], []))
            items.append(h)
            md += m
        kind_html.append(section(name, "".join(items), tag="Every tool", ident=f"kind-{kind}",
                                 lede=e(doc.get("kinds", {}).get(kind, ""))))

    # Our ids must not collide with the ids of the intro's headings.
    ours = ({"ways-in", "at-a-glance", "services", "every-tool"} | {stage_anchor(s) for s in reg["stages"]}
            | {f"kind-{k}" for k in kinds} | {"tool-" + t["id"] for t in doc["tools"]})
    clash = ours & {hid for _, hid, _ in intro.toc}
    if clash:
        raise SystemExit(f"the tools page: catalog/pages/tools.md has a heading that takes the id {sorted(clash)[0]!r}")

    jump = "".join(f'<a href="#{stage_anchor(s)}">{e(ranking["stages"][s].get("name", s))}</a>' for s in reg["stages"])
    jump += '<a href="#services">Services and keys</a><a href="#every-tool">Every tool</a>'
    body = f"""
{page_head('SI-01 // Tools', title, lede=e(summary))}
<nav class="jump" aria-label="On this page">{jump}</nav>
<div class="article"><div class="prose">{intro.html}</div></div>
{ways_html}
{glance_html}
{''.join(stage_html)}
{services_html}
<div id="every-tool">{''.join(kind_html)}</div>
{TOOLS_SCRIPT}
"""
    site.page("/tools/", title=title, description=summary, body=body, md="\n".join(md), section="tools", kind="tools")


# ---------------------------------------------------------------- prompts

def all_prompts(site) -> list[dict]:
    out = []
    for film in site.cat["films"]:
        for p in film["prompts"]:
            out.append({**p, "film": film["slug"]})
    for p in site.cat["extra_prompts"]:
        out.append({**p, "film": p.get("film", "")})
    return out


def prompt_href(site, p: dict) -> str:
    if p.get("film"):
        return site.url(f"/films/{p['film']}/prompts/") + "#" + p["id"]
    return site.url("/prompts/character/") + "#" + p["id"]


def prompts_library(site) -> None:
    films = site.cat["films"]
    extra = site.cat["extra_prompts"]
    rows = []
    for f in films:
        if not f["prompts"]:
            continue
        kinds: dict[str, int] = {}
        for p in f["prompts"]:
            kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
        detail = ", ".join(f"{n} {PROMPT_KIND_LABEL.get(k, k).lower()}" for k, n in sorted(kinds.items(), key=lambda kv: -kv[1]))
        rows.append(
            f'<li><a href="{site.url("/films/" + f["slug"] + "/prompts/")}"><span class="mTitle">{e(f["title"])}</span>'
            f'<span class="mSum">{e(detail)}</span><span class="num">{len(f["prompts"])}</span></a></li>'
        )
    if extra:
        rows.append(
            f'<li><a href="{site.url("/prompts/character/")}"><span class="mTitle">Character sheets and looks</span>'
            f'<span class="mSum">the prompts behind her sheets</span><span class="num">{len(extra)}</span></a></li>'
        )
    body = f"""
{page_head('SI-01 // Prompts', 'The prompt library',
           lede=f"{total_prompts(site):,} prompts, kept as they ran: stills, moving shots, character sheets, songs. Search them, copy one, change the scene.")}
<section class="library" data-library aria-label="Search the prompts">
<form class="libraryForm" role="search" onsubmit="return false">
<label class="srOnly" for="lib-q">Search the prompts</label>
<input id="lib-q" type="search" placeholder="Search: rooftop, katana, close-up, chorus…" autocomplete="off" spellcheck="false">
<label class="srOnly" for="lib-film">Film</label><select id="lib-film"><option value="">Every film</option></select>
<label class="srOnly" for="lib-kind">Kind</label><select id="lib-kind"><option value="">Every kind</option></select>
<label class="srOnly" for="lib-model">Model</label><select id="lib-model"><option value="">Every model</option></select>
</form>
<p class="libraryCount label" id="lib-count" aria-live="polite"></p>
<div class="libraryResults" id="lib-results"></div>
<button class="btn btn-ghost" type="button" id="lib-more" hidden>Show more</button>
</section>
<section class="section" id="by-film">
<div class="sectionHead">{label('By film')}<h2>Read a whole film's prompts</h2></div>
<ol class="manualList byFilm">{''.join(rows)}</ol>
</section>
"""
    md = ["# The prompt library", "", f"{total_prompts(site):,} prompts, kept as they ran.", ""]
    for f in films:
        if f["prompts"]:
            md.append(f"- [{f['title']}]({site.abs('/films/' + f['slug'] + '/prompts.md')}): {len(f['prompts'])} prompts")
    if extra:
        md.append(f"- [Character sheets and looks]({site.abs('/prompts/character.md')}): {len(extra)} prompts")
    md += ["", f"All of them as JSON: {site.abs('/api/prompts.json')}"]
    site.page("/prompts/", title="Prompts", description=f"{total_prompts(site):,} prompts from the SI-01 films, kept as they ran.",
              body=body, md="\n".join(md), section="prompts", scripts=("library.js",))

    if extra:
        items = "".join(prompt_item(site, p) for p in extra)
        md2 = ["# Character sheets and looks: prompts", ""]
        for p in extra:
            md2 += [f"## {p.get('title') or p['id']}", "", f"`{p['id']}`" + (f" · {p['model']}" if p.get("model") else ""), ""]
            if p.get("note"):
                md2 += [subst(site, p["note"]), ""]
            md2 += ["```prompt", p["prompt"], "```", ""]
        body2 = f"""
{page_head('SI-01 // Prompts', 'Character sheets and looks', lede='The prompts behind her sheets and outfits.')}
<section class="pGroup">{items}</section>
"""
        site.page("/prompts/character/", title="Character sheet prompts", description="The prompts behind SI-01's sheets and outfits.",
                  body=body2, md="\n".join(md2), section="prompts", kind="prompts")


def builder_data(site) -> dict:
    """builder.json holds only templates. Her words (the ID block, the outfits,
    the looks, the add-on lines) are merged in here from character.json, so
    each is written once and every surface gets the same text."""
    ch = site.cat["character"]
    data = json.loads(json.dumps({k: v for k, v in site.cat["builder"].items()}))
    lines = {x["id"]: x["text"] for x in ch["id_block"]["lines"]}
    for kind in data["kinds"].values():
        for options in (kind.get("choices") or {}).values():
            for option in options:
                option["text"] = re.sub(r"\{line:(\w+)\}", lambda m: lines[m.group(1)], option.get("text", ""))

    def plain(text: str) -> str:
        # The same description for a model that is given no sheet to copy.
        return re.sub(r"\s*\((?:keep her exactly as in her attached character sheet|as in her character sheet)[^)]*\)", "", text)

    refs = {r["id"]: r for r in ch["refs"]}

    def sheet(ref_id: str, uses: dict | None = None) -> dict:
        # use: what the prompt says of the picture (a style may say it in its own words)
        return {"name": refs[ref_id]["title"], "url": refs[ref_id]["download"],
                "use": (uses or {}).get(ref_id) or refs[ref_id]["use"]}

    who = ch["who_blocks"]
    data["who"] = {"full": who["full"], "short": who["short"],
                   "full_plain": plain(who["full"]), "short_plain": plain(who["short"])}
    data["lines"] = lines
    data["looks"] = [
        {"id": x["id"], "name": x["name"], "wardrobe": x["wardrobe"], "wardrobe_short": x["wardrobe_short"],
         **({"sheet": sheet(x["ref"])} if x.get("ref") else {})}
        for x in ch["looks"]
    ]
    data["styles"] = [
        {"id": x["id"], "name": x["name"], "text": x["text"], "motion": x.get("motion", ""),
         "sheets": [sheet(r, x.get("uses")) for r in x.get("refs", [])]}
        for x in ch["styles"]
    ]
    return data


# ---------------------------------------------------------------- machine

def not_found(site) -> None:
    body = f"""
{page_head('SI-01 // 404', 'Nothing here', lede='That page does not exist.')}
<p class="more">{button(site, '/', 'Back to the start', 'solid')}</p>
"""
    doc = shell(site, path="/404.html", title="Not found", description="That page does not exist.", body=body,
                listed=False)
    site.put("404.html", doc)


def build_all(site) -> None:
    home(site)
    character(site)
    films_index(site)
    films = site.cat["films"]
    for k, film in enumerate(films):
        film_page(site, film, films[k - 1] if k > 0 else None, films[k + 1] if k + 1 < len(films) else None)
        if film["prompts"]:
            film_prompts_page(site, film)
        if film.get("record"):
            film_record_page(site, film)
    universe(site)
    make(site)
    manual(site)
    prompts_library(site)
    kit(site)
    tools(site)
    using(site)
    not_found(site)


def public_film(site, film: dict, with_prompts: bool = False) -> dict:
    keep = ["slug", "title", "kind", "released", "runtime", "logline", "credit", "post", "youtube", "style",
            "wardrobe", "wardrobe_note", "design", "look_name", "look_text", "made_with", "numbers"]
    out = {k: film[k] for k in keep if film.get(k) not in (None, "", [])}
    out["url"] = site.abs(f"/films/{film['slug']}/")
    out["markdown"] = site.abs(f"/films/{film['slug']}.md")
    if film.get("poster"):
        out["poster"] = site.abs(film["poster"]["src"])
    if film.get("record"):
        out["record"] = site.abs(f"/films/{film['slug']}/record.md")
    out["prompt_count"] = len(film["prompts"])
    if film["prompts"]:
        out["prompts_markdown"] = site.abs(f"/films/{film['slug']}/prompts.md")
    if with_prompts:
        out["story"] = subst(site, film.get("story", ""))
        out["prompts"] = [public_prompt(site, {**p, "film": film["slug"]}) for p in film["prompts"]]
    return out


def public_prompt(site, p: dict) -> dict:
    out = {k: p[k] for k in ("id", "film", "kind", "model", "title", "prompt", "aspect", "duration", "quality",
                             "refs", "note", "in_cut") if p.get(k) not in (None, "", [])}
    if p.get("image"):
        out["image"] = site.abs(p["image"]["src"])
        if p["image"].get("thumb"):
            out["thumb"] = site.abs(p["image"]["thumb"])
    out["url"] = site.origin + prompt_href(site, p)
    return out


def public_character(site) -> dict:
    c = site.cat["character"]
    out = {
        "name": c["name"], "reading": c["reading"], "summary": c["summary"],
        "card": c["card"],
        "id_block": [{"id": b["id"], "name": b["name"], "use": b.get("use", ""), "text": b["text"]} for b in c["id_block"]["blocks"]],
        "lines": [{"id": x["id"], "name": x["name"], "use": x.get("use", ""), "text": x["text"]} for x in c["id_block"]["lines"]],
        "regulation": [{"title": k["title"], "text": subst(site, k["text"])} for k in c["regulation"]],
        "looks_lede": subst(site, c["looks_lede"]),  # the rule for every outfit, new ones included
        "looks": [{"id": x["id"], "name": x["name"], "summary": subst(site, x["summary"]), "wardrobe": x["wardrobe"],
                   "films": x.get("films", []),
                   **({"sheet": site.abs(x["download"])} if x.get("download") else {})} for x in c["looks"]],
        "styles": [{"id": x["id"], "name": x["name"], "summary": subst(site, x["summary"]), "text": x["text"],
                    "films": x.get("films", [])} for x in c["styles"]],
        "props": [{"title": p["title"], "text": subst(site, p["text"])} for p in c["props"]],
        "who": [subst(site, w) for w in c["who"]],
        "rules": [subst(site, r) for r in c["rules"]],
        "breaks": [{"title": n["title"], "text": subst(site, n["text"])} for n in c["breaks"]],
        "variants": [{"title": v["title"], "text": subst(site, v["text"])} for v in c.get("variants", [])],
        "timeline": c.get("timeline", []),
        "reference_sheets": [{"title": r["title"], "about": r["about"], "url": site.abs(r["download"])} for r in c["refs"]],
        "reference_sheets_zip": site.abs("/kit/si-01-reference-sheets.zip"),
        "use": site.abs("/using.md"),
    }
    return out


def machine_files(site) -> None:
    cat = site.cat
    s = cat["site"]
    films = cat["films"]
    prompts = [public_prompt(site, p) for p in all_prompts(site)]

    site.put_json("api/character.json", public_character(site))
    site.put_json("api/films.json", {"films": [public_film(site, f) for f in films]})
    for f in films:
        site.put_json(f"api/films/{f['slug']}.json", public_film(site, f, with_prompts=True))
    site.put_json("api/prompts.json", {"count": len(prompts), "prompts": prompts})
    site.put_json("api/manual.json", {"manual": [
        {"slug": d["slug"], "title": d["meta"].get("title", ""), "summary": d["meta"].get("summary", ""),
         "markdown": site.abs(f"/manual/{d['slug']}.md"), "url": site.abs(f"/manual/{d['slug']}/")} for d in cat["manual"]]})
    site.put_json("api/builder.json", builder_data(site))
    site.put_json("api/index.json", {
        "name": s["name"], "studio": s["studio"], "description": s["description"],
        "site": site.origin + site.base + "/",
        "endpoints": [{"path": site.abs(ep["path"]) if "{" not in ep["path"] else site.origin + site.base + ep["path"],
                       "what": subst(site, ep["what"])} for ep in s["endpoints"]],
        "counts": {"films": len(films), "prompts": len(prompts), "manual": len(cat["manual"]),
                   "looks": len(cat["character"]["looks"])},
        "prompt_fields": {
            "id": "stable id, film.slug first", "film": "the film's slug, empty for character sheets",
            "kind": " | ".join(PROMPT_KIND_ORDER),
            "model": "the model the prompt ran on", "prompt": "the text, as it ran",
            "image": "the picture it made, when one is kept", "in_cut": "true when the result is in the finished film",
        },
        "use": site.abs("/using.md"),
    })

    # llms.txt: an index for language models, every link a Markdown twin.
    L = [f"# {s['name']}", "", f"> {s['description']}", "", subst(site, s["llms_intro"]), "", "## The character", "",
         f"- [SI-01]({site.abs('/character.md')}): {cat['character']['summary']}",
         f"- [Her universe]({site.abs('/universe.md')}): {cat['pages']['universe']['meta'].get('summary', '')}",
         f"- [Using SI-01]({site.abs('/using.md')}): {cat['pages']['using']['meta'].get('summary', '')}",
         "", "## Make", "",
         f"- [Make something with her]({site.abs('/make.md')}): {cat['pages']['make']['meta'].get('summary', '')}",
         f"- [The kit]({site.abs('/kit.md')}): {cat['pages']['kit']['meta'].get('summary', '')}",
         f"- [The tools]({site.abs('/tools.md')}): {(cat['pages'].get('tools') or {'meta': {}})['meta'].get('summary', '')}",
         "", "## Manual", ""]
    for d in cat["manual"]:
        L.append(f"- [{d['meta'].get('title', d['slug'])}]({site.abs('/manual/' + d['slug'] + '.md')}): {d['meta'].get('summary', '')}")
    L += ["", "## Films", ""]
    for f in films:
        L.append(f"- [{f['title']}]({site.abs('/films/' + f['slug'] + '.md')}): {f.get('logline', '')}")
    records = [f for f in films if f.get("record")]
    if records:
        L += ["", "## Production logs", ""]
        for f in records:
            L.append(f"- [{f['title']}]({site.abs('/films/' + f['slug'] + '/record.md')}): {f['record']['meta'].get('summary', '')}")
    with_prompts = [f for f in films if f["prompts"]]
    if with_prompts:
        L += ["", "## Prompts", ""]
        for f in with_prompts:
            L.append(f"- [{f['title']}: prompts]({site.abs('/films/' + f['slug'] + '/prompts.md')}): {len(f['prompts'])} prompts, as they ran")
    L += ["", "## Data", "",
          f"- [API index]({site.abs('/api/index.json')}): the endpoints and the fields",
          f"- [The character as JSON]({site.abs('/api/character.json')})",
          f"- [All the prompts as JSON]({site.abs('/api/prompts.json')})",
          "", "## Optional", "",
          f"- [Everything in one file]({site.abs('/llms-full.txt')}): the character, the make page and the whole manual"]
    site.put("llms.txt", "\n".join(L) + "\n")

    full = [character_md(site), ""]
    for key in ("make", "universe", "using"):
        page = cat["pages"][key]
        full += [f"# {page['meta'].get('title', key)}", "", subst(site, strip_first_h1(page["body"])), ""]
    for d in cat["manual"]:
        full += [f"# Manual: {d['meta'].get('title', d['slug'])}", "", subst(site, strip_first_h1(d["body"])), ""]
    site.put("llms-full.txt", "\n".join(full) + "\n")

    urls = "".join(f"<url><loc>{e(site.abs(p['path']))}</loc></url>" for p in site.pages if p["listed"])
    site.put("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
             f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
    site.put("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {site.abs('/sitemap.xml')}\n")
