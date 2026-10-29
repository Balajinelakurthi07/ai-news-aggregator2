# AI News Aggregator — Full-Stack Transformation Plan

## Where You Are Now

```
Scripts (local only)
├── Scrapers   → Pull YouTube / OpenAI / Anthropic articles
├── Agents     → Summarize (digest) + Rank (curator) + Write intro (email)
└── Services   → Glue scripts that call agents, write to Postgres, send mail
```

Everything runs locally against a Docker Postgres container. Only one hard-coded user ("Dave").

---

## Where You Want to Go

```
Production Web App
├── FastAPI backend  → REST API + background tasks
├── Simple HTML/Tailwind → Landing page + signup form
├── Postgres         → Multi-user subscribers, articles, digests
├── APScheduler      → Daily pipeline runs automatically
└── Render / Railway → Cloud hosting (free tiers available)
```

---

## Hosting Decision

> [!IMPORTANT]
> **Do NOT use Hugging Face Spaces** for this project.
> Spaces are designed for ML demos (Gradio/Streamlit). They have no persistent storage, no background schedulers, and no custom domains on free tier. Wrong tool here.

| Platform | Free Tier | Postgres | Custom Domain | Best For |
| :--- | :--- | :--- | :--- | :--- |
| **Render** ⭐ | 750 hrs/month | 1 GB free | ✅ | Your use case |
| **Railway** ⭐ | \$5 credit/month | ✅ included | ✅ | Fast to set up |
| **Fly.io** | 3 shared VMs | Postgres add-on | ✅ | Scaling later |
| **Heroku** | Paid only | \$5/month | ✅ | Skip |
| Hugging Face | Unlimited | ❌ | Limited | ML demos only |

**Recommendation: Start on Render (free), move to Railway when you want a managed Postgres that won't sleep.**

---

## Tech Stack Choices

### Backend: FastAPI ✅

FastAPI over Flask because:
- Auto-generates OpenAPI docs (`/docs`) out of the box
- Native async support (great for AI calls)
- Pydantic models you already have work seamlessly
- Background task support built in

### Frontend (3 options — pick one)

| Option | Effort | Best If |
| :--- | :--- | :--- |
| **Simple HTML + Tailwind** (no JS framework) | 2 hrs | MVP fast |
| **Next.js** | 1–2 days | You want to grow it |
| **Gradio** | 30 min | Internal tool only |

For this project: **Start with plain HTML + Tailwind**, add Next.js later.

### Scheduler

Use **APScheduler** (simple, runs in-process) for now. Move to **Celery + Redis** only if you need retries or distributed workers.

---

## Full Architecture

```mermaid
flowchart TD
    A["Subscriber signs up\n(email + interests)"] --> B["FastAPI /subscribe"]
    B --> C["Postgres\nsubscribers table"]

    D["APScheduler\n(daily at 8am)"] --> E["runner.py\nScrape articles"]
    E --> F["digest_agent.py\nSummarize articles"]
    F --> G["Postgres\ndigests table"]

    G --> H["curator_agent.py\nRank per user profile"]
    H --> I["email_agent.py\nWrite intro"]
    I --> J["email_service.py\nSend via Gmail SMTP"]
    J --> A

    K["FastAPI /articles"] --> G
    K --> L["Web UI\nLanding page"]
```

---

## Implementation Phases

### Phase 1 — FastAPI wrapper (1–2 days)
Wrap existing scripts in a FastAPI app. No frontend yet.

```
app/api/
├── main.py             # FastAPI app + APScheduler
├── routes/
│   ├── subscribe.py    # POST /subscribe, DELETE /unsubscribe
│   ├── health.py       # GET /health
│   └── articles.py     # GET /articles (latest digest preview)
└── scheduler.py        # Daily pipeline trigger
```

**New DB table needed:**
```sql
CREATE TABLE subscribers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    interests TEXT[],
    is_active BOOLEAN DEFAULT TRUE,
    confirmed BOOLEAN DEFAULT FALSE,
    unsubscribe_token TEXT UNIQUE,
    created_at TIMESTAMPTZ DEFAULT now()
);
```

### Phase 2 — Landing page (1 day)
A single HTML page with:
- Hero section explaining the service
- Email signup form → calls `POST /subscribe`
- Sample email preview section
- Unsubscribe link auto-included in every email footer

### Phase 3 — Email confirmation (half a day)
```
POST /subscribe → send confirmation email
GET /confirm?token=xxx → activate subscriber
GET /unsubscribe?token=xxx → deactivate subscriber
```

### Phase 4 — Per-user personalisation
Each subscriber fills in their interests at signup. The curator runs once per subscriber per day using their profile instead of the hardcoded Dave dict.

### Phase 5 — Deploy to Render
```yaml
# render.yaml
services:
  - type: web
    name: ai-news-aggregator-api
    runtime: python
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn app.api.main:app --host 0.0.0.0 --port $PORT

databases:
  - name: ai-news-aggregator-db
    plan: free
```

---

## What Needs to Change in Your Existing Code

| File | Change Needed |
| :--- | :--- |
| `database/models.py` | Add `Subscriber` SQLAlchemy model |
| `database/repository.py` | Add subscriber CRUD methods |
| `app/profiles/user_profile.py` | Replaced by per-subscriber DB records |
| `services/process_email.py` | Loop over all active subscribers instead of 1 user |
| `services/process_curator.py` | Accept user profile dict from DB row |
| `agents/email_agent.py` | ✅ No change needed |
| `agents/digest_agent.py` | ✅ No change needed |
| `agents/curator_agent.py` | ✅ No change needed |

> [!NOTE]
> Your agent code is already well-isolated and clean. The main work is adding the FastAPI layer and the `Subscriber` table — the agents themselves don't need to change at all.

---

## Suggested Final Folder Structure

```
ai-news-aggregator2/
├── app/
│   ├── agents/            ← unchanged
│   ├── scrapers/          ← unchanged
│   ├── database/
│   │   ├── models.py      ← add Subscriber
│   │   └── repository.py  ← add subscriber methods
│   ├── services/          ← mostly unchanged
│   └── api/               ← NEW
│       ├── main.py
│       ├── routes/
│       └── scheduler.py
├── frontend/              ← NEW
│   └── index.html
├── docker-compose.yml     ← add api service
├── render.yaml            ← NEW
└── Dockerfile             ← NEW
```

---

## For Future Projects

Both **Render** and **Railway** support multiple projects under one account. Just connect a new GitHub repo and you get a fresh environment. No need to create a new account for each project.

---

## Next Steps (in order)

1. **Add `Subscriber` model** to DB + `POST /subscribe` FastAPI endpoint
2. **Update `process_email.py`** to loop over all active subscribers
3. **Build the landing page** signup form
4. **Add email confirmation** flow
5. **Add `Dockerfile` + `render.yaml`** and deploy

Which phase do you want to start with?
