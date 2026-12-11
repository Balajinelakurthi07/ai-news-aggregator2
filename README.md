# AI News Aggregator

AI News Aggregator is an automated newsletter platform that collects AI updates from YouTube channels, OpenAI, Anthropic, and custom user-submitted sites, summarizes them with an LLM, and emails each subscriber a personalized daily briefing. It exists to cut through daily AI hype by ranking and formatting technical updates around each reader's chosen topics, creators, and skill level.

## Demo

<!-- Replace the placeholder below with your recorded GIF or screenshot -->
![AI News Aggregator Demo](docs/demo-placeholder.png)

## Architecture

![AI News Aggregator Architecture](ai-news.png)

```mermaid
flowchart LR
    Cron[Daily Cron Trigger] --> API[FastAPI App]
    User[Web Subscriber] --> UI[Minimalist HTML UI]
    UI --> API

    subgraph AI_News_Aggregator[AI News Aggregator]
        API --> DB[(PostgreSQL)]
        API --> Runner[Pipeline Runner]
        Runner --> YT[YouTube Scraper]
        Runner --> Blogs[OpenAI and Anthropic]
        Runner --> Sites[Custom Site Scraper]
        YT --> DB
        Blogs --> DB
        Sites --> DB
        DB --> Digest[Digest Agent]
        Digest --> Curator[Curator Agent]
        Curator --> EmailAgent[Email Agent]
    end

    EmailAgent --> SMTP[Gmail SMTP]
    SMTP --> User
```

## Key Engineering Decisions

- **Fetch and summarize once, curate per subscriber**: `app/runner.py` and `app/services/process_digest.py` scrape and summarize new articles into the `digests` table once per run, while `app/services/process_email.py` caches those recent digests in memory and runs `CuratorAgent` and `EmailAgent` per confirmed subscriber inside isolated `try/except` blocks so one bad email never halts the batch.
- **Regex JSON extraction over strict structured output**: All three agents (`digest_agent.py`, `curator_agent.py`, `email_agent.py`) call `chat.completions.create` against Ollama Cloud (`gemma4:31b`) and extract JSON with `re.search(r"\{.*\}", raw, re.DOTALL)` before Pydantic validation, avoiding crashes when the model wraps JSON in markdown fences.
- **External cron + `CRON_SECRET` alongside APScheduler**: `app/api/scheduler.py` registers an in-process daily `08:00 UTC` `AsyncIOScheduler` job with a re-entrancy lock (`_is_running`), while `POST /api/pipeline/run` (guarded by `X-Cron-Secret`) and `.github/workflows/daily-digest.yml` allow external cron triggers to wake sleeping free-tier containers.
- **Lean scraper dependencies and transcript fallbacks**: Unused `docling` (and its PyTorch/CUDA dependency chain) was removed in favor of `feedparser`, `beautifulsoup4`, and `html-to-markdown`; `app/services/process_youtube.py` also falls back to the YouTube video description when transcripts are disabled or IP-blocked.
- **Zero-build frontend served by FastAPI**: `frontend/index.html` uses Tailwind CSS via CDN and vanilla `fetch()` served directly by `app/api/main.py`, eliminating a separate Node.js build pipeline and keeping single-container deployment simple.

## Benchmarks / Testing

Observed metrics from repo verification runs:
- **Full 5-step pipeline run** (`POST /api/pipeline/run` recorded in `plans/06-phase4-scheduler.md`): completed in **35.3 seconds** (scraped 2 YouTube videos + 2 OpenAI articles, generated 4 digests via Ollama, and dispatched 1 personalized email).
- **Scraper smoke check** (`AnthropicScraper` + `OpenAIScraper` with `hours=100`): fetched **5 Anthropic** and **16 OpenAI** articles.
- **No automated pytest suite exists yet**; run the end-to-end API and scraper smoke check with:

```bash
uv run python -c "
import os, tempfile
db = tempfile.NamedTemporaryFile(suffix='.db', delete=False); db.close()
os.environ['DATABASE_URL'] = f'sqlite:///{db.name}'
os.environ['CRON_SECRET'] = 'test_secret'
from fastapi.testclient import TestClient
from app.api.main import app
with TestClient(app) as client:
    assert client.get('/health').status_code == 200
    assert client.get('/').status_code == 200
    assert client.get('/api/pipeline/status').json()['scheduler_running'] is True
    assert client.post('/api/pipeline/run').status_code == 401
os.unlink(db.name)
print('Smoke tests passed!')
"
```

## Quickstart

### Prerequisites
- Python `>=3.11` and `uv` (or `pip`)
- Docker (for local PostgreSQL, or a cloud `DATABASE_URL` such as Neon)
- API keys / credentials from `.env.example`: `OLLAMA_API_KEY`, `YOUTUBE_API_KEY`, `MY_EMAIL`, `APP_PASSWORD`, and optional `CRON_SECRET`, `GEMINI_API_KEY`, `PROXY_USERNAME`, `PROXY_PASSWORD`, `BASE_URL`, `SCHEDULE_HOUR`, `SCHEDULE_MINUTE`

### 1. Configure environment
```bash
cp .env.example app/.env
# Edit app/.env with your OLLAMA_API_KEY, YOUTUBE_API_KEY, MY_EMAIL, and Google APP_PASSWORD
```

### 2. Run locally with Docker Postgres
```bash
docker compose up -d
uv sync
uv run uvicorn app.api.main:app --reload --port 8000
```
Open `http://localhost:8000` for the web UI or `http://localhost:8000/docs` for Swagger API docs.

### 3. Run full stack with Docker Compose
```bash
docker compose -f docker-compose.prod.yml up --build
```

## Project Structure

```text
ai-news-aggregator2/
├── app/
│   ├── agents/          # LLM agents (digest_agent.py, curator_agent.py, email_agent.py)
│   ├── api/             # FastAPI app (main.py), APScheduler (scheduler.py), routes/
│   ├── database/        # SQLAlchemy models (models.py), connection.py, repository.py
│   ├── scrapers/        # youtube.py, openai.py, anthropic.py, custom_site.py
│   ├── services/        # Processing & SMTP dispatch (process_email.py, email_service.py)
│   ├── config.py        # Centralized env & DATABASE_URL configuration
│   ├── daily_runner.py  # 5-step pipeline orchestrator
│   └── runner.py        # Multi-source scraper runner
├── frontend/
│   └── index.html       # Interactive minimalist subscription UI
├── .github/workflows/
│   └── daily-digest.yml # Optional daily 08:00 UTC GitHub Actions cron trigger
├── Dockerfile           # Production container definition
├── docker-compose.yml   # Local PostgreSQL container
├── render.yaml          # Render deployment blueprint
└── requirements.txt     # Production Python dependencies
```
