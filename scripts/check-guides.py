"""Check guide discovery from a checkout or a built GitHub Pages directory."""
import json
from pathlib import Path
import re
import sys

docs = Path(__file__).resolve().parents[1] / "docs"
index = (docs / "README.md").read_text(encoding="utf-8")
agents = (docs / "llms.txt").read_text(encoding="utf-8")
guides = set()
orders = set()
for path in docs.glob("*.md"):
    if path.name == "README.md":
        continue
    text = path.read_text(encoding="utf-8")
    _, header, body = text.split("---\n", 2)
    # These six guide fields use single-line scalars.
    meta = dict(line.split(": ", 1) for line in header.splitlines())
    title = json.loads(meta["title"])
    if (meta["layout"] != "guide" or not body.startswith("\n# " + title + "\n")
            or not meta["keywords"] or not meta["description"]
            or f"]({path.name})" not in index or f"/docs/{path.name})" not in agents):
        raise SystemExit(f"Check metadata and both indexes for {path.name}")
    guides.add(path.name)
    orders.add(int(meta["order"]))

if not guides or orders != set(range(1, len(guides) + 1)):
    raise SystemExit("Guide order must be unique and consecutive")
if len(sys.argv) > 1:
    site = Path(sys.argv[1])
    entries = json.loads((site / "search.json").read_text(encoding="utf-8"))
    home = (site / "index.html").read_text(encoding="utf-8")
    if len(entries) != len(guides) or {entry["source"] for entry in entries} != guides:
        raise SystemExit("Search index and guide files differ")
    for entry in entries:
        url = entry["url"]
        if not entry["text"].strip() or f'href="{url}"' not in home or not (site / url.lstrip("/")).is_file():
            raise SystemExit(f"Missing page, directory link or search text for {url}")
        source = "lazarevtill/strix-halo-llm"
        raw_url = f"https://raw.githubusercontent.com/{source}/main/docs/{entry['source']}"
        page = (site / url.lstrip("/")).read_text(encoding="utf-8")
        if entry["markdown_url"] != raw_url or f"/{source}/blob/main/docs/{entry['source']}" not in page:
            raise SystemExit(f"Broken Markdown link for {url}")
print(f"Verified {len(guides)} guides")
