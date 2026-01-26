#!/usr/bin/env python3
"""
AI Newsletter Automation - Fetch, Review, Generate, Send, Archive

Usage:
    python automate_newsletter.py                    # Fetch news → Generate site with latest news
    python automate_newsletter.py --generate ID...  # Generate newsletter from IDs (auto-sends email)
    python automate_newsletter.py --send             # Send the latest newsletter
    python automate_newsletter.py --archive          # Generate monthly archive pages
    python automate_newsletter.py --deploy [repo]    # Deploy site to GitHub Pages
    python automate_newsletter.py --help             # Show this help

Site Structure:
    site/index.html        - Latest news (main page with article selection)
    site/archive/          - Monthly archive pages
    site/backlog.html      - Demo backlog system
    site/newsletters/      - Generated newsletters

    Set GITHUB_REPO in .env file: GITHUB_REPO=username/ai-news-archive
"""

import json
import os
import sys
import re
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
import hashlib

# Try imports
try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False
    print("Install requests: pip install requests")

try:
    import feedparser
    FEEDPARSER_AVAILABLE = True
except ImportError:
    FEEDPARSER_AVAILABLE = False

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


# =============================================================================
# CONFIGURATION
# =============================================================================

BASE_DIR = Path(__file__).parent
SITE_DIR = BASE_DIR / "site"
CONFIG = {
    "articles_per_newsletter": 12,
    "days_lookback": 10,  # Max 10 days old
    "fetched_articles_file": BASE_DIR / "fetched_articles.json",
    "email": {
        "smtp_server": "smtp.gmail.com",
        "smtp_port": 587,
        "from_email": "",
        "from_name": "AI AI Corner",
        "to_emails": [],
        "password": "",
    }
}

# Navigation HTML for all pages
def get_nav_html(active_page="news"):
    nav_items = [
        ("news", "index.html", "Latest News"),
        ("archive", "archive/index.html", "Archive"),
        ("backlog", "backlog.html", "Demo Backlog"),
    ]
    links = []
    for key, href, label in nav_items:
        if key == active_page:
            links.append(f'<a href="{href}" class="nav-link active">{label}</a>')
        else:
            links.append(f'<a href="{href}" class="nav-link">{label}</a>')
    return f'''
    <nav class="site-nav">
        <div class="nav-brand">AI AI Corner</div>
        <div class="nav-links">{''.join(links)}</div>
    </nav>'''

NAV_STYLES = '''
    .site-nav {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 20px 0;
        margin-bottom: 30px;
        border-bottom: 1px solid #222;
    }
    .nav-brand {
        font-size: 20px;
        font-weight: 700;
        background: linear-gradient(135deg, #4c9aff 0%, #a855f7 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
    }
    .nav-links { display: flex; gap: 24px; }
    .nav-link {
        color: #888;
        text-decoration: none;
        font-size: 14px;
        font-weight: 500;
        padding: 8px 0;
        transition: color 0.2s;
    }
    .nav-link:hover { color: #fff; }
    .nav-link.active { color: #4c9aff; }
'''

# Topic to Unsplash image mapping
TOPIC_IMAGES = {
    "healthcare": "https://images.unsplash.com/photo-1576091160399-112ba8d25d1d?w=800&h=400&fit=crop",
    "enterprise": "https://images.unsplash.com/photo-1560472354-b33ff0c44a43?w=800&h=400&fit=crop",
    "agents": "https://images.unsplash.com/photo-1677442136019-21780ecad995?w=800&h=400&fit=crop",
    "models": "https://images.unsplash.com/photo-1620712943543-bcc4688e7485?w=800&h=400&fit=crop",
    "robotics": "https://images.unsplash.com/photo-1485827404703-89b55fcc595e?w=800&h=400&fit=crop",
    "voice": "https://images.unsplash.com/photo-1478737270239-2f02b77fc618?w=800&h=400&fit=crop",
    "coding": "https://images.unsplash.com/photo-1555066931-4365d14bab8c?w=800&h=400&fit=crop",
    "safety": "https://images.unsplash.com/photo-1563986768609-322da13575f3?w=800&h=400&fit=crop",
    "research": "https://images.unsplash.com/photo-1507413245164-6160d8298b31?w=800&h=400&fit=crop",
    "open-source": "https://images.unsplash.com/photo-1618401471353-b98afee0b2eb?w=800&h=400&fit=crop",
    "infrastructure": "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?w=800&h=400&fit=crop",
    "trends": "https://images.unsplash.com/photo-1451187580459-43490279c0fa?w=800&h=400&fit=crop",
    "default": "https://images.unsplash.com/photo-1677442136019-21780ecad995?w=800&h=400&fit=crop",
}

# Source-specific images
SOURCE_IMAGES = {
    "Anthropic": "https://images.unsplash.com/photo-1676299081847-824916de030a?w=800&h=400&fit=crop",
    "OpenAI": "https://images.unsplash.com/photo-1677442136019-21780ecad995?w=800&h=400&fit=crop",
    "Google DeepMind": "https://images.unsplash.com/photo-1620712943543-bcc4688e7485?w=800&h=400&fit=crop",
    "Google": "https://images.unsplash.com/photo-1573804633927-bfcbcd909acd?w=800&h=400&fit=crop",
    "Google AI Blog": "https://images.unsplash.com/photo-1573804633927-bfcbcd909acd?w=800&h=400&fit=crop",
    "MIT Technology Review": "https://images.unsplash.com/photo-1507413245164-6160d8298b31?w=800&h=400&fit=crop",
    "TechCrunch AI": "https://images.unsplash.com/photo-1519389950473-47ba0277781c?w=800&h=400&fit=crop",
    "The Verge AI": "https://images.unsplash.com/photo-1519389950473-47ba0277781c?w=800&h=400&fit=crop",
    "Wired AI": "https://images.unsplash.com/photo-1518770660439-4636190af475?w=800&h=400&fit=crop",
    "HuggingFace": "https://images.unsplash.com/photo-1555949963-aa79dcee981c?w=800&h=400&fit=crop",
    "Ars Technica AI": "https://images.unsplash.com/photo-1518770660439-4636190af475?w=800&h=400&fit=crop",
}


def load_env():
    env_path = BASE_DIR / '.env'
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ[key] = value
    CONFIG["email"]["from_email"] = os.environ.get("EMAIL_FROM", "")
    CONFIG["email"]["to_emails"] = [e.strip() for e in os.environ.get("EMAIL_TO", "").split(",") if e.strip()]
    CONFIG["email"]["password"] = os.environ.get("EMAIL_PASSWORD", "")

load_env()


# =============================================================================
# NEWS SOURCES
# =============================================================================

