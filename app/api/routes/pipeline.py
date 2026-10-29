"""
Pipeline Admin & Status API Routes

POST /api/pipeline/run     -> Trigger the scraper + digest + email pipeline on demand
GET  /api/pipeline/status  -> Check pipeline state, last execution, and next scheduled time
"""
import asyncio
import logging
from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from app.api import scheduler

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pipeline", tags=["Pipeline Admin"])


@router.post("/run", status_code=status.HTTP_202_ACCEPTED)
async def trigger_pipeline(background_tasks: BackgroundTasks):
    """
    Trigger the entire AI News Aggregator pipeline immediately in the background.

    Returns immediately with HTTP 202 Accepted so your HTTP request won't time out.
    Includes concurrency lock protection.
    """
    if scheduler.is_running():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pipeline is already currently running. Please wait for the current execution to finish."
        )

    # Schedule the background task
    background_tasks.add_task(scheduler.run_pipeline_task, triggered_by="api_manual_trigger")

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

