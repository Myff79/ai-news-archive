"""Render the standalone editorial workspace and the email it previews."""
import html
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from agent_editions import SOURCE_ORDER, write_editions

TEMPLATES = Path(__file__).parent / "studio"
LEAD_SIZE = "34px"
STORY_SIZE = "24px"


def editorial_text(article):
    title = html.unescape(article.get("title") or "Untitled")
    if article.get("source") == "OpenAI":
        title = re.sub(r"(?<=[a-z])(Science|Security|Research|Company|Product|Safety)$", "", title)
    summary = html.unescape(article.get("summary") or "")
    summary = re.sub(r"^\s*[#*\s]*(?:the (?:core insight|one thing)|core insight)\b[\s*:#-]*", "", summary, flags=re.I)
    return title.strip(), " ".join(summary.replace("**", "").split())


def article_url(article):
    url = article.get("url") or ""
    return url if urlsplit(url).scheme in {"http", "https"} else ""


def story_html(article, lead=False):
    title, summary = editorial_text(article)
    esc = html.escape
    url = esc(article_url(article))
    heading = f'<a href="{url}" style="color:#193c40;text-decoration:none">{esc(title)}</a>' if url else esc(title)
    source = esc(article.get("source") or "Unknown source")
    meta = f'{source} &nbsp;·&nbsp; {esc(article.get("date") or "")}'
    link = f'<p style="margin:14px 0 0"><a href="{url}" style="color:#9d4123;font:bold 14px Arial,sans-serif">Read original article &#8599;</a></p>' if url else ""
    return f'''<div style="padding:24px 0;border-bottom:1px solid #d8d7cb">
<p style="margin:0 0 10px;font:bold 12px Arial,sans-serif;color:#526967">{'LEAD STORY &nbsp; / &nbsp; ' if lead else ''}{meta}</p>
<h2 style="margin:0 0 10px;font:normal {LEAD_SIZE if lead else STORY_SIZE}/1.15 Georgia,serif">{heading}</h2>
<p style="margin:0;font:16px/1.55 Arial,sans-serif;color:#33484a">{esc(summary)}</p>{link}</div>'''


def issue_shell(day):
    label = date.fromisoformat(day).strftime("%d %B %Y").lstrip("0")
    return (TEMPLATES / "issue.html").read_text().replace("{{date}}", label)


def render_issue(articles, day):
    stories = "".join(story_html(a, i == 0) for i, a in enumerate(articles))
    return issue_shell(day).replace("{{count}}", story_count(len(articles))).replace("{{stories}}", stories, 1)


def story_count(count):
    return f"{count} {'story' if count == 1 else 'stories'}"


def edition_cover(day):
    published = date.fromisoformat(day)
    # Week 49 of 2026 is the reference print. Use the same cover throughout each ISO week.
    index = (published - date(2026, 11, 30)).days // 7
    palettes = (
        ("#f3bd86", "#b0c8a4", "#223f41"),  # apricot, sage, petrol
        ("#c1cceb", "#eead99", "#383653"),  # periwinkle, coral, indigo
        ("#e5cc89", "#a9cbd1", "#28464f"),  # ochre, ice, slate
        ("#dabed8", "#efca98", "#54374c"),  # lilac, sand, plum
        ("#bacdb3", "#e7b3bd", "#374c42"),  # lichen, rose, evergreen
        ("#f2b5a9", "#bbc5ec", "#503a43"),  # salmon, sky, aubergine
        ("#aed0ce", "#dedba5", "#26484b"),  # sea glass, straw, ink
    )
    ground, tint, ink = palettes[index % len(palettes)]
    motif = ("circle", "fold", "orbit", "steps")[index % 4]
    return {
        "EDITION_COVER_THEME": f":root{{--orange:{ground};--plate-tint:{tint};--teal:{ink};"
                               f"--plate-left:{13 + (index * 3) % 11}%;--plate-angle:{-12 + index % 15}deg}}",
        "EDITION_COVER_MOTIF": motif,
        "EDITION_WEEK": f"WEEK {published.isocalendar()[1]:02d}",
    }


def build_workspace(articles, day, target):
    cards = []
    for a in articles:
        title, summary = editorial_text(a)
        cards.append(dict(id=a["id"], title=title, summary=summary, url=article_url(a),
                          source=a.get("source") or "Other", date=a.get("date", ""),
                          topics=a.get("topics", []), source_type=a.get("source_type") or "news", research=a.get("source_type") == "research",
                          story=story_html(a), lead=story_html(a, True)))
    target.mkdir(exist_ok=True)
    static_feed = write_editions(cards, day, target)
    data = dict(articles=cards, date=day, issue=issue_shell(day), sourceOrder=SOURCE_ORDER)
    template = (TEMPLATES / "workspace.html").read_text()
    for token, value in edition_cover(day).items():
        template = template.replace(token, value)
    page = (template.replace("/*STUDIO_CSS*/", (TEMPLATES / "workspace.css").read_text())
            .replace("/*STUDIO_JS*/", (TEMPLATES / "workspace.js").read_text())
            .replace("/*STUDIO_DATA*/", json.dumps(data).replace("<", "\\u003c")))
    page = page.replace("<!--STATIC_FEED-->", static_feed, 1).replace("<!--EDITION_DATE-->", html.escape(day), 1)
    (target / "index.html").write_text(page)
    (target / "research.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=index.html#research"><title>Research | AI AI Corner</title><a href="index.html#research">Open research papers</a></html>')
    return str(target / "index.html")
