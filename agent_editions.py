"""Static reading formats for the public weekly edition."""
import html
import json
import re
from itertools import groupby
from urllib.parse import quote

SITE_URL = "https://myff79.github.io/ai-news-archive/"
SOURCE_ORDER = ("Anthropic", "Anthropic Research", "OpenAI", "Google DeepMind", "Google AI Blog",
                "TechCrunch AI", "MIT Technology Review", "Wired AI", "Ars Technica AI",
                "HuggingFace", "HuggingFace Papers", "The Verge AI", "VentureBeat AI")


def markdown_text(value):
    return re.sub(r"([\\`*_\[\]])", r"\\\1", html.escape(value, quote=False))


def write_editions(cards, day, target):
    """Return the visible HTML reading list and write its Markdown and JSON equivalents."""
    keys = ("id", "title", "source", "date", "summary", "topics", "source_type", "url")
    art_by_id = {card["id"]: card["art"] for card in cards if "art" in card}
    articles = [{k: card[k] for k in keys} for card in cards]
    sources = list(dict.fromkeys([*SOURCE_ORDER, *(a["source"] for a in articles)]))
    articles.sort(key=lambda a: a["title"].casefold())
    articles.sort(key=lambda a: a["date"], reverse=True)
    articles.sort(key=lambda a: sources.index(a["source"]))
    data = {"edition_date": day, "article_count": len(articles), "articles": articles}
    (target / "weekly.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = ["# AI AI Corner | Weekly reading list", "", f"{day} · {len(articles)} stories", ""]
    sections = []
    for source, rows in groupby(articles, key=lambda a: a["source"]):
        markdown.extend([f"## {markdown_text(source)}", ""])
        sections.append(f'<section class="publisher"><div class="publisher-head"><h3>{html.escape(source)}</h3></div>')
        for row in rows:
            title = html.escape(row["title"])
            url = row["url"]
            if url:
                title = f'<a href="{html.escape(url, quote=True)}">{title}</a>'
            meta = " · ".join(filter(None, [row["source"], row["date"], *row["topics"]]))
            art = art_by_id.get(row["id"])
            plate = (f'<img class="story-art" src="{html.escape(art["src"], quote=True)}" '
                     f'alt="{html.escape(art["alt"], quote=True)}" loading="lazy">' if art else "")
            sections.append(f'<article class="story" id="{html.escape(row["id"], quote=True)}">{plate}<div>'
                            f'<p class="meta">{html.escape(meta)}</p><h4>{title}</h4>'
                            f'<p>{html.escape(row["summary"])}</p></div></article>')
            markdown.extend([f'### {markdown_text(row["title"])}', "", markdown_text(meta), "",
                             markdown_text(row["summary"]), ""])
            if url:
                destination = quote(url, safe=":/?#[]@!$&()*+,;=%~-._")
                markdown.extend([f"[Original article](<{destination}>)", ""])
        sections.append("</section>")
    (target / "weekly.md").write_text("\n".join(markdown), encoding="utf-8")
    guide = f"""# AI AI Corner

> A weekly reading list of AI news and research, grouped by publisher.

## Current edition

- [Weekly reading list]({SITE_URL}weekly.md): Complete edition in Markdown with summaries and original publisher links.
- [Structured articles]({SITE_URL}weekly.json): JSON with edition_date, article_count and articles. Each article includes its ID, title, source, date, source_type, topics, summary and original URL. Dates use YYYY-MM-DD.
- [Interactive overview]({SITE_URL}): Browse stories and build a draft in the visitor’s browser.
- [Archive]({SITE_URL}archive/): Previously archived coverage.

The public feeds contain the current edition. Visitor selections are stored in the visitor’s browser.
"""
    (target / "llms.txt").write_text(guide, encoding="utf-8")
    return "\n".join(sections)
