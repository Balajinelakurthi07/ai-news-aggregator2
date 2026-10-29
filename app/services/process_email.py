import logging
from pathlib import Path
import sys
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

load_dotenv()

import argparse
import html
import logging
import os
from pathlib import Path
import sys
import time
from typing import List, Dict, Any, Optional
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
from app.database.models import Subscriber
# pyrefly: ignore[missing-import]
from app.api.routes.subscribe import subscriber_to_profile
# pyrefly: ignore[missing-import]
from app.services.email_service import send_email, digest_to_html

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def generate_email_digest_for_profile(
    profile: dict,
    digests: List[Dict[str, Any]],
    top_n: int = 10
) -> EmailDigestResponse:
    """
    Given a user profile and a pre-fetched list of raw digests,
    run the CuratorAgent and EmailAgent tailored to this user.
    """
    curator = CuratorAgent(profile)
    email_agent = EmailAgent(profile)

    logger.info(f"Ranking {len(digests)} candidate digests for user: {profile.get('name', 'Anonymous')}")
    ranked_articles = curator.rank_digests(digests)

    if not ranked_articles:
        logger.error(f"Failed to rank digests for {profile.get('name')}")
        raise ValueError("Failed to rank articles")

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

    return email_digest


def send_personalized_digests_to_subscribers(
    hours: int = 48,
    top_n: int = 10,
    dry_run: bool = False
) -> Dict[str, Any]:
    """
    Main Phase 3 Pipeline:
    1. Fetch recent candidate digests from DB (fetched ONCE).
    2. Fetch all confirmed, active subscribers.
    3. Run per-subscriber curation, intro generation, and dispatch with error isolation.
    """
    repo = Repository()
    
    # 1. Fetch digests (with graceful fallback if none in last N hours)
    digests = repo.get_recent_digests(hours=hours)
    if not digests:
        logger.warning(f"No digests found from the last {hours} hours. Checking last 720 hours...")
        digests = repo.get_recent_digests(hours=720)
    
    if not digests:
        logger.error("No digests available in database to curate.")
        return {"status": "error", "message": "No digests available"}

    # 2. Fetch active subscribers
    subscribers = repo.get_active_subscribers()
    total_subs = len(subscribers)
    logger.info(f"Found {total_subs} active, confirmed subscribers in database.")

    if total_subs == 0:
        logger.warning("No active confirmed subscribers found in database.")
        return {
            "status": "warning",
            "message": "No confirmed subscribers found. Users must confirm via their link first.",
            "total_subscribers": 0,
            "sent": 0,
            "failed": 0,
        }

    base_url = os.getenv("BASE_URL", "http://localhost:8000")
    sent_count = 0
    failed_count = 0
    details = []

    # 3. Process each subscriber in isolation
    for sub in subscribers:
        logger.info(f"\n──────────────────────────────────────────────────────────")
        logger.info(f"Processing subscriber: {sub.name} <{sub.email}>")
        logger.info(f"Interests: {sub.interests or 'General AI'} | Level: {sub.expertise_level}")

        try:
            profile = subscriber_to_profile(sub)
            email_digest = generate_email_digest_for_profile(profile, digests, top_n=top_n)

            # Build personalized unsubscribe link
            unsubscribe_url = f"{base_url}/api/unsubscribe?token={sub.unsubscribe_token}" if sub.unsubscribe_token else None

            html_content = digest_to_html(email_digest, unsubscribe_url=unsubscribe_url)
            markdown_content = email_digest.to_markdown()
            if unsubscribe_url:
                markdown_content += f"\n\n---\n[Unsubscribe from AI News Digest]({unsubscribe_url})"

            subject = f"Daily AI News Digest - {email_digest.introduction.greeting.split('for ')[-1] if 'for ' in email_digest.introduction.greeting else 'Today'}"

            if dry_run:
                logger.info(f"[DRY RUN] Would send to: {sub.email}")
                logger.info(f"[DRY RUN] Subject: {subject}")
                logger.info(f"[DRY RUN] Greeting: {email_digest.introduction.greeting}")
                sent_count += 1
                details.append({"email": sub.email, "status": "dry_run_success"})
            else:
                send_email(
                    subject=subject,
                    body_text=markdown_content,
                    body_html=html_content,
                    recipients=[sub.email]
                )
                logger.info(f"✓ Successfully sent daily digest to {sub.email}")
                sent_count += 1
                details.append({"email": sub.email, "status": "sent"})
                # Polite throttle for SMTP
                time.sleep(1)

        except Exception as e:
            logger.error(f"✕ Failed processing subscriber {sub.email}: {e}")
            failed_count += 1
            details.append({"email": sub.email, "status": "error", "error": str(e)})

    logger.info(f"\n==========================================================")
    logger.info(f"Pipeline Completed: {sent_count}/{total_subs} dispatched, {failed_count} errors.")
    logger.info(f"==========================================================")

    return {
        "status": "success",
        "total_subscribers": total_subs,
        "sent": sent_count,
        "failed": failed_count,
        "details": details
    }


def generate_email_digest(hours: int = 24, top_n: int = 10) -> EmailDigestResponse:
    """Legacy single-user helper using Dave's profile for quick local tests."""
    repo = Repository()
    digests = repo.get_recent_digests(hours=hours) or repo.get_recent_digests(hours=720)
    return generate_email_digest_for_profile(USER_PROFILE, digests, top_n=top_n)


def send_digest_email(hours: int = 24, top_n: int = 10) -> dict:
    """Legacy single-user sender."""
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
    parser = argparse.ArgumentParser(description="AI News Aggregator Multi-User Email Pipeline")
    parser.add_argument("--dry-run", action="store_true", help="Generate digests without sending real SMTP emails")
    parser.add_argument("--hours", type=int, default=168, help="Lookback window for digests in hours")
    parser.add_argument("--top", type=int, default=10, help="Max articles per digest")
    args = parser.parse_args()

    send_personalized_digests_to_subscribers(
        hours=args.hours,
        top_n=args.top,
        dry_run=args.dry_run
    )


