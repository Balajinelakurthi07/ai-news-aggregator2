# Phase 3 — Multi-User Personalized Pipeline

## 1. Overview & Objective

In Phases 1 and 2, we created the database models, signup endpoints, and landing page. Users can now register with their custom name, email, topics of interest (e.g. LLMs, Agents, MLOps), and expertise level.

**Phase 3 connects the actual AI pipeline to these subscribers.**

Instead of running the curator and email agents against a single hardcoded profile ("Dave") and sending to `MY_EMAIL`, the pipeline will:
1. Fetch all **confirmed, active subscribers** from PostgreSQL.
2. For each subscriber, tailor the ranking and introduction to their specific interests and expertise.
3. Inject their unique one-click `unsubscribe_token` URL into the email footer.
4. Send the personalized briefing directly to `subscriber.email`.

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    A["Postgres DB"] -->|"Fetch recent digests (last 24-48h)"| B["Digests Cache\n(Fetched ONCE)"]
    A -->|"SELECT * FROM subscribers WHERE confirmed=true AND is_active=true"| C["Active Subscribers List"]

    B --> D["Subscriber Processing Loop"]
    C --> D

    subgraph "Per-Subscriber Execution"
        D --> E["1. subscriber_to_profile(sub)"]
        E --> F["2. CuratorAgent(profile).rank_digests()"]
        F --> G["3. EmailAgent(profile).create_digest()"]
        G --> H["4. Inject personalized unsubscribe URL"]
        H --> I["5. send_email(recipients=[sub.email])"]
    end

    I --> J["Isolated try/except\n(Failure on one user doesn't stop others)"]
    J --> K["Delivery Summary Log"]
```

---

## 3. Thought Process & Design Decisions

### A. Fetch Raw Digests Once vs Per-Subscriber
- **Decision**: Fetch recent digests from Postgres **once** at the beginning of the run, then pass that same pool of candidate articles to each subscriber's curator.
- **Why**: Querying the database 100 times for the same 50 articles is inefficient and slows down pipeline execution.

### B. Fault Tolerance & Error Isolation
- **Problem**: If one subscriber has an invalid email format or SMTP rejects their address, a naive loop would crash, leaving all remaining subscribers without their daily briefing.
- **Solution**: Wrap each subscriber execution in an isolated `try...except` block. Log the error, increment a failure counter, and continue immediately to the next subscriber.

### C. Personalization Mapping
Each subscriber's DB row:
```python
subscriber.name = "Balaji"
subscriber.interests = "Agents, LLMs, MLOps"
subscriber.expertise_level = "intermediate"
subscriber.unsubscribe_token = "uuid-1234"
```
is dynamically transformed into the exact profile format expected by `CuratorAgent` and `EmailAgent`:
```python
profile = {
    "name": subscriber.name,
    "background": f"AI enthusiast with {subscriber.expertise_level} level expertise",
    "interests": ["Agents", "LLMs", "MLOps"],
    "expertise_level": subscriber.expertise_level,
    "preferences": {
        "content_depth": "technical" if subscriber.expertise_level == "expert" else "balanced",
        "update_frequency": "daily"
    }
}
```

### D. Compliance & Unsubscribe Links
- Every personalized email generated in Phase 3 will have an auto-injected footer:
  `http://localhost:8000/api/unsubscribe?token=<unique_token>`
- Clicking this deactivates `subscriber.is_active = False` in PostgreSQL with 1 click.

---

## 4. Implementation Steps

1. **Update `app/services/email_service.py`**:
   - Update `digest_to_html()` to accept an optional `unsubscribe_url` parameter and append a clean, minimal footer.
2. **Update `app/services/process_email.py`**:
   - Import `subscriber_to_profile` and `Repository`.
   - Create `send_personalized_digests_to_subscribers(hours=48, top_n=10, dry_run=False)`.
   - Loop over all confirmed, active subscribers.
   - Generate custom curator ranking + intro per subscriber.
   - Deliver email to `[subscriber.email]`.
   - Return metrics dictionary: `{"total_subscribers": N, "sent": X, "failed": Y}`.
3. **Add Dry-Run / Test Mode**:
   - When running from CLI (`--dry-run`), generate the outputs and log previews without actually sending SMTP emails.

---

## 5. Debugging Guide & Common Issues

| Scenario | Cause | Diagnosis & Fix |
|---|---|---|
| **Pipeline says: `No active subscribers found`** | Subscribers are signed up but not confirmed (`confirmed = False`). | Check DB with `SELECT email, confirmed FROM subscribers;`. For local testing, confirm via link or run `UPDATE subscribers SET confirmed = true WHERE email = '...';`. |
| **`No digests found from the last N hours`** | Scrapers haven't run recently or `hours` window is too small. | Increase `hours` parameter (e.g. `hours=168` for 7 days) or run scrapers via `process_digest.py`. |
| **One subscriber fails, pipeline halts** | Unhandled exception inside loop. | Ensure `try...except Exception as e:` surrounds the inner subscriber loop body. |
| **All users receive identical ranking** | `CuratorAgent` being instantiated outside the loop. | Ensure a fresh `CuratorAgent(profile)` and `EmailAgent(profile)` is created inside the loop for each subscriber's profile. |
| **Emails land in spam folder** | Missing SPF/DKIM or Gmail SMTP rate limiting. | When sending to multiple recipients in production, add a 1-second delay between dispatches (`time.sleep(1)`). |

