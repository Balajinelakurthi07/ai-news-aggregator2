import logging
import os
import re
from datetime import datetime, timedelta, timezone

import feedparser
import httpx
from dotenv import load_dotenv
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    AgeRestricted,
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
)
from youtube_transcript_api.proxies import WebshareProxyConfig

load_dotenv()
logger = logging.getLogger(__name__)

CHANNEL_ID_PATTERN = re.compile(r"^UC[\w-]{22}$")


class Transcript(BaseModel):
    text: str
    language_code: str | None = None
    is_generated: bool | None = None


class ChannelVideo(BaseModel):
    title: str
    url: str
    video_id: str
    published_at: datetime
    description: str
    transcript: str | None = None
    transcript_status: str | None = None  # ok, disabled, not_found, unavailable, blocked, error
    channel_id: str | None = None


class YouTubeScraper:
    def __init__(self, languages: list[str] | None = None) -> None:
        self.languages = languages or ["en"]

        proxy_config = None
        proxy_username = os.getenv("PROXY_USERNAME")
        proxy_password = os.getenv("PROXY_PASSWORD")
        if proxy_username and proxy_password:
            proxy_config = WebshareProxyConfig(
                proxy_username=proxy_username,
                proxy_password=proxy_password,
            )

        self.transcript_api = YouTubeTranscriptApi(proxy_config=proxy_config)

    # ---------- helpers ----------

    def _validate_channel_id(self, channel_id: str) -> str:
        channel_id = channel_id.strip()
        if not CHANNEL_ID_PATTERN.fullmatch(channel_id):
            raise ValueError(
                f"Invalid YouTube channel id: {channel_id!r}. "
                "Expected a UC... id (24 characters starting with UC)."
            )
        return channel_id

    def resolve_channel_id(self, channel_input: str) -> str | None:
        """
        Resolve a YouTuber name, @handle, channel URL, or UC... ID into a UC... channel ID.
        Returns None if it cannot be resolved.
        """
        raw = (channel_input or "").strip()
        if not raw:
            return None

        if CHANNEL_ID_PATTERN.fullmatch(raw):
            return raw

        # Extract from /channel/UC... URL
        channel_match = re.search(r"/channel/(UC[\w-]{22})", raw)
        if channel_match:
            return channel_match.group(1)

        # Extract @handle from URL if provided
        handle_match = re.search(r"youtube\.com/(@[\w.-]+)", raw)
        query = handle_match.group(1) if handle_match else raw

        api_key = os.getenv("YOUTUBE_API_KEY")
        if not api_key:
            logger.warning("Cannot resolve YouTube channel %r: YOUTUBE_API_KEY not set", raw)
            return None

        try:
            resp = httpx.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "type": "channel",
                    "q": query,
                    "maxResults": 1,
                    "key": api_key,
                },
                timeout=10,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])
            if items:
                resolved = items[0]["snippet"]["channelId"]
                if CHANNEL_ID_PATTERN.fullmatch(resolved):
                    return resolved
        except Exception as e:
            logger.warning("Failed to resolve YouTube channel %r: %s", raw, e)

        return None

    def _get_rss_url(self, channel_id: str) -> str:
        return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

    # ---------- transcripts ----------

    def get_transcript(self, video_id: str) -> tuple[Transcript | None, str]:
        """Returns (transcript, status). Status explains why a transcript is missing."""
        try:
            transcript_list = self.transcript_api.list(video_id)

            try:
                chosen = transcript_list.find_transcript(self.languages)
            except NoTranscriptFound:
                # preferred language missing: fall back to any available track
                chosen = next(iter(transcript_list), None)
                if chosen is None:
                    return None, "not_found"

            fetched = chosen.fetch()
            text = " ".join(snippet.text for snippet in fetched)
            return (
                Transcript(
                    text=text,
                    language_code=fetched.language_code,
                    is_generated=fetched.is_generated,
                ),
                "ok",
            )
        except TranscriptsDisabled:
            return None, "disabled"
        except NoTranscriptFound:
            return None, "not_found"
        except (VideoUnavailable, AgeRestricted):
            return None, "unavailable"
        except (IpBlocked, RequestBlocked):
            logger.warning("Blocked by YouTube while fetching transcript for %s", video_id)
            return None, "blocked"
        except Exception:
            logger.exception("Unexpected error fetching transcript for %s", video_id)
            return None, "error"

    # ---------- metadata ----------

    def get_latest_videos_api(self, channel_id: str, hours: int = 24) -> list[ChannelVideo]:
        channel_id = self._validate_channel_id(channel_id)
        api_key = os.getenv("YOUTUBE_API_KEY")
        if not api_key:
            raise RuntimeError("YOUTUBE_API_KEY is not set")

        resp = httpx.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params={
                "part": "snippet,contentDetails",
                "playlistId": "UU" + channel_id[2:],  # uploads playlist
                "maxResults": 50,
                "key": api_key,
            },
            timeout=15,
        )
        resp.raise_for_status()

        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        videos: list[ChannelVideo] = []
        for item in resp.json().get("items", []):
            published = datetime.fromisoformat(
                item["contentDetails"]["videoPublishedAt"].replace("Z", "+00:00")
            )
            if published < cutoff:
                continue
            vid = item["contentDetails"]["videoId"]
            videos.append(
                ChannelVideo(
                    video_id=vid,
                    title=item["snippet"]["title"],
                    description=item["snippet"]["description"],
                    published_at=published,
                    url=f"https://www.youtube.com/watch?v={vid}",
                    channel_id=channel_id,
                )
            )
        return videos

    def get_latest_videos_rss(self, channel_id: str, hours: int = 24) -> list[ChannelVideo]:
        channel_id = self._validate_channel_id(channel_id)
        feed = feedparser.parse(self._get_rss_url(channel_id))
        status = feed.get("status")
        if status != 200:
            raise RuntimeError(f"RSS fetch failed for {channel_id}: HTTP {status}")

        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        videos: list[ChannelVideo] = []
        for entry in feed.entries:
            if "/shorts/" in entry.link:
                continue
            published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            if published < cutoff:
                continue
            videos.append(
                ChannelVideo(
                    video_id=entry.yt_videoid,
                    title=entry.title,
                    url=entry.link,
                    published_at=published,
                    description=entry.get("summary", ""),
                    channel_id=channel_id,
                )
            )
        return videos

    def get_latest_videos(self, channel_id: str, hours: int = 24) -> list[ChannelVideo]:
        try:
            return self.get_latest_videos_api(channel_id, hours)
        except Exception:
            logger.exception("Data API failed for %s, falling back to RSS", channel_id)
            return self.get_latest_videos_rss(channel_id, hours)

    # ---------- orchestration ----------

    def scrape_channel(self, channel_id: str, hours: int = 24) -> list[ChannelVideo]:
        result: list[ChannelVideo] = []
        for video in self.get_latest_videos(channel_id, hours):
            transcript, status = self.get_transcript(video.video_id)
            result.append(
                video.model_copy(
                    update={
                        "transcript": transcript.text if transcript else None,
                        "transcript_status": status,
                    }
                )
            )
        return result

    def scrape_channels(self, channel_ids: list[str], hours: int = 24) -> list[ChannelVideo]:
        videos: list[ChannelVideo] = []
        for channel_id in channel_ids:
            try:
                videos.extend(self.scrape_channel(channel_id, hours))
            except Exception:
                logger.exception("Failed scraping channel %s", channel_id)
        return videos


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    scraper = YouTubeScraper()
    channel_ids = ["UCn8ujwUInbJkBhffxqAPBVQ"]
    channel_videos = scraper.scrape_channels(channel_ids, hours=500)

    for video in channel_videos:
        preview = (video.transcript or "")[:200]
        print(
            f"{video.published_at.isoformat()} | {video.channel_id} | {video.title}\n"
            f"{video.url}\n"
            f"transcript_status={video.transcript_status}\n"
            f"transcript={preview!r}\n"
        )
    print(f"total videos: {len(channel_videos)}")