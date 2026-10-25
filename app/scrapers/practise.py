from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.proxies import WebshareProxyConfig

import feedparser
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled
from youtube_transcript_api.proxies import WebshareProxyConfig


ytt_api = YouTubeTranscriptApi()
# all requests done by ytt_api will now be proxied through Webshare
transcript = ytt_api.fetch("E8zpgNPx8jE")
print(transcript)
 
# import feedparser

# url = "https://www.youtube.com/feeds/videos.xml?channel_id=UCn8ujwUInbJkBhffxqAPBVQ"
# feed = feedparser.parse(url)

# print("status:", feed.get("status"))
# print("bozo:", feed.bozo, feed.get("bozo_exception"))
# print("entries:", len(feed.entries))
# for e in feed.entries[:3]:
#     print(e.published, "|", e.title)