NEWS_SOURCES = {
    # === COMPANY BLOGS (require scraping) ===
    "anthropic": {
        "name": "Anthropic",
        "url": "https://www.anthropic.com/news",
        "type": "company",
        "scrape": "anthropic"
    },
    "openai": {
        "name": "OpenAI",
        "url": "https://openai.com/blog",
        "type": "company",
        "scrape": "openai"
    },
    "google-deepmind": {
        "name": "Google DeepMind",
        "url": "https://deepmind.google/discover/blog/",
        "type": "company",
        "scrape": "deepmind"
    },

    # === RSS FEEDS ===
    "google-ai": {
        "name": "Google AI Blog",
        "url": "https://blog.google/technology/ai/",
        "rss": "https://blog.google/technology/ai/rss/",
        "type": "company"
    },
    "techcrunch-ai": {
        "name": "TechCrunch AI",
        "url": "https://techcrunch.com/category/artificial-intelligence/",
        "rss": "https://techcrunch.com/category/artificial-intelligence/feed/",
        "type": "media"
    },
    "the-verge": {
        "name": "The Verge AI",
        "url": "https://www.theverge.com/ai-artificial-intelligence",
        "rss": "https://www.theverge.com/ai-artificial-intelligence/rss/index.xml",
        "type": "media"
    },
    "ars-technica": {
        "name": "Ars Technica AI",
        "url": "https://arstechnica.com/ai/",
        "rss": "https://arstechnica.com/tag/artificial-intelligence/feed/",
        "type": "media"
    },
    "venturebeat": {
        "name": "VentureBeat AI",
        "url": "https://venturebeat.com/category/ai/",
        "rss": "https://venturebeat.com/category/ai/feed/",
        "type": "media"
    },
    "mit-tech-review": {
        "name": "MIT Technology Review",
        "url": "https://www.technologyreview.com/topic/artificial-intelligence/",
        "rss": "https://www.technologyreview.com/topic/artificial-intelligence/feed",
        "type": "media"
    },
    "wired": {
        "name": "Wired AI",
        "url": "https://www.wired.com/tag/artificial-intelligence/",
        "rss": "https://www.wired.com/feed/tag/ai/latest/rss",
        "type": "media"
    },
    "huggingface": {
        "name": "HuggingFace",
        "url": "https://huggingface.co/blog",
        "rss": "https://huggingface.co/blog/feed.xml",
        "type": "platform"
    }
}


# =============================================================================
# ARTICLE ARCHIVE
# =============================================================================

class ArticleArchive:
    def __init__(self, archive_path="article_archive.json"):
        self.archive_path = BASE_DIR / archive_path
        self.data = self._load()

    def _load(self):
        if self.archive_path.exists():
            with open(self.archive_path) as f:
                return json.load(f)
        return {"metadata": {}, "articles": [], "topics_index": {}, "newsletters": {}}

    def save(self):
        self.data["metadata"]["last_updated"] = datetime.now().strftime("%Y-%m-%d")
        with open(self.archive_path, 'w') as f:
            json.dump(self.data, f, indent=2)

    def is_covered(self, url=None, title=None):
        for article in self.data["articles"]:
            if url and article.get("url") == url:
                return True
            if title and article.get("title") == title:
                return True
        return False

    def add_article(self, article, newsletter_date=None):
        if not self.is_covered(article.get("url"), article.get("title")):
            article["date_added"] = datetime.now().strftime("%Y-%m-%d")
            article["newsletters"] = [newsletter_date] if newsletter_date else []
            self.data["articles"].append(article)
            self.save()
            return True
        return False


# =============================================================================
# PREFERENCE LEARNER
# =============================================================================

class PreferenceLearner:
    def __init__(self, prefs_path="preferences.json"):
        self.prefs_path = BASE_DIR / prefs_path
        self.data = self._load()

    def _load(self):
        if self.prefs_path.exists():
            with open(self.prefs_path) as f:
                return json.load(f)
        return {"sources": {}, "topics": {}, "tags": {}, "title_keywords": {}}

    def get_selection_rate(self, category, key):
        if key not in self.data.get(category, {}):
            return 0.5
        stats = self.data[category][key]
        if stats["shown"] == 0:
            return 0.5
        return (stats["selected"] + 1) / (stats["shown"] + 2)

    def _extract_keywords(self, title):
        stopwords = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
                     'of', 'with', 'by', 'from', 'is', 'are', 'was', 'were', 'this', 'that'}
        words = []
        for word in title.lower().split():
            word = ''.join(c for c in word if c.isalnum())
            if word and len(word) > 2 and word not in stopwords:
                words.append(word)
        return words

    def score_article(self, article):
        scores = []
        weights = []
        source = article.get("source", "Unknown")
        scores.append(self.get_selection_rate("sources", source))
        weights.append(3)
        for topic in article.get("topics", []):
            scores.append(self.get_selection_rate("topics", topic))
            weights.append(2)
        for tag in article.get("tags", []):
            scores.append(self.get_selection_rate("tags", tag))
            weights.append(1.5)
        keywords = self._extract_keywords(article.get("title", ""))[:5]
        for word in keywords:
            scores.append(self.get_selection_rate("title_keywords", word))
            weights.append(1)
        if not scores:
            return 50
        return round((sum(s * w for s, w in zip(scores, weights)) / sum(weights)) * 100)


# =============================================================================
# NEWS FETCHER
# =============================================================================

