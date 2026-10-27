import logging
from pathlib import Path
import sys
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

load_dotenv()

# pyrefly: ignore[missing-import]
from app.agents.email_agent import EmailAgent, RankedArticleDetail, EmailDigestResponse
# pyrefly: ignore[missing-import]
from app.agents.curator_agent import CuratorAgent
# pyrefly: ignore[missing-import]
from app.profiles.user_profile import USER_PROFILE
# pyrefly: ignore[missing-import]
from app.database.repository import Repository
# pyrefly: ignore[missing-import]
from app.services.email_service import send_email, digest_to_html

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def generate_email_digest(hours: int = 24, top_n: int = 10) -> EmailDigestResponse:
    curator = CuratorAgent(USER_PROFILE)
    email_agent = EmailAgent(USER_PROFILE)
    repo = Repository()
    
    digests = repo.get_recent_digests(hours=hours)
    total = len(digests)
    
    if total == 0:
        logger.warning(f"No digests found from the last {hours} hours")
        raise ValueError("No digests available")
    
    logger.info(f"Ranking {total} digests for email generation")
    ranked_articles = curator.rank_digests(digests)
    
    if not ranked_articles:
        logger.error("Failed to rank digests")
        raise ValueError("Failed to rank articles")
    
    logger.info(f"Generating email digest with top {top_n} articles")
    
    article_details = [
        RankedArticleDetail(
            digest_id=a.digest_id,
            rank=a.rank,
            relevance_score=a.relevance_score,
            reasoning=a.reasoning,
            title=next((d["title"] for d in digests if d["id"] == a.digest_id), ""),
            summary=next((d["summary"] for d in digests if d["id"] == a.digest_id), ""),
            url=next((d["url"] for d in digests if d["id"] == a.digest_id), ""),
            article_type=next((d["article_type"] for d in digests if d["id"] == a.digest_id), "")
        )
        for a in ranked_articles
    ]
    
    email_digest = email_agent.create_email_digest_response(
        ranked_articles=article_details,
        total_ranked=len(ranked_articles),
        limit=top_n
    )
    
    logger.info("Email digest generated successfully")
    logger.info(f"\n=== Email Introduction ===")
    logger.info(email_digest.introduction.greeting)
    logger.info(f"\n{email_digest.introduction.introduction}")
    
    return email_digest



def send_digest_email(hours: int = 24, top_n: int = 10) -> dict:
    result = generate_email_digest(hours=hours, top_n=top_n)
    markdown_content = result.to_markdown()
    html_content = digest_to_html(result)
    
    subject = f"Daily AI News Digest - {result.introduction.greeting.split('for ')[-1] if 'for ' in result.introduction.greeting else 'Today'}"
    
    send_email(
        subject=subject,
        body_text=markdown_content,
        body_html=html_content
    )
    
    return {
        "success": True,
        "subject": subject,
        "articles_count": len(result.articles)
    }


if __name__ == "__main__":
    import os
    if os.getenv("MY_EMAIL") and os.getenv("APP_PASSWORD"):
        res = send_digest_email(hours=100, top_n=10)
        print("\n=== Email Digest Sent ===")
        print(f"Subject: {res['subject']}")
        print(f"Articles: {res['articles_count']}")
    else:
        result = generate_email_digest(hours=24, top_n=10)
        print("\n=== Email Digest Preview (Set MY_EMAIL and APP_PASSWORD in .env to send live) ===")
        print(result.to_markdown())

