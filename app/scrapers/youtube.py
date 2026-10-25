from datetime import datetime, timedelta, timezone
import os
import re

import feedparser
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled
from youtube_transcript_api.proxies import WebshareProxyConfig

CHANNEL_ID_PATTERN = re.compile(r"^UC[\w-]{22}$")


class Transcript(BaseModel):
    text: str


class ChannelVideo(BaseModel):
    title: str
    url: str
    video_id: str
    published_at: datetime
    description: str
    transcript: str | None = None
    channel_id: str | None = None


class YouTubeScraper:
    def __init__(self) -> None:
        proxy_config = None
        proxy_username = os.getenv("PROXY_USERNAME")
        proxy_password = os.getenv("PROXY_PASSWORD")

        if proxy_username and proxy_password:
            proxy_config = WebshareProxyConfig(
                proxy_username=proxy_username,
                proxy_password=proxy_password,
            )

        self.transcript_api = YouTubeTranscriptApi(proxy_config=proxy_config)

    def _validate_channel_id(self, channel_id: str) -> str:
        channel_id = channel_id.strip()
        if not CHANNEL_ID_PATTERN.fullmatch(channel_id):
            raise ValueError(
                f"Invalid YouTube channel id: {channel_id!r}. "
                "Expected a UC... id (24 characters starting with UC)."
            )
        return channel_id

    def _get_rss_url(self, channel_id: str) -> str:
        return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

    def _extract_video_id(self, video_url: str) -> str:
        if "youtube.com/watch?v=" in video_url:
            return video_url.split("v=")[1].split("&")[0]
        if "youtube.com/shorts/" in video_url:
            return video_url.split("shorts/")[1].split("?")[0]
        if "youtu.be/" in video_url:
            return video_url.split("youtu.be/")[1].split("?")[0]
        return video_url

    def get_transcript(self, video_id: str) -> Transcript | None:
        try:
            transcript = self.transcript_api.fetch(video_id)
            text = " ".join(snippet.text for snippet in transcript.snippets)
            return Transcript(text=text)
        except (TranscriptsDisabled, NoTranscriptFound):
            return None
        except Exception:
            return None

    def get_latest_videos(self, channel_id: str, hours: int = 24) -> list[ChannelVideo]:
        channel_id = self._validate_channel_id(channel_id)
        feed = feedparser.parse(self._get_rss_url(channel_id))
        if not feed.entries:
            return []

        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)
        videos: list[ChannelVideo] = []

        for entry in feed.entries:
            if "/shorts/" in entry.link:
                continue
            published_time = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            if published_time < cutoff_time:
                continue
            video_id = self._extract_video_id(entry.link)
            videos.append(
                ChannelVideo(
                    title=entry.title,
                    url=entry.link,
                    video_id=video_id,
                    published_at=published_time,
                    description=entry.get("summary", ""),
                    channel_id=channel_id,
                )
            )

        return videos

    def scrape_channel(self, channel_id: str, hours: int = 24) -> list[ChannelVideo]:
        videos = self.get_latest_videos(channel_id, hours)
        result: list[ChannelVideo] = []
        for video in videos:
            transcript = self.get_transcript(video.video_id)
            result.append(
                video.model_copy(update={"transcript": transcript.text if transcript else None})
            )
        return result

    def scrape_channels(self, channel_ids: list[str], hours: int = 24) -> list[ChannelVideo]:
        videos: list[ChannelVideo] = []
        for channel_id in channel_ids:
            try:
                videos.extend(self.scrape_channel(channel_id, hours))
            except Exception:
                continue
        return videos


if __name__ == "__main__":
    scraper = YouTubeScraper()
    channel_ids = ["UCn8ujwUInbJkBhffxqAPBVQ"]
    channel_videos = scraper.scrape_channels(channel_ids, hours=300)
    for video in channel_videos:
        transcript_preview = (video.transcript or "")[:200]
        print(
            f"{video.published_at.isoformat()} | {video.channel_id} | "
            f"{video.title}\n{video.url}\ntranscript={transcript_preview!r}\n"
        )
    print(f"total videos: {len(channel_videos)}")
    
