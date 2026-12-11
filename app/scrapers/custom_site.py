from datetime import datetime, timedelta, timezone
import logging
from typing import List
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import feedparser
from html_to_markdown import convert
from pydantic import BaseModel
import requests

logger = logging.getLogger(__name__)


class CustomSiteArticle(BaseModel):
    title: str
    description: str
    url: str
    guid: str
    source_url: str
    published_at: datetime


class CustomSiteScraper:
    """Scrapes user-provided site links (RSS/Atom feeds or standard web pages)."""

    def get_articles(self, site_url: str, hours: int = 24) -> List[CustomSiteArticle]:
        url = (site_url or "").strip()
        if not url:
            return []
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        now = datetime.now(timezone.utc)
        cutoff_time = now - timedelta(hours=hours)

        # 1. Try parsing directly as RSS/Atom feed
        feed = feedparser.parse(url)
        if feed.entries:
            return self._extract_feed_entries(feed, url, cutoff_time, now)

        # 2. Fetch HTML: discover <link rel="alternate" type="application/rss+xml"> or convert page
        try:
            resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            feed_link = soup.find(
                "link",
                attrs={"rel": "alternate", "type": lambda t: t and ("rss" in t or "atom" in t)},
            )
            if feed_link and feed_link.get("href"):
                discovered_url = urljoin(url, feed_link["href"])
                discovered_feed = feedparser.parse(discovered_url)
                if discovered_feed.entries:
                    return self._extract_feed_entries(discovered_feed, url, cutoff_time, now)

            # 3. Fallback: summarize the web page itself as a single article
            title = soup.title.string.strip() if soup.title and soup.title.string else url
            markdown_body = convert(resp.text)[:6000]
            if not markdown_body.strip():
                return []

            return [
                CustomSiteArticle(
                    title=title,
                    description=markdown_body,
                    url=url,
                    guid=f"{url}#{now.strftime('%Y-%m-%d')}",
                    source_url=url,
                    published_at=now,
                )
            ]
        except Exception as e:
            logger.warning("Failed to scrape custom site %s: %s", url, e)
            return []

    def _extract_feed_entries(
        self, feed, source_url: str, cutoff_time: datetime, fallback_now: datetime
    ) -> List[CustomSiteArticle]:
        articles: List[CustomSiteArticle] = []
        for entry in feed.entries[:10]:
            published_parsed = getattr(entry, "published_parsed", None) or getattr(
                entry, "updated_parsed", None
            )
            published_time = (
                datetime(*published_parsed[:6], tzinfo=timezone.utc)
                if published_parsed
                else fallback_now
            )
            if published_time >= cutoff_time:
                link = entry.get("link", source_url)
                guid = entry.get("id", link)
                articles.append(
                    CustomSiteArticle(
                        title=entry.get("title", link),
                        description=entry.get("summary", entry.get("description", "")),
                        url=link,
                        guid=guid,
                        source_url=source_url,
                        published_at=published_time,
                    )
                )
        return articles
