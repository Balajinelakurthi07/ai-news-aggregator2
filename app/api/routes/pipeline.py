"""
Pipeline Admin & Status API Routes

POST /api/pipeline/run     -> Trigger the scraper + digest + email pipeline on demand
GET  /api/pipeline/status  -> Check pipeline state, last execution, and next scheduled time
"""
import asyncio
import logging
import os
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, status
from app.api import scheduler

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pipeline", tags=["Pipeline Admin"])


@router.post("/run", status_code=status.HTTP_202_ACCEPTED)
async def trigger_pipeline(
    request: Request,
    background_tasks: BackgroundTasks,
    x_cron_secret: str | None = Header(default=None, alias="X-Cron-Secret")
):
    """
    Trigger the entire AI News Aggregator pipeline immediately in the background.

    Returns immediately with HTTP 202 Accepted so your HTTP request won't time out.
    Protected by X-Cron-Secret header if CRON_SECRET is configured in environment.
    Includes concurrency lock protection.
    """
    expected_secret = os.getenv("CRON_SECRET")
    if expected_secret:
        if not x_cron_secret or x_cron_secret != expected_secret:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized: Invalid or missing X-Cron-Secret header."
            )

    if scheduler.is_running():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pipeline is already currently running. Please wait for the current execution to finish."
        )

    # Schedule the background task
    background_tasks.add_task(scheduler.run_pipeline_task, triggered_by="external_cron_or_api")

    return {
        "status": "accepted",
        "message": "AI News Aggregator pipeline launched in the background.",
        "hint": "Check /api/pipeline/status for live progress and results."
    }


@router.get("/status")
def get_pipeline_status():
    """
    Check the current status of the background scheduler and pipeline.
    """
    return scheduler.get_status()

