# Production Setup — Neon PostgreSQL + Render + Zero-Cost External Cron

## 1. Overview & Total Cost

You asked: **"How much will the daily cron job trigger cost?"**

**Total Cost = $0.00 / month (100% Free)**

Here is the exact cost breakdown across all 3 components:

| Component | Provider | Tier | Monthly Cost | Limitations |
| :--- | :--- | :--- | :--- | :--- |
| **Database** | [Neon.tech](https://neon.tech) | Free Tier | **\$0.00** | 0.5 GB storage (enough for ~50,000+ digests & subscribers). Never expires. |
| **Web App & APIs** | [Render.com](https://render.com) | Free Tier | **\$0.00** | 750 free hours/month (runs 24/7 for 1 service). Sleeps after 15m idle. |
| **Daily Cron Trigger** | [cron-job.org](https://cron-job.org) OR GitHub Actions | Free Tier | **\$0.00** | Unlimited executions. No credit card required. |
| **Total** | — | — | **\$0.00 / mo** | Permanent free tier. |

---

## 2. Complete Architecture

```mermaid
flowchart TD
    subgraph "External Trigger (100% Free)"
        Cron["cron-job.org OR GitHub Action\n(Runs daily at 08:00 UTC)"]
    end

    subgraph "Render Cloud (Free Web Service)"
        App["FastAPI Web Service\n(ai-news-aggregator.onrender.com)"]
        Landing["Minimal Landing Page (GET /)"]
        SubAPI["Subscription Endpoints (/api/subscribe)"]
        PipeAPI["Pipeline Runner (POST /api/pipeline/run)"]
    end

    subgraph "Neon Cloud (Free Serverless Postgres)"
        NeonDB[("Neon PostgreSQL\n(ep-cool-fog-123.neon.tech)")]
    end

    Cron -->|"1. POST /api/pipeline/run\n(Header: X-Cron-Secret: xxx)"| PipeAPI
    PipeAPI -->|"2. Wakes up container & executes"| Scrapers["Scrapers & Ollama Gemma 4"]
    Scrapers <-->|"3. Read/Write digests & subscribers"| NeonDB
    Scrapers -->|"4. Dispatch emails via SMTP"| Inboxes["Subscribers' Inboxes"]

    Visitors["Website Visitors"] -->|"Browse & Sign up"| Landing
    Landing --> SubAPI
    SubAPI <--> NeonDB
```

---

## 3. Crucial Security Improvement: Cron Secret Protection

### The Problem
If `POST /api/pipeline/run` is public with no authentication, **anyone on the internet or a web crawler could discover the URL and trigger it 100 times**, which would waste your Ollama and YouTube API credits.

### The Solution: `CRON_SECRET`
We protect `POST /api/pipeline/run` with a secret header token:
```python
# In FastAPI route:
@router.post("/run")
async def trigger_pipeline(
    request: Request,
    background_tasks: BackgroundTasks
):
    expected_secret = os.getenv("CRON_SECRET")
    if expected_secret:
        client_secret = request.headers.get("X-Cron-Secret")
        if client_secret != expected_secret:
            raise HTTPException(status_code=401, detail="Unauthorized: Invalid CRON_SECRET")
```
Now:
- Only your external cron job (which sends `X-Cron-Secret: your-secret-token`) can trigger the pipeline.
- Random visitors and bots get `401 Unauthorized`.

---

## 4. Step-by-Step Setup Plan

### Step 1: Create Free Neon Database (2 Minutes)
1. Go to **[neon.tech](https://neon.tech)** and sign up with GitHub or Google.
2. Click **Create Project** → Name it `ai-news-aggregator`.
3. In your Neon dashboard, copy the **Connection string** (it looks like this):
   ```
   postgresql://alex:AbC123dEf@ep-cool-fog-123.us-east-2.aws.neon.tech/neondb?sslmode=require
   ```
4. That's it! Neon is now ready to receive data.

### Step 2: Configure Render Blueprint
Since we are using Neon instead of Render's built-in DB, we simplify `render.yaml`:
- Remove the Render PostgreSQL block (saves setup time and avoids 30-day expiry).
- Point `DATABASE_URL` directly to your Neon connection string.

### Step 3: Set Up the Free Cron Trigger
You can pick either of these two zero-cost options:

#### Option A: [cron-job.org](https://cron-job.org) (Recommended — Easiest, 1 minute setup)
1. Sign up for free at **[cron-job.org](https://cron-job.org)**.
2. Click **Create Cronjob**:
   - **Title**: `AI News Daily Trigger`
   - **URL**: `https://your-service.onrender.com/api/pipeline/run`
   - **Schedule**: Everyday at `08:00 UTC`
   - **Request Method**: `POST`
   - **Headers**: Add `X-Cron-Secret: your_random_secret_here`
3. Save. It will now fire automatically every morning, wake up Render, run the pipeline, and email your subscribers!

#### Option B: GitHub Actions (Alternative — Runs inside your existing GitHub repo)
Create `.github/workflows/daily-digest.yml`:
```yaml
name: Trigger Daily Digest
on:
  schedule:
    - cron: '0 8 * * *'  # 8:00 AM UTC daily
  workflow_dispatch:      # Allows manual click in GitHub UI

jobs:
  trigger:
    runs-on: ubuntu-latest
    steps:
      - name: Call Pipeline Endpoint
        run: |
          curl -X POST https://your-service.onrender.com/api/pipeline/run \
               -H "X-Cron-Secret: ${{ secrets.CRON_SECRET }}"
```

---

## 5. Verification Checklist Before Going Live

- [ ] Add `CRON_SECRET` validation to `app/api/routes/pipeline.py`.
- [ ] Update `render.yaml` to remove Render's DB and accept Neon's `DATABASE_URL`.
- [ ] Paste Neon `DATABASE_URL` into your local `app/.env` to verify connection and table creation.
- [ ] Push clean code to GitHub.
- [ ] Connect repo to Render.com.
- [ ] Add the free cron job on cron-job.org.

