# FastAPI — What You Need to Know (Coming from Express)

## The Mental Model

If you know Express, FastAPI maps almost 1-to-1. Here's the translation:

| Express (Node) | FastAPI (Python) |
| :--- | :--- |
| `express()` | `FastAPI()` |
| `app.get('/route', (req, res) => {})` | `@app.get('/route') def handler():` |
| `req.body` | Function parameter with a Pydantic model |
| `req.params.id` | Path parameter: `def handler(id: str):` |
| `req.query.limit` | Query parameter: `def handler(limit: int = 10):` |
| `res.json({...})` | `return {...}` (FastAPI serializes automatically) |
| `express.Router()` | `APIRouter()` |
| `app.use('/users', router)` | `app.include_router(router, prefix='/users')` |
| `npm install express` | `uv add fastapi uvicorn` |
| `node server.js` | `uvicorn app.api.main:app --reload` |
| Postman / Thunder Client | Built-in `/docs` (Swagger UI) at localhost |

## Key Differences from Express

### 1. Type hints do the work
In Express you manually parse `req.body`. In FastAPI you just declare a Pydantic model and FastAPI validates, parses, and documents everything automatically.

```python
# Express equivalent of: const { email, name } = req.body
class SubscribeRequest(BaseModel):
    email: str
    name: str

@app.post("/subscribe")
def subscribe(body: SubscribeRequest):
    print(body.email)  # already validated and typed
```

### 2. Free interactive docs
Visit `http://localhost:8000/docs` — you get a full Swagger UI where you can test every endpoint like Postman. No setup needed. It's generated from your code automatically.

Also available: `http://localhost:8000/redoc` — a cleaner read-only docs version.

### 3. Path vs Query vs Body parameters

```python
# Path parameter (like Express :id)
@app.get("/users/{user_id}")
def get_user(user_id: str):
    ...

# Query parameter (like ?limit=10&offset=0)
@app.get("/articles")
def list_articles(limit: int = 10, offset: int = 0):
    ...

# Request body (POST/PUT)
@app.post("/subscribe")
def subscribe(body: SubscribeRequest):
    ...
```

FastAPI figures out which is which purely from where you declare the parameter. No `req.body`, `req.params`, `req.query` — just function arguments.

### 4. Status codes and responses

```python
from fastapi import HTTPException

# Return custom status
@app.post("/subscribe", status_code=201)
def subscribe(...):
    return {"message": "Subscribed!"}

# Raise HTTP errors
@app.get("/users/{id}")
def get_user(id: str):
    user = db.find(id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user
```

### 5. Database sessions (dependency injection)
FastAPI has a built-in "dependency injection" system. The most common use is getting a DB session per request — just like middleware in Express but cleaner:

```python
from fastapi import Depends

def get_db():
    db = SessionLocal()
    try:
        yield db   # give the session to the route handler
    finally:
        db.close() # always close it after

@app.post("/subscribe")
def subscribe(body: SubscribeRequest, db: Session = Depends(get_db)):
    # db is a fresh Postgres session, auto-closed after the request
    ...
```

## File Structure (equivalent to Express Router files)

```
app/api/
├── main.py           # The app = FastAPI() and include_router() calls
├── dependencies.py   # get_db() and other shared deps
└── routes/
    ├── subscribe.py  # APIRouter for /subscribe endpoints
    ├── articles.py   # APIRouter for /articles
    └── health.py     # GET /health
```

In `main.py`:
```python
from fastapi import FastAPI
from app.api.routes import subscribe, articles, health

app = FastAPI(title="AI News Aggregator")
app.include_router(subscribe.router, prefix="/api")
app.include_router(articles.router, prefix="/api")
app.include_router(health.router)
```

## How to Run

```bash
# Install
uv add fastapi uvicorn[standard]

# Run with auto-reload (like nodemon)
uvicorn app.api.main:app --reload --port 8000

# Then visit:
# http://localhost:8000/docs   ← interactive API explorer
# http://localhost:8000/redoc  ← read-only docs
```

## Where to Learn More

| Resource | What it covers |
| :--- | :--- |
| [fastapi.tiangolo.com](https://fastapi.tiangolo.com) | Official docs — best Python docs on the internet |
| [First Steps tutorial](https://fastapi.tiangolo.com/tutorial/first-steps/) | Hello world in 5 minutes |
| [SQL (Relational) Databases](https://fastapi.tiangolo.com/tutorial/sql-databases/) | SQLAlchemy + FastAPI — exactly what we're building |
| [Bigger Applications](https://fastapi.tiangolo.com/tutorial/bigger-applications/) | The Router / file structure pattern |

> The official tutorial is genuinely excellent — spend 30 mins on "First Steps" through "Request Body" and you'll have everything you need for this project.

