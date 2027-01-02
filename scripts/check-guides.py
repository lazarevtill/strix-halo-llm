"""Check guide discovery from a checkout or a built GitHub Pages directory."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id":
                self.ids.add(value)
            elif name in ("href", "src") and value:
                self.targets.append(value)

    def check(self, url, host, files, pages):
        for target in self.targets:
            link = urlsplit(urljoin("https://" + host + url, target))
            if link.netloc != host:
                continue
            path = unquote(link.path) or "/"
            if path == "/index.html":
                path = "/"
            if path != "/" and path not in files:
                raise SystemExit(f"Missing local file from {url}: {target}")
            if path in pages and link.fragment and unquote(link.fragment) not in pages[path].ids:
                raise SystemExit(f"Missing fragment from {url}: {target}")


docs = Path(__file__).resolve().parents[1] / "docs"
index = (docs / "README.md").read_text(encoding="utf-8")
agents = (docs / "llms.txt").read_text(encoding="utf-8")
guides = {}
platforms = {}
orders = set()
for path in docs.glob("*.md"):
    if path.name == "README.md":
        continue
    text = path.read_text(encoding="utf-8")
    _, header, body = text.split("---\n", 2)
    # Guide fields use single-line scalars.
    meta = dict(line.split(": ", 1) for line in header.splitlines())
    title = json.loads(meta["title"])
    summary = json.loads(meta["description"])
    if (meta["layout"] != "guide" or not body.startswith("\n# " + title + "\n")
            or not meta.get("platform", "").strip() or not meta["keywords"] or not meta["description"]
            or f"[{title}]({path.name}) — {summary}" not in index
            or f"/docs/{path.name}) - {summary}" not in agents):
        raise SystemExit(f"Check metadata and both indexes for {path.name}")
    guides[path.name] = body.strip()
    platforms[path.name] = meta["platform"]
    orders.add(int(meta["order"]))

if not guides or orders != set(range(1, len(guides) + 1)):
    raise SystemExit("Guide order must be unique and consecutive")
illustrations = {p.relative_to(docs).as_posix() for group in ("charts", "diagrams")
                 for p in (docs / "assets" / group).glob("*.svg")}
embedded = set(re.findall(r"!\[[^\]\n]+\]\((assets/(?:charts|diagrams)/[\w-]+\.svg)\)",
                           "\n".join(guides.values())))
if illustrations != embedded:
    raise SystemExit(f"Missing or unplaced figures: {sorted(illustrations ^ embedded)}")
for name in illustrations:
    svg = ElementTree.parse(docs / name).getroot()
    if not (svg.get("viewBox") and svg.findtext("{*}title") and svg.findtext("{*}desc")):
        raise SystemExit(f"Check SVG size and accessible labels: {name}")
if len(sys.argv) > 1:
    site = Path(sys.argv[1])
    entries = json.loads((site / "search.json").read_text(encoding="utf-8"))
    home = (site / "index.html").read_text(encoding="utf-8")
    if len(entries) != len(guides) or {entry["source"] for entry in entries} != set(guides):
        raise SystemExit("Search index and guide files differ")
    host = (docs / "CNAME").read_text().strip()
    base = "https://" + host
    full = (site / "llms-full.txt").read_text(encoding="utf-8")
    urls = {"/", "/README.html"} | {entry["url"] for entry in entries}
    sitemap = ElementTree.parse(site / "sitemap.xml")
    if {loc.text for loc in sitemap.findall(".//{*}loc")} != {base + url for url in urls}:
        raise SystemExit("Sitemap and public HTML pages differ")
    if not (site / "assets/preview.png").is_file():
        raise SystemExit("Missing social preview")
    pages = {}
    for url in urls:
        page = (site / (url.lstrip("/") or "index.html")).read_text(encoding="utf-8")
        pages[url] = PageLinks()
        pages[url].feed(page)
        canonical = base + url
        if (page.count('rel="canonical"') != 1 or f'rel="canonical" href="{canonical}"' not in page
                or f'property="og:url" content="{canonical}"' not in page
                or f'property="og:image" content="{base}/assets/preview.png"' not in page
                or 'rel="describedby" type="text/plain" href="/llms.txt"' not in page):
            raise SystemExit(f"Check discovery metadata for {url}")
        schema, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
        if json.loads(schema)["@graph"][-1]["url"] != canonical:
            raise SystemExit(f"Structured data URL differs for {url}")
    files = {"/" + path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file()}
    charts = json.loads((site / "assets/charts/data.json").read_text(encoding="utf-8"))
    pages["/RESULTS.html"].targets.extend(chart["url"] for chart in charts.values())
    pages["/"].targets.extend(re.findall(r"\]\(([^)]+)\)", agents))
    for url, page in pages.items():
        page.check(url, host, files, pages)
    for entry in entries:
        url = entry["url"]
        if not entry["text"].strip() or f'href="{url}"' not in home or not (site / url.lstrip("/")).is_file():
            raise SystemExit(f"Missing page, directory link or search text for {url}")
        source = "lazarevtill/strix-halo-llm"
        raw_url = f"https://raw.githubusercontent.com/{source}/main/docs/{entry['source']}"
        page = (site / url.lstrip("/")).read_text(encoding="utf-8")
        scope = platforms[entry["source"]]
        if (entry.get("platform") != scope or f'>{scope}</a>' not in page
                or f"**Platform** · {scope}\n\n[Canonical]({base}{url})" not in full):
            raise SystemExit(f"Platform labels differ for {url}")
        ids = re.findall(r'<h[23] id="([^"]+)"', page)
        sections = entry["sections"]
        if (len(ids) != len(set(ids)) or any(not re.fullmatch(r"[\w-]+", key, re.ASCII) for key in ids)
                or [section["url"] for section in sections] != [f"{url}#{key}" for key in ids]
                or any(not section["title"].strip() or not isinstance(section["text"], str)
                       for section in sections)):
            raise SystemExit(f"Search sections and headings differ for {url}")
        if entry["markdown_url"] != raw_url or f"/{source}/blob/main/docs/{entry['source']}" not in page:
            raise SystemExit(f"Broken Markdown link for {url}")
        if (entry["canonical_url"] != base + url or f'type="text/markdown" href="{raw_url}"' not in page
                or full.count(guides[entry["source"]]) != 1):
            raise SystemExit(f"Markdown discovery or content differs for {url}")
print(f"Verified {len(guides)} guides")