class NewsFetcher:
    def __init__(self):
        self.session = requests.Session() if REQUESTS_AVAILABLE else None
        if self.session:
            self.session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })

    def fetch_rss(self, source_key, source_info):
        if not FEEDPARSER_AVAILABLE or not source_info.get("rss"):
            return []
        articles = []
        try:
            feed = feedparser.parse(source_info["rss"])
            cutoff = datetime.now() - timedelta(days=CONFIG["days_lookback"])
            for entry in feed.entries[:15]:
                pub_date = None
                if hasattr(entry, 'published_parsed') and entry.published_parsed:
                    pub_date = datetime(*entry.published_parsed[:6])
                elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                    pub_date = datetime(*entry.updated_parsed[:6])
                if pub_date and pub_date < cutoff:
                    continue
                article = {
                    "id": self._generate_id(entry.get("link", entry.get("title", ""))),
                    "title": entry.get("title", "").strip(),
                    "url": entry.get("link", ""),
                    "source": source_info["name"],
                    "date": pub_date.strftime("%Y-%m-%d") if pub_date else datetime.now().strftime("%Y-%m-%d"),
                    "summary": self._clean_summary(entry.get("summary", entry.get("description", ""))),
                    "topics": self._extract_topics(entry.get("title", "") + " " + entry.get("summary", "")),
                    "tags": [source_info["type"]],
                }
                articles.append(article)
        except Exception as e:
            print(f"  Error fetching {source_key}: {e}")
        return articles

    def _parse_date_from_text(self, text):
        """Try to parse a date from text like 'Jan 22, 2026' or 'Nov 24, 2025'."""
        import re
        # Match patterns like "Jan 22, 2026" or "Nov 24, 2025"
        patterns = [
            r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2}),?\s+(202\d)',
            r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(202\d)',
        ]
        months = {
            'Jan': 1, 'Feb': 2, 'Mar': 3, 'Apr': 4, 'May': 5, 'Jun': 6,
            'Jul': 7, 'Aug': 8, 'Sep': 9, 'Oct': 10, 'Nov': 11, 'Dec': 12,
            'January': 1, 'February': 2, 'March': 3, 'April': 4, 'May': 5, 'June': 6,
            'July': 7, 'August': 8, 'September': 9, 'October': 10, 'November': 11, 'December': 12,
        }
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                month_str, day, year = match.groups()
                try:
                    return datetime(int(year), months[month_str], int(day))
                except:
                    pass
        return None

    def _clean_anthropic_title(self, text):
        """Clean Anthropic title by removing date and category prefixes."""
        import re
        # Remove date patterns
        text = re.sub(r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+202\d', '', text)
        # Remove common category prefixes
        categories = ['Announcements', 'Product', 'Policy', 'Research', 'Case Study', 'Engineering']
        for cat in categories:
            text = text.replace(cat, '')
        # Clean up whitespace
        text = ' '.join(text.split()).strip()
        return text

    def scrape_anthropic(self, source_info):
        """Scrape Anthropic news page with date filtering."""
        if not BS4_AVAILABLE:
            return []
        articles = []
        cutoff = datetime.now() - timedelta(days=CONFIG["days_lookback"])

        try:
            resp = self.session.get(source_info["url"], timeout=15)
            soup = BeautifulSoup(resp.text, 'html.parser')

            for article_el in soup.select('a[href*="/news/"]')[:20]:
                href = article_el.get('href', '')
                if not href or href == '/news/' or '/news/#' in href:
                    continue

                raw_text = article_el.get_text(strip=True)
                if not raw_text or len(raw_text) < 10:
                    continue

                # Parse date from text - REQUIRE a valid date
                pub_date = self._parse_date_from_text(raw_text)
                if not pub_date:
                    continue  # Skip articles without parseable date
                if pub_date < cutoff:
                    continue  # Skip old articles

                # Clean the title
                title = self._clean_anthropic_title(raw_text)
                if not title or len(title) < 10:
                    continue

                url = href if href.startswith('http') else f"https://www.anthropic.com{href}"

                if any(a['url'] == url for a in articles):
                    continue

                articles.append({
                    "id": self._generate_id(url),
                    "title": title[:200],
                    "url": url,
                    "source": source_info["name"],
                    "date": pub_date.strftime("%Y-%m-%d"),
                    "summary": f"From Anthropic: {title[:150]}",
                    "topics": self._extract_topics(title),
                    "tags": [source_info["type"]],
                })
        except Exception as e:
            print(f"Error: {e}")
        return articles[:10]

    def _scrape_with_playwright(self, url, timeout=60000):
        """Helper to fetch page content with Playwright."""
        if not PLAYWRIGHT_AVAILABLE:
            return None
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    viewport={'width': 1920, 'height': 1080}
                )
                page = context.new_page()
                page.goto(url, wait_until="load", timeout=timeout)
                page.wait_for_timeout(4000)  # Wait for JS to render
                html = page.content()
                browser.close()
                return html
        except Exception as e:
            print(f"Error: {e}")
            return None

    def _clean_openai_title(self, text):
        """Clean OpenAI title by removing date and category suffixes."""
        import re
        # Remove date patterns like "Jan 23, 2026" or "Jan 22"
        text = re.sub(r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s*(202\d)?', '', text)
        # Remove common category suffixes
        categories = ['Engineering', 'Product', 'Research', 'Safety', 'Company', 'Global Affairs', 'Announcements']
        for cat in categories:
            text = text.replace(cat, '')
        return ' '.join(text.split()).strip()

    def scrape_openai(self, source_info):
        """Scrape OpenAI news page using Playwright with date filtering."""
        if not BS4_AVAILABLE:
            return []

        html = self._scrape_with_playwright(source_info["url"])
        if not html:
            return []

        articles = []
        cutoff = datetime.now() - timedelta(days=CONFIG["days_lookback"])
        soup = BeautifulSoup(html, 'html.parser')

        for link in soup.find_all('a', href=True):
            href = link.get('href', '')
            if '/index/' not in href:
                continue

            raw_text = link.get_text(strip=True)
            if not raw_text or len(raw_text) < 15:
                continue

            # Parse date from text - REQUIRE a valid date
            pub_date = self._parse_date_from_text(raw_text)
            if not pub_date:
                continue  # Skip articles without parseable date
            if pub_date < cutoff:
                continue  # Skip old articles

            # Clean the title
            title = self._clean_openai_title(raw_text)
            if not title or len(title) < 10 or len(title) > 200:
                continue

            url = href if href.startswith('http') else f"https://openai.com{href}"

            if any(a['url'] == url for a in articles):
                continue

            articles.append({
                "id": self._generate_id(url),
                "title": title,
                "url": url,
                "source": source_info["name"],
                "date": pub_date.strftime("%Y-%m-%d"),
                "summary": f"From OpenAI: {title[:150]}",
                "topics": self._extract_topics(title),
                "tags": [source_info["type"]],
            })
        return articles[:10]

    def scrape_deepmind(self, source_info):
        """Scrape Google DeepMind blog using Playwright."""
        if not PLAYWRIGHT_AVAILABLE or not BS4_AVAILABLE:
            return []

        articles = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
                    viewport={'width': 1920, 'height': 1080}
                )
                page = context.new_page()
                page.goto(source_info["url"], wait_until="load", timeout=60000)
                page.wait_for_timeout(4000)

                # Find all article cards and extract title + link
                cards = page.query_selector_all('article, [class*="card"]')
                for card in cards[:20]:
                    try:
                        # Get heading text
                        heading = card.query_selector('h2, h3')
                        if not heading:
                            continue
                        title = heading.inner_text().strip()
                        if not title or len(title) < 15:
                            continue
                        # Skip generic headings
                        if any(skip in title.lower() for skip in ['our mission', 'build with', 'our latest', 'unlocking']):
                            continue

                        # Get link
                        link = card.query_selector('a[href*="/blog/"]')
                        if not link:
                            continue
                        href = link.get_attribute('href')
                        if not href or href.rstrip('/') in ['/blog', '/discover/blog']:
                            continue

                        url = href if href.startswith('http') else f"https://deepmind.google{href}"

                        if any(a['url'] == url for a in articles):
                            continue

                        articles.append({
                            "id": self._generate_id(url),
                            "title": title,
                            "url": url,
                            "source": source_info["name"],
                            "date": datetime.now().strftime("%Y-%m-%d"),
                            "summary": f"Research from DeepMind: {title[:120]}",
                            "topics": self._extract_topics(title),
                            "tags": [source_info["type"]],
                        })
                    except:
                        continue

                browser.close()
        except Exception as e:
            print(f"Error: {e}")
        return articles[:10]

    def _generate_id(self, text):
        hash_str = hashlib.md5(text.encode()).hexdigest()[:8]
        return f"article-{hash_str}"

    def _clean_summary(self, text):
        if BS4_AVAILABLE:
            soup = BeautifulSoup(text, 'html.parser')
            text = soup.get_text()
        text = text.strip()[:350]
        if len(text) == 350:
            text = text.rsplit(' ', 1)[0] + '...'
        return text

    def _extract_topics(self, text):
        topic_keywords = {
            'healthcare': ['health', 'medical', 'clinical', 'hospital', 'patient'],
            'enterprise': ['enterprise', 'business', 'company', 'corporate'],
            'agents': ['agent', 'agentic', 'autonomous', 'workflow'],
            'models': ['model', 'llm', 'gpt', 'claude', 'gemini', 'mistral'],
            'robotics': ['robot', 'robotics', 'humanoid'],
            'voice': ['voice', 'speech', 'audio', 'tts'],
            'coding': ['code', 'coding', 'programming', 'developer'],
            'safety': ['safety', 'alignment', 'ethics'],
            'research': ['research', 'paper', 'study', 'arxiv'],
            'open-source': ['open source', 'open-source', 'hugging face'],
            'infrastructure': ['infrastructure', 'data center', 'gpu', 'chip'],
            'trends': ['trend', 'future', 'prediction', '2026'],
        }
        text_lower = text.lower()
        found = []
        for topic, keywords in topic_keywords.items():
            if any(kw in text_lower for kw in keywords):
                found.append(topic)
        return found[:4]

    def fetch_all(self):
        all_articles = []
        print("\nFetching news from sources...")

        for key, source in NEWS_SOURCES.items():
            print(f"  {source['name']}...", end=" ", flush=True)

            # Try scraping first
            if source.get("scrape"):
                scrape_method = getattr(self, f"scrape_{source['scrape']}", None)
                if scrape_method:
                    articles = scrape_method(source)
                    print(f"{len(articles)} articles")
                    all_articles.extend(articles)
                    continue

            # Fall back to RSS
            if source.get("rss"):
                articles = self.fetch_rss(key, source)
                print(f"{len(articles)} articles")
                all_articles.extend(articles)
            else:
                print("skipped (no method)")

        return all_articles


