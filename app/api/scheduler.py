"""
Scheduler module using APScheduler for background automated pipeline runs.

Runs inside the FastAPI lifespan and triggers the 5-step daily pipeline:
Scrapers -> Markdown/Transcripts -> Summaries -> Multi-user personalized digests.
"""
import asyncio
from datetime import datetime, timezone
import logging
import os
from typing import Optional, Dict, Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.daily_runner import run_daily_pipeline

logger = logging.getLogger(__name__)

# Global scheduler instance
scheduler = AsyncIOScheduler()

# Global state tracking & lock
_is_running: bool = False
_last_run_time: Optional[str] = None
_last_run_status: Optional[str] = None
_last_run_summary: Optional[Dict[str, Any]] = None


def is_running() -> bool:
    return _is_running


def get_status() -> Dict[str, Any]:
    """Return the current scheduler health and job status."""
    next_run = None
    job = scheduler.get_job("daily_ai_pipeline")
    if job and job.next_run_time:
        next_run = job.next_run_time.isoformat()

    return {
        "scheduler_running": scheduler.running,
        "is_pipeline_running": _is_running,
        "last_run_time": _last_run_time,
        "last_run_status": _last_run_status,
        "last_run_summary": _last_run_summary,
        "next_scheduled_run": next_run,
    }


async def run_pipeline_task(triggered_by: str = "scheduler") -> Dict[str, Any]:
    """
    Execute the daily pipeline safely with re-entrancy protection.
    Runs the synchronous pipeline in a background thread executor so the async loop isn't blocked.
    """
    global _is_running, _last_run_time, _last_run_status, _last_run_summary

    if _is_running:
        logger.warning(f"Pipeline trigger ignored ({triggered_by}): already running.")
        return {"status": "skipped", "message": "Pipeline is already in progress"}

    _is_running = True
    logger.info(f"▶ Starting pipeline execution (triggered by: {triggered_by})...")
    start_time = datetime.now(timezone.utc)

    try:
        # Offload blocking scrapers + AI calls to worker thread
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, run_daily_pipeline)

        _last_run_status = "success" if result.get("success") else "partial_success"
        _last_run_summary = result
        logger.info(f"✓ Pipeline execution completed ({_last_run_status}).")
        return result

    except Exception as e:
        logger.error(f"✕ Pipeline execution failed: {e}", exc_info=True)
        _last_run_status = f"failed: {str(e)}"
        _last_run_summary = {"error": str(e)}
        return {"status": "error", "error": str(e)}

    finally:
        _is_running = False
        _last_run_time = start_time.isoformat()


def start_scheduler():
    """Start the APScheduler cron job on application startup."""
    hour = int(os.getenv("SCHEDULE_HOUR", "8"))      # default 8:00 AM UTC
    minute = int(os.getenv("SCHEDULE_MINUTE", "0"))

    trigger = CronTrigger(hour=hour, minute=minute, timezone="UTC")
    scheduler.add_job(
        run_pipeline_task,
        trigger=trigger,
        id="daily_ai_pipeline",
        name="Daily AI News Pipeline (Scrape -> Digest -> Multi-User Dispatch)",
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
    )
    scheduler.start()
    logger.info(f"APScheduler started: Daily pipeline scheduled at {hour:02d}:{minute:02d} UTC.")


def stop_scheduler():
    """Shutdown the scheduler on application shutdown."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("APScheduler stopped.")

