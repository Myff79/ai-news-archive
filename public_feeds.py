"""Collect news and research from public sources for the weekly reading list."""
import hashlib
import json
import re
from datetime import datetime, timedelta

import feedparser
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


NEWS_SOURCES = {
    # === COMPANY BLOGS (require scraping) ===
    "anthropic": {
        "name": "Anthropic",
        "url": "https://www.anthropic.com/news",
        "type": "company",
        "scrape": "anthropic"
    },
    "anthropic-research": {
        "name": "Anthropic Research",
        "url": "https://www.anthropic.com/research",
        "type": "research",
        "scrape": "anthropic_research",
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
    },
    "huggingface-papers": {
        "name": "HuggingFace Papers",
        "url": "https://huggingface.co/papers?q=arXiv",
        "type": "research",
        "scrape": "huggingface_papers"
    }
}


class NewsFetcher:
    def __init__(self):
        self.session = requests.Session()
        if self.session:
            self.session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })

    def fetch_rss(self, source_key, source_info):
        if not source_info.get("rss"):
            return []
        articles = []
        try:
            feed = feedparser.parse(source_info["rss"])
            cutoff = datetime.now() - timedelta(days=10)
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
        if BeautifulSoup is None:
            return []
        articles = []
        cutoff = datetime.now() - timedelta(days=10)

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

    def scrape_anthropic_research(self, source_info):
        """Read dated cards in the research index, excluding undated navigation and featured links."""
        from urllib.parse import urljoin

        articles = {}
        today = datetime.now().date()
        cutoff = today - timedelta(days=10)
        try:
            response = self.session.get(source_info["url"], timeout=20)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, "html.parser")
            for card in soup.select("article"):
                link = card.select_one("h3 a[href]")
                timestamp = card.select_one("time")
                if not link or not timestamp:
                    continue
                published = self._parse_date_from_text(timestamp.get_text(" ", strip=True))
                if not published or not cutoff <= published.date() <= today:
                    continue
                url = urljoin(source_info["url"], link["href"])
                if not url.startswith("https://www.anthropic.com/research/"):
                    continue
                title = link.get_text(" ", strip=True)
                if not title or url in articles:
                    continue
                description = card.select_one("h3 + p")
                summary = description.get_text(" ", strip=True) if description else ""
                team = card.select_one("header p a")
                topics = self._extract_topics(title + " " + summary)
                if team:
                    topic = team.get_text(" ", strip=True).lower().replace(" ", "_")
                    if topic and topic not in topics:
                        topics.insert(0, topic)
                articles[url] = {
                    "id": self._generate_id(url), "url": url, "title": title,
                    "date": published.date().isoformat(), "source": source_info["name"],
                    "summary": summary, "topics": topics, "tags": [source_info["type"]],
                }
        except requests.RequestException as exc:
            print(f"Could not fetch Anthropic Research: {exc}")
        return list(articles.values())

    def _scrape_with_playwright(self, url, timeout=60000):
        """Helper to fetch page content with Playwright."""
        if sync_playwright is None:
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
        if BeautifulSoup is None:
            return []

        html = self._scrape_with_playwright(source_info["url"])
        if not html:
            return []

        articles = []
        cutoff = datetime.now() - timedelta(days=10)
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

    def _extract_research_topics(self, text):
        """Extract research-specific tags for papers and studies."""
        text_lower = text.lower()
        topics = []
        voice_keywords = [
            'voice', 'speech', 'voice technology', 'speech technology', 'speech recognition',
            'text-to-speech', 'speech-to-text', 'tts', 'stt', 'voice assistant', 'voice interface',
            'voice ai', 'speech ai'
        ]
        physical_keywords = [
            'physical ai', 'physical-ai', 'embodied', 'embodied ai', 'embodiment',
            'embodied intelligence', 'physical embodiment',
            'robotics', 'robotic', 'humanoid', 'robot',
            'wearable', 'wearables', 'smart watch', 'smartwatch', 'smartwatches',
            'smart speaker', 'smart speakers', 'smart home', 'home assistant',
            'internet of things', 'iot', 'ambient', 'ambient AI', 'off-screen',
            'spatial computing', 'augmented reality', 'virtual reality', 'mixed reality', 'xr',
            'gesture', 'gesture control', 'human-machine interaction', 'physical interaction',
            'edge device', 'edge devices', 'sensor', 'sensors', 'actuator', 'actuators'
        ]
        architecture_keywords = [
            'architecture', 'architectural', 'transformer', 'mixture of experts', 'attention',
            'model scaling', 'scaling', 'foundation model', 'parameter', 'benchmark',
            'multi-modal', 'multimodal', 'self-supervised', 'pretraining', 'fine-tuning',
            'model architecture', 'model-architecture', 'modellarkitektur', 'arkitektur', 'fremgang i modellarkitektur',
            'progress in model architecture', 'architectural progress', 'architecture improvements',
            'improvements in architecture', 'improved architecture', 'new architecture', 'new model architecture',
            'better model architecture', 'architecture design', 'model design improvements',
            'modeller', 'modellforbedring', 'fremgang', 'arkitekturoppgradering'
        ]
        role_keywords = [
            'role', 'roles', 'organization', 'organizations', 'organisational', 'organizational',
            'workplace', 'teams', 'team', 'collaboration', 'human', 'workflow', 'enterprise',
            'rolle', 'roller', 'organisasjon', 'organisasjoner', 'organisatorisk',
            'arbeidsroller', 'organisering', 'arbeidsmiljø', 'teamarbeid'
        ]
        if any(k in text_lower for k in architecture_keywords):
            topics.append("model_architecture")
        if any(k in text_lower for k in voice_keywords):
            topics.append("voice")
        if any(k in text_lower for k in physical_keywords):
            topics.append("physical_ai")
        if any(k in text_lower for k in role_keywords):
            topics.append("roles_and_organizations")
        if not topics:
            topics.append("research")
        return topics[:4]

    def _safe_load_json(self, text):
        if not isinstance(text, str):
            return None
        if not text.strip():
            return None
        cleaned = html.unescape(text.strip())
        if cleaned.startswith("window.__NEXT_DATA__"):
            cleaned = cleaned.split("=", 1)[1].strip()
        if cleaned.startswith("self.__next_f.push"):
            # Skip inline webpack bootstrap blobs.
            return None
        if cleaned.endswith(";"):
            cleaned = cleaned[:-1].strip()
        # Handle JSON wrapped with script tags or prefix/suffix garbage.
        if cleaned.startswith("<"):
            # Keep only inner script content if HTML accidentally made it in.
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start:end + 1]
        if cleaned.startswith(")]}'"):
            cleaned = cleaned[4:]
        try:
            return json.loads(cleaned)
        except Exception:
            return None

    def _collect_hf_paper_objects(self, obj, papers):
        if isinstance(obj, dict):
            if isinstance(obj.get("paper"), dict) and isinstance(obj["paper"].get("title"), str):
                papers.append(obj["paper"])
            if isinstance(obj.get("title"), str) and (obj.get("id") or obj.get("abstract") or obj.get("summary") or obj.get("url")):
                papers.append(obj)
            for value in obj.values():
                self._collect_hf_paper_objects(value, papers)
        elif isinstance(obj, list):
            for item in obj:
                self._collect_hf_paper_objects(item, papers)

    def _parse_hf_paper_date(self, value):
        if not value:
            return None
        if isinstance(value, (int, float)):
            try:
                return datetime.fromtimestamp(value)
            except Exception:
                return None
        if not isinstance(value, str):
            return None
        text = value.strip().replace("Z", "")
        for fmt in [
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S.%f%z",
        ]:
            try:
                return datetime.strptime(text, fmt)
            except Exception:
                continue
        m = re.search(r"(20\d{2}-\d{2}-\d{2})", text)
        if m:
            try:
                return datetime.strptime(m.group(1), "%Y-%m-%d")
            except Exception:
                return None
        return None

    def scrape_huggingface_papers(self, source_info):
        """Scrape Hugging Face paper directory for recent arXiv papers."""
        if not self.session:
            return []

        articles = []
        cutoff = datetime.now() - timedelta(days=10)

        try:
            # Prefer the official HF daily papers API - this is stable and includes the feed data directly.
            api_url = "https://huggingface.co/api/daily_papers"
            api_params = {}
            month_match = re.search(r"/month/([0-9]{4}-[0-9]{2})", source_info.get("url", ""))
            if month_match:
                api_params["month"] = month_match.group(1)
            if api_params:
                api_resp = self.session.get(api_url, params=api_params, timeout=30)
            else:
                api_resp = self.session.get(api_url, timeout=30)
            if api_resp.ok:
                try:
                    payload = api_resp.json()
                    if isinstance(payload, list):
                        seen_urls = set()
                        for item in payload[:120]:
                            if not isinstance(item, dict):
                                continue
                            paper = item.get("paper") if isinstance(item.get("paper"), dict) else item
                            if not isinstance(paper, dict):
                                continue

                            title = (paper.get("title") or item.get("title") or "").strip()
                            if not title or len(title) < 12:
                                continue

                            summary = (paper.get("summary") or item.get("summary") or paper.get("abstract") or "").strip()
                            if not summary:
                                summary = (paper.get("content") or item.get("content") or "").strip()

                            paper_id = paper.get("id") or item.get("paperId") or item.get("id")
                            if not paper_id:
                                continue
                            if not re.match(r"^\d{4}\.\d{4,5}(v\d+)?$", str(paper_id)):
                                continue

                            date_value = (
                                paper.get("publishedAt")
                                or paper.get("createdAt")
                                or item.get("publishedAt")
                                or item.get("date")
                                or item.get("createdAt")
                            )
                            pub_date = self._parse_hf_paper_date(date_value)
                            if not pub_date:
                                pub_date = self._parse_date_from_text(f"{title} {summary}")
                            if not pub_date or pub_date < cutoff:
                                continue

                            url = f"https://huggingface.co/papers/{paper_id}"
                            if url in seen_urls:
                                continue
                            seen_urls.add(url)

                            topics = self._extract_research_topics(f"{title} {summary}")
                            if not topics:
                                topics = ["research"]

                            articles.append({
                                "id": self._generate_id(url),
                                "title": title,
                                "url": url,
                                "source": source_info["name"],
                                "date": pub_date.strftime("%Y-%m-%d"),
                                "summary": summary or f"Research: {title[:140]}",
                                "topics": topics,
                                "tags": [source_info["type"], "research"],
                            })
                        if articles:
                            articles.sort(key=lambda a: a["date"], reverse=True)
                            return articles[:12]
                except Exception:
                    pass

            if BeautifulSoup is None:
                return []

            # Fallback for older/static layouts.
            resp = self.session.get(source_info["url"], timeout=20)
            if not resp.ok:
                print(f"Error: Failed to fetch {source_info['url']} ({resp.status_code})")
                return []
            soup = BeautifulSoup(resp.text, "html.parser")

            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                if not href.startswith('/papers/') and not href.startswith('https://huggingface.co/papers/'):
                    continue
                if href == '/papers/' or href.startswith('https://huggingface.co/papers?q='):
                    continue
                if '/papers/search' in href:
                    continue

                title = link.get_text(strip=True)
                if len(title) < 20:
                    continue

                container = link.find_parent('article')
                summary = ''
                date_text = ''
                if container:
                    summary_tag = container.find('p')
                    if summary_tag:
                        summary = summary_tag.get_text(" ", strip=True)
                    date_tag = container.find('time')
                    if date_tag:
                        date_text = (date_tag.get('datetime') or date_tag.get_text(" ", strip=True) or '')

                if not summary:
                    # Try a nearby paragraph if <article> container is not available
                    sibling = link.find_next('p')
                    if sibling and sibling.get_text(strip=True):
                        summary = sibling.get_text(" ", strip=True)

                pub_date = None
                if date_text:
                    pub_date = self._parse_hf_paper_date(date_text)
                if not pub_date:
                    iso_match = re.search(r'20\d{2}-\d{2}-\d{2}', date_text or title)
                    if iso_match:
                        pub_date = datetime.strptime(iso_match.group(), "%Y-%m-%d")
                if not pub_date:
                    pub_date = self._parse_date_from_text(' '.join([title, summary]))
                if not pub_date or pub_date < cutoff:
                    continue

                url = href if href.startswith('http') else f"https://huggingface.co{href}"
                if any(a['url'] == url for a in articles):
                    continue

                combined = f"{title} {summary}"
                topics = self._extract_research_topics(combined)

                articles.append({
                    "id": self._generate_id(url),
                    "title": title,
                    "url": url,
                    "source": source_info["name"],
                    "date": pub_date.strftime("%Y-%m-%d"),
                    "summary": summary or f"Research: {title[:140]}",
                    "topics": topics,
                    "tags": [source_info["type"], "research"],
                })

            articles.sort(key=lambda a: a["date"], reverse=True)
        except Exception as e:
            print(f"Error: {e}")
        return articles[:12]

    def scrape_deepmind(self, source_info):
        """Scrape Google DeepMind blog using Playwright."""
        if not (sync_playwright is not None) or not (BeautifulSoup is not None):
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
        if (BeautifulSoup is not None):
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
            'voice': ['voice', 'speech', 'audio', 'tts', 'stt', 'speech-to-text', 'text-to-speech', 'voice assistant'],
            'physical_ai': [
                'physical ai', 'physical-ai', 'embodied', 'embodied ai', 'embodiment',
                'embodied intelligence', 'robotics', 'robotic', 'humanoid', 'robot',
                'wearable', 'wearables', 'smart speaker', 'smart speakers', 'smart home',
                'internet of things', 'iot', 'edge device', 'edge devices', 'sensor', 'sensors',
                'spatial computing', 'augmented reality', 'virtual reality', 'mixed reality', 'xr',
                'gesture', 'gesture control', 'physical interaction', 'off-screen'
            ],
            'coding': ['code', 'coding', 'programming', 'developer'],
            'safety': ['safety', 'alignment', 'ethics'],
            'research': ['research', 'paper', 'study', 'arxiv'],
            'open-source': ['open source', 'open-source', 'hugging face'],
            'infrastructure': ['infrastructure', 'data center', 'gpu', 'chip'],
            'trends': ['trend', 'future', 'prediction', '2026'],
            'model_architecture': ['architecture', 'architectural', 'transformer', 'mixture-of-experts', 'attention'],
            'roles_and_organizations': ['role', 'roles', 'organization', 'organizational', 'organisational', 'team', 'enterprise', 'workforce']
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
                    for article in articles:
                        article["source_type"] = source["type"]
                    print(f"{len(articles)} articles")
                    all_articles.extend(articles)
                    continue

            # Fall back to RSS
            if source.get("rss"):
                articles = self.fetch_rss(key, source)
                for article in articles:
                    article["source_type"] = source["type"]
                print(f"{len(articles)} articles")
                all_articles.extend(articles)
            else:
                print("skipped (no method)")

        return all_articles
