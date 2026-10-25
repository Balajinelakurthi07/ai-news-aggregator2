from app.scrapers.youtube import YouTubeScraper


class YouTubeTextService:
    def __init__(self, scraper: YouTubeScraper | None = None) -> None:
        self._scraper = scraper or YouTubeScraper()

    def get_text(self, video_id: str) -> str | None:
        video_id = video_id.strip()
        if not video_id:
            raise ValueError("video_id is required")
        transcript = self._scraper.get_transcript(video_id)
        return transcript.text if transcript else None


if __name__ == "__main__":
    service = YouTubeTextService()
    text = service.get_text("E8zpgNPx8jE")
    print(text if text else "no transcript")
