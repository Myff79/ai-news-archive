"""Build the public visitor site. Use --refresh for the scheduled edition."""
import argparse
import json
import re
from datetime import date
from pathlib import Path
from shutil import copytree

from newsletter_studio import build_workspace

ROOT = Path(__file__).resolve().parent
FEED = ROOT / "fetched_articles.json"


def refresh():
    from public_feeds import NewsFetcher

    articles = {a["id"]: a for a in NewsFetcher().fetch_all() if a.get("url") and a.get("title")}
    if not articles:
        raise RuntimeError("No stories were fetched. Keeping the previous edition.")
    current = json.loads(FEED.read_text())["articles"]
    for key, article in articles.items():
        if key in current and current[key].get("summary"):
            article["summary"] = current[key]["summary"]
    data = {"date": date.today().isoformat(), "articles": articles}
    FEED.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def build(output):
    data = json.loads(FEED.read_text())
    if not data["articles"]:
        raise ValueError("The public feed is empty.")
    build_workspace(data["articles"].values(), data["date"], output)
    # Retain previously published issue and archive URLs.
    for folder in ("archive", "newsletters"):
        copytree(ROOT / folder, output / folder, dirs_exist_ok=True)
    for page in (output / "archive").glob("*.html"):
        html = page.read_text()
        html = re.sub(r'<a\b[^>]*href="(?:\.\./)?backlog\.html"[^>]*>[^<]*</a>', '', html)
        page.write_text(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT / "_public")
    args = parser.parse_args()
    if args.refresh:
        refresh()
    build(args.out)
