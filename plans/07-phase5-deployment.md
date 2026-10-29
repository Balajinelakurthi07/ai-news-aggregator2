# Phase 5 — Production Dockerization & Cloud Deployment (Render)

## 1. Overview & Objective

Up to Phase 4, the application has been running locally:
- PostgreSQL running in a local Docker container (`localhost:5432`)
- FastAPI running on local port `8000` via Uvicorn
- Scrapers and agents running locally

**Phase 5 prepares the application to run 24/7 in the cloud:**
1. **Containerization (`Dockerfile`)**: Package the entire application (FastAPI backend, autonomous agents, scrapers, minimal frontend) into a portable, lightweight Docker image.
2. **Infrastructure as Code (`render.yaml`)**: A single blueprint file that configures both a managed PostgreSQL database and the web service on Render.com's free tier.
3. **Local Multi-Container Compose (`docker-compose.prod.yml`)**: Allows running both PostgreSQL and the FastAPI web container together locally to verify the production setup before pushing.

---

## 2. Architecture & Cloud Infrastructure

```mermaid
flowchart TD
    subgraph "Render.com Free Tier Cloud"
        A["Render Managed PostgreSQL\n(ai-news-db)"]
        
        B["Render Web Service\n(FastAPI + Uvicorn)"]
        B <-->|"DATABASE_URL\n(SSL Encrypted)"| A
        
        subgraph "Inside Web Service Container"
            C["Frontend Static Files\n(GET /)"]
            D["Subscriber APIs\n(/api/subscribe, /api/confirm)"]
            E["APScheduler\n(08:00 UTC Daily Trigger)"]
            F["Scrapers & Ollama Agents"]
        end
    end

    User["Subscribers & Visitors"] -->|"HTTPS"| B
    E -->|"Daily 8 AM"| F
    F -->|"Send Briefings"| Gmail["Gmail SMTP (SSL 465)"]
    Gmail --> User
```

---

## 3. Thought Process & Design Decisions

### A. Why Render over Hugging Face Spaces or Railway?
- **Hugging Face Spaces**: Built for interactive Gradio/Streamlit ML demos. Spaces lack persistent PostgreSQL, lack background schedulers, and sleep after 48 hours of inactivity on the free tier.
- **Railway**: Great developer experience, but switches to a paid subscription after a small \$5 trial.
- **Render**: Offers a generous free tier with:
  - 750 free web service hours per month (enough for 24/7 hosting of a single app).
  - Free managed PostgreSQL (1 GB storage, automated daily backups).
  - Free custom domains and automatic SSL certificates.
  - Native support for `render.yaml` Blueprints (1-click deployment from GitHub).

### B. Dynamic Port Binding (`$PORT`)
- **Local environment**: Fixed port `8000`.
- **Render / Cloud environment**: Render dynamically assigns an arbitrary port via the `$PORT` environment variable (e.g. `10000`).
- **Solution**: In `Dockerfile`, use shell parameter expansion:
  ```bash
  CMD ["sh", "-c", "uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
  ```
  If `$PORT` is set by Render, it uses it. If running locally, it defaults to `8000`.

### C. Database Auto-Migration on Boot
- Because `app/api/main.py` uses `Base.metadata.create_all(bind=engine)` inside the `lifespan` startup hook, **you do NOT need manual SQL migration steps on Render**.
- When the Render container starts for the first time, it automatically creates the `subscribers`, `digests`, `youtube_videos`, `openai_articles`, and `anthropic_articles` tables in the cloud database.

---

## 4. Key Files to Create

```
ai-news-aggregator2/
├── Dockerfile                  # Production container definition
├── .dockerignore               # Prevents local cache/.env from entering image
├── docker-compose.prod.yml     # Local full-stack verification (App + DB)
└── render.yaml                 # 1-click Render blueprint specification
```

---

## 5. Step-by-Step Deployment Guide for Render.com

### Step 1: Push Clean Code to GitHub
Ensure all committed code is pushed to your GitHub repository:
```bash
git push origin main
```

### Step 2: Create a Free Render Account
1. Go to **[render.com](https://render.com)** and sign in with GitHub.
2. Click **New +** in the top navigation bar and select **Blueprint**.
3. Select your `ai-news-aggregator2` repository.

### Step 3: Configure Environment Secrets in Render Dashboard
Render will read `render.yaml` and create two resources:
1. `ai-news-db` (PostgreSQL)
2. `ai-news-aggregator` (Web Service)

In the Render Web Service dashboard under **Environment**, fill in your secret keys:
- `OLLAMA_API_KEY`: Your Ollama Cloud API key.
- `YOUTUBE_API_KEY`: Your YouTube API key.
- `MY_EMAIL`: Your Gmail address.
- `APP_PASSWORD`: Your newly generated 16-character Google App Password.
- `BASE_URL`: Your Render service URL (e.g., `https://ai-news-aggregator.onrender.com`).

---

## 6. Debugging Guide for Cloud Deployments

| Issue | Cause | Fix |
|---|---|---|
| **Render Web Service times out during boot** | Listening on `127.0.0.1` instead of `0.0.0.0` or wrong port. | Ensure Uvicorn binds to `--host 0.0.0.0 --port $PORT`. |
| **`sqlalchemy.exc.NoSuchModuleError: postgres`** | Cloud DB URL starts with `postgres://` instead of `postgresql://`. | Handled in `app/config.py` with `.replace("postgres://", "postgresql://", 1)`. |
| **Confirmation email link points to `localhost:8000`** | `BASE_URL` not configured in Render environment variables. | Set `BASE_URL=https://your-service.onrender.com` in Render dashboard. |
| **Render free tier web service sleeps after 15 min of inactivity** | Normal behavior on Render free tier. | The service wakes up automatically on incoming HTTP requests. If you want 24/7 zero-sleep, set up a free uptime monitor (e.g. UptimeRobot or Cron-Job.org) to ping `/health` every 10 minutes. |

