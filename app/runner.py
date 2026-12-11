import logging
from typing import List
# pyrefly: ignore[missing-import]
from .config import YOUTUBE_CHANNELS
# pyrefly: ignore[missing-import]
from .scrapers.youtube import YouTubeScraper
# pyrefly: ignore[missing-import]
from .scrapers.openai import OpenAIScraper
# pyrefly: ignore[missing-import]
from .scrapers.anthropic import AnthropicScraper
# pyrefly: ignore[missing-import]
from .scrapers.custom_site import CustomSiteScraper
# pyrefly: ignore[missing-import]
from .database.repository import Repository

logger = logging.getLogger(__name__)


def run_scrapers(hours: int = 24) -> dict:
    youtube_scraper = YouTubeScraper()
    openai_scraper = OpenAIScraper()
    anthropic_scraper = AnthropicScraper()
    custom_site_scraper = CustomSiteScraper()
    repo = Repository()

    # Combine default YouTube channels with any custom YouTubers/sites from active subscribers
    channel_ids = list(YOUTUBE_CHANNELS)
    custom_sites: List[str] = []
    for sub in repo.get_active_subscribers():
        for raw_yt in (getattr(sub, "youtube_channels", None) or "").split(","):
            raw_yt = raw_yt.strip()
            if raw_yt:
                resolved = youtube_scraper.resolve_channel_id(raw_yt)
                if resolved and resolved not in channel_ids:
                    channel_ids.append(resolved)
        for raw_site in (getattr(sub, "site_links", None) or "").split(","):
            raw_site = raw_site.strip()
            if raw_site and raw_site not in custom_sites:
                custom_sites.append(raw_site)

    youtube_videos = []
    video_dicts = []
    for channel_id in channel_ids:
        try:
            videos = youtube_scraper.get_latest_videos(channel_id, hours=hours)
            youtube_videos.extend(videos)
            video_dicts.extend([
                {
                    "video_id": v.video_id,
                    "title": v.title,
                    "url": v.url,
                    "channel_id": channel_id,
                    "published_at": v.published_at,
                    "description": v.description,
                    "transcript": v.transcript
                }
                for v in videos
            ])
        except Exception as e:
            logger.warning("Failed scraping YouTube channel %s: %s", channel_id, e)

    openai_articles = openai_scraper.get_articles(hours=hours)
    anthropic_articles = anthropic_scraper.get_articles(hours=hours)

    custom_articles = []
    for site_url in custom_sites:
        custom_articles.extend(custom_site_scraper.get_articles(site_url, hours=hours))
    
    if video_dicts:
        repo.bulk_create_youtube_videos(video_dicts)
    
    if openai_articles:
        article_dicts = [
            {
                "guid": a.guid,
                "title": a.title,
                "url": a.url,
                "published_at": a.published_at,
                "description": a.description,
                "category": a.category
            }
            for a in openai_articles
        ]
        repo.bulk_create_openai_articles(article_dicts)
    
    if anthropic_articles:
        article_dicts = [
            {
                "guid": a.guid,
                "title": a.title,
                "url": a.url,
                "published_at": a.published_at,
                "description": a.description,
                "category": a.category
            }
            for a in anthropic_articles
        ]
        repo.bulk_create_anthropic_articles(article_dicts)

    if custom_articles:
        custom_dicts = [
            {
                "guid": a.guid,
                "title": a.title,
                "url": a.url,
                "source_url": a.source_url,
                "published_at": a.published_at,
                "description": a.description,
            }
            for a in custom_articles
        ]
        repo.bulk_create_custom_articles(custom_dicts)
    
    return {
        "youtube": youtube_videos,
        "openai": openai_articles,
        "anthropic": anthropic_articles,
        "custom": custom_articles,
    }


if __name__ == "__main__":
    results = run_scrapers(hours=60)
    print(f"YouTube videos: {len(results['youtube'])}")
    print(f"OpenAI articles: {len(results['openai'])}")
    print(f"Anthropic articles: {len(results['anthropic'])}")

