"""
Subscribe routes — the core of Phase 1.

POST   /api/subscribe          → sign up a new subscriber
GET    /api/confirm?token=xxx  → confirm email address
GET    /api/unsubscribe?token=xxx → one-click unsubscribe

Express equivalent:
    router.post('/subscribe', async (req, res) => { ... })
    router.get('/confirm', async (req, res) => { ... })
"""
import uuid
import logging
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.database.repository import Repository
from app.services.email_service import send_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Subscribers"])


# ─── Request / Response schemas ────────────────────────────────────────────
# These are like Express req.body but with automatic validation

class SubscribeRequest(BaseModel):
    """What the signup form sends us."""
    email: EmailStr                   # FastAPI validates it's a real email format
    name: str
    interests: Optional[List[str]] = []          # e.g. ["LLMs", "MLOps", "Research"]
    youtube_channels: Optional[List[str]] = []   # e.g. ["Matthew Berman", "@TwoMinutePapers"]
    site_links: Optional[List[str]] = []         # e.g. ["https://simonwillison.net/atom/everything/"]
    expertise_level: Optional[str] = "intermediate"  # beginner / intermediate / expert


class SubscribeResponse(BaseModel):
    """What we send back."""
    message: str
    email: str


# ─── Helper: build a user profile dict from a Subscriber row ───────────────
# This is what curator_agent.py expects — same shape as the old user_profile.py

def subscriber_to_profile(subscriber) -> dict:
    interests_list = [i.strip() for i in (subscriber.interests or "").split(",") if i.strip()]
    yt_list = [y.strip() for y in (getattr(subscriber, "youtube_channels", None) or "").split(",") if y.strip()]
    site_list = [s.strip() for s in (getattr(subscriber, "site_links", None) or "").split(",") if s.strip()]
    return {
        "name": subscriber.name,
        "background": f"AI enthusiast with {subscriber.expertise_level} level expertise",
        "expertise_level": subscriber.expertise_level,
        "interests": interests_list or ["Artificial Intelligence", "Machine Learning"],
        "preferred_youtubers": yt_list,
        "preferred_sites": site_list,
        "preferences": {
            "content_depth": "technical" if subscriber.expertise_level == "expert" else "balanced",
            "update_frequency": "daily",
        },
    }


# ─── Routes ────────────────────────────────────────────────────────────────

@router.post("/subscribe", status_code=201, response_model=SubscribeResponse)
def subscribe(body: SubscribeRequest, db: Session = Depends(get_db)):
    """
    Sign up for the AI News Digest newsletter.

    - Validates the email format automatically (Pydantic EmailStr).
    - Creates the subscriber as unconfirmed.
    - Sends a confirmation email.
    """
    repo = Repository(session=db)

    # Check if already subscribed
    existing = repo.get_subscriber_by_email(body.email)
    if existing:
        if existing.confirmed:
            raise HTTPException(status_code=409, detail="This email is already subscribed.")
        # Re-send confirmation if they signed up but never confirmed
        _send_confirmation_email(body.email, body.name, existing.confirm_token)
        return SubscribeResponse(
            message="You've already signed up — we've resent the confirmation email.",
            email=body.email,
        )

    # Create unique tokens for confirmation and unsubscribe
    confirm_token = str(uuid.uuid4())
    unsubscribe_token = str(uuid.uuid4())

    # Store in DB (unconfirmed)
    interests_str = ", ".join(body.interests) if body.interests else ""
    youtube_str = ", ".join([y.strip() for y in (body.youtube_channels or []) if y.strip()])
    sites_str = ", ".join([s.strip() for s in (body.site_links or []) if s.strip()])
    repo.create_subscriber(
        id=str(uuid.uuid4()),
        email=body.email,
        name=body.name,
        interests=interests_str,
        youtube_channels=youtube_str,
        site_links=sites_str,
        expertise_level=body.expertise_level or "intermediate",
        confirm_token=confirm_token,
        unsubscribe_token=unsubscribe_token,
    )

    # Send confirmation email
    _send_confirmation_email(body.email, body.name, confirm_token)

    logger.info(f"New subscriber: {body.email} — confirmation email sent.")
    return SubscribeResponse(
        message="Almost there! Check your email and click the confirmation link.",
        email=body.email,
    )


