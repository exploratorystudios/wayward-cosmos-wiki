#!/usr/bin/env python3
"""Build the Wayward Cosmos static wiki website without external packages.

Run from the repository root:

    .venv/bin/python wiki-page/tools/build_webpage.py

Markdown remains the canonical documentation source. The generated, fully
static site is written to ``wiki-page/webpage`` and can be served by any file
server or deployed directly to GitHub Pages.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[2]
WIKI = ROOT / "wiki-page"
SRC = WIKI / "web-src"
OUT = WIKI / "webpage"

PAGES = [
    ("README.md", "Home", "OVERVIEW"),
    ("01-getting-started-and-controls.md", "Getting Started", "PILOT HANDBOOK"),
    ("02-game-loop-and-progression.md", "The Expedition Loop", "PILOT HANDBOOK"),
    ("03-galaxy-navigation-and-wormholes.md", "Galaxy Map, Travel & Wormholes", "PILOT HANDBOOK"),
    ("04-star-systems-and-spaceflight.md", "Star Systems & Spaceflight", "PILOT HANDBOOK"),
    ("05-space-combat.md", "Space Combat", "PILOT HANDBOOK"),
    ("06-planets-and-surface-flight.md", "Planets & Surface Flight", "PILOT HANDBOOK"),
    ("07-surface-sites-and-on-foot-exploration.md", "Surface Sites & On-Foot Exploration", "PILOT HANDBOOK"),
    ("08-crew-and-personal-gear.md", "Crew & Personal Gear", "PILOT HANDBOOK"),
    ("09-ships-parts-and-fleet.md", "Ships, Parts & Fleet", "PILOT HANDBOOK"),
    ("10-stations-economy-and-salvage.md", "Stations, Economy & Salvage", "PILOT HANDBOOK"),
    ("11-multiplayer-and-player-trading.md", "Multiplayer & Player Trading", "MULTIPLAYER"),
    ("12-interface-audio-and-accessibility.md", "Interface, Audio & Accessibility", "PLAYER GUIDE"),
    ("13-saving-settings-and-recovery.md", "Saving, Settings & Recovery", "PLAYER GUIDE"),
    ("14-world-and-location-encyclopedia.md", "World & Location Encyclopedia", "ENCYCLOPEDIA"),
    ("15-equipment-encyclopedia.md", "Equipment Encyclopedia", "ENCYCLOPEDIA"),
    ("16-strategy-guide.md", "Strategy Guide", "STRATEGY"),
    ("17-player-faq.md", "Player FAQ", "SUPPORT"),
    ("18-glossary.md", "Glossary", "SUPPORT"),
]


def page_url(filename: str) -> str:
    return "index.html" if filename == "README.md" else filename[:-3] + ".html"


MD_TO_HTML = {filename: page_url(filename) for filename, _, _ in PAGES}


def slugify(value: str) -> str:
    value = re.sub(r"<[^>]+>", "", value)
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value or "section"


def safe_href(value: str) -> str:
    value = html.unescape(value.strip())
    if value.lower().startswith(("javascript:", "data:text/html")):
        return "#"
    path, mark, fragment = value.partition("#")
    name = Path(path).name
    if name in MD_TO_HTML:
        path = str(Path(path).with_name(MD_TO_HTML[name]))
    return html.escape(path + (mark + fragment if mark else ""), quote=True)


def inline_markup(text: str) -> str:
    """Render the deliberately small inline Markdown subset used by the wiki."""
    code: list[str] = []

    def stash_code(match):
        code.append(f'<code>{html.escape(match.group(1))}</code>')
        return f"\x00CODE{len(code)-1}\x00"

    text = re.sub(r"``([^`]+)``|`([^`]+)`", lambda m: stash_code(
        type("M", (), {"group": lambda self, n: (m.group(1) or m.group(2))})()), text)
    text = html.escape(text, quote=False)

    def image(match):
        alt, src = html.unescape(match.group(1)), html.unescape(match.group(2))
        return (f'<figure class="wiki-figure"><img src="{safe_href(src)}" '
                f'alt="{html.escape(alt, quote=True)}" loading="lazy">'
                f'<figcaption>{html.escape(alt)}</figcaption></figure>')

    text = re.sub(r"!\[([^]]*)\]\(([^)]+)\)", image, text)
    text = re.sub(
        r"\[([^]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{safe_href(m.group(2))}">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    for i, value in enumerate(code):
        text = text.replace(f"\x00CODE{i}\x00", value)
    return text


def is_table_separator(line: str) -> bool:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def table_cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def render_markdown(source: str) -> tuple[str, list[dict], str]:
    lines = source.splitlines()
    out: list[str] = []
    toc: list[dict] = []
    plain: list[str] = []
    used_ids: dict[str, int] = {}
    i = 0
    first_h1 = True

    def unique_id(title: str) -> str:
        base = slugify(title)
        used_ids[base] = used_ids.get(base, 0) + 1
        return base if used_ids[base] == 1 else f"{base}-{used_ids[base]}"

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            language = stripped[3:].strip()
            body: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            lang_class = f" language-{html.escape(language)}" if language else ""
            out.append(f'<div class="code-shell"><div class="code-label">{html.escape(language or "TEXT")}</div>'
                       f'<pre><code class="{lang_class.strip()}">{html.escape(chr(10).join(body))}</code></pre></div>')
            plain.extend(body)
            continue

        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            level = len(heading.group(1))
            title = re.sub(r"<[^>]+>", "", heading.group(2)).strip()
            if level == 1 and first_h1:
                first_h1 = False
                plain.append(title)
                i += 1
                continue
            hid = unique_id(title)
            out.append(f'<h{level} id="{hid}">{inline_markup(title)}<a class="anchor" href="#{hid}" aria-label="Link to {html.escape(title, quote=True)}">#</a></h{level}>')
            if level in (2, 3):
                toc.append({"level": level, "title": title, "id": hid})
            plain.append(title)
            i += 1
            continue

        if stripped == "---":
            out.append('<hr class="section-rule">')
            i += 1
            continue

        if stripped.startswith(">"):
            quote_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip()[1:].strip())
                i += 1
            text = " ".join(quote_lines)
            out.append(f'<blockquote><span class="quote-mark">//</span><p>{inline_markup(text)}</p></blockquote>')
            plain.append(text)
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and is_table_separator(lines[i + 1]):
            headers = table_cells(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(table_cells(lines[i]))
                i += 1
            out.append('<div class="table-scroll"><table><thead><tr>' + "".join(
                f"<th>{inline_markup(cell)}</th>" for cell in headers) + "</tr></thead><tbody>")
            for row in rows:
                padded = row + [""] * (len(headers) - len(row))
                out.append("<tr>" + "".join(f"<td>{inline_markup(c)}</td>" for c in padded[:len(headers)]) + "</tr>")
            out.append("</tbody></table></div>")
            plain.extend(headers)
            plain.extend(c for row in rows for c in row)
            continue

        list_match = re.match(r"^\s*([-*+] |\d+\. )(.*)$", line)
        if list_match:
            ordered = bool(re.match(r"\d", list_match.group(1)))
            tag = "ol" if ordered else "ul"
            items = []
            while i < len(lines):
                item = re.match(r"^\s*([-*+] |\d+\. )(.*)$", lines[i])
                if not item or bool(re.match(r"\d", item.group(1))) != ordered:
                    break
                text = item.group(2).strip()
                items.append(text)
                i += 1
            out.append(f'<{tag} class="wiki-list">' + "".join(
                f"<li>{inline_markup(item)}</li>" for item in items) + f"</{tag}>")
            plain.extend(items)
            continue

        paragraph = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith(("#", ">", "```", "|")) or nxt == "---"
                    or re.match(r"^\s*([-*+] |\d+\. )", lines[i])):
                break
            paragraph.append(nxt)
            i += 1
        text = " ".join(paragraph)
        rendered = inline_markup(text)
        if rendered.startswith('<figure class="wiki-figure">'):
            out.append(rendered)
        else:
            out.append(f"<p>{rendered}</p>")
        plain.append(re.sub(r"!?\[([^]]+)\]\([^)]+\)", r"\1", text))

    clean_plain = re.sub(r"\s+", " ", " ".join(plain)).strip()
    return "\n".join(out), toc, clean_plain


def navigation(active: str) -> str:
    groups: list[str] = []
    last = None
    for filename, label, group in PAGES:
        if group != last:
            if last is not None:
                groups.append("</div>")
            groups.append(f'<div class="nav-group"><div class="nav-kicker">{group}</div>')
            last = group
        url = page_url(filename)
        cls = "nav-link active" if url == active else "nav-link"
        num = "⌂" if filename == "README.md" else filename[:2]
        groups.append(f'<a class="{cls}" href="{url}"><span class="nav-index">{num}</span><span>{html.escape(label)}</span></a>')
    groups.append("</div>")
    return "".join(groups)


def toc_html(items: list[dict]) -> str:
    if not items:
        return '<p class="toc-empty">No subsections</p>'
    return "".join(
        f'<a class="toc-link level-{x["level"]}" href="#{x["id"]}">{html.escape(x["title"])}</a>'
        for x in items)


def page_template(*, title: str, filename: str, body: str, toc: list[dict],
                  index: int, description: str) -> str:
    current = page_url(filename)
    prev_item = PAGES[index - 1] if index > 0 else None
    next_item = PAGES[index + 1] if index + 1 < len(PAGES) else None

    def pager(item, direction):
        if not item:
            return '<span class="pager-spacer"></span>'
        file, label, _ = item
        arrow = "←" if direction == "prev" else "→"
        return (f'<a class="pager-card {direction}" href="{page_url(file)}">'
                f'<span class="pager-label">{direction.upper()}</span>'
                f'<span class="pager-title">{arrow} {html.escape(label)}</span></a>')

    section = next(group for file, _, group in PAGES if file == filename)
    desc = description[:190].rsplit(" ", 1)[0] + "…" if len(description) > 190 else description
    return f'''<!doctype html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#090d18">
  <meta name="description" content="{html.escape(desc, quote=True)}">
  <title>{html.escape(title)} · Wayward Cosmos Wiki</title>
  <link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="assets/css/wiki.css">
</head>
<body data-page="{html.escape(current)}">
  <canvas id="starfield" aria-hidden="true"></canvas>
  <div class="scanlines" aria-hidden="true"></div>
  <div class="reading-progress" id="readingProgress"></div>
  <header class="topbar">
    <button class="icon-button menu-button" id="menuButton" aria-label="Open navigation" aria-expanded="false"><span></span><span></span><span></span></button>
    <a class="brand brand-mobile" href="index.html"><span class="brand-mark">WC</span><span>WAYWARD <b>COSMOS</b></span></a>
    <button class="search-trigger" id="searchTrigger" aria-label="Search wiki"><span class="search-glyph">⌕</span><span class="search-copy">Search the archives</span><kbd>/</kbd></button>
  </header>
  <div class="app-shell">
    <aside class="sidebar" id="sidebar">
      <div class="sidebar-head">
        <a class="brand" href="index.html"><span class="brand-mark">WC</span><span class="brand-words">WAYWARD <b>COSMOS</b><small>EXPEDITION ARCHIVE</small></span></a>
        <button class="icon-button close-menu" id="closeMenu" aria-label="Close navigation">×</button>
      </div>
      <nav class="primary-nav" aria-label="Wiki navigation">{navigation(current)}</nav>
      <div class="sidebar-status"><span class="status-light"></span><div><b>ARCHIVE ONLINE</b><small>19 nodes indexed</small></div></div>
    </aside>
    <div class="sidebar-scrim" id="sidebarScrim"></div>
    <main class="main-panel">
      <article class="article">
        <header class="article-header">
          <div class="eyebrow"><span>{html.escape(section)}</span><i></i><span>NODE {index:02d}</span></div>
          <h1>{html.escape(title)}</h1>
          <p class="article-deck">{html.escape(desc)}</p>
          <div class="article-meta"><span><i class="meta-dot cyan"></i> PLAYER HANDBOOK</span><span><i class="meta-dot amber"></i> CURRENT GUIDE</span></div>
        </header>
        <div class="article-content">{body}</div>
        <nav class="article-pager" aria-label="Previous and next pages">{pager(prev_item, "prev")}{pager(next_item, "next")}</nav>
        <footer class="article-footer"><span>WAYWARD COSMOS // EXPEDITION ARCHIVE</span><a href="#top" id="backToTop">RETURN TO TOP ↑</a></footer>
      </article>
      <aside class="page-rail"><div class="toc-card"><div class="toc-title">ON THIS PAGE</div><nav>{toc_html(toc)}</nav></div><div class="rail-chip"><span></span>PILOT-FOCUSED REFERENCE</div></aside>
    </main>
  </div>
  <div class="search-modal" id="searchModal" role="dialog" aria-modal="true" aria-labelledby="searchTitle" hidden>
    <div class="search-backdrop" data-close-search></div>
    <section class="search-panel">
      <div class="search-box"><span class="search-glyph">⌕</span><input id="searchInput" type="search" autocomplete="off" placeholder="Search systems, gear, planets…" aria-labelledby="searchTitle"><kbd>ESC</kbd></div>
      <h2 id="searchTitle" class="sr-only">Search the Wayward Cosmos Wiki</h2>
      <div class="search-hint" id="searchHint">TYPE TO QUERY 19 ARCHIVE NODES</div>
      <div class="search-results" id="searchResults"></div>
    </section>
  </div>
  <script src="assets/js/wiki.js" defer></script>
</body>
</html>'''


def build() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets" / "css").mkdir(parents=True)
    (OUT / "assets" / "js").mkdir(parents=True)
    (OUT / "assets" / "fonts").mkdir(parents=True)
    shutil.copytree(WIKI / "assets" / "screenshots", OUT / "assets" / "screenshots")
    shutil.copy2(ROOT / "game/assets/fonts/DejaVuSansMono.ttf", OUT / "assets/fonts")
    shutil.copy2(ROOT / "game/assets/fonts/DejaVuSansMono-Bold.ttf", OUT / "assets/fonts")
    shutil.copy2(ROOT / "game/assets/fonts/LICENSE.txt", OUT / "assets/fonts/FONT-LICENSE.txt")
    shutil.copy2(SRC / "wiki.css", OUT / "assets/css/wiki.css")
    shutil.copy2(SRC / "wiki.js", OUT / "assets/js/wiki.js")
    shutil.copy2(SRC / "favicon.svg", OUT / "assets/favicon.svg")

    search = []
    for idx, (filename, label, group) in enumerate(PAGES):
        source = (WIKI / filename).read_text(encoding="utf-8")
        body, toc, plain = render_markdown(source)
        description = next((p.strip() for p in source.split("\n\n")
                            if p.strip() and not p.lstrip().startswith(("#", "[", "!", ">", "|", "```", "---"))), label)
        description = re.sub(r"[*`]", "", description)
        html_page = page_template(title=label, filename=filename, body=body,
                                  toc=toc, index=idx, description=description)
        (OUT / page_url(filename)).write_text(html_page, encoding="utf-8")
        search.append({"title": label, "url": page_url(filename), "group": group,
                       "text": plain, "headings": toc})

    (OUT / "assets/search-index.json").write_text(
        json.dumps(search, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    shutil.copy2(OUT / "index.html", OUT / "404.html")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built {len(PAGES)} pages in {OUT.relative_to(ROOT)}")


def serve(port: int) -> None:
    import os
    os.chdir(OUT)
    server = ThreadingHTTPServer(("127.0.0.1", port), SimpleHTTPRequestHandler)
    print(f"Serving Wayward Cosmos Wiki at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="serve after building")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    build()
    if args.serve:
        serve(args.port)
