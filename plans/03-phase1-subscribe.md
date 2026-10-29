# Phase 1 — FastAPI Subscribe Endpoint

## What We Are Building
- `Subscriber` model added to the database
- `POST /api/subscribe` — sign up with email + name + interests
- `GET /api/confirm?token=xxx` — confirm the email address
- `GET /api/unsubscribe?token=xxx` — one-click unsubscribe
- `GET /api/health` — health check
- `GET /docs` — free interactive Swagger UI

## Files Created / Modified
- `app/database/models.py` — add `Subscriber` model
- `app/database/repository.py` — add subscriber CRUD
- `app/api/main.py` — FastAPI app entry point
- `app/api/dependencies.py` — DB session dependency
- `app/api/routes/subscribe.py` — subscribe/confirm/unsubscribe routes
- `app/api/routes/health.py` — health route