@router.get("/confirm")
def confirm_email(token: str, request: Request, db: Session = Depends(get_db)):
    """
    Confirm a subscriber's email address.
    Called when they click the link in the confirmation email.

    Query param:  ?token=<uuid>
    """
    repo = Repository(session=db)
    subscriber = repo.confirm_subscriber(token)

    if not subscriber:
        raise HTTPException(status_code=404, detail="Invalid or expired confirmation token.")

    logger.info(f"Confirmed subscriber: {subscriber.email}")

    # If the user clicked the link directly in their browser, serve a polished HTML confirmation page
    if "text/html" in request.headers.get("accept", ""):
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="UTF-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1.0" />
          <title>Subscription Confirmed — AI News Digest</title>
          <script src="https://cdn.tailwindcss.com"></script>
          <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600&family=Space+Mono:wght@400;700&display=swap" rel="stylesheet">
          <style>
            body {{ font-family: 'Plus Jakarta Sans', sans-serif; }}
            .mono {{ font-family: 'Space Mono', monospace; }}
          </style>
        </head>
        <body class="bg-[#fafafa] text-neutral-900 flex items-center justify-center min-h-screen p-6">
          <div class="max-w-md w-full bg-white border border-neutral-200 p-8 sm:p-10 text-center shadow-[0_2px_8px_rgba(0,0,0,0.04)] space-y-5">
            <div class="w-10 h-10 bg-black text-white rounded-none mx-auto flex items-center justify-center text-sm font-bold mono">
              ✓
            </div>
            <span class="text-[11px] mono uppercase tracking-widest text-neutral-400 block">Status: Verified</span>
            <h1 class="text-2xl font-semibold tracking-tight text-neutral-950">Subscription Confirmed</h1>
            <p class="text-neutral-600 text-sm font-light leading-relaxed">
              Welcome, <strong class="text-neutral-900 font-medium">{subscriber.name}</strong>. Your email (<span class="mono text-xs">{subscriber.email}</span>) has been verified.
            </p>
            <p class="text-neutral-400 text-xs mono">
              YOUR FIRST BRIEFING ARRIVES TOMORROW AT 08:00 UTC.
            </p>
            <div class="pt-4 border-t border-neutral-100">
              <a href="/" class="inline-block py-3 px-6 bg-black hover:bg-neutral-800 text-white font-medium text-xs mono uppercase tracking-wider transition">
                Return to Home →
              </a>
            </div>
          </div>
        </body>
        </html>
        """
        return HTMLResponse(content=html_content)

    return {
        "message": f"Welcome {subscriber.name}! You're now subscribed to the AI News Digest. "
                   "Your first email will arrive tomorrow morning.",
        "email": subscriber.email,
    }


@router.get("/unsubscribe")
def unsubscribe(token: str, request: Request, db: Session = Depends(get_db)):
    """
    One-click unsubscribe. Called from the link at the bottom of every email.

    Query param:  ?token=<uuid>
    """
    repo = Repository(session=db)
    subscriber = repo.unsubscribe(token)

    if not subscriber:
        raise HTTPException(status_code=404, detail="Invalid unsubscribe token.")

    logger.info(f"Unsubscribed: {subscriber.email}")

    if "text/html" in request.headers.get("accept", ""):
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="UTF-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1.0" />
          <title>Unsubscribed — AI News Digest</title>
          <script src="https://cdn.tailwindcss.com"></script>
          <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600&family=Space+Mono:wght@400;700&display=swap" rel="stylesheet">
          <style>
            body {{ font-family: 'Plus Jakarta Sans', sans-serif; }}
            .mono {{ font-family: 'Space Mono', monospace; }}
          </style>
        </head>
        <body class="bg-[#fafafa] text-neutral-900 flex items-center justify-center min-h-screen p-6">
          <div class="max-w-md w-full bg-white border border-neutral-200 p-8 sm:p-10 text-center shadow-[0_2px_8px_rgba(0,0,0,0.04)] space-y-5">
            <div class="w-10 h-10 border border-neutral-300 text-neutral-400 rounded-none mx-auto flex items-center justify-center text-sm font-bold mono">
              ✕
            </div>
            <span class="text-[11px] mono uppercase tracking-widest text-neutral-400 block">Status: Unsubscribed</span>
            <h1 class="text-2xl font-semibold tracking-tight text-neutral-950">You've Been Unsubscribed</h1>
            <p class="text-neutral-600 text-sm font-light leading-relaxed">
              We have removed <span class="mono text-xs">{subscriber.email}</span> from the active distribution list. You will not receive any further emails.
            </p>
            <div class="pt-4 border-t border-neutral-100">
              <a href="/" class="inline-block py-3 px-6 border border-neutral-300 hover:border-black text-neutral-900 font-medium text-xs mono uppercase tracking-wider transition">
                Return to Home →
              </a>
            </div>
          </div>
        </body>
        </html>
        """
        return HTMLResponse(content=html_content)

    return {
        "message": f"You've been unsubscribed, {subscriber.name}. "
                   "You won't receive any more emails from us.",
        "email": subscriber.email,
    }


@router.get("/subscribers/count")
def subscriber_count(db: Session = Depends(get_db)):
    """Return how many active confirmed subscribers exist."""
    repo = Repository(session=db)
    count = len(repo.get_active_subscribers())
    return {"active_subscribers": count}


# ─── Private helpers ───────────────────────────────────────────────────────

def _send_confirmation_email(email: str, name: str, token: str):
    """Send the double opt-in confirmation email."""
    import os
    base_url = os.getenv("BASE_URL", "http://localhost:8000")
    confirm_url = f"{base_url}/api/confirm?token={token}"

    subject = "Confirm your AI News Digest subscription"
    body_text = (
        f"Hi {name},\n\n"
        f"Thanks for signing up for the AI News Digest!\n\n"
        f"Please confirm your email address by clicking the link below:\n\n"
        f"{confirm_url}\n\n"
        f"If you didn't sign up, just ignore this email.\n\n"
        f"— The AI News Aggregator"
    )
    body_html = f"""
    <!DOCTYPE html>
    <html>
    <body style="font-family: sans-serif; max-width: 500px; margin: 40px auto; color: #333;">
        <h2>Confirm your subscription</h2>
        <p>Hi {name},</p>
        <p>Thanks for signing up for the <strong>AI News Digest</strong>!</p>
        <p>Click the button below to confirm your email address:</p>
        <a href="{confirm_url}"
           style="display: inline-block; margin: 16px 0; padding: 12px 24px;
                  background: #4f46e5; color: white; border-radius: 6px;
                  text-decoration: none; font-weight: bold;">
            Confirm Email
        </a>
        <p style="color: #888; font-size: 13px;">
            Or copy this link: {confirm_url}
        </p>
        <p style="color: #888; font-size: 13px;">
            If you didn't sign up, you can safely ignore this email.
        </p>
    </body>
    </html>
    """
    try:
        send_email(subject=subject, body_text=body_text, body_html=body_html, recipients=[email])
    except Exception as e:
        logger.error(f"Failed to send confirmation email to {email}: {e}")
        # Don't fail the subscription — they can request a resend

