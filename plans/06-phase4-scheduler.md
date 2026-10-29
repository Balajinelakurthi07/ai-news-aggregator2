# Phase 4 — Background Automation & Scheduler (APScheduler)

## 1. Overview & Objective

Up to Phase 3, running the scraping, summarization, and email dispatch required manually running CLI commands:
```bash
uv run app/daily_runner.py
```

In Phase 4, we automate this completely:
1. **Automated Daily Trigger**: Runs automatically at 08:00 UTC (or a configurable hour) every day using **APScheduler**.
2. **On-Demand API Trigger (`POST /api/pipeline/run`)**: An endpoint that triggers the full pipeline in the background using FastAPI's `BackgroundTasks`, so you can trigger a run anytime via a button or curl without waiting for 8:00 AM.
3. **Pipeline Status Endpoint (`GET /api/pipeline/status`)**: Reports whether a pipeline is currently executing, the timestamp and outcome of the last run, and when the next automated run is scheduled.

---

## 2. Architecture & Express Analogy

### Express Analogy (`node-cron`)

In Node.js / Express, you typically use `node-cron`:
```javascript
// Express with node-cron
const cron = require('node-cron');

cron.schedule('0 8 * * *', async () => {
    console.log('Running daily 8 AM news pipeline...');
    await runDailyPipeline();
});
```

In **FastAPI with APScheduler**:
```python
# FastAPI with APScheduler
from apscheduler.schedulers.asyncio import AsyncIOScheduler

scheduler = AsyncIOScheduler()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup:
    scheduler.add_job(
        scheduled_pipeline_job,
        trigger="cron",
        hour=8,
        minute=0,
        id="daily_digest"
    )
    scheduler.start()
    yield
    # Shutdown:
    scheduler.shutdown()
```

---

## 3. Thought Process & Design Decisions

### A. In-Process (APScheduler) vs External Worker (Celery + Redis)
- **Decision**: Use **APScheduler** in-process for this phase.
- **Why**: 
  - Celery requires running a separate Redis or RabbitMQ container and a dedicated worker process, which doubles hosting costs on cloud providers like Render.
  - APScheduler runs within our existing Python process with zero external infrastructure.
  - If we scale to multiple web replicas later, we can separate the scheduler or migrate to Celery then.

### B. Concurrency Guard / Re-entrancy Lock
- **Problem**: If someone clicks `POST /api/pipeline/run` while the automated 8:00 AM job is already running, two scrapers and LLM loops would run simultaneously, causing duplicate emails, race conditions, and wasted API tokens.
- **Solution**: A thread-safe lock (`is_pipeline_running` flag) ensures only one pipeline execution can occur at any time. Any duplicate call immediately returns `409 Conflict` with `"Pipeline is already running"`.

### C. Non-Blocking HTTP Endpoint with `BackgroundTasks`
- **Problem**: The complete pipeline (scraping 3 sources + LLM summarization + ranking + email delivery) takes 15–45 seconds. An HTTP request that waits 45 seconds risks timing out in browsers or proxies.
- **Solution**: Use FastAPI's native `BackgroundTasks`. The endpoint immediately responds with `202 Accepted`:
  ```json
  {
    "status": "started",
    "message": "Daily pipeline launched in background."
  }
  ```
  while execution continues smoothly in the background.

---

## 4. Key Components to Build

```
app/api/
├── scheduler.py           # APScheduler instance, job registration, lock state
└── routes/
    └── pipeline.py        # POST /api/pipeline/run, GET /api/pipeline/status
```

1. **`app/daily_runner.py`**:
   - Update step 5/5 to call `send_personalized_digests_to_subscribers()` instead of the legacy single-user `send_digest_email()`.
2. **`app/api/scheduler.py`**:
   - Manages scheduler lifecycle, triggers `run_daily_pipeline()`, tracks last execution time and results.
3. **`app/api/routes/pipeline.py`**:
   - `POST /api/pipeline/run` (triggers pipeline in background)
   - `GET /api/pipeline/status` (inspects execution status and next run time)
4. **`app/api/main.py`**:
   - Wire scheduler startup and shutdown into the FastAPI `lifespan` handler.
   - Register the pipeline router.

---

## 5. Debugging Guide & Common Issues

| Issue | Cause | Fix / Diagnosis |
|---|---|---|
| **Scheduler does not run at expected time** | Timezone mismatch. Default server timezone is often UTC. | Explicitly pass `timezone="UTC"` (or your local timezone) in the cron trigger: `CronTrigger(hour=8, minute=0, timezone="UTC")`. |
| **`409 Conflict: Pipeline is already running`** | Previous run is still active or an unhandled crash left the lock True. | Check server logs; ensure the lock release is in a `finally:` block so it always resets even on exception. |
| **HTTP timeout on manual trigger** | Running pipeline synchronously inside the route function. | Use FastAPI `BackgroundTasks.add_task(run_daily_pipeline)`. |
| **Uvicorn `--reload` spawns duplicate scheduler jobs** | Uvicorn reload spawns a supervisor process and worker process. | Normal in local dev reload mode; in production without `--reload`, only one worker runs the scheduler. |