# =============================================================================
# GET IMAGE FOR ARTICLE
# =============================================================================

def get_article_image(article):
    """Get the best image URL for an article based on source and topics."""
    # Try source-specific image first
    source = article.get("source", "")
    if source in SOURCE_IMAGES:
        return SOURCE_IMAGES[source]

    # Try topic-based image
    topics = article.get("topics", [])
    for topic in topics:
        if topic in TOPIC_IMAGES:
            return TOPIC_IMAGES[topic]

    return TOPIC_IMAGES["default"]


# =============================================================================
# GENERATE REVIEW PAGE
# =============================================================================

def generate_review_page(articles):
    """Generate an interactive main page for article selection, grouped by source."""
    today = datetime.now()
    date_str = today.strftime("%Y-%m-%d")
    display_date = today.strftime("%B %d, %Y")
    week_num = today.isocalendar()[1]

    # Score articles
    learner = PreferenceLearner()
    for article in articles:
        article["preference_score"] = learner.score_article(article)

    # Group articles by source
    sources_order = ["Anthropic", "OpenAI", "Google DeepMind", "Google AI Blog",
                     "TechCrunch AI", "MIT Technology Review", "Wired AI",
                     "Ars Technica AI", "HuggingFace", "The Verge AI", "VentureBeat AI"]

    articles_by_source = {}
    for article in articles:
        source = article.get("source", "Other")
        if source not in articles_by_source:
            articles_by_source[source] = []
        articles_by_source[source].append(article)

    # Sort articles within each source by score
    for source in articles_by_source:
        articles_by_source[source].sort(key=lambda x: x["preference_score"], reverse=True)

    # Order sources: prioritize known sources, then others
    ordered_sources = []
    for s in sources_order:
        if s in articles_by_source:
            ordered_sources.append(s)
    for s in articles_by_source:
        if s not in ordered_sources:
            ordered_sources.append(s)

    # Get unique tags for filters
    all_tags = set()
    for a in articles:
        all_tags.update(a.get("topics", []))

    filter_buttons = '\n'.join([
        f'<button class="filter-btn" data-filter="{tag}">{tag.title()}</button>'
        for tag in sorted(all_tags)[:8]
    ])

    # Source filter buttons
    source_buttons = '\n'.join([
        f'<button class="source-btn" data-source="{source}">{source} ({len(articles_by_source[source])})</button>'
        for source in ordered_sources
    ])

    # Generate article sections by source
    source_sections = []
    for source in ordered_sources:
        source_articles = articles_by_source[source]
        cards_html = []
        for article in source_articles:
            tags_html = ''.join([f'<span class="tag">{t}</span>' for t in article.get("topics", [])])
            score = article.get("preference_score", 50)
            score_class = "high" if score >= 60 else "medium" if score >= 45 else "low"

            card = f'''
                <div class="article-card" data-id="{article['id']}" data-source="{source}" data-tags="{','.join(article.get('topics', []))}">
                    <div class="card-header">
                        <span class="article-date">{article['date']}</span>
                        <span class="score-badge {score_class}">{score}%</span>
                    </div>
                    <h3 class="article-title">{article['title']}</h3>
                    <p class="article-summary">{article['summary']}</p>
                    <div class="article-tags">{tags_html}</div>
                    <a href="{article['url']}" class="article-link" target="_blank" onclick="event.stopPropagation()">Read article &rarr;</a>
                </div>'''
            cards_html.append(card)

        section = f'''
        <div class="source-section" data-source="{source}">
            <div class="source-header">
                <h2 class="source-title">{source}</h2>
                <span class="source-count">{len(source_articles)} articles</span>
                <button class="select-all-btn" onclick="selectAllFromSource('{source}')">Select All</button>
            </div>
            <div class="articles">
                {''.join(cards_html)}
            </div>
        </div>'''
        source_sections.append(section)

    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Latest AI News - AI AI Corner</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: #0f0f0f;
            color: #ffffff;
            line-height: 1.6;
            padding: 40px 20px;
        }}
        .container {{ max-width: 1400px; margin: 0 auto; }}
        {NAV_STYLES}
        .page-header {{ text-align: center; margin-bottom: 40px; }}
        .page-header h1 {{ font-size: 36px; font-weight: 700; margin-bottom: 8px; }}
        .page-header p {{ color: #888; }}
        .week-badge {{
            display: inline-block;
            background: linear-gradient(135deg, #4c9aff 0%, #a855f7 100%);
            padding: 6px 16px;
            border-radius: 20px;
            font-size: 14px;
            font-weight: 600;
            margin-bottom: 16px;
        }}
        .stats {{
            display: flex;
            justify-content: center;
            gap: 30px;
            margin-bottom: 30px;
            padding: 20px;
            background: #1a1a1a;
            border-radius: 12px;
        }}
        .stat {{ text-align: center; }}
        .stat-value {{ font-size: 32px; font-weight: 700; color: #4c9aff; }}
        .stat-label {{ font-size: 14px; color: #888; text-transform: uppercase; }}
        .instructions {{
            text-align: center;
            margin-bottom: 30px;
            padding: 16px;
            background: #1a2a1a;
            border: 1px solid #2a4a2a;
            border-radius: 8px;
            color: #8f8;
        }}
        .filters {{
            display: flex;
            justify-content: center;
            gap: 10px;
            margin-bottom: 30px;
            flex-wrap: wrap;
        }}
        .filter-btn {{
            background: #1a1a1a;
            border: 1px solid #333;
            color: #888;
            padding: 8px 16px;
            border-radius: 20px;
            cursor: pointer;
            font-size: 14px;
            transition: all 0.2s;
        }}
        .filter-btn:hover, .filter-btn.active {{
            background: #2a2a2a;
            color: #fff;
            border-color: #4c9aff;
        }}
        .articles {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(380px, 1fr));
            gap: 20px;
        }}
        .article-card {{
            background: #1a1a1a;
            border: 2px solid #333;
            border-radius: 12px;
            padding: 20px;
            cursor: pointer;
            transition: all 0.2s;
        }}
        .article-card:hover {{ border-color: #555; transform: translateY(-2px); }}
        .article-card.approved {{
            border-color: #4caf50;
            background: #1a2a1a;
        }}
        .article-card.approved::before {{
            content: "APPROVED";
            display: block;
            color: #4caf50;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.1em;
            margin-bottom: 10px;
        }}
        .card-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 12px;
        }}
        .article-source {{
            background: #2a2a2a;
            color: #888;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 12px;
        }}
        .article-date {{ color: #666; font-size: 12px; }}
        .score-badge {{
            margin-left: auto;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
        }}
        .score-badge.high {{ background: #1a3a1a; color: #4caf50; }}
        .score-badge.medium {{ background: #3a3a1a; color: #ffc107; }}
        .score-badge.low {{ background: #2a2a2a; color: #888; }}
        .article-title {{
            font-size: 17px;
            font-weight: 600;
            margin-bottom: 10px;
            line-height: 1.4;
        }}
        .article-summary {{
            color: #aaa;
            font-size: 14px;
            margin-bottom: 12px;
            line-height: 1.6;
        }}
        .article-tags {{
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin-bottom: 12px;
        }}
        .tag {{
            background: #1a1a2e;
            color: #4c9aff;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 11px;
            text-transform: uppercase;
        }}
        .article-link {{ color: #4c9aff; text-decoration: none; font-size: 13px; }}
        .article-link:hover {{ text-decoration: underline; }}
        .source-section {{
            margin-bottom: 50px;
        }}
        .source-header {{
            display: flex;
            align-items: center;
            gap: 16px;
            margin-bottom: 20px;
            padding-bottom: 16px;
            border-bottom: 2px solid #333;
        }}
        .source-title {{
            font-size: 24px;
            font-weight: 700;
            color: #fff;
        }}
        .source-count {{
            color: #888;
            font-size: 14px;
        }}
        .select-all-btn {{
            margin-left: auto;
            background: #2a2a2a;
            border: 1px solid #444;
            color: #aaa;
            padding: 6px 14px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 13px;
            transition: all 0.2s;
        }}
        .select-all-btn:hover {{
            background: #3a3a3a;
            color: #fff;
            border-color: #4c9aff;
        }}
        .source-filters {{
            display: flex;
            justify-content: center;
            gap: 10px;
            margin-bottom: 30px;
            flex-wrap: wrap;
        }}
        .source-btn {{
            background: #1a1a1a;
            border: 1px solid #333;
            color: #888;
            padding: 8px 14px;
            border-radius: 20px;
            cursor: pointer;
            font-size: 13px;
            transition: all 0.2s;
        }}
        .source-btn:hover, .source-btn.active {{
            background: #2a2a2a;
            color: #fff;
            border-color: #a855f7;
        }}
        .action-bar {{
            position: fixed;
            bottom: 0;
            left: 0;
            right: 0;
            background: #1a1a1a;
            border-top: 1px solid #333;
            padding: 16px 20px;
            display: flex;
            justify-content: center;
            align-items: center;
            gap: 20px;
            z-index: 100;
        }}
        .action-bar .selected-count {{
            color: #4caf50;
            font-weight: 600;
        }}
        .action-btn {{
            background: #4c9aff;
            color: #fff;
            border: none;
            padding: 12px 24px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 600;
            transition: all 0.2s;
        }}
        .action-btn:hover {{ background: #3a8aef; }}
        .action-btn.generate {{ background: #10b981; }}
        .action-btn.generate:hover {{ background: #059669; }}
        .action-btn:disabled {{ background: #333; color: #666; cursor: not-allowed; }}
        .command-output {{
            background: #0a0a0a;
            padding: 12px;
            border-radius: 6px;
            font-family: monospace;
            font-size: 12px;
            color: #10b981;
            max-width: 500px;
            word-break: break-all;
        }}
        .modal {{
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: rgba(0,0,0,0.8);
            z-index: 200;
            align-items: center;
            justify-content: center;
        }}
        .modal.active {{ display: flex; }}
        .modal-content {{
            background: #1a1a1a;
            border-radius: 12px;
            padding: 30px;
            max-width: 600px;
            width: 90%;
        }}
        .modal h3 {{ margin-bottom: 20px; }}
        .modal-close {{
            float: right;
            background: none;
            border: none;
            color: #888;
            font-size: 24px;
            cursor: pointer;
        }}
        body {{ padding-bottom: 100px; }}
        @media (max-width: 600px) {{
            .articles {{ grid-template-columns: 1fr; }}
            .stats {{ flex-direction: column; gap: 16px; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        {get_nav_html("news")}
        <header class="page-header">
            <div class="week-badge">Week {week_num} - {today.strftime("%B %Y")}</div>
            <h1>Latest AI News</h1>
            <p>{display_date} | Click articles to select for newsletter</p>
        </header>

        <div class="stats">
            <div class="stat">
                <div class="stat-value" id="approved-count">0</div>
                <div class="stat-label">Selected</div>
            </div>
            <div class="stat">
                <div class="stat-value" id="pending-count">{len(articles)}</div>
                <div class="stat-label">Available</div>
            </div>
            <div class="stat">
                <div class="stat-value" id="total-count">{len(articles)}</div>
                <div class="stat-label">Total</div>
            </div>
        </div>

        <div class="instructions">
            Click articles to select them. Use "Select All" to quickly pick all articles from a source.
        </div>

        <div class="source-filters">
            <button class="source-btn active" data-source="all">All Sources</button>
            {source_buttons}
        </div>

        <div id="source-sections">
            {''.join(source_sections)}
        </div>
    </div>

    <div class="action-bar">
        <span class="selected-count"><span id="selected-num">0</span> articles selected</span>
        <button class="action-btn generate" id="generate-btn" onclick="showGenerateCommand()" disabled>Generate &amp; Send Newsletter</button>
    </div>

    <div class="modal" id="command-modal">
        <div class="modal-content">
            <button class="modal-close" onclick="closeModal()">&times;</button>
            <h3 id="modal-title">Generate &amp; Send Newsletter</h3>
            <p style="color: #aaa; margin-bottom: 16px;">Run this command to generate the newsletter and send it to subscribers:</p>
            <div class="command-output" id="command-text"></div>
            <p style="color: #666; font-size: 12px; margin-top: 12px;">Newsletter will be sent to: lena@gervo.ai, Thordur@gervi.ai</p>
            <button class="action-btn" style="margin-top: 16px;" onclick="copyCommand()">Copy to Clipboard</button>
        </div>
    </div>

    <script>
        const approvedArticles = new Set();

        document.querySelectorAll('.article-card').forEach(card => {{
            card.addEventListener('click', () => {{
                const id = card.dataset.id;
                if (approvedArticles.has(id)) {{
                    approvedArticles.delete(id);
                    card.classList.remove('approved');
                }} else {{
                    approvedArticles.add(id);
                    card.classList.add('approved');
                }}
                updateStats();
            }});
        }});

        function updateStats() {{
            const count = approvedArticles.size;
            document.getElementById('approved-count').textContent = count;
            document.getElementById('selected-num').textContent = count;
            document.getElementById('pending-count').textContent =
                document.querySelectorAll('.article-card').length - count;
            document.getElementById('generate-btn').disabled = count === 0;
        }}

        function showGenerateCommand() {{
            const ids = Array.from(approvedArticles).join(' ');
            if (!ids) {{
                alert('Select some articles first!');
                return;
            }}
            document.getElementById('modal-title').textContent = 'Generate & Send Newsletter';
            document.getElementById('command-text').textContent =
                `python3 automate_newsletter.py --generate ${{ids}}`;
            document.getElementById('command-modal').classList.add('active');
        }}

        function closeModal() {{
            document.getElementById('command-modal').classList.remove('active');
        }}

        function copyCommand() {{
            const text = document.getElementById('command-text').textContent;
            navigator.clipboard.writeText(text);
            alert('Copied to clipboard!');
        }}

        // Select all articles from a source
        function selectAllFromSource(source) {{
            document.querySelectorAll(`.article-card[data-source="${{source}}"]`).forEach(card => {{
                if (!approvedArticles.has(card.dataset.id)) {{
                    approvedArticles.add(card.dataset.id);
                    card.classList.add('approved');
                }}
            }});
            updateStats();
        }}

        // Source filter functionality
        document.querySelectorAll('.source-btn').forEach(btn => {{
            btn.addEventListener('click', () => {{
                document.querySelectorAll('.source-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                const source = btn.dataset.source;
                document.querySelectorAll('.source-section').forEach(section => {{
                    if (source === 'all') {{
                        section.style.display = 'block';
                    }} else {{
                        section.style.display = section.dataset.source === source ? 'block' : 'none';
                    }}
                }});
            }});
        }});

        // Close modal on escape
        document.addEventListener('keydown', (e) => {{
            if (e.key === 'Escape') closeModal();
        }});
    </script>
</body>
</html>'''

    # Ensure site directory exists
    SITE_DIR.mkdir(exist_ok=True)

    # Save as main page (index.html) in site directory
    output_path = SITE_DIR / "index.html"
    output_path.write_text(html)

    # Save fetched articles for later use
    CONFIG["fetched_articles_file"].write_text(json.dumps({
        "date": date_str,
        "articles": {a["id"]: a for a in articles}
    }, indent=2))

    return str(output_path)


# =============================================================================
# GENERATE NEWSLETTER WITH IMAGES
# =============================================================================

def generate_newsletter(article_ids):
    """Generate newsletter HTML with images from selected article IDs."""
    # Load fetched articles
    if not CONFIG["fetched_articles_file"].exists():
        print("Error: No fetched articles found. Run without --generate first.")
        return None

    data = json.loads(CONFIG["fetched_articles_file"].read_text())
    all_articles = data.get("articles", {})

    # Get selected articles
    articles = []
    for aid in article_ids:
        if aid in all_articles:
            articles.append(all_articles[aid])
        else:
            print(f"Warning: Article '{aid}' not found, skipping")

    if not articles:
        print("No valid articles found.")
        return None

    today = datetime.now().strftime("%Y-%m-%d")
    display_date = datetime.now().strftime("%B %d, %Y")

    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>This Week in AI - {display_date}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: #0a0a0a;
            color: #ffffff;
            line-height: 1.6;
        }}
        .container {{ max-width: 680px; margin: 0 auto; padding: 40px 20px; }}
        .header {{
            text-align: center;
            margin-bottom: 60px;
            padding-bottom: 40px;
            border-bottom: 1px solid #222;
        }}
        .header h1 {{ font-size: 42px; font-weight: 700; letter-spacing: -0.03em; margin-bottom: 12px; }}
        .header .date {{ color: #888; font-size: 16px; }}
        .article {{
            margin-bottom: 60px;
            padding-bottom: 60px;
            border-bottom: 1px solid #222;
        }}
        .article:last-child {{ border-bottom: none; }}
        .article-image {{
            width: 100%;
            height: 320px;
            object-fit: cover;
            border-radius: 12px;
            margin-bottom: 24px;
        }}
        .article-meta {{
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 16px;
        }}
        .source-badge {{
            background: #1a1a1a;
            color: #888;
            padding: 6px 12px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: 500;
        }}
        .article-date {{ color: #666; font-size: 13px; }}
        .article h2 {{
            font-size: 28px;
            font-weight: 600;
            letter-spacing: -0.02em;
            margin-bottom: 16px;
            line-height: 1.3;
        }}
        .article h2 a {{ color: #ffffff; text-decoration: none; }}
        .article h2 a:hover {{ color: #4c9aff; }}
        .article-summary {{
            color: #aaa;
            font-size: 17px;
            margin-bottom: 20px;
            line-height: 1.7;
        }}
        .tags {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 20px;
        }}
        .tag {{
            background: #1a1a2e;
            color: #4c9aff;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        .read-more {{ color: #4c9aff; text-decoration: none; font-size: 15px; font-weight: 500; }}
        .read-more:hover {{ text-decoration: underline; }}
        .footer {{
            text-align: center;
            padding-top: 40px;
            color: #666;
            font-size: 14px;
        }}
        .footer a {{ color: #4c9aff; text-decoration: none; }}
        @media (max-width: 600px) {{
            .header h1 {{ font-size: 32px; }}
            .article h2 {{ font-size: 24px; }}
            .article-image {{ height: 200px; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <header class="header">
            <h1>This Week in AI</h1>
            <p class="date">{display_date}</p>
        </header>
        <main>
'''

    for article in articles:
        image_url = get_article_image(article)
        tags_html = "".join([f'<span class="tag">{t}</span>' for t in article.get("topics", [])])

        html += f'''
            <article class="article">
                <img class="article-image" src="{image_url}" alt="{article['title']}" loading="lazy">
                <div class="article-meta">
                    <span class="source-badge">{article['source']}</span>
                    <span class="article-date">{article['date']}</span>
                </div>
                <h2><a href="{article['url']}" target="_blank">{article['title']}</a></h2>
                <p class="article-summary">{article['summary']}</p>
                <div class="tags">{tags_html}</div>
                <a href="{article['url']}" class="read-more" target="_blank">Read article &rarr;</a>
            </article>
'''

    html += '''
        </main>
        <footer class="footer">
            <p>Curated with care by AI AI Corner</p>
            <p style="margin-top: 8px;">
                <a href="#">Unsubscribe</a> &middot;
                <a href="#">View in browser</a>
            </p>
        </footer>
    </div>
</body>
</html>
'''

    # Ensure site directories exist
    SITE_DIR.mkdir(exist_ok=True)
    output_dir = SITE_DIR / "newsletters"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / f"ai-newsletter-{today}.html"
    output_path.write_text(html)

    # Also save to root newsletters folder for backward compatibility
    root_newsletter_dir = BASE_DIR / "newsletters"
    root_newsletter_dir.mkdir(exist_ok=True)
    (root_newsletter_dir / f"ai-newsletter-{today}.html").write_text(html)

    # Add to archive
    archive = ArticleArchive()
    for article in articles:
        archive.add_article(article, today)

    print(f"\nNewsletter generated: {output_path}")
    print(f"Added {len(articles)} articles to archive.")

    # Auto-send the newsletter
    if CONFIG["email"]["to_emails"]:
        print("\nAuto-sending newsletter...")
        send_latest_newsletter()
    else:
        print("\nEmail not configured. Add EMAIL_FROM, EMAIL_PASSWORD, EMAIL_TO to .env to enable auto-send.")

    return str(output_path)


# =============================================================================
# ARCHIVE GENERATION
# =============================================================================

def generate_monthly_archive():
    """Generate monthly archive pages from article_archive.json."""
    archive = ArticleArchive()
    articles = archive.data.get("articles", [])

    if not articles:
        print("No articles in archive.")
        return None

    # Group articles by month
    articles_by_month = {}
    for article in articles:
        date_str = article.get("date_added", article.get("date", ""))
        if not date_str:
            continue
        try:
            date = datetime.strptime(date_str, "%Y-%m-%d")
            month_key = date.strftime("%Y-%m")  # e.g., "2026-01"
            if month_key not in articles_by_month:
                articles_by_month[month_key] = []
            articles_by_month[month_key].append(article)
        except:
            continue

    if not articles_by_month:
        print("No dated articles found.")
        return None

    # Create site and archive directories
    SITE_DIR.mkdir(exist_ok=True)
    archive_dir = SITE_DIR / "archive"
    archive_dir.mkdir(exist_ok=True)

    generated_pages = []

    # Generate page for each month
    for month_key in sorted(articles_by_month.keys(), reverse=True):
        month_articles = articles_by_month[month_key]
        month_articles.sort(key=lambda x: x.get("date_added", x.get("date", "")), reverse=True)

        date_obj = datetime.strptime(month_key, "%Y-%m")
        month_name = date_obj.strftime("%B %Y")  # e.g., "January 2026"
        filename = date_obj.strftime("%Y-%m") + ".html"  # e.g., "2026-01.html"

        # Group by source within month
        by_source = {}
        for a in month_articles:
            source = a.get("source", "Other")
            if source not in by_source:
                by_source[source] = []
            by_source[source].append(a)

        # Generate HTML with navigation (links go up one level from archive/)
        nav_html = get_nav_html("archive").replace('href="index.html"', 'href="../index.html"').replace('href="archive/', 'href="').replace('href="backlog.html"', 'href="../backlog.html"')

        html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI News Archive - {month_name}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #0a0a0a 0%, #1a1a2e 100%);
            color: #ffffff;
            min-height: 100vh;
            line-height: 1.6;
        }}
        .container {{ max-width: 1200px; margin: 0 auto; padding: 40px 20px; }}
        {NAV_STYLES}
        .page-header {{
            text-align: center;
            margin-bottom: 50px;
            padding-bottom: 30px;
            border-bottom: 1px solid #333;
        }}
        .page-header h1 {{ font-size: 36px; font-weight: 700; margin-bottom: 8px; }}
        .page-header p {{ color: #888; }}
        .stats {{
            display: flex;
            justify-content: center;
            gap: 40px;
            margin-bottom: 40px;
        }}
        .stat {{ text-align: center; }}
        .stat-value {{ font-size: 36px; font-weight: 700; color: #4c9aff; }}
        .stat-label {{ color: #888; font-size: 14px; text-transform: uppercase; }}
        .source-section {{ margin-bottom: 50px; }}
        .source-header {{
            display: flex;
            align-items: center;
            gap: 16px;
            margin-bottom: 20px;
            padding-bottom: 12px;
            border-bottom: 2px solid #333;
        }}
        .source-title {{ font-size: 22px; font-weight: 600; }}
        .source-count {{ color: #888; font-size: 14px; }}
        .articles {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(350px, 1fr)); gap: 20px; }}
        .article-card {{
            background: #1a1a1a;
            border: 1px solid #333;
            border-radius: 12px;
            padding: 20px;
            transition: all 0.2s;
        }}
        .article-card:hover {{ border-color: #4c9aff; transform: translateY(-2px); }}
        .article-date {{ color: #666; font-size: 12px; margin-bottom: 8px; }}
        .article-title {{
            font-size: 16px;
            font-weight: 600;
            margin-bottom: 10px;
            line-height: 1.4;
        }}
        .article-title a {{ color: #fff; text-decoration: none; }}
        .article-title a:hover {{ color: #4c9aff; }}
        .article-summary {{ color: #aaa; font-size: 14px; line-height: 1.5; }}
        .tags {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }}
        .tag {{
            background: #1a1a2e;
            color: #4c9aff;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            text-transform: uppercase;
        }}
        footer {{ text-align: center; padding-top: 40px; color: #666; font-size: 14px; }}
        @media (max-width: 600px) {{
            .articles {{ grid-template-columns: 1fr; }}
            .stats {{ flex-direction: column; gap: 20px; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        {nav_html}
        <header class="page-header">
            <h1>AI News Archive</h1>
            <p>{month_name}</p>
        </header>

        <div class="stats">
            <div class="stat">
                <div class="stat-value">{len(month_articles)}</div>
                <div class="stat-label">Articles</div>
            </div>
            <div class="stat">
                <div class="stat-value">{len(by_source)}</div>
                <div class="stat-label">Sources</div>
            </div>
        </div>
'''

        for source in sorted(by_source.keys()):
            source_articles = by_source[source]
            html += f'''
        <div class="source-section">
            <div class="source-header">
                <h2 class="source-title">{source}</h2>
                <span class="source-count">{len(source_articles)} articles</span>
            </div>
            <div class="articles">
'''
            for article in source_articles:
                tags_html = ''.join([f'<span class="tag">{t}</span>' for t in article.get("topics", [])[:3]])
                summary = article.get("summary", "")[:150]
                if len(article.get("summary", "")) > 150:
                    summary += "..."

                html += f'''
                <div class="article-card">
                    <div class="article-date">{article.get("date_added", article.get("date", ""))}</div>
                    <h3 class="article-title"><a href="{article.get("url", "#")}" target="_blank">{article.get("title", "Untitled")}</a></h3>
                    <p class="article-summary">{summary}</p>
                    <div class="tags">{tags_html}</div>
                </div>
'''
            html += '''
            </div>
        </div>
'''

        html += '''
        <footer>
            <p>AI AI Corner - News Archive</p>
        </footer>
    </div>
</body>
</html>
'''

        # Save the page
        page_path = archive_dir / filename
        page_path.write_text(html)
        generated_pages.append((month_key, filename, len(month_articles)))
        print(f"  Generated: {filename} ({len(month_articles)} articles)")

    # Generate index page
    generate_archive_index(generated_pages, archive_dir)

    return archive_dir


def generate_archive_index(pages, archive_dir):
    """Generate the main archive index page."""
    # Navigation (links go up one level from archive/)
    nav_html = get_nav_html("archive").replace('href="index.html"', 'href="../index.html"').replace('href="archive/', 'href="').replace('href="backlog.html"', 'href="../backlog.html"')

    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI News Archive - AI AI Corner</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #0a0a0a 0%, #1a1a2e 100%);
            color: #ffffff;
            min-height: 100vh;
            line-height: 1.6;
        }}
        .container {{ max-width: 800px; margin: 0 auto; padding: 60px 20px; }}
        {NAV_STYLES}
        .page-header {{
            text-align: center;
            margin-bottom: 60px;
        }}
        .page-header h1 {{
            font-size: 48px;
            font-weight: 700;
            letter-spacing: -0.03em;
            margin-bottom: 16px;
            background: linear-gradient(135deg, #4c9aff 0%, #a855f7 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }}
        .page-header p {{ color: #888; font-size: 18px; }}
        .months {{ display: flex; flex-direction: column; gap: 16px; }}
        .month-card {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: #1a1a1a;
            border: 1px solid #333;
            border-radius: 12px;
            padding: 24px 30px;
            text-decoration: none;
            color: #fff;
            transition: all 0.2s;
        }}
        .month-card:hover {{
            border-color: #4c9aff;
            transform: translateX(8px);
        }}
        .month-name {{ font-size: 22px; font-weight: 600; }}
        .month-count {{
            background: #2a2a3a;
            color: #4c9aff;
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 14px;
            font-weight: 500;
        }}
        footer {{
            text-align: center;
            margin-top: 60px;
            padding-top: 30px;
            border-top: 1px solid #333;
            color: #666;
        }}
        footer a {{ color: #4c9aff; text-decoration: none; }}
    </style>
</head>
<body>
    <div class="container">
        {nav_html}
        <header class="page-header">
            <h1>AI News Archive</h1>
            <p>Curated AI news from the cutting edge</p>
        </header>

        <div class="months">
'''

    total_articles = 0
    for month_key, filename, count in pages:
        date_obj = datetime.strptime(month_key, "%Y-%m")
        month_name = date_obj.strftime("%B %Y")
        total_articles += count
        html += f'''
            <a href="{filename}" class="month-card">
                <span class="month-name">{month_name}</span>
                <span class="month-count">{count} articles</span>
            </a>
'''

    html += f'''
        </div>

        <footer>
            <p>Total: {total_articles} articles archived</p>
            <p style="margin-top: 8px;">Powered by <a href="#">AI AI Corner</a></p>
        </footer>
    </div>
</body>
</html>
'''

    index_path = archive_dir / "index.html"
    index_path.write_text(html)
    print(f"  Generated: index.html")


def deploy_to_github(repo_name=None):
    """Deploy entire site to GitHub Pages."""
    if not SITE_DIR.exists() or not (SITE_DIR / "index.html").exists():
        print("No site found. Run the script without arguments first to generate the site.")
        return False

    # Check if git is available
    import subprocess

    # Initialize git repo in site folder if needed
    git_dir = SITE_DIR / ".git"
    if not git_dir.exists():
        print("Initializing git repository...")
        subprocess.run(["git", "init"], cwd=SITE_DIR, capture_output=True)
        subprocess.run(["git", "branch", "-M", "main"], cwd=SITE_DIR, capture_output=True)

    # Get repo name from env or argument
    repo = repo_name or os.environ.get("GITHUB_REPO", "")
    if not repo:
        print("\nGitHub repo not configured.")
        print("Set GITHUB_REPO in .env or pass as argument:")
        print("  python automate_newsletter.py --deploy username/repo-name")
        print("\nOr add to .env:")
        print("  GITHUB_REPO=username/ai-news-archive")
        return False

    # Check if remote exists
    result = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        cwd=SITE_DIR,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        # Add remote
        remote_url = f"git@github.com:{repo}.git"
        print(f"Adding remote: {remote_url}")
        subprocess.run(["git", "remote", "add", "origin", remote_url], cwd=SITE_DIR)

    # Add all files
    subprocess.run(["git", "add", "-A"], cwd=SITE_DIR)

    # Commit
    today = datetime.now().strftime("%Y-%m-%d %H:%M")
    result = subprocess.run(
        ["git", "commit", "-m", f"Update site - {today}"],
        cwd=SITE_DIR,
        capture_output=True,
        text=True
    )

    if "nothing to commit" in result.stdout + result.stderr:
        print("No changes to commit.")
    else:
        print("Changes committed.")

    # Push
    print(f"Pushing to GitHub ({repo})...")
    result = subprocess.run(
        ["git", "push", "-u", "origin", "main"],
        cwd=SITE_DIR,
        capture_output=True,
        text=True
    )

    if result.returncode == 0:
        print(f"\nDeployed successfully!")
        print(f"Enable GitHub Pages in repo settings, then visit:")
        print(f"  https://{repo.split('/')[0]}.github.io/{repo.split('/')[1]}/")
        return True
    else:
        print(f"Push failed: {result.stderr}")
        print("\nMake sure:")
        print("  1. The repo exists on GitHub")
        print("  2. You have push access")
        print("  3. SSH keys are configured")
        return False


# =============================================================================
# BACKLOG PAGE GENERATION
# =============================================================================

def generate_backlog_page():
    """Copy and integrate the backlog page into the site with navigation."""
    source_path = BASE_DIR / "ai-demo-backlog.html"
    if not source_path.exists():
        print("Warning: ai-demo-backlog.html not found, skipping backlog page.")
        return None

    # Read the original backlog HTML
    html = source_path.read_text()

    # Create navigation for backlog page
    nav_html = get_nav_html("backlog")

    # Insert navigation after <body> and before the container
    # Also add the nav styles to the existing styles
    html = html.replace(
        '</style>\n</head>',
        f'''{NAV_STYLES}
    </style>
</head>'''
    )

    html = html.replace(
        '<div class="container">',
        f'''<div class="container">
        {nav_html}'''
    )

    # Ensure site directory exists
    SITE_DIR.mkdir(exist_ok=True)

    # Save to site directory
    output_path = SITE_DIR / "backlog.html"
    output_path.write_text(html)
    print(f"  Generated: backlog.html")

    return output_path


# =============================================================================
# EMAIL SENDER
# =============================================================================

def send_latest_newsletter():
    """Send the most recent newsletter via email."""
    newsletters_dir = BASE_DIR / "newsletters"
    if not newsletters_dir.exists():
        print("No newsletters found.")
        return False

    newsletters = sorted(newsletters_dir.glob("ai-newsletter-*.html"), reverse=True)
    if not newsletters:
        print("No newsletters found.")
        return False

    latest = newsletters[0]
    print(f"Sending: {latest.name}")

    cfg = CONFIG["email"]
    if not cfg["from_email"] or not cfg["password"] or not cfg["to_emails"]:
        print("\nEmail not configured. Add to .env:")
        print("  EMAIL_FROM=your@gmail.com")
        print("  EMAIL_PASSWORD=your-app-password")
        print("  EMAIL_TO=recipient1@example.com,recipient2@example.com")
        return False

    html_content = latest.read_text()
    today = datetime.now().strftime("%B %d, %Y")
    subject = f"This Week in AI - {today}"

    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = f"{cfg['from_name']} <{cfg['from_email']}>"
    msg['To'] = ", ".join(cfg["to_emails"])

    msg.attach(MIMEText("View this newsletter in an HTML-capable email client.", 'plain'))
    msg.attach(MIMEText(html_content, 'html'))

    try:
        print(f"Sending to {len(cfg['to_emails'])} recipient(s)...")
        with smtplib.SMTP(cfg["smtp_server"], cfg["smtp_port"]) as server:
            server.starttls()
            server.login(cfg["from_email"], cfg["password"])
            server.sendmail(cfg["from_email"], cfg["to_emails"], msg.as_string())
        print("Email sent successfully!")
        return True
    except Exception as e:
        print(f"Email error: {e}")
        return False


# =============================================================================
# MAIN
# =============================================================================

def main():
    if not REQUESTS_AVAILABLE:
        print("Error: requests package required. Run: pip install requests")
        sys.exit(1)

    args = sys.argv[1:]

    if "--help" in args or "-h" in args:
        print(__doc__)
        sys.exit(0)

    if "--send" in args:
        send_latest_newsletter()
        return

    if "--archive" in args:
        print("=" * 60)
        print("Generating Monthly Archive")
        print("=" * 60)
        archive_dir = generate_monthly_archive()
        if archive_dir:
            print(f"\nArchive generated at: {archive_dir}")
            # Also generate backlog page
            generate_backlog_page()
            if sys.platform == "darwin":
                os.system(f"open '{archive_dir / 'index.html'}'")
        return

    if "--deploy" in args:
        print("=" * 60)
        print("Deploying to GitHub Pages")
        print("=" * 60)
        # Check for repo argument
        idx = args.index("--deploy")
        repo = args[idx + 1] if idx + 1 < len(args) and not args[idx + 1].startswith("-") else None
        deploy_to_github(repo)
        return

    if "--generate" in args:
        idx = args.index("--generate")
        article_ids = args[idx + 1:]
        if not article_ids:
            print("Error: Provide article IDs after --generate")
            print("Usage: python automate_newsletter.py --generate article-id-1 article-id-2")
            sys.exit(1)
        path = generate_newsletter(article_ids)
        if path and sys.platform == "darwin":
            os.system(f"open '{path}'")
        return

    # Default: fetch and generate full site
    print("=" * 60)
    print("AI AI Corner - Building Site")
    print("=" * 60)

    fetcher = NewsFetcher()
    articles = fetcher.fetch_all()
    print(f"\nTotal articles fetched: {len(articles)}")

    if not articles:
        print("No articles found.")
        return

    # Filter already covered
    archive = ArticleArchive()
    new_articles = [a for a in articles if not archive.is_covered(a.get("url"), a.get("title"))]
    print(f"New articles (not in archive): {len(new_articles)}")

    if not new_articles:
        print("All articles already covered.")
        return

    # Generate main page (latest news)
    print("\nGenerating site...")
    print("  Generating: index.html (latest news)")
    path = generate_review_page(new_articles)

    # Generate backlog page
    generate_backlog_page()

    # Generate archive if articles exist in archive
    if archive.data.get("articles"):
        print("\nGenerating archive pages...")
        generate_monthly_archive()

    print(f"\nSite generated at: {SITE_DIR}")
    print("\nNext steps:")
    print("  1. Open the site and select articles for the newsletter")
    print("  2. Run the generate command shown in the modal")
    print("  3. Deploy with: python automate_newsletter.py --deploy")

    if sys.platform == "darwin":
        os.system(f"open '{path}'")


if __name__ == "__main__":
    main()
